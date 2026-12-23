import json
import re
from functools import cache
from importlib.resources import files

from jsonschema import Draft202012Validator

from quizbridge.attachments import is_base64, map_texts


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


# (last name in the path, rule of the schema) -> what is wrong, for people who never saw the schema
PROBLEMS = {
    ("choices", "contains"): "no correct answer is marked",
    ("choices", "maxContains"): "more than one choice is marked as the only right one",
    ("choices", "minItems"): "it has fewer than two choices",
    ("text", "minLength"): "a choice has no text",
    ("stem", "minLength"): "it has no question text",
    ("answers", "minItems"): "it has no accepted answer",
    ("answers", "minLength"): "an accepted answer is empty",
    ("pairs", "minItems"): "a matching question needs at least two pairs",
    ("prompt", "minLength"): "a matching pair is incomplete",
    ("match", "minLength"): "a matching pair is incomplete",
}


# "\frac" in JSON is a form feed and "rac": what is left of LaTeX written with one backslash
BROKEN_LATEX = re.compile("[\x08\x0c]|\t(?=imes|ext|heta|frac|an\\b|au\\b|o\\b|riangle|ilde)|\r(?=ho|ight|angle)|\n(?=eq\\b|abla|u\\b|otin)")


def _in_words(error):
    name = next((p for p in reversed(error.absolute_path) if isinstance(p, str)), "")
    return PROBLEMS.get((name, error.validator)) or error.message[:200]


def _which(data, path):
    """The question an error is about, for people who do not count from zero."""
    if len(path) < 2 or path[0] != "questions":
        return ""
    q = data["questions"][path[1]]
    return f" (question {q['id']!r})" if isinstance(q, dict) and isinstance(q.get("id"), str) else ""


def question_problem(q):
    """What is wrong with one question, in words; None if nothing is."""
    bank = {"schema_version": "0.1", "title": "-", "questions": [q]}
    for e in _validator().iter_errors(bank):
        words = _in_words(e)
        return words if words in PROBLEMS.values() else f"{_path(list(e.absolute_path)[2:])}: {words}"
    return next((m.split(": ", 1)[1] for m in validate_bank(bank)), None)


def validate_bank(data):
    """Return a list of error messages; an empty list means the bank is valid."""
    if isinstance(data, dict) and data.get("questions") == []:
        return ["there are no questions"]
    if isinstance(data, list):
        return ['the file is a list; the questions belong into {"schema_version": "0.1", "title": "...", "questions": [...]}']
    errors = [
        f"{_path(e.absolute_path)}: {_in_words(e)}{_which(data, e.absolute_path)}"
        for e in sorted(_validator().iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    ]
    if errors:
        return errors

    # Uniqueness rules that JSON Schema cannot express.
    questions = data["questions"]
    for qid in _duplicates(q["id"] for q in questions):
        errors.append(f"questions: duplicate question id {qid!r}")
    for i, q in enumerate(questions):
        texts = []
        map_texts(q, texts.append)
        if any(map(BROKEN_LATEX.search, texts)):
            errors.append(f"questions[{i}]: a formula lost its backslashes; in JSON write two for each one, "
                          f"as in \\\\frac (question {q['id']!r})")
        for cid in _duplicates(c["id"] for c in q.get("choices", [])):
            errors.append(f"questions[{i}].choices: duplicate choice id {cid!r}")
        for prompt in _duplicates(p["prompt"] for p in q.get("pairs", [])):
            errors.append(f"questions[{i}].pairs: duplicate prompt {prompt!r}")
        for name in _duplicates(f["name"] for f in q.get("files", [])):
            errors.append(f"questions[{i}].files: duplicate file name {name!r}")
        errors += [f"questions[{i}].files: the data of {f['name']!r} is not base64"
                   for f in q.get("files", []) if not is_base64(f["data"])]
    return errors
