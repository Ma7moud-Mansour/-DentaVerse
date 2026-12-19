"""The catalog of selectable tooth specimens.

Every entry is a real CC BY 4.0 model from the same source already documented in
frontend/public/models/ATTRIBUTION.md (University of Dundee, School of Dentistry, via
Sketchfab, redistributed as GLB by github.com/sameralseedbth-Dental/dental-3d-models). Each
GLB's own glTF asset.extras carries that same author/license/source metadata independently of
this file, so the attribution survives even if this catalog is edited.

The original molar (FDI 16) was already visually confirmed the right way up and mirrored
correctly for a right-sided activity in earlier work. Several of these newer specimens have
NOT been independently re-confirmed for crown orientation or correct left/right mirroring --
`mirror` below is this catalog's best-effort guess from each title, not a clinical claim. See
PROGRESS.md for which specimens were actually checked in a browser before shipping.
"""

SPECIMENS = {
    "molar_16": {
        "label": "Maxillary first molar (FDI 16)",
        "short_label": "Molar",
        "model": "/models/maxillary-first-molar-left.glb",
        "mirror": True,
        "note": "The original, fully reviewed specimen.",
    },
    "molar_16_two_canals": {
        "label": "Maxillary first molar \u2014 two root canals",
        "short_label": "Molar (2 canals)",
        "model": "/models/specimens/maxillary_first_molar_with_two_root_canals.glb",
        "mirror": True,
        "note": "A real anatomical variant: two separate root canals instead of one, useful for comparing nerve-canal shape against the standard molar.",
    },
    "molar_17": {
        "label": "Maxillary second molar",
        "short_label": "Molar (2nd)",
        "model": "/models/specimens/maxillary_second_molar.glb",
        "mirror": True,
        "note": "A second molar, for comparing crown/root shape against the first molar.",
    },
    "premolar_14": {
        "label": "Maxillary first premolar",
        "short_label": "Premolar",
        "model": "/models/specimens/maxillary_first_premolar.glb",
        "mirror": True,
        "note": "A premolar, smaller and usually single-rooted compared to a molar.",
    },
    "incisor_12": {
        "label": "Maxillary lateral incisor",
        "short_label": "Incisor",
        "model": "/models/specimens/maxillary_lateral_incisor.glb",
        "mirror": True,
        "note": "A chisel-shaped incisor, for contrast against the molar's cusped crown.",
    },
    "canine_13": {
        "label": "Maxillary canine",
        "short_label": "Canine",
        "model": "/models/specimens/maxillary_canine.glb",
        "mirror": True,
        "note": "A single-cusped canine, the longest-rooted tooth in the arch.",
    },
    "canine_33": {
        "label": "Mandibular left canine",
        "short_label": "Canine (lower)",
        "model": "/models/specimens/mandibular_left_canine.glb",
        "mirror": False,
        "note": "A lower canine, already right-handed in its source orientation.",
    },
}

DEFAULT_SPECIMEN = "molar_16"


def specimen_catalog() -> list[dict]:
    return [{"id": key, **value} for key, value in SPECIMENS.items()]
