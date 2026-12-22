"""Canvas QTI 1.2 assessment writer.

The XML structure (question types, metadata fields, response processing and
feedback identifiers) follows what text2qti (BSD-3, Geoffrey M. Poore)
generates for Canvas Classic Quizzes. Question text is Markdown rendered to HTML.

write_canvas_package() wraps it in the .zip Canvas imports.

Not written (no Canvas equivalent here): tags, metadata, grader_info,
case_sensitive (Canvas short answers ignore case), shuffle.

Matching questions follow Canvas's own exporter (lib/cc/qti/qti_items.rb); text2qti has none.
"""
import base64
import datetime
import hashlib
import io
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import quote

import markdown as md

from quizbridge.attachments import free_name, map_texts, rename, with_safe_names
from quizbridge.review import plain
from quizbridge.text import xml_safe

NS = "http://www.imsglobal.org/xsd/ims_qtiasiv1p2"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
TYPES = {
    "single_choice": "multiple_choice_question", "true_false": "true_false_question",
    "multiple_choice": "multiple_answers_question", "short_answer": "short_answer_question",
    "numerical": "numerical_question", "essay": "essay_question", "matching": "matching_question",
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
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_safe(ET.tostring(root, encoding="unicode")) + "\n"


def _item(section, q):
    t = q["type"]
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
    elif t == "matching":
        answer_ids = ",".join(f"{qid}_p{i}" for i in range(len(q["pairs"])))
        texts = dict.fromkeys([p["match"] for p in q["pairs"]] + q.get("distractors", []))
        matches = {text: f"{qid}_m{i}" for i, text in enumerate(texts)}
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
    elif t == "matching":
        for i, p in enumerate(q["pairs"]):
            lid = _sub(pres, "response_lid", ident=f"response_{qid}_p{i}")
            _material(lid, p["prompt"])
            render = _sub(lid, "render_choice")
            for text, ident in matches.items():  # Canvas shows these in a drop-down: plain text only
                _sub(_sub(_sub(render, "response_label", ident=ident), "material"), "mattext", plain(text))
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

    if t == "matching":  # each pair is worth its share; Canvas shows no correct/incorrect feedback here
        share = f"{100 / len(q['pairs']):.2f}"
        for i, p in enumerate(q["pairs"]):
            rc = _sub(proc, "respcondition")
            _sub(_sub(rc, "conditionvar"), "varequal", matches[p["match"]], respident=f"response_{qid}_p{i}")
            _sub(rc, "setvar", share, varname="SCORE", action="Add")
    elif t != "essay":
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


# ---------------------------------------------------------------- .zip package
# Layout and Canvas metadata follow text2qti's qti.py, xml_imsmanifest.py and
# xml_assessment_meta.py.

CANVAS_NS = "http://canvas.instructure.com/xsd/cccv1p0"
CP_NS = "http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1"
IMSMD = "http://www.imsglobal.org/xsd/imsmd_v1p2"


def _xml(root):
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_safe(ET.tostring(root, encoding="unicode")) + "\n"


def _manifest(ids, date, pictures):
    root = ET.Element("manifest", {
        "identifier": ids["manifest"], "xmlns": CP_NS,
        "xmlns:lom": "http://ltsc.ieee.org/xsd/imsccv1p1/LOM/resource", "xmlns:imsmd": IMSMD, "xmlns:xsi": XSI,
        "xsi:schemaLocation": f"{CP_NS} http://www.imsglobal.org/xsd/imscp_v1p1.xsd "
                              "http://ltsc.ieee.org/xsd/imsccv1p1/LOM/resource "
                              "http://www.imsglobal.org/profile/cc/ccv1p1/LOM/ccv1p1_lomresource_v1p0.xsd "
                              f"{IMSMD} http://www.imsglobal.org/xsd/imsmd_v1p2p2.xsd",
    })
    meta = _sub(root, "metadata")
    _sub(meta, "schema", "IMS Content")
    _sub(meta, "schemaversion", "1.1.3")
    lom = _sub(meta, "imsmd:lom")
    _sub(_sub(_sub(lom, "imsmd:general"), "imsmd:title"), "imsmd:string", "QTI assessment generated by quizbridge")
    _sub(_sub(_sub(_sub(lom, "imsmd:lifeCycle"), "imsmd:contribute"), "imsmd:date"), "imsmd:dateTime", date)
    _sub(root, "organizations")
    res = _sub(root, "resources")
    a = ids["assessment"]
    r1 = _sub(res, "resource", identifier=a, type="imsqti_xmlv1p2")
    _sub(r1, "file", href=f"{a}/{a}.xml")
    _sub(r1, "dependency", identifierref=ids["dependency"])
    r2 = _sub(res, "resource", identifier=ids["dependency"],
              type="associatedcontent/imscc_xmlv1p1/learning-application-resource", href=f"{a}/assessment_meta.xml")
    _sub(r2, "file", href=f"{a}/assessment_meta.xml")
    for i, name in enumerate(pictures, 1):
        href = f"images/{quote(name)}"
        _sub(_sub(res, "resource", identifier=f"{ids['manifest']}_file_{i}", type="webcontent", href=href), "file", href=href)
    return _xml(root)


def _assessment_meta(bank, ids):
    points = f"{float(sum(q.get('points', 1) for q in bank['questions'])):.1f}"
    root = ET.Element("quiz", {
        "identifier": ids["assessment"], "xmlns": CANVAS_NS, "xmlns:xsi": XSI,
        "xsi:schemaLocation": f"{CANVAS_NS} https://canvas.instructure.com/xsd/cccv1p0.xsd",
    })
    for tag, value in [
        ("title", bank["title"]), ("description", ""), ("shuffle_answers", "false"),
        ("scoring_policy", "keep_highest"), ("hide_results", ""), ("quiz_type", "assignment"),
        ("points_possible", points), ("require_lockdown_browser", "false"),
        ("require_lockdown_browser_for_results", "false"), ("require_lockdown_browser_monitor", "false"),
        ("lockdown_browser_monitor_data", None), ("show_correct_answers", "true"),
        ("anonymous_submissions", "false"), ("could_be_locked", "false"), ("allowed_attempts", "1"),
        ("one_question_at_a_time", "false"), ("cant_go_back", "false"), ("available", "false"),
        ("one_time_results", "false"), ("show_correct_answers_last_attempt", "false"),
        ("only_visible_to_overrides", "false"), ("module_locked", "false"),
    ]:
        _sub(root, tag, value)
    asg = _sub(root, "assignment", identifier=ids["assignment"])
    for tag, value in [
        ("title", bank["title"]), ("due_at", None), ("lock_at", None), ("unlock_at", None),
        ("module_locked", "false"), ("workflow_state", "unpublished"), ("assignment_overrides", None),
        ("quiz_identifierref", ids["assessment"]), ("allowed_extensions", ""), ("has_group_category", "false"),
        ("points_possible", points), ("grading_type", "points"), ("all_day", "false"),
        ("submission_types", "online_quiz"), ("position", "1"), ("turnitin_enabled", "false"),
        ("vericite_enabled", "false"), ("peer_review_count", "0"), ("peer_reviews", "false"),
        ("automatic_peer_reviews", "false"), ("anonymous_peer_reviews", "false"),
        ("grade_group_students_individually", "false"), ("freeze_on_copy", "false"),
        ("omit_from_final_grade", "false"), ("intra_group_peer_reviews", "false"),
        ("only_visible_to_overrides", "false"), ("post_to_sis", "false"), ("moderated_grading", "false"),
        ("grader_count", "0"), ("grader_comments_visible_to_graders", "true"), ("anonymous_grading", "false"),
        ("graders_anonymous_to_graders", "false"), ("grader_names_visible_to_final_grader", "true"),
        ("anonymous_instructor_annotations", "false"),
    ]:
        _sub(asg, tag, value)
    _sub(_sub(asg, "post_policy"), "post_manually", "false")
    _sub(root, "assignment_group_identifierref", ids["assignment_group"])
    _sub(root, "assignment_overrides")
    return _xml(root)


def _collect_files(bank):
    """The bank with addresses inside the package, and {name in the package: base64}; equal files are stored once."""
    stored, names, questions = {}, {}, []
    for q in map(with_safe_names, bank["questions"]):
        new = {}
        for f in q.get("files", []):
            if f["data"] not in names:
                names[f["data"]] = free_name(f["name"].rpartition("/")[2], stored)
                stored[names[f["data"]]] = f["data"]
            new[f["name"]] = names[f["data"]]
        questions.append(map_texts(q, lambda text: rename(text, new, "%24IMS-CC-FILEBASE%24/images/")) if new else q)
    return {**bank, "questions": questions}, stored


def write_canvas_package(bank, date=None):
    """Return the bytes of a .zip that Canvas Classic Quizzes can import as a QTI package."""
    key = hashlib.sha1(_bank_key(bank).encode("utf-8")).hexdigest()[:12]
    ids = {k: f"qb_{k}_{key}" for k in ("manifest", "assessment", "dependency", "assignment", "assignment_group")}
    a = ids["assessment"]
    bank, pictures = _collect_files(bank)
    files = {
        "imsmanifest.xml": _manifest(ids, date or datetime.date.today().isoformat(), pictures),
        f"{a}/assessment_meta.xml": _assessment_meta(bank, ids),
        f"{a}/{a}.xml": write_canvas_qti(bank, ident=a),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(zipfile.ZipInfo("non_cc_assessments/"), b"")
        files.update((f"images/{name}", base64.b64decode(data)) for name, data in pictures.items())
        for name, data in files.items():  # ZipInfo: the same bank gives the same bytes at any time of day
            zf.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def _bank_key(bank):
    """Stable identity for a bank: its title and question ids."""
    return bank["title"] + "\n" + "\n".join(q["id"] for q in bank["questions"])
