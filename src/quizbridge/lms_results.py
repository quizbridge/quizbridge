"""Turn LMS quiz result exports into the response table used by item analysis.

Both formats were checked against the source code of the LMS, not yet against a real export.
Questions and choices are matched by their text; column names in other languages are fine.
"""
import html
import re
from functools import cache

from quizbridge.item_analysis import ItemAnalysisError
from quizbridge.markup import render
from quizbridge.text import read_table


def _squash(text):
    return "".join(text.split()).casefold()


def _untag(text):
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


@cache
def _shown(text):
    """A text of the bank as an export shows it."""
    return _untag(render(text))


def _norm(text):
    """Text as compared between bank and export: no tags, entities, whitespace or case.

    Whitespace has to go because the LMS strips tags without leaving a space ("<b>a</b>?" -> "a?").
    """
    return _squash(_untag(text))


def _match(answer, options):
    """The one option that a student's answer stands for: options are (value, text as shown).

    Compared strictly first: "CO" and "Co" can both be choices. An export may keep tags or not.
    """
    for text in (answer, _untag(answer)):
        for same in (lambda t: " ".join(t.split()), lambda t: "".join(t.split()), _squash):
            found = [value for value, shown in options if same(shown) == same(text)]
            if len(found) == 1:
                return found[0]
    return None


def _points(s):
    return float(s.replace(",", "."))


def _is_number(s):
    try:
        _points(s)
        return True
    except ValueError:
        return False


def _read_rows(path):
    rows = [r for r in read_table(path) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ItemAnalysisError("export needs a header row and at least one student")
    return rows[0], [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]]


class _Stems:
    """Find bank questions by question text."""

    def __init__(self, bank):
        self.by_text = {}
        for q in bank["questions"]:
            self.by_text.setdefault(_squash(_shown(q["stem"])), []).append(q)

    def find(self, text):
        found = self.by_text.get(_squash(text)) or self.by_text.get(_norm(text), [])
        if len(found) > 1:
            raise ItemAnalysisError(f"questions {', '.join(q['id'] for q in found)} have the same text, "
                                    "so the export cannot be matched to the bank")
        return found[0] if found else None


def _options(q):
    return [(c["id"], _shown(c["text"])) for c in q["choices"]]


def _split_known(answer, known, sep):
    """Split answer at sep into texts for which known(text) is true; a text may contain sep itself."""
    parts = answer.split(sep)
    out, i = [], 0
    while i < len(parts):
        for j in range(len(parts), i, -1):  # longest match first
            text = sep.join(parts[i:j])
            if known(text):
                out.append(text)
                i = j
                break
        else:
            return None
    return out


# ---------------------------------------------------------------- Canvas
# Classic Quizzes "Student Analysis" CSV, as written by Canvas's
# app/models/quizzes/quiz_statistics/student_analysis.rb: student columns (name and id
# unless the quiz is anonymous, ..., attempt), then for every question a
# "<question id>: <question text>" column with the answer, followed by a column headed by the
# points possible that holds the points earned. Several chosen answers are joined with ","
# and a comma inside an answer is written "\,". A skipped question is an empty answer with 0 points.

QUESTION_COLUMN = re.compile(r"^(\d+):\s*(.*)$", re.S)


def read_canvas_student_analysis(path, bank):
    """Return (question ids, [(student id, cells)], notes) ready for item_analysis.analyse()."""
    header, body = _read_rows(path)
    stems = _Stems(bank)

    pairs, unmatched = [], []
    for i, h in enumerate(header[:-1]):
        m = QUESTION_COLUMN.match(h)
        if not m or not _is_number(header[i + 1]):
            continue
        q = stems.find(m.group(2))
        if q is None:
            unmatched.append(h[:60])
        else:
            pairs.append((i, q, _points(header[i + 1])))
    if unmatched:
        raise ItemAnalysisError("questions in the export not found in the bank: " + "; ".join(unmatched))
    if not pairs:
        raise ItemAnalysisError("no '<id>: <question>' columns found; is this a Canvas Student Analysis CSV?")

    id_col = header.index("id") if "id" in header else None
    attempt_col = header.index("attempt") if "attempt" in header else None
    notes = []
    if id_col is None:
        notes.append("no 'id' column (anonymous quiz or translated header): every row is counted as one student")
    latest = {}  # keep each student's last attempt
    for n, row in enumerate(body, 1):
        sid = (row[id_col] if id_col is not None else "") or f"row {n}"  # logged-out users have no id
        attempt = int(row[attempt_col]) if attempt_col is not None and row[attempt_col].isdigit() else 0
        if sid not in latest or attempt >= latest[sid][0]:
            latest[sid] = (attempt, row)

    table = [(sid, [_canvas_cell(q, row[i].strip(), row[i + 1].strip(), possible, sid) for i, q, possible in pairs])
             for sid, (_, row) in latest.items()]
    return [q["id"] for _, q, _ in pairs], table, notes


