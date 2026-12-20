import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Clock, Lightbulb, RotateCcw, Trophy, X } from "lucide-react";

// Facts about the maxillary first molar (FDI 16) and dental tissues.
export const QUESTIONS = [
  {
    q: "What does FDI number 16 identify?",
    options: [
      "Upper right first permanent molar",
      "Upper left first permanent molar",
      "Lower right first permanent molar",
      "Upper right second premolar",
    ],
    hint: "First digit = quadrant (1 is upper right); second digit = position from the midline.",
  },
  {
    q: "How many roots does a maxillary first molar normally have?",
    options: ["Three", "Two", "One", "Four"],
    hint: "Two buccal roots and one on the palatal side.",
  },
  {
    q: "Which root of the maxillary first molar is usually the longest?",
    options: ["Palatal root", "Mesiobuccal root", "Distobuccal root", "They are equal"],
    hint: "It points toward the roof of the mouth.",
  },
  {
    q: "Which tissue forms the hard outer covering of the crown?",
    options: ["Enamel", "Dentin", "Cementum", "Pulp"],
    hint: "Open the Enamel layer in the workbench.",
  },
  {
    q: "Which is the most highly mineralised tissue in the human body?",
    options: ["Enamel", "Bone", "Dentin", "Cementum"],
    hint: "About 96% of it is mineral by weight.",
  },
  {
    q: "Which cells form dentin?",
    options: ["Odontoblasts", "Ameloblasts", "Osteoblasts", "Fibroblasts"],
    hint: "Their name contains the Greek word for tooth: odont-.",
  },
  {
    q: "What does the dental pulp contain?",
    options: ["Nerves and blood vessels", "Enamel prisms", "Only air", "Bone marrow"],
    hint: "It is the living, soft core of the tooth.",
  },
  {
    q: "Which tissue lies directly beneath the enamel in the crown?",
    options: ["Dentin", "Pulp", "Cementum", "Periodontal ligament"],
    hint: "It also surrounds the pulp space.",
  },
  {
    q: "The extra cusp often found on the mesiopalatal cusp of the upper first molar is the…",
    options: ["Cusp of Carabelli", "Talon cusp", "Oblique ridge", "Cingulum"],
    hint: "It is named after an Austrian dentist.",
  },
  {
    q: "Which ridge crosses the occlusal surface, joining the mesiopalatal and distobuccal cusps?",
    options: ["Oblique ridge", "Transverse ridge", "Marginal ridge", "Cervical ridge"],
    hint: "It runs diagonally across the chewing surface.",
  },
  {
    q: "Which cusp is the largest on the maxillary first molar?",
    options: ["Mesiopalatal", "Distobuccal", "Mesiobuccal", "Distopalatal"],
    hint: "It sits on the palatal side, toward the front.",
  },
  {
    q: "At about what age does the permanent first molar usually erupt?",
    options: ["6 years", "12 years", "9 years", "18 years"],
    hint: "It is often called the “six-year molar”.",
  },
];
const ROUND = 8;

