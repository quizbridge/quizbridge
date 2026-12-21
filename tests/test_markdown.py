import copy
import json
from pathlib import Path

import pytest

from quizbridge import validate_bank
from quizbridge.cli import main
from quizbridge.markdown import MarkdownError, read_markdown, write_markdown

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))
# text2qti has no matching questions
NO_MATCHING = {**SAMPLE, "questions": [q for q in SAMPLE["questions"] if q["type"] != "matching"]}
FIXTURE = (Path(__file__).parent / "fixtures" / "text2qti-style.md").read_text("utf-8")


def test_round_trip_is_lossless():
    assert read_markdown(write_markdown(NO_MATCHING)) == NO_MATCHING


def test_writer_output_is_stable():
    md = write_markdown(NO_MATCHING)
    assert write_markdown(read_markdown(md)) == md


def test_multiline_text_round_trips():
    bank = copy.deepcopy(NO_MATCHING)
    bank["questions"][0]["stem"] = "Line one.\nLine two."
    bank["questions"][0]["choices"][0]["feedback"] = "First.\nSecond."
    assert read_markdown(write_markdown(bank)) == bank


def test_paragraphs_lists_and_small_numbers_round_trip():
    bank = {"schema_version": "0.1", "title": "t", "questions": [
        {"id": "a", "type": "essay", "stem": "One.\n\n- item\n  - nested\n\nBreak here  \nnew line."},
        {"id": "b", "type": "numerical", "stem": "?", "answer": 2.5e-06, "tolerance": 1e-07}]}
    assert read_markdown(write_markdown(bank)) == bank


def test_text2qti_style_file():
    bank = read_markdown(FIXTURE)
    assert validate_bank(bank) == []
    assert bank["title"] == "Mixed practice"
    q = {x["id"]: x for x in bank["questions"]}
    assert list(q) == ["Capital-of-Australia", "q2", "Gold", "q4", "q5", "q6", "q7"]

    cap = q["Capital-of-Australia"]
    assert cap["type"] == "single_choice" and cap["points"] == 2
    assert cap["stem"] == "What is the capital of Australia?\nThe city was purpose-built."
    assert cap["feedback"] == {"general": "Canberra became the capital in 1913."}
    assert [c["correct"] for c in cap["choices"]] == [False, True, False]
    assert cap["choices"][0]["feedback"] == "Largest city, not the capital."

    assert [c["correct"] for c in q["q2"]["choices"]] == [True, False, True]
    assert q["Gold"]["answers"] == ["Au", "AU"]
    assert q["Gold"]["feedback"] == {"correct": "Right.", "incorrect": "Check a periodic table."}
    assert (q["q4"]["answer"], q["q4"]["tolerance"]) == (1.4142, 0.0001)
    assert (q["q5"]["answer"], q["q5"]["tolerance"]) == (2.0, 0.5)
    assert (q["q6"]["answer"], q["q6"]["tolerance"]) == (200, 10.0)
    assert q["q7"]["type"] == "essay"


def test_writer_rejects_what_text2qti_cannot_express():
    with pytest.raises(MarkdownError, match="matching"):
        write_markdown(SAMPLE)
    bank = copy.deepcopy(NO_MATCHING)
    bank["questions"][0]["points"] = 0.3
    with pytest.raises(MarkdownError, match="half"):
        write_markdown(bank)


@pytest.mark.parametrize("text", [
    "a)  orphan choice",
    "1.  Upload your work.\n^^^^",
    "GROUP\n1.  Q?\n*a) x\nb)  y\nEND_GROUP",
    "1.  Mixed?\n*a) x\n*   y",
    "1.  No answers?",
])
def test_unsupported_input_raises(text):
    with pytest.raises(MarkdownError):
        read_markdown(text)


def test_cli_convert_markdown(tmp_path):
    src, md, back = tmp_path / "in.json", tmp_path / "bank.md", tmp_path / "back.json"
    src.write_text(json.dumps(NO_MATCHING), "utf-8")
    assert main(["convert", str(src), str(md)]) == 0
    assert main(["convert", str(md), str(back)]) == 0
    assert json.loads(back.read_text("utf-8")) == NO_MATCHING
    assert main(["convert", str(ROOT / "examples" / "sample-bank.json"), str(tmp_path / "x.md")]) == 1
