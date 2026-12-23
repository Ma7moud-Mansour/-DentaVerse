import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Bluetooth,
  Camera,
  Check,
  Hand,
  Lock,
  RefreshCw,
  Smartphone,
  UserPlus,
} from "lucide-react";
import Keyboard from "./Keyboard";
import FacePanel from "./FacePanel";
import { useLanguage } from "./i18n.jsx";

export const LEVELS = ["beginner", "experienced", "demonstrator", "examiner", "coordinator"];

/** "Mahmoud's iPhone" → "Mahmoud"; generic names give an empty suggestion. */
export function suggestName(deviceName = "") {
  const owner = deviceName.match(/^(.+?)[’'`]s\b/u)?.[1] ?? "";
  return owner.replace(/[^\p{L} .-]/gu, "").trim().slice(0, 40);
}

function Signal({ rssi }) {
  if (rssi == null) return <span className="signal muted">—</span>;
  const bars = rssi > -60 ? 4 : rssi > -70 ? 3 : rssi > -80 ? 2 : 1;
  return (
    <span className="signal" aria-label={`Signal ${bars} of 4`}>
      {[1, 2, 3, 4].map((n) => (
        <i key={n} className={n <= bars ? "on" : ""} style={{ height: 3 + n * 3 }} />
      ))}
    </span>
  );
}

function SensorStatus({ state }) {
  const { lang } = useLanguage();
  const bt = state.workers.bluetooth ? "ready" : state.services.bluetooth.status;
  const cam = state.workers.vision ? (state.vision.pose?.hands?.length ? "hand" : "ready") : state.services.vision.status;
  const labels =
    lang === "ar"
      ? { ready: "جاهز", hand: "تم العثور على اليد", starting: "جارٍ البدء…", running: "جارٍ البدء…", stopping: "جارٍ الإيقاف…", error: "يحتاج انتباهًا", stopped: "متوقف" }
      : { ready: "Ready", hand: "Hand found", starting: "Starting…", running: "Starting…", stopping: "Stopping…", error: "Needs attention", stopped: "Off" };
  const label = (value) => labels[value] ?? value;
  return (
    <ul className="gate-sensors">
      <li className={bt === "ready" ? "ok" : bt === "error" ? "bad" : ""}>
        <Bluetooth size={16} /> {lang === "ar" ? "بلوتوث" : "Bluetooth"} <b>{label(bt)}</b>
      </li>
      <li className={cam === "hand" ? "ok" : cam === "ready" ? "ok" : cam === "error" ? "bad" : ""}>
        <Camera size={16} /> {lang === "ar" ? "كاميرا" : "Camera"} <b>{label(cam)}</b>
      </li>
    </ul>
  );
}

export default function PhoneGate({ state, send, connected }) {
  const { t } = useLanguage();
  const bt = state.bluetooth;
  const users = state.users ?? [];
  const presence = bt.presence ?? { enabled: false, present: [] };
  const [view, setView] = useState(users.length ? "waiting" : "intro");
  const [device, setDevice] = useState(null);
  const [name, setName] = useState("");
  const [level, setLevel] = useState("beginner");
  const linkRequested = useRef(null);
  const pairing = bt.pairing;
  const scanning = bt.status === "scanning";

  // Keep discovering while the "link my phone" step is open: an iPhone only answers while its
  // Settings > Bluetooth screen is open, so it should appear whenever the learner opens it.
  useEffect(() => {
    if (view !== "discover" || !state.workers.bluetooth || scanning) return undefined;
    const timer = setTimeout(() => send("ble_scan"), bt.error ? 5000 : bt.devices.length ? 1500 : 300);
    return () => clearTimeout(timer);
  }, [view, state.workers.bluetooth, scanning]);

  // After Windows pairs the phone, finish linking it to the learner.
  useEffect(() => {
    if (pairing?.status === "paired" && device && pairing.device_id === device.id && linkRequested.current !== device.id) {
      linkRequested.current = device.id;
      send("bt_link", { device_id: device.id, name: name.trim(), level });
    }
  }, [pairing?.status, pairing?.device_id]);

  if (state.locked) {
    return (
      <div className="phone-gate locked" role="dialog" aria-label={t("gate.workspaceLocked")}>
        <div className="gate-card">
          <span className="gate-icon">
            <Lock size={30} />
          </span>
          <h1>{t("gate.locked")}</h1>
          <p className="gate-lead">
            {t("gate.lockedLead")
              .replace("{user}", state.locked.user)
              .replace("{device}", state.locked.device_name || t("gate.thePhone"))}
          </p>
          <div className="radar gate-radar" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <button className="button secondary" onClick={() => send("sign_out", { confirm: true })} disabled={!connected}>
            {t("gate.signInAsSomeoneElse")}
          </button>
        </div>
      </div>
    );
  }

  const nearUsers = users.filter((u) => u.near);
  // Only devices answering now: Windows also lists every phone it ever paired, near or not.
  const phones = bt.devices.filter((d) => (d.kind === "classic" || d.gatt) && (d.rssi != null || !d.paired || d.user));
  const startLink = (row) => {
    setDevice(row);
    setName(row.user?.name ?? suggestName(row.name));
    setView("link");
  };
  const submit = () => {
    if (!device || !name.trim()) return;
    if (device.kind === "classic" && !device.paired) {
      linkRequested.current = null;
      send("bt_pair", { device_id: device.id });
    } else send("bt_link", { device_id: device.id, name: name.trim(), level });
  };
  const pairingThis = pairing && device && pairing.device_id === device.id ? pairing : null;

  return (
    <div className="phone-gate" role="dialog" aria-label={t("gate.signInWithPhone")}>
      <div className="gate-card wide">
        <header className="gate-head">
          <span className="gate-icon">
            <Smartphone size={28} />
          </span>
          <div>
            <span className="eyebrow">{t("gate.phoneSignIn")}</span>
            <h1>{view === "link" ? t("gate.linkThisPhone") : t("gate.signInWithPhone")}</h1>
          </div>
          <SensorStatus state={state} />
        </header>

        {view === "intro" && (
          <div className="gate-body">
            <p className="gate-lead">{t("gate.introLead")}</p>
            <div className="gate-hint">
              <Hand size={22} />
              <span>{t("gate.noMouseNeeded")}</span>
            </div>
            <button className="button gate-primary" onClick={() => setView("discover")} disabled={!connected}>
              {t("gate.linkMyPhone")} <UserPlus size={18} />
            </button>
          </div>
        )}

        {view === "waiting" && (
          <div className="gate-body">
            <div className="gate-search">
              <div className="radar gate-radar" aria-hidden="true">
                <span />
                <span />
                <span />
              </div>
              <div>
                <h2>{t("gate.lookingForPhone")}</h2>
                <p>{t("gate.keepBluetoothOn")}</p>
              </div>
            </div>
            {nearUsers.length > 1 && (
              <div className="gate-choose">
                <h3>{t("gate.whoAreYou")}</h3>
                <div className="gate-options">
                  {nearUsers.map((user) => (
                    <button key={user.id} className="gate-option" onClick={() => send("bt_choose", { user_id: user.id })}>
                      <span className="welcome-avatar small">{user.name.slice(0, 1).toUpperCase()}</span>
                      {user.name}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <ul className="gate-learners" aria-label="Linked learners">
              {users.map((user) => (
                <li key={user.id}>
                  <span className="welcome-avatar small">{user.name.slice(0, 1).toUpperCase()}</span>
                  <span>
                    <strong>{user.name}</strong>
                    <small>{user.phone ? user.device_name || t("gate.phoneOnly") : t("gate.faceOnly")}</small>
                  </span>
                  {user.phone ? (
                    <span className={`presence-dot ${presence.enabled && user.near ? "near" : ""}`}>
                      {presence.enabled ? (user.near ? t("gate.near") : t("gate.notFound")) : t("gate.starting")}
                    </span>
                  ) : (
                    <span className={`presence-dot ${state.face?.match?.user_id === user.id ? "near" : ""}`}>
                      {state.face?.match?.user_id === user.id ? t("gate.inView") : t("gate.face")}
                    </span>
                  )}
                </li>
              ))}
            </ul>
            <button className="button secondary" onClick={() => setView("discover")} disabled={!connected}>
              {t("gate.newLearner")} <UserPlus size={16} />
            </button>
          </div>
        )}

        {view === "discover" && (
          <div className="gate-body">
            <ol className="gate-steps">
              <li>{t("gate.step1")}</li>
              <li>{t("gate.step2")}</li>
            </ol>
            <div className="button-row">
              <button className="button" onClick={() => send("ble_scan")} disabled={!state.workers.bluetooth || scanning}>
                {scanning ? t("gate.searching") : t("gate.searchNow")} <RefreshCw size={16} className={scanning ? "spin" : ""} />
              </button>
              <button className="button secondary" onClick={() => setView(users.length ? "waiting" : "intro")}>
                <ArrowLeft size={16} /> {t("gate.back")}
              </button>
            </div>
            {scanning && (
              <div className="radar" aria-hidden="true">
                <span />
                <span />
                <span />
              </div>
            )}
            <ul className="device-list gate-devices" aria-label="Nearby phones">
              {phones.map((row) => (
                <li key={row.id} className={`device-row ${row.user ? "linked" : ""}`}>
                  <Smartphone size={22} />
                  <div className="device-name">
                    <strong>{row.name || t("gate.phoneNameHidden")}</strong>
                    <small>
                      {row.paired ? `${t("gate.paired")} · ` : ""}…{row.id.slice(-5)}
                      {row.user ? ` · ${row.user.name}` : ""}
                    </small>
                  </div>
                  <Signal rssi={row.rssi} />
                  <button className="button" onClick={() => startLink(row)}>
                    {row.user ? t("gate.thatsMe") : t("gate.thisIsMyPhone")}
                  </button>
                </li>
              ))}
            </ul>
            {bt.apple_nearby && !phones.some((row) => /iphone/i.test(row.name) && row.rssi != null) && (
              <p className="gate-hint" role="status">
                <Smartphone size={20} />
                <span>
                  <b>{t("gate.iphoneHidden")}</b> {t("gate.iphoneHiddenHint")}
                </span>
              </p>
            )}
            {!phones.length && !bt.apple_nearby && state.workers.bluetooth && (
              <p className="muted">{t("gate.searchingPhones")}</p>
            )}
          </div>
        )}

        {view === "link" && device && (
          <div className="gate-body gate-link">
            <div className="gate-device">
              <Smartphone size={20} /> {device.name || t("gate.yourPhone")} <small>…{device.id.slice(-5)}</small>
            </div>
            <label className="gate-field">
              <span>{t("gate.yourName")}</span>
              <input
                value={name}
                maxLength={40}
                onChange={(e) => setName(e.target.value)}
                placeholder={t("gate.namePlaceholder")}
                aria-label="Learner name"
              />
            </label>
            <Keyboard value={name} onChange={setName} />
            <div className="gate-levels" role="radiogroup" aria-label="Learning level">
              {LEVELS.map((id) => (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={level === id}
                  className={`gate-option ${level === id ? "selected" : ""}`}
                  onClick={() => setLevel(id)}
                >
                  {level === id && <Check size={16} />}
                  <span>
                    <strong>{t(`level.${id}`)}</strong>
                    <small>{t(`level.${id}Hint`)}</small>
                  </span>
                </button>
              ))}
            </div>
            {pairingThis?.status === "pairing" && (
              <p className="gate-pairing" role="status">{t("gate.pairingWait")}</p>
            )}
            {pairingThis?.status === "confirm" && (
              <p className="gate-pairing" role="status">
                {t("gate.tapPair")}
                {pairingThis.pin ? (
                  <>
                    {" "}— {t("gate.theCodeIs")} <code>{pairingThis.pin}</code>
                  </>
                ) : null}
              </p>
            )}
            {pairingThis?.status === "paired" && (
              <p className="gate-pairing ok" role="status">
                {t("gate.pairedSigningIn")}
              </p>
            )}
            {pairingThis?.status === "failed" && (
              <p className="inline-error" role="status">
                {pairingThis.error}
              </p>
            )}
            <div className="button-row">
              <button
                className="button gate-primary"
                onClick={submit}
                disabled={!connected || !name.trim() || ["pairing", "confirm"].includes(pairingThis?.status)}
              >
                {device.kind === "classic" && !device.paired
                  ? pairingThis?.status === "failed"
                    ? t("gate.tryPairingAgain")
                    : t("gate.pairAndSignIn")
                  : t("gate.signIn")}
              </button>
              <button className="button secondary" onClick={() => setView("discover")}>
                <ArrowLeft size={16} /> {t("gate.chooseAnotherPhone")}
              </button>
            </div>
          </div>
        )}

        {(view === "intro" || view === "waiting") && (
          <FacePanel state={state} send={send} connected={connected} gate />
        )}

        {(bt.error || state.services.bluetooth.error) && view !== "link" && (
          <p className="inline-error" role="status">
            {state.services.bluetooth.error || bt.error}
          </p>
        )}
      </div>
    </div>
  );
}
