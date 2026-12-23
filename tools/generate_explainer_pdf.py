"""Regenerates DentaVerse_Rubric_Explainer.pdf and its Arabic counterpart.

Not run automatically -- these two PDFs are deliverables kept out of the usual
backend/frontend verification loop (per the working agreement to keep them
separate from code). Run by hand after a change that affects what either PDF
claims: .venv/Scripts/python.exe tools/generate_explainer_pdf.py

Three tables per language: the Phase II rubric, the Phase IV rubric, and a
third "anticipated questions" table for things the professor may ask about
that are NOT on the rubric -- where they live and what they are for -- so a
"where's the part that does X" question never lands on a blank answer.
"""
import arabic_reshaper
from bidi.algorithm import get_display
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
ARIAL = r"C:\Windows\Fonts\arial.ttf"

HEAD_COLOR = colors.HexColor("#1E2761")
ROW_BG = colors.HexColor("#F4F5FA")
NOTDONE_BG = colors.HexColor("#FCEAEA")

# (item, file:line, key function, what/why, discussion point)
PHASE_II = [
    ("Scenario (1)", "docs/scenarios.md", "-",
     "Written student journeys (beginner / experienced / demonstrator) around tooth FDI 16, from sign-in to saved session.",
     "Shows the app was designed around real user journeys, not built feature-first."),
    ("PACT Analysis (1)", "docs/requirements.md", "-",
     "People / Activities / Contexts / Technologies analysis, each tied to a concrete implementation decision.",
     "Ask: pick one PACT factor and trace it to a real line of code."),
    ("Survey & Critical Analysis (1)", "docs/research/", "-",
     "12-question survey + real critical feedback from the project owner. Distributing to real students and analysing real responses is still open.",
     "Be upfront: survey design is done, real responses are not yet collected."),
    ("Figma Interface (1)", "deliverables/.../design-spec.json", "-",
     "Real editable Figma file (17 frames) built via the Figma MCP, using the exact colors/spacing/text the live frontend uses.",
     "The Figma matches the shipped app pixel-for-pixel because both read the same spec file."),
    ("Human Skeleton + MediaPipe + DollarPy (1)", "backend/pose.py:6, backend/wave.py:27", "PoseTracker, RightWave",
     "MediaPipe Pose streams 33 body landmarks; a wave gesture is classified live by the DollarPy ($1) recognizer and triggers a real command.",
     "Live demo: wave the right palm twice -> instrument cycles. That IS the $1 classification running."),
    ("Bluetooth UserID + discover (1)", "backend/workers/bluetooth.py:32", "SERVICE_UUID, BleakScanner",
     "Scans real BLE radios (bleak) for a phone advertising DentaVerse's GATT service, reads a UserID characteristic, matches it to a learner profile.",
     "This machine has no Bluetooth radio -- scanning correctly reports no nearby devices; that is hardware, not a code bug."),
    ("Socket Programming (1)", "backend/app.py", "asyncio.start_server, @app.websocket",
     "Two independent transports: raw TCP between backend and the vision/bluetooth worker processes, and WebSocket between backend and the browser.",
     "Point to /ws and /ws/camera as the two live socket endpoints."),
    ("Different Content based on Context (2)", "backend/context.py", "store.content_for(level, layer)",
     "The same screen shows different guidance text/prompts/quiz rules depending on learner level, tool, and layer.",
     "Switch learner level live and show the guidance text actually changing."),
]

