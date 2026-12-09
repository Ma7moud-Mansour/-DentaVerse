import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Bluetooth,
  Camera,
  Check,
  Delete,
  Hand,
  Lock,
  RefreshCw,
  Smartphone,
  UserPlus,
} from "lucide-react";

const LEVELS = [
  ["beginner", "Beginner", "2nd–3rd year"],
  ["experienced", "Experienced", "Final year"],
  ["demonstrator", "Demonstrator", "Teaching staff"],
];
const KEYS = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];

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

function Keyboard({ value, onChange }) {
  const type = (key) => onChange((value + key).slice(0, 40));
  return (
    <div className="gate-keyboard" aria-label="On-screen keyboard">
      {KEYS.map((row) => (
        <div key={row}>
          {[...row].map((key) => (
            <button key={key} type="button" onClick={() => type(value && !value.endsWith(" ") ? key.toLowerCase() : key)}>
              {key}
            </button>
          ))}
        </div>
      ))}
      <div>
        <button type="button" className="wide" onClick={() => type(" ")}>
          Space
        </button>
        <button type="button" aria-label="Delete letter" onClick={() => onChange(value.slice(0, -1))}>
          <Delete size={18} />
        </button>
        <button type="button" onClick={() => onChange("")}>
          Clear
        </button>
      </div>
    </div>
  );
}

function SensorStatus({ state }) {
  const bt = state.workers.bluetooth ? "ready" : state.services.bluetooth.status;
  const cam = state.workers.vision ? (state.vision.pose?.hands?.length ? "hand" : "ready") : state.services.vision.status;
  const label = (value) =>
    ({ ready: "Ready", hand: "Hand found", starting: "Starting…", running: "Starting…", stopping: "Stopping…", error: "Needs attention", stopped: "Off" })[value] ?? value;
  return (
    <ul className="gate-sensors">
      <li className={bt === "ready" ? "ok" : bt === "error" ? "bad" : ""}>
        <Bluetooth size={16} /> Bluetooth <b>{label(bt)}</b>
      </li>
      <li className={cam === "hand" ? "ok" : cam === "ready" ? "ok" : cam === "error" ? "bad" : ""}>
        <Camera size={16} /> Camera <b>{label(cam)}</b>
      </li>
    </ul>
  );
}

