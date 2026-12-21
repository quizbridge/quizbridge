"""Canvas QTI 1.2 reader: quiz exports (.zip), course exports (.imscc) and single XML files.

The structure was read from Canvas's own exporter (lib/cc/qti/qti_items.rb and qti_generator.rb in
instructure/canvas-lms; read only, no code copied), not yet from a real export file. Common Cartridge
files of other systems use the same QTI 1.2 profile and are read where the question type is clear.

Texts come as HTML. They stay HTML inside the Markdown fields when they need it; simple ones become
plain text and equation images become $LaTeX$.
"""
import html
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal, InvalidOperation

import markdown as md

from quizbridge.canvas_qti import TYPES, CanvasQTIError
from quizbridge.gift import choice_id, slug
from quizbridge.review import plain

KINDS = {v: k for k, v in TYPES.items()}
PROFILES = {"cc.multiple_choice.v0p1": "single_choice", "cc.multiple_response.v0p1": "multiple_choice",
            "cc.true_false.v0p1": "true_false", "cc.fib.v0p1": "short_answer", "cc.essay.v0p1": "essay"}


# ---------------------------------------------------------------- texts

def _escape(text):
    """Plain text as Markdown; unchanged when Markdown would show it unchanged anyway."""
    wanted = " ".join(text.split())
    if plain(text) == wanted:
        return text
    careful = re.sub(r"([\\`*_\[\]])", r"\\\1", html.escape(text, quote=False))
    careful = re.sub(r"^(\s*)([#>+-]|&gt;)", r"\1\\\2", careful, flags=re.M).replace("\\&gt;", "&gt;")
    careful = re.sub(r"^(\s*\d+)([.)])", r"\1\\\2", careful, flags=re.M)
    return careful if plain(careful) == wanted else f"<p>{html.escape(text, quote=False)}</p>"


def _equation(m):
    tag = m[0]
    latex = re.search(r'data-equation-content="([^"]*)"', tag) or re.search(r'\balt="LaTeX: ([^"]*)"', tag)
    return f"${latex[1]}$" if latex and "equation_image" in tag else tag


def _from_html(text):
    text = re.sub(r"<img\b[^>]*>", _equation, text.strip())
    m = re.fullmatch(r"<div>(.*)</div>", text, re.S)  # the exporter wraps every question text in one
    if m and "<div" not in m[1]:
        text = m[1].strip()
    m = re.fullmatch(r"<p>(.*)</p>", text, re.S)
    inner = m[1].strip() if m and not re.search(r"</?p\b", m[1]) else text
    if not re.search(r"<[a-zA-Z/!]", inner):
        return _escape(html.unescape(inner).strip())
    if md.markdown(inner) == f"<p>{inner}</p>":
        return inner
    return text if re.match(r"<(p|div|h\d|ul|ol|table|pre|blockquote)\b", text) else f"<p>{text}</p>"


def _text(el):
    """The text of the first <material> under el, as Markdown."""
    mat = el.find(".//{*}mattext") if el is not None else None
    if mat is None or not (mat.text or "").strip():
        return ""
    return _from_html(mat.text) if mat.get("texttype") == "text/html" else _escape(mat.text.strip())


# ---------------------------------------------------------------- one question

def _fields(item):
    return {f.findtext("{*}fieldlabel"): (f.findtext("{*}fieldentry") or "").strip()
            for f in item.iterfind("{*}itemmetadata//{*}qtimetadatafield")}


def _kind(item, fields):
    if fields.get("question_type"):
        return KINDS.get(fields["question_type"])
    if fields.get("cc_profile"):
        return PROFILES.get(fields["cc_profile"])
    lids, strs = item.findall(".//{*}response_lid"), item.findall(".//{*}response_str")
    if len(lids) == 1 and not strs:
        return "multiple_choice" if lids[0].get("rcardinality", "").lower() == "multiple" else "single_choice"
    if len(strs) == 1 and not lids:
        if strs[0].find(".//{*}render_fib[@fibtype='Decimal']") is not None:
            return "numerical"
        return "short_answer" if item.find(".//{*}varequal") is not None else "essay"
    return None


