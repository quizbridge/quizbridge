"""Canvas QTI 1.2 assessment writer.

The XML structure (question types, metadata fields, response processing and
feedback identifiers) follows what text2qti (BSD-3, Geoffrey M. Poore)
generates for Canvas Classic Quizzes. Question text is Markdown rendered to HTML.

Not written (no Canvas equivalent here): tags, metadata, grader_info,
case_sensitive (Canvas short answers ignore case), shuffle, matching questions.
"""
import xml.etree.ElementTree as ET

import markdown as md

NS = "http://www.imsglobal.org/xsd/ims_qtiasiv1p2"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
TYPES = {
    "single_choice": "multiple_choice_question", "true_false": "true_false_question",
    "multiple_choice": "multiple_answers_question", "short_answer": "short_answer_question",
    "numerical": "numerical_question", "essay": "essay_question",
}


class CanvasQTIError(ValueError):
    pass


def _html(text):
    return md.markdown(text)


def _sub(parent, tag, text=None, **attrs):
    el = ET.SubElement(parent, tag, attrs)
    if text is not None:
        el.text = text
    return el


def _material(parent, text):
    _sub(_sub(parent, "material"), "mattext", _html(text), texttype="text/html")


def _meta_fields(parent, fields):
    qm = _sub(parent, "qtimetadata")
    for label, entry in fields:
        f = _sub(qm, "qtimetadatafield")
        _sub(f, "fieldlabel", label)
        _sub(f, "fieldentry", entry)


def _num(x):
    x = round(float(x), 10)  # 9.81 - 0.05 -> 9.76, not 9.760000000000002
    return str(int(x)) if x.is_integer() else repr(x)


def _choices(q):
    if q["type"] == "true_false":
        return [{"id": "true", "text": "True", "correct": q["answer"]},
                {"id": "false", "text": "False", "correct": not q["answer"]}]
    return q.get("choices", [])


def write_canvas_qti(bank, ident="quizbridge_assessment"):
    root = ET.Element("questestinterop", {
        "xmlns": NS, "xmlns:xsi": XSI,
        "xsi:schemaLocation": f"{NS} http://www.imsglobal.org/xsd/ims_qtiasiv1p2p1.xsd",
    })
    assessment = _sub(root, "assessment", ident=ident, title=bank["title"])
    _meta_fields(assessment, [("cc_maxattempts", "1")])
    section = _sub(assessment, "section", ident="root_section")
    for q in bank["questions"]:
        _item(section, q)
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def _item(section, q):
    t = q["type"]
    if t not in TYPES:
        raise CanvasQTIError(f"question {q['id']!r}: {t} questions are not supported in Canvas QTI yet")
    qid = f"qb_{q['id']}"
    choices = _choices(q)
    cid = {c["id"]: f"{qid}_{c['id']}" for c in choices}
    item = _sub(section, "item", ident=qid, title=q.get("title", q["id"]))

    if t in ("single_choice", "true_false", "multiple_choice"):
        answer_ids = ",".join(cid.values())
    elif t == "short_answer":
        answer_ids = ",".join(f"{qid}_a{i}" for i in range(len(q["answers"])))
    elif t == "numerical":
        answer_ids = f"{qid}_num"
    else:
        answer_ids = ""
    _meta_fields(_sub(item, "itemmetadata"), [
        ("question_type", TYPES[t]),
        ("points_possible", _num(q.get("points", 1))),
        ("original_answer_ids", answer_ids),
        ("assessment_question_identifierref", f"{qid}_ref"),
    ])

    pres = _sub(item, "presentation")
    _material(pres, q["stem"])
    if choices:
        lid = _sub(pres, "response_lid", ident="response1",
                   rcardinality="Multiple" if t == "multiple_choice" else "Single")
        render = _sub(lid, "render_choice")
        for c in choices:
            _material(_sub(render, "response_label", ident=cid[c["id"]]), c["text"])
    else:
        rs = _sub(pres, "response_str", ident="response1", rcardinality="Single")
        fib = _sub(rs, "render_fib", **({"fibtype": "Decimal"} if t == "numerical" else {}))
        _sub(fib, "response_label", ident="answer1", **({} if t == "numerical" else {"rshuffle": "No"}))

    fb = q.get("feedback", {})
    proc = _sub(item, "resprocessing")
    _sub(_sub(proc, "outcomes"), "decvar", maxvalue="100", minvalue="0", varname="SCORE", vartype="Decimal")

    def condition(cont):
        rc = _sub(proc, "respcondition", **{"continue": cont})
        return rc, _sub(rc, "conditionvar")

    def show(rc, ref):
        _sub(rc, "displayfeedback", feedbacktype="Response", linkrefid=ref)

    if t == "essay":
        _sub(condition("No")[1], "other")
    if "general" in fb:
        rc, cv = condition("Yes")
        _sub(cv, "other")
        show(rc, "general_fb")
    for c in choices:
        if "feedback" in c:
            rc, cv = condition("Yes")
            _sub(cv, "varequal", cid[c["id"]], respident="response1")
            show(rc, f"{cid[c['id']]}_fb")

    if t != "essay":
        rc, cv = condition("No")
        if t in ("single_choice", "true_false"):
            right = next(c for c in choices if c["correct"])
            _sub(cv, "varequal", cid[right["id"]], respident="response1")
        elif t == "multiple_choice":
            both = _sub(cv, "and")
            for c in choices:
                parent = both if c["correct"] else _sub(both, "not")
                _sub(parent, "varequal", cid[c["id"]], respident="response1")
        elif t == "short_answer":
            for a in q["answers"]:
                _sub(cv, "varequal", a, respident="response1")
        elif t == "numerical":
            tol = q.get("tolerance", 0)
            lo, hi = _num(q["answer"] - tol), _num(q["answer"] + tol)
            either = _sub(cv, "or")
            _sub(either, "varequal", _num(q["answer"]), respident="response1")
            rng = _sub(either, "and")
            _sub(rng, "vargte", lo, respident="response1")
            _sub(rng, "varlte", hi, respident="response1")
        _sub(rc, "setvar", "100", action="Set", varname="SCORE")
        if "correct" in fb:
            show(rc, "correct_fb")
        if "incorrect" in fb:
            rc, cv = condition("Yes")
            _sub(cv, "other")
            show(rc, "general_incorrect_fb")

    for key, ident in (("general", "general_fb"), ("correct", "correct_fb"), ("incorrect", "general_incorrect_fb")):
        if key in fb and (t != "essay" or key == "general"):
            _feedback(item, ident, fb[key])
    for c in choices:
        if "feedback" in c:
            _feedback(item, f"{cid[c['id']]}_fb", c["feedback"])


def _feedback(item, ident, text):
    _material(_sub(_sub(item, "itemfeedback", ident=ident), "flow_mat"), text)
