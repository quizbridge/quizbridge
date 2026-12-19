import argparse
import json
import sys
from pathlib import Path

from quizbridge.canvas_qti import CanvasQTIError, write_canvas_package, write_canvas_qti
from quizbridge.item_analysis import ItemAnalysisError, analyse, read_responses, report_dict, report_markdown
from quizbridge.lms_results import read_canvas_student_analysis, read_moodle_responses
from quizbridge.gift import GiftError, read_gift, write_gift
from quizbridge.markdown import MarkdownError, read_markdown, write_markdown
from quizbridge.moodle_xml import MoodleXMLError, read_moodle_xml, write_moodle_xml
from quizbridge.validate import validate_bank

READERS = {".json": json.loads, ".gift": read_gift, ".xml": read_moodle_xml, ".md": read_markdown}
WRITERS = {".json": lambda b: json.dumps(b, ensure_ascii=False, indent=2) + "\n", ".gift": write_gift, ".xml": write_moodle_xml, ".md": write_markdown,
           ".qti.xml": write_canvas_qti, ".zip": write_canvas_package}


def _ext(path):
    name = path.name.lower()
    return ".qti.xml" if name.endswith(".qti.xml") else path.suffix.lower()


def _validate(files):
    failed = False
    for path in files:
        try:
            with open(path, encoding="utf-8") as f:
                errors = validate_bank(json.load(f))
        except (OSError, json.JSONDecodeError) as e:
            errors = [str(e)]
        if errors:
            failed = True
            for msg in errors:
                print(f"{path}: {msg}", file=sys.stderr)
        else:
            print(f"{path}: ok")
    return 1 if failed else 0


def _convert(src, dst):
    src, dst = Path(src), Path(dst)
    read, write = READERS.get(_ext(src)), WRITERS.get(_ext(dst))
    if not read or not write:
        print(f"read: {', '.join(READERS)}; write: {', '.join(WRITERS)}", file=sys.stderr)
        return 1
    try:
        bank = read(src.read_text("utf-8"))
    except (OSError, json.JSONDecodeError, GiftError, MoodleXMLError, MarkdownError) as e:
        print(f"{src}: {e}", file=sys.stderr)
        return 1
    errors = validate_bank(bank)
    if errors:
        for msg in errors:
            print(f"{src}: {msg}", file=sys.stderr)
        return 1
    try:
        out = write(bank)
    except (MarkdownError, CanvasQTIError) as e:
        print(f"{dst}: {e}", file=sys.stderr)
        return 1
    if isinstance(out, bytes):
        dst.write_bytes(out)
    else:
        dst.write_text(out, "utf-8")
    print(f"{src} -> {dst}: {len(bank['questions'])} questions")
    return 0


def _analyze(args):
    path = Path(args.bank)
    read = READERS.get(_ext(path))
    try:
        if not read:
            raise ItemAnalysisError(f"cannot read {path.suffix} banks")
        bank = read(path.read_text("utf-8"))
        if args.source == "canvas":
            columns, rows = read_canvas_student_analysis(args.responses, bank)
        elif args.source == "moodle":
            columns, rows, notes = read_moodle_responses(args.responses, bank)
            for note in notes:
                print(f"note: {note}", file=sys.stderr)
        else:
            columns, rows = read_responses(args.responses)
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
    if args.command == "analyze":
        return _analyze(args)
    return _convert(args.src, args.dst)


if __name__ == "__main__":
    sys.exit(main())
