"""Faults found by reading 292 real quiz files from public repositories (the questions here are our own)."""
from quizbridge.cli import main
from quizbridge.files import load
from quizbridge.gift import read_gift, write_gift
from quizbridge.moodle_xml import read_moodle_xml, write_moodle_xml
from quizbridge.validate import validate_bank

ONE_BAD = """::Tides:: What causes the tides? {=The Moon ~The wind}

::Two keys:: Which one is a tariff? {=Flat rate =Pay as you go ~A handset}

::Empty choice:: Which unit measures data speed? {=Mbit/s ~ ~Volt}

::Salt:: Is sea water salty? {T}
"""


def test_one_bad_question_does_not_cost_the_whole_file():
    skipped = []
    bank = load("x.gift", ONE_BAD.encode(), skipped)
    assert [q["id"] for q in bank["questions"]] == ["Tides", "Salt"]
    assert validate_bank(bank) == []
    assert skipped == ["question 'Two keys': more than one choice is marked as the only right one",
                       "question 'Empty choice': a choice has no text"]


def test_convert_names_the_bad_question_and_how_to_go_on(tmp_path, capsys):
    src, dst = tmp_path / "x.gift", tmp_path / "x.xml"
    src.write_text(ONE_BAD, encoding="utf-8")
    assert main(["convert", str(src), str(dst)]) == 1
    err = capsys.readouterr().err
    assert "question 'Two keys': more than one choice is marked as the only right one" in err
    assert "--skip-unsupported converts the rest" in err
    assert not dst.exists()
    assert main(["convert", str(src), str(dst), "--skip-unsupported"]) == 0
    assert "2 questions, 2 skipped" in capsys.readouterr().out


def test_review_looks_at_the_questions_that_can_be_read(tmp_path, capsys):
    src = tmp_path / "x.gift"
    src.write_text(ONE_BAD, encoding="utf-8")
    assert main(["review", str(src)]) == 0
    out = capsys.readouterr()
    assert "in 2 questions" in out.out
    assert "not reviewed: question 'Empty choice': a choice has no text" in out.err


def test_wrong_choices_of_a_single_choice_question_keep_their_minus_points():
    gift = "::Fibre:: Which cable carries light? {=Fibre ~%-50%Copper ~Coaxial}"
    bank = read_gift(gift)
    assert bank["questions"][0]["metadata"] == {"partial_credit": {"b": -50}}
    assert read_gift(write_gift(bank)) == bank
    xml = write_moodle_xml(bank)
    assert 'fraction="-50"' in xml
    assert read_moodle_xml(xml) == bank


def test_a_short_answer_listed_twice_counts_once():
    assert read_gift("Short for kilobyte? {=kB =KB =kB}")["questions"][0]["answers"] == ["kB", "KB"]
    xml = write_moodle_xml(read_gift("Short for kilobyte? {=kB =KB}")).replace(">KB<", ">kB<")
    assert read_moodle_xml(xml)["questions"][0]["answers"] == ["kB"]


def test_a_question_written_between_the_title_marks_is_read():
    q, = read_gift("::Which layer routes packets?::\n{=Network ~Transport}")["questions"]
    assert q["stem"] == "Which layer routes packets?"


# The next three stopped the import of a whole file into a real Moodle 5.1.

def test_ids_longer_than_moodles_100_characters_stay_out_of_the_id_number():
    bank = read_gift("::" + "Which of these is a unit of data " * 4 + ":: Pick one. {=Byte ~Volt}")
    qid = bank["questions"][0]["id"]
    assert len(qid) > 100
    xml, gift = write_moodle_xml(bank), write_gift(bank)
    assert f"<idnumber>{qid}" not in xml and f"[id:{qid}]" not in gift
    assert read_moodle_xml(xml) == bank and read_gift(gift) == bank


def test_the_numerical_answer_zero_is_written_so_that_moodle_sees_it():
    # its GIFT importer tests empty("0"), which is true in PHP
    bank = read_gift("How many moons has Venus? {#0}")
    assert "{#0:0}" in write_gift(bank)
    assert read_gift(write_gift(bank)) == bank


def test_a_numerical_answer_that_is_no_number_is_set_aside():
    xml = write_moodle_xml(read_gift("::Zero:: 1/0? {#7}\n\n::Fine:: 2+2? {#4}")).replace("<text>7</text>", "<text>Inf</text>")
    skipped = []
    assert [q["id"] for q in read_moodle_xml(xml, skipped=skipped)["questions"]] == ["Fine"]
    assert skipped == ["question 1: the numerical answer 'Inf' is not a number"]


# Feedback that belongs to one answer was dropped without a word (43 questions, 9 repositories).

XML_ANSWERS = """<quiz><question type="shortanswer"><name><text>Unit</text></name><questiontext><text>Unit of power?</text></questiontext>
<answer fraction="100"><text>watt</text><feedback><text>Named after James Watt.</text></feedback></answer>
<answer fraction="100"><text>W</text><feedback><text></text></feedback></answer>
<answer fraction="50"><text>J/s</text><feedback><text>Right, but it has a name.</text></feedback></answer>
<answer fraction="0"><text>joule</text><feedback><text>That is energy.</text></feedback></answer></question>
<question type="numerical"><name><text>Port</text></name><questiontext><text>Port of HTTPS?</text></questiontext>
<answer fraction="100"><text>443</text><tolerance>0</tolerance><feedback><text>Yes.</text></feedback></answer>
<answer fraction="0"><text>80</text><tolerance>0</tolerance><feedback><text>That is HTTP.</text></feedback></answer>
<answer fraction="0"><text>*</text><tolerance>0</tolerance><feedback><text>Look it up.</text></feedback></answer></question></quiz>"""


def test_feedback_of_single_answers_is_kept():
    unit, port = read_moodle_xml(XML_ANSWERS)["questions"]
    assert unit["metadata"]["answer_feedback"] == {"watt": "Named after James Watt.", "J/s": "Right, but it has a name."}
    assert unit["metadata"]["wrong_answers"] == [{"answer": "joule", "feedback": "That is energy."}]
    assert port["metadata"] == {"answer_feedback": {"443": "Yes."}, "wrong_answers": [
        {"answer": "80", "feedback": "That is HTTP."}, {"answer": "*", "feedback": "Look it up."}]}


def test_feedback_of_single_answers_is_written_where_moodle_reads_it():
    bank = read_moodle_xml(XML_ANSWERS)
    # without our comments, so that only what Moodle sees counts
    gift = "\n".join(line for line in write_gift(bank).splitlines() if not line.startswith("// @quizbridge {"))
    xml = "\n".join(line for line in write_moodle_xml(bank).splitlines() if "<!-- quizbridge" not in line)
    for copy in (read_gift(gift), read_moodle_xml(xml)):
        assert [q["metadata"] for q in copy["questions"]] == [q["metadata"] for q in bank["questions"]]


def test_convert_says_when_feedback_of_single_answers_has_no_place(tmp_path, capsys):
    src = tmp_path / "x.xml"
    src.write_text(XML_ANSWERS, encoding="utf-8")
    for name, lost in (("x.zip", True), ("x.md", True), ("x.gift", False), ("y.xml", False), ("x.json", False)):
        assert main(["convert", str(src), str(tmp_path / name)]) == 0
        assert ("2 question(s) with feedback for single answers" in capsys.readouterr().err) == lost, name
