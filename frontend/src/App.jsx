import { Suspense, lazy, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowLeft,
  BookOpen,
  Camera,
  Check,
  Circle,
  ChevronRight,
  CircleHelp,
  Home,
  Layers,
  RotateCcw,
  Search,
  Settings2,
  Sparkles,
  Bluetooth,
  Hand,
  Pause,
  Play,
  X,
  Wifi,
  WifiOff,
  ScanLine,
  GraduationCap,
  Trophy,
  Volume2,
  EyeOff,
  LogOut,
  Square,
} from "lucide-react";
import { useWorkbench } from "./useWorkbench";
import { useBrowserCamera } from "./BrowserCamera";
import Specimen from "./Specimen";
import PosePreview from "./PosePreview";
import InteractionLab from "./InteractionLab";
import HandControls from "./HandControls";
import Quiz from "./Quiz";
import IdentityPanel from "./IdentityPanel";
import FacePanel from "./FacePanel";
import PhoneGate from "./PhoneGate";
import HandPointer, {
  HandPointerToggle,
  useHandPointerPreference,
} from "./HandPointer";
import {
  AirDrawCard,
  AirTrail,
  ContextBanners,
  ContextBar,
  TeachShapes,
  VoiceCommandButton,
  VoiceToggle,
  WelcomeSplash,
  useAutoAnnounce,
  useNarration,
} from "./ContextLayer";
import { useVoiceAssistant } from "./voice";
import { VoiceAssistantButton, VoiceWelcome } from "./VoiceAssistant";
import { useLanguage, pickText } from "./i18n.jsx";

// Both pull in a heavy dependency (@mediapipe/tasks-vision, three.js) that most
// visits never touch (CameraSetup only on the setup screen, ARView only behind
// the in-workbench AR toggle) -- lazy-loading them keeps that weight out of the
// bundle everyone downloads just to see the Studio landing page.
const CameraSetup = lazy(() => import("./CameraSetup"));
const ARView = lazy(() => import("./ARView"));
const JawPicker = lazy(() => import("./JawPicker"));

const TOOLS = [
  ["hand", "Hand control"],
  ["mirror", "Dental mirror"],
  ["explorer", "Explorer"],
  ["probe", "Periodontal probe"],
];
const LAYERS = [
  ["surface", "Surface"],
  ["enamel", "Enamel"],
  ["dentin", "Dentin"],
  ["pulp", "Pulp"],
];
import Coursework from "./Coursework";

const PROFILES = [
  ["DV-STUDENT-01", "Beginning learner"],
  ["DV-STUDENT-02", "Experienced learner"],
  ["DV-TEACHER-01", "Teaching demonstrator"],
  ["DV-EXAMINER-01", "Examiner"],
  ["DV-COORD-01", "Course coordinator"],
];
const tasksFor = (fdi) => [
  ["located", "Locate tooth " + fdi],
  ["inspected", "Inspect the specimen"],
  ["mirror_placed", "Position the mirror"],
];