def _canvas_cell(q, answer, earned, possible, sid):
    t = q["type"]
    if t in ("matching", "essay"):  # use the points Canvas awarded
        if not earned or (not answer and _points(earned) == 0):
            return ""
        return repr(max(0.0, min(1.0, _points(earned) / possible))) if possible else "0"
    if not answer:
        return ""
    if t in ("single_choice", "multiple_choice"):
        parts = [answer] if t == "single_choice" else [p.replace("\\,", ",") for p in re.split(r"(?<!\\),", answer)]
        found = [_match(p, _options(q)) for p in parts]
        if not all(found):
            raise ItemAnalysisError(f"{q['id']} (student {sid}): answer {answer!r} matches no choice, or more than one")
        return ";".join(found)
    return answer.lower() if t == "true_false" else answer


# ---------------------------------------------------------------- Moodle
# Quiz "Responses" report download, as written by mod/quiz/report/responses/report.php and
# last_responses_table.php (qtype summarise_response): "Question N" (if question text is shown),
# "Response N", "Right answer N" (if shown), always in this order; no response is "-"; several
# chosen choices are joined with "; "; matching answers are "stem -> choice" joined with "; ".

# Translations: "Yanıt 1", "回答1", "1 erantzuna", "1. galdera". The column "Grade/10.00" is none of these.
NUMBERED_COLUMN = re.compile(r"^([^\d/]+?)\s*(\d+)$|^(\d+)([^\d/]+)$")
STUDENT_ID_COLUMNS = ["Email address", "ID number", "Username"]


def _moodle_slots(header, body, stems):
    """{slot number: {"question" | "response" | "right": column}}, whatever the language of the export."""
    by_name = {}  # column name without its number -> {slot: column}
    for i, h in enumerate(header):
        m = NUMBERED_COLUMN.match(h.strip())
        if m:
            by_name.setdefault(m[1] or m[4], {})[int(m[2] or m[3])] = i
    names = list(by_name)
    english = {"Question": "question", "Response": "response", "Right answer": "right"}
    if names and all(n in english for n in names):
        roles = [english[n] for n in names]
    elif len(names) == 1:
        roles = ["response"]
    elif len(names) == 2:
        has_text = any(stems.find(row[i]) for i in by_name[names[0]].values() for row in body)
        roles = ["question", "response"] if has_text else ["response", "right"]
    else:
        roles = ["question", "response", "right"] if len(names) == 3 else []
    if "response" not in roles:
        raise ItemAnalysisError("no 'Response N' columns found; is this a Moodle quiz responses report?")
    slots = {}
    for name, role in zip(names, roles):
        for slot, i in by_name[name].items():
            slots.setdefault(slot, {})[role] = i
    if "right" not in roles:  # in Italian this column has no number; it always follows the response
        numbered = {i for columns in by_name.values() for i in columns.values()}
        for cols in slots.values():
            if "response" in cols and cols["response"] + 1 not in numbered | {len(header)}:
                cols["right"] = cols["response"] + 1
    return {n: cols for n, cols in sorted(slots.items()) if "response" in cols}


