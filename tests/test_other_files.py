"""Files as people really save them: other encodings, Excel's CSV, characters that XML does not allow."""
import csv
import io
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from quizbridge.cli import main
from quizbridge.files import WRITERS, dump, load

ROOT = Path(__file__).parent.parent
BANK = ROOT / "examples" / "sample-bank.json"
GIFT = "::Soru::Türkiye'nin başkenti neresidir? {=Ankara ~İstanbul ~Iğdır}\n"
XML = """<?xml version="1.0" encoding="{0}"?>
<quiz><question type="truefalse"><name><text>a</text></name><questiontext format="html"><text>Iğdır bir şehirdir</text></questiontext>
<answer fraction="100"><text>true</text></answer><answer fraction="0"><text>false</text></answer></question></quiz>"""


@pytest.mark.parametrize("name, data", [
    ("notepad-unicode.gift", GIFT.encode("utf-16")),
    ("declared.xml", XML.format("ISO-8859-9").encode("iso-8859-9")),
    ("declared.xml", XML.format("windows-1254").encode("cp1254")),
    ("utf16.xml", XML.format("UTF-16").encode("utf-16")),
], ids=["utf-16", "iso-8859-9", "windows-1254", "utf-16-xml"])
def test_files_that_say_how_they_are_encoded(name, data):
    assert "ğ" in json.dumps(load(name, data), ensure_ascii=False)


def test_canvas_xml_in_another_encoding():
    xml = dump(load("a.gift", GIFT.encode()), ".qti.xml").decode()
    data = xml.replace('encoding="UTF-8"', 'encoding="ISO-8859-9"').encode("iso-8859-9")
    assert load("a.qti.xml", data)["questions"][0]["stem"].startswith("Türkiye'nin başkenti")


@pytest.mark.parametrize("command", ["convert", "review", "validate"])
def test_a_file_that_is_not_utf8_says_what_to_do(command, tmp_path, capsys):
    src = tmp_path / ("a.json" if command == "validate" else "a.gift")
    src.write_bytes(GIFT.encode("cp1254"))
    assert main([command, str(src)] + ([str(tmp_path / "b.xml")] if command == "convert" else [])) == 1
    assert "save it again as UTF-8" in capsys.readouterr().err


@pytest.mark.parametrize("target", ["nowhere/b.xml", "folder.xml"])
def test_a_place_that_cannot_be_written(target, tmp_path, capsys):
    (tmp_path / "a.gift").write_text(GIFT, "utf-8")
    (tmp_path / "folder.xml").mkdir()
    assert main(["convert", str(tmp_path / "a.gift"), str(tmp_path / target)]) == 1
    assert target.split("/")[-1] in capsys.readouterr().err


@pytest.mark.parametrize("ext", [".xml", ".qti.xml", ".zip"])
def test_characters_that_xml_does_not_allow(ext):
    # a line break copied from PowerPoint is \x0b; one such character made the whole file unreadable
    bank = {"schema_version": "0.1", "title": "a", "questions": [{"id": "a", "type": "short_answer", "stem": "First line\x0bsecond\x1b line", "answers": ["yes\x00"]}]}
    question = load("b" + ext, dump(bank, ext))["questions"][0]
    assert (question["stem"], question["answers"]) == ("First line second line", ["yes"])
    if ext == ".xml":
        ET.fromstring(dump(bank, ext))


def test_no_question_left(tmp_path, capsys):
    (tmp_path / "a.xml").write_text('<quiz><question type="cloze"><name><text>c</text></name></question></quiz>')
    assert main(["convert", str(tmp_path / "a.xml"), str(tmp_path / "b.gift"), "--skip-unsupported"]) == 1
    err = capsys.readouterr().err
    assert "there are no questions" in err and "[]" not in err


def test_the_way_out_is_named_only_if_it_works(tmp_path, capsys):
    cloze = '<question type="cloze"><name><text>c</text></name></question>'
    good = XML.format("UTF-8").split("\n", 1)[1].removeprefix("<quiz>").removesuffix("</quiz>")
    for text, helps in ((f"<quiz>{cloze}{good}</quiz>", True), (f"<quiz>{cloze}</quiz>", False), ("<quiz>", False)):
        (tmp_path / "a.xml").write_text(text, "utf-8")
        assert main(["convert", str(tmp_path / "a.xml"), str(tmp_path / "b.gift")]) == 1
        assert ("--skip-unsupported" in capsys.readouterr().err) is helps


