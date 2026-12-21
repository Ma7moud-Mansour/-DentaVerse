import { useState } from "react";
import { ArrowRight, Camera, Check, ScanLine, Square } from "lucide-react";
import PosePreview from "./PosePreview";
import { useBrowserCamera } from "./BrowserCamera";
import { useLanguage } from "./i18n.jsx";

export default function CameraSetup({ state, send, onContinue }) {
  const { t } = useLanguage();
  const [camera, setCamera] = useState(0);
  const browserCamera = useBrowserCamera();
  const { vision } = state;
  const supported = Boolean(state.services);
  const service = state.services?.vision ?? { status: "stopped" };
  const active =
    state.workers.vision ||
    service.managed ||
    ["starting", "running", "stopping"].includes(service.status);
  const browserActive = ["starting", "loading-model", "running"].includes(browserCamera.status);
  const collecting = vision.calibration_status === "collecting";
  const ready = state.tracking === "ready" && vision.calibrated;
  return (
    <div className="setup-grid">
      <section className="camera-card">
        <div className="section-heading">
          <div className="eyebrow">{t("setup.liveTracking")}</div>
          <span className="tag dark">
            {service.status === "starting"
              ? "Starting camera…"
              : vision.pose?.hand_tracking
                ? `${vision.pose.hands.length}/2 hands detected`
                : state.workers.vision && state.tracking === "lost"
                  ? "Camera on · position your shoulders and wrist"
                  : state.tracking.replaceAll("_", " ")}
          </span>
        </div>
        <PosePreview
          vision={vision}
          tracking={state.tracking}
          online={state.workers.vision}
        />
        {browserActive && (
          <div className="self-view" aria-label="Your camera, mirrored, with detected hand points">
            <video
              ref={browserCamera.videoRef}
              className="self-view-video"
              autoPlay
              muted
              playsInline
            />
            <canvas ref={browserCamera.overlayRef} className="self-view-overlay" />
          </div>
        )}
        <p className="camera-caption">
          Live camera video with fingers and hand tracking, shown only in this
          local workspace.
          <br />
          Video is not recorded. Saving a gesture stores its coordinate path
          only.
        </p>
      </section>
      <section className="card setup-checks">
        <div className="eyebrow">Ready when you are</div>
        <h2>A good start</h2>
        <div className="camera-buttons">
          <button
            className="button"
            disabled={!supported || active || browserActive}
            onClick={browserCamera.start}
          >
            <Camera size={15} />
            {browserCamera.status === "loading-model"
              ? t("setup.loadingModel")
              : browserCamera.status === "starting"
                ? t("setup.starting")
                : t("setup.useDeviceCamera")}
          </button>
          <button
            className="button secondary"
            disabled={!browserActive}
            onClick={browserCamera.stop}
          >
            <Square size={13} />
            {t("setup.stopBrowserCamera")}
          </button>
        </div>
        <p className="hand-setup-help">
          Runs hand tracking in this browser tab, using this device's own
          camera — nothing is uploaded except the detected hand positions.
          Works from any device visiting this site, including the hosted
          demo. Supports hand controls; air-drawing gestures still need the
          local camera worker below.
        </p>
        {browserCamera.error && (
          <p className="inline-error" role="status">
            {browserCamera.error}
          </p>
        )}
        <details className="camera-advanced">
          <summary>Use a local Python camera worker instead</summary>
          <div className="camera-buttons">
            <button
              className="button secondary"
              disabled={!supported || active || browserActive}
              onClick={() => send("vision_start", { camera })}
            >
              <Camera size={15} />
              {service.status === "starting" ? "Starting…" : "Start camera"}
            </button>
            <button
              className="button secondary"
              disabled={!active || service.status === "stopping"}
              onClick={() => send("vision_stop")}
            >
              <Square size={13} />
              {service.status === "stopping" ? "Stopping…" : "Stop camera"}
            </button>
          </div>
          <label className="field-label">
            Camera
            <select
              aria-label="Camera device"
              value={camera}
              disabled={!supported || active}
              onChange={(event) => setCamera(Number(event.target.value))}
            >
              <option value={0}>Default camera</option>
              {[1, 2, 3, 4].map((value) => (
                <option key={value} value={value}>
                  Other camera {value}
                </option>
              ))}
            </select>
          </label>
          <p className="hand-setup-help">
            Needed only for body-tracked gesture mode (air-drawing, wrist-path
            captures). Requires the backend's own machine to have a camera.
          </p>
        </details>
        {vision.pose?.hand_tracking && (
          <ReadyLine
            checked={vision.pose.hands.length === 2}
            title="Both hands visible"
            text={`${vision.pose.hands.length}/2 hands detected · no hand calibration required`}
          />
        )}
        <ReadyLine
          checked={state.workers.vision}
          title="Camera connected"
          text="Ready to receive body points"
        />
        <ReadyLine
          checked={state.tracking === "ready"}
          title="Shoulders and wrist visible"
          text="Keep your chosen wrist inside the frame"
        />
        <ReadyLine
          checked={vision.calibrated}
          title="Stable position calibrated"
          text="Stand about an arm's length back, face the camera, and hold still for under 1 second — small sway is fine, just don't step or lean"
        />
        <label className="field-label">
          Preferred hand
          <select
            aria-label="Preferred hand"
            value={vision.dominant_hand}
            disabled={!supported || vision.capturing || collecting}
            onChange={(event) =>
              send("vision_hand", { hand: event.target.value })
            }
          >
            <option value="right">Right hand</option>
            <option value="left">Left hand</option>
          </select>
        </label>
        <button
          className="button secondary"
          onClick={() =>
            send("vision_calibrate", { hand: vision.dominant_hand })
          }
          disabled={
            !supported ||
            !state.workers.vision ||
            state.tracking !== "ready" ||
            collecting ||
            vision.capturing
          }
        >
          {collecting ? "Hold your position…" : "Calibrate position"}
          <ScanLine size={16} />
        </button>
        {collecting && (
          <div className="calibration-progress">
            <progress
              aria-label="Calibration progress"
              max="1"
              value={vision.calibration_progress || 0}
            />
            <small>
              Keep both shoulders and your {vision.dominant_hand} wrist
              visible. This only needs under 1 second of fairly still
              standing — if the bar keeps resetting to empty, step back so
              your whole upper body fits the frame, and try not to lean or
              shift weight. You have up to 15 seconds before it times out
              and needs a retry.
            </small>
          </div>
        )}
        <button
          className="button"
          disabled={!supported || !ready || collecting}
          onClick={() => {
            send("set_mode", { mode: "gesture" });
            onContinue();
          }}
        >
          {t("setup.continueGestures")}
          <ArrowRight size={16} />
        </button>
        <button
          className="button"
          disabled={
            !state.hand_control ||
            !state.workers.vision ||
            !vision.pose?.hand_tracking ||
            collecting
          }
          onClick={() => {
            send("set_mode", { mode: "hand" });
            send("navigate", {
              screen: state.session.isolated ? "workbench" : "atlas",
            });
          }}
        >
          {t("setup.continueHandControls")}
          <ArrowRight size={16} />
        </button>
        <button
          className="text-button"
          onClick={() => {
            send("set_mode", { mode: "manual" });
            onContinue();
          }}
        >
          {t("setup.continueMouse")}
        </button>
        {(vision.error || service.error) && (
          <p className="inline-error" role="status">
            {vision.error || service.error}
          </p>
        )}
        {!supported && (
          <p role="status">
            Restart the local server to enable the updated camera controls.
          </p>
        )}
      </section>
    </div>
  );
}

function ReadyLine({ checked, title, text }) {
  return (
    <div className="status-line">
      <span className={`check-icon ${checked ? "checked" : ""}`}>
        {checked ? <Check size={13} /> : "○"}
      </span>
      <div>
        <strong>{title}</strong>
        <small>{text}</small>
      </div>
    </div>
  );
}
