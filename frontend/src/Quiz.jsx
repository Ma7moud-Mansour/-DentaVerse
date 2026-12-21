import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Clock, Lightbulb, RotateCcw, Trophy, X } from "lucide-react";
import { useLanguage } from "./i18n.jsx";

// Facts about the maxillary first molar (FDI 16) and dental tissues.
// options/options_ar are parallel arrays: position i in one is the translation of position i
// in the other, with the correct answer always at index 0 before makeRound() shuffles both in step.
export const QUESTIONS = [
  {
    q: "What does FDI number 16 identify?",
    q_ar: "ماذا يحدد رقم FDI 16؟",
    options: [
      "Upper right first permanent molar",
      "Upper left first permanent molar",
      "Lower right first permanent molar",
      "Upper right second premolar",
    ],
    options_ar: [
      "الضرس الأول الدائم العلوي الأيمن",
      "الضرس الأول الدائم العلوي الأيسر",
      "الضرس الأول الدائم السفلي الأيمن",
      "الضاحك الثاني العلوي الأيمن",
    ],
    hint: "First digit = quadrant (1 is upper right); second digit = position from the midline.",
    hint_ar: "الرقم الأول = الربع (1 يعني أعلى يمين)؛ الرقم الثاني = الموضع من خط المنتصف.",
  },
  {
    q: "How many roots does a maxillary first molar normally have?",
    q_ar: "كم عدد الجذور التي يمتلكها الضرس الأول العلوي عادةً؟",
    options: ["Three", "Two", "One", "Four"],
    options_ar: ["ثلاثة", "اثنان", "واحد", "أربعة"],
    hint: "Two buccal roots and one on the palatal side.",
    hint_ar: "جذران شدقيان وجذر واحد في الجانب الحنكي.",
  },
  {
    q: "Which root of the maxillary first molar is usually the longest?",
    q_ar: "أي جذر في الضرس الأول العلوي يكون عادةً الأطول؟",
    options: ["Palatal root", "Mesiobuccal root", "Distobuccal root", "They are equal"],
    options_ar: ["الجذر الحنكي", "الجذر الشدقي الإنسي", "الجذر الشدقي البعيد", "متساوية"],
    hint: "It points toward the roof of the mouth.",
    hint_ar: "يشير نحو سقف الفم.",
  },
  {
    q: "Which tissue forms the hard outer covering of the crown?",
    q_ar: "أي نسيج يشكّل الغطاء الخارجي الصلب للتاج؟",
    options: ["Enamel", "Dentin", "Cementum", "Pulp"],
    options_ar: ["المينا", "العاج", "الملاط", "اللب"],
    hint: "Open the Enamel layer in the workbench.",
    hint_ar: "افتح طبقة المينا في منصة العمل.",
  },
  {
    q: "Which is the most highly mineralised tissue in the human body?",
    q_ar: "ما هو النسيج الأكثر تمعدنًا في جسم الإنسان؟",
    options: ["Enamel", "Bone", "Dentin", "Cementum"],
    options_ar: ["المينا", "العظم", "العاج", "الملاط"],
    hint: "About 96% of it is mineral by weight.",
    hint_ar: "حوالي 96% منه معادن بالوزن.",
  },
  {
    q: "Which cells form dentin?",
    q_ar: "أي الخلايا تكوّن العاج؟",
    options: ["Odontoblasts", "Ameloblasts", "Osteoblasts", "Fibroblasts"],
    options_ar: ["بانيات العاج (الأودونتوبلاست)", "بانيات المينا (الأميلوبلاست)", "بانيات العظم (الأوستيوبلاست)", "الخلايا الليفية (الفيبروبلاست)"],
    hint: "Their name contains the Greek word for tooth: odont-.",
    hint_ar: "يحتوي اسمها على الكلمة اليونانية للسن: odont-.",
  },
  {
    q: "What does the dental pulp contain?",
    q_ar: "ماذا يحتوي لب السن؟",
    options: ["Nerves and blood vessels", "Enamel prisms", "Only air", "Bone marrow"],
    options_ar: ["أعصاب وأوعية دموية", "منشورات المينا", "هواء فقط", "نخاع عظم"],
    hint: "It is the living, soft core of the tooth.",
    hint_ar: "إنه اللب الحي الرخو في مركز السن.",
  },
  {
    q: "Which tissue lies directly beneath the enamel in the crown?",
    q_ar: "أي نسيج يقع مباشرة تحت المينا في التاج؟",
    options: ["Dentin", "Pulp", "Cementum", "Periodontal ligament"],
    options_ar: ["العاج", "اللب", "الملاط", "الرباط السني"],
    hint: "It also surrounds the pulp space.",
    hint_ar: "كما أنه يحيط بحجرة اللب.",
  },
  {
    q: "The extra cusp often found on the mesiopalatal cusp of the upper first molar is the…",
    q_ar: "النتوء الإضافي الذي يوجد غالبًا على النتوء الحنكي الإنسي للضرس الأول العلوي يُسمى…",
    options: ["Cusp of Carabelli", "Talon cusp", "Oblique ridge", "Cingulum"],
    options_ar: ["نتوء كارابيلي", "نتوء المخلب", "الحافة المائلة", "السينجولوم"],
    hint: "It is named after an Austrian dentist.",
    hint_ar: "سُمّي باسم طبيب أسنان نمساوي.",
  },
  {
    q: "Which ridge crosses the occlusal surface, joining the mesiopalatal and distobuccal cusps?",
    q_ar: "أي حافة تعبر السطح الإطباقي وتصل بين النتوء الحنكي الإنسي والنتوء الشدقي البعيد؟",
    options: ["Oblique ridge", "Transverse ridge", "Marginal ridge", "Cervical ridge"],
    options_ar: ["الحافة المائلة", "الحافة المستعرضة", "الحافة الهامشية", "الحافة العنقية"],
    hint: "It runs diagonally across the chewing surface.",
    hint_ar: "تمتد قطريًا عبر سطح المضغ.",
  },
  {
    q: "Which cusp is the largest on the maxillary first molar?",
    q_ar: "أي نتوء هو الأكبر في الضرس الأول العلوي؟",
    options: ["Mesiopalatal", "Distobuccal", "Mesiobuccal", "Distopalatal"],
    options_ar: ["الحنكي الإنسي", "الشدقي البعيد", "الشدقي الإنسي", "الحنكي البعيد"],
    hint: "It sits on the palatal side, toward the front.",
    hint_ar: "يقع في الجانب الحنكي، باتجاه الأمام.",
  },
  {
    q: "At about what age does the permanent first molar usually erupt?",
    q_ar: "في أي عمر تقريبًا يبزغ الضرس الأول الدائم عادةً؟",
    options: ["6 years", "12 years", "9 years", "18 years"],
    options_ar: ["6 سنوات", "12 سنة", "9 سنوات", "18 سنة"],
    hint: "It is often called the “six-year molar”.",
    hint_ar: "غالبًا ما يُسمى “ضرس الست سنوات”.",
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
      const order = shuffle([0, 1, 2, 3]);
      const options = order.map((i) => item.options[i]);
      const optionsAr = order.map((i) => item.options_ar[i]);
      return { ...item, options, optionsAr, answer: order.indexOf(0) };
    });
}

