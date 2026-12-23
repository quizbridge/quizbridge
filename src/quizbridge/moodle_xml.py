"""Moodle XML question format reader and writer.

Moodle XML has native places for most quizbridge fields (idnumber, defaultgrade,
tags, usecase, graderinfo, ...). The rest (free metadata, non-default choice
ids, correct/incorrect feedback of types without it, bank title/language) go in `<!-- quizbridge {...} -->` comments, which
Moodle ignores.
"""
import json
import math
import re
import xml.etree.ElementTree as ET

from quizbridge.attachments import free_name, is_base64, rename, shown, with_safe_names
from quizbridge.gift import ID_LIMIT, answer_notes, choice_id, choice_weights, keep_notes, partial_credit, slug, uneven_weights
from quizbridge.markup import from_moodle
from quizbridge.text import xml_safe

META = "quizbridge "
TYPES = {
    "single_choice": "multichoice", "multiple_choice": "multichoice", "true_false": "truefalse",
    "short_answer": "shortanswer", "numerical": "numerical", "matching": "matching", "essay": "essay",
}


class MoodleXMLError(ValueError):
    pass


def _comment(data):
    # "--" is not allowed inside XML comments; \u002d decodes back to "-" in JSON.
    return ET.Comment(" " + META + json.dumps(data, ensure_ascii=False).replace("--", "-\\u002d") + " ")


def _num(x):
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def _parse_num(s):
    v = float(s)
    return int(v) if v.is_integer() else v


# ---------------------------------------------------------------- writer

def _text(parent, tag, value, fmt=True):
    el = ET.SubElement(parent, tag, {"format": "markdown"} if fmt else {})
    ET.SubElement(el, "text").text = value
    return el


def write_moodle_xml(bank):
    quiz = ET.Element("quiz")
    quiz.append(_comment({k: bank[k] for k in ("title", "language") if k in bank}))
    for q in bank["questions"]:
        quiz.append(_write_question(with_safe_names(q)))
    ET.indent(quiz)
    # Texts with < > & go in CDATA, as in Moodle's own exports: its reader drops line breaks next to
    # escaped characters. ElementTree cannot write CDATA, so put markers in and swap them afterwards.
    sections = []
    for el in quiz.iter("text"):
        if el.text and re.search("[<>&]", el.text):
            sections.append("<![CDATA[" + el.text.replace("]]>", "]]]]><![CDATA[>") + "]]>")
            el.text = f"\ue000{len(sections) - 1}\ue001"
    xml = re.sub("\ue000(\\d+)\ue001", lambda m: sections[int(m.group(1))], ET.tostring(quiz, encoding="unicode"))
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_safe(xml)}\n'


