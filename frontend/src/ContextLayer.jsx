import { useEffect, useRef, useState } from "react";
import {
  Bluetooth,
  Coffee,
  Eye,
  EyeOff,
  Lock,
  Moon,
  Ruler,
  Sun,
  Sunrise,
  Sunset,
  Users,
  Volume2,
  VolumeX,
  ScanFace,
  LogOut,
  Smile,
  Frown,
  Meh,
  Annoyed,
  Zap,
} from "lucide-react";

export const MOODS = {
  neutral: { icon: Meh, label: "Neutral" },
  happy: { icon: Smile, label: "Happy" },
  surprised: { icon: Zap, label: "Surprised" },
  confused: { icon: Annoyed, label: "Confused" },
  sad: { icon: Frown, label: "Down" },
  tired: { icon: Coffee, label: "Tired" },
};

const PERIOD_ICON = { morning: Sunrise, afternoon: Sun, evening: Sunset, night: Moon };
const LEVEL_LABEL = {
  beginner: "Beginner",
  experienced: "Experienced",
  demonstrator: "Demonstrator",
};

/** Live chips showing what the system currently senses and why the interface looks as it does. */
export function ContextBar({ state, send }) {
  const c = state.context ?? {};
  const time = state.content.time;
  const TimeIcon = PERIOD_ICON[time?.period] ?? Sun;
  const linked = state.identity_source === "bluetooth";
  const byFace = state.identity_source === "face";
  const chips = [
    {
      key: "time",
      icon: TimeIcon,
      text: time ? `${time.period[0].toUpperCase()}${time.period.slice(1)}` : "",
      title: time?.suggestion,
    },
    {
      key: "who",
      icon: linked ? Bluetooth : byFace ? ScanFace : Eye,
      text:
        state.profile.id === "guest"
          ? "Guest"
          : byFace
            ? `${state.profile.name} · Face ID`
            : linked
              ? `${state.profile.name} · ${LEVEL_LABEL[state.profile.level]}`
            : state.profile.name,
      title: linked
        ? `Identified by ${state.profile.device_name || "phone"} over Bluetooth`
        : byFace
          ? "Identified by face"
          : "Not identified by a phone or face",
      on: linked || byFace,
    },
  ];
  if (c.sensing) {
    chips.push(
      {
        key: "presence",
        icon: c.presence === "away" ? EyeOff : Eye,
        text: c.presence === "away" ? "Away" : "Present",
        on: c.presence === "present",
      },
      {
        key: "people",
        icon: Users,
        text: `${c.people} ${c.people === 1 ? "person" : "people"}`,
        on: c.audience,
        title: c.audience ? "Presentation mode" : undefined,
      },
    );
    if (c.emotion && MOODS[c.emotion.label])
      chips.push({
        key: "mood",
        icon: MOODS[c.emotion.label].icon,
        text: MOODS[c.emotion.label].label,
        title: "Facial expression read from the camera (blendshape scores only, no image kept)",
        on: c.emotion.label !== "neutral",
        warn: ["confused", "tired", "sad"].includes(c.emotion.label),
      });
    if (c.distance_cm)
      chips.push({
        key: "distance",
        icon: Ruler,
        text: `≈${c.distance_cm} cm · ${c.zone}`,
        title: "Estimated from your face size; text scales with distance",
      });
  }
  if (state.locked)
    chips.push({ key: "lock", icon: Lock, text: "Locked", on: true, warn: true });
  return (
    <div className="context-bar" aria-label="Sensed context">
      {chips.map(({ key, icon: Icon, text, title, on, warn }) => (
        <span
          key={key}
          className={`context-chip ${on ? "on" : ""} ${warn ? "warn" : ""}`}
          title={title}
        >
          <Icon size={13} />
          {text}
        </span>
      ))}
      {send && (linked || byFace) && (
        <button
          type="button"
          className="context-chip signout-chip"
          title={byFace ? "Sign out (step away from the camera before your face signs in again)" : "Sign out (your phone must leave before it signs in again)"}
          onClick={() => send("sign_out", { confirm: true })}
        >
          <LogOut size={13} /> Sign out
        </button>
      )}
    </div>
  );
}

