"""Stable FDI catalog: Dundee files, one authored DentaVerse model and simplified BodyParts3D teeth.

See frontend/public/models/ATTRIBUTION.md. Only wisdom teeth borrow another tooth's model.
"""

# Source GLB per tooth class. All are documented/scanned as LEFT-side teeth; mirroring
# (below) flips a left model to stand in for a right-side tooth, so the same file serves
# both sides of the arch.
_MODEL_INCISOR = "/models/specimens/maxillary_lateral_incisor.glb"
_MODEL_CANINE_UPPER = "/models/specimens/maxillary_canine.glb"
_MODEL_CANINE_LOWER = "/models/specimens/mandibular_left_canine.glb"
_MODEL_PREMOLAR = "/models/specimens/maxillary_first_premolar.glb"
_MODEL_MOLAR_1 = "/models/maxillary-first-molar-left.glb"
_MODEL_MOLAR_2 = "/models/specimens/maxillary_second_molar.glb"

# FDI position digit (1-8, the second digit of the tooth number) -> tooth class name.
_POSITION_NAMES = {
    1: "Central incisor",
    2: "Lateral incisor",
    3: "Canine",
    4: "First premolar",
    5: "Second premolar",
    6: "First molar",
    7: "Second molar",
    8: "Third molar (wisdom tooth)",
}

# Arabic translations of the position names above (same keys).
_POSITION_NAMES_AR = {
    1: "القاطعة المركزية",
    2: "القاطعة الجانبية",
    3: "الناب",
    4: "الضاحك الأول",
    5: "الضاحك الثاني",
    6: "الضرس الأول",
    7: "الضرس الثاني",
    8: "ضرس العقل (الثالث)",
}

# FDI quadrant digit (1-4, the first digit) -> (arch/side label, is this the right side?).
_QUADRANTS = {
    1: ("Upper right", True),
    2: ("Upper left", False),
    3: ("Lower left", False),
    4: ("Lower right", True),
}

SPECIMENS = {
    "molar_16": {
        "label": "Maxillary first molar (FDI 16)",
        "label_ar": "الضرس الأول العلوي (FDI 16)",
        "short_label": "Molar",
        "short_label_ar": "ضرس",
        "model": _MODEL_MOLAR_1,
        "mirror": True,
        "note": "The original, fully reviewed specimen.",
        "note_ar": "العينة الأصلية، تمت مراجعتها بالكامل.",
    },
    "molar_16_two_canals": {
        "label": "Maxillary first molar \u2014 two root canals",
        "label_ar": "الضرس الأول العلوي \u2014 قناتا جذر",
        "short_label": "Molar (2 canals)",
        "short_label_ar": "ضرس (قناتان)",
        "model": "/models/specimens/maxillary_first_molar_with_two_root_canals.glb",
        "mirror": True,
        "note": "A real anatomical variant: two separate root canals instead of one, useful for comparing nerve-canal shape against the standard molar.",
        "note_ar": "تنويع تشريحي حقيقي: قناتا جذر منفصلتان بدلاً من قناة واحدة، مفيد لمقارنة شكل قناة العصب بالضرس القياسي.",
    },
    "molar_17": {
        "label": "Maxillary second molar",
        "label_ar": "الضرس الثاني العلوي",
        "short_label": "Molar (2nd)",
        "short_label_ar": "ضرس (ثانٍ)",
        "model": _MODEL_MOLAR_2,
        "mirror": True,
        "note": "A second molar, for comparing crown/root shape against the first molar.",
        "note_ar": "ضرس ثانٍ، لمقارنة شكل التاج والجذر بالضرس الأول.",
    },
    "premolar_14": {
        "label": "Maxillary first premolar",
        "label_ar": "الضاحك الأول العلوي",
        "short_label": "Premolar",
        "short_label_ar": "ضاحك",
        "model": _MODEL_PREMOLAR,
        "mirror": True,
        "note": "A premolar, smaller and usually single-rooted compared to a molar.",
        "note_ar": "ضاحك، أصغر حجمًا وعادة ذو جذر واحد مقارنة بالضرس.",
    },
    "incisor_12": {
        "label": "Maxillary lateral incisor",
        "label_ar": "القاطعة الجانبية العلوية",
        "short_label": "Incisor",
        "short_label_ar": "قاطعة",
        "model": _MODEL_INCISOR,
        "mirror": True,
        "note": "A chisel-shaped incisor, for contrast against the molar's cusped crown.",
        "note_ar": "قاطعة على شكل إزميل، للمقارنة بتاج الضرس ذي النتوءات.",
    },
    "canine_13": {
        "label": "Maxillary canine",
        "label_ar": "الناب العلوي",
        "short_label": "Canine",
        "short_label_ar": "ناب",
        "model": _MODEL_CANINE_UPPER,
        "mirror": True,
        "note": "A single-cusped canine, the longest-rooted tooth in the arch.",
        "note_ar": "ناب أحادي النتوء، وهو أطول سن جذرًا في القوس.",
    },
    "canine_33": {
        "label": "Mandibular left canine",
        "label_ar": "الناب السفلي الأيسر",
        "short_label": "Canine (lower)",
        "short_label_ar": "ناب (سفلي)",
        "model": _MODEL_CANINE_LOWER,
        "mirror": False,
        "note": "A lower canine, already right-handed in its source orientation.",
        "note_ar": "ناب سفلي، بتوجّه أصلي مناسب لليد اليمنى بالفعل.",
    },
}

