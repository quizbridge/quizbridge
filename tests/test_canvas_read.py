import io
import json
import re
import zipfile
from pathlib import Path

import pytest

from quizbridge import validate_bank
from quizbridge.canvas_qti import CanvasQTIError, write_canvas_package, write_canvas_qti
from quizbridge.canvas_read import read_canvas_qti
from quizbridge.cli import main
from quizbridge.files import load
from quizbridge.review import plain

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))


def item(kind, body="", rules="", title="Question", text="&lt;div&gt;&lt;p&gt;What?&lt;/p&gt;&lt;/div&gt;", extra="", label="question_type"):
    """One question in the layout of Canvas's exporter."""
    return (f'<item ident="g1" title="{title}"><itemmetadata><qtimetadata><qtimetadatafield><fieldlabel>{label}</fieldlabel>'
            f'<fieldentry>{kind}</fieldentry></qtimetadatafield></qtimetadata></itemmetadata><presentation><material>'
            f'<mattext texttype="text/html">{text}</mattext></material>{body}</presentation><resprocessing>{rules}</resprocessing>{extra}</item>')


def choices(*texts, cardinality="Single"):
    return (f'<response_lid ident="response1" rcardinality="{cardinality}"><render_choice>' + "".join(
        f'<response_label ident="{n}"><material><mattext texttype="text/plain">{t}</mattext></material></response_label>'
        for n, t in enumerate(texts, 11)) + "</render_choice></response_lid>")


def full_marks(condition):
    return f'<respcondition continue="No"><conditionvar>{condition}</conditionvar><setvar action="Set" varname="SCORE">100</setvar></respcondition>'


def equal(value):
    return f'<varequal respident="response1">{value}</varequal>'


def quiz(*items, title="Week 1"):
    return ('<?xml version="1.0"?><questestinterop xmlns="http://www.imsglobal.org/xsd/ims_qtiasiv1p2">'
            f'<assessment ident="g9" title="{title}"><section ident="root_section">{"".join(items)}</section></assessment></questestinterop>')


def only(xml):
    bank = read_canvas_qti(xml)
    assert validate_bank(bank) == []
    return bank["questions"][0]


def shown(value):
    if isinstance(value, dict):
        return {k: shown(v) if k not in ("id", "type") else v for k, v in value.items()}
    return [shown(v) for v in value] if isinstance(value, list) else plain(value) if isinstance(value, str) else value


def test_our_own_package_comes_back():
    bank = read_canvas_qti(write_canvas_package(SAMPLE))
    assert validate_bank(bank) == [] and bank["title"] == SAMPLE["title"]
    lost = {"tags", "metadata", "grader_info", "case_sensitive", "shuffle"}  # no place in the format
    for before, after in zip(SAMPLE["questions"], bank["questions"], strict=True):
        before = {k: v for k, v in before.items() if k not in lost and not (k == "tolerance" and v == 0)}
        if before["type"] == "essay":
            before.pop("feedback", None), after.pop("feedback", None)
        assert shown(before) == shown(after)


def test_choice_question_from_canvas():
    rule = full_marks(equal(12))
    note = '<itemfeedback ident="11_fb"><flow_mat><material><mattext texttype="text/html">&lt;p&gt;No.&lt;/p&gt;</mattext></material></flow_mat></itemfeedback>'
    q = only(quiz(item("multiple_choice_question", choices("Sydney", "2*3*4"), rule, title="Capital", extra=note)))
    assert q == {"id": "Capital", "type": "single_choice", "stem": "What?", "choices": [
        {"id": "a", "text": "Sydney", "correct": False, "feedback": "No."}, {"id": "b", "text": r"2\*3\*4", "correct": True}]}
    several = "<and>" + equal(11) + "<not>" + equal(12) + "</not>" + equal(13) + "</and>"
    q = only(quiz(item("multiple_answers_question", choices("a", "b", "c", cardinality="Multiple"), full_marks(several))))
    assert [c["correct"] for c in q["choices"]] == [True, False, True] and q["id"] == "q1"


def test_true_false():
    assert only(quiz(item("true_false_question", choices("True", "False"), full_marks(equal(12)))))["answer"] is False
    q = only(quiz(item("true_false_question", choices("Doğru", "Yanlış"), full_marks(equal(11)))))  # edited texts
    assert q["type"] == "single_choice"


