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
  Mic,
  MicOff,
  Languages,
} from "lucide-react";
import { useLanguage, pickText } from "./i18n.jsx";

function pickVoice(synth, lang) {
  const voices = synth.getVoices();
  const prefix = lang === "ar" ? "ar" : "en";
  return voices.find((v) => v.lang?.startsWith(prefix) && v.localService) ?? voices.find((v) => v.lang?.startsWith(prefix)) ?? null;
}

function speak(text, lang = "en") {
  const synth = window.speechSynthesis;
  if (!synth || !text) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = pickVoice(synth, lang);
  utterance.lang = utterance.voice?.lang ?? (lang === "ar" ? "ar-SA" : "en-US");
  synth.speak(utterance);
}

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
export function ContextBar({ state, send, themeOverride, setThemeOverride }) {
  const { lang, toggle, t } = useLanguage();
  const c = state.context ?? {};
  const time = state.content.time;
  const TimeIcon = PERIOD_ICON[time?.period] ?? Sun;
  const manualTheme = themeOverride === "dark" ? "Dark" : themeOverride === "light" ? "Light" : null;
  const ThemeIcon = themeOverride === "dark" ? Moon : themeOverride === "light" ? Sun : TimeIcon;
  const nextThemeMode = themeOverride === null ? "light" : themeOverride === "light" ? "dark" : null;
  const nextThemeLabel = nextThemeMode ? `force ${nextThemeMode} mode` : "return to automatic mode";
  const linked = state.identity_source === "bluetooth";
  const byFace = state.identity_source === "face";
  const chips = [
    {
      key: "time",
      icon: ThemeIcon,
      text: manualTheme ? `${manualTheme} (manual)` : time ? `${time.period[0].toUpperCase()}${time.period.slice(1)}` : "Auto",
      title: manualTheme
        ? `Manual ${manualTheme.toLowerCase()} theme. Click to ${nextThemeLabel}.`
        : `Automatic theme follows the sensed time (${time?.period ?? "unknown"}). Click to ${nextThemeLabel}.`,
      manual: Boolean(manualTheme),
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
      <button
        type="button"
        className="context-chip lang-chip"
        title={t("lang.toggleAria")}
        aria-label={t("lang.toggleAria")}
        onClick={toggle}
      >
        <Languages size={13} />
        {lang === "en" ? "AR" : "EN"}
      </button>
      {chips.map(({ key, icon: Icon, text, title, on, warn, manual }) =>
        key === "time" ? (
          <button key={key} type="button" className={`context-chip theme-chip ${manual ? "manual" : ""}`} title={title} aria-label={title} aria-pressed={manual} onClick={() => setThemeOverride(nextThemeMode)}>
            <Icon size={13} />
            {text}
          </button>
        ) : (
          <span key={key} className={`context-chip ${on ? "on" : ""} ${warn ? "warn" : ""}`} title={title}>
            <Icon size={13} />
            {text}
          </span>
        ),
      )}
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
export function ContextBanners({ state, send, lang = "en" }) {
  const banners = state.content.adapt?.banners ?? [];
  if (!banners.length) return null;
  return (
    <div className="context-banners">
      {banners.map((banner) => (
        <div key={banner.kind} className={`context-banner ${banner.kind} ${banner.mood ? `mood-${banner.mood}` : ""}`} role="status">
          {banner.kind === "emotion" ? (() => { const Icon = MOODS[banner.mood]?.icon ?? Meh; return <Icon size={17} />; })() : banner.kind === "fatigue" ? <Coffee size={17} /> : banner.kind === "locked" ? <Lock size={17} /> : banner.kind === "audience" ? <Users size={17} /> : <Ruler size={17} />}
          <span>{pickText(banner, "text", lang)}</span>
          {banner.kind === "fatigue" && (
            <span className="banner-actions">
              <button onClick={() => send("dismiss_fatigue", { rest: true })}>Take a break</button>
              <button onClick={() => send("dismiss_fatigue", { rest: false })}>Keep going</button>
            </span>
          )}
          {banner.kind === "emotion" && (
            <span className="banner-actions">
              {banner.mood === "confused" && <button onClick={() => send("read_aloud", { lang })}>Read it aloud</button>}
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
    <button
      type="button"
      className="welcome-splash"
      aria-label="Dismiss welcome message"
      onClick={() => setVisible(null)}
    >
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
    </button>
  );
}

/**
 * Narration (Read aloud, the V air-drawn shape) is spoken by the coordinator through the laptop's
 * own voices, so it never depends on the browser. Only when the laptop has no voice does the
 * browser speak, with an explicitly chosen English voice.
 */
export function useNarration(state, send, lang = "en") {
  const enabled = state?.voice?.enabled ?? true;
  const laptop =
    (state?.voice?.available ?? false) && !state?.narration?.browser_fallback;
  const spoken = useRef(null);
  useEffect(() => {
    const narration = state?.narration;
    if (!narration || laptop || !enabled || spoken.current === narration.id) return;
    spoken.current = narration.id;
    const synth = window.speechSynthesis;
    if (!synth) return;
    synth.cancel();
    const targetLang = narration.lang ?? lang;
    const utterance = new SpeechSynthesisUtterance(pickText(narration, "text", targetLang));
    const voices = synth.getVoices();
    const prefix = targetLang === "ar" ? "ar" : "en";
    utterance.voice = voices.find((v) => v.lang?.startsWith(prefix) && v.localService) ?? voices.find((v) => v.lang?.startsWith(prefix)) ?? null;
    utterance.lang = utterance.voice?.lang ?? (targetLang === "ar" ? "ar-SA" : "en-US");
    utterance.onend = () => send("stop_reading");
    // Chromium can drop an utterance queued in the same tick as cancel().
    setTimeout(() => synth.speak(utterance), 60);
  }, [state?.narration?.id, state?.narration?.browser_fallback, laptop, enabled, lang]);
  return {
    enabled,
    reading: Boolean(state?.narration),
    toggle: () => send("voice", { enabled: !enabled }),
    read: () => send("read_aloud", { lang }),
    stop: () => {
      window.speechSynthesis?.cancel();
      send("stop_reading");
    },
  };
}

/**
 * Speaks the things that matter -- a context banner (confused/tired/happy/fatigue/audience) or a
 * live danger-zone warning while probing -- out loud automatically, as soon as they appear,
 * without the learner having to press "Read aloud" first. Muted by the same voice.enabled toggle
 * as narration (one mute switch for all automatic speech). Does not read ordinary step-by-step
 * content aloud by itself -- that stays an explicit "Read aloud" action.
 */
export function useAutoAnnounce(state, enabled, lang = "en") {
  const spokenBanners = useRef(new Set());
  const lastWarning = useRef(null);
  const banners = state?.content?.adapt?.banners ?? [];
  const bannersKey = banners.map((b) => `${b.kind}:${b.text}`).join("|");
  useEffect(() => {
    if (!enabled) return;
    const live = new Set();
    for (const banner of banners) {
      const key = `${banner.kind}:${banner.text}`;
      const text = pickText(banner, "text", lang);
      live.add(key);
      if (!spokenBanners.current.has(key)) speak(text, lang);
    }
    spokenBanners.current = live;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bannersKey, enabled]);

  const warning = state?.warning;
  useEffect(() => {
    if (!enabled) return;
    if (warning?.violation && warning.message) {
      if (warning.message !== lastWarning.current) {
        lastWarning.current = warning.message;
        speak(warning.message);
      }
    } else {
      lastWarning.current = null;
    }
  }, [warning?.message, warning?.violation, enabled]);
}

export const VOICE_COMMANDS = [
  // Ordered most to least specific -- Array.find takes the first match, and "help" alone
  // is common enough to otherwise shadow a more specific command in the same sentence.
  { match: /quiz/, action: (send, go) => send("navigate", { screen: "quiz" }), reply: "Opening the quiz." },
  { match: /resume|continue|unpause/, action: (send) => send("resume"), reply: "Resuming." },
  { match: /pause/, action: (send) => send("pause"), reply: "Pausing the session." },
  { match: /journal/, action: (send) => send("navigate", { screen: "journal" }), reply: "Opening your session journal." },
  { match: /atlas|dentition/, action: (send) => send("navigate", { screen: "atlas" }), reply: "Opening the anatomy atlas." },
  { match: /mute|stop talking|quiet/, action: (send, go, voice) => voice.enabled && voice.toggle(), reply: "Voice muted." },
  { match: /shortcut|gesture|help/, action: (send, go) => go("guide"), reply: "Opening the gesture guide." },
];

/**
 * A mic button for simple spoken commands ("shortcuts", "open the quiz", "pause", "mute").
 * Off by default -- only listens while held/toggled on, separate from the automatic speech
 * output above. Uses the browser's own speech recognition (Chrome/Edge); the button is hidden
 * where that API isn't available rather than failing silently.
 */
export function VoiceCommandButton({ send, go, voice }) {
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef(null);
  // send/go/voice are fresh references on every state broadcast (every ~0.2s even at idle);
  // reading them through a ref keeps the recognition session itself alive across those
  // renders instead of being aborted and restarted mid-utterance.
  const latest = useRef({ send, go, voice });
  latest.current = { send, go, voice };
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  useEffect(() => {
    if (!Recognition) return undefined;
    const recognition = new Recognition();
    recognition.lang = "en-US";
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const heard = event.results[event.results.length - 1][0].transcript.toLowerCase();
      const command = VOICE_COMMANDS.find((c) => c.match.test(heard));
      const { send: currentSend, go: currentGo, voice: currentVoice } = latest.current;
      if (command) {
        command.action(currentSend, currentGo, currentVoice);
        speak(command.reply);
      } else {
        speak("Sorry, I didn't catch a command in that.");
      }
    };
    recognition.onend = () => setListening(false);
    recognition.onerror = () => setListening(false);
    recognitionRef.current = recognition;
    return () => recognition.abort();
  }, [Recognition]);
  if (!Recognition) return null;
  const toggle = () => {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
    } else {
      recognitionRef.current?.start();
      setListening(true);
    }
  };
  return (
    <button
      className={`mic-toggle ${listening ? "listening" : ""}`}
      onClick={toggle}
      aria-pressed={listening}
      title={listening ? "Listening -- tap to stop" : "Tap and speak a command (shortcuts, quiz, pause, mute...)"}
    >
      {listening ? <Mic size={16} /> : <MicOff size={16} />}
    </button>
  );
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
