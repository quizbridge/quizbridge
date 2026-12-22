import copy
import json
from pathlib import Path

import pytest

from quizbridge.cli import main
from quizbridge.item_analysis import ItemAnalysisError, analyse, number_readings, read_responses, report_markdown, score

ROOT = Path(__file__).parent.parent
BANK = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))
RESPONSES = ROOT / "examples" / "sample-responses.csv"
Q = {q["id"]: q for q in BANK["questions"]}


@pytest.fixture(scope="module")
def data():
    columns, rows = read_responses(RESPONSES)
    return columns, rows, analyse(BANK, columns, rows)


def item_scores(columns, rows):
    return [[score(Q[c], r[1][j]) for r in rows] for j, c in enumerate(columns)]


def test_scoring_by_type():
    assert score(Q["sc-capital"], "b") == 1 and score(Q["sc-capital"], "a") == 0
    assert score(Q["mc-primes"], "d; a;b") == 1 and score(Q["mc-primes"], "a;b") == 0
    assert score(Q["tf-sun"], "FALSE") == 1
    assert score(Q["sa-gold"], "Au") == 1 and score(Q["sa-gold"], "au") == 0  # case_sensitive
    assert score(Q["sa-ocean"], "pacific ocean") == 1
    assert score(Q["num-gravity"], "9.76") == 1 and score(Q["num-gravity"], "9.7") == 0
    assert score(Q["essay-spacing"], "0.4") == 0.4
    assert score(Q["sc-capital"], "  ") == 0
    with pytest.raises(ItemAnalysisError):
        score(Q["essay-spacing"], "4")
    with pytest.raises(ItemAnalysisError):
        score(Q["tf-sun"], "maybe")


def test_statistics_match_scipy(data):
    stats_mod = pytest.importorskip("scipy.stats")
    columns, rows, stats = data
    scores = item_scores(columns, rows)
    totals = [sum(s) for s in zip(*scores)]
    for j, it in enumerate(stats.item_stats):
        rest = [t - x for t, x in zip(totals, scores[j])]
        assert it.difficulty == pytest.approx(sum(scores[j]) / len(rows))
        assert it.discrimination == pytest.approx(stats_mod.pearsonr(scores[j], rest).statistic)
    assert stats.mean == pytest.approx(sum(totals) / len(totals))


def test_alpha_equals_kr20_for_dichotomous_items(data):
    columns, rows, _ = data
    keep = [c for c in columns if c != "essay-spacing"]  # essay scores are not 0/1
    idx = [columns.index(c) for c in keep]
    sub_rows = [(sid, [cells[i] for i in idx]) for sid, cells in rows]
    stats = analyse(BANK, keep, sub_rows)
    scores = item_scores(keep, sub_rows)
    k, n = len(keep), len(rows)
    totals = [sum(s) for s in zip(*scores)]
    mean = sum(totals) / n
    var = sum((t - mean) ** 2 for t in totals) / n
    pq = sum((sum(s) / n) * (1 - sum(s) / n) for s in scores)
    assert stats.alpha == pytest.approx(k / (k - 1) * (1 - pq / var))


def test_upper_lower_groups(data):
    columns, rows, stats = data
    # 10 students, groups of round(0.27 * 10) = 3. Totals 2,2,1,1,1,1,1,1,0,0:
    # the third place on each side is shared by the six students with total 1.
    keep = ["sc-capital", "sc-photosynthesis"]
    cells = [["b", "b"]] * 2 + [["b", "a"]] * 2 + [["a", "b"]] * 4 + [["a", "a"]] * 2
    small = [(str(i), c) for i, c in enumerate(cells)]
    d = analyse(BANK, keep, small).item_stats[0].upper_lower
    assert d == pytest.approx((2 + 2 / 6) / 3 - (0 + 2 / 6) / 3)
    # and the order of rows in the file does not matter
    base = [it.upper_lower for it in stats.item_stats]
    assert [it.upper_lower for it in analyse(BANK, columns, rows[::-1]).item_stats] == pytest.approx(base)
    opts = {o["id"]: o for o in stats.item_stats[columns.index("sc-capital")].options}
    assert sum(o["all"] for o in opts.values()) == pytest.approx(1.0)  # every student picked one option


