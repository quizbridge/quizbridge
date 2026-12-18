import json
from pathlib import Path

import pytest

from quizbridge import validate_bank
from quizbridge.cli import main
from quizbridge.gift import GiftError, read_gift, write_gift

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))
MOODLE = (Path(__file__).parent / "fixtures" / "moodle-style.gift").read_text("utf-8")


def test_round_trip_is_lossless():
    assert read_gift(write_gift(SAMPLE)) == SAMPLE


def test_writer_output_is_stable():
    gift = write_gift(SAMPLE)
    assert write_gift(read_gift(gift)) == gift


def test_moodle_style_file():
    bank = read_gift(MOODLE)
    assert validate_bank(bank) == []
    q = {x["id"]: x for x in bank["questions"]}
    assert [x["type"] for x in bank["questions"]] == [
        "single_choice", "multiple_choice", "true_false", "short_answer",
        "numerical", "numerical", "matching", "essay", "single_choice",
    ]

    cap = q["Capital-of-Australia"]
    assert cap["title"] == "Capital of Australia"
    assert [c["correct"] for c in cap["choices"]] == [True, False, False]
    assert cap["choices"][1]["feedback"] == "Largest city, not the capital."
    assert cap["feedback"] == {"general": "Canberra has been the capital since 1913."}

    assert [c["correct"] for c in q["Primes"]["choices"]] == [True, True, False]
    assert q["Sun"]["answer"] is False
    assert q["Sun"]["feedback"] == {"correct": "Correct.", "incorrect": "No, the Earth orbits the Sun."}
    assert q["q4"]["answers"] == ["Au", "AU"]
    assert q["Root"]["stem"] == "What is \\sqrt{144}?"
    assert (q["Gravity"]["answer"], q["Gravity"]["tolerance"]) == (9.81, 0.05)
    assert q["Capitals"]["pairs"][1] == {"prompt": "Japan", "match": "Tokyo"}
    assert q["Escapes"]["stem"].endswith(": ~ or =?")
    assert [c["text"] for c in q["Escapes"]["choices"]] == ["~", "="]


def test_generated_ids_are_unique():
    bank = read_gift("::Same::A? {T}\n\n::Same::B? {F}\n")
    assert [x["id"] for x in bank["questions"]] == ["Same", "Same-2"]


@pytest.mark.parametrize("text", ["No answers here", "::Open title A? {T}", "Fill {=in} the blank."])
def test_unsupported_input_raises(text):
    with pytest.raises(GiftError):
        read_gift(text)


def test_cli_convert(tmp_path):
    gift = tmp_path / "bank.gift"
    back = tmp_path / "back.json"
    assert main(["convert", str(ROOT / "examples" / "sample-bank.json"), str(gift)]) == 0
    assert main(["convert", str(gift), str(back)]) == 0
    assert json.loads(back.read_text("utf-8")) == SAMPLE
