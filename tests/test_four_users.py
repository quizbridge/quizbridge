"""Faults found by using the program as a teacher, a Canvas user, somebody with a chatbot's quiz and a lecturer would."""
import io
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest

from quizbridge.cli import main
from quizbridge.files import dump, left_out, load, losses
from quizbridge.item_analysis import ItemAnalysisError, analyse, read_responses
from quizbridge.lms_results import read_canvas_student_analysis, read_moodle_responses
from quizbridge.markup import plain, render
from quizbridge.review import review_bank
from quizbridge.validate import validate_bank


def bank(*questions):
    return {"schema_version": "0.1", "title": "T", "questions": list(questions)}


def single(*texts, stem="?", id="q"):
    return {"id": id, "type": "single_choice", "stem": stem,
            "choices": [{"id": "abcdef"[i], "text": t, "correct": i == 0} for i, t in enumerate(texts)]}


# ------------------------------------------------ texts look the same as in Moodle

GIFT = r"""::py::Which runs first? 2*3*4 {=__init__ ~init}

::math::Solve \\(x_1^2 \= 4\\) {=\\(x\=2\\) ~0}

::war::2. Dünya Savaşı ne zaman başladı? {=1939 ~1914}

::code::#include <stdio.h> and `ls` {=C ~sh}

::lines::First line
Second line {=a ~b}

::plain::[plain]What does <b> do? {=bold ~big}

::html::[html]What does <b>x * y * z</b> mean &amp; do? {=a ~b}

::php::What is $a*$b*2? {=1 ~2}

::md::[markdown]Two *words* {=**x** ~y}
"""


def test_gift_texts_keep_their_format():
    for b in (load("a.gift", GIFT.encode()), load("a.xml", dump(load("a.gift", GIFT.encode()), ".xml")),
              load("a.gift", dump(load("a.gift", GIFT.encode()), ".gift")), load("a.zip", dump(load("a.gift", GIFT.encode()), ".zip"))):
        q = {x["id"]: x for x in b["questions"]}
        assert plain(q["py"]["stem"]) == "Which runs first? 2*3*4" and plain(q["py"]["choices"][0]["text"]) == "__init__"
        assert plain(q["math"]["stem"]) == r"Solve \(x_1^2 = 4\)" and plain(q["math"]["choices"][0]["text"]) == r"\(x=2\)"
        assert plain(q["war"]["stem"]) == "2. Dünya Savaşı ne zaman başladı?" and "<ol" not in render(q["war"]["stem"])
        assert plain(q["code"]["stem"]) == "#include and `ls`" and "<h1" not in render(q["code"]["stem"])  # Moodle takes <stdio.h> for a tag
        assert "<br" in render(q["lines"]["stem"])
        assert plain(q["plain"]["stem"]) == "What does <b> do?"
        assert plain(q["html"]["stem"]) == "What does x * y * z mean & do?" and "<b>" in render(q["html"]["stem"])
        assert plain(q["php"]["stem"]) == "What is $a*$b*2?"
        assert "<em>words</em>" in render(q["md"]["stem"]) and "<strong>x</strong>" in render(q["md"]["choices"][0]["text"])
        assert not [f for f in review_bank(b) if f["rule"] == "same-answer-right-and-wrong"]


@pytest.mark.parametrize("kind, text, shown", [
    ("html", "a * b * c\n   d", "a * b * c d"), ("plain_text", "<i> 1. *x*", "<i> 1. *x*"), ("moodle_auto_format", "1. x &lt; y", "1. x < y"),
    ("markdown", "a *b*", "a b"), ("", "<p>x</p>\n<p>\n\n    y_z_</p>", "x y_z_")])
def test_moodle_xml_texts_keep_their_format(kind, text, shown):
    xml = (f'<quiz><question type="shortanswer"><name><text>n</text></name><questiontext{f" format={chr(34)}{kind}{chr(34)}" if kind else ""}>'
           f'<text><![CDATA[{text}]]></text></questiontext><answer fraction="100"><text>*a*</text></answer></question></quiz>')
    q = load("a.xml", xml.encode())["questions"][0]
    assert plain(q["stem"]) == shown and "<pre" not in render(q["stem"])
    assert q["answers"] == ["*a*"]  # what students type is no Markdown


