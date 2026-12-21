"""Compare what quizbridge writes with what Moodle's own importers read from it.

Usage: python tools/check_moodle.py MOODLE_CHECKOUT   (needs php with the xml and mbstring extensions)

Writes the sample bank and 3000 random banks as GIFT and Moodle XML, feeds them to the importer
classes of a Moodle source checkout (see moodle_import.php) and exits 1 on any difference.
This covers Moodle's parsing, not saving the questions to a Moodle database.
"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from quizbridge.gift import choice_weights, partial_credit, write_gift  # noqa: E402
from quizbridge.moodle_xml import write_moodle_xml  # noqa: E402
from test_round_trip_random import question  # noqa: E402

TYPES = {"single_choice": "multichoice", "multiple_choice": "multichoice", "true_false": "truefalse",
         "short_answer": "shortanswer", "numerical": "numerical", "matching": "match", "essay": "essay"}


def moodle_reads(moodle, kind, text):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix="." + kind) as f:
        f.write(text)
        f.flush()
        out = subprocess.run(["php", str(ROOT / "tools" / "moodle_import.php"), str(Path(moodle) / "public"), kind, f.name],
                             capture_output=True, text=True, check=True).stdout
    data = json.loads(out[out.index('{"questions"'):])
    if data["errors"]:
        sys.exit(f"Moodle reported errors: {data['errors'][:5]}")
    return {q["idnumber"]: q for q in data["questions"]}


def expected_and_read(q, m):
    """Yield (what, value in the bank, value Moodle read)."""
    t, fb = q["type"], q.get("feedback", {})
    yield "type", TYPES[t], {"matching": "match"}.get(m["qtype"], m["qtype"])
    yield "stem", q["stem"], m["stem"]
    yield "tags", q.get("tags", []), m["tags"]
    yield "general feedback", fb.get("general", ""), m["general"]
    if "choices" in q:
        yield "choices", [c["text"] for c in q["choices"]], m["answers"]
        yield "key", [c["correct"] for c in q["choices"]], [f > 0.99 if t == "single_choice" else f > 0 for f in m["fractions"]]
        yield "weights", [round(w / 100, 4) for w in choice_weights(q)], [round(float(f), 4) for f in m["fractions"]]
        yield "one answer only", t == "single_choice", bool(int(m["single"]))
        yield "choice feedback", [c.get("feedback", "") for c in q["choices"]], m["feedback"]
    elif t == "true_false":
        yield "answer", q["answer"], bool(m["correctanswer"])
        right, wrong = ("feedbacktrue", "feedbackfalse") if q["answer"] else ("feedbackfalse", "feedbacktrue")
        yield "feedback", (fb.get("correct", ""), fb.get("incorrect", "")), (m[right], m[wrong])
    elif t == "short_answer":
        yield "answers", [(a, 1) for a in q["answers"]] + [(a, w / 100) for a, w in partial_credit(q).items()], list(zip(m["answers"], m["fractions"]))
    elif t == "numerical":
        yield "answer", (q["answer"], q.get("tolerance", 0)), (float(m["answers"][0]), float(m["tolerance"][0] or 0))
    elif t == "matching":
        pairs = [(p["prompt"], p["match"]) for p in q["pairs"]] + [("", d) for d in q.get("distractors", [])]
        yield "pairs", pairs, [(p.replace("-&gt;", "->"), c) for p, c in zip(m["prompts"], m["matches"])]


def main(moodle):
    rnd = random.Random(7)
    questions = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))["questions"]
    for i in range(3000):
        q = question(rnd, i)
        if rnd.random() < 0.3:
            q["tags"] = ["geo", "a]b"][:rnd.randint(1, 2)]
        if q["type"] == "matching" and rnd.random() < 0.4:
            q["distractors"] = ["extra"]
        questions.append(q)
    bank = {"schema_version": "0.1", "title": "check", "questions": questions}
    failed = 0
    for kind, write in (("gift", write_gift), ("xml", write_moodle_xml)):
        read = moodle_reads(moodle, kind, write(bank))
        for q in questions:
            if q["id"] not in read:
                problems = [("question", q["id"], None)]
            else:
                problems = [(w, a, b) for w, a, b in expected_and_read(q, read[q["id"]]) if a != b]
            for what, ours, theirs in problems:
                failed += 1
                print(f"{kind} {q['id']} ({q['type']}): {what}: wrote {ours!r}, Moodle read {theirs!r}")
        print(f"{kind}: {len(questions)} questions written, {len(read)} read by Moodle")
    print("differences:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
