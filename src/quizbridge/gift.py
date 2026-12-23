"""Moodle GIFT format reader and writer.

Question types, weights, escapes and text formats are read the way Moodle's own
importer (question/format/gift/format.php) reads them. Fields GIFT cannot express
(points, case sensitivity, ...) are kept in a `// @quizbridge {...}` comment line,
which Moodle ignores, so quizbridge -> GIFT -> quizbridge round-trips without loss.
Ids and tags are also written as `// [id:...] [tag:...]`, which Moodle imports.
"""
import json
import re

from quizbridge.markup import from_moodle

SPECIAL = "~=#{}:"
META = "// @quizbridge "
BANK_META = "// @quizbridge-bank "
# Kept in the meta comment because GIFT has no syntax for them.
LOSSY = ["points", "tags", "metadata", "case_sensitive", "shuffle", "grader_info"]
FORMAT = re.compile(r"^\[(html|moodle|plain|markdown)\]")
FORMATS = {"html": "html", "moodle": "moodle_auto_format", "plain": "plain_text", "markdown": "markdown"}
ID_LIMIT = 100  # the size of Moodle's database column for id numbers; a longer one stops the whole import
WEIGHT = re.compile(r"%(-?\d{1,3}(?:\.\d*)?)%")
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


class GiftError(ValueError):
    pass


def _esc(text):
    out = text.replace("\\", "\\\\")
    for ch in SPECIAL:
        out = out.replace(ch, "\\" + ch)
    return out.replace("\n", "\\n")


def _esc_formatted(text):
    """Escape text where Moodle looks for a leading [format] marker."""
    return ("[markdown]" if FORMAT.match(text) else "") + _esc(text)


def _unesc(text):
    """Undo escapes; like Moodle, a backslash before any other character (\\frac) is kept."""
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text) and text[i + 1] in SPECIAL + "\\n":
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


def _marked(raw, kind):
    """(text without its [format] marker, format); without a marker it has the format given."""
    m = FORMAT.match(raw.strip())
    return (raw.strip()[m.end():], FORMATS[m[1]]) if m else (raw.strip(), kind)


def _words(raw):
    """Unescape a text that is compared with what students type; a [format] marker says nothing there."""
    return _unesc(_marked(raw, "")[0]).strip()


def _text(raw, kind):
    """Unescape a text and turn it into Markdown."""
    text, kind = _marked(raw, kind)
    return from_moodle(_unesc(text), kind)


def _find(text, sep, start=0):
    i = start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text.startswith(sep, i):
            return i
        i += 1
    return -1


def exact(x):
    """9.81 - 0.05 as 9.76, not 9.760000000000002; small numbers such as 1.6e-19 stay."""
    return float(f"{x:.12g}")


def _num(x):
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def choice_id(i):
    """Default id of the i-th choice: a..z, then c26, c27, ..."""
    return chr(97 + i) if i < 26 else f"c{i}"


