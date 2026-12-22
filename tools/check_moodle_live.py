"""Import what quizbridge writes into a real, installed Moodle and compare its question bank with ours.

Usage: python tools/check_moodle_live.py MOODLE_FOLDER [FILE_OR_FOLDER ...]

MOODLE_FOLDER is an installed throw-away site (needs php). Without files, the sample bank and 500 random
questions are used; with files, everything in them that quizbridge can read. Each question must arrive with the
same text, answers, weights, points and files (byte for byte, next to the right text), and must get full marks
when it is answered with Moodle's right answer.
Exits 1 on any difference.
"""
import base64
import hashlib
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from quizbridge.attachments import shown, with_safe_names  # noqa: E402
from quizbridge.files import READS, dump, load  # noqa: E402
from quizbridge.gift import _num, answer_notes, choice_weights, partial_credit  # noqa: E402
from quizbridge.validate import validate_bank  # noqa: E402

QTYPES = {"single_choice": "multichoice", "multiple_choice": "multichoice", "true_false": "truefalse",
          "short_answer": "shortanswer", "numerical": "numerical", "matching": "match", "essay": "essay"}


def random_bank():
    from test_round_trip_random import question
    rnd = random.Random(11)
    questions = [question(rnd, i) for i in range(500)]
    for q in questions:  # feedback for single answers
        if q["type"] in ("short_answer", "numerical") and rnd.random() < 0.5:
            right = q["answers"][0] if "answers" in q else _num(q["answer"])
            q["metadata"] = {**q.get("metadata", {}), "answer_feedback": {right: "Yes: 2 = 2"}, "wrong_answers": [
                {"answer": "12345", "feedback": "No ~ #1"}, {"answer": "*", "feedback": "Look it up."}]}
        if rnd.random() < 0.5:
            add_files(rnd, q)
    return {"schema_version": "0.1", "title": "random", "questions": questions}


def texts(q):
    """(place in Moodle, text) for all texts of a question that Moodle can show files in."""
    fb = q.get("feedback", {})
    yield "questiontext", q["stem"]
    yield "generalfeedback", fb.get("general")
    for c in q.get("choices", []):
        yield "answer", c["text"]
        yield "answerfeedback", c.get("feedback")
    for p in q.get("pairs", []):
        yield "subquestion", p["prompt"]
    yield "graderinfo", q.get("grader_info")
    if q["type"] in ("single_choice", "multiple_choice", "matching", "true_false"):
        for key in ("correct", "incorrect"):
            yield "answerfeedback" if q["type"] == "true_false" else key + "feedback", fb.get(key)


def add_files(rnd, q):
    spots = [(q, "stem"), *((c, "text") for c in q.get("choices", [])), *((p, "prompt") for p in q.get("pairs", [])),
             *((c, "feedback") for c in q.get("choices", []) if "feedback" in c), *((q["feedback"], k) for k in q.get("feedback", {}))]
    if "grader_info" in q:
        spots.append((q, "grader_info"))
    names = ["map.png", "my picture (1).png", "data/Größe & more.csv", "ağaç.jpg"][:rnd.randint(1, 4)]
    q["files"] = [{"name": n, "data": base64.b64encode(rnd.randbytes(rnd.randint(1, 3000))).decode()} for n in sorted(names)]
    for name in names[:rnd.randint(0, 4)]:  # some files are shown nowhere, some twice
        for where, key in rnd.sample(spots, min(2, len(spots))):
            where[key] += f' <img src="@@PLUGINFILE@@/{quote(name)}" alt="">'


def banks(names):
    if not names:
        yield "sample", json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))
        yield "random", random_bank()
    for path in (p for n in names for p in (sorted(Path(n).rglob("*")) if Path(n).is_dir() else [Path(n)])):
        if path.is_file() and path.suffix.lower() in READS:
            try:
                bank = load(path.name, path.read_bytes(), [])
            except ValueError as e:
                print(f"{path}: not read: {str(e)[:150]}")
                continue
            if not validate_bank(bank):
                yield str(path), bank


