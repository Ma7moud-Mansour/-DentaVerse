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