def test_wrong_answer_key_is_flagged(data):
    columns, rows, _ = data
    bank = copy.deepcopy(BANK)
    q = next(x for x in bank["questions"] if x["id"] == "sc-planet")
    for c in q["choices"]:  # mark a distractor as correct instead of Mercury
        c["correct"] = c["id"] == "b"
    flags = {it.id: it.flags for it in analyse(bank, columns, rows).item_stats}
    assert "negative discrimination: check the answer key" in flags["sc-planet"]


@pytest.mark.parametrize("typed, reads", [
    ("9,81", [9.81]), ("1,234", [1.234, 1234]), ("1.234,5", [1234.5]), ("1,234.5", [1234.5]),
    ("\u22129.81", [-9.81]), ("1 000", [1000]), ("2e3", [2000]), ("abc", []), ("1.2.3", []), ("nan", [])])
def test_number_readings(typed, reads):
    assert number_readings(typed) == reads


def test_typed_text_in_a_numerical_question_is_wrong_not_an_error():
    assert score(Q["num-gravity"], "9,81") == 1 and score(Q["num-gravity"], "no idea") == 0


def test_unknown_choice_id_is_an_error_not_a_wrong_answer():
    for qid, cell in [("sc-capital", "B"), ("mc-primes", "a;z")]:
        with pytest.raises(ItemAnalysisError, match="no choice with id"):
            score(Q[qid], cell)


def test_small_sample_warning(data):
    columns, rows, stats = data
    assert "Only" not in report_markdown(stats)
    assert "Only 10 students" in report_markdown(analyse(BANK, columns, rows[:10]))


def test_errors():
    with pytest.raises(ItemAnalysisError, match="more than one"):
        analyse(BANK, ["sc-capital"] * 2, [("s1", ["a", "a"]), ("s2", ["b", "b"])])
    with pytest.raises(ItemAnalysisError, match="not in the bank"):
        analyse(BANK, ["nope"], [("s1", ["a"]), ("s2", ["b"])])
    with pytest.raises(ItemAnalysisError, match="at least 2"):
        analyse(BANK, ["sc-capital"], [("s1", ["b"])])