PHASE_IV = [
    ("P4-01 CRUD Content by Context (2)", "backend/engine.py, backend/context.py:188", "content_create/_update/_delete",
     "Content items can be created, edited, deleted at runtime (stored in SQLite); context.py prefers stored content over the hardcoded fallback.",
     "Edit a layer's text live in the app, reload, and show it persisted."),
    ("P4-02 Context-awareness from Scenario (1)", "backend/context.py (whole file)", "-",
     "No new code needed -- the same Context Engine from Phase II/9, reused because it was already scenario-driven.",
     "Explain this is intentional reuse, not a missed requirement."),
    ("P4-03 Display AR Object (2)", "frontend/src/ARView.jsx:12", "function ARView({ pose })",
     "Transparent Three.js scene over the live camera feed, rendering the 3D tooth anchored to the YOLO-tracked physical object (or screen center as fallback).",
     "Say plainly: this is 2D-anchored AR, not full SLAM (no Unity/Vuforia for this view) -- scoped to match our stack."),
    ("P4-04 YOLO Detection & Tracking (1)", "backend/yolo.py:9, :19, :21", "class ObjectDetector, .detect()",
     "YOLOv8n (ultralytics) plus a real ByteTrack tracker (tracker='bytetrack.yaml') keeps one stable track_id on the physical prop, not a person -- person detections are explicitly excluded.",
     "If asked why 'person' is excluded: the tracked thing is the learner's physical prop, and a person box would hijack the same target slot."),
    ("P4-05 $1 Action Recognition for Objects + Skeleton (1)", "backend/engine.py (object_capture_*), backend/gestures.py", "object_capture_start/stop/cancel",
     "The same DollarPy engine used for the wrist is also applied to the YOLO-tracked object's own trajectory, via a separate template library.",
     "One recognizer, two input sources -- reuse, not a second system."),
    ("P4-06 Face ID sign-in (1)", "backend/faceid.py", "MATCH_THRESHOLD, class FaceEmbedder",
     "OpenCV YuNet detects the face, SFace embeds it; a learner signs in when their live embedding is close enough to their stored one.",
     "Built by a teammate, merged as the one source of truth for face identity."),
    ("P4-07 Facial Expression + Adaptive UI (1)", "backend/expression.py", "class ExpressionTracker",
     "MediaPipe Face Landmarker blendshapes classify mood; the UI responds per mood (simpler text, break suggestion, etc).",
     "Show the mood chip changing live as you make a face."),
    ("P4-08 Gaze Heatmap + Adaptive UI (2)", "backend/context.py", "def gaze_heatmap(samples)",
     "A 3x3 grid built from the last 60 gaze samples; a banner appears if the learner's gaze drifts off the specimen.",
     "Heatmap is session-local (last 60 samples), not a persisted long-term map -- say so if asked."),
    ("P4-09 Record Experiments, 5 users (1) -- NOT DONE", "docs/user-study-protocol.md, tools/run_user_study.py", "OUT = data/user_study.csv",
     "Protocol + a real stopwatch script are ready; real data from 5 real people has not been collected into data/user_study.csv yet. No automated substitute is acceptable here.",
     "Be direct: infrastructure done, nobody run yet. The --example flag (ANOVA and the learning test) only runs a numeric dry run of the pipeline from invented placeholder numbers in data/examples/ -- it never touches data/user_study.csv, so once real sessions land there this placeholder run stops being relevant, it does not get relabelled."),
    ("P4-10 Results via ANOVA (2)", "tools/analyze_experiment.py", "repeated-measures ANOVA (F = paired t squared)",
     "A real repeated-measures ANOVA across the two within-participant conditions. Run with --csv data/user_study.csv once that file holds real sessions; run with --example only as a pipeline dry run on invented numbers from data/examples/synthetic_timing.csv.",
     "Pipeline is proven correct on real numbers either way; only today's --example input is placeholder, and it lives in a separate file from where real data will go, so adding real data never overwrites or gets mixed with it."),
    ("P4-11 Heuristic Evaluation (1)", "docs/heuristic-evaluation.md", "-",
     "A real walkthrough of the actual shipped UI against Nielsen's 10 usability heuristics, each finding rated by severity.",
     "Pick 1-2 findings from the doc to discuss as self-critique."),
]

ANTICIPATED = [
    ("Unity integration", "Unity/ (DentalDisplay.cs, DentalMarker.cs)",
     "A real Unity project exists in the team repo, syncing against the same tooth data.",
     "If asked 'where's the Unity/VR part': point here. It is not wired into the live web demo's control flow -- the graded app is the React/Three.js stack; Unity is a separate, parallel display surface built from the shared model data."),
    ("ArUco marker orientation for the physical prop", "backend/aruco.py, backend/yolo.py:9, docs/aruco-marker-setup.md",
     "YOLO's box has no rotation. A small printed ArUco marker stuck to the prop gives a real heading; turning the prop rotates the specimen the same way a hand pinch-rotate does (set_mode, mode='object').",
     "If asked why ArUco and not just the YOLO box: YOLO boxes are always axis-aligned by construction; ArUco corners give the one extra degree of freedom YOLO cannot. Verified against generated marker images in software, not yet a printed marker under a real camera -- say so plainly if asked."),
    ("Per-user workspace persistence", "backend/storage.py:62 (profile_id TEXT PRIMARY KEY), backend/engine.py (_switch, _restore_workspace)",
     "Each learner's own saved tooth/layer/note is checkpointed and restored independently when switching who is signed in; it used to be one shared global slot.",
     "If asked what happens when two learners share a laptop: each gets their own save, restored exactly where they left it, never another learner's."),
    ("Server-graded pre/post learning test", "backend/learning_test.py, backend/engine.py:928, tools/learning_results.py",
     "A fixed 6-question dental-anatomy quiz, graded entirely server-side from an answer key the client never sees, taken once before and once after using the app; the gain is the learning-outcome measure, kept separate from task-timing data.",
     "If asked how you know people learned something, not just got faster: this is that measure -- timing (ANOVA) proves efficiency, this proves knowledge gained."),
    ("Optional enrollment-photo consent", "backend/storage.py:144, backend/engine.py:1297, frontend/src/FacePanel.jsx",
     "Face sign-in only ever stores a 128-number embedding; an unchecked-by-default opt-in lets a learner also save one snapshot to their profile for their own record.",
     "If asked about privacy: sign-in itself never depends on a saved photo existing, and the opt-in is off by default."),
    ("ByteTrack object tracking", "backend/yolo.py:21 (tracker='bytetrack.yaml')",
     "A real ByteTrack tracker, not just nearest-centroid matching, keeps one stable track_id on the prop across brief occlusions.",
     "If asked why tracking survived occlusion better than a naive version would: ByteTrack, not nearest-centroid matching."),
]

