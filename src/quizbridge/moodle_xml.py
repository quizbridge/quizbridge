"""Moodle XML question format reader and writer.

Moodle XML has native places for most quizbridge fields (idnumber, defaultgrade,
tags, usecase, graderinfo, ...). The rest (free metadata, non-default choice
ids, bank title/language) go in `<!-- quizbridge {...} -->` comments, which
Moodle ignores.
"""
import json
import re
import xml.etree.ElementTree as ET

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
        quiz.append(_write_question(q))
    ET.indent(quiz)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(quiz, encoding="unicode") + "\n"


def _write_question(q):
    t = q["type"]
    el = ET.Element("question", {"type": TYPES[t]})
    meta = {}
    if "metadata" in q:
        meta["metadata"] = q["metadata"]
    ids = [c["id"] for c in q.get("choices", [])]
    if ids and ids != [chr(97 + i) for i in range(len(ids))]:
        meta["choice_ids"] = ids
    if meta:
        el.append(_comment(meta))

    _text(el, "name", q.get("title", q["id"]), fmt=False)
    _text(el, "questiontext", q["stem"])
    fb = q.get("feedback", {})
    if "general" in fb:
        _text(el, "generalfeedback", fb["general"])
    if "points" in q:
        ET.SubElement(el, "defaultgrade").text = _num(q["points"])
    ET.SubElement(el, "idnumber").text = q["id"]

    if t in ("single_choice", "multiple_choice"):
        ET.SubElement(el, "single").text = "true" if t == "single_choice" else "false"
        if "shuffle" in q:
            ET.SubElement(el, "shuffleanswers").text = "true" if q["shuffle"] else "false"
        k = sum(c["correct"] for c in q["choices"])
        n = len(q["choices"])
        for c in q["choices"]:
            if t == "single_choice":
                frac = 100 if c["correct"] else 0
            else:
                frac = 100 / k if c["correct"] else -100 / (n - k)
            a = _text(el, "answer", c["text"])
            a.set("fraction", f"{round(frac, 5):g}")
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
        for ans in q["answers"]:
            _text(el, "answer", ans).set("fraction", "100")
    elif t == "numerical":
        a = ET.SubElement(el, "answer", {"fraction": "100"})
        ET.SubElement(a, "text").text = _num(q["answer"])
        if "tolerance" in q:
            ET.SubElement(a, "tolerance").text = _num(q["tolerance"])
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
    return el


# ---------------------------------------------------------------- reader

def _get(el, path):
    found = el.find(path)
    return None if found is None else (found.text or "")


def _meta(el):
    for node in el:
        if node.tag is ET.Comment and node.text.strip().startswith(META):
            return json.loads(node.text.strip()[len(META):])
    return {}


def read_moodle_xml(text, title="Imported from Moodle XML"):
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
        q = _read_question(el, n)
        base, i = q["id"], 2
        while q["id"] in seen:
            q["id"] = f"{base}-{i}"
            i += 1
        seen.add(q["id"])
        questions.append(q)
    bank["questions"] = questions
    return bank


def _read_question(el, n):
    mtype = el.get("type")
    meta = _meta(el)
    name = (_get(el, "name/text") or "").strip()
    qid = (_get(el, "idnumber") or "").strip() or re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-") or f"q{n}"
    q = {"id": qid, "type": None}
    if name and name != qid:
        q["title"] = name
    q["stem"] = (_get(el, "questiontext/text") or "").strip()
    points = _get(el, "defaultgrade")
    if points is not None and float(points) != 1:
        q["points"] = _parse_num(points)
    fb = {}
    general = _get(el, "generalfeedback/text")
    if general and general.strip():
        fb["general"] = general.strip()
    for key, tag in (("correct", "correctfeedback"), ("incorrect", "incorrectfeedback")):
        v = _get(el, f"{tag}/text")
        if v and v.strip():
            fb[key] = v.strip()
    answers = el.findall("answer")

    if mtype == "multichoice":
        single = (_get(el, "single") or "true").strip().lower() in ("true", "1")
        q["type"] = "single_choice" if single else "multiple_choice"
        shuffle = _get(el, "shuffleanswers")
        if shuffle is not None:
            q["shuffle"] = shuffle.strip().lower() in ("true", "1")
        ids = meta.get("choice_ids")
        q["choices"] = []
        for i, a in enumerate(answers):
            c = {"id": ids[i] if ids else chr(97 + i), "text": (_get(a, "text") or "").strip(),
                 "correct": float(a.get("fraction", "0")) > 0}
            f = _get(a, "feedback/text")
            if f and f.strip():
                c["feedback"] = f.strip()
            q["choices"].append(c)
    elif mtype == "truefalse":
        q["type"] = "true_false"
        for a in answers:
            value = (_get(a, "text") or "").strip().lower() == "true"
            right = float(a.get("fraction", "0")) > 0
            if right:
                q["answer"] = value
            f = _get(a, "feedback/text")
            if f and f.strip():
                fb["correct" if right else "incorrect"] = f.strip()
    elif mtype == "shortanswer":
        q["type"] = "short_answer"
        q["answers"] = [(_get(a, "text") or "").strip() for a in answers if float(a.get("fraction", "0")) > 0]
        usecase = _get(el, "usecase")
        if usecase is not None and usecase.strip() == "1":
            q["case_sensitive"] = True
    elif mtype == "numerical":
        q["type"] = "numerical"
        right = [a for a in answers if float(a.get("fraction", "0")) >= 100]
        if not right:
            raise MoodleXMLError(f"question {n}: numerical question without a full-credit answer")
        q["answer"] = _parse_num(_get(right[0], "text"))
        tol = _get(right[0], "tolerance")
        if tol is not None and float(tol):
            q["tolerance"] = _parse_num(tol)
    elif mtype == "matching":
        q["type"] = "matching"
        q["pairs"], distractors = [], []
        for s in el.findall("subquestion"):
            prompt = (_get(s, "text") or "").strip()
            match = (_get(s, "answer/text") or "").strip()
            if prompt:
                q["pairs"].append({"prompt": prompt, "match": match})
            else:
                distractors.append(match)
        if distractors:
            q["distractors"] = distractors
    elif mtype == "essay":
        q["type"] = "essay"
        info = _get(el, "graderinfo/text")
        if info and info.strip():
            q["grader_info"] = info.strip()
    else:
        raise MoodleXMLError(f"question {n}: unsupported Moodle question type {mtype!r}")

    if fb:
        q["feedback"] = {k: fb[k] for k in ("correct", "incorrect", "general") if k in fb}
    tags = [t.text.strip() for t in el.findall("tags/tag/text") if t.text and t.text.strip()]
    if tags:
        q["tags"] = tags
    if "metadata" in meta:
        q["metadata"] = meta["metadata"]
    return q
