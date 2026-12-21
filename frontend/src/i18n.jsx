import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

const STORAGE_KEY = "dv-lang";

// Default stays "en" so existing behavior (and e2e tests, which assert on
// English strings) is unchanged unless someone explicitly switches language.
function readStoredLang() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored === "ar" ? "ar" : "en";
  } catch {
    return "en";
  }
}

const translations = {
  en: {
    "app.studio": "Studio",
    "app.atlas": "Anatomy atlas",
    "app.setup": "Session setup",
    "app.quiz": "Molar quiz",
    "app.journal": "Session journal",
    "app.gestureGuide": "Gesture guide",
    "app.preferences": "Preferences",
    "lang.toggle": "العربية",
    "lang.toggleAria": "Switch to Arabic",
    "studio.openAtlas": "Open anatomy atlas",
    "studio.setupGestures": "Set up gestures",
    "studio.specimenSeries": "The specimen series",
    "studio.continuePractice": "Continue your practice",
    "studio.heading1": "Knowledge,",
    "studio.heading2": "within reach.",
    "studio.sub1": "Explore dental anatomy through movement.",
    "studio.sub2": "Wind down with a short quiz to check what you remember.",
    "studio.newToGestures": "New to gestures?",
    "studio.newToGesturesSub": "A short guide to working in the air.",
    "studio.learnGestures": "Learn the gestures",
    "studio.testYourself": "Test yourself",
    "studio.testYourselfSub": "Eight questions on the first molar, with hints.",
    "studio.startQuiz": "Start the quiz",
    "atlas.title": "Anatomy atlas",
    "atlas.heading": "A closer look starts here.",
    "atlas.sub": "Explore the dentition, then isolate a specimen for focused study.",
    "atlas.searchPlaceholder": "Search by tooth name or FDI number",
    "atlas.clearSearch": "Clear search",
    "atlas.findSpecimen": "Find your specimen.",
    "atlas.chooseTooth": "Choose a highlighted tooth to begin.",
    "atlas.inspectSpecimen": "Inspect specimen",
    "setup.title": "Camera and identity",
    "setup.heading": "Your hands are the interface.",
    "setup.sub": "Connect your identity, then prepare a comfortable space for movement.",
    "setup.liveTracking": "Live hand tracking",
    "setup.useDeviceCamera": "Use this device's camera",
    "setup.stopBrowserCamera": "Stop browser camera",
    "setup.starting": "Starting…",
    "setup.loadingModel": "Downloading hand-tracking model (~20MB, first time only)…",
    "setup.continueGestures": "Enter with gestures",
    "setup.continueHandControls": "Continue with hand controls",
    "setup.continueMouse": "Continue with mouse & keyboard",
    "voice.readAloud": "Read aloud",
    "voice.stopReading": "Stop reading",
    "quiz.question": "Question",
    "quiz.of": "of",
    "quiz.level": "level",
    "quiz.correct": "correct",
    "quiz.showHint": "Show a hint",
    "quiz.correctFeedback": "Correct.",
    "quiz.timeUp": "Time's up. The answer is",
    "quiz.notQuite": "Not quite. The answer is",
    "quiz.seeResults": "See results",
    "quiz.nextQuestion": "Next question",
    "quiz.leaveQuiz": "Leave quiz",
    "quiz.excellent": "Excellent. You know this molar well.",
    "quiz.goodWork": "Good work. Revisit the layers you missed.",
    "quiz.goodStart": "A good start. Explore the specimen again, then retry.",
    "quiz.linkPhoneHint": "Link your phone in Session setup to keep your score on the leaderboard.",
    "quiz.saving": "Saving your result…",
    "quiz.savedTo": "Saved to",
    "quiz.savedToSuffix": "results.",
    "quiz.leaderboard": "Leaderboard",
    "quiz.noResults": "No saved results yet.",
    "quiz.exportCsv": "Export leaderboard as CSV",
    "quiz.playAgain": "Play again",
    "quiz.backToSpecimen": "Back to the specimen",
    "gate.phoneSignIn": "DentaVerse · phone sign-in",
    "gate.linkThisPhone": "Link this phone to you",
    "gate.signInWithPhone": "Sign in with your phone",
    "gate.workspaceLocked": "Workspace locked",
    "gate.locked": "Locked",
    "gate.lockedLead": "{user}'s phone moved away, so this workspace is locked. Bring {device} back near the laptop to continue exactly where you stopped.",
    "gate.thePhone": "the phone",
    "gate.signInAsSomeoneElse": "Sign in as someone else",
    "gate.introLead": "Your phone is your key. Link it once; afterwards DentaVerse opens your own workspace whenever the phone is near, and locks it when you leave.",
    "gate.noMouseNeeded": "No mouse needed: raise your right hand, move your palm to steer the pointer and pinch thumb and index finger to click.",
    "gate.linkMyPhone": "Link my phone",
    "gate.lookingForPhone": "Looking for your phone…",
    "gate.keepBluetoothOn": "Keep Bluetooth on and the phone near the laptop. It takes a few seconds.",
    "gate.whoAreYou": "Several linked phones are near. Who are you?",
    "gate.newLearner": "New learner? Link a phone",
    "gate.phoneOnly": "phone",
    "gate.faceOnly": "face only",
    "gate.near": "near",
    "gate.notFound": "not found",
    "gate.starting": "starting",
    "gate.inView": "in view",
    "gate.face": "face",
    "gate.step1": "On your iPhone open Settings → Bluetooth and keep that screen open.",
    "gate.step2": "Choose your phone below. The list keeps updating by itself.",
    "gate.searching": "Searching…",
    "gate.searchNow": "Search now",
    "gate.back": "Back",
    "gate.phoneNameHidden": "Phone (name not shown yet)",
    "gate.paired": "Paired",
    "gate.thatsMe": "That's me",
    "gate.thisIsMyPhone": "This is my phone",
    "gate.iphoneHidden": "Your iPhone is next to the laptop but hidden.",
    "gate.iphoneHiddenHint": "Unlock it, open Settings → Bluetooth and stay on that screen. It appears here within about 15 seconds.",
    "gate.searchingPhones": "Searching for phones… Keep Settings → Bluetooth open on the iPhone; the list updates by itself.",
    "gate.yourName": "Your name",
    "gate.namePlaceholder": "Type with the keys below",
    "gate.pairingWait": "Asking your phone to pair… keep Settings → Bluetooth open.",
    "gate.tapPair": "Tap Pair on your iPhone",
    "gate.theCodeIs": "the code is",
    "gate.pairedSigningIn": "Paired. Signing you in…",
    "gate.tryPairingAgain": "Try pairing again",
    "gate.pairAndSignIn": "Pair & sign in",
    "gate.signIn": "Sign in",
    "gate.chooseAnotherPhone": "Choose another phone",
    "gate.yourPhone": "Your phone",
    "level.beginner": "Beginner",
    "level.beginnerHint": "2nd–3rd year",
    "level.experienced": "Experienced",
    "level.experiencedHint": "Final year",
    "level.demonstrator": "Demonstrator",
    "level.demonstratorHint": "Teaching staff",
  },
  ar: {
    "app.studio": "الاستوديو",
    "app.atlas": "أطلس التشريح",
    "app.setup": "إعداد الجلسة",
    "app.quiz": "اختبار الضرس",
    "app.journal": "سجل الجلسة",
    "app.gestureGuide": "دليل الإيماءات",
    "app.preferences": "التفضيلات",
    "lang.toggle": "English",
    "lang.toggleAria": "التبديل إلى الإنجليزية",
    "studio.openAtlas": "افتح أطلس التشريح",
    "studio.setupGestures": "إعداد الإيماءات",
    "studio.specimenSeries": "سلسلة العينات",
    "studio.continuePractice": "تابع تدريبك",
    "studio.heading1": "المعرفة",
    "studio.heading2": "في متناول يدك.",
    "studio.sub1": "استكشف تشريح الأسنان من خلال الحركة.",
    "studio.sub2": "اختم يومك باختبار قصير لمراجعة ما تتذكره.",
    "studio.newToGestures": "جديد على الإيماءات؟",
    "studio.newToGesturesSub": "دليل قصير للعمل في الهواء.",
    "studio.learnGestures": "تعلّم الإيماءات",
    "studio.testYourself": "اختبر نفسك",
    "studio.testYourselfSub": "ثماني أسئلة عن الضرس الأول، مع تلميحات.",
    "studio.startQuiz": "ابدأ الاختبار",
    "atlas.title": "أطلس التشريح",
    "atlas.heading": "نظرة أقرب تبدأ من هنا.",
    "atlas.sub": "استكشف طاقم الأسنان، ثم اعزل عينة للدراسة المركّزة.",
    "atlas.searchPlaceholder": "ابحث باسم السن أو رقم FDI",
    "atlas.clearSearch": "مسح البحث",
    "atlas.findSpecimen": "ابحث عن عينتك.",
    "atlas.chooseTooth": "اختر سنًا مميزًا للبدء.",
    "atlas.inspectSpecimen": "افحص العينة",
    "setup.title": "الكاميرا والهوية",
    "setup.heading": "يداك هما الواجهة.",
    "setup.sub": "اربط هويتك، ثم جهّز مساحة مريحة للحركة.",
    "setup.liveTracking": "تتبع اليد المباشر",
    "setup.useDeviceCamera": "استخدم كاميرا هذا الجهاز",
    "setup.stopBrowserCamera": "أوقف كاميرا المتصفح",
    "setup.starting": "جارٍ البدء…",
    "setup.loadingModel": "جارٍ تنزيل نموذج تتبع اليد (~20 ميغابايت، مرة واحدة فقط)…",
    "setup.continueGestures": "ابدأ بالإيماءات",
    "setup.continueHandControls": "تابع بالتحكم اليدوي",
    "setup.continueMouse": "تابع بالفأرة ولوحة المفاتيح",
    "voice.readAloud": "اقرأ بصوت عالٍ",
    "voice.stopReading": "أوقف القراءة",
    "quiz.question": "سؤال",
    "quiz.of": "من",
    "quiz.level": "مستوى",
    "quiz.correct": "إجابات صحيحة",
    "quiz.showHint": "أظهر تلميحًا",
    "quiz.correctFeedback": "إجابة صحيحة.",
    "quiz.timeUp": "انتهى الوقت. الإجابة الصحيحة هي",
    "quiz.notQuite": "ليست صحيحة تمامًا. الإجابة الصحيحة هي",
    "quiz.seeResults": "عرض النتائج",
    "quiz.nextQuestion": "السؤال التالي",
    "quiz.leaveQuiz": "مغادرة الاختبار",
    "quiz.excellent": "ممتاز. أنت تعرف هذا الضرس جيدًا.",
    "quiz.goodWork": "عمل جيد. راجع الطبقات التي أخطأت فيها.",
    "quiz.goodStart": "بداية جيدة. استكشف العينة مرة أخرى ثم أعد المحاولة.",
    "quiz.linkPhoneHint": "اربط هاتفك في إعداد الجلسة للحفاظ على نتيجتك في لوحة المتصدرين.",
    "quiz.saving": "جارٍ حفظ نتيجتك…",
    "quiz.savedTo": "تم الحفظ في نتائج",
    "quiz.savedToSuffix": ".",
    "quiz.leaderboard": "لوحة المتصدرين",
    "quiz.noResults": "لا توجد نتائج محفوظة بعد.",
    "quiz.exportCsv": "تصدير لوحة المتصدرين كملف CSV",
    "quiz.playAgain": "العب مرة أخرى",
    "quiz.backToSpecimen": "العودة إلى العينة",
    "gate.phoneSignIn": "DentaVerse · تسجيل الدخول بالهاتف",
    "gate.linkThisPhone": "اربط هذا الهاتف بك",
    "gate.signInWithPhone": "سجّل الدخول باستخدام هاتفك",
    "gate.workspaceLocked": "مساحة العمل مقفلة",
    "gate.locked": "مقفل",
    "gate.lockedLead": "ابتعد هاتف {user}، لذا تم قفل مساحة العمل هذه. أعد {device} بالقرب من الحاسوب للمتابعة من حيث توقفت تمامًا.",
    "gate.thePhone": "الهاتف",
    "gate.signInAsSomeoneElse": "تسجيل الدخول كشخص آخر",
    "gate.introLead": "هاتفك هو مفتاحك. اربطه مرة واحدة؛ بعدها يفتح DentaVerse مساحة عملك الخاصة كلما كان الهاتف قريبًا، ويقفلها عند مغادرتك.",
    "gate.noMouseNeeded": "لا حاجة للفأرة: ارفع يدك اليمنى، وحرّك راحتك لتوجيه المؤشر، واقرص بين الإبهام والسبابة للنقر.",
    "gate.linkMyPhone": "اربط هاتفي",
    "gate.lookingForPhone": "جارٍ البحث عن هاتفك…",
    "gate.keepBluetoothOn": "أبقِ البلوتوث مفعّلًا والهاتف قريبًا من الحاسوب. يستغرق ذلك بضع ثوانٍ.",
    "gate.whoAreYou": "هناك عدة هواتف مرتبطة قريبة. من أنت؟",
    "gate.newLearner": "متدرّب جديد؟ اربط هاتفًا",
    "gate.phoneOnly": "هاتف",
    "gate.faceOnly": "الوجه فقط",
    "gate.near": "قريب",
    "gate.notFound": "غير موجود",
    "gate.starting": "جارٍ البدء",
    "gate.inView": "ظاهر",
    "gate.face": "الوجه",
    "gate.step1": "افتح على هاتفك الآيفون الإعدادات ← البلوتوث وأبقِ تلك الشاشة مفتوحة.",
    "gate.step2": "اختر هاتفك أدناه. تتحدث القائمة من تلقاء نفسها.",
    "gate.searching": "جارٍ البحث…",
    "gate.searchNow": "ابحث الآن",
    "gate.back": "رجوع",
    "gate.phoneNameHidden": "هاتف (الاسم غير ظاهر بعد)",
    "gate.paired": "مقترن",
    "gate.thatsMe": "هذا أنا",
    "gate.thisIsMyPhone": "هذا هاتفي",
    "gate.iphoneHidden": "هاتفك الآيفون بجانب الحاسوب لكنه مخفي.",
    "gate.iphoneHiddenHint": "افتح قفله، وافتح الإعدادات ← البلوتوث وابقَ على تلك الشاشة. سيظهر هنا خلال حوالي 15 ثانية.",
    "gate.searchingPhones": "جارٍ البحث عن هواتف… أبقِ الإعدادات ← البلوتوث مفتوحة على الآيفون؛ تتحدث القائمة من تلقاء نفسها.",
    "gate.yourName": "اسمك",
    "gate.namePlaceholder": "اكتب باستخدام المفاتيح أدناه",
    "gate.pairingWait": "جارٍ طلب الاقتران من هاتفك… أبقِ الإعدادات ← البلوتوث مفتوحة.",
    "gate.tapPair": "اضغط اقتران على هاتفك الآيفون",
    "gate.theCodeIs": "الرمز هو",
    "gate.pairedSigningIn": "تم الاقتران. جارٍ تسجيل دخولك…",
    "gate.tryPairingAgain": "أعد محاولة الاقتران",
    "gate.pairAndSignIn": "اقتران وتسجيل الدخول",
    "gate.signIn": "تسجيل الدخول",
    "gate.chooseAnotherPhone": "اختر هاتفًا آخر",
    "gate.yourPhone": "هاتفك",
    "level.beginner": "مبتدئ",
    "level.beginnerHint": "السنة الثانية–الثالثة",
    "level.experienced": "متمرّس",
    "level.experiencedHint": "السنة الأخيرة",
    "level.demonstrator": "معيد",
    "level.demonstratorHint": "طاقم التدريس",
  },
};

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [lang, setLang] = useState(readStoredLang);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch {
      /* ignore (private browsing, etc.) */
    }
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  const t = useCallback(
    (key) => translations[lang]?.[key] ?? translations.en[key] ?? key,
    [lang],
  );

  const toggle = useCallback(() => setLang((current) => (current === "en" ? "ar" : "en")), []);

  const value = useMemo(
    () => ({ lang, setLang, toggle, t, dir: lang === "ar" ? "rtl" : "ltr" }),
    [lang, t, toggle],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error("useLanguage must be used within a LanguageProvider");
  return ctx;
}

// Picks the field matching the current language from a bilingual payload
// shaped like { label: "...", label_ar: "..." } -- falls back to the English
// field when no Arabic translation was sent for that particular value yet.
export function pickText(obj, field, lang) {
  if (!obj) return undefined;
  if (lang === "ar" && obj[`${field}_ar`]) return obj[`${field}_ar`];
  return obj[field];
}
