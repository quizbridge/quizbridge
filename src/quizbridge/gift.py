"""Moodle GIFT format reader and writer.

Fields GIFT cannot express (question id, points, tags, case sensitivity, ...)
are kept in a `// @quizbridge {...}` comment line, which Moodle ignores, so
quizbridge -> GIFT -> quizbridge round-trips without loss.
"""
import json
import re

SPECIAL = "~=#{}:"
META = "// @quizbridge "
BANK_META = "// @quizbridge-bank "
# Kept in the meta comment because GIFT has no syntax for them.
LOSSY = ["points", "tags", "metadata", "case_sensitive", "shuffle", "distractors", "grader_info"]


def _esc(text):
    out = text.replace("\\", "\\\\")
    for ch in SPECIAL:
        out = out.replace(ch, "\\" + ch)
    return out.replace("\n", "\\n")


def _unesc(text):
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            out.append("\n" if nxt == "n" else nxt)
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _split(text, sep):
    """Split on unescaped occurrences of sep."""
    parts, buf, i = [], [], 0
    while i < len(text):
        if text[i] == "\\":
            buf.append(text[i:i + 2])
            i += 2
        elif text.startswith(sep, i):
            parts.append("".join(buf))
            buf = []
            i += len(sep)
        else:
            buf.append(text[i])
            i += 1
    parts.append("".join(buf))
    return parts


def _find(text, ch, start=0):
    i = start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == ch:
            return i
        i += 1
    return -1


def _num(x):
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def _weight(x):
    return f"{round(x, 5):g}"


# ---------------------------------------------------------------- writer

def write_gift(bank):
    lines = [BANK_META + json.dumps({k: bank[k] for k in ("title", "language") if k in bank}, ensure_ascii=False), ""]
    for q in bank["questions"]:
        meta = {"id": q["id"], **{k: q[k] for k in LOSSY if k in q}}
        if "title" in q:
            meta["title"] = q["title"]
        fb = q.get("feedback", {})
        if q["type"] != "true_false" and ({"correct", "incorrect"} & fb.keys()):
            meta["feedback"] = {k: fb[k] for k in ("correct", "incorrect") if k in fb}
        ids = [c["id"] for c in q.get("choices", [])]
        if ids and ids != [chr(97 + i) for i in range(len(ids))]:
            meta["choice_ids"] = ids
        lines.append(META + json.dumps(meta, ensure_ascii=False))
        general = f" ####{_esc(fb['general'])}" if "general" in fb else ""
        lines.append(f"::{_esc(q.get('title', q['id']))}::[markdown]{_esc(q['stem'])} {{{_answers(q)}{general}}}")
        lines.append("")
    return "\n".join(lines)


def _answers(q):
    t = q["type"]
    if t in ("single_choice", "multiple_choice"):
        choices = q["choices"]
        k = sum(c["correct"] for c in choices)
        out = []
        for c in choices:
            if t == "single_choice":
                prefix = "=" if c["correct"] else "~"
            elif c["correct"]:
                prefix = f"~%{_weight(100 / k)}%"
            else:
                prefix = f"~%{_weight(-100 / (len(choices) - k))}%"
            fb = f"#{_esc(c['feedback'])}" if "feedback" in c else ""
            out.append(prefix + _esc(c["text"]) + fb)
        return " ".join(out)
    if t == "true_false":
        fb = q.get("feedback", {})
        tail = ""
        if "correct" in fb or "incorrect" in fb:
            # GIFT order: feedback for a wrong answer, then for a right answer.
            tail = f"#{_esc(fb.get('incorrect', ''))}#{_esc(fb.get('correct', ''))}"
        return ("TRUE" if q["answer"] else "FALSE") + tail
    if t == "short_answer":
        return " ".join("=" + _esc(a) for a in q["answers"])
    if t == "numerical":
        tol = q.get("tolerance", 0)
        return "#" + _num(q["answer"]) + (f":{_num(tol)}" if tol else "")
    if t == "matching":
        return " ".join(f"={_esc(p['prompt'])} -> {_esc(p['match'])}" for p in q["pairs"])
    return ""  # essay


# ---------------------------------------------------------------- reader

class GiftError(ValueError):
    pass


def read_gift(text, title="Imported from GIFT"):
    bank = {"schema_version": "0.1", "title": title}
    questions, meta, chunk = [], None, []

    def flush():
        nonlocal meta, chunk
        body = "\n".join(chunk).strip()
        if body:
            questions.append(_question(body, meta, len(questions) + 1))
        meta, chunk = None, []

    for line in text.splitlines():
        s = line.strip()
        if s.startswith(BANK_META):
            bank.update(json.loads(s[len(BANK_META):]))
        elif s.startswith(META):
            flush()
            meta = json.loads(s[len(META):])
        elif s.startswith("//") or s.startswith("$CATEGORY:"):
            continue
        elif not s:
            flush()
        else:
            chunk.append(line)
    flush()

    seen = set()
    for q in questions:  # make generated ids unique
        base, n = q["id"], 2
        while q["id"] in seen:
            q["id"] = f"{base}-{n}"
            n += 1
        seen.add(q["id"])
    bank["questions"] = questions
    return bank


