import argparse
import json
import sys
from pathlib import Path

from quizbridge.canvas_qti import CanvasQTIError, write_canvas_package, write_canvas_qti
from quizbridge.item_analysis import ItemAnalysisError, analyse, read_responses, report_dict, report_markdown
from quizbridge.lms_results import read_canvas_student_analysis, read_moodle_responses
from quizbridge.gift import GiftError, partial_credit, read_gift, write_gift
from quizbridge.markdown import MarkdownError, read_markdown, write_markdown
from quizbridge.moodle_xml import MoodleXMLError, read_moodle_xml, write_moodle_xml
from quizbridge.review import review_bank
from quizbridge.validate import validate_bank

READERS = {".json": json.loads, ".gift": read_gift, ".xml": read_moodle_xml, ".md": read_markdown}
WRITERS = {".json": lambda b: json.dumps(b, ensure_ascii=False, indent=2) + "\n", ".gift": write_gift, ".xml": write_moodle_xml, ".md": write_markdown,
           ".qti.xml": write_canvas_qti, ".zip": write_canvas_package}


def _ext(path):
    name = path.name.lower()
    return ".qti.xml" if name.endswith(".qti.xml") else path.suffix.lower()


def _read(path):
    # utf-8-sig: files saved by Windows Notepad start with an invisible byte order mark
    return path.read_text("utf-8-sig")


def _validate(files):
    failed = False
    for path in files:
        try:
            errors = validate_bank(json.loads(_read(Path(path))))
        except (OSError, json.JSONDecodeError) as e:
            errors = [str(e)]
        if errors:
            failed = True
            for msg in errors:
                print(f"{path}: {msg}", file=sys.stderr)
        else:
            print(f"{path}: ok")
    return 1 if failed else 0


def _convert(src, dst, skip_unsupported=False):
    src, dst = Path(src), Path(dst)
    read, write = READERS.get(_ext(src)), WRITERS.get(_ext(dst))
    if not read or not write:
        print(f"read: {', '.join(READERS)}; write: {', '.join(WRITERS)}", file=sys.stderr)
        return 1
    skipped = [] if skip_unsupported else None
    try:
        bank = read(_read(src), skipped=skipped) if skip_unsupported and read in (read_gift, read_moodle_xml) else read(_read(src))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, GiftError, MoodleXMLError, MarkdownError) as e:
        hint = "" if skip_unsupported or not isinstance(e, (GiftError, MoodleXMLError)) else " (--skip-unsupported converts the rest)"
        print(f"{src}: {e}{hint}", file=sys.stderr)
        return 1
    for msg in skipped or []:
        print(f"{src}: skipped: {msg}", file=sys.stderr)
    errors = validate_bank(bank)
    if errors:
        for msg in errors:
            print(f"{src}: {msg}", file=sys.stderr)
        return 1
    try:
        out = write(bank)
    except (GiftError, MarkdownError, CanvasQTIError) as e:
        print(f"{dst}: {e}", file=sys.stderr)
        return 1
    if isinstance(out, bytes):
        dst.write_bytes(out)
    else:
        dst.write_text(out, "utf-8")
    files = sum("@@PLUGINFILE@@" in json.dumps(q) for q in bank["questions"])
    if files:
        print(f"{dst}: note: {files} question(s) use images or other files stored in Moodle; the files are not carried over",
              file=sys.stderr)
    weighted = sum(bool(partial_credit(q)) for q in bank["questions"])
    if weighted and _ext(dst) not in (".json", ".gift", ".xml"):
        print(f"{dst}: note: {weighted} question(s) with partial credit or their own weights; {_ext(dst)} has no place for them, "
              "so the default scoring applies", file=sys.stderr)
    print(f"{src} -> {dst}: {len(bank['questions'])} questions" + (f", {len(skipped)} skipped" if skipped else ""))
    return 0


