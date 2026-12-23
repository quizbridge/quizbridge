"""text2qti-compatible Markdown quiz format reader and writer.

Syntax follows text2qti (https://github.com/gpoore/text2qti), so files written
here can be fed to text2qti for Canvas, and text2qti files can be read here.
Fields text2qti cannot express (question id, tags, true/false type, ...) go in
`% @quizbridge {...}` comment lines, which text2qti discards.
Not supported: matching questions, question groups, text regions, file upload.
"""
import json
import re

from quizbridge.gift import NUMBER, choice_id, exact
from quizbridge.markup import dollars

META = "% @quizbridge "
BANK_META = "% @quizbridge-bank "
LOSSY = ["tags", "metadata", "case_sensitive", "shuffle", "distractors", "grader_info"]
HEADER_KEYS = re.compile(r"^(quiz description|shuffle answers|show correct answers|one question at a time|"
                         r"can't go back|cant go back|feedback is solution|solutions sample groups)\s*:", re.I)


LINE_BREAK = re.compile("\r\n|[\n\r\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")  # what other programs also take for the end of a line


class MarkdownError(ValueError):
    pass


def _one_line(text):
    return " ".join(text.split())


def _num(x):
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def _lines(prefix, text):
    """First line after the marker, continuation lines indented to line up."""
    pad = " " * len(prefix)
    first, *rest = LINE_BREAK.split(dollars(text))
    return [prefix + first] + [pad + r if r else "" for r in rest]


# ---------------------------------------------------------------- writer

def write_markdown(bank):
    out = [f"Quiz title: {_one_line(bank['title'])}"]
    if "language" in bank:
        out.append(BANK_META + json.dumps({"language": bank["language"]}, ensure_ascii=False))
    out.append("")
    for n, q in enumerate(bank["questions"], 1):
        out += _write_question(q, n) + [""]
    return "\n".join(out)


def _write_question(q, n):
    t = q["type"]
    if t == "matching":
        raise MarkdownError(f"question {q['id']!r}: text2qti has no matching questions")
    meta = {"id": q["id"], **{k: q[k] for k in LOSSY if k in q}}
    if "title" in q:
        meta["title"] = q["title"]
    choices = q.get("choices")
    if t == "true_false":
        meta["type"] = "true_false"
        choices = [{"id": "a", "text": "True", "correct": q["answer"]},
                   {"id": "b", "text": "False", "correct": not q["answer"]}]
    ids = [c["id"] for c in q.get("choices", [])]
    if ids != [choice_id(i) for i in range(len(ids))]:
        meta["choice_ids"] = ids
    if t == "single_choice" and len(ids) > 26:
        raise MarkdownError(f"question {q['id']!r}: text2qti letters choices a) to z), so at most 26")

    out = [META + json.dumps(meta, ensure_ascii=False), f"Title: {_one_line(q.get('title', q['id']))}"]
    if "points" in q:
        if (q["points"] * 2) % 1:
            raise MarkdownError(f"question {q['id']!r}: text2qti points must be whole or half numbers")
        out.append(f"Points: {_num(q['points'])}")
    out += _lines(f"{n}.  ", q["stem"])
    fb = q.get("feedback", {})
    for key, marker in (("general", "...  "), ("correct", "+   "), ("incorrect", "-   ")):
        if key in fb:
            out += _lines(marker, fb[key])

    if t in ("single_choice", "true_false"):
        for i, c in enumerate(choices):
            out += _lines(f"{'*' if c['correct'] else ''}{chr(97 + i)}) ".ljust(4), c["text"])
            if "feedback" in c:
                out += _lines("...  ", c["feedback"])
    elif t == "multiple_choice":
        for c in choices:
            out += _lines("[*] " if c["correct"] else "[ ] ", c["text"])
            if "feedback" in c:
                out += _lines("...  ", c["feedback"])
    elif t == "short_answer":
        for a in q["answers"]:
            out += _lines("*   ", a)
    elif t == "numerical":
        tol = q.get("tolerance", 0)
        exact = float(q["answer"]).is_integer() and not tol
        out.append(f"=   {_num(q['answer'])}" + ("" if exact else f" +- {_num(tol)}"))
    elif t == "essay":
        out.append("____")
    return out


