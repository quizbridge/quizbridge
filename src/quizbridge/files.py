"""Read and write question banks by file name; shared by the command line and the web page."""
import json
import re

from quizbridge.attachments import missing
from quizbridge.canvas_qti import write_canvas_package, write_canvas_qti
from quizbridge.canvas_read import read_canvas_qti
from quizbridge.gift import answer_notes, partial_credit, read_gift, write_gift
from quizbridge.markdown import read_markdown, write_markdown
from quizbridge.moodle_xml import read_moodle_xml, write_moodle_xml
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


def _reader(ext, text):
    """The reader for a text file. .xml and .txt are used for more than one format, so look inside."""
    start = text.lstrip()[:2000]
    if ext == ".json" or (ext == ".txt" and start.startswith("{") and '"questions"' in text):
        return json.loads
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
    text = data.decode("utf-8-sig")  # files saved by Windows Notepad start with an invisible byte order mark
    fenced = re.fullmatch(r"\s*```\w*\n(.*)\n```\s*", text, re.S)  # as copied from a chatbot
    if fenced and ext in (".json", ".txt"):
        text = fenced[1]
    read = _reader(ext, text)
    return _set_aside(read(text, skipped=skipped), skipped) if read in SKIPPING else read(text)


def dump(bank, ext):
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
    noted = sum(any(answer_notes(q)) for q in bank["questions"])
    if noted and ext not in (".json", ".gift", ".xml"):
        out.append(f"{noted} question(s) with feedback for single answers; {ext} has no place for it")
    return out
