"""Live Pose camera owner, coordinate preview, calibration and DollarPy captures."""
import argparse
import asyncio
import logging
import math
import time
from collections import deque
from pathlib import Path

from backend.airdraw import AirDraw
from backend.faceid import FaceEmbedder
from backend.expression import summarise as summarise_expression
from backend.gestures import GestureLibrary
from backend.yolo import ObjectDetector
from backend.hands import HandTracker, CONNECTIONS as HAND_CONNECTIONS
from backend.pose import PoseTracker
from backend.preview import encode_camera_image
from backend.workers.client import WorkerClient
from backend.wave import RightWave

ROOT = Path(__file__).resolve().parents[2]
CONNECTIONS = [(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),(23,24),(23,25),(25,27),(24,26),(26,28)]
# Gaze: reuses the FaceLandmarker instance backend/expression.py already runs for blendshapes,
# so this adds no second model load. Only two small numbers leave this process, never landmarks.
GAZE_INTERVAL = 1 / 15
# Every camera frame drives the hands; the cap only matters for cameras faster than 30 fps.
PREVIEW_INTERVAL = 1 / 35
GAZE_LEFT_EYE, GAZE_RIGHT_EYE = (33, 133), (362, 263)
GAZE_LEFT_LID, GAZE_RIGHT_LID = (159, 145), (386, 374)
GAZE_LEFT_IRIS, GAZE_RIGHT_IRIS = (469, 470, 471, 472), (474, 475, 476, 477)


def _eye_gaze(landmarks, corners, lids, iris):
    left_corner, right_corner = landmarks[corners[0]], landmarks[corners[1]]
    top_lid, bottom_lid = landmarks[lids[0]], landmarks[lids[1]]
    width, height = right_corner.x - left_corner.x, bottom_lid.y - top_lid.y
    if abs(width) < 1e-6 or abs(height) < 1e-6:
        return None
    iris_x = sum(landmarks[i].x for i in iris) / len(iris)
    iris_y = sum(landmarks[i].y for i in iris) / len(iris)
    return ((iris_x - left_corner.x) / width * 2 - 1, (iris_y - top_lid.y) / height * 2 - 1)


def gaze_from_mesh(landmarks) -> tuple[float, float] | None:
    """Normalized gaze direction in [-1, 1] per axis, averaged over both eyes; None if unresolved."""
    if len(landmarks) < 478:
        return None
    pairs = [p for p in (_eye_gaze(landmarks, GAZE_LEFT_EYE, GAZE_LEFT_LID, GAZE_LEFT_IRIS),
                          _eye_gaze(landmarks, GAZE_RIGHT_EYE, GAZE_RIGHT_LID, GAZE_RIGHT_IRIS)) if p is not None]
    if not pairs:
        return None
    return (sum(p[0] for p in pairs) / len(pairs), sum(p[1] for p in pairs) / len(pairs))


def body_wrists(points):
    """The body model's visible wrists in display (mirrored) coordinates, to tell the hands apart."""
    if len(points) < 17:
        return None
    return {side: (1 - points[i]["x"], points[i]["y"]) for side, i in (("left", 15), ("right", 16))
            if points[i]["visibility"] >= .5}


class Capture:
    def __init__(self):
        self.points = []
        self.started = None
        self.template_name = None
        self.session_id = None
        self.epoch = None

    @property
    def active(self):
        return self.started is not None

    def begin(self, session_id, epoch, now, template_name=None):
        self.points = []
        self.started = now
        self.template_name = template_name
        self.session_id = session_id
        self.epoch = epoch

    def clear(self):
        self.__init__()