# ---------------------------------------------------------------- reader

MARKERS = [
    ("question", re.compile(r"^(\d+)\.\s+(.*)$")),
    ("choice", re.compile(r"^(\*?)([A-Za-z])\)\s+(.*)$")),
    ("multi", re.compile(r"^\[(\*| )?\]\s+(.*)$")),
    ("short", re.compile(r"^\*\s+(.*)$")),
    ("numeric", re.compile(r"^=\s+(.*)$")),
    ("feedback", re.compile(r"^(\.\.\.|\+|-)\s+(.*)$")),
    ("essay", re.compile(r"^_{3,}\s*$")),
    ("upload", re.compile(r"^\^{3,}\s*$")),
]


def read_markdown(text, title="Imported from Markdown"):
    bank = {"schema_version": "0.1", "title": title}
    questions, pending, q, target = [], {}, None, None
    in_comment, blanks, indent = False, 0, None

    def finish():
        nonlocal q
        if q is not None:
            questions.append(_finish(q, len(questions) + 1))
        q = None

    for lineno, line in enumerate(text.split("\n"), 1):
        s = line.strip()
        if in_comment:
            in_comment = s != "END_COMMENT"
            continue
        if s == "COMMENT":
            in_comment = True
            continue
        if s.startswith(BANK_META):
            bank.update(json.loads(s[len(BANK_META):]))
            continue
        if s.startswith(META):
            finish()
            pending = {"meta": json.loads(s[len(META):])}
            continue
        if not s:
            blanks += 1
            continue
        if s.startswith("%") and not line[0].isspace():
            continue
        if line[0].isspace():  # continuation of the previous text
            if target is None:
                raise MarkdownError(f"line {lineno}: indented text outside a question")
            if indent is None:
                indent = len(line) - len(line.lstrip())
            # keep blank lines and any indentation beyond the text's own (lists, code)
            extra = max(0, len(line) - len(line.lstrip()) - indent)
            target[0][target[1]] += "\n" * (blanks + 1) + " " * extra + line.lstrip()
            blanks = 0
            continue
        blanks, indent = 0, None
        if s.lower().startswith("quiz title:"):
            bank["title"] = s.split(":", 1)[1].strip()
            continue
        if s in ("GROUP", "END_GROUP") or s.startswith("pick:"):
            raise MarkdownError(f"line {lineno}: question groups are not supported")
        if re.match(r"text( title)?\s*:", s, re.I):
            raise MarkdownError(f"line {lineno}: texts between the questions are not supported; put it into the question it belongs to")
        if q is None and HEADER_KEYS.match(s):
            continue
        if s.lower().startswith("title:"):
            finish()
            pending.setdefault("title", s.split(":", 1)[1].strip())
            continue
        if s.lower().startswith("points:"):
            finish()
            pending["points"] = float(s.split(":", 1)[1])
            continue

        # match the line with its trailing spaces: two of them are a Markdown line break
        raw = line.lstrip()
        kind, m = next(((k, rx.match(raw)) for k, rx in MARKERS if rx.match(raw)), (None, None))
        if kind == "question":
            finish()
            q = {"pending": pending, "stem": [m.group(2)], "items": [], "fb": {}}
            pending, target = {}, (q["stem"], 0)
        elif q is None:
            raise MarkdownError(f"line {lineno}: expected a numbered question, got {s!r}")
        elif kind == "feedback":
            key = {"...": "general", "+": "correct", "-": "incorrect"}[m.group(1)]
            last = q["items"][-1] if q["items"] else None
            if key == "general" and last and last[0] in ("choice", "multi"):
                last[2]["feedback"] = [m.group(2)]
                target = (last[2]["feedback"], 0)
            else:
                q["fb"][key] = [m.group(2)]
                target = (q["fb"][key], 0)
        elif kind in ("choice", "multi"):
            correct = m.group(1) == "*"
            item = {"text": [m.group(3) if kind == "choice" else m.group(2)], "correct": correct}
            q["items"].append((kind, None, item))
            target = (item["text"], 0)
        elif kind == "short":
            q["items"].append(("short", None, {"text": [m.group(1)]}))
            target = (q["items"][-1][2]["text"], 0)
        elif kind == "numeric":
            q["items"].append(("numeric", m.group(1).strip(), {}))
            target = None
        elif kind == "essay":
            q["items"].append(("essay", None, {}))
            target = None
        elif kind == "upload":
            raise MarkdownError(f"line {lineno}: file upload questions are not supported")
        else:
            raise MarkdownError(f"line {lineno}: cannot parse {s!r}")
    finish()

    seen = set()
    for x in questions:
        base, i = x["id"], 2
        while x["id"] in seen:
            x["id"] = f"{base}-{i}"
            i += 1
        seen.add(x["id"])
    bank["questions"] = questions
    return bank