def slug(text):
    """Text as a valid question id; may be empty."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", text).strip("-")


def _weight(x):
    return f"{round(x, 5):.8g}"


def partial_credit(q):
    """Weights in percent kept by the readers (by choice id, or by answer text for short answers)."""
    return q.get("metadata", {}).get("partial_credit", {})


def answer_notes(q):
    """Feedback for single answers of short-answer and numerical questions, which the readers keep in the metadata:
    by the text of an accepted answer, and a list of wrong answers that have some ("*" is any other answer)."""
    meta = q.get("metadata", {})
    return meta.get("answer_feedback", {}), meta.get("wrong_answers", [])


def keep_notes(q, answers):
    """Metadata for (answer, weight in percent, tolerance, feedback) tuples, as answer_notes() returns it."""
    right, wrong = {}, []
    for text, weight, tolerance, feedback in answers:
        if feedback and weight > 0:
            right.setdefault(text, feedback)
        elif feedback:
            wrong.append({"answer": text, **({"tolerance": tolerance} if tolerance else {}), "feedback": feedback})
    found = {**({"answer_feedback": right} if right else {}), **({"wrong_answers": wrong} if wrong else {})}
    if found:
        q["metadata"] = {**q.get("metadata", {}), **found}


def even_weights(q):
    """Right choices share 100%, wrong ones share -100% (one answer only: 100 and 0)."""
    choices = q["choices"]
    if q["type"] == "single_choice":
        return [100 if c["correct"] else 0 for c in choices]
    k = sum(c["correct"] for c in choices)
    return [100 / k if c["correct"] else -100 / (len(choices) - k) for c in choices]


def choice_weights(q):
    """What each choice is worth in percent: the kept weights where they fit the key, else even ones."""
    kept, even = partial_credit(q), even_weights(q)
    if q["type"] == "single_choice":
        return [100 if c["correct"] else kept.get(c["id"], 0) for c in q["choices"]]
    if all(c["id"] in kept and (kept[c["id"]] > 0) == c["correct"] for c in q["choices"]):
        return [kept[c["id"]] for c in q["choices"]]
    return even


def uneven_weights(q, weights):
    """Weights a reader must keep, by choice id; empty when the even ones say the same."""
    ids = [c["id"] for c in q["choices"]]
    if q["type"] == "single_choice":
        return {i: w for i, w in zip(ids, weights) if w not in (0, 100)}  # also minus points for a wrong choice
    if not any(c["correct"] for c in q["choices"]) or all(abs(a - b) < 0.01 for a, b in zip(weights, even_weights(q))):
        return {}
    return dict(zip(ids, weights))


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
        if ids != [choice_id(i) for i in range(len(ids))]:
            meta["choice_ids"] = ids
        lines.append(META + json.dumps(meta, ensure_ascii=False))
        lines.append(" ".join(["//"] + [f"[id:{q['id']}]"] * (len(q["id"]) <= ID_LIMIT) + ["[tag:" + tag.replace("]", "\\]") + "]" for tag in q.get("tags", [])]))
        general = f" ####{_esc_formatted(fb['general'])}" if "general" in fb else ""
        lines.append(f"::{_esc(q.get('title', q['id']))}::[markdown]{_esc(q['stem'])} {{{_answers(q)}{general}}}")
        lines.append("")
    return "\n".join(lines)


def _answers(q):
    t = q["type"]
    if t in ("single_choice", "multiple_choice"):
        out = []
        for c, w in zip(q["choices"], choice_weights(q)):
            if t == "single_choice" and c["correct"]:
                prefix = "="
            elif t == "single_choice" and not w and not WEIGHT.match(c["text"]):
                prefix = "~"  # a wrong choice that itself starts with %50% needs an explicit weight in front
            else:
                prefix = f"~%{_weight(w)}%"
            fb = f"#{_esc_formatted(c['feedback'])}" if "feedback" in c else ""
            out.append(prefix + _esc_formatted(c["text"]) + fb)
        return " ".join(out)
    if t == "true_false":
        fb = q.get("feedback", {})
        tail = ""
        if "correct" in fb or "incorrect" in fb:
            # GIFT order: feedback for a wrong answer, then for a right answer.
            tail = f"#{_esc_formatted(fb.get('incorrect', ''))}#{_esc_formatted(fb.get('correct', ''))}"
        return ("TRUE" if q["answer"] else "FALSE") + tail
    if t == "short_answer":
        partial = partial_credit(q)
        if any("->" in a for a in [*q["answers"], *partial]):
            raise GiftError(f"question {q['id']!r}: GIFT reads short answers containing '->' as matching pairs")
        notes, wrong = answer_notes(q)
        rows = [("%100%" if WEIGHT.match(a) else "", a, notes.get(a)) for a in q["answers"]]
        rows += [(f"%{_weight(w)}%", a, notes.get(a)) for a, w in partial.items()]
        rows += [("%0%", w["answer"], w["feedback"]) for w in wrong]
        return " ".join(f"={weight}{_esc_formatted(a)}" + (f"#{_esc_formatted(fb)}" if fb else "") for weight, a, fb in rows)
    if t == "numerical":
        tol = q.get("tolerance", 0)
        # Moodle takes a bare 0 for "no answer"
        right = _num(q["answer"]) + (f":{_num(tol)}" if tol or not q["answer"] else "")
        notes, wrong = answer_notes(q)
        if not notes and not wrong:
            return "#" + right
        note = notes.get(_num(q["answer"]))
        out = "#=" + right + (f"#{_esc_formatted(note)}" if note else "")
        for w in wrong:
            if re.fullmatch(NUMBER, w["answer"]):  # Moodle refuses the file for anything else
                out += f" =%0%{w['answer']}:{_num(w.get('tolerance', 0))}#{_esc_formatted(w['feedback'])}"
        other = next((w["feedback"] for w in wrong if w["answer"] == "*"), None)
        return out + (f" ~#{_esc_formatted(other)}" if other else "")
    if t == "matching":
        # the first "->" separates the two sides, so one inside a prompt is written as an HTML entity;
        # a pair without a prompt is Moodle's way to add an extra wrong answer
        pairs = [(_esc_formatted(p["prompt"]).replace("->", "-&gt;"), p["match"]) for p in q["pairs"]]
        return " ".join(f"={a} -> {_esc(b)}" for a, b in pairs + [("", d) for d in q.get("distractors", [])])
    return ""  # essay


# ---------------------------------------------------------------- reader

def read_gift(text, title="Imported from GIFT", skipped=None):
    """Read GIFT text into a bank.

    An unsupported question raises GiftError, unless a list is given as `skipped`:
    then its message is appended there and the rest is still read.
    """
    bank = {"schema_version": "0.1", "title": title}
    questions, meta, chunk, comments, number = [], None, [], [], 0

    def flush():
        nonlocal meta, chunk, comments, number
        body = "\n".join(chunk).strip()
        if body:
            number += 1
            try:
                questions.append(_question(body, {**_moodle_comment(" ".join(comments)), **(meta or {})}, number))
            except GiftError as e:
                if skipped is None:
                    raise
                skipped.append(str(e))
        meta, chunk, comments = None, [], []

    for line in text.split("\n"):
        s = line.strip()
        if s.startswith(BANK_META):
            bank.update(json.loads(s[len(BANK_META):]))
        elif s.startswith(META):
            flush()
            meta = json.loads(s[len(META):])
        elif s.startswith("//"):
            comments.append(s)
        elif s.startswith("$CATEGORY:"):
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


def _moodle_comment(comment):
    """Id number and tags that Moodle keeps in comments: // [id:q1] [tag:algebra]"""
    out = {}
    ids = re.findall(r"\[id:((?:\\\]|[^\]])+)\]", comment)
    if ids:
        out["id"] = slug(ids[0].replace("\\]", "]"))
    tags = [t.replace("\\]", "]").strip() for t in re.findall(r"\[tag:((?:\\\]|[^\]])+)\]", comment)]
    if any(tags):
        out["tags"] = list(dict.fromkeys(t for t in tags if t))
    return out