def _table(delimiter, encoding, comma_decimals=False):
    rows = list(csv.reader((ROOT / "examples" / "sample-responses.csv").open(encoding="utf-8")))
    if comma_decimals:
        rows = [[c.replace(".", ",") for c in r] for r in rows]
    out = io.StringIO()
    csv.writer(out, delimiter=delimiter).writerows(rows)
    return out.getvalue().encode(encoding)


@pytest.mark.parametrize("delimiter, encoding, comma_decimals", [
    (";", "utf-8-sig", True),  # "CSV UTF-8" of Excel in Turkey, Germany, France, ...
    (";", "utf-8", False),
    ("\t", "utf-16", False),  # "Unicode text" of Excel
])
def test_response_tables_as_excel_saves_them(delimiter, encoding, comma_decimals, tmp_path, capsys):
    (tmp_path / "r.csv").write_bytes(_table(delimiter, encoding, comma_decimals))
    assert main(["analyze", str(BANK), str(ROOT / "examples" / "sample-responses.csv")]) == 0
    expected = capsys.readouterr().out
    assert main(["analyze", str(BANK), str(tmp_path / "r.csv")]) == 0
    assert capsys.readouterr().out == expected


def test_canvas_report_saved_again_by_excel(tmp_path):
    from quizbridge.lms_results import read_canvas_student_analysis
    source = ROOT / "tests" / "fixtures" / "canvas-student-analysis.csv"
    from test_item_analysis import BANK as CANVAS_BANK
    rows = list(csv.reader(source.open(encoding="utf-8")))
    with (tmp_path / "c.csv").open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f, delimiter=";").writerows(rows)
    assert read_canvas_student_analysis(tmp_path / "c.csv", CANVAS_BANK) == read_canvas_student_analysis(source, CANVAS_BANK)


def test_a_table_without_question_columns(tmp_path, capsys):
    (tmp_path / "r.csv").write_text("student\nana\nben\n")
    assert main(["analyze", str(BANK), str(tmp_path / "r.csv")]) == 1
    assert "no question columns" in capsys.readouterr().err


def test_a_report_can_go_to_a_file_on_windows():
    # there the output of a redirected command has the old Windows encoding, which has no ✓
    done = subprocess.run([sys.executable, "-m", "quizbridge.cli", "analyze", str(BANK), str(ROOT / "examples" / "sample-responses.csv")],
                          capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1254"})
    assert done.returncode == 0, done.stderr.decode()
    assert "✓" in done.stdout.decode("utf-8")


def test_validate_reads_what_convert_reads(tmp_path, capsys):
    # an answer copied from a chatbot with its ``` fence, and a file that is not JSON
    text = "```json\n" + BANK.read_text("utf-8") + "\n```\n"
    (tmp_path / "chat.json").write_bytes(text.replace("\n", "\r\n").encode())  # as Windows saves it
    (tmp_path / "quiz.gift").write_text(GIFT, "utf-8")
    assert main(["validate", str(tmp_path / "chat.json"), str(tmp_path / "quiz.gift")]) == 0
    assert capsys.readouterr().out.count(": ok") == 2


# Word and PowerPoint have line breaks of their own; copied text brings them along
@pytest.mark.parametrize("ext", sorted(WRITERS))
@pytest.mark.parametrize("br", ["\n", "\u2028", "\x0b", "\x85", "\r"])
def test_line_breaks_of_other_programs(ext, br):
    bank = json.loads(BANK.read_text("utf-8"))
    q = {"id": "q1", "type": "single_choice", "title": f"One{br}two", "stem": f"Which{br}~one?",
         "choices": [{"id": "a", "text": f"yes{br}b) maybe", "correct": True}, {"id": "b", "text": "no", "correct": False}]}
    again = load("x" + ext, dump({**bank, "title": f"My{br}quiz", "questions": [q]}, ext))
    assert len(again["questions"]) == 1 and len(again["questions"][0]["choices"]) == 2
