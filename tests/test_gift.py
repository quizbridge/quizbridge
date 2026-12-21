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


@pytest.mark.parametrize("text", ["No answers here", "::Open title A? {T}", "Several {#=1 =2}", "Pair {=a -> b =c}"])
def test_unsupported_input_raises(text):
    with pytest.raises(GiftError):
        read_gift(text)


def one(text):
    return read_gift(text)["questions"][0]


def test_half_right_choice_is_not_in_the_key():
    q = one("Q {=A ~%50%B ~C}")
    assert q["type"] == "single_choice" and [c["correct"] for c in q["choices"]] == [True, False, False]
    assert q["metadata"] == {"partial_credit": {"b": 50.0}}
    assert one("Q {~%100%A ~B}")["type"] == "multiple_choice"  # no "=": Moodle allows several answers


def test_missing_word_format():
    q = one("Grant is {~buried =entombed ~living} in Grant's tomb.")
    assert q["stem"] == "Grant is _____ in Grant's tomb." and q["choices"][1]["correct"]


@pytest.mark.parametrize("spec, answer, tolerance", [
    ("#1..5", 3, 2), ("#-1.5..-0.5", -1, 0.5), ("#1e-05:1e-07", 1e-05, 1e-07), ("#=3#Yes ~#No", 3, None), ("#.5", 0.5, None)])
def test_numerical_forms(spec, answer, tolerance):
    q = one(f"Q {{{spec}}}")
    assert (q["answer"], q.get("tolerance")) == (answer, tolerance)


def test_details_follow_moodles_importer():
    assert one(r"Compute \frac\{1\}\{2\} {#0.5}")["stem"] == r"Compute \frac{1}{2}"  # unknown escapes are kept
    assert one("Who? {no one =nobody}")["answers"] == ["no one", "nobody"]        # first answer without "="
    assert one("[html]<b>Q</b> {=[html]<i>A</i> ~B}")["choices"][0]["text"] == "<i>A</i>"
    q = one("// question: 7  name: Sun\n// [id:sun-1] [tag:astronomy] [tag:a\\]b]\n::Sun::Q {T}")
    assert (q["id"], q["title"], q["tags"]) == ("sun-1", "Sun", ["astronomy", "a]b"])


def test_ids_tags_and_extra_matches_are_written_the_way_moodle_reads_them():
    bank = {"schema_version": "0.1", "title": "t", "questions": [{
        "id": "m1", "type": "matching", "stem": "Match", "tags": ["geo"], "distractors": ["Lagos"],
        "pairs": [{"prompt": "a -> b", "match": "c -> d"}, {"prompt": "e", "match": "f"}]}]}
    gift = write_gift(bank)
    assert "// [id:m1] [tag:geo]" in gift and "= -> Lagos" in gift
    assert read_gift(gift) == bank
    bank["questions"] = [{"id": "s", "type": "short_answer", "stem": "?", "answers": ["x -> y"]}]
    with pytest.raises(GiftError, match="matching"):
        write_gift(bank)


def test_skip_unsupported_collects_messages():
    skipped = []
    bank = read_gift("Just a description.\n\nQ {T}", skipped=skipped)
    assert len(bank["questions"]) == 1 and len(skipped) == 1 and "question 1" in skipped[0]


def test_cli_reads_files_with_byte_order_mark(tmp_path):
    src, dst = tmp_path / "in.gift", tmp_path / "out.json"
    src.write_text("::Sun::Is it hot? {T}", "utf-8-sig")
    assert main(["convert", str(src), str(dst)]) == 0
    assert json.loads(dst.read_text("utf-8"))["questions"][0]["id"] == "Sun"


def test_cli_convert(tmp_path):
    gift = tmp_path / "bank.gift"
    back = tmp_path / "back.json"
    assert main(["convert", str(ROOT / "examples" / "sample-bank.json"), str(gift)]) == 0
    assert main(["convert", str(gift), str(back)]) == 0
    assert json.loads(back.read_text("utf-8")) == SAMPLE
