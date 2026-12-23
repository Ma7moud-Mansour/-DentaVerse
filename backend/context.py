"""Authoritative context selection; the UI displays the returned content.

Context inputs and what they change:

* Identity (Bluetooth-linked learner level)  -> guidance depth, prompts, quiz difficulty.
* Time of day (local clock)                 -> greeting, suggested activity, dark theme at night.
* Viewing distance (face size, proxemics)   -> interface scale and how much text is shown.
* Audience (two or more faces)              -> presentation mode: large labels, private notes hidden.
* Presence (camera and phone)               -> pause on leaving, welcome back on return.
* Arm fatigue (sustained mid-air use)       -> rest suggestion.
* Facial expression (MediaPipe blendshapes) -> confused: simpler text + hint + read aloud; tired: break;
                                               happy: challenge; surprised: extra detail; sad: reassurance.
* Layer, tool and pause state               -> task text and control help.
"""
from datetime import datetime

GUIDANCE = {
    "beginner": {
        "title": "Start with the first molar",
        "title_ar": "ابدأ بالضرس الأول",
        "description": "Find tooth 16 in the upper-right quadrant. Isolate it, turn the specimen and explore the layers one at a time.",
        "description_ar": "ابحث عن السن رقم 16 في الربع العلوي الأيمن. اعزله، أدر العينة واستكشف الطبقات واحدة تلو الأخرى.",
        "prompts": ["FDI 16 means the upper-right first permanent molar.", "The crown is the part normally visible above the gum.", "Choose a layer to learn what lies beneath the surface."],
        "prompts_ar": ["FDI 16 يعني الضرس الأول الدائم العلوي الأيمن.", "التاج هو الجزء الظاهر عادةً فوق اللثة.", "اختر طبقة لتتعرف على ما يكمن تحت السطح."],
    },
    "experienced": {
        "title": "Explore structure and relationships",
        "title_ar": "استكشف البنية والعلاقات",
        "description": "Use a self-directed inspection of FDI 16. Relate external form to the internal tissues, then document one spatial observation.",
        "description_ar": "قم بفحص ذاتي الدافع للسن FDI 16. اربط الشكل الخارجي بالأنسجة الداخلية، ثم سجّل ملاحظة مكانية واحدة.",
        "prompts": ["Compare crown form and root arrangement from different angles.", "Describe how dentin surrounds the pulp space.", "How does the selected viewpoint change what a mirror could reveal?"],
        "prompts_ar": ["قارن شكل التاج وترتيب الجذور من زوايا مختلفة.", "صف كيف يحيط العاج بحجرة اللب.", "كيف تغيّر وجهة النظر المختارة ما يمكن أن تكشفه المرآة؟"],
    },
    "demonstrator": {
        "title": "Lead a guided explanation",
        "title_ar": "قُد شرحًا موجّهًا",
        "description": "Keep the tooth identity and active tool visible. Use the layers as discussion prompts for the group.",
        "description_ar": "أبقِ هوية السن والأداة النشطة ظاهرة. استخدم الطبقات كنقاط نقاش للمجموعة.",
        "prompts": ["Ask the group to explain FDI 16 before isolating it.", "Reveal the tissue layers and invite learners to name each one.", "Pause at a useful viewpoint and compare learners' observations."],
        "prompts_ar": ["اطلب من المجموعة شرح FDI 16 قبل عزله.", "اكشف طبقات النسيج وادعُ المتعلمين لتسمية كل واحدة.", "توقف عند وجهة نظر مفيدة وقارن ملاحظات المتعلمين."],
    },
}
LAYERS = {
    "surface": ("External form", "Rotate the specimen to compare the crown and roots.",
                "الشكل الخارجي", "أدر العينة لمقارنة التاج والجذور."),
    "enamel": ("Enamel", "Enamel forms the hard outer covering of the crown. It is the most mineralised tissue in the body.",
               "المينا", "تشكّل المينا الغطاء الخارجي الصلب للتاج. وهي النسيج الأكثر تمعدنًا في الجسم."),
    "dentin": ("Dentin", "Dentin lies beneath enamel in the crown and surrounds the pulp space.",
               "العاج", "يقع العاج تحت المينا في التاج ويحيط بحجرة اللب."),
    "pulp": ("Pulp", "The pulp is soft tissue within the internal pulp space, carrying nerves and blood vessels; this view is schematic.",
             "اللب", "اللب نسيج رخو داخل حجرة اللب، يحمل الأعصاب والأوعية الدموية؛ هذا العرض تخطيطي."),
}
LAYER_ORDER = ("surface", "enamel", "dentin", "pulp")
# Detail shown to experienced learners in addition to the core layer text.
LAYER_DEPTH = {
    "surface": "Note the three roots: two buccal and one palatal, the palatal root being the longest.",
    "enamel": "Enamel is about 96% mineral by weight and is formed by ameloblasts; it cannot regenerate.",
    "dentin": "Dentin is about 70% mineral and is formed by odontoblasts, whose processes run in dentinal tubules.",
    "pulp": "The pulp chamber continues into root canals; the tissue keeps forming secondary dentin throughout life.",
}
LAYER_DEPTH_AR = {
    "surface": "لاحظ الجذور الثلاثة: جذران شدقيان وجذر حنكي، والجذر الحنكي هو الأطول.",
    "enamel": "المينا حوالي 96% معادن بالوزن وتتشكل بواسطة بانيات المينا؛ لا يمكنها التجدد.",
    "dentin": "العاج حوالي 70% معادن ويتشكل بواسطة بانيات العاج، التي تمتد نتوءاتها في الأنيبيبات العاجية.",
    "pulp": "تستمر حجرة اللب في قنوات الجذر؛ ويستمر النسيج في تكوين عاج ثانوي طوال الحياة.",
}
# Plain-language hints shown when the learner looks confused or discouraged.
LAYER_HINTS = {
    "surface": "Tip: the crown is the white part on top; the three roots below anchor the tooth in the jaw.",
    "enamel": "Tip: enamel is the hard outer shell of the crown, like a protective helmet.",
    "dentin": "Tip: dentin is the yellowish layer under the enamel and makes up most of the tooth.",
    "pulp": "Tip: the pulp is the soft centre that holds the tooth's nerves and blood vessels.",
}
LAYER_HINTS_AR = {
    "surface": "تلميح: التاج هو الجزء الأبيض في الأعلى؛ الجذور الثلاثة أسفله تثبّت السن في الفك.",
    "enamel": "تلميح: المينا هي القشرة الخارجية الصلبة للتاج، مثل خوذة واقية.",
    "dentin": "تلميح: العاج هو الطبقة الصفراء تحت المينا وتشكّل معظم السن.",
    "pulp": "تلميح: اللب هو المركز الرخو الذي يحتوي أعصاب السن وأوعيته الدموية.",
}
LEVEL_QUIZ = {"beginner": {"hints": True, "seconds": None}, "experienced": {"hints": False, "seconds": 20},
              "demonstrator": {"hints": False, "seconds": None}}