async def run(args):
    import cv2
    import mediapipe as mp

    if not Path(args.model).is_file():
        raise SystemExit("Pose model missing. Run: python tools/download_pose_model.py")
    if not Path(args.hand_model).is_file():
        raise SystemExit("Hand model missing. Run: python tools/download_hand_model.py")
    library = GestureLibrary(args.templates, args.threshold)
    drawn = GestureLibrary(args.drawn_templates, origin="live_hand")
    air = AirDraw()
    air.learn(drawn.records)
    tracker, capture = PoseTracker(), Capture()
    hand_tracker = HandTracker()
    wave = RightWave()
    transport = WorkerClient("vision", args.port)
    network = asyncio.create_task(transport.run())
    cam = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW) if __import__('sys').platform == 'win32' else cv2.VideoCapture(args.camera)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    previous_status, previous_session, generation = None, None, -1
    last_status = next_preview = last_gaze = last_tracking = last_finish = 0.0
    frame_count = 0
    face_detector = None
    face_id = None
    face_landmarker = None
    expression = None
    gaze = None
    gaze_smooth: deque = deque(maxlen=4)
    last_face_id = 0.0
    object_detector = None
    detected_object = None
    face_id_task = None
    yolo_task = None
    if Path(args.yolo_model).is_file():
        try:
            object_detector = ObjectDetector(args.yolo_model)
        except Exception as exc:  # A missing/broken torch install must not stop the camera.
            logging.warning("Object detection unavailable: %s", exc)

    async def _run_face_id(snapshot):
        try:
            seen = await asyncio.to_thread(face_id.embed, snapshot)
            if transport.connected.is_set():
                await transport.emit("FACE_SEEN", seen)
        except Exception as exc:
            logging.warning("Face identification frame skipped: %s", exc)

    async def _run_yolo(snapshot, read_angle):
        nonlocal object_detector, detected_object
        try:
            detected_object = await asyncio.to_thread(object_detector.detect, snapshot, read_angle)
        except Exception as exc:
            logging.warning("Object tracker stopped: %s", exc)
            object_detector, detected_object = None, None
            await publish_status(time.monotonic(), force=True)

    async def publish_status(now, force=False):
        nonlocal last_status
        if not transport.connected.is_set() or not force and now - last_status < 0.3:
            return
        await transport.emit("VISION_STATUS", {"calibrated": tracker.calibrated, "dominant_hand": tracker.hand,
            "capturing": capture.active, "capture_name": capture.template_name, "template_counts": library.counts, "draw_counts": drawn.counts,
            "calibration_progress": tracker.progress, "calibration_status": "collecting" if tracker.started is not None else "ready" if tracker.calibrated else "needs_position" if tracker.error else "idle", "error": tracker.error,
            "face_id": face_id is not None, "capabilities": {"source": "desktop", "yolo": object_detector is not None, "face_id": face_id is not None, "expression": face_landmarker is not None, "gaze": face_landmarker is not None}})
        last_status = now

    try:
        if not cam.isOpened():
            await asyncio.wait_for(transport.connected.wait(), 10)
            await transport.emit("TRACKING_STATUS", {"status": "camera_unavailable", "error": "Camera could not be opened. Check permissions, camera index and other camera apps."}, wait_ack=True)
            return
        options = mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(args.model)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1,
            min_pose_detection_confidence=0.6, min_pose_presence_confidence=0.6, min_tracking_confidence=0.6)
        hand_options = mp.tasks.vision.HandLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(args.hand_model)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
            # Finding a hand is strict; keeping one already found is not, so a turned hand is not lost.
            min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.5, min_tracking_confidence=0.5)
        if Path(args.face_model).is_file():
            # Context sensing only: counts and face-box widths leave this process, never images.
            face_detector = mp.tasks.vision.FaceDetector.create_from_options(mp.tasks.vision.FaceDetectorOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(args.face_model)),
                running_mode=mp.tasks.vision.RunningMode.VIDEO, min_detection_confidence=0.6))
        if Path(args.face_id_detector).is_file() and Path(args.face_id_model).is_file():
            # Face identification: only a 128-number embedding leaves this process, never the image.
            try:
                face_id = FaceEmbedder(args.face_id_detector, args.face_id_model)
            except Exception as exc:  # An OpenCV build without the face module must not stop the camera.
                logging.warning("Face identification unavailable: %s", exc)
        if Path(args.expression_model).is_file():
            # Expression monitoring and gaze: blendshape scores and a small x/y leave this process,
            # never the image or the underlying landmarks.
            face_landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(args.expression_model)),
                running_mode=mp.tasks.vision.RunningMode.VIDEO, num_faces=2, output_face_blendshapes=True,
                min_face_detection_confidence=0.6, min_face_presence_confidence=0.6, min_tracking_confidence=0.6))
        faces = None
        with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker, mp.tasks.vision.HandLandmarker.create_from_options(hand_options) as hand_landmarker:
            while True:
                ok, frame = await asyncio.to_thread(cam.read)
                if not ok:
                    await transport.emit("TRACKING_STATUS", {"status": "camera_unavailable", "error": "Camera stopped delivering frames. Stop and restart the camera service."})
                    break
                now = time.monotonic()
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                camera_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                stamp = int(now * 1000)
                # Independent models on the same frame: run them side by side and off the event loop,
                # so a frame costs the slowest model instead of the sum of all of them.
                find_faces = face_detector is not None and frame_count % 2 == 0
                find_marks = face_landmarker is not None and frame_count % 3 == 1
                result, hand_result, face_result, marks = await asyncio.gather(
                    asyncio.to_thread(landmarker.detect_for_video, camera_image, stamp),
                    asyncio.to_thread(hand_landmarker.detect_for_video, camera_image, stamp),
                    asyncio.to_thread(face_detector.detect_for_video, camera_image, stamp) if find_faces else asyncio.sleep(0),
                    asyncio.to_thread(face_landmarker.detect_for_video, camera_image, stamp + 1) if find_marks else asyncio.sleep(0))
                if find_faces:
                    found = [d for d in face_result.detections
                             if d.categories and d.categories[0].score >= 0.6]
                    width = frame.shape[1]
                    faces = {"count": min(10, len(found)),
                             "largest": round(max((d.bounding_box.width / width for d in found), default=0.0), 4)}
                if (face_id is not None and transport.connected.is_set()
                        and now - last_face_id >= args.face_id_interval
                        and (face_id_task is None or face_id_task.done())):
                    last_face_id = now
                    face_id_task = asyncio.create_task(_run_face_id(frame.copy()))
                if (object_detector is not None and frame_count % 5 == 2
                        and (yolo_task is None or yolo_task.done())):
                    read_angle = transport.context.get("object_rotate") is True
                    yolo_task = asyncio.create_task(_run_yolo(frame.copy(), read_angle))
                if find_marks:
                    expression = summarise_expression(marks.face_blendshapes[0]) if len(marks.face_blendshapes) == 1 and len(marks.face_landmarks) == 1 else None
                    raw_gaze = gaze_from_mesh(marks.face_landmarks[0]) if marks.face_landmarks and expression and expression["eyes_closed"] < 0.55 else None
                    if raw_gaze is not None:
                        raw_gaze = tuple(max(-1.5, min(1.5, v)) for v in raw_gaze)
                    gaze_smooth.append(raw_gaze) if raw_gaze is not None else gaze_smooth.clear()
                    gaze = ({"x": round(sum(g[0] for g in gaze_smooth) / len(gaze_smooth), 4),
                             "y": round(sum(g[1] for g in gaze_smooth) / len(gaze_smooth), 4)}
                            if gaze_smooth else None)
                detections = []
                for index, landmarks in enumerate(hand_result.hand_landmarks):
                    category = hand_result.handedness[index][0]
                    hand_points = []
                    for p in landmarks:
                        if not all(math.isfinite(v) for v in (p.x,p.y,p.z)):
                            break
                        hand_points.append({"x": round(max(-2,min(3,1-p.x)),6), "y": round(max(-2,min(3,p.y)),6), "z": round(max(-2,min(2,p.z)),6)})
                    if len(hand_points) != 21 or category.category_name.lower() not in {"left","right"}:
                        continue
                    # Mirrored like the display points above.
                    world = [(-p.x,p.y,p.z) for p in hand_result.hand_world_landmarks[index]]
                    if len(world) != 21 or not all(math.isfinite(v) for p in world for v in p):
                        world = None
                    detections.append({"handedness": category.category_name.lower(), "score": float(category.score), "landmarks": hand_points, "world": world})
                points = []
                if result.pose_landmarks:
                    for point in result.pose_landmarks[0]:
                        x, y, visibility = float(point.x), float(point.y), float(point.visibility or 0)
                        if not all(math.isfinite(v) for v in (x, y, visibility)):
                            x, y, visibility = 0.0, 0.0, 0.0
                        points.append({"x": round(max(-2, min(3, x)),6), "y": round(max(-2, min(3, y)),6), "visibility": round(max(0, min(1, visibility)),6)})
                if generation != transport.generation:
                    generation = transport.generation
                    tracker.set_hand(transport.hand)
                    hand_tracker.reset()
                    capture.clear()
                    previous_status = None
                if previous_session != transport.session_id:
                    previous_session = transport.session_id
                    capture.clear()
                    hand_tracker.reset()
                hands = hand_tracker.update(detections, now, frame.shape[1] / frame.shape[0], body_wrists(points))
                tracker.observe(points, now)
                if capture.active and (not tracker.ready or not tracker.calibrated or not transport.connected.is_set()
                        or capture.session_id != transport.session_id or capture.epoch != transport.epoch
                        or capture.template_name is None and not transport.gesture_active):
                    capture.clear()
                    await transport.emit("GESTURE_REJECTED", {"reason": "Recording cancelled because tracking or the active control state changed", "score": 0.0})
                status = "ready" if tracker.ready else "lost"
                if transport.connected.is_set() and (status != previous_status or now - last_tracking > 3):
                    await transport.emit("TRACKING_STATUS", {"status": status})
                    previous_status, last_tracking = status, now
                    await publish_status(now, True)

                while not transport.commands.empty():
                    command = transport.commands.get_nowait()
                    if command["command"] == "shutdown":
                        return
                    if command.get("session_id") != transport.session_id:
                        continue
                    kind = command["command"]
                    try:
                        if kind == "vision_hand":
                            capture.clear()
                            tracker.set_hand(command["payload"]["hand"])
                        elif kind == "vision_calibrate":
                            capture.clear()
                            tracker.set_hand(command["payload"].get("hand", tracker.hand))
                            tracker.begin_calibration(now)
                        elif kind in {"capture_start", "template_record"}:
                            if not tracker.ready or not tracker.calibrated:
                                raise ValueError("Complete stable calibration with your chosen wrist visible first")
                            if capture.active:
                                raise ValueError("Finish or cancel the current recording first")
                            if now - last_finish < 0.8:
                                raise ValueError("Release between gestures before recording another shape")
                            if kind == "capture_start" and not transport.gesture_active:
                                raise ValueError("Enable gesture mode and resume before recording")
                            capture.begin(command["session_id"], command["epoch"], now,
                                command["payload"].get("name") if kind == "template_record" else None)
                        elif kind == "capture_cancel":
                            capture.clear()
                        elif kind == "draw_record":
                            air.arm_record(command["payload"].get("name"))
                        elif kind == "draw_cancel":
                            air.cancel_record()
                        elif kind == "capture_stop":
                            if not capture.active:
                                raise ValueError("Start a recording before recognizing or saving")
                            path, name, captured_session, epoch = capture.points[:], capture.template_name, capture.session_id, capture.epoch
                            capture.clear()
                            last_finish = now
                            if name:
                                library.add(name, path)
                            else:
                                match = library.recognize(path)
                                await transport.emit("GESTURE_RECOGNIZED" if match["accepted"] else "GESTURE_REJECTED", {**match, "epoch": epoch}, captured_session)
                    except (ValueError, OSError) as exc:
                        capture.clear()
                        await transport.emit("GESTURE_REJECTED", {"reason": str(exc)[:200], "score": 0.0})
                    await publish_status(now, True)

                point = tracker.normalized_wrist()
                if capture.active and point and all(abs(v) <= 10 for v in point):
                    capture.points.append(point)
                    if now - capture.started > 8 or len(capture.points) >= 1000:
                        capture.clear()
                        await transport.emit("GESTURE_REJECTED", {"reason": "Recording timed out. Draw one shape within eight seconds, then finish.", "score": 0.0})
                wave_epoch, wave_session = transport.epoch, transport.session_id
                wave_match=wave.update(hands,now,(wave_session,wave_epoch),enabled=transport.auto_wave and not capture.active)
                commanding = transport.context.get("air_draw") is True and not capture.active
                # A finished stroke runs DollarPy (~0.15 s); keep it off the event loop thread.
                drawing = await asyncio.to_thread(air.update, hands, now, (wave_session, wave_epoch),
                                                  enabled=commanding or air.record_name is not None,
                                                  aspect=frame.shape[1] / frame.shape[0])
                if transport.connected.is_set() and now >= next_preview:
                    next_preview = max(next_preview + PREVIEW_INTERVAL, now)
                    preview = tracker.preview(capture.points, now - capture.started if capture.active else 0)
                    preview["wave"] = wave.feedback
                    preview["draw"] = air.feedback
                    if faces is not None:
                        preview["faces"] = faces
                    if face_landmarker is not None:
                        preview["expression"] = expression
                        preview["gaze"] = gaze
                        preview["gaze_sampled"] = now - last_gaze >= GAZE_INTERVAL
                        if preview["gaze_sampled"]:
                            last_gaze = now
                    if object_detector is not None:
                        preview["object"] = detected_object
                    preview["hands"] = hands
                    preview["hand_tracking"] = True
                    preview["control_epoch"] = transport.epoch
                    preview["image"] = encode_camera_image(frame, cv2)
                    await transport.emit("POSE_FRAME", preview)
                if wave_match and transport.connected.is_set():
                    await transport.emit("GESTURE_RECOGNIZED",{**wave_match,"epoch":wave_epoch},wave_session)
                if drawing and transport.connected.is_set():
                    if "record" in drawing:
                        try:
                            drawn.add(drawing["record"], drawing["points"])
                            air.learn(drawn.records)
                        except (ValueError, OSError) as exc:
                            await transport.emit("GESTURE_REJECTED", {"reason": f"Could not save the taught shape: {exc}"[:200], "score": 0.0})
                        await publish_status(now, True)
                    elif drawing["accepted"] and commanding:
                        await transport.emit("GESTURE_RECOGNIZED", {**drawing, "epoch": wave_epoch}, wave_session)
                    elif not drawing["accepted"]:
                        await transport.emit("GESTURE_REJECTED", {"reason": drawing["reason"][:200], "score": float(drawing.get("score") or 0.0)})
                if tracker.started is not None or capture.active or now - last_status > 3:
                    await publish_status(now)

                if not args.no_preview:
                    display = cv2.flip(frame, 1)
                    h, w = display.shape[:2]
                    for a, b in CONNECTIONS:
                        if points and min(points[a]["visibility"], points[b]["visibility"]) >= 0.5:
                            pixel = lambda i: (int((1 - points[i]["x"]) * w), int(points[i]["y"] * h))
                            cv2.line(display, pixel(a), pixel(b), (171, 238, 219), 2)
                            cv2.circle(display, pixel(a), 4, (171, 238, 219), -1)
                    for hand in hands:
                        hand_pixel = lambda i: (int(hand["landmarks"][i]["x"] * w), int(hand["landmarks"][i]["y"] * h))
                        color = (220,210,80) if hand["id"] == "left" else (80,210,250)
                        for a,b in HAND_CONNECTIONS:
                            cv2.line(display, hand_pixel(a), hand_pixel(b), color, 2)
                        for i in range(21):
                            cv2.circle(display, hand_pixel(i), 3, color, -1)
                    cv2.putText(display, f"DentaVerse | {tracker.hand} wrist | {status} | {'calibrated' if tracker.calibrated else 'calibrate in browser'}", (15,25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (210,240,220), 1)
                    cv2.imshow("DentaVerse Pose - Q to close", display)
                    if cv2.waitKey(1) & 0xff == ord('q'):
                        break
                frame_count += 1
                if args.max_frames and frame_count >= args.max_frames:
                    break
                await asyncio.sleep(0)
    finally:
        for task in (face_id_task, yolo_task):
            if task is not None and not task.done():
                task.cancel()
        pending = [t for t in (face_id_task, yolo_task) if t is not None]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        if transport.connected.is_set():
            try:
                await transport.emit("TRACKING_STATUS", {"status": "offline"})
            except OSError:
                pass
        cam.release()
        if face_detector is not None:
            face_detector.close()
        if face_landmarker is not None:
            face_landmarker.close()
        if not args.no_preview:
            cv2.destroyAllWindows()
        network.cancel()
        await asyncio.gather(network, return_exceptions=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--model", default=str(ROOT / "models" / "pose_landmarker_lite.task"))
    parser.add_argument("--hand-model", default=str(ROOT / "models" / "hand_landmarker.task"))
    parser.add_argument("--templates", default=str(ROOT / "data" / "templates" / "gestures.json"))
    parser.add_argument("--drawn-templates", default=str(ROOT / "data" / "templates" / "air-drawing.json"))
    parser.add_argument("--face-model", default=str(ROOT / "models" / "blaze_face_short_range.tflite"))
    parser.add_argument("--expression-model", default=str(ROOT / "models" / "face_landmarker.task"),
        help="Also enables gaze: both reuse this one Face Landmarker instance")
    parser.add_argument("--face-id-detector", default=str(ROOT / "models" / "face_detection_yunet_2023mar.onnx"))
    parser.add_argument("--face-id-model", default=str(ROOT / "models" / "face_recognition_sface_2021dec.onnx"))
    parser.add_argument("--face-id-interval", type=float, default=0.4, help="Seconds between face identification samples")
    parser.add_argument("--yolo-model", default=str(ROOT / "models" / "yolov8n.pt"), help="Run tools/download_yolo_model.py first")
    parser.add_argument("--threshold", type=float, default=0.72, help="Initial hypothesis; evaluate using held-out captures")
    parser.add_argument("--no-preview", action="store_true", help="Send live video and coordinates to the browser without a native preview window")
    parser.add_argument("--max-frames", type=int, default=0, help="Optional bounded hardware diagnostic; zero runs until stopped")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass
    except ImportError as exc:
        raise SystemExit(f"Vision dependencies are incomplete: {exc}. Run powershell -File tools/setup.ps1 -WithVision and retry.") from exc


if __name__ == "__main__":
    main()