export default function PhoneGate({ state, send, connected }) {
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
      <div className="phone-gate locked" role="dialog" aria-label="Workspace locked">
        <div className="gate-card">
          <span className="gate-icon">
            <Lock size={30} />
          </span>
          <h1>Locked</h1>
          <p className="gate-lead">
            {state.locked.user}&apos;s phone moved away, so this workspace is locked.
            Bring {state.locked.device_name || "the phone"} back near the laptop to continue
            exactly where you stopped.
          </p>
          <div className="radar gate-radar" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <button className="button secondary" onClick={() => send("sign_out", { confirm: true })} disabled={!connected}>
            Sign in as someone else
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
    <div className="phone-gate" role="dialog" aria-label="Sign in with your phone">
      <div className="gate-card wide">
        <header className="gate-head">
          <span className="gate-icon">
            <Smartphone size={28} />
          </span>
          <div>
            <span className="eyebrow">DentaVerse · phone sign-in</span>
            <h1>{view === "link" ? "Link this phone to you" : "Sign in with your phone"}</h1>
          </div>
          <SensorStatus state={state} />
        </header>

        {view === "intro" && (
          <div className="gate-body">
            <p className="gate-lead">
              Your phone is your key. Link it once; afterwards DentaVerse opens your own
              workspace whenever the phone is near, and locks it when you leave.
            </p>
            <div className="gate-hint">
              <Hand size={22} />
              <span>
                No mouse needed: raise your right hand, move your palm to steer the pointer
                and <b>pinch thumb and index finger</b> to click.
              </span>
            </div>
            <button className="button gate-primary" onClick={() => setView("discover")} disabled={!connected}>
              Link my phone <UserPlus size={18} />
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
                <h2>Looking for your phone…</h2>
                <p>Keep Bluetooth on and the phone near the laptop. It takes a few seconds.</p>
              </div>
            </div>
            {nearUsers.length > 1 && (
              <div className="gate-choose">
                <h3>Several linked phones are near. Who are you?</h3>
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
                    <small>{user.device_name || "phone"}</small>
                  </span>
                  <span className={`presence-dot ${presence.enabled && user.near ? "near" : ""}`}>
                    {presence.enabled ? (user.near ? "near" : "not found") : "starting"}
                  </span>
                </li>
              ))}
            </ul>
            <button className="button secondary" onClick={() => setView("discover")} disabled={!connected}>
              New learner? Link a phone <UserPlus size={16} />
            </button>
          </div>
        )}

        {view === "discover" && (
          <div className="gate-body">
            <ol className="gate-steps">
              <li>
                On your iPhone open <b>Settings → Bluetooth</b> and keep that screen open.
              </li>
              <li>Choose your phone below. The list keeps updating by itself.</li>
            </ol>
            <div className="button-row">
              <button className="button" onClick={() => send("ble_scan")} disabled={!state.workers.bluetooth || scanning}>
                {scanning ? "Searching…" : "Search now"} <RefreshCw size={16} className={scanning ? "spin" : ""} />
              </button>
              <button className="button secondary" onClick={() => setView(users.length ? "waiting" : "intro")}>
                <ArrowLeft size={16} /> Back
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
                    <strong>{row.name || "Phone (name not shown yet)"}</strong>
                    <small>
                      {row.paired ? "Paired · " : ""}…{row.id.slice(-5)}
                      {row.user ? ` · ${row.user.name}` : ""}
                    </small>
                  </div>
                  <Signal rssi={row.rssi} />
                  <button className="button" onClick={() => startLink(row)}>
                    {row.user ? "That's me" : "This is my phone"}
                  </button>
                </li>
              ))}
            </ul>
            {bt.apple_nearby && !phones.some((row) => /iphone/i.test(row.name) && row.rssi != null) && (
              <p className="gate-hint" role="status">
                <Smartphone size={20} />
                <span>
                  <b>Your iPhone is next to the laptop but hidden.</b> Unlock it, open <b>Settings → Bluetooth</b> and
                  stay on that screen. It appears here within about 15 seconds.
                </span>
              </p>
            )}
            {!phones.length && !bt.apple_nearby && state.workers.bluetooth && (
              <p className="muted">
                Searching for phones… Keep Settings → Bluetooth open on the iPhone; the list updates by itself.
              </p>
            )}
          </div>
        )}

        {view === "link" && device && (
          <div className="gate-body gate-link">
            <div className="gate-device">
              <Smartphone size={20} /> {device.name || "Your phone"} <small>…{device.id.slice(-5)}</small>
            </div>
            <label className="gate-field">
              <span>Your name</span>
              <input
                value={name}
                maxLength={40}
                onChange={(e) => setName(e.target.value)}
                placeholder="Type with the keys below"
                aria-label="Learner name"
              />
            </label>
            <Keyboard value={name} onChange={setName} />
            <div className="gate-levels" role="radiogroup" aria-label="Learning level">
              {LEVELS.map(([id, label, hint]) => (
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
                    <strong>{label}</strong>
                    <small>{hint}</small>
                  </span>
                </button>
              ))}
            </div>
            {pairingThis?.status === "pairing" && (
              <p className="gate-pairing" role="status">Asking your phone to pair… keep Settings → Bluetooth open.</p>
            )}
            {pairingThis?.status === "confirm" && (
              <p className="gate-pairing" role="status">
                Tap <b>Pair</b> on your iPhone
                {pairingThis.pin ? (
                  <>
                    {" "}— the code is <code>{pairingThis.pin}</code>
                  </>
                ) : null}
              </p>
            )}
            {pairingThis?.status === "paired" && (
              <p className="gate-pairing ok" role="status">
                Paired. Signing you in…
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
                    ? "Try pairing again"
                    : "Pair & sign in"
                  : "Sign in"}
              </button>
              <button className="button secondary" onClick={() => setView("discover")}>
                <ArrowLeft size={16} /> Choose another phone
              </button>
            </div>
          </div>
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
