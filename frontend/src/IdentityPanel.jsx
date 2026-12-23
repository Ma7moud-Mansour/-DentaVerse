import { useState } from "react";
import {
  ArrowRight,
  Bluetooth,
  Headphones,
  Laptop,
  Link2,
  Radar,
  Search,
  Smartphone,
  Trash2,
  Watch,
  Cpu,
} from "lucide-react";

const ICONS = { phone: Smartphone, computer: Laptop, audio: Headphones, wearable: Watch, other: Cpu };
const LEVELS = [
  ["beginner", "Beginner"],
  ["experienced", "Experienced"],
  ["demonstrator", "Demonstrator"],
  ["examiner", "Examiner"],
  ["coordinator", "Course coordinator"],
];

function Signal({ rssi }) {
  if (rssi == null) return <span className="signal muted">—</span>;
  const bars = rssi > -60 ? 4 : rssi > -70 ? 3 : rssi > -80 ? 2 : 1;
  return (
    <span className="signal" title={`${rssi} dBm`} aria-label={`Signal ${bars} of 4`}>
      {[1, 2, 3, 4].map((n) => (
        <i key={n} className={n <= bars ? "on" : ""} style={{ height: 3 + n * 3 }} />
      ))}
    </span>
  );
}

export default function IdentityPanel({ state, send }) {
  const service = state.services?.bluetooth ?? { status: "stopped" };
  const bt = state.bluetooth;
  const running = state.workers.bluetooth;
  const busy = service.managed || ["starting", "stopping"].includes(service.status);
  const [linking, setLinking] = useState(null);
  const [name, setName] = useState("");
  const [level, setLevel] = useState("beginner");
  const presence = bt.presence ?? { enabled: false, present: [], watched: [] };
  const users = state.users ?? [];

  const link = (event) => {
    event.preventDefault();
    send("bt_link", { device_id: linking, name, level });
    setLinking(null);
    setName("");
  };

  return (
    <section className="card bluetooth-panel identity-panel">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Bluetooth identity</span>
          <h2>Your phone is your key.</h2>
          <p>
            Discover your phone once and link it to your name. Next time it is
            near, DentaVerse recognises you and loads your own content.
          </p>
        </div>
        <Bluetooth size={28} />
      </div>
      <ol className="identity-steps">
        <li className={running ? "done" : ""}>Start Bluetooth</li>
        <li className={bt.devices.length ? "done" : ""}>Discover</li>
        <li className={users.length ? "done" : ""}>Link to a learner</li>
        <li className={presence.enabled ? "done" : ""}>Presence</li>
      </ol>
      <div className="button-row">
        {!running ? (
          <button className="button" disabled={!state.services || busy} onClick={() => send("ble_start")}>
            {service.status === "starting" ? "Starting…" : "Start Bluetooth"} <Bluetooth size={15} />
          </button>
        ) : (
          <button
            className="button"
            onClick={() => send("ble_scan")}
            disabled={bt.status === "scanning"}
          >
            {bt.status === "scanning" ? "Discovering… (≈10 s)" : "Discover devices"}
            <Search size={15} />
          </button>
        )}
        {running && (
          <button className="button secondary" disabled={service.status === "stopping"} onClick={() => send("ble_stop")}>
            Stop Bluetooth
          </button>
        )}
        <span className="tag">{running ? bt.status : service.status}</span>
      </div>
      <p className="muted small">
        iPhone: open <strong>Settings → Bluetooth</strong> and keep that screen
        open while discovering. For presence, pair the iPhone with this PC once.
        Once a device shows up below, press its <strong>Link &amp; sign in</strong>{" "}
        (or <strong>Read ID</strong> if it already advertises DentaVerse's own
        service) to actually sign in with it — being "near" on its own does not
        sign anyone in.
      </p>
      {bt.status === "scanning" && <div className="radar" aria-hidden="true"><span /><span /><span /></div>}
      {bt.devices.length > 0 && (
        <ul className="device-list" aria-label="Discovered devices">
          {bt.devices.map((device) => {
            const Icon = ICONS[device.category] ?? Cpu;
            return (
              <li key={device.id} className={`device-row ${device.user ? "linked" : ""}`}>
                <Icon size={20} />
                <div className="device-name">
                  <strong>{device.name || "Unnamed device"}</strong>
                  <small>
                    {device.kind === "classic" ? "Bluetooth" : "BLE"}
                    {device.paired ? " · paired" : ""} · …{device.id.slice(-5)}
                    {device.user ? ` · ${device.user.name}` : ""}
                  </small>
                </div>
                <Signal rssi={device.rssi} />
                {device.gatt ? (
                  <button className="button secondary" onClick={() => send("ble_connect", { device_id: device.id })}>
                    Read ID <ArrowRight size={14} />
                  </button>
                ) : device.user ? (
                  device.user.id === state.profile?.id ? (
                    <span className="tag on">Linked · signed in</span>
                  ) : (
                    <button className="button secondary" onClick={() => send("ble_sign_in_now", { device_id: device.id })}>
                      Sign in as {device.user.name} <ArrowRight size={14} />
                    </button>
                  )
                ) : (
                  <button className="button secondary" onClick={() => setLinking(device.id)}>
                    Link &amp; sign in <Link2 size={14} />
                  </button>
                )}
                {linking === device.id && (
                  <form className="link-form" onSubmit={link}>
                    <input
                      autoFocus
                      required
                      maxLength={40}
                      placeholder="Learner name"
                      aria-label="Learner name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                    <select aria-label="Learning level" value={level} onChange={(e) => setLevel(e.target.value)}>
                      {LEVELS.map(([id, label]) => (
                        <option key={id} value={id}>
                          {label}
                        </option>
                      ))}
                    </select>
                    <button className="button" type="submit" disabled={!name.trim()}>
                      Save &amp; sign in
                    </button>
                    <button className="text-button" type="button" onClick={() => setLinking(null)}>
                      Cancel
                    </button>
                  </form>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {users.length > 0 && (
        <div className="linked-users">
          <div className="section-heading">
            <h3>Linked learners</h3>
            <label className="switch">
              <input
                type="checkbox"
                checked={presence.enabled}
                disabled={!running}
                onChange={(e) => send("bt_presence", { enabled: e.target.checked })}
              />
              <span>
                <Radar size={14} /> Phone presence {presence.enabled ? "on" : "off"}
              </span>
            </label>
          </div>
          <ul>
            {users.map((user) => {
              const near = presence.enabled && user.near;
              return (
                <li key={user.id} className={state.profile.id === user.id ? "active" : ""}>
                  <span className="welcome-avatar small">{user.name.slice(0, 1).toUpperCase()}</span>
                  <div>
                    <strong>{user.name}</strong>
                    <small>
                      {user.level} · {user.device_name || "phone"} · UserID {user.id}
                    </small>
                  </div>
                  {presence.enabled && <span className={`presence-dot ${near ? "near" : ""}`}>{near ? "near" : "away"}</span>}
                  <button
                    className="icon-button"
                    aria-label={`Unlink ${user.name}`}
                    disabled={state.profile.id === user.id}
                    onClick={() => send("bt_unlink", { user_id: user.id })}
                  >
                    <Trash2 size={15} />
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {bt.error && (
        <p className="inline-error" role="status">
          {bt.error}
        </p>
      )}
      {service.error && (
        <p className="inline-error" role="status">
          {service.error}
        </p>
      )}
    </section>
  );
}