def test_formulas_of_canvas_reach_moodle_and_text2qti():
    img = '<img class="equation_image" data-equation-content="x_1 * y_1" alt="LaTeX: x_1 * y_1">'
    source = dump(bank(single("a", "b", stem="Solve EQ now")), ".qti.xml").decode().replace("EQ", img.replace("<", "&lt;").replace('"', "&quot;"))
    b = load("a.qti.xml", source.encode())
    assert plain(b["questions"][0]["stem"]) == r"Solve \(x_1 * y_1\) now"
    assert "Solve $x_1 * y_1$ now" in dump(b, ".md").decode()


def test_backslash_parentheses_survive_markdown():
    b = bank(single("a", "b", stem=r"Solve \(x_1 = 2\)"))
    for ext in (".gift", ".xml", ".zip", ".qti.xml"):
        assert plain(load("a" + ext, dump(b, ext))["questions"][0]["stem"]) == r"Solve \(x_1 = 2\)"


def test_dollar_formulas_are_noted_for_moodle():
    assert any("single $" in n for n in losses(bank(single("a", "b", stem=r"$\frac{1}{2}$")), ".xml"))
    assert not losses(bank(single("$5", "$6", stem="It costs $5 or US$ 6?")), ".xml")


def test_canvas_shows_tables_code_and_numbered_lists():
    page = render("| A | B |\n|---|---|\n| 1 | 2 |\n\n```python\nfor i in x:\n    print(i)\n```\n\n2.  Mai")
    assert "<table>" in page and "for i in x:\n    print(i)" in page and '<ol start="2">' in page
    assert "$p*q*r$" in render("$p*q*r$")


def test_code_in_gift_keeps_its_shape():
    q = load("a.gift", b"::a::[markdown]Given this file\n\n".replace(b"\n\n", b"\n") + b"    ```python\n    if x:\n        y\n    ```\n    What? {=a ~b}")["questions"][0]
    assert "\n```python\nif x:\n    y\n```\n" in q["stem"]


# ------------------------------------------------ numbers

@pytest.mark.parametrize("ext", [".gift", ".xml", ".json", ".qti.xml", ".zip"])
def test_small_numbers_stay(ext):
    b = load("a.gift", b"::e::Charge? {#1.602e-19:1e-21}\n\n::h::Planck? {#6.6e-34..6.7e-34}")
    e, h = load("a" + ext, dump(b, ext))["questions"]
    assert e["answer"] == pytest.approx(1.602e-19) and e["tolerance"] == pytest.approx(1e-21, rel=1e-3)
    assert h["answer"] == pytest.approx(6.65e-34) and h["tolerance"] == pytest.approx(5e-36, rel=1e-3)


@pytest.mark.parametrize("number", ["NaN", "Infinity", "1e999"])
def test_numbers_no_quiz_can_use(number):
    with pytest.raises(ValueError, match="is not a number"):
        load("a.json", f'{{"questions": [{{"stem": "?", "answer": {number}}}]}}'.encode())


# ------------------------------------------------ what a chatbot writes

QUIZ = json.dumps(bank(single("a", "b")))


@pytest.mark.parametrize("name", ["a.json", "pasted.txt"])
@pytest.mark.parametrize("text", [f"Here is your quiz:\n\n```json\n{QUIZ}\n```\nEnjoy!", f"Sure!\n{QUIZ}\nEnjoy!", f"  ```\n{QUIZ}\n  ```"])
def test_a_whole_reply_is_read(name, text):
    assert validate_bank(load(name, text.encode())) == []


def test_a_list_and_broken_json_get_a_message():
    assert "is a list" in validate_bank(load("pasted.txt", f"[{json.dumps(single('a', 'b'))}]".encode()))[0]
    for text in ("{", "not JSON", "[" * 100000):
        with pytest.raises(ValueError, match="JSON"):
            load("a.json", text.encode())


def test_latex_with_single_backslashes_is_noticed():
    for latex in (r"\frac{1}{2}", r"3 \times 4", r"\beta", r"a \neq b", r"\rho", r"\theta"):
        b = json.loads('{"schema_version": "0.1", "title": "T", "questions": [{"id": "q1", "type": "essay", "stem": "$%s$"}]}' % latex)
        assert "lost its backslashes" in validate_bank(b)[0] and "'q1'" in validate_bank(b)[0]
    assert validate_bank(bank({"id": "q", "type": "essay", "stem": "a\tb\nnew\nline\ttext"})) == []