def _write_question(q):
    t = q["type"]
    el = ET.Element("question", {"type": TYPES[t]})
    meta = {}
    if "metadata" in q:
        meta["metadata"] = q["metadata"]
    ids = [c["id"] for c in q.get("choices", [])]
    if ids != [choice_id(i) for i in range(len(ids))]:
        meta["choice_ids"] = ids
    if t in ("short_answer", "numerical", "essay") and {"correct", "incorrect"} & q.get("feedback", {}).keys():
        meta["feedback"] = {k: v for k, v in q["feedback"].items() if k != "general"}
    if len(q["id"]) > ID_LIMIT:
        meta["id"] = q["id"]
    if meta:
        el.append(_comment(meta))

    _text(el, "name", q.get("title", q["id"]), fmt=False)
    _text(el, "questiontext", q["stem"])
    fb = q.get("feedback", {})
    if "general" in fb:
        _text(el, "generalfeedback", fb["general"])
    if "points" in q:
        ET.SubElement(el, "defaultgrade").text = _num(q["points"])
    if len(q["id"]) <= ID_LIMIT:
        ET.SubElement(el, "idnumber").text = q["id"]

    if t in ("single_choice", "multiple_choice"):
        ET.SubElement(el, "single").text = "true" if t == "single_choice" else "false"
        if "shuffle" in q:
            ET.SubElement(el, "shuffleanswers").text = "true" if q["shuffle"] else "false"
        for c, weight in zip(q["choices"], choice_weights(q)):
            a = _text(el, "answer", c["text"])
            a.set("fraction", f"{round(weight, 5):.8g}")
            if "feedback" in c:
                _text(a, "feedback", c["feedback"])
    elif t == "true_false":
        for value in (True, False):
            right = value == q["answer"]
            a = ET.SubElement(el, "answer", {"fraction": "100" if right else "0"})
            ET.SubElement(a, "text").text = "true" if value else "false"
            key = "correct" if right else "incorrect"
            if key in fb:
                _text(a, "feedback", fb[key])
    elif t == "short_answer":
        if "case_sensitive" in q:
            ET.SubElement(el, "usecase").text = "1" if q["case_sensitive"] else "0"
        notes, wrong = answer_notes(q)
        rows = [(ans, 100, notes.get(ans)) for ans in q["answers"]]
        rows += [(ans, weight, notes.get(ans)) for ans, weight in partial_credit(q).items()]
        rows += [(w["answer"], 0, w["feedback"]) for w in wrong]
        for ans, weight, note in rows:
            a = _text(el, "answer", ans)
            a.set("fraction", f"{round(weight, 5):.8g}")
            if note:
                _text(a, "feedback", note)
    elif t == "numerical":
        notes, wrong = answer_notes(q)
        rows = [(_num(q["answer"]), 100, q.get("tolerance"), notes.get(_num(q["answer"])))]
        rows += [(w["answer"], 0, w.get("tolerance"), w["feedback"]) for w in wrong]
        for ans, weight, tolerance, note in rows:
            a = ET.SubElement(el, "answer", {"fraction": str(weight)})
            ET.SubElement(a, "text").text = ans
            if tolerance is not None:
                ET.SubElement(a, "tolerance").text = _num(tolerance)
            if note:
                _text(a, "feedback", note)
    elif t == "matching":
        for p in q["pairs"]:
            s = _text(el, "subquestion", p["prompt"])
            ET.SubElement(ET.SubElement(s, "answer"), "text").text = p["match"]
        for d in q.get("distractors", []):
            s = _text(el, "subquestion", "")  # empty prompt = extra wrong answer in Moodle
            ET.SubElement(ET.SubElement(s, "answer"), "text").text = d
    elif t == "essay":
        if "grader_info" in q:
            _text(el, "graderinfo", q["grader_info"])

    if t in ("single_choice", "multiple_choice", "matching"):
        for key, tag in (("correct", "correctfeedback"), ("incorrect", "incorrectfeedback")):
            if key in fb:
                _text(el, tag, fb[key])
    if "tags" in q:
        tags = ET.SubElement(el, "tags")
        for tag in q["tags"]:
            ET.SubElement(ET.SubElement(tags, "tag"), "text").text = tag
    if "files" in q:
        _write_files(el, q["files"])
    return el


def _write_files(el, files):
    """Moodle looks for a file next to the text that shows it; files that no text shows go to the question text."""
    data = {f["name"]: f["data"] for f in files}
    places = [(holder, shown(_get(holder, "text"))) for holder in el.iter() if holder.find("text") is not None]
    unused = data.keys() - set().union(*(names for _, names in places))
    for holder, names in places:
        if holder.tag == "questiontext":
            names |= unused
        at = list(holder).index(holder.find("text")) + 1
        for name in sorted(names & data.keys(), reverse=True):
            folder, _, base = name.rpartition("/")
            f = ET.Element("file", {"name": base, "path": f"/{folder}/" if folder else "/", "encoding": "base64"})
            f.text = data[name]
            holder.insert(at, f)


# ---------------------------------------------------------------- reader

def _get(el, path):
    found = el.find(path)
    return None if found is None else (found.text or "")


