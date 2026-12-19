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
        "description": "Find tooth 16 in the upper-right quadrant. Isolate it, turn the specimen and explore the layers one at a time.",
        "prompts": ["FDI 16 means the upper-right first permanent molar.", "The crown is the part normally visible above the gum.", "Choose a layer to learn what lies beneath the surface."],
    },
    "experienced": {
        "title": "Explore structure and relationships",
        "description": "Use a self-directed inspection of FDI 16. Relate external form to the internal tissues, then document one spatial observation.",
        "prompts": ["Compare crown form and root arrangement from different angles.", "Describe how dentin surrounds the pulp space.", "How does the selected viewpoint change what a mirror could reveal?"],
    },
    "demonstrator": {
        "title": "Lead a guided explanation",
        "description": "Keep the tooth identity and active tool visible. Use the layers as discussion prompts for the group.",
        "prompts": ["Ask the group to explain FDI 16 before isolating it.", "Reveal the tissue layers and invite learners to name each one.", "Pause at a useful viewpoint and compare learners' observations."],
    },
}
LAYERS = {
    "surface": ("External form", "Rotate the specimen to compare the crown and roots."),
    "enamel": ("Enamel", "Enamel forms the hard outer covering of the crown. It is the most mineralised tissue in the body."),
    "dentin": ("Dentin", "Dentin lies beneath enamel in the crown and surrounds the pulp space."),
    "pulp": ("Pulp", "The pulp is soft tissue within the internal pulp space, carrying nerves and blood vessels; this view is schematic."),
}
LAYER_ORDER = ("surface", "enamel", "dentin", "pulp")
# Detail shown to experienced learners in addition to the core layer text.
LAYER_DEPTH = {
    "surface": "Note the three roots: two buccal and one palatal, the palatal root being the longest.",
    "enamel": "Enamel is about 96% mineral by weight and is formed by ameloblasts; it cannot regenerate.",
    "dentin": "Dentin is about 70% mineral and is formed by odontoblasts, whose processes run in dentinal tubules.",
    "pulp": "The pulp chamber continues into root canals; the tissue keeps forming secondary dentin throughout life.",
}
# Plain-language hints shown when the learner looks confused or discouraged.
LAYER_HINTS = {
    "surface": "Tip: the crown is the white part on top; the three roots below anchor the tooth in the jaw.",
    "enamel": "Tip: enamel is the hard outer shell of the crown, like a protective helmet.",
    "dentin": "Tip: dentin is the yellowish layer under the enamel and makes up most of the tooth.",
    "pulp": "Tip: the pulp is the soft centre that holds the tooth's nerves and blood vessels.",
}
LEVEL_QUIZ = {"beginner": {"hints": True, "seconds": None}, "experienced": {"hints": False, "seconds": 20},
              "demonstrator": {"hints": False, "seconds": None}}


def time_context(now: datetime | None = None) -> dict:
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return {"period": "morning", "greeting": "Good morning", "suggestion": "A fresh start: try the guided molar exercise.", "theme": "light"}
    if 12 <= hour < 17:
        return {"period": "afternoon", "greeting": "Good afternoon", "suggestion": "Keep momentum: explore one tissue layer in depth.", "theme": "light"}
    if 17 <= hour < 21:
        return {"period": "evening", "greeting": "Good evening", "suggestion": "Wind down with a short quiz to check what you remember.", "theme": "light"}
    return {"period": "night", "greeting": "Working late", "suggestion": "Night mode is on. Keep it short: a quick quiz, then rest.", "theme": "dark"}


