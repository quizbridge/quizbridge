import json
import random
import re
from pathlib import Path

import pytest

from quizbridge import review_bank, validate_bank
from quizbridge.cli import main
from quizbridge.review import _tail

ROOT = Path(__file__).parent.parent
DRAFT = ROOT / "examples" / "ai-draft.json"
SAMPLE = ROOT / "examples" / "sample-bank.json"


def single(right, *wrong, stem="Which one?", qid="q", at=0, **extra):
    texts = [*wrong[:at], right, *wrong[at:]]
    return {"id": qid, "type": "single_choice", "stem": stem,
            "choices": [{"id": "abcdef"[i], "text": t, "correct": i == at} for i, t in enumerate(texts)], **extra}


def rules(*questions):
    bank = {"schema_version": "0.1", "title": "t", "questions": list(questions)}
    assert validate_bank(bank) == []
    return [f["rule"] for f in review_bank(bank)]


@pytest.mark.parametrize("right, wrong", [
    ("Paris", "Paris"), ("Paris", "**Paris.**"), ("0.25", "1/4"), ("50%", "0,5"), ("$2$", "2.0"), ("−3", "-3")])
def test_the_same_answer_marked_right_and_wrong(right, wrong):
    assert rules(single(right, wrong, "other")) == ["same-answer-right-and-wrong"]


@pytest.mark.parametrize("right, wrong", [
    ("CO", "Co"), ("Let's eat, Ali.", "Let's eat Ali."), ("$x_1$", "$x_2$"), ("1,000", "1"), ("-2", "2"),
    ("![a](1.png)", "![a](2.png)"), ("10", "10 m"), ("Polish", "polish")])
def test_different_answers_are_left_alone(right, wrong):
    assert rules(single(right, wrong, "other")) == []


def test_choices():
    assert rules(single("a", "b", "b")) == ["same-choice-twice"]
    everything = {"id": "m", "type": "multiple_choice", "stem": "Which?",
                  "choices": [{"id": i, "text": i, "correct": True} for i in "ab"]}
    assert rules(everything) == ["all-correct"]
    for text in ("All of the above", "None of these.", "A and C", "Both a and b", "Hepsi", "Yukarıdakilerin hiçbiri", "A ve B"):
        assert rules(single("one", "two", text)) == ["all-or-none"], text
    for text in ("All of the planets", "None", "a and b are equal", "Both sides"):
        assert rules(single("one", "two", text)) == [], text


def test_answers_that_give_themselves_away():
    assert rules(single("The share of customers who leave in a month", "New sign-ups", "Price")) == ["longest-is-correct"]
    assert rules(single("Carbon dioxide", "Oxygen", "Nitrogen")) == []  # longer, but not by much
    assert rules(single("Mercury", "Venus", stem="Which planet has the same name as mercury in a thermometer?")) == ["answer-in-stem"]
    assert rules(single("Mercury", "Venus", stem="Which is hotter, Mercury or Venus?")) == []
    short = {"id": "s", "type": "short_answer", "stem": "In packet switching, what is cut?", "answers": ["data", "packet switching"]}
    assert rules(short) == ["answer-in-stem"]
    match = {"id": "m", "type": "matching", "stem": "Match.", "distractors": ["Rome", "Oslo"],
             "pairs": [{"prompt": "Italy", "match": "Rome"}, {"prompt": "France", "match": "Paris"}]}
    assert rules(match) == ["same-answer-right-and-wrong"]


def test_negative_questions():
    flagged = ["Which of these is not a planet?", "Which gas cannot burn?", "All are prime except:", "Hangisi bir gezegen değildir?"]
    fine = ["Which of these is NOT a planet?", "Which of these is **not** a planet?", "Which gas <b>cannot</b> burn?",
            "Hangisi bir gezegen **değildir**?", "If a car is not moving, what is its speed?",
            "What is the least common multiple of 4 and 6?", "Which note follows this one?"]
    for stem in flagged:
        assert rules(single("a", "b", stem=stem)) == ["unmarked-negative"], stem
    for stem in fine:
        assert rules(single("a", "b", stem=stem)) == [], stem