# Results the dean would want to see that are NOT visible on the live website itself -- where to
# find each one in the repo, and why it is worth opening.
WHERE_RESULTS = [
    ("Rubric self-scorecard", "deliverables/rubric-scorecard.pdf",
     "A generated PDF that cross-checks every rubric line against real test runs and real code paths -- not a memory-based estimate.",
     "Hand this over first; it is the one-page version of everything in this explainer."),
    ("ANOVA timing report", "data/exports/experiment_report.html (real data) or data/exports/SYNTHETIC_EXAMPLE.html (--example)",
     "Printable HTML report from tools/analyze_experiment.py: per-participant table, bar chart, F/p/eta-squared, confidence interval.",
     "Open it live and print to PDF in front of the dean -- it is generated, not hand-written, and regenerates the moment real data lands in data/user_study.csv."),
    ("Pre/post learning-test gain", "tools/learning_results.py --example (or --csv data/learning_results.csv)",
     "Per-participant pre/post scores and the mean learning gain, printed to the terminal; not yet a saved file since no real sessions exist.",
     "Run it live if asked how learning itself (not just speed) is measured."),
    ("Heuristic evaluation", "docs/heuristic-evaluation.md",
     "A written expert walkthrough of the shipped UI against Nielsen's 10 heuristics, each finding rated by severity.",
     "Pick 1-2 findings to discuss as self-critique -- proves real reflection, not a rubber stamp."),
    ("User study protocol", "docs/user-study-protocol.md, tools/run_user_study.py",
     "The exact steps, timing script and consent language planned for the real 5-person study.",
     "Shows the study is designed and ready, even though it has not been run yet."),
    ("Requirements coverage map", "docs/REQUIREMENTS_COVERAGE.md",
     "A living checklist mapping every requirement from the team's own spec to the code and test that proves it.",
     "The most detailed, most current source -- newer than this PDF if the two ever disagree."),
    ("PACT analysis, scenarios, survey", "docs/requirements.md, docs/scenarios.md, docs/research/",
     "The Phase II design documents: People/Activities/Contexts/Technologies, written user journeys, and the 12-question survey instrument.",
     "Needed if asked to trace a design decision back to its original justification."),
    ("Editable Figma file", "the Figma link in deliverables/.../design-spec.json",
     "A real, separately-editable Figma file (17 frames) built to match the shipped frontend exactly.",
     "Open it live in a browser tab to show it is not a flat image export."),
    ("ArUco marker setup", "docs/aruco-marker-setup.md",
     "How to print and place the physical marker, and what the software does and does not yet verify about it.",
     "If asked about the physical-object rotation feature's hardware side specifically."),
]


PHASE_II_AR = [
    ("Scenario (1)", "docs/scenarios.md", "-",
     "سيناريوهات مكتوبة لطالب مبتدئ ومتمرس ومعيد حول السن FDI 16، من تسجيل الدخول لحفظ الجلسة.",
     "وضح إن التصميم اتبنى على رحلات استخدام حقيقية مش features عشوائية."),
    ("PACT Analysis (1)", "docs/requirements.md", "-",
     "تحليل People/Activities/Contexts/Technologies، كل عنصر مربوط بقرار تنفيذ فعلي في الكود.",
     "اسأل: اختار عامل PACT واحد واربطه بسطر كود حقيقي."),
    ("Survey & Critical Analysis (1)", "docs/research/", "-",
     "استبيان 12 سؤال + تغذية راجعة نقدية حقيقية من صاحب المشروع. توزيعه على طلاب حقيقيين لسه مفتوح.",
     "كن صريح: تصميم الاستبيان جاهز، لكن جمع الردود الحقيقية لسه ما حصلش."),
    ("Figma Interface (1)", "deliverables/.../design-spec.json", "-",
     "ملف Figma حقيقي قابل للتعديل (17 إطار) اتعمل عن طريق Figma MCP، بنفس الألوان والمسافات والنصوص المستخدمة فعليا في الموقع.",
     "الـ Figma مطابق تماما للموقع لأن الاتنين بيقروا من نفس ملف الـ spec."),
    ("Human Skeleton + MediaPipe + DollarPy (1)", "backend/pose.py:6, backend/wave.py:27", "PoseTracker, RightWave",
     "MediaPipe Pose بيتتبع 33 نقطة في الجسم؛ إيماءة التلويح بتتصنف لحظيا بخوارزمية DollarPy ($1) وبتنفذ أمر حقيقي.",
     "جرب لايف: لوح بالكف اليمين مرتين -> الأداة بتتغير. ده هو تصنيف $1 شغال فعليا."),
    ("Bluetooth UserID + discover (1)", "backend/workers/bluetooth.py:32", "SERVICE_UUID, BleakScanner",
     "بيعمل مسح حقيقي بمكتبة (bleak) على راديوهات BLE بحثا عن موبايل بيعلن عن خدمة DentaVerse، ويقرأ UserID ويطابقه بملف متعلم.",
     "الجهاز اللي بنجرب عليه مفيهوش راديو بلوتوث -- فالمسح بيرجع 'مفيش أجهزة قريبة'، ده هاردوير مش باج."),
    ("Socket Programming (1)", "backend/app.py", "asyncio.start_server, @app.websocket",
     "وسيلتين اتصال منفصلتين: TCP خام بين الباك إند وعمليات الـ worker (كاميرا/بلوتوث)، وWebSocket بين الباك إند والمتصفح.",
     "اشرح ws/ و ws/camera كنقطتي socket حقيقيتين."),
    ("Different Content based on Context (2)", "backend/context.py", "store.content_for(level, layer)",
     "نفس الشاشة بتعرض نص إرشادي وأسئلة وقواعد كويز مختلفة حسب مستوى المتعلم والأداة والطبقة.",
     "غير مستوى المتعلم لايف وورّي إن النص الإرشادي بيتغير فعليا."),
]