/** Context banners: audience, distance, fatigue and lock. */
export function ContextBanners({ state, send }) {
  const banners = state.content.adapt?.banners ?? [];
  if (!banners.length) return null;
  return (
    <div className="context-banners">
      {banners.map((banner) => (
        <div key={banner.kind} className={`context-banner ${banner.kind} ${banner.mood ? `mood-${banner.mood}` : ""}`} role="status">
          {banner.kind === "emotion" ? (() => { const Icon = MOODS[banner.mood]?.icon ?? Meh; return <Icon size={17} />; })() : banner.kind === "fatigue" ? <Coffee size={17} /> : banner.kind === "locked" ? <Lock size={17} /> : banner.kind === "audience" ? <Users size={17} /> : <Ruler size={17} />}
          <span>{banner.text}</span>
          {banner.kind === "fatigue" && (
            <span className="banner-actions">
              <button onClick={() => send("dismiss_fatigue", { rest: true })}>Take a break</button>
              <button onClick={() => send("dismiss_fatigue", { rest: false })}>Keep going</button>
            </span>
          )}
          {banner.kind === "emotion" && (
            <span className="banner-actions">
              {banner.mood === "confused" && <button onClick={() => send("read_aloud")}>Read it aloud</button>}
              {banner.mood === "tired" && <button onClick={() => send("dismiss_emotion", { rest: true })}>Take a break</button>}
              {banner.mood === "happy" && <button onClick={() => { send("dismiss_emotion"); send("navigate", { screen: "quiz" }); }}>Open the quiz</button>}
              <button onClick={() => send("dismiss_emotion")}>{banner.mood === "tired" ? "Keep going" : banner.mood === "happy" ? "Not now" : "I'm fine"}</button>
            </span>
          )}
          {banner.kind === "locked" && !state.gate?.enabled && (
            <span className="banner-actions">
              <button onClick={() => send("bt_presence", { enabled: false })}>Unlock without phone</button>
            </span>
          )}
        </div>
      ))}
    </div>
  );
}

/** Full-screen greeting when Bluetooth identifies a learner or they come back. */
export function WelcomeSplash({ welcome }) {
  const [visible, setVisible] = useState(null);
  const shown = useRef(new Set());
  useEffect(() => {
    // Greet once, and only for a fresh identification (a reload must not greet again).
    if (!welcome || shown.current.has(welcome.id)) return undefined;
    if (!welcome.at || Date.now() / 1000 - welcome.at > 6) return undefined;
    shown.current.add(welcome.id);
    setVisible(welcome);
    const timer = setTimeout(() => setVisible(null), welcome.kind === "back" ? 1800 : 2800);
    return () => clearTimeout(timer);
  }, [welcome?.id]);
  if (!visible) return null;
  const first = visible.name.split(" ")[0];
  return (
    <div className="welcome-splash" role="status" onClick={() => setVisible(null)}>
      <div className="welcome-card">
        <span className="welcome-avatar">{first.slice(0, 1).toUpperCase()}</span>
        <h1>{visible.kind === "back" ? `Welcome back, ${first}` : `Welcome, ${first}`}</h1>
        <p>
          {LEVEL_LABEL[visible.level]} learner
          {visible.source === "face"
            ? " · identified by face"
            : visible.device_name
              ? ` · identified by ${visible.device_name}`
              : ""}
        </p>
        {visible.kind !== "back" && <code>UserID {visible.user_id}</code>}
      </div>
    </div>
  );
}

/**
 * Narration (Read aloud, the V air-drawn shape) is spoken by the coordinator through the laptop's
 * own voices, so it never depends on the browser. Only when the laptop has no voice does the
 * browser speak, with an explicitly chosen English voice.
 */
export function useNarration(state, send) {
  const enabled = state?.voice?.enabled ?? true;
  const laptop = state?.voice?.available ?? false;
  const spoken = useRef(null);
  useEffect(() => {
    const narration = state?.narration;
    if (!narration || laptop || !enabled || spoken.current === narration.id) return;
    spoken.current = narration.id;
    const synth = window.speechSynthesis;
    if (!synth) return;
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(narration.text);
    const voices = synth.getVoices();
    utterance.voice = voices.find((v) => v.lang?.startsWith("en") && v.localService) ?? voices.find((v) => v.lang?.startsWith("en")) ?? null;
    utterance.lang = utterance.voice?.lang ?? "en-US";
    utterance.onend = () => send("stop_reading");
    // Chromium can drop an utterance queued in the same tick as cancel().
    setTimeout(() => synth.speak(utterance), 60);
  }, [state?.narration?.id, laptop, enabled]);
  return {
    enabled,
    reading: Boolean(state?.narration),
    toggle: () => send("voice", { enabled: !enabled }),
    read: () => send("read_aloud"),
    stop: () => {
      window.speechSynthesis?.cancel();
      send("stop_reading");
    },
  };
}