def clean(text):
    return " ".join((text or "").replace("\r", "").split())


def problems(q, m, kind):
    """What differs between our question and the one in Moodle's database."""
    if m is None:
        return ["not in Moodle"]
    out = []
    if kind == ".xml":
        q = with_safe_names(q)

    def same(what, ours, theirs):
        if ours != theirs:
            out.append(f"{what}: ours {str(ours)[:200]}, Moodle {str(theirs)[:200]}")
    same("type", QTYPES[q["type"]], m["qtype"])
    same("text", clean(q["stem"]), clean(m["stem"]))
    if kind == ".xml":  # GIFT has no points and no files
        held = {f["name"]: hashlib.sha1(base64.b64decode(f["data"])).hexdigest() for f in q.get("files", [])}
        used = [(place, name) for place, text in texts(q) for name in shown(text) & held.keys()]
        used += [("questiontext", name) for name in held.keys() - {name for _, name in used}]
        same("files", sorted([place, name, held[name]] for place, name in used), sorted(m.get("files", [])))
        same("points", float(q.get("points", 1)), m["points"])
    if "choices" in q:
        same("choices", [(clean(c["text"]), round(w / 100, 4)) for c, w in zip(q["choices"], choice_weights(q))],
             [(clean(a), f) for a, f, _ in m["answers"]])
        same("one answer only", q["type"] == "single_choice", m["single"])
    if q["type"] == "short_answer":
        wanted = [(clean(a), 1) for a in q["answers"]] + [(clean(a), round(w / 100, 4)) for a, w in partial_credit(q).items()]
        same("answers", wanted, [(clean(a), f) for a, f, _ in m["answers"] if f > 0])
    if q["type"] in ("short_answer", "numerical"):
        notes, wrong = answer_notes(q)
        same("feedback of answers", sorted(map(clean, [*notes.values(), *(w["feedback"] for w in wrong)])),
             sorted(clean(fb) for _, _, fb in m["answers"] if clean(fb)))
    wild = any("*" in a for a in q.get("answers", []))  # "*" stands for any text there, so there is no one right answer
    if q["type"] != "essay" and not wild and (m["mark"] is None or abs(m["mark"] - 1) > 0.001):
        out.append(f"the right answer gets {m['mark']} of 1")
    return out


def main(moodle, *names):
    failed = total = 0
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for name, bank in banks(names):
            for kind in (".xml", ".gift"):
                file = Path(tmp) / f"{len(jobs)}{kind}"
                file.write_bytes(dump(bank, kind))
                jobs.append((name, kind, bank, file))
        run = subprocess.run(["php", "-d", "memory_limit=2G", "-d", "max_input_vars=5000", "-d", "xdebug.mode=off", str(ROOT / "tools" / "moodle_live.php"), moodle,
                              *(str(j[3]) for j in jobs)], capture_output=True, text=True)
        if "@@@" not in run.stdout:
            sys.exit(run.stdout[-3000:] + run.stderr[-3000:])
        report = json.loads(run.stdout.split("@@@", 1)[1])
    for (name, kind, bank, _), result in zip(jobs, report):
        there = {m["idnumber"]: m for m in result["questions"]}
        unnamed = {clean(m["stem"]): m for m in result["questions"] if not m["idnumber"]}  # too long an id
        bad = 0
        for q in bank["questions"]:
            found = problems(q, there.get(q["id"]) or unnamed.get(clean(q["stem"])), kind)
            bad += bool(found)
            if found and bad <= 3:
                print(f"  {name} {kind} {q['id'][:60]} ({q['type']}): " + "; ".join(found))
        total += len(bank["questions"])
        failed += bad
        if bad or not names:
            print(f"{name} {kind}: {len(bank['questions'])} questions, {bad} different" + (f"; Moodle said: {result['said'][:400]}" if result["said"] else ""))
    print(f"{len(jobs)} imports, {total} questions, {failed} different")
    return 1 if failed or not total else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