function shuffle(list, random = Math.random) {
  const copy = [...list];
  for (let i = copy.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function makeRound() {
  return shuffle(QUESTIONS)
    .slice(0, ROUND)
    .map((item) => {
      const options = shuffle(item.options);
      return { ...item, options, answer: options.indexOf(item.options[0]) };
    });
}

export default function Quiz({ state, send, onExit, pending }) {
  const settings = state.content.quiz;
  const level = state.profile.level;
  const [round, setRound] = useState(makeRound);
  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState(null);
  const [score, setScore] = useState(0);
  const [hint, setHint] = useState(false);
  const [left, setLeft] = useState(settings.seconds);
  const [done, setDone] = useState(false);
  const started = useRef(performance.now());
  const saved = useRef(false);
  const item = round[index];
  const answered = picked !== null;

  const choose = (choice) => {
    if (answered || done) return;
    setPicked(choice);
    if (choice === item.answer) setScore((value) => value + 1);
  };

  const next = () => {
    if (index + 1 >= round.length) {
      setDone(true);
      return;
    }
    setIndex((value) => value + 1);
    setPicked(null);
    setHint(false);
    setLeft(settings.seconds);
  };

  useEffect(() => {
    if (!settings.seconds || answered || done) return undefined;
    if (left <= 0) {
      setPicked(-1); // time ran out
      return undefined;
    }
    const timer = setTimeout(() => setLeft((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [left, answered, done, settings.seconds]);

  useEffect(() => {
    const keys = (event) => {
      if (event.target.closest?.("input, textarea, select")) return;
      const number = Number(event.key);
      if (number >= 1 && number <= 4) choose(number - 1);
      if ((event.key === "Enter" || event.key === " ") && answered) {
        event.preventDefault();
        next();
      }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });

  useEffect(() => {
    if (!done || saved.current) return;
    saved.current = true;
    if (state.profile.id !== "guest") {
      send("quiz_submit", {
        score,
        total: round.length,
        seconds: Math.min(3600, (performance.now() - started.current) / 1000),
      });
    }
  }, [done]);

  const restart = () => {
    setRound(makeRound());
    setIndex(0);
    setPicked(null);
    setScore(0);
    setHint(false);
    setLeft(settings.seconds);
    setDone(false);
    saved.current = false;
    started.current = performance.now();
  };

  const board = useMemo(() => state.leaderboard ?? [], [state.leaderboard]);

  if (done) {
    const percent = Math.round((score / round.length) * 100);
    return (
      <section className="quiz quiz-result" aria-live="polite">
        <Trophy size={42} />
        <h1>
          {score} / {round.length}
        </h1>
        <p className="lede">
          {percent >= 85
            ? "Excellent. You know this molar well."
            : percent >= 60
              ? "Good work. Revisit the layers you missed."
              : "A good start. Explore the specimen again, then retry."}
        </p>
        {state.profile.id === "guest" ? (
          <p className="muted">
            Link your phone in Session setup to keep your score on the
            leaderboard.
          </p>
        ) : (
          <p className="muted" role="status">
            {pending ? "Saving your result…" : `Saved to ${state.profile.name}'s results.`}
          </p>
        )}
        <div className="leaderboard">
          <h3>Leaderboard</h3>
          {board.length ? (
            <ol>
              {board.map((row) => (
                <li
                  key={row.user_id}
                  className={row.user_id === state.profile.id ? "me" : ""}
                >
                  <span>{row.name}</span>
                  <strong>
                    {row.score}/{row.total}
                  </strong>
                  <small>{Math.round(row.seconds)} s</small>
                </li>
              ))}
            </ol>
          ) : (
            <p className="muted">No saved results yet.</p>
          )}
          {state.profile.level === "demonstrator" && (
            <a className="muted" href="/api/leaderboard.csv" download>
              Export leaderboard as CSV
            </a>
          )}
        </div>
        <div className="button-row">
          <button className="button" onClick={restart}>
            Play again <RotateCcw size={15} />
          </button>
          <button className="button secondary" onClick={onExit}>
            Back to the specimen
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="quiz" aria-labelledby="quiz-question">
      <header className="quiz-head">
        <span className="eyebrow">
          Question {index + 1} of {round.length} · {level} level
        </span>
        <div className="quiz-progress" aria-hidden="true">
          <span style={{ width: `${(index / round.length) * 100}%` }} />
        </div>
        <div className="quiz-meta">
          <span>
            <Check size={14} /> {score} correct
          </span>
          {settings.seconds ? (
            <span className={`quiz-timer ${left <= 5 ? "urgent" : ""}`}>
              <Clock size={14} /> {Math.max(0, left)} s
            </span>
          ) : null}
        </div>
      </header>
      <h2 id="quiz-question">{item.q}</h2>
      <div className="quiz-options" role="group" aria-label="Answers">
        {item.options.map((option, i) => {
          const status =
            answered && i === item.answer
              ? "correct"
              : answered && i === picked
                ? "wrong"
                : "";
          return (
            <button
              key={option}
              className={`quiz-option ${status}`}
              onClick={() => choose(i)}
              disabled={answered}
              aria-pressed={picked === i}
            >
              <kbd>{i + 1}</kbd>
              <span>{option}</span>
              {status === "correct" && <Check size={18} />}
              {status === "wrong" && <X size={18} />}
            </button>
          );
        })}
      </div>
      <footer className="quiz-foot">
        {settings.hints && !answered && (
          <button className="text-button" onClick={() => setHint(true)}>
            <Lightbulb size={15} /> Show a hint
          </button>
        )}
        {hint && !answered && <p className="quiz-hint">{item.hint}</p>}
        {answered && (
          <p className={`quiz-feedback ${picked === item.answer ? "good" : "bad"}`} role="status">
            {picked === item.answer
              ? "Correct."
              : picked === -1
                ? `Time's up. The answer is “${item.options[item.answer]}”.`
                : `Not quite. The answer is “${item.options[item.answer]}”.`}{" "}
            <span className="muted">{item.hint}</span>
          </p>
        )}
        {answered && (
          <button className="button" onClick={next} autoFocus>
            {index + 1 >= round.length ? "See results" : "Next question"}
          </button>
        )}
        <button className="text-button quit" onClick={onExit}>
          Leave quiz
        </button>
      </footer>
    </section>
  );
}
