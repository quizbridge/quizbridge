import json
import xml.etree.ElementTree as ET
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
    assert q["Gold"]["answers"] == ["Au"]  # "Gold" is worth 50%: not a right answer, but not lost
    assert q["Gold"]["metadata"] == {"partial_credit": {"Gold": 50.0}}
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


def test_markup_is_written_as_cdata_like_moodle_does():
    # Moodle's reader loses the line breaks in "<b>x</b>\n\nÇok" when the tags are escaped instead
    bank = {"schema_version": "0.1", "title": "t", "questions": [
        {"id": "q", "type": "essay", "stem": "<b>x</b>\n\nÇok & az ]]> son"}]}
    xml = write_moodle_xml(bank)
    assert "<text><![CDATA[<b>x</b>\n\nÇok & az ]]]]><![CDATA[> son]]></text>" in xml
    assert read_moodle_xml(xml) == bank


def test_id_numbers_with_spaces():
    bank = read_moodle_xml(EXPORT.replace("primes-01", "T &amp; F 1"))
    assert validate_bank(bank) == [] and "T-F-1" in [q["id"] for q in bank["questions"]]


def test_feedback_without_a_place_in_moodle_survives():
    fb = {"correct": "Yes -- well done.", "incorrect": "No."}
    bank = {"schema_version": "0.1", "title": "t", "questions": [
        {"id": "s", "type": "short_answer", "stem": "?", "answers": ["x"], "feedback": fb},
        {"id": "n", "type": "numerical", "stem": "?", "answer": 1, "feedback": fb},
        {"id": "e", "type": "essay", "stem": "?", "feedback": {**fb, "general": "g"}}]}
    assert read_moodle_xml(write_moodle_xml(bank)) == bank


def test_half_right_choice_is_not_in_the_key():
    xml = ('<quiz><question type="multichoice"><name><text>x</text></name><questiontext><text>?</text></questiontext>'
           '<single>true</single><answer fraction="100"><text>A</text></answer>'
           '<answer fraction="50"><text>B</text></answer></question></quiz>')
    q = read_moodle_xml(xml)["questions"][0]
    assert [c["correct"] for c in q["choices"]] == [True, False]
    assert q["metadata"] == {"partial_credit": {"b": 50.0}}


def test_several_numerical_answers_are_rejected_not_dropped():
    xml = ('<quiz><question type="numerical"><name><text>x</text></name><questiontext><text>?</text></questiontext>'
           '<answer fraction="100"><text>1</text></answer><answer fraction="100"><text>2</text></answer></question></quiz>')
    with pytest.raises(MoodleXMLError, match="exactly one"):
        read_moodle_xml(xml)


def test_skip_unsupported(tmp_path, capsys):
    good = EXPORT.replace("</quiz>", '<question type="cloze"><name><text>x</text></name></question></quiz>')
    src, dst = tmp_path / "in.xml", tmp_path / "out.json"
    src.write_text(good, "utf-8")
    assert main(["convert", str(src), str(dst)]) == 1
    assert "--skip-unsupported" in capsys.readouterr().err and not dst.exists()
    assert main(["convert", str(src), str(dst), "--skip-unsupported"]) == 0
    captured = capsys.readouterr()
    assert "7 questions, 1 skipped" in captured.out and "unsupported Moodle question type 'cloze'" in captured.err


def test_cli_convert_xml(tmp_path):
    xml, back = tmp_path / "bank.xml", tmp_path / "back.json"
    assert main(["convert", str(ROOT / "examples" / "sample-bank.json"), str(xml)]) == 0
    assert main(["convert", str(xml), str(back)]) == 0
    assert json.loads(back.read_text("utf-8")) == SAMPLE


WEIGHTS = """<quiz>
<question type="multichoice"><name><text>no-penalty</text></name><questiontext><text>Pick two</text></questiontext><single>false</single>
<answer fraction="50"><text>A</text></answer><answer fraction="50"><text>B</text></answer><answer fraction="0"><text>C</text></answer></question>
<question type="multichoice"><name><text>half</text></name><questiontext><text>Best one</text></questiontext><single>true</single>
<answer fraction="100"><text>A</text></answer><answer fraction="50"><text>B</text></answer><answer fraction="0"><text>C</text></answer></question>
<question type="shortanswer"><name><text>short</text></name><questiontext><text>Symbol?</text></questiontext>
<answer fraction="100"><text>Au</text></answer><answer fraction="33.33333"><text>Gold</text></answer></question></quiz>"""


def _fractions(xml):
    return [[float(a.get("fraction")) for a in q.findall("answer")] for q in ET.fromstring(xml).findall("question")]


def test_scoring_survives_conversion():
    expected = [[50, 50, 0], [100, 50, 0], [100, 33.33333]]
    bank = read_moodle_xml(WEIGHTS)
    assert _fractions(write_moodle_xml(bank)) == expected
    foreign_gift = "\n".join(line for line in write_gift(bank).splitlines() if not line.startswith("//"))
    assert _fractions(write_moodle_xml(read_gift(foreign_gift))) == expected


def test_kept_weights_never_override_an_edited_key():
    bank = read_moodle_xml(WEIGHTS)
    for c, right in zip(bank["questions"][0]["choices"], (False, True, True)):
        c["correct"] = right
    assert _fractions(write_moodle_xml(bank))[0] == [-100, 50, 50]


def test_convert_says_when_weights_are_lost(tmp_path, capsys):
    (tmp_path / "bank.xml").write_text(WEIGHTS)
    assert main(["convert", str(tmp_path / "bank.xml"), str(tmp_path / "bank.md")]) == 0
    assert "3 question(s) with partial credit" in capsys.readouterr().err


def test_convert_says_when_images_are_left_behind(tmp_path, capsys):
    (tmp_path / "bank.xml").write_text(WEIGHTS.replace("Pick two", '&lt;img src="@@PLUGINFILE@@/map.png"&gt;'))
    assert main(["convert", str(tmp_path / "bank.xml"), str(tmp_path / "bank.gift")]) == 0
    assert "1 question(s) show pictures or other files that are not in the source file" in capsys.readouterr().err