# Arabic names for non-"hand" tools, used in the hand-mode tool_help_ar sentence.
TOOL_NAMES_AR = {"mirror": "المرآة", "probe": "المسبار", "explorer": "المستكشف"}


def time_context(now: datetime | None = None) -> dict:
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return {"period": "morning", "greeting": "Good morning", "greeting_ar": "صباح الخير",
                "suggestion": "A fresh start: try the guided molar exercise.",
                "suggestion_ar": "بداية جديدة: جرّب تمرين الضرس الموجّه.", "theme": "light"}
    if 12 <= hour < 17:
        return {"period": "afternoon", "greeting": "Good afternoon", "greeting_ar": "طاب نهارك",
                "suggestion": "Keep momentum: explore one tissue layer in depth.",
                "suggestion_ar": "حافظ على الزخم: استكشف طبقة نسيجية واحدة بعمق.", "theme": "light"}
    if 17 <= hour < 21:
        return {"period": "evening", "greeting": "Good evening", "greeting_ar": "مساء الخير",
                "suggestion": "Wind down with a short quiz to check what you remember.",
                "suggestion_ar": "اختم يومك باختبار قصير لمراجعة ما تتذكره.", "theme": "light"}
    return {"period": "night", "greeting": "Working late", "greeting_ar": "تعمل حتى وقت متأخر",
            "suggestion": "Night mode is on. Keep it short: a quick quiz, then rest.",
            "suggestion_ar": "وضع الليل مفعّل. اجعلها قصيرة: اختبار سريع، ثم ارتح.", "theme": "dark"}


