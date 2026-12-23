"""Read and write question banks by file name; shared by the command line and the web page."""
import json
import math
import re

from quizbridge.attachments import map_texts, missing
from quizbridge.canvas_qti import write_canvas_package, write_canvas_qti
from quizbridge.canvas_read import read_canvas_qti
from quizbridge.gift import answer_notes, partial_credit, read_gift, write_gift
from quizbridge.markup import protect
from quizbridge.markdown import read_markdown, write_markdown
from quizbridge.moodle_xml import read_moodle_xml, write_moodle_xml
from quizbridge.text import decode
from quizbridge.validate import question_problem, validate_bank

READS = [".json", ".gift", ".txt", ".xml", ".md", ".zip", ".imscc", ".qti"]
WRITERS = {
    ".json": lambda b: json.dumps(b, ensure_ascii=False, indent=2) + "\n", ".gift": write_gift,
    ".xml": write_moodle_xml, ".md": write_markdown, ".qti.xml": write_canvas_qti, ".zip": write_canvas_package}
SKIPPING = (read_gift, read_moodle_xml, read_canvas_qti)  # readers that can leave out single questions


class BrokenQuestionError(ValueError):
    pass


def _set_aside(bank, skipped):
    """Treat a question that breaks the schema like an unsupported one, so that it does not cost the whole file."""
    if not validate_bank(bank):
        return bank
    good = []
    for q in bank["questions"]:
        problem = question_problem(q)
        if problem is None:
            good.append(q)
            continue
        message = f"question {q.get('title', q['id'])[:80]!r}: {problem}"
        if skipped is None:
            raise BrokenQuestionError(message)
        skipped.append(message)
    return {**bank, "questions": good}


def extension(name):
    name = name.lower()
    return ".qti.xml" if name.endswith(".qti.xml") else name[name.rfind("."):] if "." in name else ""


def _finite(number):
    if not math.isfinite(float(number)):
        raise ValueError(f"{number} is not a number that a quiz can use")
    return float(number)


def _json(text):
    try:
        return json.loads(text, parse_constant=_finite, parse_float=_finite)
    except json.JSONDecodeError as e:
        raise ValueError(f"this is not valid JSON: {e}") from None
    except RecursionError:
        raise ValueError("this JSON is nested too deeply") from None


def _reply(text):
    """The JSON in a chatbot's reply, which often has a sentence before and after it; other texts unchanged."""
    fenced = [t for t in re.findall(r"^[ \t]*```\w*[ \t]*\n(.*?)\n[ \t]*```", text, re.S | re.M) if '"stem"' in t]
    if fenced:
        return fenced[0]
    if re.search(r'"questions"\s*:\s*\[', text):
        return text[text.find("{"):text.rfind("}") + 1]
    return text


def _reader(ext, text):
    """The reader for a text file. .xml and .txt are used for more than one format, so look inside."""
    start = text.lstrip()[:2000]
    if ext == ".json" or (ext == ".txt" and start.startswith(("{", "[")) and '"stem"' in text):
        return _json
    if ext in (".xml", ".qti.xml", ".qti") or (ext == ".txt" and start.startswith("<?xml")):
        return read_canvas_qti if "<questestinterop" in start else read_moodle_xml
    if ext == ".md" or (ext == ".txt" and re.search(r"^\s*(\*?[a-zA-Z]\)|\[[ *]\])\s", text, re.M)):
        return read_markdown
    return read_gift


def load(name, data, skipped=None):
    """Read a bank from the bytes of a file; raises a ValueError that says what is wrong."""
    ext = extension(name)
    if ext not in READS and ext != ".qti.xml":
        raise ValueError(f"cannot read {ext or 'files without an extension'}; use one of {', '.join(READS)}")
    if ext in (".zip", ".imscc"):
        return _set_aside(read_canvas_qti(data, skipped=skipped), skipped)
    text = decode(data)
    if ext in (".json", ".txt"):
        text = _reply(text)
    read = _reader(ext, text)
    return _set_aside(read(text, skipped=skipped), skipped) if read in SKIPPING else read(text)


def left_out(name, data):
    """What a Moodle file has and a bank has no place for, as sentences."""
    ext, text = extension(name), "" if extension(name) in (".zip", ".imscc") else decode(data)
    if ext in (".gift", ".txt"):
        found = {"categories": len(re.findall(r"^\s*\$CATEGORY:", text, re.M))}
    elif "<quiz" in text[:2000]:
        has_text = r"[^>]*>\s*<text>\s*(?!</text>|<!\[CDATA\[\s*\]\]>)\S"
        found = {"categories": text.count('type="category"'), "hints": len(re.findall("<hint" + has_text, text)),
                 "units of numerical answers": len(re.findall(r"<unit>", text)),
                 "templates for essay answers": len(re.findall("<responsetemplate" + has_text, text)),
                 "feedback texts for partly correct answers": len(re.findall("<partiallycorrectfeedback" + has_text, text))}
    else:
        found = {}
    return [f"{n} {what} in the file; a bank has no place for them" for what, n in found.items() if n]


def dump(bank, ext):
    if ext in (".gift", ".xml"):  # Moodle's Markdown would eat the backslash of \(x\)
        bank = {**bank, "questions": [map_texts(q, protect) for q in bank["questions"]]}
    out = WRITERS[ext](bank)
    return out if isinstance(out, bytes) else out.encode("utf-8")


def losses(bank, ext):
    """What the written file will not contain, as sentences."""
    out = []
    files = sum("files" in q for q in bank["questions"])
    if files and ext not in (".json", ".xml", ".zip"):
        out.append(f"{files} question(s) with pictures or other files; {ext} has no place for them")
    absent = sum(bool(missing(q)) for q in bank["questions"])
    if absent:
        out.append(f"{absent} question(s) show pictures or other files that are not in the source file")
    canvas = sum("IMS-CC-FILEBASE" in json.dumps(q) for q in bank["questions"])
    if canvas:
        out.append(f"{canvas} question(s) use pictures or other files of a Canvas course; these files are not carried over")
    weighted = sum(bool(partial_credit(q)) for q in bank["questions"])
    if weighted and ext not in (".json", ".gift", ".xml"):
        out.append(f"{weighted} question(s) with partial credit or their own weights; {ext} has no place for them, "
                   "so the default scoring applies")
    questions = bank["questions"]
    if ext in (".gift", ".xml"):
        dollars = sum(bool(re.search(r"(?<!\$)\$(?=[^\s$])[^$\n]*[\\^_][^$\n]*(?<!\s)\$(?![\d$])", json.dumps(q))) for q in questions)
        if dollars:
            out.append(f"{dollars} question(s) with formulas between single $ signs; Moodle shows these as text, "
                       "it knows \\( ... \\) and $$ ... $$")
    if ext == ".md":
        near_zero = sum(q["type"] == "numerical" and abs(q["answer"]) < 1e-4 for q in questions)
        if near_zero:
            out.append(f"{near_zero} numerical question(s) with an answer near 0, which text2qti refuses")
    judged = sum(q["type"] == "essay" and bool({"correct", "incorrect"} & q.get("feedback", {}).keys()) for q in questions)
    if judged and ext in (".md", ".zip", ".qti.xml"):
        out.append(f"{judged} essay question(s) with feedback for right or wrong answers; "
                   + ("text2qti refuses it" if ext == ".md" else "Canvas has no place for it"))
    noted = sum(any(answer_notes(q)) for q in bank["questions"])
    if noted and ext not in (".json", ".gift", ".xml"):
        out.append(f"{noted} question(s) with feedback for single answers; {ext} has no place for it")
    return out
