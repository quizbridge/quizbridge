import argparse
import json
import sys
from pathlib import Path

from quizbridge.canvas_qti import CanvasQTIError
from quizbridge.files import READS, WRITERS, BrokenQuestionError, dump, extension, left_out, load, losses
from quizbridge.gift import GiftError
from quizbridge.item_analysis import ItemAnalysisError, analyse, read_responses, report_dict, report_markdown
from quizbridge.lms_results import read_canvas_student_analysis, read_moodle_responses
from quizbridge.moodle_xml import MoodleXMLError
from quizbridge.review import review_bank
from quizbridge.validate import validate_bank

def _validate(files):
    failed = False
    for path in files:
        try:
            errors = validate_bank(load(path, Path(path).read_bytes()))
        except (OSError, ValueError) as e:
            errors = [str(e)]
        if errors:
            failed = True
            for msg in errors:
                print(f"{path}: {msg}", file=sys.stderr)
        else:
            print(f"{path}: ok")
    return 1 if failed else 0


def _skipping_helps(src):
    try:
        return bool(load(src, Path(src).read_bytes(), [])["questions"])
    except ValueError:
        return False


def _convert(src, dst, skip_unsupported=False):
    out_ext = extension(dst)
    if out_ext not in WRITERS:
        print(f"read: {', '.join(READS)}; write: {', '.join(WRITERS)}", file=sys.stderr)
        return 1
    skipped = [] if skip_unsupported else None
    try:
        bank = load(src, Path(src).read_bytes(), skipped)
    except (OSError, ValueError) as e:  # the errors of all readers are ValueErrors
        hint = " (--skip-unsupported converts the rest)" if skipped is None and isinstance(e, (GiftError, MoodleXMLError, CanvasQTIError, BrokenQuestionError)) and _skipping_helps(src) else ""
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
        Path(dst).write_bytes(dump(bank, out_ext))
    except (OSError, ValueError) as e:
        print(f"{dst}: {e}", file=sys.stderr)
        return 1
    for note in left_out(src, Path(src).read_bytes()) + losses(bank, out_ext):
        print(f"{dst}: note: {note}", file=sys.stderr)
    print(f"{src} -> {dst}: {len(bank['questions'])} questions" + (f", {len(skipped)} skipped" if skipped else ""))
    return 0


def _review(args):
    skipped = []
    try:
        bank = load(args.bank, Path(args.bank).read_bytes(), skipped)
    except (OSError, ValueError) as e:
        print(f"{args.bank}: {e}", file=sys.stderr)
        return 1
    for msg in skipped:
        print(f"{args.bank}: not reviewed: {msg}", file=sys.stderr)
    errors = validate_bank(bank)
    if errors:
        for msg in errors:
            print(f"{args.bank}: {msg}", file=sys.stderr)
        return 1
    findings = review_bank(bank)
    if args.format == "json":
        print(json.dumps(findings, ensure_ascii=False, indent=2))
        return 0
    for f in findings:
        ids = ", ".join(f["questions"][:5]) + (", ..." if len(f["questions"]) > 5 else "")
        print(f"{ids}: {f['message']} [{f['rule']}]")
    asked = len(bank["questions"])
    print(f"{args.bank}: {len(findings)} thing(s) to look at in {asked} questions" if findings
          else f"{args.bank}: nothing found in {asked} questions (whether the answers are right is not checked)")
    return 0


def _analyze(args):
    path = Path(args.bank)
    try:
        bank = load(args.bank, path.read_bytes())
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
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(report_dict(stats), indent=2) + "\n" if args.format == "json" else report_markdown(stats), end="")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="quizbridge")
    sub = parser.add_subparsers(dest="command", required=True)
    val = sub.add_parser("validate", help="check question banks against the schema")
    val.add_argument("files", nargs="+")
    conv = sub.add_parser("convert", help="convert between formats, chosen by file extension (.json, .gift, .xml = Moodle XML, .md = text2qti Markdown, .zip = Canvas quiz package, .qti.xml = its quiz file alone; also reads Canvas .imscc course exports)")
    conv.add_argument("src")
    conv.add_argument("dst")
    conv.add_argument("--skip-unsupported", action="store_true",
                      help="leave out questions that are broken or of unsupported types (GIFT, Moodle XML and Canvas), listing each one, "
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
    for stream in (sys.stdout, sys.stderr):  # Windows gives a redirected output an encoding without ✓ and many letters
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    if args.command == "validate":
        return _validate(args.files)
    if args.command == "review":
        return _review(args)
    if args.command == "analyze":
        return _analyze(args)
    return _convert(args.src, args.dst, args.skip_unsupported)


if __name__ == "__main__":
    sys.exit(main())