def _shown(el, path, kind):
    """A formatted text as Markdown. Answers and feedback without a format have that of the question."""
    holder = el if path == "." else el.find(path)
    if holder is None:
        return ""
    return from_moodle(_get(holder, "text") or "", holder.get("format") or kind)


def _meta(el):
    for node in el:
        if node.tag is ET.Comment and node.text.strip().startswith(META):
            return json.loads(node.text.strip()[len(META):])
    return {}


def read_moodle_xml(text, title="Imported from Moodle XML", skipped=None):
    """Read a Moodle XML question export into a bank.

    An unsupported question raises MoodleXMLError, unless a list is given as `skipped`:
    then its message is appended there and the rest is still read.
    """
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    try:
        root = ET.fromstring(text, parser=parser)
    except ET.ParseError as e:
        raise MoodleXMLError(f"invalid XML: {e}") from None
    if root.tag != "quiz":
        raise MoodleXMLError("root element must be <quiz>")
    bank = {"schema_version": "0.1", "title": title, **_meta(root)}
    questions = []
    seen = set()
    for n, el in enumerate(root.findall("question"), 1):
        if el.get("type") == "category":
            continue
        try:
            q = _read_question(el, n)
        except ValueError as e:  # also of float(), for an empty grade or 1,5
            message = str(e) if isinstance(e, MoodleXMLError) else f"question {n}: a grade or weight is not a number ({e})"
            if skipped is None:
                raise MoodleXMLError(message) from None
            skipped.append(message)
            continue
        base, i = q["id"], 2
        while q["id"] in seen:
            q["id"] = f"{base}-{i}"
            i += 1
        seen.add(q["id"])
        questions.append(q)
    bank["questions"] = questions
    return bank


def _read_files(el):
    """All files of a question. Moodle keeps them per text, so two texts may use one name for different files."""
    files = {}
    for holder in el.iter():
        new = {}
        for f in holder.findall("file"):
            name = f"{f.get('path', '/')}/{f.get('name', '')}".strip("/")
            name = re.sub("/+", "/", name)
            data = "".join((f.text or "").split())
            if f.get("encoding") != "base64" or not name or not is_base64(data):
                continue
            if files.get(name, data) != data:
                new[name] = free_name(name, files)
            files[new.get(name, name)] = data
        if new and holder.find("text") is not None:
            holder.find("text").text = rename(_get(holder, "text"), new)
    return [{"name": name, "data": files[name]} for name in sorted(files)]