export default function Quiz({ state, send, onExit, pending }) {
  const { t, lang } = useLanguage();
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
  const question = lang === "ar" ? item.q_ar : item.q;
  const options = lang === "ar" ? item.optionsAr : item.options;
  const hintText = lang === "ar" ? item.hint_ar : item.hint;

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
            ? t("quiz.excellent")
            : percent >= 60
              ? t("quiz.goodWork")
              : t("quiz.goodStart")}
        </p>
        {state.profile.id === "guest" ? (
          <p className="muted">{t("quiz.linkPhoneHint")}</p>
        ) : (
          <p className="muted" role="status">
            {pending ? t("quiz.saving") : `${t("quiz.savedTo")} ${state.profile.name}${t("quiz.savedToSuffix")}`}
          </p>
        )}
        <div className="leaderboard">
          <h3>{t("quiz.leaderboard")}</h3>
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
            <p className="muted">{t("quiz.noResults")}</p>
          )}
          {state.profile.level === "demonstrator" && (
            <a className="muted" href="/api/leaderboard.csv" download>
              {t("quiz.exportCsv")}
            </a>
          )}
        </div>
        <div className="button-row">
          <button className="button" onClick={restart}>
            {t("quiz.playAgain")} <RotateCcw size={15} />
          </button>
          <button className="button secondary" onClick={onExit}>
            {t("quiz.backToSpecimen")}
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="quiz" aria-labelledby="quiz-question">
      <header className="quiz-head">
        <span className="eyebrow">
          {t("quiz.question")} {index + 1} {t("quiz.of")} {round.length} · {level} {t("quiz.level")}
        </span>
        <div className="quiz-progress" aria-hidden="true">
          <span style={{ width: `${(index / round.length) * 100}%` }} />
        </div>
        <div className="quiz-meta">
          <span>
            <Check size={14} /> {score} {t("quiz.correct")}
          </span>
          {settings.seconds ? (
            <span className={`quiz-timer ${left <= 5 ? "urgent" : ""}`}>
              <Clock size={14} /> {Math.max(0, left)} s
            </span>
          ) : null}
        </div>
      </header>
      <h2 id="quiz-question">{question}</h2>
      <div className="quiz-options" role="group" aria-label="Answers">
        {options.map((option, i) => {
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
            <Lightbulb size={15} /> {t("quiz.showHint")}
          </button>
        )}
        {hint && !answered && <p className="quiz-hint">{hintText}</p>}
        {answered && (
          <p className={`quiz-feedback ${picked === item.answer ? "good" : "bad"}`} role="status">
            {picked === item.answer
              ? t("quiz.correctFeedback")
              : picked === -1
                ? `${t("quiz.timeUp")} “${options[item.answer]}”.`
                : `${t("quiz.notQuite")} “${options[item.answer]}”.`}{" "}
            <span className="muted">{hintText}</span>
          </p>
        )}
        {answered && (
          <button className="button" onClick={next} autoFocus>
            {index + 1 >= round.length ? t("quiz.seeResults") : t("quiz.nextQuestion")}
          </button>
        )}
        <button className="text-button quit" onClick={onExit}>
          {t("quiz.leaveQuiz")}
        </button>
      </footer>
    </section>
  );
}