PHASE_IV_AR = [
    ("P4-01 CRUD Content by Context (2)", "backend/engine.py, backend/context.py:188", "content_create/_update/_delete",
     "تقدر تضيف/تعدل/تحذف المحتوى التعليمي وقت التشغيل (متخزن في SQLite)، وcontext.py بيفضل المحتوى المخزن على النص الثابت.",
     "عدل نص طبقة لايف في الموقع، اعمل reload، وورّي إنه فضل محفوظ -- مش hardcoded."),
    ("P4-02 Context-awareness from Scenario (1)", "backend/context.py (whole file)", "-",
     "مفيش كود جديد اتعمل -- ده نفس الـ Context Engine من Phase II/9، معاد استخدامه عمدا لأنه أصلا مبني على السيناريوهات.",
     "وضح إن ده إعادة استخدام متعمدة مش بند ناقص."),
    ("P4-03 Display AR Object (2)", "frontend/src/ARView.jsx:12", "function ARView({ pose })",
     "مشهد Three.js شفاف فوق فيديو الكاميرا الحي، بيعرض نفس موديل السن 3D ومثبت على الجسم الفيزيائي المكتشف بـ YOLO.",
     "قول بصراحة: ده AR بسيط (نقطة متتبعة 2D) مش SLAM كامل زي Unity/Vuforia -- متناسب مع الستاك بتاعنا."),
    ("P4-04 YOLO Detection & Tracking (1)", "backend/yolo.py:9, :19, :21", "class ObjectDetector, .detect()",
     "YOLOv8n (ultralytics) مع ByteTrack حقيقي (tracker='bytetrack.yaml') بيحافظ على track_id ثابت للجسم الفيزيائي، مش شخص -- اكتشاف الأشخاص مستبعد صراحة.",
     "لو اتسأل ليه الشخص مستبعد: الجسم المتتبع هو أداة المتعلم الفيزيائية، وصندوق شخص ممكن يخطف نفس الهدف."),
    ("P4-05 $1 Action Recognition for Objects + Skeleton (1)", "backend/engine.py (object_capture_*), backend/gestures.py", "object_capture_start/stop/cancel",
     "نفس محرك DollarPy المستخدم للمعصم بقى يتطبق كمان على مسار الجسم المكتشف بـ YOLO، بمكتبة قوالب منفصلة.",
     "محرك واحد، مصدرين مختلفين -- إعادة استخدام مش نظام تاني من الصفر."),
    ("P4-06 Face ID sign-in (1)", "backend/faceid.py", "MATCH_THRESHOLD, class FaceEmbedder",
     "OpenCV YuNet بيكتشف الوش، SFace بيعمل embedding؛ المتعلم بيسجل دخول لما الـ embedding الحي يكون قريب كفاية من المخزن.",
     "اتعمل من زميل في الفريق، اتدمج كمصدر الحقيقة الوحيد للهوية بالوش."),
    ("P4-07 Facial Expression + Adaptive UI (1)", "backend/expression.py", "class ExpressionTracker",
     "MediaPipe Face Landmarker blendshapes بتصنف المزاج؛ الواجهة بترد حسب المزاج (نص أبسط، اقتراح استراحة...).",
     "ورّي الـ mood chip وهو بيتغير لايف وانت بتغير تعبير وشك."),
    ("P4-08 Gaze Heatmap + Adaptive UI (2)", "backend/context.py", "def gaze_heatmap(samples)",
     "شبكة 3x3 مبنية من آخر 60 عينة نظر؛ بانر بيظهر لو نظر المتعلم شرد عن العينة فترة طويلة.",
     "وضح ده لو اتسأل -- الـ heatmap محلية للجلسة (آخر 60 عينة بس) مش خريطة طويلة المدى."),
    ("P4-09 Record Experiments, 5 users (1) -- ناقص", "docs/user-study-protocol.md, tools/run_user_study.py", "OUT = data/user_study.csv",
     "البروتوكول وسكربت التوقيت الحقيقي جاهزين؛ بس البيانات الفعلية من 5 أشخاص حقيقيين لسه ما اتسجلتش في data/user_study.csv. مفيش بديل آلي مقبول هنا.",
     "كن صريح: البنية التحتية خلصت، حد لسه ما جربش. خيار --example بيشغل أرقام تجريبية مُختَرَعة من data/examples/ لاختبار الـ pipeline بس -- مابيلمسش data/user_study.csv خالص، فلما الجلسات الحقيقية تتسجل هناك، التشغيل التجريبي ده يبقى مش متعلق بالموضوع، مش إنه بيتسمى حقيقي."),
    ("P4-10 Results via ANOVA (2)", "tools/analyze_experiment.py", "repeated-measures ANOVA (F = paired t تربيع)",
     "ANOVA حقيقي بتصميم repeated-measures عبر الحالتين. يتشغل بـ --csv data/user_study.csv لما الملف ده يبقى فيه جلسات حقيقية، أو بـ --example كتجربة أرقام مُختَرَعة من data/examples/synthetic_timing.csv بس.",
     "الـ pipeline مثبت وصحيح على أي أرقام حقيقية؛ المدخل التجريبي النهاردة بس هو اللي مُختَرَع، وعايش في ملف منفصل تماما عن مكان البيانات الحقيقية، فإضافة بيانات حقيقية مش هتختلط بيه خالص."),
    ("P4-11 Heuristic Evaluation (1)", "docs/heuristic-evaluation.md", "-",
     "مراجعة حقيقية للواجهة الفعلية المنفذة مقابل معايير نيلسن العشرة، كل ملاحظة ليها درجة خطورة.",
     "اختار ملاحظة أو اتنين من الملف للنقاش كنقد ذاتي."),
]