EMOTION_BANNERS = {
    "confused": "This part looks tricky. The text below is simpler now, and there is a hint. Want it read aloud?",
    "tired": "You look tired. A short break helps you remember more.",
    "happy": "You seem to be enjoying this! Ready for a challenge? Try the molar quiz.",
    "surprised": "Curious? A little more detail about this layer is shown below.",
    "sad": "Take your time: there is no rush, and every view you explore counts.",
}
EMOTION_BANNERS_AR = {
    "confused": "هذا الجزء يبدو صعبًا. النص أدناه أصبح أبسط الآن، وهناك تلميح متاح. هل تريد قراءته بصوت عالٍ؟",
    "tired": "تبدو متعبًا. أخذ استراحة قصيرة يساعدك على التذكر بشكل أفضل.",
    "happy": "يبدو أنك تستمتع بهذا! مستعد لتحدٍّ؟ جرّب اختبار الضرس.",
    "surprised": "فضولي؟ هناك المزيد من التفاصيل حول هذه الطبقة أدناه.",
    "sad": "خذ وقتك: لا داعي للعجلة، وكل ما تستكشفه يُحتسب.",
}


GAZE_GRID = 3  # 3x3 heatmap cells over the gaze worker's [-1.5, 1.5] range on each axis.


def gaze_heatmap(samples: list[dict]) -> dict | None:
    """A small density grid over recent gaze samples, plus whether the learner has looked away
    from the centre (where the specimen sits) for most of that window. Samples: {"x", "y"} in
    [-1.5, 1.5]; the vision worker already clamps and smooths them (backend/workers/vision.py)."""
    if not samples:
        return None
    counts = [0] * (GAZE_GRID * GAZE_GRID)
    centered = 0
    for s in samples:
        col = min(GAZE_GRID - 1, max(0, int((s["x"] + 1.5) / 3 * GAZE_GRID)))
        row = min(GAZE_GRID - 1, max(0, int((s["y"] + 1.5) / 3 * GAZE_GRID)))
        counts[row * GAZE_GRID + col] += 1
        if abs(s["x"]) < 0.5 and abs(s["y"]) < 0.5:
            centered += 1
    peak = max(counts) or 1
    return {"grid": [round(c / peak, 3) for c in counts], "samples": len(samples),
            "distracted": len(samples) >= 20 and centered / len(samples) < 0.25}


def adaptation(state: dict) -> dict:
    """Interface adaptation derived from the sensed context."""
    c = state.get("context") or {}
    zone = c.get("zone")
    audience = bool(c.get("audience"))
    scale = 1.35 if audience or zone == "far" else 1.15 if zone == "medium" else 1.0
    banners = []
    if audience:
        people = c.get("people", 2)
        banners.append({"kind": "audience",
                         "text": f"{people} people watching · presentation mode: larger labels, private notes hidden",
                         "text_ar": f"{people} شخص يشاهدون · وضع العرض: تسميات أكبر، والملاحظات الخاصة مخفية"})
    elif zone == "far":
        distance = c.get("distance_cm")
        banners.append({"kind": "distance",
                         "text": f"You are about {distance} cm away · text enlarged so you can read it",
                         "text_ar": f"أنت على بعد حوالي {distance} سم · تم تكبير النص لتتمكن من قراءته"})
    if c.get("fatigue"):
        banners.append({"kind": "fatigue",
                         "text": "You have kept your arms raised for a while. Rest them for a moment to avoid fatigue.",
                         "text_ar": "لقد أبقيت ذراعيك مرفوعتين لفترة. أرحهما قليلاً لتجنب التعب."})
    emotion = c.get("emotion") or {}
    mood = emotion.get("label") if emotion.get("label") in EMOTION_BANNERS and not emotion.get("dismissed") else None
    if mood:
        banners.append({"kind": "emotion", "mood": mood, "text": EMOTION_BANNERS[mood], "text_ar": EMOTION_BANNERS_AR[mood]})
    if state.get("locked"):
        lock = state["locked"]
        banners.append({"kind": "locked",
                         "text": f"Locked: {lock['user']}'s phone moved away. Bring it back to continue.",
                         "text_ar": f"مقفل: ابتعد هاتف {lock['user']}. أعده لمتابعة العمل."})
    heatmap = (state.get("screen_gaze") or {}).get("heatmap")
    if not heatmap and (state.get("gaze_heatmap") or {}).get("distracted"):
        banners.append({"kind": "gaze", "text": "Eye direction is off center. Calibrate in Interaction lab for screen estimates.",
                        "text_ar": "اتجاه النظر بعيد عن الوسط. عاير النظر في مختبر التفاعل لتقدير موضعه على الشاشة."})
    if heatmap and heatmap["distracted"]:
        banners.append({"kind": "gaze",
                         "text": "Your gaze has wandered from the specimen for a while. Look back at it to keep learning.",
                         "text_ar": "لقد شرد نظرك عن العينة لفترة. انظر إليها مرة أخرى لمتابعة التعلم."})
    return {"scale": scale, "presentation": audience, "compact": zone == "far" or audience,
            "hide_private": audience, "banners": banners, "mood": mood, "gaze_heatmap": heatmap,
            "simplify": mood in {"confused", "sad"}, "more_detail": mood == "surprised"}


