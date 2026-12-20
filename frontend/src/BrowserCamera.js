import { useCallback, useRef, useState } from "react";
import { FilesetResolver, HandLandmarker } from "@mediapipe/tasks-vision";

const FRAME_INTERVAL_MS = 1000 / 15;

// Converts a MediaPipe Tasks-Vision HandLandmarkerResult into the same shape
// backend/workers/vision.py already builds from its own (local-machine) camera, so
// backend/browser_vision.py's validator and backend.hands.HandTracker treat it identically.
function toDetections(result) {
  const detections = [];
  for (let index = 0; index < result.landmarks.length; index++) {
    const category = result.handedness[index]?.[0];
    if (!category) continue;
    // MediaPipe's web HandLandmarker reports the handedness of the ON-SCREEN hand as seen by
    // the (unmirrored) camera; backend/workers/vision.py flips x and reports anatomical
    // handedness to match. Mirror the same way here for an identical left/right convention.
    const handedness = category.categoryName === "Left" ? "right" : "left";
    const landmarks = result.landmarks[index].map((p) => ({
      x: Math.max(-2, Math.min(3, 1 - p.x)),
      y: Math.max(-2, Math.min(3, p.y)),
      z: Math.max(-2, Math.min(2, p.z)),
    }));
    if (landmarks.length !== 21) continue;
    detections.push({ handedness, score: category.score, landmarks });
  }
  return detections;
}

// Same bone pairs PosePreview.jsx draws for the backend-camera hand skeleton,
// duplicated here since this overlay is drawn imperatively onto a plain
// <canvas> rather than through that component's SVG/React state.
const HAND_BONES = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [0, 17], [17, 18], [18, 19], [19, 20],
];

function drawHandOverlay(canvas, video, result) {
  if (!canvas || !video.videoWidth) return;
  if (canvas.width !== video.videoWidth || canvas.height !== video.videoHeight) {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
  }
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (const hand of result.landmarks) {
    ctx.strokeStyle = "#8ee06a";
    ctx.lineWidth = 3;
    ctx.beginPath();
    for (const [a, b] of HAND_BONES) {
      const p1 = hand[a], p2 = hand[b];
      ctx.moveTo(p1.x * canvas.width, p1.y * canvas.height);
      ctx.lineTo(p2.x * canvas.width, p2.y * canvas.height);
    }
    ctx.stroke();
    ctx.fillStyle = "#e9ffe0";
    for (const point of hand) {
      ctx.beginPath();
      ctx.arc(point.x * canvas.width, point.y * canvas.height, 3.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

export function useBrowserCamera() {
  const [status, setStatus] = useState("idle"); // idle | starting | running | error | stopped
  const [error, setError] = useState("");
  const stream = useRef(null);
  const socket = useRef(null);
  const landmarker = useRef(null);
  const video = useRef(null);
  // Rendered by the caller (CameraSetup) as the visible self-view video and
  // its hand-skeleton overlay. If the caller never mounts a <video ref>
  // (e.g. a test harness), start() falls back to an offscreen element so
  // tracking still works without a self-view.
  const videoRef = useRef(null);
  const overlayRef = useRef(null);
  const raf = useRef(null);
  const lastSent = useRef(0);
  const detached = useRef(false);

  const stop = useCallback(() => {
    if (raf.current) cancelAnimationFrame(raf.current);
    raf.current = null;
    if (socket.current) {
      try {
        socket.current.send(JSON.stringify({ type: "stop" }));
      } catch {
        /* already closing */
      }
      socket.current.close();
    }
    socket.current = null;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    if (video.current) {
      video.current.srcObject = null;
      if (detached.current) video.current.remove();
    }
    video.current = null;
    detached.current = false;
    const overlay = overlayRef.current;
    if (overlay) overlay.getContext("2d").clearRect(0, 0, overlay.width, overlay.height);
    setStatus("stopped");
  }, []);

  const start = useCallback(async () => {
    if (status === "starting" || status === "running") return;
    setStatus("starting");
    setError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setError(
        window.isSecureContext
          ? "This browser doesn't support camera access."
          : "Camera access needs a secure (https) connection.",
      );
      setStatus("error");
      return;
    }
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480 },
        audio: false,
      });
      if (videoRef.current) {
        video.current = videoRef.current;
      } else {
        video.current = document.createElement("video");
        video.current.style.cssText =
          "position:fixed;left:-9999px;top:-9999px;width:1px;height:1px;";
        document.body.appendChild(video.current);
        detached.current = true;
      }
      video.current.srcObject = stream.current;
      video.current.muted = true;
      // iOS Safari refuses to decode a detached <video>, and without
      // playsInline it tries to present the camera stream fullscreen (and
      // can reject play() outright) instead of just feeding frames to
      // MediaPipe -- both show up as "the camera won't open" on a phone.
      video.current.playsInline = true;
      video.current.setAttribute("playsinline", "");
      await video.current.play();

      if (!landmarker.current) {
        // These are ~20MB combined (WASM runtime + hand-landmark model) and
        // only fetched on first use -- on a phone's mobile data this can
        // take a long while with no sign anything is happening, which looks
        // exactly like "the camera won't open". Give it its own status so
        // the UI can say what it's actually waiting on.
        setStatus("loading-model");
        const files = await FilesetResolver.forVisionTasks("/wasm");
        landmarker.current = await HandLandmarker.createFromOptions(files, {
          baseOptions: { modelAssetPath: "/models/hand_landmarker.task" },
          runningMode: "VIDEO",
          numHands: 2,
          minHandDetectionConfidence: 0.65,
          minHandPresenceConfidence: 0.65,
          minTrackingConfidence: 0.65,
        });
        setStatus("starting");
      }

      const ws = new WebSocket(
        `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/camera`,
      );
      socket.current = ws;
      await new Promise((resolve, reject) => {
        ws.onopen = resolve;
        ws.onerror = () => reject(new Error("Could not reach the camera bridge"));
      });
      ws.onclose = () => setStatus((current) => (current === "starting" || current === "running" ? "stopped" : current));
      ws.onmessage = ({ data }) => {
        const message = JSON.parse(data);
        if (message.type === "error" || message.status === "rejected") {
          setError(message.error || "Camera bridge rejected a frame");
        }
      };
      setStatus("running");

      const tick = () => {
        raf.current = requestAnimationFrame(tick);
        const now = performance.now();
        if (now - lastSent.current < FRAME_INTERVAL_MS || ws.readyState !== WebSocket.OPEN) return;
        lastSent.current = now;
        const result = landmarker.current.detectForVideo(video.current, now);
        const detections = toDetections(result);
        const aspect = video.current.videoWidth / video.current.videoHeight || 4 / 3;
        ws.send(JSON.stringify({ type: "hand_frame", detections, aspect }));
        drawHandOverlay(overlayRef.current, video.current, result);
      };
      raf.current = requestAnimationFrame(tick);
    } catch (exc) {
      // Some mobile browsers throw a DOMException with an empty .message for
      // a camera permission rejection -- fall back to .name (e.g.
      // "NotAllowedError") so the button never reverts with no visible reason.
      setError(exc.message || exc.name || "Could not start the browser camera");
      setStatus("error");
      stop();
    }
  }, [status, stop]);

  return { start, stop, status, error, videoRef, overlayRef };
}