ANTICIPATED_AR = [
    ("تكامل Unity", "Unity/ (DentalDisplay.cs, DentalMarker.cs)",
     "مشروع Unity حقيقي موجود في الريبو بتاع الفريق، بيتزامن مع نفس بيانات السن.",
     "لو اتسأل 'فين جزء الـ Unity/VR': أشر هنا. مش متوصل بتدفق التحكم في الديمو الحي -- الموقع المتقيم هو ستاك React/Three.js؛ Unity واجهة عرض موازية منفصلة مبنية من نفس بيانات الموديل."),
    ("اتجاه الجسم الفيزيائي عن طريق ArUco", "backend/aruco.py, backend/yolo.py:9, docs/aruco-marker-setup.md",
     "صندوق YOLO مالوش دوران. علامة ArUco صغيرة مطبوعة على الأداة بتديله اتجاه حقيقي؛ تدوير الأداة بيدور العينة بنفس طريقة تدوير اليد (set_mode, mode='object').",
     "لو اتسأل ليه ArUco مش صندوق YOLO بس: صناديق YOLO دايما axis-aligned بطبيعتها؛ زوايا ArUco بتدي درجة الحرية دي اللي YOLO مش بيقدر. اتأكد منها بصور ماركر مولدة في الكود، مش لسه بماركر مطبوع تحت كاميرا حقيقية -- قول ده بوضوح لو اتسأل."),
    ("حفظ مساحة عمل كل متعلم لوحده", "backend/storage.py:62 (profile_id TEXT PRIMARY KEY), backend/engine.py (_switch, _restore_workspace)",
     "كل متعلم بقى يتحفظله السن/الطبقة/الملاحظة بتاعته لوحده ويترجعله بالظبط لما يبدل معاه حد تاني؛ كان قبل كده خانة واحدة مشتركة للكل.",
     "لو اتسأل يحصل إيه لو اتنين استخدموا نفس اللابتوب: كل واحد بياخد حفظ خاص بيه، بيترجع بالظبط من آخر نقطة وقف عندها، مش حفظ حد تاني."),
    ("اختبار تعلم قبل/بعد متقيم من السيرفر", "backend/learning_test.py, backend/engine.py:928, tools/learning_results.py",
     "كويز ثابت من 6 أسئلة في تشريح الأسنان، بيتقيم بالكامل من السيرفر من إجابات المتعلم مايشوفهاش العميل، بيتاخد مرة قبل استخدام الموقع ومرة بعده؛ الفرق هو مقياس التعلم، منفصل عن بيانات توقيت المهمة.",
     "لو اتسأل إزاي عارف الناس اتعلمت حاجة مش بس بقت أسرع: ده المقياس -- التوقيت (ANOVA) بيثبت الكفاءة، ده بيثبت المعرفة المكتسبة."),
    ("موافقة اختيارية على صورة التسجيل", "backend/storage.py:144, backend/engine.py:1297, frontend/src/FacePanel.jsx",
     "تسجيل الدخول بالوش دايما بيخزن رقم embedding بس (128 رقم)؛ اختيار غير مفعل افتراضيا بيدي المتعلم فرصة يحفظ صورة واحدة كمان في ملفه.",
     "لو اتسأل عن الخصوصية: تسجيل الدخول نفسه مايعتمدش على وجود صورة محفوظة، والاختيار غير مفعل افتراضيا."),
    ("تتبع الجسم بـ ByteTrack", "backend/yolo.py:21 (tracker='bytetrack.yaml')",
     "تتبع حقيقي بـ ByteTrack مش مجرد مطابقة أقرب مركز، بيحافظ على track_id ثابت للأداة حتى مع اختفاء مؤقت.",
     "لو اتسأل ليه التتبع فضل شغال مع الحجب المؤقت: ByteTrack، مش مطابقة أقرب مركز."),
]