EMOTION_BANNERS = {
    "confused": "This part looks tricky. The text below is simpler now, and there is a hint. Want it read aloud?",
    "tired": "You look tired. A short break helps you remember more.",
    "happy": "You seem to be enjoying this! Ready for a challenge? Try the molar quiz.",
    "surprised": "Curious? A little more detail about this layer is shown below.",
    "sad": "Take your time: there is no rush, and every view you explore counts.",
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
        banners.append({"kind": "audience", "text": f"{c.get('people', 2)} people watching · presentation mode: larger labels, private notes hidden"})
    elif zone == "far":
        banners.append({"kind": "distance", "text": f"You are about {c.get('distance_cm')} cm away · text enlarged so you can read it"})
    if c.get("fatigue"):
        banners.append({"kind": "fatigue", "text": "You have kept your arms raised for a while. Rest them for a moment to avoid fatigue."})
    emotion = c.get("emotion") or {}
    mood = emotion.get("label") if emotion.get("label") in EMOTION_BANNERS and not emotion.get("dismissed") else None
    if mood:
        banners.append({"kind": "emotion", "mood": mood, "text": EMOTION_BANNERS[mood]})
    if state.get("locked"):
        lock = state["locked"]
        banners.append({"kind": "locked", "text": f"Locked: {lock['user']}'s phone moved away. Bring it back to continue."})
    heatmap = state.get("gaze_heatmap")
    if heatmap and heatmap["distracted"]:
        banners.append({"kind": "gaze", "text": "Your gaze has wandered from the specimen for a while. Look back at it to keep learning."})
    return {"scale": scale, "presentation": audience, "compact": zone == "far" or audience,
            "hide_private": audience, "banners": banners, "mood": mood, "gaze_heatmap": heatmap,
            "simplify": mood in {"confused", "sad"}, "more_detail": mood == "surprised"}


def content_for(state: dict, now: datetime | None = None, store=None) -> dict:
    level = state["profile"]["level"]
    base = GUIDANCE[level]
    session = state["session"]
    layer_title, layer_text = LAYERS[session["layer"]]
    custom = store.content_for(level, session["layer"]) if store is not None else None
    if custom is not None:
        layer_title, layer_text = custom["title"], custom["body"]
    adapt = adaptation(state)
    # Expression adapts the depth: a confused or sad learner gets the core sentence only,
    # a surprised (curious) one gets the extra detail even as a beginner.
    if adapt["more_detail"] or level != "beginner" and not adapt["simplify"]:
        layer_text = f"{layer_text} {LAYER_DEPTH[session['layer']]}"
    hint = LAYER_HINTS[session["layer"]] if adapt["simplify"] else None
    recovery = None
    if session["paused"]:
        reason = session["pause_reason"]
        if reason == "away":
            recovery = "You stepped away, so DentaVerse paused and kept your scene. It resumes as soon as you are back."
            if state.get("locked"):
                recovery = f"{state['locked']['user']}'s phone moved away, so this workspace is locked. Bring the phone back to unlock it."
        elif reason == "tracking":
            recovery = "Tracking is interrupted. Return your shoulder and wrist to view, then explicitly resume."
            if session["mode"] == "hand":
                recovery = "Restore the camera, resume explicitly, then show an open hand before grabbing the specimen."
        else:
            recovery = "Your scene is retained. Resume when you are ready."
    tool = session["tool"]
    tool_help = (
        "Rotate the specimen using the view controls." if tool == "hand"
        else "Move and tilt the virtual mirror to inspect the live reflected model." if tool == "mirror"
        else "Walk the probe tip along the gumline to spot-check pocket depth at a point." if tool == "probe"
        else "Bring the explorer tip to the visible surface. A highlight marks contact; blue marks let you compare locations."
    )
    if session["mode"] == "hand":
        tool_help = "Show an open palm, then grip or pinch to rotate the specimen. Two pinches control zoom." if tool == "hand" else f"Left fist: rotate the tooth. Right hand: move the {tool} in XYZ and tilt. Both pinches: spread hands to zoom in, bring together to zoom out. Open both palms after zoom. Left-hand depth never zooms."
        tool_help += " Point your right index finger and draw: circle = next layer, V = confirm / read aloud, Z = pause."
    when = time_context(now)
    name = state["profile"]["name"] if state["profile"]["id"] != "guest" else ""
    prompts = base["prompts"][:1] if adapt["compact"] or adapt["simplify"] else base["prompts"]
    return {
        **base,
        "prompts": prompts,
        "layer_title": layer_title,
        "layer_text": layer_text,
        "custom_content": custom is not None,
        "hint": hint,
        "task": "Choose tooth 16 from the map." if session["selected_tooth"] is None else "Isolate the selected tooth." if not session["isolated"] else "Inspect the specimen, explore its layers, then position the mirror.",
        "tool_help": tool_help,
        "recovery": recovery,
        "greeting": f"{when['greeting']}{', ' + name.split(' ')[0] if name else ''}",
        "time": when,
        "adapt": adapt,
        "quiz": LEVEL_QUIZ[level],
        "rule": f"profile:{level};layer:{session['layer']};tool:{tool};paused:{session['paused']};time:{when['period']};"
                f"zone:{(state.get('context') or {}).get('zone')};audience:{adapt['presentation']};mood:{adapt['mood']}",
    }
