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

export function useBrowserCamera() {
  const [status, setStatus] = useState("idle"); // idle | starting | running | error | stopped
  const [error, setError] = useState("");
  const stream = useRef(null);
  const socket = useRef(null);
  const landmarker = useRef(null);
  const video = useRef(null);
  const raf = useRef(null);
  const lastSent = useRef(0);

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
    video.current?.remove();
    video.current = null;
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
      video.current = document.createElement("video");
      video.current.srcObject = stream.current;
      video.current.muted = true;
      // iOS Safari refuses to decode a detached <video>, and without
      // playsInline it tries to present the camera stream fullscreen (and
      // can reject play() outright) instead of just feeding frames to
      // MediaPipe -- both show up as "the camera won't open" on a phone.
      video.current.playsInline = true;
      video.current.setAttribute("playsinline", "");
      video.current.style.cssText =
        "position:fixed;left:-9999px;top:-9999px;width:1px;height:1px;";
      document.body.appendChild(video.current);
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
      };
      raf.current = requestAnimationFrame(tick);
    } catch (exc) {
      setError(exc.message || "Could not start the browser camera");
      setStatus("error");
      stop();
    }
  }, [status, stop]);

  return { start, stop, status, error };
}