def _question(body, meta, number):
    name = None
    if body.startswith("::"):
        end = _find(body, "::", 2)
        if end == -1:
            raise GiftError(f"question {number}: unterminated ::title::")
        name, body = _unesc(body[2:end]).strip(), body[end + 2:].strip()

    open_ = _find(body, "{")
    close = _find(body, "}", open_ + 1) if open_ != -1 else -1
    if open_ == -1 or close == -1:
        raise GiftError(f"question {number}: missing {{answer}} block (a Moodle description is not a question)")
    after = body[close + 1:]
    stem = body[:open_] + ("_____" + after if after else "")  # missing-word format, as Moodle does it

    qid = meta.pop("id", None) or slug(name or "") or f"q{number}"
    q = {"id": qid}
    title = meta.pop("title", None)
    if title is None and name and name != qid:
        title = name
    q["type"] = None
    if title:
        q["title"] = title
    kind = _marked(stem, FORMATS["moodle"])[1]  # answers and feedback have it too, unless they say otherwise
    q["stem"] = _text(stem, kind) or name or ""  # some files have the whole question between the :: marks

    *block, general = _split(body[open_ + 1:close], "####")
    if not block:
        block, general = [general], ""
    block = "####".join(block)
    feedback = {}
    if general.strip():
        feedback["general"] = _text(general, kind)
    feedback.update(meta.pop("feedback", {}))
    choice_ids = meta.pop("choice_ids", None)
    _parse_answers(q, block.strip(), feedback, number, kind)
    if choice_ids:
        for c, cid in zip(q["choices"], choice_ids):
            c["id"] = cid
    if feedback:
        q["feedback"] = {k: feedback[k] for k in ("correct", "incorrect", "general") if k in feedback}
    q.update(meta)
    return q


def _tokens(block):
    """Split an answer block into (marker, text) pairs on unescaped = and ~; text before the first has no marker."""
    out, i, start, marker = [], 0, 0, ""
    while i < len(block):
        if block[i] == "\\":
            i += 2
            continue
        if block[i] in "=~":
            out.append((marker, block[start:i].strip()))
            marker, start = block[i], i + 1
        i += 1
    out.append((marker, block[start:].strip()))
    return out if out[0][1] else out[1:]


def _value(s):
    v = float(s)
    return int(v) if re.fullmatch(r"[-+]?\d+", s) else v


