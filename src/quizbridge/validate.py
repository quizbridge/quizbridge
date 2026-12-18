import json
from functools import cache
from importlib.resources import files

from jsonschema import Draft202012Validator


@cache
def _validator():
    schema = json.loads(files("quizbridge").joinpath("schema/question-bank.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema)


def _path(parts):
    out = ""
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out or "(root)"


def _duplicates(values):
    seen, dups = set(), []
    for v in values:
        if v in seen and v not in dups:
            dups.append(v)
        seen.add(v)
    return dups


def validate_bank(data):
    """Return a list of error messages; an empty list means the bank is valid."""
    errors = [
        f"{_path(e.absolute_path)}: {e.message}"
        for e in sorted(_validator().iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    ]
    if errors:
        return errors

    # Uniqueness rules that JSON Schema cannot express.
    questions = data["questions"]
    for qid in _duplicates(q["id"] for q in questions):
        errors.append(f"questions: duplicate question id {qid!r}")
    for i, q in enumerate(questions):
        for cid in _duplicates(c["id"] for c in q.get("choices", [])):
            errors.append(f"questions[{i}].choices: duplicate choice id {cid!r}")
        for prompt in _duplicates(p["prompt"] for p in q.get("pairs", [])):
            errors.append(f"questions[{i}].pairs: duplicate prompt {prompt!r}")
    return errors