@pytest.mark.parametrize("condition, expected", [
    (f"<or>{equal(5.0)}</or>", (5, None)),
    (f"<or>{equal(3.14)}<and><vargte>3.13</vargte><varlte>3.15</varlte></and></or>", (3.14, 0.01)),
    (f"<or>{equal(13.4)}<and><vargt>13.395</vargt><varlte>13.405</varlte></and></or>", (13.4, 0.005)),
    ("<vargte>10</vargte><varlte>20</varlte>", (15, 5)),
])
def test_numerical(condition, expected):
    q = only(quiz(item("numerical_question", rules=full_marks(condition))))
    assert (q["answer"], q.get("tolerance")) == expected


def test_texts():
    def stem(html):
        return only(quiz(item("essay_question", text=html.replace("&", "&amp;").replace("<", "&lt;"))))["stem"]
    assert stem("<div><p>Is a &lt; b &amp; c?</p></div>") == "Is a < b & c?"
    assert stem("<div><p>Is <strong>water</strong> wet?</p></div>") == "Is <strong>water</strong> wet?"
    assert stem("<div><p>One</p><p>Two</p></div>") == "<p>One</p><p>Two</p>"
    assert stem('<div><p>Solve <img class="equation_image" src="/equation_images/x" data-equation-content="x^2=4" alt="LaTeX: x^2=4">.</p></div>') == "Solve \\\\(x^2=4\\\\)."


def test_what_cannot_be_read_is_reported():
    bank_group = '<section ident="g2" title="Pool"><selection_ordering><selection><sourcebank_ref>g3</sourcebank_ref></selection></selection_ordering></section>'
    xml = quiz(item("calculated_question", title="Formula"), item("essay_question"), bank_group,
               item("multiple_choice_question", choices("a", "b"), title="No key"))
    with pytest.raises(CanvasQTIError, match="question bank"):
        read_canvas_qti(xml)
    skipped = []
    assert len(read_canvas_qti(xml, skipped=skipped)["questions"]) == 1
    assert ["Pool" in skipped[0], "calculated_question" in skipped[1], "no correct answer" in skipped[2]] == [True] * 3
    for bad in ("<quiz/>", "not xml", quiz().replace("questestinterop", "other")):
        with pytest.raises(CanvasQTIError):
            read_canvas_qti(bad)


def test_course_export_with_two_quizzes_and_a_bank():
    essay, choice = item("essay_question", title="E"), item("multiple_choice_question", choices("a", "b"), full_marks(equal(11)), title="C")
    reduced = quiz(item("cc.essay.v0p1", title="E", label="cc_profile"))
    question_bank = re.sub("<(/?)assessment[^>]*>", r"<\1objectbank>", quiz(essay)).replace(
        "<objectbank>", "<objectbank><qtimetadata><qtimetadatafield><fieldlabel>bank_title</fieldlabel><fieldentry>Pool</fieldentry></qtimetadatafield></qtimetadata>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("imsmanifest.xml", "<manifest/>")
        zf.writestr("g1/assessment_qti.xml", reduced)  # for other systems; the full one is below
        zf.writestr("non_cc_assessments/g1.xml.qti", quiz(essay, choice, title="Week 1"))
        zf.writestr("non_cc_assessments/g2.xml.qti", question_bank)
    bank = load("course.imscc", buf.getvalue())
    assert [(q["id"], q["tags"]) for q in bank["questions"]] == [("E", ["Week 1"]), ("C", ["Week 1"]), ("E-2", ["Pool"])]
    # another system's cartridge has only the reduced version
    assert read_canvas_qti(reduced)["questions"][0]["type"] == "essay"


def test_file_kinds(tmp_path, capsys):
    canvas, moodle = tmp_path / "quiz.zip", tmp_path / "quiz.xml"
    assert main(["convert", str(ROOT / "examples" / "sample-bank.json"), str(canvas)]) == 0
    assert main(["convert", str(canvas), str(moodle)]) == 0
    assert "20 questions" in capsys.readouterr().out
    # .xml and .txt say nothing about the format, so the content decides
    assert load("export.xml", write_canvas_qti(SAMPLE).encode())["title"] == SAMPLE["title"]
    assert load("moodle.txt", b"What? {=yes ~no}")["questions"][0]["type"] == "single_choice"
    assert load("t.txt", b"1. What?\n*a) yes\nb) no\n")["questions"][0]["choices"][0]["correct"] is True
    assert load("chat.txt", json.dumps(SAMPLE).encode()) == SAMPLE
    assert load("chat.txt", b"```json\n" + json.dumps(SAMPLE).encode() + b"\n```\n") == SAMPLE
    with pytest.raises(ValueError, match="cannot read .docx"):
        load("quiz.docx", b"")
