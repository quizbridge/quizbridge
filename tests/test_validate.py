import copy
import json
from collections import Counter
from pathlib import Path

import pytest

from quizbridge import validate_bank
from quizbridge.cli import main

SAMPLE = Path(__file__).parent.parent / "examples" / "sample-bank.json"


@pytest.fixture
def bank():
    return json.loads(SAMPLE.read_text("utf-8"))


def question(bank, qid):
    return next(q for q in bank["questions"] if q["id"] == qid)


def test_sample_bank_is_valid(bank):
    assert validate_bank(bank) == []


def test_sample_bank_covers_every_type(bank):
    counts = Counter(q["type"] for q in bank["questions"])
    assert sum(counts.values()) == 20
    assert set(counts) == {
        "single_choice", "multiple_choice", "true_false",
        "short_answer", "numerical", "matching", "essay",
    }


def broken(bank, mutate):
    bad = copy.deepcopy(bank)
    mutate(bad)
    return validate_bank(bad)


def test_single_choice_needs_exactly_one_correct(bank):
    def two_correct(b):
        question(b, "sc-capital")["choices"][0]["correct"] = True
    def none_correct(b):
        question(b, "sc-capital")["choices"][1]["correct"] = False
    assert broken(bank, two_correct)
    assert broken(bank, none_correct)


def test_multiple_choice_needs_a_correct_choice(bank):
    def none_correct(b):
        for c in question(b, "mc-primes")["choices"]:
            c["correct"] = False
    assert broken(bank, none_correct)


def test_unknown_and_misplaced_fields_are_rejected(bank):
    assert broken(bank, lambda b: question(b, "tf-water").update(answr=True))
    # 'choices' belongs to choice questions only
    assert broken(bank, lambda b: question(b, "tf-water").update(choices=[]))


def test_type_specific_constraints(bank):
    assert broken(bank, lambda b: question(b, "num-gravity").update(tolerance=-1))
    assert broken(bank, lambda b: question(b, "tf-water").update(answer="yes"))
    assert broken(bank, lambda b: question(b, "match-units").update(pairs=[{"prompt": "Force", "match": "newton"}]))
    assert broken(bank, lambda b: question(b, "sa-gold").update(answers=[]))
    assert broken(bank, lambda b: question(b, "sc-planet").pop("stem"))


def test_duplicate_ids_are_rejected(bank):
    errors = broken(bank, lambda b: question(b, "tf-sun").update(id="tf-water"))
    assert errors == ["questions: duplicate question id 'tf-water'"]

    errors = broken(bank, lambda b: question(b, "mc-primes")["choices"][1].update(id="a"))
    assert errors == ["questions[5].choices: duplicate choice id 'a'"]


def test_cli_exit_codes(tmp_path, bank, capsys):
    assert main(["validate", str(SAMPLE)]) == 0

    bad = tmp_path / "bad.json"
    bank["questions"][0]["choices"][0]["correct"] = True
    bad.write_text(json.dumps(bank), "utf-8")
    assert main(["validate", str(bad)]) == 1
    assert "questions[0].choices" in capsys.readouterr().err

    assert main(["validate", str(tmp_path / "missing.json")]) == 1
