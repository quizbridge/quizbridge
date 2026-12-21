"""Write and read back random questions full of characters that mean something in one of the formats."""
import random

import pytest

from quizbridge import validate_bank
from quizbridge.gift import read_gift, write_gift
from quizbridge.markdown import read_markdown, write_markdown
from quizbridge.moodle_xml import read_moodle_xml, write_moodle_xml

PIECES = ["a", "B", " ", "\n", "\n\n", "\\", "=", "~", "#", "####", "{", "}", ":", "::", "->", "%", "%50%", "//", "$x$",
          "<b>", "&", "*", "_", "`", "[", "]", "[html]", "-->", "--", "é", "ş", "1.", "- ", "!", "T", "|", "\"", "'", "+-"]


def text(rnd):
    while True:
        # lines are stripped: leading spaces of a continuation line are not kept by every format
        lines = "".join(rnd.choice(PIECES) for _ in range(rnd.randint(1, 7))).split("\n")
        s = "\n".join(line.strip() for line in lines).strip()
        if s:
            return s


def question(rnd, i):
    t = rnd.choice(["single_choice", "multiple_choice", "true_false", "short_answer", "numerical", "matching", "essay"])
    q = {"id": f"q{i}", "type": t, "stem": text(rnd)}
    if rnd.random() < 0.3:
        q["title"] = " ".join(text(rnd).split())
    if rnd.random() < 0.3:
        q["feedback"] = {k: text(rnd) for k in rnd.sample(["correct", "incorrect", "general"], rnd.randint(1, 3))}
    if t.endswith("choice"):
        n = rnd.randint(2, 5)
        right = rnd.sample(range(n), 1 if t == "single_choice" else rnd.randint(1, n))
        q["choices"] = [{"id": "abcde"[k], "text": text(rnd), "correct": k in right} for k in range(n)]
        if rnd.random() < 0.3:
            q["choices"][0]["feedback"] = text(rnd)
        wrong = [c["id"] for c in q["choices"] if not c["correct"]]
        if wrong and rnd.random() < 0.4:
            if t == "single_choice":
                q["metadata"] = {"partial_credit": {wrong[0]: rnd.choice([50, 33.33333])}}
            else:  # no penalty for wrong choices
                share = round(100 / len(right), 5)
                q["metadata"] = {"partial_credit": {c["id"]: share if c["correct"] else 0 for c in q["choices"]}}
    elif t == "true_false":
        q["answer"] = rnd.random() < 0.5
    elif t == "short_answer":
        q["answers"] = list(dict.fromkeys(text(rnd).replace("->", "") or "x" for _ in range(rnd.randint(1, 3))))
        q["answers"] = list(dict.fromkeys(a.strip() or "x" for a in q["answers"]))
        if rnd.random() < 0.3:
            q["metadata"] = {"partial_credit": {"almost": 50}}
    elif t == "numerical":
        q["answer"] = rnd.choice([1, -2, 0.5, 1e-06, 10**21, 3.25])
        if rnd.random() < 0.5:
            q["tolerance"] = rnd.choice([1, 0.01, 1e-07])
    elif t == "matching":
        prompts = list(dict.fromkeys(text(rnd) for _ in range(3))) + ["last one"]
        q["pairs"] = [{"prompt": p, "match": text(rnd)} for p in prompts]
    return q


@pytest.mark.parametrize("write, read, skip", [
    (write_gift, read_gift, ()), (write_moodle_xml, read_moodle_xml, ()), (write_markdown, read_markdown, ("matching",)),
], ids=["gift", "moodle-xml", "markdown"])
def test_random_banks_round_trip(write, read, skip):
    rnd = random.Random(2026)
    checked = 0
    for i in range(1500):
        q = question(rnd, i)
        if q["type"] in skip:
            continue
        bank = {"schema_version": "0.1", "title": "t", "questions": [q]}
        assert validate_bank(bank) == []
        assert read(write(bank)) == bank, write(bank)
        checked += 1
    assert checked > 1000