function Button({ children, secondary = false, className = "", ...props }) {
  return (
    <button
      className={`button ${secondary ? "secondary" : ""} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
function Eyebrow({ children }) {
  return <div className="eyebrow">{children}</div>;
}

export default function App() {
  const { t, lang } = useLanguage();
  const { state, connected, send, error, pendingAction, motion, clearError } =
    useWorkbench();
  const [note, setNote] = useState(""),
    [reset, setReset] = useState(false),
    [query, setQuery] = useState("");
  const [numbersOpen, setNumbersOpen] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [journalQuery, setJournalQuery] = useState("");
  const [highContrast, setHighContrast] = useState(
    () => localStorage.getItem("dentaverse-high-contrast") === "1",
  );
  const [themeOverride, setThemeOverride] = useState(
    () => localStorage.getItem("dv-theme-override") || null,
  );
  useEffect(() => {
    localStorage.setItem("dentaverse-high-contrast", highContrast ? "1" : "0");
  }, [highContrast]);
  useEffect(() => {
    if (themeOverride) localStorage.setItem("dv-theme-override", themeOverride);
    else localStorage.removeItem("dv-theme-override");
  }, [themeOverride]);
  const [contentDraft, setContentDraft] = useState(null);
  const [deletedContent, setDeletedContent] = useState(null);
  const [arView, setArView] = useState(false);
  const [labOpen, setLabOpen] = useState(false);
  useEffect(() => {
    setContentDraft(null);
    setDeletedContent(null);
  }, [state?.session?.id, state?.session?.layer, state?.profile?.id]);
  const browserCamera = useBrowserCamera();
  const voice = useNarration(state, send, lang);
  const assistant = useVoiceAssistant(
    Boolean(state?.assistant?.available),
    Boolean(state?.narration),
  );
  // The voice start turns the camera on itself, once the learner has said hello.
  const voiceStart =
    Boolean(state?.assistant?.available) && state.assistant.stage !== "ready";
  // One voice at a time: the assistant replaces the automatic announcements.
  useAutoAnnounce(state, voice.enabled && !assistant.active, lang);
  const pointer = useHandPointerPreference();
  const autostarted = useRef(false);
  const s = state?.session;
  const currentSpecimen = state?.specimens?.find(
    (sp) => sp.id === s?.selected_tooth,
  );
  const selectedFdi =
    FDI_BY_SPECIMEN[s?.selected_tooth] ??
    (s?.selected_tooth?.toString().startsWith("fdi_")
      ? Number(s.selected_tooth.slice(4))
      : null);
  const fdi = FDI_BY_SPECIMEN[s?.selected_tooth] ?? s?.selected_tooth?.toString().match(/^fdi_(\d+)$/)?.[1] ?? 16;
  // Hands-only start: with the phone gate on, bring up Bluetooth (sign-in) and the camera
  // (hand pointer) as soon as the workspace opens, without any click.
  useEffect(() => {
    if (!connected || !state?.gate?.enabled || voiceStart || autostarted.current)
      return;
    autostarted.current = true;
    if (
      !state.workers.bluetooth &&
      state.services.bluetooth.status === "stopped"
    )
      send("ble_start");
    if (!state.workers.vision && state.services.vision.status === "stopped")
      send("vision_start", { camera: 0 });
  }, [connected, state?.gate?.enabled, voiceStart]);
  useEffect(() => {
    setNote(s?.note ?? "");
    setSavedNotice(false);
  }, [s?.id]);
  useEffect(() => {
    setSavedNotice(Boolean(s?.saved));
  }, [s?.saved]);
  useEffect(() => {
    if (s?.mode === "hand" && s?.screen === "workbench") {
      document.querySelector(".inspector")?.scrollTo({ top: 0 });
    }
  }, [s?.mode, s?.screen]);
  const adapt = state?.content?.adapt;
  const night = themeOverride
    ? themeOverride === "dark"
    : state?.content?.time?.theme === "dark";
  useEffect(() => {
    document.documentElement.classList.toggle("night", Boolean(night));
  }, [night]);
  useEffect(() => {
    if (reset || state?.pending_identity || s?.paused) {
      const el = document.querySelector('[role="dialog"] button');
      el?.focus();
    }
  }, [reset, state?.pending_identity, s?.paused]);

  if (!state)
    return (
      <main className="loading">
        <Logo />
        <h1>Opening your workbench</h1>
        <p>
          Connecting to the local coordinator. Start the server if this message
          remains.
        </p>
        <code>
          python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
        </code>
      </main>
    );
  const pointerLayer = (
    <HandPointer
      state={state}
      send={send}
      enabled={pointer.on && state.workers.vision && connected}
    />
  );
  if (voiceStart && !state.locked)
    return <VoiceWelcome state={state} send={send} assistant={assistant} />;
  const signedIn = ["bluetooth", "face", "voice_guest"].includes(
    state.identity_source,
  );
  if (state.gate?.enabled && (!signedIn || state.locked))
    return (
      <>
        <PhoneGate state={state} send={send} connected={connected} />
        {pointerLayer}
      </>
    );
  const go = (screen) => send("navigate", { screen });
  const active = s.screen;
  const workbench = active === "workbench";
  const checkpoints = s.checkpoints.length;
  const sceneBlocked = !connected || s.paused;
  const allowCircle = arView && s.isolated && !sceneBlocked && !reset && !labOpen &&
    !state.pending_identity && !state.locked && state.workers.vision &&
    !state.screen_gaze?.active && !state.object_control?.capturing &&
    !state.vision.capturing && !state.vision.pending_capture;
  function nextLayer() {
    const index = LAYERS.findIndex(([id]) => id === s.layer);
    send("layer", { layer: LAYERS[(index + 1) % LAYERS.length][0] });
  }
  const nav = [
    ["studio", Home, t("app.studio")],
    ["atlas", Layers, t("app.atlas")],
    ["setup", Camera, t("app.setup")],
    ["quiz", Trophy, t("app.quiz")],
    ["journal", BookOpen, t("app.journal")],
  ];

  return (
    <div
      className={`app ${workbench ? "workbench-app" : ""} ${adapt?.presentation ? "presentation" : ""} ${adapt?.compact ? "compact" : ""} ${adapt?.mood ? `mood-${adapt.mood}` : ""} ${highContrast ? "high-contrast" : ""}`}
      style={{ "--ui-scale": adapt?.scale ?? 1 }}
    >
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <WelcomeSplash welcome={state.welcome} />
      {pointerLayer}
      {!workbench && (
        <aside className="sidebar">
          <Logo onClick={connected ? () => go("studio") : undefined} />
          <Eyebrow>Workspace</Eyebrow>
          <nav aria-label="Workspace navigation">
            {nav.map(([id, Icon, label]) => (
              <button
                key={id}
                className={`nav-item ${active === id ? "active" : ""}`}
                onClick={() => go(id)}
                disabled={!connected}
              >
                <Icon size={18} />
                {label}
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <button
              className={`nav-item ${active === "guide" ? "active" : ""}`}
              onClick={() => go("guide")}
              disabled={!connected}
            >
              <Hand size={18} />
              {t("app.gestureGuide")}
            </button>
            <button
              className={`nav-item ${active === "preferences" ? "active" : ""}`}
              onClick={() => go("preferences")}
              disabled={!connected}
            >
              <Settings2 size={18} />
              {t("app.preferences")}
            </button>
            <div className="user">
              <span className="avatar">
                {state.profile.id === "guest"
                  ? "DV"
                  : state.profile.name.slice(0, 1).toUpperCase()}
              </span>
              <div>
                <strong>{state.profile.name}</strong>
                <small>
                  {state.identity_source === "bluetooth"
                    ? `Bluetooth · ${state.profile.id}`
                    : state.identity_source === "face"
                      ? `Face ID · ${state.profile.id}`
                      : state.identity_source === "manual_preview"
                        ? "Demo profile"
                        : state.identity_source === "voice_guest"
                          ? "Guest session · voice start"
                        : state.identity_source === "restored_session"
                          ? "Restored local session"
                          : "Manual guest session"}
                </small>
              </div>
              {state.gate?.enabled && signedIn && (
                <button
                  className="icon-button"
                  aria-label="Sign out"
                  title="Sign out (your phone must leave before it signs in again)"
                  onClick={() => send("sign_out", { confirm: true })}
                  disabled={!connected}
                >
                  <LogOut size={15} />
                </button>
              )}
            </div>
          </div>
        </aside>
      )}
      <div className="main-shell" id="main-content" tabIndex={-1}>
        <header className="topbar">
          {workbench ? (
            <>
              <Logo onClick={connected ? () => go("studio") : undefined} />
              <button
                className="back-link"
                onClick={() => go("studio")}
                disabled={!connected}
              >
                <ArrowLeft size={15} /> {t("app.studio")}
              </button>
              <div className="header-title">
                <Eyebrow>Anatomy / permanent dentition</Eyebrow>
                <span>Explore the first molar</span>
              </div>
            </>
          ) : (
            <span className="topbar-copy">
              {pickText(state.content, "greeting", lang)}
            </span>
          )}
          <ContextBar
            state={state}
            send={connected ? send : null}
            themeOverride={themeOverride}
            setThemeOverride={setThemeOverride}
          />
          <HandPointerToggle
            pointer={pointer}
            available={state.workers.vision}
          />
          <InteractionLab onOpenChange={setLabOpen} state={state} send={send} connected={connected} lang={lang} />
          <VoiceToggle voice={voice} />
          {assistant.available ? (
            <VoiceAssistantButton assistant={assistant} />
          ) : (
            <VoiceCommandButton send={send} go={go} voice={voice} />
          )}
          <div className="header-status">
            <span className={`status-dot ${connected ? "" : "offline"}`} />
            {connected
              ? workbench
                ? "Guided session"
                : "Local workspace"
              : "Reconnecting…"}
          </div>
          {workbench && (
            <>
              <Button
                secondary
                onClick={() => go("guide")}
                disabled={!connected}
              >
                <Hand size={14} />
                {t("app.gestureGuide")}
              </Button>
              <Button
                secondary
                onClick={() => send("pause")}
                disabled={!connected || s.paused}
              >
                {t("workbench.pauseSession")} <Pause size={14} />
              </Button>
            </>
          )}
        </header>
        {!connected && (
          <div className="connection-banner" role="status">
            <WifiOff size={16} />
            Connection lost. Changes are disabled until the workspace
            reconnects.
          </div>
        )}
        {pendingAction && (
          <div className="operation-pending" role="status" aria-live="polite">
            <span className="pending-spinner" aria-hidden="true" />
            {pendingAction === "quiz_submit"
              ? "Saving your quiz result…"
              : "Updating your workspace…"}
          </div>
        )}
        {error && (
          <div className="error-banner" role="alert">
            <span>{error}</span>
            <button aria-label="Dismiss error" onClick={clearError}>
              <X size={16} />
            </button>
          </div>
        )}
        <ContextBanners state={state} send={send} lang={lang} />
        <fieldset
          disabled={!connected}
          className="workspace-fieldset"
          inert={reset || state.pending_identity || s.paused ? true : undefined}
        >
          {active === "studio" && (
            <main className="page studio">
              <Eyebrow>{pickText(state.content, "greeting", lang)}</Eyebrow>
              <div className="hero">
                <div className="hero-copy">
                  <h1>
                    {t("studio.heading1")}
                    <br />
                    {t("studio.heading2")}
                  </h1>
                  <p>
                    {t("studio.sub1")}
                    <br />
                    {pickText(state.content.time, "suggestion", lang)}
                  </p>
                  <div className="button-row">
                    <Button onClick={() => go("atlas")}>
                      {t("studio.openAtlas")}
                      <ArrowRight size={17} />
                    </Button>
                    <Button secondary onClick={() => go("setup")}>
                      {t("studio.setupGestures")}
                    </Button>
                  </div>
                </div>
                <div className="hero-specimen">
                  <Eyebrow>{t("studio.specimenSeries")}</Eyebrow>
                  <Specimen compact autoRotate />
                  <div className="specimen-caption">
                    <div>
                      <strong>Upper right first molar</strong>
                      <small>Educational anatomy model</small>
                    </div>
                    <span>16</span>
                  </div>
                </div>
              </div>
              {state.course && <Coursework key={state.profile.id} course={state.course}
                specimens={state.specimens} send={send} lang={lang} />}
              <section className="continue-section">
                <div className="section-heading">
                  <h2>{t("studio.continuePractice")}</h2>
                  <Eyebrow>01 / Anatomy foundations</Eyebrow>
                </div>
                <div className="practice-row">
                  <article className="card practice-card">
                    <div className="tooth-symbol" aria-hidden="true">
                      <StudySparkIcon />
                    </div>
                    <div>
                      <Eyebrow>Guided exercise 01</Eyebrow>
                      <h3>Explore the first molar</h3>
                      <p>3 checkpoints · One focused specimen</p>
                    </div>
                    <Button
                      secondary
                      onClick={() => go(s.isolated ? "workbench" : "atlas")}
                    >
                      View exercise <ArrowRight size={15} />
                    </Button>
                  </article>
                  <article className="gesture-promo">
                    <Hand size={23} />
                    <h3>{t("studio.newToGestures")}</h3>
                    <p>{t("studio.newToGesturesSub")}</p>
                    <button onClick={() => go("guide")}>
                      {t("studio.learnGestures")} <ArrowRight size={15} />
                    </button>
                  </article>
                  <article className="gesture-promo quiz-promo">
                    <Trophy size={23} />
                    <h3>{t("studio.testYourself")}</h3>
                    <p>
                      {t("studio.testYourselfSub")}
                      {state.content.quiz.seconds
                        ? `, ${state.content.quiz.seconds} s`
                        : ""}
                    </p>
                    <button onClick={() => go("quiz")}>
                      {t("studio.startQuiz")} <ArrowRight size={15} />
                    </button>
                  </article>
                </div>
              </section>
              <div className="studio-footer">
                <span>Designed for focused, hands-on learning.</span>
                <span>DentaVerse / Personal studio</span>
              </div>
            </main>
          )}
          {active === "atlas" && (
            <main className="page">
              <Eyebrow>{t("atlas.title")}</Eyebrow>
              <h1>{t("atlas.heading")}</h1>
              <p className="lede">{t("atlas.sub")}</p>
              <label className="search">
                <Search size={18} />
                <input
                  placeholder={t("atlas.searchPlaceholder")}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                <kbd>/</kbd>
              </label>
              <div className="chips">
                <span>Permanent dentition</span>
                <span>All 32 teeth available</span>
                <span>Upper &amp; lower arches</span>
              </div>
              {!query ||
              /\b[1-4][1-8]\b|mandibular|molar|premolar|incisor|canine|upper|right|lower|left/i.test(
                query,
              ) ? (
                <div className="atlas-grid">
                  <article className="card tooth-map-card">
                    <Eyebrow>Permanent dentition / FDI map</Eyebrow>
                    <h2>{t("atlas.findSpecimen")}</h2>
                    <p>{t("atlas.chooseTooth")}</p>
                    <Suspense
                      fallback={<div className="jaw-stage">{t("jaw.loading")}</div>}
                    >
                      <JawPicker
                        selected={selectedFdi}
                        specimenFor={(n) =>
                          (state.specimens || []).find(
                            (sp) => sp.id === specimenIdForTooth(n),
                          )
                        }
                        onOpen={(n) => {
                          send("select_tooth", { tooth: specimenIdForTooth(n) });
                          send("isolate");
                        }}
                        onUnavailable={() => setNumbersOpen(true)}
                      />
                    </Suspense>
                    <details
                      className="tooth-numbers"
                      open={numbersOpen || Boolean(query)}
                    >
                      <summary
                        onClick={(event) => {
                          event.preventDefault();
                          setNumbersOpen((open) => !open);
                        }}
                      >
                        {t("atlas.byNumber")}
                      </summary>
                      <ToothMap
                        selected={selectedFdi}
                        select={(specimenId) => {
                          send("select_tooth", { tooth: specimenId });
                        }}
                      />
                    </details>
                    <p className="tooth-map-availability">
                      {t("atlas.modelNote")}
                    </p>
                  </article>
                  <article className="card specimen-card">
                    <Specimen compact specimen={currentSpecimen} />
                    <div className="section-heading">
                      <div>
                        <h3>{currentSpecimen?.label || "16 / First molar"}</h3>
                        <small>{currentSpecimen?.layered ? "Lower left · Permanent" : "Permanent"}</small>
                      </div>
                      <span className="tag">Study specimen</span>
                    </div>
                    <Button
                      onClick={() => {
                        if (!s.selected_tooth)
                          send("select_tooth", { tooth: "molar_16" });
                        send("isolate");
                      }}
                    >
                      {t("atlas.inspectSpecimen")} <ArrowRight size={17} />
                    </Button>
                  </article>
                  <article className="card specimen-picker-card">
                    <Eyebrow>More specimens</Eyebrow>
                    <h2>Compare tooth types.</h2>
                    <p>
                      University of Dundee models (CC BY 4.0). Crown orientation for these hasn't all
                      been independently re-confirmed yet; report anything that
                      looks upside down or mirrored wrong.
                    </p>
                    <div className="specimen-picker-grid">
                      {(state.specimens || [])
                        .filter(
                          (sp) =>
                            sp.id !== "molar_16" && !sp.id.startsWith("fdi_"),
                        )
                        .map((sp) => (
                          <button
                            key={sp.id}
                            className={`specimen-chip ${s.selected_tooth === sp.id ? "selected" : ""}`}
                            onClick={() => {
                              send("select_tooth", { tooth: sp.id });
                              send("isolate");
                            }}
                            title={pickText(sp, "note", lang)}
                          >
                            {pickText(sp, "short_label", lang)}
                          </button>
                        ))}
                    </div>
                  </article>
                </div>
              ) : (
                <div className="empty-state">
                  <Search size={30} />
                  <h2>No specimen matches that search.</h2>
                  <p>Try “molar”, “premolar”, “incisor”, or “canine”.</p>
                  <Button secondary onClick={() => setQuery("")}>
                    {t("atlas.clearSearch")}
                  </Button>
                </div>
              )}
            </main>
          )}
          {active === "workbench" && (
            <main className="workbench">
              <div className="tool-rail" aria-label="Workbench actions">
                <button
                  title="Back to atlas"
                  aria-label="Back to atlas"
                  onClick={() => go("atlas")}
                >
                  <Layers size={21} />
                </button>
                <button
                  title="View tissue layers"
                  aria-label="View tissue layers"
                  onClick={() =>
                    send("layer", {
                      layer: s.layer === "surface" ? "enamel" : "surface",
                    })
                  }
                  disabled={sceneBlocked || !s.isolated}
                >
                  <ScanLine size={21} />
                </button>
                <button
                  title="Select mirror"
                  aria-label="Select mirror"
                  onClick={() => send("toggle_tool", { tool: "mirror" })}
                  disabled={sceneBlocked || !s.isolated}
                >
                  <Search size={21} />
                </button>
                <button
                  title="Reset view"
                  aria-label="Reset view"
                  onClick={() => setReset(true)}
                  disabled={sceneBlocked}
                >
                  <RotateCcw size={21} />
                </button>
              </div>
              <section className="specimen-stage">
                <div className="stage-heading">
                  <Eyebrow>Specimen / {s.selected_tooth ?? "—"}</Eyebrow>
                  <h2>
                    {s.isolated
                      ? currentSpecimen?.label || "Specimen"
                      : "Choose a tooth to begin"}
                  </h2>
                  <button
                    className="stage-reset"
                    onClick={() => setReset(true)}
                    disabled={sceneBlocked}
                  >
                    {t("workbench.resetView")} <RotateCcw size={13} />
                  </button>
                </div>
                {arView ? (
                  <Suspense fallback={<div className="canvas-fallback">Loading AR view…</div>}>
                    <ARView
                      key={s.id + ":" + s.selected_tooth}
                      layer={s.layer}
                      layerLabel={t(`workbench.layer.${s.layer}`)}
                      lang={lang}
                      onCircle={allowCircle ? nextLayer : null}
                      pose={state.vision.pose}
                      specimen={currentSpecimen}
                    />
                  </Suspense>
                ) : (
                  <Specimen
                    session={s}
                    specimen={currentSpecimen}
                    suspended={sceneBlocked || !s.isolated}
                    disabled={sceneBlocked || !s.isolated || s.mode === "hand"}
                    onAction={send}
                    motion={motion}
                  />
                )}
                {!arView && s.mode === "hand" && (
                  <AirTrail draw={state.vision.pose?.draw} />
                )}
                <div className="stage-toolbar">
                  <span>
                    {s.tool === "hand" ? "Hand control" : `${s.tool} / active`}
                  </span>
                  <button onClick={() => setArView((v) => !v)} disabled={!arView && !state.workers.vision}>
                    {arView ? t("workbench.exitArView") : t("workbench.arView")}
                  </button>
                  <button onClick={() => go("atlas")}>
                    {t("workbench.returnDentition")} <ArrowRight size={15} />
                  </button>
                </div>
              </section>
              <aside className="inspector">
                {s.mode === "hand" && (
                  <section
                    className="live-hand-workbench"
                    aria-label="Live hand workspace"
                  >
                    <HandControls
                      state={state}
                      send={send}
                      blocked={sceneBlocked}
                      go={go}
                    />
                    <PosePreview
                      vision={state.vision}
                      tracking={state.tracking}
                      online={state.workers.vision}
                      gaze={state.gaze}
                      gazeHeatmap={state.gaze_heatmap}
                      small
                    />
                    <AirDrawCard
                      draw={state.vision.pose?.draw}
                      active={!s.paused && s.isolated}
                    />
                  </section>
                )}
                <Eyebrow>Specimen</Eyebrow>
                <div className="specimen-identity">
                  <span>{currentSpecimen?.short_label?.[0] || "?"}</span>
                  <div>{currentSpecimen?.label || "Unknown specimen"}</div>
                </div>
                <p className="muted">
                  {currentSpecimen?.note || "Permanent dentition"}
                </p>
                <div className="inspector-section">
                  <Eyebrow>{t("workbench.currentTask")}</Eyebrow>
                  <h3>{pickText(state.content, "title", lang)}</h3>
                  <p>{pickText(state.content, "task", lang)}</p>
                  <ol className="checkpoints">
                    {tasksFor(fdi).map(([id, label], i) => (
                      <li key={id}>
                        <span
                          className={s.checkpoints.includes(id) ? "done" : ""}
                        >
                          {s.checkpoints.includes(id) ? (
                            <Check size={12} />
                          ) : (
                            i + 1
                          )}
                        </span>
                        {label}
                      </li>
                    ))}
                  </ol>
                </div>
                <div className="inspector-section">
                  <Eyebrow>{t("workbench.tissueExplorer")}</Eyebrow>
                  <div className="segment">
                    {LAYERS.map(([id]) => (
                      <button
                        key={id}
                        aria-pressed={s.layer === id}
                        className={s.layer === id ? "selected" : ""}
                        disabled={sceneBlocked || !s.isolated}
                        onClick={() => send("layer", { layer: id })}
                      >
                        {t(`workbench.layer.${id}`)}
                      </button>
                    ))}
                  </div>
                  {contentDraft ? (
                    <form
                      className="content-edit"
                      onKeyDown={(e) => {
                        if (e.key === "Escape") setContentDraft(null);
                      }}
                      onSubmit={(e) => {
                        e.preventDefault();
                        const item = (state.content_items || []).find(
                          (i) =>
                            i.context === state.profile.level &&
                            i.layer === s.layer,
                        );
                        send(item ? "content_update" : "content_create", {
                          id: item?.id,
                          level: state.profile.level,
                          layer: s.layer,
                          title: contentDraft.title,
                          body: contentDraft.body,
                        });
                        setContentDraft(null);
                      }}
                    >
                      <input
                        value={contentDraft.title}
                        onChange={(e) =>
                          setContentDraft({
                            ...contentDraft,
                            title: e.target.value,
                          })
                        }
                        aria-label="Content title"
                        maxLength={200}
                        placeholder="Title"
                        required
                      />
                      <textarea
                        value={contentDraft.body}
                        onChange={(e) =>
                          setContentDraft({
                            ...contentDraft,
                            body: e.target.value,
                          })
                        }
                        aria-label="Content body"
                        maxLength={4000}
                        placeholder="Body"
                        rows={3}
                        required
                      />
                      <small>
                        {contentDraft.body.length}/4000 characters · Esc to
                        cancel
                      </small>
                      <div className="button-row">
                        <button type="submit" className="button">
                          {lang === "ar" ? "حفظ" : "Save"}
                        </button>
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => setContentDraft(null)}
                        >
                          {lang === "ar" ? "إلغاء" : "Cancel"}
                        </button>
                      </div>
                    </form>
                  ) : (
                    <p>
                      <strong>
                        {pickText(state.content, "layer_title", lang)}.
                      </strong>{" "}
                      {pickText(state.content, "layer_text", lang)}
                    </p>
                  )}
                  {deletedContent &&
                    deletedContent.context === state.profile.level &&
                    deletedContent.layer === s.layer &&
                    !state.content.custom_content && (
                      <button
                        className="text-button"
                        onClick={() => {
                          send("content_create", {
                            level: deletedContent.context,
                            layer: deletedContent.layer,
                            title: deletedContent.title,
                            body: deletedContent.body,
                          });
                          setDeletedContent(null);
                        }}
                      >
                        {lang === "ar" ? "تراجع عن الاستعادة" : "Undo reset to default"}
                      </button>
                    )}
                  {state.content.hint && (
                    <p className="mood-hint" role="status">
                      {pickText(state.content, "hint", lang)}
                    </p>
                  )}
                  {!contentDraft && (
                    <div className="button-row">
                      <button
                        className="text-button"
                        onClick={() =>
                          setContentDraft({
                            title: state.content.editable.title,
                            body: state.content.editable.body,
                          })
                        }
                      >
                        {t("workbench.editContent")}
                      </button>
                      {state.content.custom_content && (
                        <button
                          className="text-button"
                          onClick={() => {
                            const item = (state.content_items || []).find(
                              (i) =>
                                i.context === state.profile.level &&
                                i.layer === s.layer,
                            );
                            if (item) {
                              setDeletedContent(item);
                              send("content_delete", { id: item.id });
                            }
                          }}
                        >
                          {t("workbench.resetDefault")}
                        </button>
                      )}
                      {state.profile.level === "demonstrator" && (
                        <a
                          className="text-button"
                          href={`/api/content-history/${state.profile.level}/${s.layer}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {t("workbench.editHistory")}
                        </a>
                      )}
                    </div>
                  )}
                  <button
                    className="text-button"
                    onClick={voice.reading ? voice.stop : voice.read}
                    disabled={!voice.enabled || !connected}
                    title={
                      voice.enabled
                        ? undefined
                        : "Turn on voice narration first"
                    }
                  >
                    {voice.reading ? (
                      <>
                        <Square size={13} /> {t("voice.stopReading")}
                      </>
                    ) : (
                      <>
                        <Volume2 size={14} /> {t("voice.readAloud")}
                      </>
                    )}
                  </button>
                </div>
                <details className="inspector-section fine-controls">
                  <summary>
                    <Eyebrow>{t("workbench.fineViewControls")}</Eyebrow>
                  </summary>
                  <Range
                    label="Turn specimen"
                    min={-180}
                    max={180}
                    value={s.rotation.yaw}
                    unit="°"
                    disabled={sceneBlocked || !s.isolated || s.mode === "hand"}
                    onChange={(yaw) =>
                      send("rotate", { yaw, pitch: s.rotation.pitch }, true)
                    }
                  />
                  <Range
                    label="Tilt specimen"
                    min={-100}
                    max={100}
                    value={s.rotation.pitch}
                    unit="°"
                    disabled={sceneBlocked || !s.isolated || s.mode === "hand"}
                    onChange={(pitch) =>
                      send("rotate", { yaw: s.rotation.yaw, pitch }, true)
                    }
                  />
                  <Range
                    label="Zoom"
                    min={0.6}
                    max={1.8}
                    step={0.1}
                    value={s.zoom}
                    unit="×"
                    // Unlike rotate/tilt, zoom only changes when the two-hand pinch gesture is
                    // actually held -- it is otherwise idle, so keeping this slider usable in hand
                    // mode gives a reliable manual fallback when the gesture itself is unreliable,
                    // instead of forcing a switch to "Mouse & keyboard" mode to reach it at all.
                    disabled={sceneBlocked || !s.isolated}
                    onChange={(value) => send("zoom", { value }, true)}
                  />
                  <Range
                    label="Roll specimen"
                    min={-180}
                    max={180}
                    value={s.rotation.roll ?? 0}
                    unit="°"
                    disabled={sceneBlocked || !s.isolated || s.mode === "hand"}
                    onChange={(roll) =>
                      send("rotate", { ...s.rotation, roll }, true)
                    }
                  />
                </details>
                <div className="inspector-section">
                  <Eyebrow>{t("workbench.instrumentTray")}</Eyebrow>
                  <div
                    className="segment"
                    role="group"
                    aria-label="Instrument shortcuts"
                  >
                    {TOOLS.filter(([id]) => id !== "hand").map(
                      ([id, label]) => (
                        <button
                          key={id}
                          aria-label={`Toggle ${label}`}
                          aria-pressed={s.tool === id}
                          className={s.tool === id ? "selected" : ""}
                          disabled={sceneBlocked || !s.isolated}
                          onClick={() => send("toggle_tool", { tool: id })}
                        >
                          {label}
                          {s.tool === id ? " · remove" : ""}
                        </button>
                      ),
                    )}
                    <button
                      disabled={sceneBlocked || !s.isolated}
                      onClick={() => send("cycle_tool")}
                      aria-label="Next instrument"
                    >
                      {t("workbench.nextInstrument")}
                    </button>
                  </div>
                  <p className="muted">
                    Click the selected instrument again to remove it.
                  </p>
                  <label className="field-label">
                    {t("workbench.activeTool")}
                    <select
                      aria-label="Active tool"
                      value={s.tool}
                      disabled={sceneBlocked || !s.isolated}
                      onChange={(e) => send("tool", { tool: e.target.value })}
                    >
                      {TOOLS.map(([id, label]) => (
                        <option key={id} value={id}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p>{pickText(state.content, "tool_help", lang)}</p>
                  {s.tool !== "hand" && (
                    <details className="fine-controls">
                      <summary>Fine instrument position</summary>
                      <Range
                        label="Tool horizontal position"
                        min={-1}
                        max={1}
                        step={0.1}
                        value={s.tool_position.x}
                        disabled={sceneBlocked || s.mode === "hand"}
                        onChange={(x) =>
                          send("move_tool", { x, y: s.tool_position.y }, true)
                        }
                      />
                      <Range
                        label="Tool vertical position"
                        min={-1}
                        max={1}
                        step={0.1}
                        value={s.tool_position.y}
                        disabled={sceneBlocked || s.mode === "hand"}
                        onChange={(y) =>
                          send("move_tool", { x: s.tool_position.x, y }, true)
                        }
                      />
                      <Button
                        secondary
                        disabled={sceneBlocked || s.tool !== "mirror"}
                        onClick={() => send("place_tool")}
                      >
                        Confirm mirror placement <Check size={14} />
                      </Button>
                      <Range
                        label="Tool depth"
                        min={-1}
                        max={1}
                        step="any"
                        value={s.tool_position.z ?? 0}
                        disabled={sceneBlocked || s.mode === "hand"}
                        onChange={(z) => send("move_tool", { z }, true)}
                      />
                      <Range
                        label="Tool tilt horizontal"
                        min={-180}
                        max={180}
                        value={s.tool_rotation?.yaw ?? 0}
                        unit="°"
                        disabled={sceneBlocked || s.mode === "hand"}
                        onChange={(yaw) => send("move_tool", { yaw }, true)}
                      />
                      <Range
                        label="Tool tilt vertical"
                        min={-90}
                        max={90}
                        value={s.tool_rotation?.pitch ?? 0}
                        unit="°"
                        disabled={sceneBlocked || s.mode === "hand"}
                        onChange={(pitch) => send("move_tool", { pitch }, true)}
                      />
                      <Range
                        label="Tool roll"
                        min={-180}
                        max={180}
                        value={s.tool_rotation?.roll ?? 0}
                        unit="°"
                        disabled={sceneBlocked || s.mode === "hand"}
                        onChange={(roll) => send("move_tool", { roll }, true)}
                      />
                    </details>
                  )}
                </div>
                <div className="inspector-section">
                  <Eyebrow>{t("workbench.gestureControl")}</Eyebrow>
                  {s.mode !== "hand" && (
                    <>
                      <HandControls
                        state={state}
                        send={send}
                        blocked={sceneBlocked}
                        go={go}
                      />
                      {state.workers.vision && (
                        <PosePreview
                          vision={state.vision}
                          tracking={state.tracking}
                          online={state.workers.vision}
                          gaze={state.gaze}
                          gazeHeatmap={state.gaze_heatmap}
                          small
                        />
                      )}
                    </>
                  )}
                  <button className="text-button" onClick={() => go("setup")}>
                    {t("workbench.cameraSetup")}
                  </button>
                  {s.mode === "gesture" && (
                    <details open>
                      <summary>Recorded gesture paths</summary>
                      <div className="button-row">
                        <Button
                          secondary
                          disabled={
                            sceneBlocked ||
                            s.mode !== "gesture" ||
                            state.vision.capturing ||
                            state.vision.pending_capture
                          }
                          onClick={() => send("capture_start")}
                        >
                          Record gesture
                        </Button>
                        <Button
                          secondary
                          disabled={!state.vision.capturing}
                          onClick={() => send("capture_stop")}
                        >
                          Recognize
                        </Button>
                      </div>
                    </details>
                  )}
                  {state.last_gesture && (
                    <p role="status" className="last-gesture">
                      {state.last_gesture.name}
                      {state.last_gesture.reason
                        ? `: ${state.last_gesture.reason}`
                        : ` · ${state.last_gesture.effect ? `${state.last_gesture.effect} · ` : ""}${state.last_gesture.method || "DollarPy"} ${state.last_gesture.score.toFixed(2)}`}
                    </p>
                  )}
                </div>
                <div className="button-row">
                  <Button onClick={() => go("review")}>
                    {t("workbench.finishReview")} <ArrowRight size={16} />
                  </Button>
                  <Button secondary onClick={() => go("quiz")}>
                    {t("workbench.quiz")} <Trophy size={15} />
                  </Button>
                </div>
              </aside>
            </main>
          )}
          {active === "setup" && (
            <main className="page">
              <Eyebrow>{t("setup.title")}</Eyebrow>
              <h1>{t("setup.heading")}</h1>
              <p className="lede">{t("setup.sub")}</p>
              <Suspense
                fallback={
                  <p className="face-status">Loading camera controls…</p>
                }
              >
                <CameraSetup
                  state={state}
                  send={send}
                  browserCamera={browserCamera}
                  onContinue={() => go("atlas")}
                />
              </Suspense>
              <IdentityPanel state={state} send={send} />
              <FacePanel state={state} send={send} connected={connected} />
            </main>
          )}
          {active === "review" && (
            <main className="page">
              <Eyebrow>{t("review.eyebrow")}</Eyebrow>
              <h1>{t("review.heading")}</h1>
              <p className="lede">
                Explore the first molar / Guided exercise 01
              </p>
              <div className="review-grid">
                <section className="review-score">
                  <Eyebrow>{t("review.checkpoints")}</Eyebrow>
                  <div className="score">
                    {checkpoints}
                    <span>/3</span>
                  </div>
                  <p>{t("review.checkpointsExplored")}</p>
                  <div className="review-specimen">
                    <Specimen compact specimen={currentSpecimen} />
                  </div>
                  <strong>
                    {currentSpecimen?.label || "16 / Upper right first molar"}
                  </strong>
                  <small>
                    Progress records interaction, not clinical proficiency.
                  </small>
                </section>
                <section className="card">
                  <Eyebrow>{t("review.whatExplored")}</Eyebrow>
                  <div className="review-tasks">
                    {tasksFor(fdi).map(([id, label]) => (
                      <StatusLine
                        key={id}
                        checked={s.checkpoints.includes(id)}
                        title={label}
                        text={
                          id === "located"
                            ? "Selected and isolated tooth " + fdi + "."
                            : id === "inspected"
                              ? "Changed the specimen viewing angle."
                              : "Confirmed the virtual mirror position."
                        }
                      />
                    ))}
                  </div>
                  <label className="field-label" htmlFor="reflection">
                    {t("review.reflectLabel")}
                    <textarea
                      id="reflection"
                      value={note}
                      onChange={(e) => {
                        setNote(e.target.value);
                        setSavedNotice(false);
                        send("edit_note", { note: e.target.value });
                      }}
                      placeholder={t("review.reflectPlaceholder")}
                      maxLength={4000}
                    />
                  </label>
                  <div className="button-row">
                    <Button onClick={() => send("save_session", { note })}>
                      {t("review.saveReflection")} <Check size={16} />
                    </Button>
                    <Button secondary onClick={() => go("journal")}>
                      {t("review.openJournal")} <ArrowRight size={16} />
                    </Button>
                  </div>
                  {savedNotice && (
                    <p className="saved-notice" role="status">
                      <Check size={15} />
                      {t("review.savedNotice")}
                    </p>
                  )}
                </section>
              </div>
              <Button
                secondary
                onClick={() => go(s.isolated ? "workbench" : "atlas")}
              >
                {t("review.returnSpecimen")} <ArrowLeft size={16} />
              </Button>
            </main>
          )}
          {active === "journal" && (
            <main className="page">
              <Eyebrow>{t("journal.eyebrow")}</Eyebrow>
              <h1>{t("journal.heading")}</h1>
              <p className="lede">{t("journal.lede")}</p>
              {state.profile.id !== "guest" && !adapt?.hide_private && (
                <a
                  className="button secondary"
                  href={`/api/report/${state.profile.id}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {t("journal.openReport")} <ArrowRight size={16} />
                </a>
              )}
              {adapt?.hide_private ? (
                <div className="empty-state">
                  <EyeOffIcon />
                  <h2>{t("journal.hiddenHeading")}</h2>
                  <p>{t("journal.hiddenBody")}</p>
                </div>
              ) : state.journal.length ? (
                <div className="journal-list">
                  <input
                    type="search"
                    className="journal-search"
                    placeholder={t("journal.searchPlaceholder")}
                    aria-label={t("journal.searchPlaceholder")}
                    value={journalQuery}
                    onChange={(e) => setJournalQuery(e.target.value)}
                  />
                  {state.journal
                    .filter((entry) =>
                      (entry.note || "")
                        .toLowerCase()
                        .includes(journalQuery.trim().toLowerCase()),
                    )
                    .map((entry) => {
                      // Journal rows saved before the specimen catalog existed stored the bare
                      // FDI number (16); mirror the same legacy alias backend/engine.py uses on restore.
                      const entryTooth =
                        entry.data.selected_tooth === 16
                          ? "molar_16"
                          : entry.data.selected_tooth;
                      const entrySpecimen = state.specimens?.find(
                        (sp) => sp.id === entryTooth,
                      );
                      return (
                        <article className="card journal-entry" key={entry.id}>
                          <div className="section-heading">
                            <div>
                              <Eyebrow>
                                {entrySpecimen?.label || "Specimen"}
                              </Eyebrow>
                              <h2>
                                {entrySpecimen
                                  ? `Explore the ${entrySpecimen.short_label.toLowerCase()}`
                                  : "Explore the specimen"}
                              </h2>
                            </div>
                            <span className="tag">
                              {entry.data.checkpoints.length}/3 checkpoints
                            </span>
                          </div>
                          <p className="journal-note">
                            {entry.note || "No reflection added."}
                          </p>
                          <small>
                            Saved {entry.saved_at} UTC · {state.profile.name}
                          </small>
                        </article>
                      );
                    })}
                </div>
              ) : (
                <div className="empty-state">
                  <BookOpen size={42} strokeWidth={1} />
                  <h2>{t("journal.emptyHeading")}</h2>
                  <p>{t("journal.emptyBody")}</p>
                  <Button onClick={() => go("atlas")}>
                    {t("journal.startFirst")} <ArrowRight size={16} />
                  </Button>
                </div>
              )}
            </main>
          )}
          {active === "quiz" && (
            <main className="page">
              <Quiz
                key={state.profile.id}
                state={state}
                send={send}
                onExit={() => go(s.isolated ? "workbench" : "studio")}
                pending={pendingAction === "quiz_submit"}
              />
            </main>
          )}
          {active === "guide" && (
            <main className="page">
              <Eyebrow>Interaction guide</Eyebrow>
              <h1>A few gestures. A familiar rhythm.</h1>
              <p className="lede">
                Record one deliberate path at a time, then ask the recognizer to
                match it.
              </p>
              <div className="gesture-grid">
                {[
                  [
                    "○",
                    "Draw a circle: next layer",
                    "Point your right index finger and draw a circle in the air. DollarPy recognises it and moves to the next tissue layer. Needs the local Python camera worker (Advanced option in Camera setup) — the simple browser camera does not support air-drawing.",
                  ],
                  [
                    "V",
                    "Draw a V: confirm or read aloud",
                    "With the mirror active, a V confirms its placement. Otherwise DentaVerse reads the current layer aloud. Same local-worker requirement as the circle.",
                  ],
                  [
                    "Z",
                    "Draw a Z: pause",
                    "Draw a Z to pause and keep the scene exactly as it is. Same local-worker requirement as the circle.",
                  ],
                  [
                    "✊🖐",
                    "Fist on one hand: rotate the tooth",
                    "In Live hand controls, a closed fist on your tooth hand (left hand by default — switch this in Preferences) rotates and tilts the specimen as you turn your wrist. Works from either the browser camera or the local worker.",
                  ],
                  [
                    "🖐",
                    "Open palm on the other hand: move the instrument",
                    "An open, relaxed palm on your instrument hand (right hand by default) moves the active tool left/right, up/down, and — by moving your hand closer to or further from the camera — deeper into the scene or back toward you. It also turns with your hand: flip your palm and the tool flips.",
                  ],
                  [
                    "👆",
                    "Point and pinch: click anything",
                    "Outside the 3D specimen (menus, buttons, settings), move your preferred palm to steer the on-screen pointer, then pinch your thumb and index finger together to click — this is how you \"click\" with hand control instead of the mouse.",
                  ],
                  [
                    "↔",
                    "Switch instruments with a wave",
                    "Wave your open right palm quickly side to side twice. No instrument → Mirror → Explorer → Probe → No instrument. Hold still briefly before another wave. This one needs the local Python camera worker specifically, not the simple browser camera.",
                  ],
                  [
                    "🤏",
                    "Pinch both hands: zoom",
                    "Pinch thumb and index on both hands at once (no need to open your palms first) then spread them apart to zoom in or bring them together to zoom out. Works whether or not an instrument is selected. If the gesture ever misbehaves, open \"Fine view controls\" below the specimen and drag the Zoom slider instead — it works in hand mode too, as a reliable fallback.",
                  ],
                ].map(([shape, title, copy]) => (
                  <article className="card gesture-card" key={shape}>
                    <span className="gesture-shape">{shape}</span>
                    <h2>{title}</h2>
                    <p>{copy}</p>
                  </article>
                ))}
              </div>
              <div className="notice">
                <CircleHelp size={22} />
                <p>
                  Every shape is classified by the DollarPy ($P) point-cloud
                  recogniser from your fingertip path. Lines and scribbles are
                  rejected rather than guessed. Teach your own versions of each
                  shape in Preferences to make recognition fit your style.
                </p>
              </div>
              <div className="notice">
                <CircleHelp size={22} />
                <p>
                  Four instruments in total: No instrument, Mirror (an actual
                  scene reflection), Explorer (surface contact and marks) and
                  Probe (periodontal depth near the gumline). While any of the
                  three real instruments is active, a Boundary warnings picker
                  next to the hand controls watches how close its tip gets to a
                  marked training zone and can warn you before you touch it.
                </p>
              </div>
              <Button onClick={() => go(s.isolated ? "workbench" : "setup")}>
                Try it in the workbench <ArrowRight size={16} />
              </Button>
            </main>
          )}
          {active === "preferences" && (
            <main className="page">
              <Eyebrow>Preferences / learning context</Eyebrow>
              <h1>Make room for your way of working.</h1>
              <p className="lede">
                Keep your input mode and learning guidance explicit.
              </p>
              <section className="card preferences-card">
                <div className="section-heading">
                  <div>
                    <h2>Input mode</h2>
                    <p>
                      Use the mouse and keyboard, or enable calibrated gesture
                      controls.
                    </p>
                  </div>
                  <select
                    aria-label="Input mode"
                    value={s.mode}
                    onChange={(e) => send("set_mode", { mode: e.target.value })}
                  >
                    <option value="manual">Mouse & keyboard</option>
                    <option
                      value="hand"
                      disabled={
                        !state.workers.vision ||
                        !state.vision.pose?.hand_tracking
                      }
                    >
                      Live hand controls
                    </option>
                    <option value="gesture">Camera gestures</option>
                  </select>
                </div>
                {!state.gate?.enabled && (
                  <div className="preference-row">
                    <div>
                      <h3>Demo profiles</h3>
                      <p>
                        Switch course roles without a phone, for example
                        during a presentation.
                      </p>
                    </div>
                    <select
                      aria-label="Demo profile"
                      value={
                        state.profile.id === "guest" ? "" : state.profile.id
                      }
                      onChange={(e) =>
                        send("preview_profile", { user_id: e.target.value })
                      }
                    >
                      <option value="" disabled>
                        Select a learning profile
                      </option>
                      {PROFILES.map(([id, label]) => (
                        <option key={id} value={id}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                <div className="notice">
                  <GraduationCap size={24} />
                  <div>
                    <strong>{pickText(state.content, "title", lang)}</strong>
                    <p>{pickText(state.content, "description", lang)}</p>
                    <ul>
                      {(lang === "ar"
                        ? state.content.prompts_ar
                        : state.content.prompts
                      ).map((p) => (
                        <li key={p}>{p}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </section>
              <section className="card preferences-card">
                <div className="section-heading">
                  <div>
                    <h2>High contrast</h2>
                    <p>
                      Stronger borders and text colour for low-vision or
                      bright-room viewing. Saved on this device.
                    </p>
                  </div>
                  <button
                    role="switch"
                    aria-checked={highContrast}
                    className={`toggle ${highContrast ? "on" : ""}`}
                    onClick={() => setHighContrast((v) => !v)}
                  >
                    {highContrast ? "On" : "Off"}
                  </button>
                </div>
              </section>
              <TeachShapes state={state} send={send} />
              <details className="card template-card legacy-templates">
                <summary>
                  Wrist gesture templates ($1 · Camera gestures mode)
                </summary>
                <Eyebrow>Gesture template collection</Eyebrow>
                <h2>Teach the recognizer your movements.</h2>
                <PosePreview
                  vision={state.vision}
                  tracking={state.tracking}
                  online={state.workers.vision}
                  gaze={state.gaze}
                  gazeHeatmap={state.gaze_heatmap}
                  small
                />
                <button className="text-button" onClick={() => go("setup")}>
                  Open camera setup
                </button>
                <p>
                  Calibrate first. Choose a shape, draw it in view, then save
                  the capture. Ask permission before collecting another person's
                  trajectories.
                </p>
                <div className="button-row">
                  {["V", "circle", "Z"].map((name) => (
                    <Button
                      key={name}
                      secondary
                      onClick={() => send("template_record", { name })}
                      disabled={
                        !state.vision.calibrated ||
                        state.tracking !== "ready" ||
                        state.vision.capturing ||
                        state.vision.pending_capture
                      }
                    >
                      Record {name} ({state.vision.template_counts[name] ?? 0})
                    </Button>
                  ))}
                  <Button
                    onClick={() => send("capture_stop")}
                    disabled={!state.vision.capturing}
                  >
                    Save capture <Check size={15} />
                  </Button>
                  <Button
                    secondary
                    onClick={() => send("capture_cancel")}
                    disabled={!state.vision.capturing}
                  >
                    Cancel
                  </Button>
                </div>
                <small>
                  Templates contain coordinate paths, not camera frames. Counts
                  remain zero until real captures are saved.
                </small>
                {state.last_gesture?.reason && (
                  <p role="status">{state.last_gesture.reason}</p>
                )}
              </details>
              <IdentityPanel state={state} send={send} />
              <FacePanel state={state} send={send} connected={connected} />
            </main>
          )}
        </fieldset>
        <footer className="statusbar">
          <div>
            <span
              className={`status-dot ${(s.mode === "hand" ? state.workers.vision && state.vision.pose?.hands?.length : state.tracking === "ready") ? "" : "offline"}`}
            />
            {s.mode === "manual"
              ? "Manual input"
              : s.mode === "hand"
                ? "Hand controls"
                : "Pose tracking"}
            <span className="status-divider" />
            {s.mode === "manual"
              ? "Mouse & keyboard"
              : s.mode === "hand"
                ? (state.hand_control?.phase ?? "waiting")
                : state.tracking.replace("_", " ")}
            <span className="status-divider" />
            <Bluetooth size={12} />
            {state.bluetooth.status}
            {state.workers.vision && (
              <>
                <span className="status-divider" />
                <span
                  className={`status-dot ${state.vision.pose?.object_sensing ? "" : "offline"}`}
                  title="Whether the local Python camera worker's YOLO object detector loaded -- this is decided once when that worker starts (it needs models/yolov8n.pt on disk), not by your pose or position in front of the camera."
                />
                Python camera worker · AR tracking {state.vision.pose?.object_sensing ? "on" : "off"}
              </>
            )}
          </div>
          <span>
            {connected ? <Wifi size={12} /> : <WifiOff size={12} />} Local
            session ·{" "}
            {state.identity_source === "bluetooth"
              ? "Bluetooth identity"
              : state.identity_source === "face"
                ? "Face identity"
                : state.identity_source === "restored_session"
                  ? "Restored identity"
                  : "Manual identity"}
          </span>
        </footer>
      </div>
      {(reset || state.pending_identity || s.paused) && (
        <div
          className="modal-backdrop"
          onKeyDown={(e) => {
            if (e.key === "Tab") {
              const buttons = [
                ...e.currentTarget.querySelectorAll("button:not(:disabled)"),
              ];
              const first = buttons[0],
                last = buttons.at(-1);
              if (e.shiftKey && document.activeElement === first) {
                e.preventDefault();
                last?.focus();
              } else if (!e.shiftKey && document.activeElement === last) {
                e.preventDefault();
                first?.focus();
              }
            }
            if (e.key === "Escape" && reset) setReset(false);
          }}
        >
          <section
            className="modal card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="dialog-title"
          >
            {reset ? (
              <>
                <RotateCcw size={30} />
                <h2 id="dialog-title">{t("modal.resetTitle")}</h2>
                <p>{t("modal.resetBody")}</p>
                <div className="button-row">
                  <Button secondary onClick={() => setReset(false)}>
                    {t("modal.keepWorking")}
                  </Button>
                  <Button
                    onClick={() => {
                      send("reset", { confirm: true });
                      setReset(false);
                    }}
                    disabled={!connected}
                  >
                    {t("modal.resetConfirm")}
                  </Button>
                </div>
              </>
            ) : state.pending_identity ? (
              <>
                <Bluetooth size={30} />
                <h2 id="dialog-title">{t("modal.switchTitle")}</h2>
                <p>{t("modal.switchBody")}</p>
                <div className="button-row">
                  <Button
                    secondary
                    onClick={() => send("cancel_identity")}
                    disabled={!connected}
                  >
                    {t("modal.keepProfile")}
                  </Button>
                  <Button
                    onClick={() => {
                      send("save_session", { note });
                      send("confirm_identity", { discard: true });
                    }}
                    disabled={!connected}
                  >
                    {t("modal.saveSwitch")}
                  </Button>
                  <Button
                    secondary
                    onClick={() => send("confirm_identity", { discard: true })}
                    disabled={!connected}
                  >
                    {t("modal.discardSwitch")}
                  </Button>
                </div>
              </>
            ) : (
              <>
                {s.pause_reason === "away" ? (
                  <EyeOffIcon />
                ) : (
                  <Hand size={32} />
                )}
                <h2 id="dialog-title">
                  {s.pause_reason === "away"
                    ? state.locked
                      ? t("modal.pauseLocked")
                      : t("modal.pauseAway")
                    : s.pause_reason === "tracking"
                      ? t("modal.pauseTracking")
                      : t("modal.pauseManual")}
                </h2>
                <p>{pickText(state.content, "recovery", lang)}</p>
                <div className="button-row">
                  <Button
                    secondary
                    onClick={() => {
                      send("set_mode", { mode: "manual" });
                      send("resume");
                    }}
                    disabled={!connected}
                  >
                    {t("modal.useManual")}
                  </Button>
                  <Button
                    onClick={() => send("resume")}
                    disabled={
                      !connected ||
                      (s.mode === "hand" &&
                        (!state.workers.vision ||
                          !state.vision.pose?.hand_tracking ||
                          Date.now() / 1000 - state.vision.pose.timestamp >
                            0.8)) ||
                      (s.mode === "gesture" && state.tracking !== "ready")
                    }
                  >
                    {t("modal.resumeSession")} <Play size={14} />
                  </Button>
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function Logo({ onClick }) {
  const mark = (
    <>
      <svg
        className="logo-mark"
        width="22"
        height="22"
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M12 3c-2.4 0-3.6 1.1-5 1.1-1.9 0-3.5 1.6-3.5 4.2 0 2.9 1 5.6 1.9 8.4.6 1.9 1.1 3.8 2.3 3.8 1.5 0 1.6-3.3 2.3-5.3.3-.9.7-1.6 2-1.6s1.7.7 2 1.6c.7 2 .8 5.3 2.3 5.3 1.2 0 1.7-1.9 2.3-3.8.9-2.8 1.9-5.5 1.9-8.4 0-2.6-1.6-4.2-3.5-4.2-1.4 0-2.6-1.1-5-1.1Z"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
      </svg>
      DentaVerse
    </>
  );
  if (!onClick) return <div className="logo">{mark}</div>;
  return (
    <button type="button" className="logo logo-link" onClick={onClick}>
      {mark}
    </button>
  );
}
function Range({ label, value, unit = "", onChange, ...props }) {
  return (
    <label className="range-label">
      <span>
        {label}
        <output>
          {Number(value).toFixed(unit === "°" ? 0 : unit === "×" ? 1 : 2)}
          {unit}
        </output>
      </span>
      <input
        type="range"
        aria-label={label}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        {...props}
      />
    </label>
  );
}
function StatusLine({ checked, title, text }) {
  return (
    <div className="status-line">
      <span className={`check-icon ${checked ? "checked" : ""}`}>
        {checked ? <Check size={13} /> : <Circle size={13} strokeWidth={1.8} />}
      </span>
      <div>
        <strong>{title}</strong>
        <small>{text}</small>
      </div>
    </div>
  );
}
// Positions with dedicated models. Every other FDI position is also
// clickable (backend/specimens.py opens a scanned or matching model
// for it), with the same stable ids used by saved sessions.
const CURATED_FDI_SPECIMENS = {
  12: "incisor_12",
  13: "canine_13",
  14: "premolar_14",
  16: "molar_16",
  17: "molar_17",
  33: "canine_33",
  36: "fdi_36",
};
function specimenIdForTooth(fdi) {
  return CURATED_FDI_SPECIMENS[fdi] || `fdi_${fdi}`;
}
const FDI_BY_SPECIMEN = Object.fromEntries(
  Object.entries(CURATED_FDI_SPECIMENS).map(([fdi, specimenId]) => [
    specimenId,
    Number(fdi),
  ]),
);

function ToothMap({ selected, select }) {
  const renderTooth = (n) => {
    const specimenId = specimenIdForTooth(n);
    const curated = Boolean(CURATED_FDI_SPECIMENS[n]);
    return (
      <button
        key={n}
        aria-label={
          curated
            ? `Tooth ${n}, available in this activity`
            : `Tooth ${n}, opens a scanned or matching model`
        }
        aria-pressed={selected === n}
        className={`${selected === n ? "selected" : ""} ${curated ? "" : "reference-model"}`}
        title={
          curated
            ? `Tooth ${n}: open its available activity`
            : `Tooth ${n}: open a scanned or matching model`
        }
        onClick={() => select(specimenId, n)}
      >
        {n}
      </button>
    );
  };
  return (
    <div className="tooth-map" aria-label="FDI permanent tooth map">
      <div className="quadrant">
        Upper right<span>Upper left</span>
      </div>
      <div className="teeth-row">
        {[18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28].map(
          renderTooth,
        )}
      </div>
      <div className="teeth-row lower">
        {[48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38].map(
          renderTooth,
        )}
      </div>
      <div className="quadrant">
        Lower right<span>Lower left</span>
      </div>
    </div>
  );
}

function EyeOffIcon() {
  return <EyeOff size={34} strokeWidth={1.4} />;
}

/** A small in-app illustration for guided study: a tooth, a focus point, and a spark.
 * It deliberately uses the same rounded coral linework as the rest of the interface. */
function StudySparkIcon() {
  return (
    <svg className="study-spark-icon" viewBox="0 0 64 64" fill="none">
      <path
        d="M25.5 12.5c-5.1 0-7.8 2.6-10.6 2.6-4.1 0-7.1 3.4-7.1 8.5 0 6.1 2.3 12.4 4.3 18.1 1.1 3.2 2.1 6.5 4.2 6.5 2.7 0 2.8-6.1 4.2-9.2.8-1.7 1.8-2.9 4.9-2.9s4.1 1.2 4.9 2.9c1.4 3.1 1.5 9.2 4.2 9.2 2.1 0 3.1-3.3 4.2-6.5 2-5.7 4.3-12 4.3-18.1 0-5.1-3-8.5-7.1-8.5-2.8 0-5.5-2.6-10.6-2.6Z"
        stroke="currentColor"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
      <path
        d="M50 9v10M45 14h10"
        stroke="currentColor"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <circle
        cx="51"
        cy="29"
        r="3"
        stroke="currentColor"
        strokeWidth="2"
        opacity=".7"
      />
    </svg>
  );
}