def _review(args):
    path = Path(args.bank)
    read = READERS.get(_ext(path))
    try:
        if not read:
            raise ValueError(f"cannot read {path.suffix} banks")
        bank = read(_read(path))
    except (OSError, ValueError) as e:  # the errors of all readers are ValueErrors
        print(f"{path}: {e}", file=sys.stderr)
        return 1
    errors = validate_bank(bank)
    if errors:
        for msg in errors:
            print(f"{path}: {msg}", file=sys.stderr)
        return 1
    findings = review_bank(bank)
    if args.format == "json":
        print(json.dumps(findings, ensure_ascii=False, indent=2))
        return 0
    for f in findings:
        ids = ", ".join(f["questions"][:5]) + (", ..." if len(f["questions"]) > 5 else "")
        print(f"{ids}: {f['message']} [{f['rule']}]")
    asked = len(bank["questions"])
    print(f"{path}: {len(findings)} thing(s) to look at in {asked} questions" if findings
          else f"{path}: nothing found in {asked} questions (whether the answers are right is not checked)")
    return 0


def _analyze(args):
    path = Path(args.bank)
    read = READERS.get(_ext(path))
    try:
        if not read:
            raise ItemAnalysisError(f"cannot read {path.suffix} banks")
        bank = read(_read(path))
        notes = validate_bank(bank)
        if notes:
            raise ItemAnalysisError(f"{path} is not a valid bank: {notes[0]}")
        if args.source == "canvas":
            columns, rows, notes = read_canvas_student_analysis(args.responses, bank)
        elif args.source == "moodle":
            columns, rows, notes = read_moodle_responses(args.responses, bank)
        else:
            columns, rows = read_responses(args.responses)
        for note in notes:
            print(f"note: {note}", file=sys.stderr)
        stats = analyse(bank, columns, rows)
    except (OSError, json.JSONDecodeError, GiftError, MoodleXMLError, MarkdownError, ItemAnalysisError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(report_dict(stats), indent=2) + "\n" if args.format == "json" else report_markdown(stats), end="")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="quizbridge")
    sub = parser.add_subparsers(dest="command", required=True)
    val = sub.add_parser("validate", help="check question bank JSON files against the schema")
    val.add_argument("files", nargs="+")
    conv = sub.add_parser("convert", help="convert between formats, chosen by file extension (.json, .gift, .xml = Moodle XML, .md = text2qti Markdown, .qti.xml = Canvas QTI 1.2 XML, .zip = Canvas import package; Canvas formats are write only)")
    conv.add_argument("src")
    conv.add_argument("dst")
    conv.add_argument("--skip-unsupported", action="store_true",
                      help="leave out questions of unsupported types (GIFT and Moodle XML), listing each one, "
                           "instead of stopping")
    rev = sub.add_parser("review", help="point out questions with writing flaws, e.g. from an AI tool: repeated choices, "
                                        "answers that give themselves away, patterns in the key")
    rev.add_argument("bank", help="question bank in any readable format")
    rev.add_argument("--format", choices=["text", "json"], default="text")
    ana = sub.add_parser("analyze", help="item analysis of a response table (CSV) against a question bank")
    ana.add_argument("bank", help="question bank in any readable format")
    ana.add_argument("responses", help="CSV: student id, then one column per question id")
    ana.add_argument("--format", choices=["md", "json"], default="md")
    ana.add_argument("--from", dest="source", choices=["csv", "canvas", "moodle"], default="csv",
                     help="csv: our response table; canvas: Canvas Classic Quizzes Student Analysis export; "
                          "moodle: Moodle quiz Responses report (CSV download)")
    args = parser.parse_args(argv)
    if args.command == "validate":
        return _validate(args.files)
    if args.command == "review":
        return _review(args)
    if args.command == "analyze":
        return _analyze(args)
    return _convert(args.src, args.dst, args.skip_unsupported)


if __name__ == "__main__":
    sys.exit(main())