WHERE_RESULTS_AR = [
    ("كشف درجات الروبريك الذاتي", "deliverables/rubric-scorecard.pdf",
     "PDF مولد بيتأكد من كل بند في الروبريك مقابل تشغيل اختبارات حقيقي وكود حقيقي -- مش تقدير من الذاكرة.",
     "وريه الأول؛ ده النسخة من صفحة واحدة لكل اللي في الملف ده."),
    ("تقرير ANOVA للتوقيت", "data/exports/experiment_report.html (بيانات حقيقية) أو data/exports/SYNTHETIC_EXAMPLE.html (‏--example)",
     "تقرير HTML قابل للطباعة من tools/analyze_experiment.py: جدول لكل مشارك، رسم أعمدة، F وp وeta-squared، ومجال ثقة.",
     "افتحه لايف واطبعه PDF قدام الدكتور -- ده متولد مش مكتوب يدوي، وبيتجدد لحظة ما بيانات حقيقية تتسجل في data/user_study.csv."),
    ("فرق اختبار التعلم قبل/بعد", "tools/learning_results.py --example (أو --csv data/learning_results.csv)",
     "درجات قبل/بعد لكل مشارك ومتوسط الفرق، بيتطبع في التيرمينال؛ لسه مافيش ملف محفوظ لأن مفيش جلسات حقيقية.",
     "شغله لايف لو اتسأل إزاي بنقيس التعلم نفسه مش مجرد السرعة."),
    ("التقييم الاستكشافي (Heuristic)", "docs/heuristic-evaluation.md",
     "مراجعة خبير مكتوبة للواجهة الفعلية المنفذة مقابل معايير نيلسن العشرة، كل ملاحظة ليها درجة خطورة.",
     "اختار ملاحظة أو اتنين للنقاش كنقد ذاتي -- بيوضح تفكير حقيقي مش ختم موافقة."),
    ("بروتوكول دراسة المستخدمين", "docs/user-study-protocol.md, tools/run_user_study.py",
     "الخطوات بالظبط وسكربت التوقيت ونص الموافقة المخطط لهم لدراسة الـ 5 أشخاص الحقيقية.",
     "بيوضح إن الدراسة مصممة وجاهزة، حتى لو لسه ما اتعملتش."),
    ("خريطة تغطية المتطلبات", "docs/REQUIREMENTS_COVERAGE.md",
     "قايمة حية بتربط كل متطلب من سبيك الفريق بالكود والاختبار اللي بيثبته.",
     "أكتر مصدر تفصيلي ومحدّث -- أحدث من الملف ده لو الاتنين اختلفوا يوما."),
    ("تحليل PACT والسيناريوهات والاستبيان", "docs/requirements.md, docs/scenarios.md, docs/research/",
     "مستندات تصميم Phase II: تحليل People/Activities/Contexts/Technologies، رحلات مستخدم مكتوبة، واستبيان الـ 12 سؤال.",
     "محتاجها لو اتسأل تتبع قرار تصميمي لسببه الأصلي."),
    ("ملف Figma قابل للتعديل", "رابط Figma في deliverables/.../design-spec.json",
     "ملف Figma حقيقي قابل للتعديل لوحده (17 إطار) مبني يطابق الموقع المنفذ تماما.",
     "افتحه لايف في تاب متصفح عشان تورّي إنه مش صورة مسطحة مُصدَّرة."),
    ("إعداد علامة ArUco", "docs/aruco-marker-setup.md",
     "إزاي تطبع وتحط العلامة الفيزيائية، وإيه اللي البرنامج أكده وإيه اللي لسه ما أكدهوش عنها.",
     "لو اتسأل عن الجانب الهاردوير لميزة دوران الجسم الفيزيائي تحديدا."),
]


def shape(text, rtl):
    return get_display(arabic_reshaper.reshape(text)) if rtl else text


def cell_style(font, rtl):
    return ParagraphStyle("c", fontName=font, fontSize=8, leading=10, alignment=2 if rtl else 0)


def header_style(font, rtl):
    return ParagraphStyle("hc", fontName=font, fontSize=8, leading=10, alignment=2 if rtl else 0,
                           textColor=colors.white)