def _numerical(q, block, number, kind):
    block, *rest = _split(block, "~")
    accepted, notes = [], []
    for _, text in _tokens(block):
        weight = WEIGHT.match(text)
        if weight:
            text = text[weight.end():]
        spec, *note = _split(text, "#")
        spec = spec.strip()
        rng = re.fullmatch(rf"({NUMBER}?)\s*\.\.\s*({NUMBER})", spec)
        one = re.fullmatch(rf"({NUMBER})\s*(?::\s*({NUMBER}))?", spec)
        if rng:
            lo, hi = float(rng.group(1)), float(rng.group(2))
            answer, tol = exact((lo + hi) / 2), exact((hi - lo) / 2)
        elif one:
            answer, tol = _value(one.group(1)), _value(one.group(2) or "0")
        else:
            raise GiftError(f"question {number}: unsupported numerical answer {spec!r}")
        worth = float(weight.group(1)) if weight else 100.0
        notes.append((_num(answer), worth, tol, _text("#".join(note), kind)))
        if worth > 0:
            accepted.append((answer, tol, worth))
    if len(accepted) != 1 or accepted[0][2] != 100:
        raise GiftError(f"question {number}: numerical questions with several or partly correct answers are not supported")
    q["type"] = "numerical"
    q["answer"], tol, _ = accepted[0]
    if tol:
        q["tolerance"] = tol
    if rest:  # after "~": feedback for any other answer
        notes.append(("*", 0, 0, _text("#".join(_split("~".join(rest), "#")[1:]), kind)))
    keep_notes(q, notes)


def _parse_answers(q, block, feedback, number, kind):
    if not block:
        q["type"] = "essay"
        return

    tf = re.fullmatch(r"(T|F|TRUE|FALSE)\s*((?:#.*)?)", block, re.S)
    if tf:
        q["type"] = "true_false"
        q["answer"] = tf.group(1) in ("T", "TRUE")
        fbs = _split(tf.group(2), "#")[1:]
        if len(fbs) > 0 and fbs[0].strip():
            feedback["incorrect"] = _text(fbs[0], kind)
        if len(fbs) > 1 and fbs[1].strip():
            feedback["correct"] = _text(fbs[1], kind)
        return

    if block.startswith("#"):
        _numerical(q, block[1:], number, kind)
        return

    tokens = _tokens(block)
    is_choice = any(m == "~" for m, _ in tokens)

    if not is_choice and any("->" in t for _, t in tokens):
        if not all("->" in t for _, t in tokens):
            raise GiftError(f"question {number}: a matching pair has no '->'")
        q["type"] = "matching"
        pairs = [t.split("->", 1) for _, t in tokens]
        q["pairs"] = [{"prompt": _text(a, kind).replace("-&gt;", "->"), "match": _unesc(b).strip()} for a, b in pairs if a.strip()]
        extra = [_unesc(b).strip() for a, b in pairs if not a.strip()]
        if extra:
            q["distractors"] = extra
        return

    # As in Moodle: any "=" among "~" means one right answer; only weights means several.
    single = is_choice and any(m == "=" for m, _ in tokens)
    choices, weights = [], []
    for i, (marker, text) in enumerate(tokens):
        w = None if is_choice and marker == "=" else WEIGHT.match(text)
        weight = float(w.group(1)) if w else (0.0 if is_choice and marker != "=" else 100.0)
        if w:
            text = text[w.end():]
        answer, *fb = _split(text, "#")
        c = {"id": choice_id(i), "text": _text(answer, kind) if is_choice else _words(answer),
             "correct": weight > 0 if is_choice and not single else weight == 100}
        if fb and "#".join(fb).strip():
            c["feedback"] = _text("#".join(fb), kind)
        choices.append(c)
        weights.append(weight)

    if is_choice:
        q["type"] = "single_choice" if single else "multiple_choice"
        q["choices"] = choices
        partial = uneven_weights(q, weights)
    else:
        q["type"] = "short_answer"
        q["answers"] = list(dict.fromkeys(c["text"] for c in choices if c["correct"]))
        partial = {c["text"]: w for c, w in zip(choices, weights) if 0 < w < 100}
    if partial:  # half-right answers are not right answers; keep their weight
        q["metadata"] = {"partial_credit": partial}
    if not is_choice:
        keep_notes(q, [(c["text"], w, 0, c.get("feedback")) for c, w in zip(choices, weights)])