def _right(item):
    """The <conditionvar> of every rule that gives full marks."""
    out = []
    for rule in item.iterfind(".//{*}respcondition"):
        try:
            full = float(rule.findtext("{*}setvar") or 0) >= 100
        except ValueError:
            full = False
        if full:
            out.append(rule.find("{*}conditionvar"))
    return out


def _chosen(condition):
    """Ids a student has to choose: every <varequal> that is not inside a <not>."""
    negated = {id(v) for n in condition.iterfind(".//{*}not") for v in n.iterfind(".//{*}varequal")}
    return {(v.text or "").strip() for v in condition.iterfind(".//{*}varequal") if id(v) not in negated}


def _numeric(conditions, name):
    if len(conditions) != 1:
        raise CanvasQTIError(f"question {name!r}: numerical questions with several accepted answers are not supported")

    def value(tag):
        el = conditions[0].find(f".//{{*}}{tag}")
        return None if el is None else Decimal((el.text or "").strip())
    try:
        exact = value("varequal")
        low = value("vargte") if value("vargte") is not None else value("vargt")
        high = value("varlte") if value("varlte") is not None else value("varlt")
    except InvalidOperation:
        raise CanvasQTIError(f"question {name!r}: the numerical answer is not a number") from None
    if exact is None and None in (low, high):
        raise CanvasQTIError(f"question {name!r}: no numerical answer found")
    if exact is None:  # "between low and high"
        exact = (low + high) / 2
    q = {"answer": _number(exact)}
    if None not in (low, high) and high > low:
        q["tolerance"] = _number(max(high - exact, exact - low))
    return q


def _number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def _question(item, n):
    fields = _fields(item)
    ident, title = item.get("ident") or "", (item.get("title") or "").strip()
    ours = ident.removeprefix("qb_") if ident.startswith("qb_") else ""
    if title == "Question":  # what Canvas calls a question without a name
        title = ""
    qid = ours or slug(title) or f"q{n}"
    name = title or qid
    kind = _kind(item, fields)
    is_matching = fields.get("question_type") == "matching_question"
    if kind is None and not is_matching:
        raise CanvasQTIError(f"question {name!r}: {fields.get('question_type') or fields.get('cc_profile') or 'this kind of'} "
                             "is not supported")
    q = {"id": qid, "type": kind or "matching"}
    if title and title != qid:
        q["title"] = title
    presentation = item.find("{*}presentation")
    q["stem"] = _text(next((m for m in presentation.iter() if m.tag.endswith("}material") or m.tag == "material"), None)
                      if presentation is not None else None)
    if not q["stem"]:
        raise CanvasQTIError(f"question {name!r}: no question text")
    try:
        points = Decimal(fields.get("points_possible") or 1)
    except InvalidOperation:
        points = Decimal(1)
    if points > 0 and points != 1:
        q["points"] = _number(points)

    feedback = {f.get("ident"): _text(f) for f in item.iterfind("{*}itemfeedback")}
    general = {k: feedback[i] for k, i in (("general", "general_fb"), ("correct", "correct_fb"), ("incorrect", "general_incorrect_fb"))
               if feedback.get(i)}
    if general:
        q["feedback"] = general
    rules = _right(item)

    if q["type"] in ("single_choice", "multiple_choice", "true_false"):
        labels = item.findall(".//{*}response_label")
        right = _chosen(rules[0]) if rules else set()
        choices = []
        for i, label in enumerate(labels):
            cid = label.get("ident") or ""
            own = cid.removeprefix(ident + "_") if ours and cid.startswith(ident + "_") else choice_id(i)
            c = {"id": own, "text": _text(label), "correct": cid in right}
            if feedback.get(f"{cid}_fb"):
                c["feedback"] = feedback[f"{cid}_fb"]
            choices.append(c)
        if not any(c["correct"] for c in choices):
            raise CanvasQTIError(f"question {name!r}: no correct answer is marked")
        if not all(c["text"] for c in choices):
            raise CanvasQTIError(f"question {name!r}: a choice has no text")
        by_text = {c["text"].casefold(): c["correct"] for c in choices}
        if q["type"] == "true_false" and set(by_text) == {"true", "false"}:
            q["answer"] = by_text["true"]
        else:
            if q["type"] == "true_false":  # other words than True and False
                q["type"] = "single_choice"
            q["choices"] = choices
    elif q["type"] == "short_answer":
        q["answers"] = list(dict.fromkeys(a.text.strip() for r in rules for a in r.iterfind(".//{*}varequal") if (a.text or "").strip()))
        if not q["answers"]:
            raise CanvasQTIError(f"question {name!r}: no accepted answer found")
    elif q["type"] == "numerical":
        q.update(_numeric(rules, name))
    elif q["type"] == "matching":
        q.update(_matching(item, name))
    return q