export function VoiceToggle({ voice }) {
  return (
    <button
      className="voice-toggle"
      onClick={voice.toggle}
      aria-pressed={voice.enabled}
      title={voice.enabled ? "Voice narration on" : "Voice narration off"}
    >
      {voice.enabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
    </button>
  );
}

const SHAPE = { circle: "○", V: "V", Z: "Z" };
const EFFECT = { circle: "Next layer", V: "Confirm / read aloud", Z: "Pause" };

/** Glowing trail of the index fingertip drawn over the specimen stage. */
export function AirTrail({ draw }) {
  const [flash, setFlash] = useState(null);
  const last = useRef(null);
  useEffect(() => {
    if (!draw) return undefined;
    const key = `${draw.phase}-${draw.result}-${draw.score}`;
    if (["matched", "rejected", "saved"].includes(draw.phase) && last.current !== key) {
      last.current = key;
      setFlash(draw);
      const timer = setTimeout(() => setFlash(null), 1500);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [draw?.phase, draw?.result, draw?.score]);
  const trail = draw?.trail ?? [];
  const active = draw && ["drawing", "recording"].includes(draw.phase) && trail.length > 1;
  return (
    <div className="air-trail" aria-hidden={!flash}>
      {active && (
        <svg viewBox="0 0 1 1" preserveAspectRatio="none">
          <polyline points={trail.map(([x, y]) => `${x},${y}`).join(" ")} />
        </svg>
      )}
      {flash && (
        <div className={`air-flash ${flash.phase}`} role="status">
          {flash.phase === "matched" ? (
            <>
              <strong>{SHAPE[flash.result]}</strong>
              <span>
                {EFFECT[flash.result]}
                <small>DollarPy {flash.score?.toFixed(2)}</small>
              </span>
            </>
          ) : flash.phase === "saved" ? (
            <span>Saved your {flash.result} shape</span>
          ) : (
            <span>Not recognised · try again a little larger</span>
          )}
        </div>
      )}
    </div>
  );
}

/** Compact legend + live state for air drawing in the inspector. */
export function AirDrawCard({ draw, active }) {
  const phase = active ? (draw?.phase ?? "idle") : "off";
  const label = {
    off: "Enable live hand controls on an open specimen",
    idle: "Point your right index finger to start drawing",
    drawing: "Drawing… relax your hand to finish",
    recording: `Teaching ${draw?.recording ?? "a shape"}: draw it now`,
    matched: "Recognised",
    rejected: "Not recognised",
    saved: "Shape saved",
    cooldown: "One moment…",
  }[phase];
  return (
    <div className={`air-card phase-${phase}`}>
      <div className="air-card-head">
        <strong>Draw in the air</strong>
        <span>{label}</span>
      </div>
      <ul>
        {Object.entries(SHAPE).map(([name, glyph]) => (
          <li key={name} className={draw?.result === name && phase === "matched" ? "hit" : ""}>
            <b>{glyph}</b>
            {EFFECT[name]}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Teach DollarPy your own way of drawing each command shape. */
export function TeachShapes({ state, send }) {
  const draw = state.vision.pose?.draw;
  const counts = state.vision.draw_counts ?? {};
  const camera = state.workers.vision;
  const recording = draw?.phase === "recording";
  return (
    <section className="card template-card teach-card">
      <span className="eyebrow">DollarPy · air drawing</span>
      <h2>Teach DentaVerse your shapes.</h2>
      <p>
        DentaVerse already knows a circle, V and Z. Add your own versions so it
        learns your drawing style: choose a shape, point your right index
        finger, draw once, then relax your hand.
      </p>
      <div className="button-row">
        {Object.entries(SHAPE).map(([name, glyph]) => (
          <button
            key={name}
            className={`button secondary ${draw?.recording === name ? "selected" : ""}`}
            disabled={!camera || recording}
            onClick={() => send("draw_record", { name })}
          >
            <b className="glyph">{glyph}</b> Teach {name} ({counts[name] ?? 0})
          </button>
        ))}
        <button className="button secondary" disabled={!recording} onClick={() => send("draw_cancel")}>
          Stop teaching
        </button>
      </div>
      <p className="muted small" role="status">
        {!camera
          ? "Start the camera in Session setup first."
          : recording
            ? `Draw your ${draw.recording} now…`
            : draw?.phase === "saved"
              ? `Saved. DentaVerse now also matches your ${draw.result}.`
              : "Taught shapes are stored as coordinate paths only, never images."}
      </p>
    </section>
  );
}
