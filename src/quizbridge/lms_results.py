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