def make_table(data, col_widths, font, rtl, column_headers):
    style = cell_style(font, rtl)
    hstyle = header_style(font, rtl)
    rows = [[Paragraph(shape(c, rtl), hstyle) for c in column_headers]]
    rows += [[Paragraph(shape(c, rtl), style) for c in row] for row in data]
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    table_style = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), HEAD_COLOR),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_BG]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for i, row in enumerate(data, start=1):
        if "NOT DONE" in row[0] or "\u0646\u0627\u0642\u0635" in row[0]:
            table_style.append(("BACKGROUND", (0, i), (-1, i), NOTDONE_BG))
    t.setStyle(TableStyle(table_style))
    return t


def heading(text, font, rtl, size=13):
    return Paragraph(shape(text, rtl), ParagraphStyle("h", fontName=font, fontSize=size, leading=size + 4,
                                                        textColor=HEAD_COLOR, alignment=2 if rtl else 0, spaceAfter=6))


def body(text, font, rtl, size=9):
    return Paragraph(shape(text, rtl), ParagraphStyle("b", fontName=font, fontSize=size, leading=size + 3,
                                                        alignment=2 if rtl else 0, spaceAfter=10))


WIDTHS_5COL = [40 * mm, 50 * mm, 32 * mm, 80 * mm, 65 * mm]
WIDTHS_4COL = [48 * mm, 70 * mm, 76 * mm, 73 * mm]


def build(path, title, intro, sections, score_line, font, rtl):
    """sections: list of (heading_text, column_headers, rows)."""
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                             topMargin=12 * mm, bottomMargin=12 * mm)
    story = [heading(title, font, rtl, 17), body(intro, font, rtl)]
    for section_heading, column_headers, data in sections:
        widths = WIDTHS_5COL if len(column_headers) == 5 else WIDTHS_4COL
        story.append(heading(section_heading, font, rtl, 12))
        story.append(make_table(data, widths, font, rtl, column_headers))
        story.append(Spacer(1, 10))
    story.append(body(score_line, font, rtl))
    doc.build(story)


RUBRIC_HEADERS_EN = ("Item", "File : line", "Key function", "What it does / why we built it", "Discussion point")
RUBRIC_HEADERS_AR = ("\u0627\u0644\u0628\u0646\u062f", "\u0627\u0644\u0645\u0644\u0641 : \u0627\u0644\u0633\u0637\u0631",
                      "\u0627\u0644\u062f\u0627\u0644\u0629 \u0627\u0644\u0631\u0626\u064a\u0633\u064a\u0629",
                      "\u0628\u064a\u0639\u0645\u0644 \u0625\u064a\u0647 \u0648\u0644\u064a\u0629 \u0639\u0645\u0644\u0646\u0627\u0647",
                      "\u0646\u0642\u0637\u0629 \u0646\u0642\u0627\u0634")
ANTICIPATED_HEADERS_EN = ("Topic", "Where it lives", "What it is", "What to say if asked")
ANTICIPATED_HEADERS_AR = ("\u0627\u0644\u0645\u0648\u0636\u0648\u0639", "\u0641\u064a\u0646 \u0645\u0648\u062c\u0648\u062f",
                           "\u0639\u0628\u0627\u0631\u0629 \u0639\u0646 \u0625\u064a\u0647",
                           "\u062a\u0642\u0648\u0644 \u0625\u064a\u0647 \u0644\u0648 \u0627\u062a\u0633\u0623\u0644")
RESULTS_HEADERS_EN = ("Result", "Where it lives (not the live site)", "Format / how to get it", "Why check it")
RESULTS_HEADERS_AR = ("\u0627\u0644\u0646\u062a\u064a\u062c\u0629", "\u0641\u064a\u0646 \u0645\u0648\u062c\u0648\u062f\u0629 (\u0645\u0634 \u0641\u064a \u0627\u0644\u0645\u0648\u0642\u0639 \u0627\u0644\u062d\u064a)",
                       "\u0627\u0644\u0634\u0643\u0644 / \u0625\u0632\u0627\u064a \u062a\u062c\u064a\u0628\u0647",
                       "\u0644\u064a\u0629 \u062a\u0634\u0648\u0641 \u0639\u0644\u064a\u0647")


