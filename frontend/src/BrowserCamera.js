import { useCallback, useEffect, useRef, useState } from "react";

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
  const [status, setStatus] = useState("idle"); // idle | starting | loading-model | running | error | stopped
  const [error, setError] = useState("");
  const stream = useRef(null);
  const socket = useRef(null);
  const landmarker = useRef(null);
  // Persistent off-screen <video> owned by the hook so MediaPipe continues decoding
  // across screen navigation (including on iOS Safari, which pauses detached videos).
  const sourceVideo = useRef(null);
  // Optional visible self-view <video> and hand-skeleton <canvas> mounted by CameraSetup.
  const selfViewVideo = useRef(null);
  const overlayRef = useRef(null);
  const raf = useRef(null);
  const lastSent = useRef(0);
  const runId = useRef(0);

  const attachSelfView = useCallback((node) => {
    if (selfViewVideo.current && selfViewVideo.current !== node) {
      selfViewVideo.current.srcObject = null;
    }
    selfViewVideo.current = node;
    if (node && stream.current) {
      node.srcObject = stream.current;
      node.muted = true;
      node.playsInline = true;
      node.setAttribute("playsinline", "");
      node.play?.().catch(() => {});
    }
  }, []);

  const cleanup = useCallback((nextStatus = "stopped") => {
    runId.current += 1;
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
    if (selfViewVideo.current) {
      selfViewVideo.current.srcObject = null;
    }
    if (sourceVideo.current) {
      sourceVideo.current.srcObject = null;
      sourceVideo.current.remove();
      sourceVideo.current = null;
    }
    const overlay = overlayRef.current;
    if (overlay) {
      overlay.getContext("2d")?.clearRect(0, 0, overlay.width, overlay.height);
    }
    setStatus(typeof nextStatus === "string" ? nextStatus : "stopped");
  }, []);

  const stop = useCallback(
    (nextStatus) => cleanup(typeof nextStatus === "string" ? nextStatus : "stopped"),
    [cleanup],
  );

  useEffect(() => () => cleanup("stopped"), [cleanup]);

  const start = useCallback(async () => {
    if (["starting", "loading-model", "running"].includes(status)) return;
    const currentRun = ++runId.current;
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
      const mediaStream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480 },
        audio: false,
      });
      if (runId.current !== currentRun) {
        mediaStream.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = mediaStream;

      const hiddenVideo = document.createElement("video");
      hiddenVideo.style.cssText =
        "position:fixed;left:-9999px;top:-9999px;width:1px;height:1px;opacity:0;pointer-events:none;";
      hiddenVideo.srcObject = mediaStream;
      hiddenVideo.muted = true;
      // iOS Safari refuses to decode a detached <video>, and without
      // playsInline it tries to present the camera stream fullscreen (and
      // can reject play() outright) instead of just feeding frames to
      // MediaPipe -- both show up as "the camera won't open" on a phone.
      hiddenVideo.playsInline = true;
      hiddenVideo.setAttribute("playsinline", "");
      document.body.appendChild(hiddenVideo);
      sourceVideo.current = hiddenVideo;
      await hiddenVideo.play();
      if (runId.current !== currentRun) return;

      if (selfViewVideo.current) {
        selfViewVideo.current.srcObject = mediaStream;
        selfViewVideo.current.muted = true;
        selfViewVideo.current.playsInline = true;
        selfViewVideo.current.setAttribute("playsinline", "");
        selfViewVideo.current.play?.().catch(() => {});
      }

      if (!landmarker.current) {
        // Dynamically import @mediapipe/tasks-vision so it stays out of the
        // initial Studio bundle until the user actually starts browser camera tracking.
        // These assets are ~20MB combined (WASM runtime + hand-landmark model) and
        // only fetched on first use -- give it its own status so the UI explains the wait.
        setStatus("loading-model");
        const { FilesetResolver, HandLandmarker } = await import("@mediapipe/tasks-vision");
        if (runId.current !== currentRun) return;
        const files = await FilesetResolver.forVisionTasks("/wasm");
        if (runId.current !== currentRun) return;
        landmarker.current = await HandLandmarker.createFromOptions(files, {
          baseOptions: { modelAssetPath: "/models/hand_landmarker.task" },
          runningMode: "VIDEO",
          numHands: 2,
          minHandDetectionConfidence: 0.65,
          minHandPresenceConfidence: 0.65,
          minTrackingConfidence: 0.65,
        });
        if (runId.current !== currentRun) return;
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
      if (runId.current !== currentRun) {
        ws.close();
        return;
      }
      ws.onclose = () =>
        setStatus((current) =>
          ["starting", "loading-model", "running"].includes(current) ? "stopped" : current,
        );
      ws.onmessage = ({ data }) => {
        const message = JSON.parse(data);
        if (message.type === "error" || message.status === "rejected") {
          setError(message.error || "Camera bridge rejected a frame");
        }
      };
      setStatus("running");

      const tick = () => {
        if (runId.current !== currentRun) return;
        raf.current = requestAnimationFrame(tick);
        const now = performance.now();
        if (now - lastSent.current < FRAME_INTERVAL_MS || ws.readyState !== WebSocket.OPEN) return;
        const activeVideo = sourceVideo.current;
        if (!activeVideo || !activeVideo.videoWidth) return;
        lastSent.current = now;
        const result = landmarker.current.detectForVideo(activeVideo, now);
        const detections = toDetections(result);
        const aspect = activeVideo.videoWidth / activeVideo.videoHeight || 4 / 3;
        ws.send(JSON.stringify({ type: "hand_frame", detections, aspect }));
        drawHandOverlay(overlayRef.current, activeVideo, result);
      };
      raf.current = requestAnimationFrame(tick);
    } catch (exc) {
      if (runId.current !== currentRun) return;
      // Some mobile browsers throw a DOMException with an empty .message for
      // a camera permission rejection -- fall back to .name (e.g.
      // "NotAllowedError") so the button never reverts with no visible reason.
      setError(exc.message || exc.name || "Could not start the browser camera");
      cleanup("error");
    }
  }, [status, cleanup]);

  return {
    start,
    stop,
    status,
    error,
    videoRef: attachSelfView,
    attachSelfView,
    overlayRef,
  };
}
