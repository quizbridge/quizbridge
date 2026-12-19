"""Turn LMS quiz result exports into the response table used by item analysis.

Canvas Classic Quizzes "Student Analysis" CSV, as described in university guides:
student columns (name, id, sis_id, section, section_id, section_sis_id, submitted,
attempt), then for every question a "<question id>: <question text>" column with
the student's answer, followed by a column headed by the points possible that holds
the points earned; summary columns at the end.

Not yet checked against a real export: how Canvas separates several chosen
answers (comma assumed) and how blank answers look.
"""
import csv
import html
import re

import markdown as md

from quizbridge.item_analysis import ItemAnalysisError

QUESTION_COLUMN = re.compile(r"^(\d+):\s*(.*)$", re.S)


def _norm(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return " ".join(text.split()).casefold()


def _is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def read_canvas_student_analysis(path, bank):
    """Return (question ids, [(student id, cells)]) ready for item_analysis.analyse()."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if len(rows) < 2:
        raise ItemAnalysisError("export needs a header row and at least one student")
    header = rows[0]
    by_stem = {_norm(md.markdown(q["stem"])): q for q in bank["questions"]}

    pairs, unmatched = [], []
    for i, h in enumerate(header[:-1]):
        m = QUESTION_COLUMN.match(h)
        if not m or not _is_number(header[i + 1]):
            continue
        q = by_stem.get(_norm(m.group(2)))
        if q is None:
            unmatched.append(h[:60])
        else:
            pairs.append((i, q, float(header[i + 1])))
    if unmatched:
        raise ItemAnalysisError("questions in the export not found in the bank: " + "; ".join(unmatched))
    if not pairs:
        raise ItemAnalysisError("no '<id>: <question>' columns found; is this a Canvas Student Analysis CSV?")

    col = {name: header.index(name) for name in ("id", "attempt", "name") if name in header}
    latest = {}  # keep each student's last attempt
    for row in rows[1:]:
        if not row:
            continue
        sid = row[col["id"]] if "id" in col else row[col.get("name", 0)]
        attempt = int(row[col["attempt"]]) if "attempt" in col and row[col["attempt"]].isdigit() else 0
        if sid not in latest or attempt >= latest[sid][0]:
            latest[sid] = (attempt, row)

    table = []
    for sid, (_, row) in latest.items():
        cells = []
        for i, q, possible in pairs:
            answer, earned = row[i].strip(), row[i + 1].strip()
            cells.append(_cell(q, answer, earned, possible, sid))
        table.append((sid, cells))
    return [q["id"] for _, q, _ in pairs], table


def _cell(q, answer, earned, possible, sid):
    if not answer and not earned:
        return ""
    t = q["type"]
    if t in ("single_choice", "multiple_choice"):
        texts = {_norm(md.markdown(c["text"])): c["id"] for c in q["choices"]}
        whole = texts.get(_norm(answer))
        if whole:
            return whole
        parts = [texts.get(_norm(p)) for p in answer.split(",")]
        if t == "multiple_choice" and all(parts):
            return ";".join(parts)
        raise ItemAnalysisError(f"{q['id']} (student {sid}): answer {answer!r} matches no choice")
    if t == "true_false":
        return answer.lower()
    if t in ("short_answer", "numerical"):
        return answer
    # matching, essay: use the points Canvas awarded
    if not earned:
        return ""
    return repr(max(0.0, min(1.0, float(earned) / possible))) if possible else "0"


# ---------------------------------------------------------------- Moodle
# Quiz "Responses" report download. Checked against Moodle's source
# (mod/quiz/report/responses/report.php, last_responses_table.php; qtype summarise_response):
# headers "Question N" (if question text is shown), "Response N", "Right answer N";
# no response is "-"; several chosen choices are joined with "; "; matching answers
# are "stem -> choice" joined with "; "; true/false is "True" / "False" (English).

MOODLE_COLUMN = re.compile(r"^(Question|Response|Right answer) (\d+)$")
STUDENT_ID_COLUMNS = ["Email address", "ID number", "Username"]


def read_moodle_responses(path, bank):
    """Return (question ids, [(student id, cells)], notes) ready for item_analysis.analyse().

    Questions are matched by their text when the export includes "Question N" columns
    (needed for random questions); otherwise Response N is taken to be the bank's N-th question.
    Essay responses cannot be scored from this report and are left out (see notes).
    """
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if len(rows) < 2:
        raise ItemAnalysisError("export needs a header row and at least one attempt")
    header, body = rows[0], rows[1:]
    slots = {}
    for i, h in enumerate(header):
        m = MOODLE_COLUMN.match(h.strip())
        if m:
            slots.setdefault(int(m.group(2)), {})[m.group(1)] = i
    if not any("Response" in s for s in slots.values()):
        raise ItemAnalysisError("no 'Response N' columns found; is this a Moodle quiz responses report?")

    by_stem = {_norm(md.markdown(q["stem"])): q for q in bank["questions"]}
    by_position = bank["questions"]
    id_col = next((header.index(c) for c in STUDENT_ID_COLUMNS if c in header), None)

    def question_for(slot, row):
        cols = slots[slot]
        if "Question" in cols:
            q = by_stem.get(_norm(row[cols["Question"]]))
            if q is None:
                raise ItemAnalysisError(f"question {slot} not found in the bank: {row[cols['Question']][:60]!r}")
            return q
        if slot > len(by_position):
            raise ItemAnalysisError(f"response {slot} has no matching question: the bank has {len(by_position)}")
        return by_position[slot - 1]

    students, order, skipped = {}, [], set()
    for row in body:
        row = row + [""] * (len(header) - len(row))
        sid = row[id_col] if id_col is not None else " ".join(row[:2])
        if sid not in students:
            order.append(sid)
        cells = {}
        for slot, cols in sorted(slots.items()):
            if "Response" not in cols:
                continue
            q = question_for(slot, row)
            if q["type"] == "essay":
                skipped.add(q["id"])
                continue
            answer = row[cols["Response"]].strip()
            cells[q["id"]] = "" if answer in ("", "-") else _moodle_cell(q, answer, sid)
        students[sid] = cells  # a later attempt replaces an earlier one

    seen = [q["id"] for q in bank["questions"] if any(q["id"] in c for c in students.values())]
    notes = ([f"essay questions left out (no score in this report): {', '.join(sorted(skipped))}"]
             if skipped else [])
    table = [(sid, [students[sid].get(qid, "") for qid in seen]) for sid in order]
    return seen, table, notes


def _moodle_cell(q, answer, sid):
    t = q["type"]
    if t in ("single_choice", "multiple_choice"):
        texts = {_norm(md.markdown(c["text"])): c["id"] for c in q["choices"]}
        parts = [texts.get(_norm(p)) for p in (answer.split("; ") if t == "multiple_choice" else [answer])]
        if not all(parts):
            raise ItemAnalysisError(f"{q['id']} (student {sid}): answer {answer!r} matches no choice")
        return ";".join(parts)
    if t == "true_false":
        return answer.lower()
    if t == "numerical":
        m = re.match(r"\s*(-?\d+(?:\.\d+)?)", answer)
        return m.group(1) if m else answer
    if t == "matching":
        key = {_norm(p["prompt"]): _norm(p["match"]) for p in q["pairs"]}
        right = 0
        for pair in answer.split("; "):
            stem, _, choice = pair.partition(" -> ")
            right += key.get(_norm(stem)) == _norm(choice)
        return repr(right / len(key))
    return answer  # short_answer