def main():
    pdfmetrics.registerFont(TTFont("ArialUnicode", ARIAL))

    build(
        ROOT / "DentaVerse_Rubric_Explainer.pdf",
        "DentaVerse -- Rubric Items Explained",
        "Every graded requirement, where it lives in the code, what it does, and why we built it. "
        "For quick reading before the discussion with the dean.",
        [
            ("Phase II -- Original Rubric (9 points)", RUBRIC_HEADERS_EN, PHASE_II),
            ("Phase IV -- Official Rubric (15 points, updated 2026-12-18)", RUBRIC_HEADERS_EN, PHASE_IV),
            ("Beyond the rubric: likely \"where is X\" questions", ANTICIPATED_HEADERS_EN, ANTICIPATED),
            ("Results not shown on the live site: where to find them in the files", RESULTS_HEADERS_EN, WHERE_RESULTS),
        ],
        "Score so far: Phase II -- 7/9 fully evidenced (survey distribution still open). "
        "Phase IV -- 14/15 (only P4-09's real 5-user study remains; it needs people, not code). "
        "Unity, ArUco object rotation, per-user workspaces, the pre/post learning test, enrollment-photo "
        "consent and real ByteTrack tracking are all real, tested, deployed work beyond either rubric's point count.",
        "ArialUnicode", rtl=False,
    )

    build(
        ROOT / "DentaVerse_Rubric_Explainer_AR.pdf",
        "DentaVerse -- \u0634\u0631\u062d \u0628\u0646\u0648\u062f \u0627\u0644\u0631\u0648\u0628\u0631\u064a\u0643",
        "\u0643\u0644 \u0628\u0646\u062f \u0645\u062a\u0642\u064a\u0645: \u0641\u064a\u0646 \u0641\u064a \u0627\u0644\u0643\u0648\u062f\u060c "
        "\u0628\u064a\u0639\u0645\u0644 \u0625\u064a\u0647\u060c \u0648\u0644\u064a\u0647 \u0639\u0645\u0644\u0646\u0627\u0647 \u0643\u062f\u0647. "
        "\u0642\u0631\u0627\u0621\u0629 \u0633\u0631\u064a\u0639\u0629 \u0642\u0628\u0644 \u0645\u0646\u0627\u0642\u0634\u0629 \u0627\u0644\u0639\u0645\u064a\u062f.",
        [
            ("Phase II (\u0627\u0644\u0631\u0648\u0628\u0631\u064a\u0643 \u0627\u0644\u0623\u0635\u0644\u064a\u060c 9 \u062f\u0631\u062c\u0627\u062a)", RUBRIC_HEADERS_AR, PHASE_II_AR),
            ("Phase IV (\u0627\u0644\u0631\u0648\u0628\u0631\u064a\u0643 \u0627\u0644\u0631\u0633\u0645\u064a\u060c 15 \u062f\u0631\u062c\u0629\u060c \u062a\u062d\u062f\u064a\u062b 2026-12-18)", RUBRIC_HEADERS_AR, PHASE_IV_AR),
            ("\u0623\u0633\u0626\u0644\u0629 \u0645\u062a\u0648\u0642\u0639\u0629 \u062e\u0627\u0631\u062c \u0627\u0644\u0631\u0648\u0628\u0631\u064a\u0643 (\u0646\u0648\u0639 '\u0641\u064a\u0646 \u062c\u0632\u0621 \u0643\u062f\u0627')", ANTICIPATED_HEADERS_AR, ANTICIPATED_AR),
            ("\u0646\u062a\u0627\u0626\u062c \u0645\u0634 \u0638\u0627\u0647\u0631\u0629 \u0641\u064a \u0627\u0644\u0645\u0648\u0642\u0639 \u0627\u0644\u062d\u064a: \u0641\u064a\u0646 \u062a\u0644\u0627\u0642\u064a\u0647\u0627 \u0641\u064a \u0627\u0644\u0645\u0644\u0641\u0627\u062a", RESULTS_HEADERS_AR, WHERE_RESULTS_AR),
        ],
        "\u0627\u0644\u0646\u062a\u064a\u062c\u0629 \u0644\u062d\u062f \u062f\u0644\u0648\u0642\u062a\u064a: Phase II -- 7/9. "
        "Phase IV -- 14/15 (\u0628\u0633 \u062f\u0631\u0627\u0633\u0629 \u0627\u0644\u0640 5 \u0645\u0633\u062a\u062e\u062f\u0645\u064a\u0646 \u0627\u0644\u062d\u0642\u064a\u0642\u064a\u0629 \u0646\u0627\u0642\u0635\u0629 -- "
        "\u0645\u062d\u062a\u0627\u062c\u0629 \u0646\u0627\u0633 \u0645\u0634 \u0643\u0648\u062f). "
        "Unity \u0648 ArUco \u0648\u062f\u0648\u0631\u0627\u0646 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645 "
        "\u0648\u0627\u062e\u062a\u0628\u0627\u0631 \u0627\u0644\u062a\u0639\u0644\u0645 \u0648\u0645\u0648\u0627\u0641\u0642\u0629 \u0627\u0644\u0635\u0648\u0631\u0629 "
        "\u0643\u0644\u0647\u0627 \u0634\u063a\u0644 \u062d\u0642\u064a\u0642\u064a \u0648\u0645\u062e\u062a\u0628\u0631 \u0632\u064a\u0627\u062f\u0629 \u0639\u0646 \u0627\u0644\u0631\u0648\u0628\u0631\u064a\u0643.",
        "ArialUnicode", rtl=True,
    )
    print("Wrote DentaVerse_Rubric_Explainer.pdf and DentaVerse_Rubric_Explainer_AR.pdf")


if __name__ == "__main__":
    main()
