"""Export questions with Canvas's own exporter code and compare what quizbridge reads from the result.

Usage: python tools/check_canvas.py CANVAS_CHECKOUT   (needs ruby 3.1 or newer; no gems)

The sample bank and 2000 random questions are put into the form Canvas stores (texts as HTML, answers with
numeric ids), written by lib/cc/qti/qti_items.rb of a Canvas source checkout (see canvas_export.rb), read
back, and compared as a student sees them. Exits 1 on any difference.
This covers the question part of an export, not the package around it, and not importing into Canvas.
"""
import json
import random
import subprocess
import sys
from pathlib import Path

import markdown as md

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from quizbridge import validate_bank  # noqa: E402
from quizbridge.canvas_qti import TYPES  # noqa: E402
from quizbridge.canvas_read import read_canvas_qti  # noqa: E402
from quizbridge.review import plain  # noqa: E402
from test_round_trip_random import question  # noqa: E402


def stored(q, n):
    """The question as Canvas keeps it in its database."""
    t, fb, ids = q["type"], q.get("feedback", {}), iter(range(n * 100 + 1, n * 100 + 100))
    out = {"id": n, "assessment_question_id": n, "question_type": TYPES[t], "question_name": q.get("title", q["id"]),
           "points_possible": q.get("points", 1), "question_text": md.markdown(q["stem"])}
    for key, name in (("general", "neutral"), ("correct", "correct"), ("incorrect", "incorrect")):
        if key in fb:
            out[f"{name}_comments_html"] = md.markdown(fb[key])
    if "choices" in q:
        out["answers"] = [{"id": next(ids), "html": md.markdown(c["text"]), "weight": 100 if c["correct"] else 0,
                           "comments_html": md.markdown(c.get("feedback", ""))} for c in q["choices"]]
    elif t == "true_false":
        out["answers"] = [{"id": next(ids), "text": name, "weight": 100 if q["answer"] is value else 0}
                          for name, value in (("True", True), ("False", False))]
    elif t == "short_answer":
        out["answers"] = [{"id": next(ids), "text": a, "weight": 100} for a in q["answers"]]
    elif t == "numerical":
        out["answers"] = [{"id": next(ids), "numerical_answer_type": "exact_answer", "exact": q["answer"],
                           "margin": q.get("tolerance", 0), "weight": 100}]
    elif t == "matching":
        texts = list(dict.fromkeys([plain(p["match"]) for p in q["pairs"]] + [plain(d) for d in q.get("distractors", [])]))
        out["matches"] = [{"match_id": 9000 + i, "text": text} for i, text in enumerate(texts)]
        out["answers"] = [{"id": next(ids), "html": md.markdown(p["prompt"]), "match_id": 9000 + texts.index(plain(p["match"]))}
                          for p in q["pairs"]]
    return out


def seen(q):
    """What matters to a student and to the grade, with texts as displayed."""
    def text(s):
        return "".join(plain(s).split())  # HTML and Markdown put spaces around blocks differently
    out = {"type": q["type"], "stem": text(q["stem"]), "points": q.get("points", 1),
           "title": " ".join(q.get("title", q["id"]).split()), "feedback": {k: text(v) for k, v in q.get("feedback", {}).items()}}
    if "choices" in q:
        out["choices"] = [(text(c["text"]), c["correct"], text(c.get("feedback", ""))) for c in q["choices"]]
    if "answer" in q:
        out["answer"] = (q["answer"], q.get("tolerance", 0))
    if "answers" in q:
        out["answers"] = q["answers"]
    if "pairs" in q:
        out["pairs"] = [(text(p["prompt"]), text(p["match"])) for p in q["pairs"]]
        out["distractors"] = [text(d) for d in q.get("distractors", [])]
    return out


def main(canvas):
    rnd = random.Random(7)
    bank = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))["questions"]
    bank += [question(rnd, i) for i in range(2000)]
    shown = ("stem", "text", "prompt", "match")

    def visible(node):  # random texts can be nothing but markup; Canvas does not store empty texts
        if isinstance(node, dict):
            return all(plain(v) if k in shown else visible(v) for k, v in node.items())
        return all(map(visible, node)) if isinstance(node, list) else True
    # Canvas calculates with floats, so a tolerance next to 10^21 is lost before we see it
    bank = [q for q in bank if visible(q) and not (q["type"] == "numerical" and q["answer"] == 10**21 and "tolerance" in q)]
    xml = subprocess.run(["ruby", str(ROOT / "tools" / "canvas_export.rb"), canvas], check=True, capture_output=True, text=True,
                         input=json.dumps([stored(q, n) for n, q in enumerate(bank, 1)])).stdout
    skipped = []
    result = read_canvas_qti(xml, skipped=skipped)
    differences = [f"skipped: {s}" for s in skipped] + validate_bank(result)
    if not differences:
        for q, r in zip(bank, result["questions"], strict=True):
            a, b = seen(q), seen(r)
            differences += [f"{q['id']} {k}: {a.get(k)!r} became {b.get(k)!r}" for k in a if a.get(k) != b.get(k)]
    print("\n".join(differences[:20]))
    print(f"{len(bank)} questions exported by Canvas's code, {len(result['questions'])} read; differences: {len(differences)}")
    return 1 if differences else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
