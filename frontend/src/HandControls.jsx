import { Camera, Hand, MousePointer2, RotateCw } from "lucide-react";
import { useLanguage } from "./i18n.jsx";

const WAVE_MESSAGES = {
  disabled: "Enable live hand controls and resume to wave.",
  missing: "Show your right palm to the camera.",
  partial: "Keep your whole right palm and fingertips in view.",
  open: "Open your right palm and release the pinch.",
  ready: "Ready · wave your right palm side to side twice.",
  tracking: "Reading your wave",
  cooldown: "Hold your open palm still briefly before the next wave.",
  matched: "Wave matched · switching instrument.",
  retry: "Try two clear side-to-side sweeps with your palm open.",
};

export default function HandControls({ state, send, blocked, go }) {
  const { t } = useLanguage();
  const active = state.session.mode === "hand";
  const ready = state.workers.vision && state.vision.pose?.hand_tracking;
  const objectActive = state.session.mode === "object";
  const objectReady = state.workers.vision && state.vision.pose?.object_sensing;
  const wave = state.vision.pose?.wave;
  return (
    <section
      className={`hand-controls ${active ? "hand-controls-active" : ""}`}
      aria-label="Hand controls"
    >
      <strong>{t("hand.heading")}</strong>
      {!state.workers.vision && (
        <button
          className="button secondary"
          disabled={blocked}
          onClick={() => go?.("setup")}
        >
          <Camera size={14} />
          {t("hand.startCamera")}
        </button>
      )}
      <button
        className="button"
        disabled={blocked || !state.hand_control || (!active && !ready)}
        onClick={() => send("set_mode", { mode: active ? "manual" : "hand" })}
      >
        {active ? <MousePointer2 size={14} /> : <Hand size={14} />}{" "}
        {active ? t("hand.useMouse") : t("hand.enableHand")}
      </button>
      <button
        className="button secondary"
        disabled={blocked || !state.vision.pose || (!objectActive && !objectReady)}
        onClick={() =>
          send("set_mode", { mode: objectActive ? "manual" : "object" })
        }
      >
        {objectActive ? <MousePointer2 size={14} /> : <RotateCw size={14} />}{" "}
        {objectActive
          ? "Use mouse/hand instead"
          : "Rotate with a tracked physical object"}
      </button>
      {objectActive && (
        <p
          className="hand-control-feedback"
          role="status"
          aria-label="Object rotation feedback"
        >
          {state.object_rotate?.message}
        </p>
      )}
      <p
        className="hand-control-feedback"
        role="status"
        aria-label="Hand control feedback"
      >
        {active
          ? state.hand_control?.message
          : t("hand.promptEnable")}
      </p>
      {active && state.warning?.available && state.warning.level !== "safe" && (
        <p
          className={`warning-banner warning-${state.warning.level}`}
          role="alert"
          aria-label="Proximity warning"
        >
          {state.warning.message}
        </p>
      )}
      {active && state.session.tool !== "hand" && (
        <div className="hand-roles">
          <span>
            <b>
              {state.session.hand_swap ? "Left · instrument" : "Left · tooth"}
            </b>
            {state.hand_control?.roles?.left || "Open palm to rearm"}
          </span>
          <span>
            <b>
              {state.session.hand_swap
                ? "Right · tooth"
                : "Right · instrument"}
            </b>
            {state.hand_control?.roles?.right || "Open palm to rearm"}
          </span>
          <small>
            {state.session.hand_swap
              ? "Right fist: tooth · Left grip/pinch: instrument · Both pinches: zoom"
              : "Left fist: tooth · Right grip/pinch: instrument · Both pinches: zoom"}
          </small>
          <label className="warning-mode-picker">
            {t("hand.boundaryWarnings")}
            <select
              value={state.warning?.mode || "distance"}
              onChange={(event) =>
                send("warning_mode", { mode: event.target.value })
              }
            >
              <option value="off">{t("hand.warningOff")}</option>
              <option value="distance">{t("hand.warningDistance")}</option>
              <option value="predictive">{t("hand.warningPredictive")}</option>
            </select>
          </label>
        </div>
      )}
      {(() => {
        const swapped = state.session.hand_swap ?? false;
        const natural = state.session.virtual_hand ?? false;
        const rotateHand = swapped ? "right" : "left";
        const toolHand = swapped ? "left" : "right";
        return (
          <details open={!active}>
            <summary>{t("hand.gesturesSummary")}</summary>
            <ul>
              <li>
                <b>{rotateHand === "left" ? "Left" : "Right"} hand:</b> {natural
                  ? "it appears beside the tooth. Bring it close until the tooth lights up, close your hand to hold it, and the tooth turns with your hand. Open to let go; hold again to turn further."
                  : "a fist rotates the tooth. Depth on this hand does not zoom."}
              </li>
              <li>
                <b>Instrument XYZ ({toolHand} hand):</b> move right/left
                or up/down; reach toward the screen to push the instrument in,
                pull back to bring it nearer. It turns with your hand: tilt,
                twist or flip your palm and the instrument does the same.
              </li>
              <li>
                <b>Change instrument</b> (local Python camera worker only —
                not the simple browser camera): wave your open right palm
                quickly side to side, twice, roughly chest-height and flat
                toward the camera, without moving it closer or further away
                mid-wave. One wave cycles No instrument → Mirror → Explorer →
                Probe → No instrument. Hold still briefly before another wave.
              </li>
              <li>
                <b>Zoom, with or without a tool selected:</b> pinch thumb and
                index together on BOTH hands at the same time, hold the
                pinch, then move your hands apart to zoom in or bring them
                closer together to zoom out. Tooth and instrument movement
                stop during zoom. Open both palms before grabbing again. If
                it keeps missing, use the Zoom slider under "Fine view
                controls" instead — it works in hand mode too.
              </li>
              <li>
                <b>Click a button or menu</b> (outside the 3D specimen): move
                your preferred palm to steer the on-screen pointer, then pinch
                thumb and index finger together to click — the same pinch
                anywhere else on the site.
              </li>
            </ul>
            <small>
              Open your hand to release. After tracking loss, open that hand
              before grabbing again. Camera depth is relative, not a physical
              measurement.
            </small>
            <label className="wave-toggle">
              <input
                type="checkbox"
                aria-label="Hold the tooth with a virtual hand"
                checked={natural}
                disabled={blocked}
                onChange={(e) =>
                  send("virtual_hand", { enabled: e.target.checked })
                }
              />
              {t("hand.virtual")}
            </label>
            <label className="wave-toggle">
              <input
                type="checkbox"
                aria-label="Swap which hand rotates the tooth"
                checked={swapped}
                disabled={blocked}
                onChange={(e) =>
                  send("hand_swap", { enabled: e.target.checked })
                }
              />
              Left-handed mode (right hand rotates the tooth, left holds the
              instrument)
            </label>
          </details>
        );
      })()}
      <label className="wave-toggle">
        <input
          type="checkbox"
          aria-label="Pause the session when you step away from the camera"
          checked={state.session.away_pause_enabled ?? true}
          disabled={blocked}
          onChange={(e) =>
            send("away_pause_enabled", { enabled: e.target.checked })
          }
        />
        {t("hand.pauseWhenAway")}
      </label>
      {active && (
        <label className="wave-toggle">
          <input
            type="checkbox"
            aria-label="Right-hand wave switches instruments"
            checked={state.session.wave_enabled ?? true}
            disabled={blocked}
            onChange={(e) =>
              send("wave_enabled", { enabled: e.target.checked })
            }
          />
          {t("hand.waveSwitches")}
        </label>
      )}
      {active && state.session.wave_enabled && (
        <p
          className="hand-control-feedback"
          role="status"
          aria-label="Wave recognition feedback"
          data-wave-phase={
            state.session.paused ? "paused" : (wave?.phase ?? "missing")
          }
        >
          DollarPy ·{" "}
          {state.session.paused
            ? "Resume the session to wave."
            : (WAVE_MESSAGES[wave?.phase] ?? "Waiting for the camera update…")}
          {!state.session.paused &&
            wave?.phase === "tracking" &&
            ` · ${wave.turns}/2 direction changes`}
        </p>
      )}
      {active && (
        <label className="range-label">
          {t("hand.sensitivity")} ·{" "}
          {Math.round((state.session.hand_response ?? 0.55) * 100)}%
          <input
            type="range"
            min="0.25"
            max="1.25"
            step="0.05"
            aria-label="Hand movement sensitivity"
            value={state.session.hand_response ?? 0.55}
            disabled={blocked}
            onChange={(e) =>
              send("hand_response", { value: Number(e.target.value) })
            }
          />
        </label>
      )}
    </section>
  );
}