def _read_question(el, n):
    mtype = el.get("type")
    files = _read_files(el)
    meta = _meta(el)
    name = (_get(el, "name/text") or "").strip()
    # Moodle allows any characters in an id number ("T & F")
    qid = next((s for s in (meta.get("id"), slug(_get(el, "idnumber") or ""), slug(name)) if s), f"q{n}")
    q = {"id": qid, "type": None}
    if name and name != qid:
        q["title"] = name
    asked = el.find("questiontext")
    kind = (asked.get("format") if asked is not None else None) or "html"
    q["stem"] = _shown(el, "questiontext", kind)
    points = _get(el, "defaultgrade")
    if points is not None and float(points) != 1:
        q["points"] = _parse_num(points)
    fb = {}
    general = _shown(el, "generalfeedback", kind)
    if general:
        fb["general"] = general
    for key, tag in (("correct", "correctfeedback"), ("incorrect", "incorrectfeedback")):
        v = _shown(el, tag, kind)
        if v:
            fb[key] = v
    fb.update(meta.get("feedback", {}))
    answers = el.findall("answer")
    partial = {}  # half-right answers are not right answers; keep their weight

    if mtype == "multichoice":
        single = (_get(el, "single") or "true").strip().lower() in ("true", "1")
        q["type"] = "single_choice" if single else "multiple_choice"
        shuffle = _get(el, "shuffleanswers")
        if shuffle is not None:
            q["shuffle"] = shuffle.strip().lower() in ("true", "1")
        ids = meta.get("choice_ids")
        q["choices"] = []
        for i, a in enumerate(answers):
            fraction = float(a.get("fraction", "0"))
            c = {"id": ids[i] if ids else choice_id(i), "text": _shown(a, ".", kind),
                 "correct": fraction >= 100 if single else fraction > 0}
            f = _shown(a, "feedback", kind)
            if f:
                c["feedback"] = f
            q["choices"].append(c)
        partial = uneven_weights(q, [float(a.get("fraction", "0")) for a in answers])
    elif mtype == "truefalse":
        q["type"] = "true_false"
        for a in answers:
            value = (_get(a, "text") or "").strip().lower() == "true"
            right = float(a.get("fraction", "0")) > 0
            if right:
                q["answer"] = value
            f = _shown(a, "feedback", kind)
            if f:
                fb["correct" if right else "incorrect"] = f
    elif mtype == "shortanswer":
        q["type"] = "short_answer"
        q["answers"] = []
        for a in answers:
            text, fraction = (_get(a, "text") or "").strip(), float(a.get("fraction", "0"))
            if fraction >= 100:
                q["answers"].append(text)
            elif fraction > 0:
                partial[text] = fraction
        if not q["answers"]:
            raise MoodleXMLError(f"question {n}: short-answer question without a full-credit answer")
        q["answers"] = list(dict.fromkeys(q["answers"]))
        usecase = _get(el, "usecase")
        if usecase is not None and usecase.strip() == "1":
            q["case_sensitive"] = True
    elif mtype == "numerical":
        q["type"] = "numerical"
        right = [a for a in answers if float(a.get("fraction", "0")) > 0]
        if len(right) != 1 or float(right[0].get("fraction")) < 100:
            raise MoodleXMLError(f"question {n}: numerical questions need exactly one accepted answer, worth full credit")
        value = (_get(right[0], "text") or "").strip()
        try:
            q["answer"] = _parse_num(value)
        except (ValueError, OverflowError):
            q["answer"] = math.inf
        if not math.isfinite(q["answer"]):
            raise MoodleXMLError(f"question {n}: the numerical answer {value!r} is not a number")
        tol = _get(right[0], "tolerance")
        if tol is not None and float(tol):
            q["tolerance"] = _parse_num(tol)
    elif mtype == "matching":
        q["type"] = "matching"
        q["pairs"], distractors = [], []
        for s in el.findall("subquestion"):
            prompt = _shown(s, ".", kind)
            match = (_get(s, "answer/text") or "").strip()
            if prompt:
                q["pairs"].append({"prompt": prompt, "match": match})
            else:
                distractors.append(match)
        if distractors:
            q["distractors"] = distractors
    elif mtype == "essay":
        q["type"] = "essay"
        info = _shown(el, "graderinfo", kind)
        if info:
            q["grader_info"] = info
    else:
        raise MoodleXMLError(f"question {n}: unsupported Moodle question type {mtype!r}")

    if fb:
        q["feedback"] = {k: fb[k] for k in ("correct", "incorrect", "general") if k in fb}
    tags = [t.text.strip() for t in el.findall("tags/tag/text") if t.text and t.text.strip()]
    if tags:
        q["tags"] = tags
    if files:
        q["files"] = files
    if mtype in ("shortanswer", "numerical"):
        keep_notes(q, [_note(a, mtype, kind) for a in answers])
    if partial or "metadata" in meta:
        q["metadata"] = {**meta.get("metadata", {}), **q.get("metadata", {}), **({"partial_credit": partial} if partial else {})}
    return q


def _note(a, mtype, kind):
    text, tolerance = (_get(a, "text") or "").strip(), 0
    if mtype == "numerical" and text != "*":
        try:
            text, tolerance = _num(float(text)), _parse_num(_get(a, "tolerance") or 0)
        except (ValueError, OverflowError):
            pass  # a wrong answer that is no number stays as it is
    return text, float(a.get("fraction", "0")), tolerance, _shown(a, "feedback", kind)