def read_moodle_responses(path, bank):
    """Return (question ids, [(student id, cells)], notes) ready for item_analysis.analyse().

    Questions are matched by their text when the export includes the question text
    (needed for random questions); otherwise response N is taken to be the bank's N-th question.
    Essay responses cannot be scored from this report and are left out (see notes).
    """
    header, body = _read_rows(path)
    body = [[re.sub(r"^'(?=\s*[=+@-])", "", cell) for cell in row] for row in body]  # Moodle's guard against formulas
    stems = _Stems(bank)
    slots = _moodle_slots(header, body, stems)
    by_position = bank["questions"]
    id_col = next((header.index(c) for c in STUDENT_ID_COLUMNS if c in header), None)
    if id_col is None:  # translated header: take the column that holds email addresses
        id_col = next((i for i in range(len(header)) if all(re.fullmatch(r"\S+@\S+", r[i]) for r in body)), None)

    def question_for(slot, row):
        cols = slots[slot]
        if "question" in cols:
            q = stems.find(row[cols["question"]])
            if q is None:
                raise ItemAnalysisError(f"question {slot} not found in the bank: {row[cols['question']][:60]!r}")
            return q
        if slot > len(by_position):
            raise ItemAnalysisError(f"response {slot} has no matching question: the bank has {len(by_position)}")
        return by_position[slot - 1]

    students, skipped = {}, set()
    for row in body:
        sid = row[id_col] if id_col is not None else " ".join(row[:2])
        cells = {}
        for slot, cols in slots.items():
            q = question_for(slot, row)
            if q["type"] == "essay":
                skipped.add(q["id"])
                continue
            answer = row[cols["response"]].strip()
            right = row[cols["right"]].strip() if "right" in cols else None
            cells[q["id"]] = "" if answer in ("", "-") else _moodle_cell(q, answer, sid, right)
        students[sid] = cells  # a later attempt replaces an earlier one

    seen = [q["id"] for q in bank["questions"] if any(q["id"] in c for c in students.values())]
    notes = ([f"essay questions left out (no score in this report): {', '.join(sorted(skipped))}"]
             if skipped else [])
    return seen, [(sid, [c.get(qid, "") for qid in seen]) for sid, c in students.items()], notes


def _moodle_cell(q, answer, sid, right=None):
    t = q["type"]
    if t in ("single_choice", "multiple_choice"):
        parts = [answer] if t == "single_choice" else _split_known(answer, lambda p: _match(p, _options(q)) is not None, "; ") or [answer]
        found = [_match(p, _options(q)) for p in parts]
        if not all(found):
            raise ItemAnalysisError(f"{q['id']} (student {sid}): answer {answer!r} matches no choice, or more than one")
        return ";".join(found)
    if t == "true_false":
        if answer.lower() in ("true", "false"):
            return answer.lower()
        if right:  # "Doğru", "Wahr", ...: compare with the right answer in the same language
            return str(q["answer"] if answer == right else not q["answer"]).lower()
        raise ItemAnalysisError(f"{q['id']}: cannot tell whether {answer!r} means true or false; "
                                "export the report with 'Right answer' shown")
    if t == "numerical":
        m = re.match(r"[-+\u2212]?[\d.,]*\d(?:[eE][-+]?\d+)?", answer)  # drop a unit after the number
        return m.group(0) if m else answer
    if t == "matching":
        key = {(_norm(_shown(p["prompt"])), _norm(p["match"])) for p in q["pairs"]}
        prompts = {p for p, _ in key}
        matches = {m for _, m in key} | {_norm(d) for d in q.get("distractors", [])}

        def pair(text):
            stem, _, choice = text.rpartition(" -> ")
            return _norm(stem), _norm(choice)

        pairs = _split_known(answer, lambda p: pair(p)[0] in prompts and pair(p)[1] in matches, "; ")
        if pairs is None:
            raise ItemAnalysisError(f"{q['id']} (student {sid}): cannot read matching answer {answer!r}")
        return repr(sum(pair(p) in key for p in pairs) / len(q["pairs"]))
    for key in q["answers"]:  # Moodle accepts anything where the key has *, and a real asterisk where it has \\*
        pattern = ".*".join(re.escape(part.replace("\\*", "*")) for part in re.split(r"(?<!\\)\*", key))
        if "*" in key and re.fullmatch(pattern, answer, 0 if q.get("case_sensitive") else re.I):
            return key
    return answer