def test_patterns_over_the_whole_bank():
    def bank(at, **extra):
        return [single("r", "s", "t", "u", qid=f"q{i}", stem=f"Question {i}?", at=at(i), **extra) for i in range(12)]
    assert rules(*bank(lambda i: 1)) == ["position-pattern"]
    assert rules(*bank(lambda i: 1, shuffle=True)) == []
    assert rules(*bank(lambda i: i % 4)) == []
    longest = [single("longer", "s", "t", "u", qid=f"q{i}", stem=f"Question {i}?", at=i % 4) for i in range(12)]
    assert rules(*longest) == ["longest-pattern"]
    judge = [{"id": f"t{i}", "type": "true_false", "stem": f"Claim {i}.", "answer": True} for i in range(9)]
    assert rules(*judge) == ["true-false-pattern"]
    assert rules(*judge[:5]) == []  # five in a row happen by chance


def test_the_same_question_twice():
    a, b = single("x", "y", stem="Which one?", qid="a"), single("x", "y", stem="Which  **one**?", qid="b", at=1)
    assert rules(a, b) == ["same-question-twice"]
    assert rules(a, single("x", "z", qid="b")) == []  # same words, other choices
    pictures = [single("x", "y", stem=f"What is this? ![p]({i}.png)", qid=f"q{i}") for i in range(2)]
    assert rules(*pictures) == []


def test_tail_matches_scipy():
    stats = pytest.importorskip("scipy.stats")
    for k in range(11):
        assert _tail(k, [0.25] * 10) == pytest.approx(stats.binom.sf(k - 1, 10, 0.25))


def test_random_banks_rarely_show_a_pattern():
    rng = random.Random(4)
    found = 0
    for _ in range(300):
        qs = [single(*("x" * rng.randint(1, 30) + str(j) + "!" for j in range(4)), qid=f"q{i}", stem=f"Question {i}?", at=rng.randrange(4))
              for i in range(30)]
        found += any(f["rule"].endswith("-pattern") for f in review_bank({"questions": qs}))
    assert found / 300 < 0.04


@pytest.mark.parametrize("stem, answer, other", [  # no spaces between words, or endings joined to them
    ("在水循环中，水在海洋和陆地之间移动。这个过程叫什么？", "水循环", "降雨"),
    ("水循環では、水が海と陸の間を移動します。この現象を何といいますか。", "水循環", "降雨現象"),
    ("ในวัฏจักรของน้ำน้ำเคลื่อนที่ไปมา กระบวนการนี้เรียกว่าอะไร", "วัฏจักรของน้ำ", "ฝนตกหนัก"),
    ("물의 순환에서는 물이 이동합니다. 이 현상을 무엇이라고 합니까?", "물의 순환", "강한 비바람"),
])
def test_an_answer_in_the_question_is_found_in_writing_without_spaces(stem, answer, other):
    assert rules({"id": "q", "type": "short_answer", "stem": stem, "answers": [answer]}) == ["answer-in-stem"]
    assert rules(single(answer, other, stem=stem)) == ["answer-in-stem"]
    assert rules(single(other, answer, stem=stem)) == []


def test_command(capsys, tmp_path):
    assert main(["review", str(SAMPLE)]) == 0
    assert "nothing found in 20 questions" in capsys.readouterr().out
    assert main(["review", str(DRAFT)]) == 0
    out = capsys.readouterr().out
    assert "half: choices b and c say the same" in out and "11 thing(s) to look at in 10 questions" in out
    assert main(["review", str(DRAFT), "--format", "json"]) == 0
    assert {"rule": "longest-is-correct", "questions": ["erosion"]}.items() <= json.loads(capsys.readouterr().out)[1].items()
    gift = tmp_path / "q.gift"
    gift.write_text("Which is not a prime? {=4 ~5 ~5}")
    assert main(["review", str(gift)]) == 0
    assert "[same-choice-twice]" in capsys.readouterr().out
    gift.write_text("Broken {=a")
    assert main(["review", str(gift)]) == 1
    assert main(["review", str(tmp_path / "x.docx")]) == 1


def test_the_prompt_in_the_docs_asks_for_a_valid_bank():
    text = (ROOT / "docs" / "ai-questions.md").read_text("utf-8")
    bank = json.loads(re.search(r"^\{.*?^\}", text, re.S | re.M)[0])
    assert validate_bank(bank) == []
