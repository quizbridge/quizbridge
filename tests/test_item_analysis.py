import copy
import json
from pathlib import Path

import pytest

from quizbridge.cli import main
from quizbridge.item_analysis import ItemAnalysisError, analyse, read_responses, report_markdown, score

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
    # 40 students -> groups of round(0.27 * 40) = 11
    scores = item_scores(columns, rows)
    totals = [sum(s) for s in zip(*scores)]
    order = sorted(range(len(rows)), key=lambda i: totals[i], reverse=True)
    up, low = order[:11], order[-11:]
    j = columns.index("sa-gold")
    expected = sum(scores[j][i] for i in up) / 11 - sum(scores[j][i] for i in low) / 11
    assert stats.item_stats[j].upper_lower == pytest.approx(expected)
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


def test_errors():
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
    columns, rows = read_canvas_student_analysis(path, BANK)
    assert columns == ["sc-capital", "mc-primes", "tf-water", "sa-gold", "essay-spacing"]
    table = dict(rows)
    assert list(table) == ["11", "12", "13", "14"]          # one row per student
    assert table["11"] == ["b", "a;b;d", "true", "Au", "0.9"]  # last attempt; essay 4.5 / 5 points
    assert table["13"] == ["c", "a;b;c;d", "false", "", "0.6"]
    stats = analyse(BANK, columns, rows)
    assert {it.id: it.difficulty for it in stats.item_stats}["sa-gold"] == 0.25  # "au" is wrong: case-sensitive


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