def _finish(raw, number):
    pending = raw["pending"]
    for text in [raw["stem"], *raw["fb"].values(), *(v for _, _, it in raw["items"] for v in it.values() if isinstance(v, list))]:
        text[0] = text[0].rstrip()
    meta = dict(pending.get("meta", {}))
    name = meta.pop("title", None) or pending.get("title")
    qid = meta.pop("id", None) or re.sub(r"[^A-Za-z0-9_.-]+", "-", pending.get("title") or "").strip("-") or f"q{number}"
    q = {"id": qid, "type": None}
    if name and name != qid:
        q["title"] = name
    q["stem"] = raw["stem"][0]
    if "points" in pending:
        p = pending["points"]
        q["points"] = int(p) if p.is_integer() else p

    kinds = {k for k, _, _ in raw["items"]}
    if len(kinds) != 1:
        raise MarkdownError(f"question {number}: expected one kind of answer, got {sorted(kinds) or 'none'}")
    kind = kinds.pop()
    want_tf = meta.pop("type", None) == "true_false"
    ids = meta.pop("choice_ids", None)

    if kind in ("choice", "multi"):
        choices = []
        for i, (_, _, item) in enumerate(raw["items"]):
            c = {"id": ids[i] if ids else choice_id(i), "text": item["text"][0], "correct": item["correct"]}
            if "feedback" in item:
                c["feedback"] = item["feedback"][0]
            choices.append(c)
        if want_tf:
            q["type"] = "true_false"
            q["answer"] = next(c["text"] for c in choices if c["correct"]).lower() == "true"
        else:
            q["type"] = "single_choice" if kind == "choice" else "multiple_choice"
            q["choices"] = choices
    elif kind == "short":
        q["type"] = "short_answer"
        q["answers"] = [item["text"][0] for _, _, item in raw["items"]]
    elif kind == "numeric":
        q["type"] = "numerical"
        if len(raw["items"]) > 1:
            raise MarkdownError(f"question {number}: numerical questions with several accepted answers are not supported")
        q.update(_numeric(raw["items"][0][1], number))
    else:
        q["type"] = "essay"

    if raw["fb"]:
        q["feedback"] = {k: raw["fb"][k][0] for k in ("correct", "incorrect", "general") if k in raw["fb"]}
    q.update(meta)
    return q


def _value(s):
    v = float(s)
    return int(v) if re.fullmatch(r"[-+]?\d+", s) else v


def _numeric(spec, number):
    m = re.fullmatch(rf"\[\s*({NUMBER})\s*,\s*({NUMBER})\s*\]", spec)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return {"answer": exact((lo + hi) / 2), "tolerance": exact((hi - lo) / 2)}
    m = re.fullmatch(rf"({NUMBER})(?:\s*\+-\s*({NUMBER})(%?))?", spec)
    if not m:
        raise MarkdownError(f"question {number}: cannot parse numerical answer {spec!r}")
    out = {"answer": _value(m.group(1))}
    if m.group(2):
        tol = float(m.group(2)) * (abs(out["answer"]) / 100 if m.group(3) else 1)
        if tol:
            out["tolerance"] = _value(m.group(2)) if not m.group(3) else tol
    return out