def _question(body, meta, number):
    meta = dict(meta or {})
    name = None
    if body.startswith("::"):
        end = body.find("::", 2)
        while end != -1 and body[end - 1] == "\\":
            end = body.find("::", end + 1)
        if end == -1:
            raise GiftError(f"question {number}: unterminated ::title::")
        name, body = _unesc(body[2:end]).strip(), body[end + 2:].strip()

    open_ = _find(body, "{")
    close = _find(body, "}", open_ + 1) if open_ != -1 else -1
    if open_ == -1 or close == -1:
        raise GiftError(f"question {number}: missing {{answer}} block")
    if body[close + 1:].strip():
        raise GiftError(f"question {number}: text after the answer block (missing-word format) is not supported")
    stem = re.sub(r"^\[(html|moodle|plain|markdown)\]", "", body[:open_].strip())

    qid = meta.pop("id", None) or re.sub(r"[^A-Za-z0-9_.-]+", "-", name or "").strip("-") or f"q{number}"
    q = {"id": qid}
    title = meta.pop("title", None)
    if title is None and name and name != qid:
        title = name
    q["type"] = None
    if title:
        q["title"] = title
    q["stem"] = _unesc(stem).strip()

    block, *general = _split(body[open_ + 1:close], "####")
    feedback = {}
    if general:
        feedback["general"] = _unesc(general[0]).strip()
    feedback.update(meta.pop("feedback", {}))
    choice_ids = meta.pop("choice_ids", None)
    _parse_answers(q, block.strip(), feedback, number)
    if choice_ids:
        for c, cid in zip(q["choices"], choice_ids):
            c["id"] = cid
    if feedback:
        q["feedback"] = {k: feedback[k] for k in ("correct", "incorrect", "general") if k in feedback}
    q.update(meta)
    return q


def _tokens(block):
    """Split an answer block into (marker, text) pairs on unescaped = and ~."""
    out, i, start, marker = [], 0, None, None
    while i < len(block):
        if block[i] == "\\":
            i += 2
            continue
        if block[i] in "=~":
            if marker is not None:
                out.append((marker, block[start:i].strip()))
            marker, start = block[i], i + 1
        i += 1
    if marker is not None:
        out.append((marker, block[start:].strip()))
    return out


def _parse_answers(q, block, feedback, number):
    if not block:
        q["type"] = "essay"
        return

    tf = re.fullmatch(r"(T|F|TRUE|FALSE)((?:#.*)?)", block, re.S)
    if tf:
        q["type"] = "true_false"
        q["answer"] = tf.group(1) in ("T", "TRUE")
        fbs = _split(tf.group(2), "#")[1:]
        if len(fbs) > 0 and fbs[0].strip():
            feedback["incorrect"] = _unesc(fbs[0]).strip()
        if len(fbs) > 1 and fbs[1].strip():
            feedback["correct"] = _unesc(fbs[1]).strip()
        return

    if block.startswith("#"):
        m = re.fullmatch(r"#=?\s*(-?[\d.]+)\s*(?::\s*([\d.]+))?", block)
        if not m:
            raise GiftError(f"question {number}: unsupported numerical answer {block!r}")
        q["type"] = "numerical"
        q["answer"] = float(m.group(1)) if "." in m.group(1) else int(m.group(1))
        if m.group(2) and float(m.group(2)):
            q["tolerance"] = float(m.group(2)) if "." in m.group(2) else int(m.group(2))
        return

    tokens = _tokens(block)
    if not tokens:
        raise GiftError(f"question {number}: cannot parse answers {block!r}")

    if all(m == "=" and len(_split(t, "->")) == 2 for m, t in tokens):
        q["type"] = "matching"
        q["pairs"] = [{"prompt": _unesc(a).strip(), "match": _unesc(b).strip()}
                      for a, b in (_split(t, "->") for _, t in tokens)]
        return

    choices, weights = [], []
    for i, (marker, text) in enumerate(tokens):
        w = re.match(r"%(-?[\d.]+)%", text)
        weight = float(w.group(1)) if w else (100.0 if marker == "=" else 0.0)
        if w:
            text = text[w.end():]
        answer, *fb = _split(text, "#")
        c = {"id": chr(97 + i) if i < 26 else f"c{i}", "text": _unesc(answer).strip(), "correct": weight > 0}
        if fb and fb[0].strip():
            c["feedback"] = _unesc(fb[0]).strip()
        choices.append(c)
        weights.append(weight)

    if all(m == "=" for m, _ in tokens):
        q["type"] = "short_answer"
        q["answers"] = [c["text"] for c in choices]
        return
    # One answer worth full marks -> single choice; partial credit -> multiple choice.
    positive = [w for w in weights if w > 0]
    q["type"] = "single_choice" if positive == [100.0] else "multiple_choice"
    q["choices"] = choices