def content_for(state: dict, now: datetime | None = None, store=None) -> dict:
    level = state["profile"]["level"]
    base = GUIDANCE[level]
    session = state["session"]
    layer_title, layer_text, layer_title_ar, layer_text_ar = LAYERS[session["layer"]]
    lower_molar = session["selected_tooth"] == "fdi_36"
    if lower_molar:
        base = {
            **base,
            "description": "Inspect the modeled lower left first molar (FDI 36).",
            "description_ar": "افحص نموذج الضرس الأول السفلي الأيسر (FDI 36).",
            "prompts": ["Compare the two roots of FDI 36.", "Isolate enamel, dentin and pulp in turn."],
            "prompts_ar": ["قارن بين جذري الضرس 36.", "اعزل المينا والعاج واللب بالتتابع."],
        }
        if session["layer"] == "pulp":
            layer_text = "Follow the modeled pulp chamber into three canals. Vessels and nerves are omitted."
            layer_text_ar = "تتبّع حجرة اللب في النموذج حتى القنوات الثلاث. لا يعرض النموذج الأوعية أو الأعصاب."
    custom = store.content_for(level, session["layer"]) if store is not None else None
    if custom is not None:
        # Teacher-edited content has no Arabic variant yet; falls back to English.
        layer_title, layer_text = custom["title"], custom["body"]
        layer_title_ar, layer_text_ar = layer_title, layer_text
    editable = {"title": layer_title, "body": layer_text}
    adapt = adaptation(state)
    # Expression adapts the depth: a confused or sad learner gets the core sentence only,
    # a surprised (curious) one gets the extra detail even as a beginner.
    if adapt["more_detail"] or level != "beginner" and not adapt["simplify"]:
        if lower_molar and session["layer"] == "surface":
            layer_text += " Compare the mesial and distal roots of this model."
            layer_text_ar += " قارن بين الجذر الأنسي والجذر البعيد في هذا النموذج."
        else:
            layer_text = f"{layer_text} {LAYER_DEPTH[session['layer']]}"
            layer_text_ar = f"{layer_text_ar} {LAYER_DEPTH_AR[session['layer']]}"
    hint = LAYER_HINTS[session["layer"]] if adapt["simplify"] else None
    hint_ar = LAYER_HINTS_AR[session["layer"]] if adapt["simplify"] else None
    if lower_molar and session["layer"] == "surface" and hint:
        hint = "Find the crown above the two roots."
        hint_ar = "حدّد التاج فوق الجذرين."
    recovery = None
    recovery_ar = None
    if session["paused"]:
        reason = session["pause_reason"]
        if reason == "away":
            recovery = "You stepped away, so DentaVerse paused and kept your scene. It resumes as soon as you are back."
            recovery_ar = "لقد ابتعدت، فأوقف DentaVerse المشهد مؤقتًا واحتفظ به. سيستأنف فور عودتك."
            if state.get("locked"):
                recovery = f"{state['locked']['user']}'s phone moved away, so this workspace is locked. Bring the phone back to unlock it."
                recovery_ar = f"ابتعد هاتف {state['locked']['user']}، لذا تم قفل مساحة العمل. أعد الهاتف لإلغاء القفل."
        elif reason == "tracking":
            recovery = "Tracking is interrupted. Return your shoulder and wrist to view, then explicitly resume."
            recovery_ar = "انقطع التتبع. أعد كتفك ومعصمك إلى مجال الرؤية، ثم استأنف صراحةً."
            if session["mode"] == "hand":
                recovery = "Restore the camera, resume explicitly, then show an open hand before grabbing the specimen."
                recovery_ar = "أعد تشغيل الكاميرا، استأنف صراحةً، ثم أظهر يدًا مفتوحة قبل الإمساك بالعينة."
        else:
            recovery = "Your scene is retained. Resume when you are ready."
            recovery_ar = "تم الاحتفاظ بمشهدك. استأنف عندما تكون مستعدًا."
    tool = session["tool"]
    tool_help = (
        "Rotate the specimen using the view controls." if tool == "hand"
        else "Move and tilt the virtual mirror to inspect the live reflected model, then open \"Fine instrument position\" below and press \"Confirm mirror placement\" to lock it in." if tool == "mirror"
        else "Walk the probe tip along the gumline to spot-check pocket depth at a point." if tool == "probe"
        else "Bring the explorer tip to the visible surface. A highlight marks contact; blue marks let you compare locations."
    )
    tool_help_ar = (
        "قم بتدوير العينة باستخدام أدوات التحكم بالعرض." if tool == "hand"
        else "حرّك وأمِل المرآة الافتراضية لفحص النموذج المنعكس مباشرة، ثم افتح \"Fine instrument position\" بالأسفل واضغط \"Confirm mirror placement\" لتثبيتها." if tool == "mirror"
        else "حرّك طرف المسبار على طول خط اللثة للتحقق من عمق الجيب في نقطة معينة." if tool == "probe"
        else "قرّب طرف المستكشف من السطح المرئي. علامة تمييز تشير إلى التلامس؛ العلامات الزرقاء تتيح لك مقارنة المواقع."
    )
    if session["mode"] == "hand":
        if tool == "hand":
            tool_help = "Show an open palm, then grip or pinch to rotate the specimen. Two pinches control zoom."
            tool_help_ar = "أظهر راحة يد مفتوحة، ثم أمسك أو اقرص لتدوير العينة. قرصتان للتحكم بالتكبير."
        else:
            tool_help = f"Left fist: rotate the tooth. Right hand: move the {tool} in XYZ and tilt. Both pinches: spread hands to zoom in, bring together to zoom out. Open both palms after zoom. Left-hand depth never zooms."
            tool_name_ar = TOOL_NAMES_AR.get(tool, tool)
            tool_help_ar = f"القبضة اليسرى: تدوير السن. اليد اليمنى: تحريك {tool_name_ar} في المحاور الثلاثة والإمالة. كلتا القرصتين: افرد يديك للتكبير، وقرّبهما للتصغير. افتح كلتا الراحتين بعد التكبير. عمق اليد اليسرى لا يُستخدم للتكبير أبدًا."
        tool_help += " Point your right index finger and draw: circle = next layer, V = confirm / read aloud, Z = pause."
        tool_help_ar += " أشر بإصبعك السبابة الأيمن وارسم: دائرة = الطبقة التالية، حرف V = تأكيد / قراءة بصوت عالٍ، Z = إيقاف مؤقت."
    when = time_context(now)
    name = state["profile"]["name"] if state["profile"]["id"] != "guest" else ""
    first_name = name.split(" ")[0] if name else ""
    compact = adapt["compact"] or adapt["simplify"]
    prompts = base["prompts"][:1] if compact else base["prompts"]
    prompts_ar = base["prompts_ar"][:1] if compact else base["prompts_ar"]
    task, task_ar = (
        ("Choose tooth 16 from the map.", "اختر السن 16 من الخريطة.") if session["selected_tooth"] is None
        else ("Isolate the selected tooth.", "اعزل السن المختار.") if not session["isolated"]
        else ("Inspect the specimen, explore its layers, then position the mirror.",
              "افحص العينة، استكشف طبقاتها، ثم وجّه المرآة.")
    )
    return {
        **base,
        "prompts": prompts,
        "prompts_ar": prompts_ar,
        "editable": editable,
        "layer_title": layer_title,
        "layer_title_ar": layer_title_ar,
        "layer_text": layer_text,
        "layer_text_ar": layer_text_ar,
        "custom_content": custom is not None,
        "hint": hint,
        "hint_ar": hint_ar,
        "task": task,
        "task_ar": task_ar,
        "tool_help": tool_help,
        "tool_help_ar": tool_help_ar,
        "recovery": recovery,
        "recovery_ar": recovery_ar,
        "greeting": f"{when['greeting']}{', ' + first_name if first_name else ''}",
        "greeting_ar": f"{when['greeting_ar']}{'، ' + first_name if first_name else ''}",
        "time": when,
        "adapt": adapt,
        "quiz": LEVEL_QUIZ[level],
        "rule": f"profile:{level};layer:{session['layer']};tool:{tool};paused:{session['paused']};time:{when['period']};"
                f"zone:{(state.get('context') or {}).get('zone')};audience:{adapt['presentation']};mood:{adapt['mood']}",
    }
