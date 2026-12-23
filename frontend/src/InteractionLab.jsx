import { useEffect, useState } from "react";
import {
  Activity,
  ScanLine,
  Eye,
  Check,
  X,
  Circle,
  Sparkles,
} from "lucide-react";

const SHAPES = [
  ["V", "Confirm / read"],
  ["circle", "Next tissue"],
  ["Z", "Pause"],
];
export default function InteractionLab({
  state,
  send,
  connected,
  lang = "en",
  onOpenChange,
}) {
  const ar = lang === "ar";
  const [open, setOpen] = useState(false),
    [heat, setHeat] = useState(false);
  useEffect(() => {
    onOpenChange?.(open);
  }, [open, onOpenChange]);
  useEffect(() => () => onOpenChange?.(false), [onOpenChange]);
  const c = state.capabilities || {},
    capture = state.object_control || {},
    gaze = state.screen_gaze || {};
  const object = state.object;
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, []);
  const fresh =
    state.workers.vision &&
    now / 1000 - (state.vision.pose?.timestamp || 0) < 1.8;
  useEffect(() => {
    if (!gaze.ready) return;
    const update = () => {
      const r = document
        .querySelector(".specimen-stage")
        ?.getBoundingClientRect();
      if (!r || r.width < 1 || r.height < 1) return;
      const region = {
        left: Math.max(0, r.left / innerWidth),
        right: Math.min(1, r.right / innerWidth),
        top: Math.max(0, r.top / innerHeight),
        bottom: Math.min(1, r.bottom / innerHeight),
      };
      if (region.right > region.left && region.bottom > region.top)
        send("gaze_region", region, true);
    };
    update();
    window.addEventListener("scroll", update, true);
    const resize = () => send("gaze_calibration_reset");
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("scroll", update, true);
      window.removeEventListener("resize", resize);
    };
  }, [gaze.ready, state.session.screen, open, send]);
  useEffect(() => {
    if (!gaze.active) return;
    const key = (e) => {
      if (e.key === "Tab") {
        const buttons = [
          ...document.querySelectorAll(
            ".gaze-calibration button:not([disabled])",
          ),
        ];
        const i = buttons.indexOf(document.activeElement);
        e.preventDefault();
        buttons[
          (i + (e.shiftKey ? buttons.length - 1 : 1)) % buttons.length
        ]?.focus();
        return;
      }
      if (e.target?.classList?.contains("text-button") && e.code === "Space")
        return;
      if (e.code === "Space" && !e.repeat) {
        e.preventDefault();
        if (!gaze.collecting) send("gaze_calibration_collect");
      }
      if (e.key === "Escape") send("gaze_calibration_cancel");
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [gaze.active, gaze.collecting, send]);
  const active = state.session.screen === "workbench" && !state.session.paused;
  const progress = Object.values(c).filter((v) => v === true).length;
  return (
    <>
      <button
        className="lab-launch"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls="interaction-lab"
      >
        <Sparkles size={17} />
        <span>{ar ? "مختبر التفاعل" : "Interaction lab"}</span>
        <small>
          {progress}/4 {ar ? "حساسات" : "sensors"}
        </small>
      </button>
      {open && (
        <aside
          className="interaction-lab"
          id="interaction-lab"
          aria-label={ar ? "مختبر التفاعل" : "Interaction lab"}
        >
          <div className="lab-heading">
            <div>
              <span className="eyebrow">DENTAVERSE / LIVE</span>
              <h2>{ar ? "مختبر التفاعل" : "Interaction lab"}</h2>
            </div>
            <button
              aria-label={ar ? "إغلاق مختبر التفاعل" : "Close interaction lab"}
              onClick={() => setOpen(false)}
            >
              <X size={20} />
            </button>
          </div>
          <p className="lab-intro">
            {ar
              ? "تابع إشارات الكاميرا أثناء الجلسة."
              : "A closer look at the signals shaping your workspace."}
          </p>
          <div className="lab-sensors">
            {[
              ["yolo", ar ? "تتبّع الأجسام" : "Object tracking"],
              ["face_id", ar ? "تعرّف الوجه" : "Face identification"],
              ["expression", ar ? "تعبيرات الوجه" : "Facial expression"],
              ["gaze", ar ? "اتجاه النظر" : "Gaze direction"],
            ].map(([key, name]) => (
              <div key={key}>
                <span className={`lab-dot ${c[key] && fresh ? "on" : ""}`} />
                <span>{name}</span>
                <small>
                  {c[key] && fresh
                    ? ar
                      ? "نشط"
                      : "Live"
                    : ar
                      ? "غير نشط"
                      : "Not active"}
                </small>
              </div>
            ))}
          </div>
          {!fresh && (
            <p className="lab-note">
              {ar
                ? "شغّل كاميرا الكمبيوتر من إعداد الجلسة. كاميرا المتصفح تتبع اليدين فقط."
                : "Start the desktop camera in Session setup. Browser camera mode currently supplies hands only."}
            </p>
          )}
          <section className="lab-section">
            <div className="lab-section-title">
              <ScanLine size={19} />
              <h3>
                {ar ? "تحكّم بحركة جسم" : "Move an object. Make a command."}
              </h3>
              <span>$1</span>
            </div>
            <p>
              {ar
                ? "أظهر كوبًا أو زجاجة أو كتابًا وسجّل شكلًا ثم كرره بالجسم نفسه."
                : "Show a cup, bottle or book. Teach a shape, then draw it again with the same object."}
            </p>
            <div className="lab-target">
              {fresh && object ? (
                <>
                  <strong>{object.label}</strong>
                  <span>
                    Track {object.track_id} ·{" "}
                    {Math.round(object.confidence * 100)}%
                  </span>
                </>
              ) : (
                <>
                  <strong>{ar ? "في انتظار جسم" : "Waiting for a prop"}</strong>
                  <span>
                    {ar
                      ? "أظهر الجسم بالكامل"
                      : "Keep the object fully in view"}
                  </span>
                </>
              )}
            </div>
            <div className="shape-grid">
              {SHAPES.map(([name, label]) => (
                <button
                  key={name}
                  disabled={
                    !connected || !fresh || !object || capture.capturing
                  }
                  onClick={() => send("object_template_record", { name })}
                >
                  <b>{name === "circle" ? "○" : name}</b>
                  <span>
                    {ar ? "سجّل" : "Teach"} {name}
                    <small>
                      {ar
                        ? {
                            circle: "الطبقة التالية",
                            V: "تأكيد أو قراءة",
                            Z: "إيقاف",
                          }[name]
                        : label}{" "}
                      · {capture.counts?.[name] || 0} {ar ? "محفوظ" : "saved"}
                    </small>
                  </span>
                </button>
              ))}
            </div>
            {capture.capturing ? (
              <>
                <p className="lab-recording" role="status">
                  <span className="lab-dot on" />
                  {capture.name
                    ? `Teaching ${capture.name}`
                    : ar
                      ? "تسجيل أمر"
                      : "Recording a command"}{" "}
                  · {capture.points} points
                </p>
                <div className="button-row">
                  <button
                    className="button"
                    onClick={() => send("object_capture_stop")}
                  >
                    {capture.name
                      ? ar
                        ? "حفظ القالب"
                        : "Save template"
                      : ar
                        ? "إنهاء وتطبيق"
                        : "Finish & apply"}
                  </button>
                  <button
                    className="text-button"
                    onClick={() => send("object_capture_cancel")}
                  >
                    {ar ? "إلغاء التسجيل" : "Cancel capture"}
                  </button>
                </div>
              </>
            ) : (
              <button
                className="button lab-wide"
                disabled={
                  !connected ||
                  !fresh ||
                  !object ||
                  !active ||
                  !Object.values(capture.counts || {}).some(Boolean)
                }
                onClick={() => send("object_capture_start")}
              >
                {ar ? "تعرّف على حركة الجسم" : "Recognize object movement"}{" "}
                <Activity size={16} />
              </button>
            )}
            {!active && (
              <small>
                {ar
                  ? "افتح عينة لتنفيذ الأوامر. يمكنك تسجيل القوالب هنا أولًا."
                  : "Open a specimen to apply a command. You can teach templates here first."}
              </small>
            )}
            {capture.error && (
              <p className="lab-note" role="alert">
                {capture.error}
              </p>
            )}
            {state.last_gesture?.source === "object" && (
              <p className="lab-result" role="status">
                {state.last_gesture.reason ||
                  `${state.last_gesture.name} · ${state.last_gesture.effect || "Recognized"} · $1 ${state.last_gesture.score.toFixed(2)}`}
              </p>
            )}
          </section>
          <section className="lab-section">
            <div className="lab-section-title">
              <Eye size={19} />
              <h3>{ar ? "تتبّع النظر" : "Attention, made visible."}</h3>
            </div>
            <p>
              {ar
                ? "عاير تسع نقاط لتقدير موضع النظر على الشاشة. ثبّت رأسك وأعد المعايرة بعد تحريك الكاميرا."
                : "Calibrate nine targets to estimate where you look on this window. Keep your head still; recalibrate after moving the camera."}
            </p>
            <div className="button-row">
              <button
                className="button secondary"
                disabled={!connected || !c.gaze || !fresh}
                onClick={() => {
                  setHeat(false);
                  send("gaze_calibration_start");
                }}
              >
                {gaze.ready
                  ? ar
                    ? "إعادة المعايرة"
                    : "Recalibrate gaze"
                  : ar
                    ? "معايرة النظر"
                    : "Calibrate gaze"}
              </button>
              <button
                className="text-button"
                disabled={!gaze.ready}
                aria-pressed={heat}
                onClick={() => setHeat((v) => !v)}
              >
                {heat
                  ? ar
                    ? "إخفاء الخريطة"
                    : "Hide heatmap"
                  : ar
                    ? "عرض خريطة النظر"
                    : "Show screen heatmap"}
              </button>
            </div>
            {gaze.ready && (
              <p className="lab-result">
                <Check size={14} /> Calibrated · fit error{" "}
                {Math.round(gaze.rmse * 100)}% of window
                <br />
                <small>
                  {ar
                    ? "خطأ المعايرة لا يقيس الدقة بشكل مستقل. موضع النظر تقديري."
                    : "Fit error is not independent accuracy. Webcam gaze is an estimate."}
                </small>
              </p>
            )}
            {gaze.error && (
              <p className="lab-note" role="alert">
                {gaze.error}
              </p>
            )}
            {gaze.heatmap?.distracted && fresh && (
              <p className="lab-note" role="status">
                {ar
                  ? "ابتعد نظرك عن العينة. ارجع إلى منطقة العمل عندما تكون مستعدًا."
                  : "Your gaze has been away from the specimen. Return to the highlighted work area when ready."}
              </p>
            )}
            <small>
              {ar
                ? "البنفسجي كثافة منخفضة والمرجاني كثافة عالية لآخر ١٢ ثانية دون تسجيل فيديو."
                : "Heatmap: purple is low density, coral is high density. Last 12 seconds; no camera recording."}
            </small>
          </section>
          <section className="lab-note">
            <strong>{ar ? "دليل العرض" : "Ready for your presentation"}</strong>
            <p>
              {ar
                ? "ابدأ بالكاميرا والوجه ثم افحص السن وجرّب الواقع المعزز والإيماءات والتعبيرات ومعايرة النظر."
                : "Desktop camera → Face ID → inspect a tooth → AR → $1 object / wrist gestures → emotion adaptation → calibrated attention."}
            </p>
            <a href="/api/demo-guide" target="_blank" rel="noreferrer">
              {ar ? "افتح دليل العرض" : "Open the demonstration guide ↗"}
            </a>
          </section>
        </aside>
      )}
      {heat && gaze.ready && fresh && (
        <div className="screen-gaze-overlay" aria-hidden="true">
          <div className="screen-gaze-grid">
            {gaze.heatmap?.grid.map((v, i) => (
              <span
                key={i}
                style={{
                  opacity: v * 0.5,
                  background: v > 0.6 ? "#ef735e" : "#8871ca",
                }}
              />
            ))}
          </div>
          {gaze.point && (
            <i
              style={{
                left: `${gaze.point.x * 100}%`,
                top: `${gaze.point.y * 100}%`,
              }}
            />
          )}
          <label>
            {ar
              ? "تقدير النظر على الشاشة من كثافة منخفضة إلى مرتفعة"
              : "ESTIMATED SCREEN ATTENTION · LOW → HIGH DENSITY"}
          </label>
        </div>
      )}
      {gaze.active && (
        <div
          className="gaze-calibration"
          role="dialog"
          aria-modal="true"
          aria-label="Gaze calibration"
        >
          <div className="gaze-instructions">
            <span className="eyebrow">CALIBRATION / {gaze.index + 1} OF 9</span>
            <h2>
              {ar ? "انظر إلى النقطة المرجانية" : "Look at the coral target."}
            </h2>
            <p>
              {ar
                ? "ثبّت رأسك واضغط مسافة أو انقر على النقطة واستمر بالنظر حتى تتحرك."
                : "Keep your head still. Press Space or click the target, then keep looking until it moves."}
            </p>
            <button
              className="text-button"
              onClick={() => send("gaze_calibration_cancel")}
            >
              {ar ? "إلغاء المعايرة (Esc)" : "Cancel calibration (Esc)"}
            </button>
            {gaze.error && <p role="alert">{gaze.error}</p>}
          </div>
          <button
            autoFocus
            className={`gaze-target ${gaze.collecting ? "collecting" : ""}`}
            disabled={!connected || gaze.collecting}
            style={{
              left: `${gaze.target[0] * 100}%`,
              top: `${gaze.target[1] * 100}%`,
            }}
            onClick={() => send("gaze_calibration_collect")}
            aria-label={`Capture gaze target ${gaze.index + 1}`}
          >
            <span />
          </button>
          <div className="gaze-progress">
            {Array.from({ length: 9 }, (_, i) => (
              <i key={i} className={i < gaze.index ? "done" : ""} />
            ))}
          </div>
        </div>
      )}
    </>
  );
}
