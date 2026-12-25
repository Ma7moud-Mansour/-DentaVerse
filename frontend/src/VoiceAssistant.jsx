import { Camera, Check, Hand, Mic, MicOff, Sparkles } from "lucide-react";
import PosePreview from "./PosePreview";
import { useLanguage } from "./i18n.jsx";
import "./voice.css";

const LINK_PROBLEMS = ["key", "quota", "offline", "busy"];

function Captions({ assistant }) {
  const { learner, assistant: reply } = assistant.captions;
  if (!learner && !reply) return null;
  return (
    <div className="voice-captions" aria-live="polite" dir="auto">
      {learner && <p className="voice-learner">{learner}</p>}
      {reply && <p>{reply}</p>}
    </div>
  );
}

/** First screen for a new learner: allow the microphone, say hello, then show both hands. */
export function VoiceWelcome({ state, send, assistant }) {
  const { t } = useLanguage();
  const { stage } = state.assistant;
  const micReady = ["listening", "speaking"].includes(assistant.phase);
  const handCount = state.vision.pose?.hands?.length ?? 0;
  const greeted = stage !== "hello";
  const cameraOn = stage === "hands";
  const steps = [
    [Mic, t("voice.stepMic"), micReady],
    [Sparkles, t("voice.stepHello"), greeted],
    [Camera, t("voice.stepCamera"), cameraOn],
    [Hand, t("voice.stepHands"), false],
  ];
  const current = steps.findIndex(([, , done]) => !done);
  let title = t("voice.say"),
    lead = t("voice.sayLead");
  if (greeted) {
    title = t(`voice.${stage}`);
    lead = t(`voice.${stage}Lead`).replace("{count}", handCount);
  } else if (!micReady) {
    title = t(`voice.${assistant.phase}`);
    lead = t(`voice.${assistant.phase}Lead`);
  }
  return (
    <div className="phone-gate" role="dialog" aria-label={t("voice.title")}>
      <div className="gate-card voice-card">
        <ol className="voice-steps">
          {steps.map(([Icon, label, done], index) => (
            <li
              key={label}
              className={done ? "done" : index === current ? "current" : ""}
              aria-current={index === current ? "step" : undefined}
            >
              {done ? <Check size={15} /> : <Icon size={15} />} {label}
            </li>
          ))}
        </ol>
        {!cameraOn && (
          <span
            className={`voice-orb ${assistant.hearing ? "hearing" : ""} ${assistant.phase}`}
            aria-hidden="true"
          >
            {micReady || assistant.phase === "asking" ? (
              <Mic size={40} />
            ) : (
              <MicOff size={40} />
            )}
          </span>
        )}
        <h1 aria-live="polite">{title}</h1>
        <p className="gate-lead">{lead}</p>
        {cameraOn && (
          <div className="voice-camera">
            <PosePreview
              vision={state.vision}
              tracking={state.tracking}
              online={state.workers.vision}
            />
          </div>
        )}
        {LINK_PROBLEMS.includes(assistant.link) && (
          <p className="inline-error" role="status">
            {t(`voice.link.${assistant.link}`)}
          </p>
        )}
        <Captions assistant={assistant} />
        <div className="button-row voice-actions">
          {assistant.phase === "off" && (
            <button className="button" onClick={assistant.start}>
              <Mic size={16} /> {t("voice.turnOn")}
            </button>
          )}
          <button
            className="button secondary"
            onClick={() => {
              assistant.stop();
              send("assistant_skip");
            }}
          >
            {t("voice.skip")}
          </button>
        </div>
        <p className="voice-privacy">{t("voice.privacy")}</p>
      </div>
    </div>
  );
}

/** Header button and captions while working. */
export function VoiceAssistantButton({ assistant }) {
  const { t } = useLanguage();
  const problem = LINK_PROBLEMS.includes(assistant.link);
  const label = assistant.on ? t("voice.turnOff") : t("voice.turnOn");
  return (
    <div className="voice-dock">
      <button
        className={`mic-toggle ${assistant.active ? "listening" : ""}`}
        onClick={assistant.on ? assistant.stop : assistant.start}
        aria-pressed={assistant.on}
        aria-label={label}
        title={problem ? t(`voice.link.${assistant.link}`) : label}
      >
        {assistant.active ? <Mic size={16} /> : <MicOff size={16} />}
      </button>
      {assistant.on && (
        <div className="voice-popover">
          {problem && (
            <p className="voice-learner" role="status">
              {t(`voice.link.${assistant.link}`)}
            </p>
          )}
          {["tap", "denied"].includes(assistant.phase) && (
            <p className="voice-learner" role="status">
              {t(`voice.${assistant.phase}Lead`)}
            </p>
          )}
          <Captions assistant={assistant} />
        </div>
      )}
    </div>
  );
}