def test_messages_say_which_question_and_what():
    q = single("a", "b", id="q7")
    q["choices"][1]["correct"] = True
    assert validate_bank(bank(q)) == ["questions[0].choices: more than one choice is marked as the only right one (question 'q7')"]
    for c in q["choices"]:
        c["correct"] = False
    assert validate_bank(bank(q)) == ["questions[0].choices: no correct answer is marked (question 'q7')"]
    for c in q["choices"]:
        del c["correct"]
    assert any("'correct' is a required property" in m for m in validate_bank(bank(q)))
    assert not any("more than one" in m for m in validate_bank(bank(q)))


# ------------------------------------------------ broken and unusual files

def test_damaged_zip(tmp_path, capsys):
    good = dump(bank(single("a", "b")), ".zip")
    with zipfile.ZipFile(io.BytesIO(good)) as zf:
        info = next(i for i in zf.infolist() if "qb_" in i.filename)
    at = info.header_offset + 30 + len(info.filename) + 20
    (tmp_path / "a.zip").write_bytes(good[:at] + bytes(b ^ 255 for b in good[at:at + 20]) + good[at + 20:])
    assert main(["convert", str(tmp_path / "a.zip"), str(tmp_path / "b.json")]) == 1
    assert "cannot be opened" in capsys.readouterr().err


def test_zip_bomb():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf, zf.open("a.xml", "w") as f:
        for _ in range(400):
            f.write(b" " * (1 << 20))
    with pytest.raises(ValueError, match="unpacks to more than"):
        load("a.zip", out.getvalue())


def test_one_bad_grade_costs_one_question():
    def question(grade, fraction):
        return (f'<question type="shortanswer"><name><text>n</text></name><questiontext format="html"><text>?</text></questiontext>'
                f'<defaultgrade>{grade}</defaultgrade><answer fraction="{fraction}"><text>a</text></answer></question>')
    xml = f"<quiz>{question('1', '100')}{question('', '100')}{question('1,5', '100')}{question('1', '')}</quiz>".encode()
    skipped = []
    assert len(load("a.xml", xml, skipped)["questions"]) == 1 and len(skipped) == 3
    with pytest.raises(ValueError, match="question 2: a grade or weight is not a number"):
        load("a.xml", xml)


def test_what_a_bank_has_no_place_for_is_said():
    gift = b"$CATEGORY: a\n\n::q::? {=a ~b}\n\n$CATEGORY: b\n"
    assert left_out("a.gift", gift) == ["2 categories in the file; a bank has no place for them"]
    xml = (b'<quiz><question type="category"><category><text>x</text></category></question><question type="numerical">'
           b'<hint format="html"><text>think</text></hint><hint format="html"><text></text></hint><units><unit><multiplier>1</multiplier></unit></units>'
           b'<partiallycorrectfeedback format="html"><text><![CDATA[half]]></text></partiallycorrectfeedback>'
           b'<responsetemplate format="html"><text></text></responsetemplate></question></quiz>')
    assert [n.split(" in the")[0] for n in left_out("a.xml", xml)] == [
        "1 categories", "1 hints", "1 units of numerical answers", "1 feedback texts for partly correct answers"]
    assert left_out("a.zip", b"") == []


def test_text2qti_files(tmp_path):
    q = "1.  How many?\n=   5\n"
    assert load("a.md", ("quiz title: T\ntitle: One\npoints: 2\n" + q).encode())["questions"][0]["points"] == 2
    with pytest.raises(ValueError, match="texts between the questions"):
        load("a.md", ("Text: Tom has two cats.\n\n" + q).encode())
    with pytest.raises(ValueError, match="several accepted answers"):
        load("a.md", (q + "=   6\n").encode())
    assert any("near 0" in n for n in losses(bank({"id": "q", "type": "numerical", "stem": "?", "answer": 0}), ".md"))
    essay = bank({"id": "q", "type": "essay", "stem": "?", "feedback": {"correct": "yes"}})
    assert losses(essay, ".md") and losses(essay, ".zip") and not losses(essay, ".xml")


# ------------------------------------------------ results

def moodle(tmp_path, *rows):
    (tmp_path / "r.csv").write_text("Email address,Response 1\n" + "".join(f"s{i}@x.org,{r}\n" for i, r in enumerate(rows)))
    return tmp_path / "r.csv"


