import json
from pathlib import Path

import pytest

from quizbridge import validate_bank
from quizbridge.cli import main
from quizbridge.gift import read_gift, write_gift
from quizbridge.moodle_xml import MoodleXMLError, read_moodle_xml, write_moodle_xml

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))
EXPORT = (Path(__file__).parent / "fixtures" / "moodle-export.xml").read_text("utf-8")


def test_round_trip_is_lossless():
    assert read_moodle_xml(write_moodle_xml(SAMPLE)) == SAMPLE


def test_writer_output_is_stable():
    xml = write_moodle_xml(SAMPLE)
    assert write_moodle_xml(read_moodle_xml(xml)) == xml


def test_gift_to_moodle_xml_and_back():
    via_gift = read_gift(write_gift(SAMPLE))
    assert read_moodle_xml(write_moodle_xml(via_gift)) == SAMPLE


def test_moodle_export_file():
    bank = read_moodle_xml(EXPORT)
    assert validate_bank(bank) == []
    q = {x["id"]: x for x in bank["questions"]}
    assert list(q) == ["Capital-of-Australia", "primes-01", "Sun", "Gold", "Gravity", "Capitals", "Spacing"]

    cap = q["Capital-of-Australia"]
    assert cap["type"] == "single_choice"
    assert cap["title"] == "Capital of Australia"
    assert cap["stem"] == "<p>What is the capital of <b>Australia</b>?</p>"
    assert [c["correct"] for c in cap["choices"]] == [True, False, False]
    assert cap["choices"][1]["feedback"] == "Largest city, not the capital."
    assert cap["feedback"] == {"correct": "Well done."}
    assert cap["shuffle"] is True and cap["tags"] == ["geography"]
    assert "points" not in cap  # Moodle's default grade of 1 is not stored

    primes = q["primes-01"]
    assert primes["type"] == "multiple_choice" and primes["points"] == 2 and primes["title"] == "Primes"
    assert [c["correct"] for c in primes["choices"]] == [True, True, False]

    assert q["Sun"]["answer"] is False
    assert q["Sun"]["feedback"] == {"correct": "Correct.", "incorrect": "No, the Earth orbits the Sun."}
    assert q["Gold"]["answers"] == ["Au", "Gold"]
    assert "case_sensitive" not in q["Gold"]
    assert (q["Gravity"]["answer"], q["Gravity"]["tolerance"]) == (9.81, 0.05)
    assert q["Capitals"]["pairs"] == [{"prompt": "France", "match": "Paris"}, {"prompt": "Japan", "match": "Tokyo"}]
    assert q["Capitals"]["distractors"] == ["Lagos"] and "shuffle" not in q["Capitals"]
    assert q["Spacing"]["grader_info"] == "Mention retrieval effort."


def test_metadata_with_double_dash_survives():
    bank = {"schema_version": "0.1", "title": "a -- b", "questions": [
        {"id": "q1", "type": "essay", "stem": "<x> & y", "metadata": {"note": "x--y---z"}}]}
    assert read_moodle_xml(write_moodle_xml(bank)) == bank


@pytest.mark.parametrize("text", [
    "<quiz><question type=\"cloze\"><name><text>x</text></name></question></quiz>",
    "<notquiz/>",
    "<quiz><question",
])
def test_unsupported_input_raises(text):
    with pytest.raises(MoodleXMLError):
        read_moodle_xml(text)


def test_cli_convert_xml(tmp_path):
    xml, back = tmp_path / "bank.xml", tmp_path / "back.json"
    assert main(["convert", str(ROOT / "examples" / "sample-bank.json"), str(xml)]) == 0
    assert main(["convert", str(xml), str(back)]) == 0
    assert json.loads(back.read_text("utf-8")) == SAMPLE