# The six curated ids above, already placed at their real FDI position -- skip regenerating
# a duplicate "reference model" entry for these exact teeth.
_CURATED_FDI = {12, 13, 14, 16, 17, 33}

# Same tooth as a curated one but on the other side: the detailed Dundee model still fits.
_OPPOSITE_FDI = {22, 23, 24, 26, 27, 43}


def _class_model(position: int, is_upper: bool) -> str:
    if position in (1, 2):
        return _MODEL_INCISOR
    if position == 3:
        return _MODEL_CANINE_UPPER if is_upper else _MODEL_CANINE_LOWER
    if position in (4, 5):
        return _MODEL_PREMOLAR
    if position == 6:
        return _MODEL_MOLAR_1
    return _MODEL_MOLAR_2  # 7 (second molar) and 8 (third molar/wisdom, no dedicated scan)


def _generate_remaining_specimens() -> None:
    for quadrant, (arch_label, is_right) in _QUADRANTS.items():
        is_upper = quadrant in (1, 2)
        for position, tooth_name in _POSITION_NAMES.items():
            fdi = quadrant * 10 + position
            if fdi in _CURATED_FDI:
                continue
            model = _class_model(position, is_upper)
            tooth_name_ar = _POSITION_NAMES_AR[position]
            if position != 8 and fdi not in _OPPOSITE_FDI:
                SPECIMENS[f"fdi_{fdi}"] = {
                    "label": f"{arch_label} {tooth_name.lower()} (FDI {fdi})",
                    "label_ar": f"{tooth_name_ar} (FDI {fdi})",
                    "short_label": f"{tooth_name} {fdi}",
                    "short_label_ar": f"{tooth_name_ar} {fdi}",
                    "model": f"/models/jaw/tooth_{fdi}.glb",
                    "mirror": False,
                    "simplified": True,
                    "note": (
                        f"Tooth {fdi} from the BodyParts3D jaw. A simplified shape with little surface "
                        "detail; front roots are longer than usual. Dental review pending."
                    ),
                    "note_ar": (
                        f"السن {fdi} من فك BodyParts3D. شكل مبسّط قليل التفاصيل، وجذور الأسنان الأمامية "
                        "أطول من المعتاد. في انتظار المراجعة التشريحية."
                    ),
                }
                continue
            if fdi in _OPPOSITE_FDI:
                SPECIMENS[f"fdi_{fdi}"] = {
                    "label": f"{arch_label} {tooth_name.lower()} (FDI {fdi})",
                    "label_ar": f"{tooth_name_ar} (FDI {fdi})",
                    "short_label": f"{tooth_name} {fdi}",
                    "short_label_ar": f"{tooth_name_ar} {fdi}",
                    "model": model,
                    "mirror": is_right,
                    "note": f"University of Dundee model of this tooth type, shown for the {arch_label.lower()} side.",
                    "note_ar": "نموذج جامعة دندي لهذا النوع من الأسنان، معروض لهذا الجانب من الفك.",
                }
                continue
            SPECIMENS[f"fdi_{fdi}"] = {
                "label": f"{tooth_name} (FDI {fdi}, reference model)",
                "label_ar": f"{tooth_name_ar} (FDI {fdi}، نموذج مرجعي)",
                "short_label": f"{tooth_name.split(' (')[0]} {fdi}",
                "short_label_ar": f"{tooth_name_ar} {fdi}",
                "model": model,
                "mirror": is_right,
                "note": (
                    f"No individual scan of tooth {fdi} exists yet, so this reuses the "
                    f"closest-matching {tooth_name.lower()} model from the reviewed catalog, "
                    "mirrored for this side of the arch. Shape is representative of the "
                    "tooth class, not a unique scan of this exact tooth."
                ),
                "note_ar": (
                    f"لا يوجد مسح فردي للسن {fdi} بعد، لذا تُستخدم هنا أقرب عينة مطابقة "
                    f"({tooth_name_ar}) من الكتالوج المراجَع، معكوسة لتناسب هذا الجانب من "
                    "القوس. الشكل تمثيلي لفئة السن، وليس مسحًا فريدًا لهذا السن بعينه."
                ),
            }


_generate_remaining_specimens()
SPECIMENS["fdi_36"] = {
    "label": "Mandibular left first molar (FDI 36)",
    "label_ar": "الضرس الأول السفلي الأيسر (FDI 36)",
    "short_label": "First molar 36",
    "short_label_ar": "الضرس الأول 36",
    "model": "/models/specimens/Tooth_36.glb",
    "mirror": False,
    "layered": True,
    "note": "DentaVerse educational reconstruction with two roots and three canals. Dental review pending.",
    "note_ar": "نموذج تعليمي من دينتافيرس بجذرين وثلاث قنوات. في انتظار المراجعة التشريحية.",
}

DEFAULT_SPECIMEN = "molar_16"


def specimen_catalog() -> list[dict]:
    return [{"id": key, **value} for key, value in SPECIMENS.items()]