def test_choices_that_differ_in_case_or_spaces(tmp_path):
    b = bank(single("CO", "Co", "CO2", "every day", "everyday"))
    rows = read_moodle_responses(moodle(tmp_path, "CO", "Co", "every day", "everyday", "co2"), b)[1]
    assert [cells[0] for _, cells in rows] == ["a", "b", "d", "e", "c"]
    with pytest.raises(ItemAnalysisError, match="more than one"):
        read_moodle_responses(moodle(tmp_path, "co", "CO"), b)
    (tmp_path / "c.csv").write_text('name,id,attempt,"7: ?",1.0,n correct\nA,1,1,CO,"1,0",1\nB,2,1,Co,0,0\n')
    assert [c for _, c in read_canvas_student_analysis(tmp_path / "c.csv", b)[1]] == [["a"], ["b"]]


def test_choices_and_questions_about_html(tmp_path):
    b = bank(single("&lt;h1&gt;", "&lt;h2&gt;", stem="Which is bigger, `<h1>` or `<h2>`?"))
    (tmp_path / "r.csv").write_text('Email address,Question 1,Response 1\na@x.org,"Which is bigger, <h1> or <h2>?",<h1>\nb@x.org,"Which is bigger, <h1> or <h2>?",<h2>\n')
    assert [c for _, c in read_moodle_responses(tmp_path / "r.csv", b)[1]] == [["a"], ["b"]]


def test_asterisk_in_a_moodle_key(tmp_path):
    b = bank({"id": "q", "type": "short_answer", "stem": "?", "answers": ["Paris*", r"2\*3"]})
    columns, rows, _ = read_moodle_responses(moodle(tmp_path, '"paris, France"', "Paris", "2*3", "In Paris"), b)
    assert analyse(b, columns, rows).item_stats[0].difficulty == 0.75


def test_empty_rows_and_columns_are_not_students(tmp_path):
    f = tmp_path / "r.csv"
    f.write_text("student,q,\nA,a,\nB,a,\n,,\n,,\n")
    columns, rows = read_responses(f)
    assert (columns, rows) == (["q"], [("A", ["a"]), ("B", ["a"])])
    f.write_text("Email address,Response 1\na@x.org,x\n,\n")
    assert len(read_moodle_responses(f, bank(single("x", "y")))[1]) == 1


# ------------------------------------------------ found by comparing 12,000 real questions before and after

def from_xml(text, kind="html"):
    data = f'<quiz><question type="essay"><name><text>q</text></name><questiontext format="{kind}"><text><![CDATA[{text}]]></text></questiontext></question></quiz>'
    return load("a.xml", data.encode())


def test_indented_html_is_not_code():
    stem = from_xml("<p>Read:</p>\n\n      <p>a) first</p>\n      <pre>\nif x:\n    y</pre>")["questions"][0]["stem"]
    assert "<code>" not in render(stem) and "if x:\n    y" in stem


def test_a_div_that_is_never_closed():
    assert from_xml("<div><p>Who <b>is</b> it?</p>")["questions"][0]["stem"] == "Who <b>is</b> it?"


def test_only_the_question_text_loses_its_indentation():
    q = load("a.gift", b"::a::[markdown]Given\n   ```\n   if x\\:\n       y\n   ```\n{\n=a\n~b\n}")["questions"][0]
    assert "\n```\nif x:\n    y\n```" in q["stem"]


def test_underscores_between_other_letters():
    out = dump(from_xml("{це_є_коментарем}", "plain_text"), ".xml").decode()
    assert "це\\_є\\_коментарем" in out  # Moodle's Markdown would show це<em>є</em>коментарем


@pytest.mark.parametrize("html, sent", [
    (r"<table><tr><td>\(x_1&lt;2\)</td></tr></table><p>So?</p>", r"<td>\(x_1&lt;2\)</td>"),  # Markdown leaves an HTML block alone
    (r"<p>\(x_1&lt;2\)</p>", r"\\(x\_1&lt;2\\)"),
    (r"<p>\(a &amp; b\)</p>", r"\\(a &amp; b\\)"),
])
def test_formulas_in_html(html, sent):
    b = from_xml(html)
    text = next(ET.fromstring(dump(b, ".xml")).iter("questiontext")).findtext("text")
    assert sent in text
    canvas = next(e for e in ET.fromstring(dump(b, ".qti.xml")).iter() if e.tag.endswith("mattext"))
    assert "&amp;lt;" not in canvas.text and (r"\(x_1&lt;2\)" in canvas.text or r"\(a &amp; b\)" in canvas.text)
