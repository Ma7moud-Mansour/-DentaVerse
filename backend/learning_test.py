"""Server-graded pre-test/post-test for the dental-anatomy learning study.

Questions are fixed and identical for every participant and condition, so pre/post scores and the
learning gain (post - pre) are comparable across the study. Grading happens here, not client-side,
so a participant's reported score cannot be edited in the browser before it is recorded.
"""

QUESTIONS = (
    {"id": "q1", "prompt": "Which tissue forms the hard outer surface of the crown?",
     "choices": ("Enamel", "Pulp", "Cementum", "Periodontal ligament"), "correct": 0},
    {"id": "q2", "prompt": "Which tissue contains the tooth's nerves and blood vessels?",
     "choices": ("Dentin", "Pulp", "Enamel", "Gingiva"), "correct": 1},
    {"id": "q3", "prompt": "Dentin is best described as:",
     "choices": ("The hardest tissue in the body", "A mineralized tissue beneath enamel, surrounding the pulp",
                 "Soft tissue that anchors the tooth to bone", "The visible, non-restored part of a crown"), "correct": 1},
    {"id": "q4", "prompt": "Which FDI notation describes the maxillary left first molar?",
     "choices": ("11", "26", "36", "48"), "correct": 1},
    {"id": "q5", "prompt": "Cementum covers which part of the tooth?",
     "choices": ("The crown, over the enamel", "The root, anchoring periodontal fibers", "The pulp chamber only",
                 "The occlusal cusps only"), "correct": 1},
    {"id": "q6", "prompt": "A cusp is best described as:",
     "choices": ("A raised point on the occlusal (chewing) surface", "The tip of the root",
                 "A gap between two teeth", "A layer of the pulp"), "correct": 0},
)
_BY_ID = {q["id"]: q for q in QUESTIONS}


def grade(answers: dict) -> dict:
    """answers: {question_id: chosen_choice_index}. Unanswered or unknown questions count wrong."""
    if not isinstance(answers, dict):
        raise ValueError("Answers must be a mapping of question id to chosen choice index")
    score = 0
    for q in QUESTIONS:
        choice = answers.get(q["id"])
        if isinstance(choice, bool) or not isinstance(choice, int):
            continue
        if choice == q["correct"]:
            score += 1
    return {"score": score, "total": len(QUESTIONS)}


def public_questions() -> list:
    """What the client renders: prompt and choices, never which choice is correct."""
    return [{"id": q["id"], "prompt": q["prompt"], "choices": q["choices"]} for q in QUESTIONS]