def test_report_and_cli(tmp_path, capsys, data):
    md = report_markdown(data[2])
    assert md.startswith("# Item analysis") and "## Distractors" in md
    assert main(["analyze", str(ROOT / "examples" / "sample-bank.json"), str(RESPONSES)]) == 0
    assert "40 students, 8 items" in capsys.readouterr().out
    assert main(["analyze", str(ROOT / "examples" / "sample-bank.json"), str(RESPONSES), "--format", "json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["students"] == 40 and len(out["item_stats"]) == 8
    bad = tmp_path / "bad.csv"
    bad.write_text("student,sc-capital\ns1,b\n")
    assert main(["analyze", str(ROOT / "examples" / "sample-bank.json"), str(bad)]) == 1


def test_canvas_student_analysis_export():
    from quizbridge.lms_results import read_canvas_student_analysis

    path = Path(__file__).parent / "fixtures" / "canvas-student-analysis.csv"
    columns, rows, notes = read_canvas_student_analysis(path, BANK)
    assert notes == []
    assert columns == ["sc-capital", "mc-primes", "tf-water", "sa-gold", "essay-spacing"]
    table = dict(rows)
    assert list(table) == ["11", "12", "13", "14"]          # one row per student
    assert table["11"] == ["b", "a;b;d", "true", "Au", "0.9"]  # last attempt; essay 4.5 / 5 points
    assert table["13"] == ["c", "a;b;c;d", "false", "", "0.6"]
    stats = analyse(BANK, columns, rows)
    assert {it.id: it.difficulty for it in stats.item_stats}["sa-gold"] == 0.25  # "au" is wrong: case-sensitive


MINI = {"schema_version": "0.1", "title": "t", "questions": [
    {"id": "one", "type": "single_choice", "stem": "What is **bold**?", "choices": [
        {"id": "a", "text": "Yes, it is", "correct": True}, {"id": "b", "text": "No", "correct": False}]},
    {"id": "many", "type": "multiple_choice", "stem": "Pick; several", "choices": [
        {"id": "a", "text": "Paris, France", "correct": True}, {"id": "b", "text": "Rome; Italy", "correct": True},
        {"id": "c", "text": "Oslo", "correct": False}]},
    {"id": "tf", "type": "true_false", "stem": "Sky is blue", "answer": True},
    {"id": "num", "type": "numerical", "stem": "Pi?", "answer": 3.14, "tolerance": 0.005}]}


def test_canvas_details_from_its_source(tmp_path):
    """Skipped = empty answer with 0 points; commas inside answers are escaped; anonymous quizzes have no id."""
    from quizbridge.lms_results import read_canvas_student_analysis

    f = tmp_path / "x.csv"
    f.write_text('section,submitted,1: What is bold?,1.0,2: Pick; several,2.0,3: Sky is blue,1.0,4: Pi?,1.0,score\n'
                 'A,now,"Yes, it is",1,"Paris\\, France,Rome; Italy",2,True,1,3.14,1,5\n'
                 'A,now,,0.0,,0.0,,0.0,,0.0,0\n', "utf-8")
    columns, rows, notes = read_canvas_student_analysis(f, MINI)
    assert columns == ["one", "many", "tf", "num"]
    assert rows == [("row 1", ["a", "a;b", "true", "3.14"]), ("row 2", ["", "", "", ""])]
    assert "every row is counted as one student" in notes[0]


def test_moodle_export_in_another_language(tmp_path):
    from quizbridge.lms_results import read_moodle_responses

    f = tmp_path / "tr.csv"
    f.write_text('Soyadı,Adı,E-posta adresi,"Not/10,00",Soru 1,Yanıt 1,Doğru yanıt 1,Soru 2,Yanıt 2,Doğru yanıt 2,'
                 'Soru 3,Yanıt 3,Doğru yanıt 3\n'
                 'A,B,a@x.org,"5,00",Pick; several,"Paris, France; Rome; Italy",x,Sky is blue,Doğru,Doğru,Pi?,"3,14 rad","3,14"\n'
                 'A,B,b@x.org,"5,00",Pick; several,Oslo,x,Sky is blue,Yanlış,Doğru,Pi?,3,"3,14"\n', "utf-8")
    columns, rows, _ = read_moodle_responses(f, MINI)
    assert columns == ["many", "tf", "num"]
    assert dict(rows) == {"a@x.org": ["a;b", "true", "3,14"], "b@x.org": ["c", "false", "3"]}
    assert [it.difficulty for it in analyse(MINI, columns, rows).item_stats] == [0.5, 0.5, 0.5]


def test_questions_with_the_same_text_are_not_guessed(tmp_path):
    from quizbridge.lms_results import read_canvas_student_analysis

    bank = copy.deepcopy(MINI)
    bank["questions"][3]["stem"] = "Sky is blue"
    f = tmp_path / "x.csv"
    f.write_text("name,id,1: Sky is blue,1.0\nA,1,True,1\nB,2,True,1\n")
    with pytest.raises(ItemAnalysisError, match="same text"):
        read_canvas_student_analysis(f, bank)


def test_canvas_export_errors(tmp_path):
    from quizbridge.lms_results import read_canvas_student_analysis

    other = tmp_path / "other.csv"
    other.write_text("name,id,attempt,999: Not in the bank?,1.0\nA,1,1,x,0\n")
    with pytest.raises(ItemAnalysisError, match="not found in the bank"):
        read_canvas_student_analysis(other, BANK)
    bad = tmp_path / "bad.csv"
    bad.write_text("name,id,attempt,101: What is the capital of Australia?,1.0\nA,1,1,Paris,0\n")
    with pytest.raises(ItemAnalysisError, match="matches no choice"):
        read_canvas_student_analysis(bad, BANK)


def test_cli_reads_canvas_export(capsys):
    path = Path(__file__).parent / "fixtures" / "canvas-student-analysis.csv"
    assert main(["analyze", str(ROOT / "examples" / "sample-bank.json"), str(path), "--from", "canvas"]) == 0
    assert "4 students, 5 items" in capsys.readouterr().out


# "Question 1", "Response 1", "Right answer 1", true, false as Moodle's own translations have them
@pytest.mark.parametrize("question, response, right, true, false", [
    ("Soru {}", "Yanıt {}", "Doğru yanıt {}", "Doğru", "Yanlış"),
    ("{}. galdera", "{} erantzuna", "Erantzun zuzena {}", "Egia", "Gezurra"),
    ("试题 {}", "回答{}", "标准答案{}", "对", "错"),
    ("Domanda {}", "Risposta data {}", "Risposta giusta", "Vero", "Falso"),
])
@pytest.mark.parametrize("with_text", [True, False])
def test_moodle_export_in_the_words_of_other_languages(tmp_path, question, response, right, true, false, with_text):
    from quizbridge.lms_results import read_moodle_responses
    bank = {"questions": [{"id": "a", "type": "true_false", "stem": "Ice is cold.", "answer": True},
                          {"id": "b", "type": "true_false", "stem": "Fire is cold.", "answer": False}]}
    header, row = ["Email", "Grade/100"], ["x@y.org", "50"]
    for n, q in enumerate(bank["questions"], 1):
        header += [question.format(n)] * with_text + [response.format(n), right.format(n)]
        row += [q["stem"]] * with_text + [true, true if q["answer"] else false]
    f = tmp_path / "r.csv"
    f.write_text(",".join(header) + "\n" + ",".join(row) + "\n", "utf-8")
    assert read_moodle_responses(f, bank)[:2] == (["a", "b"], [("x@y.org", ["true", "true"])])


def test_moodle_puts_a_quote_before_answers_that_start_with_a_sign(tmp_path):
    # recent versions do, against formulas in spreadsheets: dataformat::escape_spreadsheet_formula
    from quizbridge.lms_results import read_moodle_responses
    bank = {"questions": [{"id": "n", "type": "numerical", "stem": "g?", "answer": -9.8, "tolerance": 0},
                          {"id": "c", "type": "single_choice", "stem": "1 - 3?", "choices": [
                              {"id": "a", "text": "-2", "correct": True}, {"id": "b", "text": "2", "correct": False}]}]}
    f = tmp_path / "r.csv"
    f.write_text("Email address,Response 1,Response 2\nx@y.org,'-9.8,'-2\nz@y.org,-,-\n")
    assert read_moodle_responses(f, bank)[1] == [("x@y.org", ["-9.8", "a"]), ("z@y.org", ["", ""])]


def test_moodle_responses_report():
    from quizbridge.lms_results import read_moodle_responses

    path = Path(__file__).parent / "fixtures" / "moodle-responses.csv"
    columns, rows, notes = read_moodle_responses(path, BANK)
    assert columns == ["sc-capital", "mc-primes", "tf-sun", "num-gravity", "match-capitals"]  # bank order
    assert notes == ["essay questions left out (no score in this report): essay-spacing"]
    table = dict(rows)
    assert list(table) == ["ada@example.org", "bo@example.org", "cy@example.org"]
    assert table["ada@example.org"] == ["b", "a;b;d", "false", "9.81", "1.0"]  # unit stripped
    assert table["bo@example.org"] == ["b", "a;b", "false", "9.8", "1.0"]  # last attempt wins
    assert table["cy@example.org"] == [""] * 5                              # "-" = no response
    stats = analyse(BANK, columns, rows)
    assert {it.id: it.omitted for it in stats.item_stats}["sc-capital"] == 1


def test_moodle_positional_matching_and_errors(tmp_path):
    from quizbridge.lms_results import read_moodle_responses

    no_text = tmp_path / "no-text.csv"   # without "Question N" columns, Response N = bank question N
    no_text.write_text("Email address,Response 1,Response 2\na@x,Canberra,Carbon dioxide\nb@x,Perth,-\n")
    columns, rows, _ = read_moodle_responses(no_text, BANK)
    assert columns == ["sc-capital", "sc-photosynthesis"]
    assert dict(rows) == {"a@x": ["b", "b"], "b@x": ["d", ""]}
    bad = tmp_path / "bad.csv"
    bad.write_text("Email address,Question 1,Response 1\na@x,What is the capital of Australia?,Paris\n")
    with pytest.raises(ItemAnalysisError, match="matches no choice"):
        read_moodle_responses(bad, BANK)
    with pytest.raises(ItemAnalysisError, match="Response N"):
        read_moodle_responses(RESPONSES, BANK)


def test_cli_reads_moodle_export(capsys):
    path = Path(__file__).parent / "fixtures" / "moodle-responses.csv"
    assert main(["analyze", str(ROOT / "examples" / "sample-bank.json"), str(path), "--from", "moodle"]) == 0
    captured = capsys.readouterr()
    assert "3 students, 5 items" in captured.out and "essay-spacing" in captured.err
