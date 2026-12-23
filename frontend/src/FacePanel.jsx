import { useState } from "react";
import { Check, ScanFace, Trash2, UserPlus, X } from "lucide-react";
import Keyboard from "./Keyboard";

const LEVELS = [
  ["beginner", "Beginner", "2nd–3rd year"],
  ["experienced", "Experienced", "Final year"],
  ["demonstrator", "Demonstrator", "Teaching staff"],
  ["examiner", "Examiner", "Grade submissions"],
  ["coordinator", "Course coordinator", "Release results"],
];

/** What the camera currently understands about the face in view. */
function FaceStatus({ state, send }) {
  const face = state.face ?? {};
  const source = state.capabilities?.source ?? "none";
  if (!state.workers.vision) return <p className="face-status">Start the camera to use face sign-in.</p>;
  if (source === "browser")
    return (
      <p className="face-status">
        Browser camera tracks hands only. Stop it and start the local Python camera above to use face sign-in.
      </p>
    );
  if (!face.available && source !== "desktop")
    return <p className="face-status">Starting camera and loading face identification models…</p>;
  if (!face.available)
    return (
      <p className="face-status bad">
        Face identification models are missing. Run <code>python tools/download_face_id_models.py</code> and restart the camera.
      </p>
    );
  if (face.faces > 1) return <p className="face-status">{face.faces} faces in view · only one person can sign in at a time.</p>;
  if (!face.faces) return <p className="face-status">Look at the camera.</p>;
  if (!(state.users ?? []).some((u) => u.face))
    return <p className="face-status">Face found · nobody has enrolled a face yet.</p>;
  const signedIn = ["bluetooth", "face"].includes(state.identity_source);
  if (face.match?.user_id && signedIn && face.match.user_id !== state.profile.id)
    return (
      <p className="face-status" role="status">
        Recognised <b>{face.match.name}</b>, but {state.profile.name} is signed in · sign out first to switch.
      </p>
    );
  if (face.match?.user_id)
    return (
      <p className="face-status ok" role="status">
        <Check size={16} /> Recognised <b>{face.match.name}</b> <small>similarity {face.match.score.toFixed(2)}</small>
        {state.profile?.id !== face.match.user_id && (
          <button
            type="button"
            className="button secondary"
            onClick={() => send("face_sign_in_now")}
          >
            Sign in as {face.match.name}
          </button>
        )}
      </p>
    );
  return (
    <p className="face-status" role="status">
      Face not recognised{face.match ? <small> · best similarity {face.match.score.toFixed(2)}</small> : null}
    </p>
  );
}

/**
 * Face identification: enrol a learner's face once, then the camera signs them in.
 * `gate` is the compact sign-in-screen version (hands-only, on-screen keyboard).
 */
export default function FacePanel({ state, send, connected = true, gate = false }) {
  const face = state.face ?? {};
  const users = state.users ?? [];
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [level, setLevel] = useState("beginner");
  const [savePhoto, setSavePhoto] = useState(false);
  const ready = connected && state.workers.vision && face.available;
  const enroll = face.enroll;
  const current = users.find((u) => u.id === state.profile.id);
  const enrolled = users.filter((u) => u.face);

  const start = () => {
    if (!name.trim()) return;
    send("face_enroll", { name: name.trim(), level, save_photo: savePhoto });
    setAdding(false);
    setName("");
  };

  const consentCheckbox = (
    <label className="face-photo-consent">
      <input type="checkbox" checked={savePhoto} onChange={(e) => setSavePhoto(e.target.checked)} />
      Also save one snapshot from this enrolment to my profile (optional; face sign-in works the
      same either way, from the face signature alone)
    </label>
  );

  return (
    <section className={`card face-panel ${gate ? "gate-face" : ""}`} aria-label="Face identification">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Face identification</span>
          <h2>{gate ? "Or sign in with your face" : "Your face is your key."}</h2>
          {!gate && (
            <p>
              Enrol once; afterwards the camera recognises you and opens your own workspace. Only a 128-number
              face signature is stored by default, never a picture -- you can optionally keep one enrolment
              snapshot too, and remove it at any time by forgetting your face.
            </p>
          )}
        </div>
        <ScanFace size={gate ? 26 : 30} className="face-icon" />
      </div>

      {enroll ? (
        <div className="face-enrol" role="status">
          <strong>{enroll.blocked ? `Could not enrol ${enroll.name}` : `Enrolling ${enroll.name}…`}</strong>
          {!enroll.blocked && (
            <div className="face-progress" aria-label={`Sample ${enroll.samples} of ${enroll.target}`}>
              <i style={{ width: `${(100 * enroll.samples) / enroll.target}%` }} />
            </div>
          )}
          <p className={enroll.blocked ? "face-status bad" : undefined}>{enroll.message}</p>
          <button className="button secondary" onClick={() => send("face_cancel")} disabled={!connected}>
            <X size={16} /> {enroll.blocked ? "Close" : "Cancel"}
          </button>
        </div>
      ) : (
        <>
          <FaceStatus state={state} send={send} />
          {face.enrolled && (
            <p className="face-status ok">
              Face enrolled for {face.enrolled.name}.{face.enrolled.has_photo && " A snapshot was also saved to their profile."}
            </p>
          )}
          {adding ? (
            <div className="face-new">
              <label className="gate-field">
                <span>Your name</span>
                <input
                  value={name}
                  maxLength={40}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Type with the keys below"
                  aria-label="New learner name"
                />
              </label>
              {gate && <Keyboard value={name} onChange={setName} />}
              <div className="gate-levels" role="radiogroup" aria-label="Learning level for face sign-in">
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
              {consentCheckbox}
              <div className="button-row">
                <button className="button gate-primary" onClick={start} disabled={!ready || !name.trim()}>
                  <ScanFace size={16} /> Look at the camera &amp; enrol
                </button>
                <button className="button secondary" onClick={() => setAdding(false)}>
                  Back
                </button>
              </div>
            </div>
          ) : (
            <div className="button-row">
              {current && !current.face && (
                <>
                  {consentCheckbox}
                  <button className="button" onClick={() => send("face_enroll", { user_id: current.id, save_photo: savePhoto })} disabled={!ready}>
                    <ScanFace size={16} /> Enrol my face
                  </button>
                </>
              )}
              <button className="button secondary" onClick={() => setAdding(true)} disabled={!ready}>
                <UserPlus size={16} /> New learner? Register a face
              </button>
            </div>
          )}
        </>
      )}

      {!gate && enrolled.length > 0 && (
        <div className="linked-users">
        <ul className="face-list" aria-label="Enrolled faces">
          {enrolled.map((user) => (
            <li key={user.id} className={state.profile.id === user.id ? "active" : ""}>
              <span className="welcome-avatar small">{user.name.slice(0, 1).toUpperCase()}</span>
              <div>
                <strong>{user.name}</strong>
                <small>
                  {user.level} · {user.phone ? "phone + face" : "face only"} · UserID {user.id}
                </small>
              </div>
              <button
                className="icon-button"
                aria-label={`Forget ${user.name}'s face`}
                title="Delete the stored face signature"
                onClick={() => send("face_forget", { user_id: user.id })}
                disabled={!connected}
              >
                <Trash2 size={15} />
              </button>
            </li>
          ))}
        </ul>
        </div>
      )}
    </section>
  );
}
