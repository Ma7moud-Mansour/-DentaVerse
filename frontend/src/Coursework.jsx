import { useState } from "react";
import "./coursework.css";

export default function Coursework({ course, specimens, send, lang }) {
  const tr = (en, ar) => (lang === "ar" ? ar : en);
  const { role, tasks } = course;
  const [selected, setSelected] = useState(null);
  const task = tasks.find((item) => item.id === selected) || tasks[0];
  const labels = {
    demonstrator: tr("Teacher · Assign a question", "المدرّس · نشر سؤال"),
    beginner: tr("Student · Submit an answer", "الطالب · تسليم إجابة"),
    experienced: tr(
      "Peer mentor · Give feedback",
      "الطالب المتقدم · مراجعة الإجابات",
    ),
    examiner: tr(
      "Examiner · Grade reviewed work",
      "الممتحن · تقييم الإجابات المُراجعة",
    ),
    coordinator: tr(
      "Course coordinator · Release grades",
      "منسق المقرر · نشر الدرجات",
    ),
  };
  function form(action, label, id) {
    return (
      <form
        key={action + id}
        onSubmit={(event) => {
          event.preventDefault();
          const data = Object.fromEntries(new FormData(event.currentTarget));
          if (action === "grade") data.score = Number(data.score);
          send("course_" + action, { ...data, id });
          if (action === "assign") setSelected(null);
        }}
      >
        {action === "assign" && (
          <select name="tooth" aria-label={tr("Exercise tooth", "سن التمرين")}>
            {specimens.map((s) => (
              <option key={s.id} value={s.id}>
                {tr(s.label, s.label_ar || s.label)}
              </option>
            ))}
          </select>
        )}
        {action === "grade" ? (
          <input
            required
            type="number"
            min="0"
            max="10"
            name="score"
            aria-label={tr("Score out of 10", "الدرجة من 10")}
            placeholder="/ 10"
          />
        ) : (
          action !== "publish" && (
            <input
              required
              pattern=".*\S.*"
              maxLength={500}
              name="text"
              aria-label={label}
              placeholder={label}
            />
          )
        )}
        <button className="button" type="submit">
          {label}
        </button>
      </form>
    );
  }
  return (
    <section
      className="coursework card"
      aria-label={tr("Coursework", "تمارين المقرر")}
    >
      <h2>{labels[role]}</h2>
      {role === "demonstrator" &&
        form("assign", tr("Post question", "نشر السؤال"), tasks[0]?.id)}
      {!task && (
        <p>{tr("No questions posted yet.", "لم ينشر المدرّس أي أسئلة بعد.")}</p>
      )}
      {task && (
        <>
          <select
            aria-label={tr("Choose question", "اختر السؤال")}
            value={task.id}
            onChange={(e) => setSelected(Number(e.target.value))}
          >
            {tasks.map((q) => (
              <option key={q.id} value={q.id}>
                #{q.id} · {q.question.slice(0, 65)}
              </option>
            ))}
          </select>
          <h3>{task.question}</h3>
          <button
            className="button secondary"
            onClick={() => {
              send("select_tooth", { tooth: task.tooth });
              send("isolate");
            }}
          >
            {tr("Inspect", "افحص")} ·{" "}
            {specimens.find((s) => s.id === task.tooth)?.short_label}
          </button>
          {!task.entries.length &&
            (role === "beginner" ? (
              form("answer", tr("Submit answer", "تسليم الإجابة"), task.id)
            ) : (
              <p>{tr("Waiting for answers.", "في انتظار الإجابات.")}</p>
            ))}
          {task.entries.map((entry) => (
            <article key={entry.id}>
              <p>
                <b>
                  {tr("Answer", "الإجابة")} #{entry.id}
                </b>{" "}
                · {entry.answer}
              </p>
              {entry.feedback && (
                <p>
                  {tr("Feedback", "الملاحظات")} · {entry.feedback}
                </p>
              )}
              {entry.score != null && (
                <strong>
                  {entry.score}/10 ·{" "}
                  {entry.published
                    ? tr("Published", "منشورة")
                    : tr("Pending release", "بانتظار النشر")}
                </strong>
              )}
              {role === "experienced" &&
                !entry.feedback &&
                form(
                  "feedback",
                  tr("Send feedback", "إرسال الملاحظات"),
                  entry.id,
                )}
              {role === "examiner" &&
                entry.feedback &&
                entry.score == null &&
                form("grade", tr("Save grade", "حفظ الدرجة"), entry.id)}
              {role === "coordinator" &&
                entry.score != null &&
                !entry.published &&
                form("publish", tr("Release grade", "نشر الدرجة"), entry.id)}
            </article>
          ))}
        </>
      )}
    </section>
  );
}