def _matching(item, name):
    wanted = {v.get("respident"): (v.text or "").strip()
              for rule in item.iterfind(".//{*}respcondition") if rule.find("{*}setvar") is not None
              for v in rule.iterfind("{*}conditionvar/{*}varequal")}
    pairs, options = [], {}
    for lid in item.iterfind(".//{*}response_lid"):
        for label in lid.iterfind(".//{*}response_label"):
            options[label.get("ident")] = _text(label)
        pairs.append((_text(lid.find("{*}material")), wanted.get(lid.get("ident"))))
    if len(pairs) < 2 or any(not prompt or not options.get(match) for prompt, match in pairs):
        raise CanvasQTIError(f"question {name!r}: a matching question needs at least two complete pairs")
    q = {"pairs": [{"prompt": prompt, "match": options[match]} for prompt, match in pairs]}
    used = {p["match"] for p in q["pairs"]}
    extra = [t for t in dict.fromkeys(options.values()) if t and t not in used]
    return {**q, "distractors": extra} if extra else q


# ---------------------------------------------------------------- files

def _documents(data):
    """The QTI documents in an XML file or in a .zip / .imscc package."""
    if not zipfile.is_zipfile(io.BytesIO(data)):
        try:
            return [ET.fromstring(data)]
        except ET.ParseError as e:
            raise CanvasQTIError(f"invalid XML: {e}") from None
    roots = {}
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for name in zf.namelist():
            if name.lower().endswith((".xml", ".qti")):
                try:
                    root = ET.fromstring(zf.read(name))
                except ET.ParseError:
                    continue
                if root.tag.endswith("questestinterop"):
                    roots[name] = root
    # a course export holds each quiz twice: a reduced version for other systems, and the full one
    full = {m[1] for name in roots if (m := re.fullmatch(r"non_cc_assessments/(.+)\.xml\.qti", name))}
    return [root for name, root in roots.items() if name.split("/")[0] not in full]


def read_canvas_qti(data, title="Imported from Canvas", skipped=None):
    """Read a Canvas quiz or course export (bytes, or the text of one XML file) into a bank.

    Several quizzes become one bank, with each quiz's title as a tag. An unsupported question raises
    CanvasQTIError, unless a list is given as `skipped`: then its message is appended there instead.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    roots = _documents(data)
    if not roots or not all(r.tag.endswith("questestinterop") for r in roots):
        raise CanvasQTIError("no quiz found in this file")

    def problem(message):
        if skipped is None:
            raise CanvasQTIError(message)
        skipped.append(message)

    titles, questions, seen = [], [], set()
    for root in roots:
        quiz = root.find("{*}assessment")
        name = (quiz.get("title") if quiz is not None else next(
            (f.findtext("{*}fieldentry") for f in root.iterfind("{*}objectbank/{*}qtimetadata/{*}qtimetadatafield")
             if f.findtext("{*}fieldlabel") == "bank_title"), None)) or ""
        titles.append(name.strip())
        for section in root.iterfind(".//{*}section"):
            if section.find("{*}selection_ordering/{*}selection/{*}sourcebank_ref") is not None:
                problem(f"{name}: the group {section.get('title') or ''!r} draws its questions from a question bank, "
                        "which a quiz export does not contain (export the course, or the bank)")
        for item in root.iterfind(".//{*}item"):
            try:
                q = _question(item, len(questions) + 1)
            except CanvasQTIError as e:
                problem(str(e))
                continue
            base, i = q["id"], 2
            while q["id"] in seen:
                q["id"] = f"{base}-{i}"
                i += 1
            if q["id"] != base and slug(item.get("title") or "") == base:
                q.setdefault("title", item.get("title").strip())
            seen.add(q["id"])
            if len(roots) > 1 and name.strip():
                q["tags"] = [name.strip()]
            questions.append(q)
    return {"schema_version": "0.1", "title": (titles[0] if len(titles) == 1 else "") or title, "questions": questions}
