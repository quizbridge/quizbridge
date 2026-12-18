import argparse
import json
import sys

from quizbridge.validate import validate_bank


def main(argv=None):
    parser = argparse.ArgumentParser(prog="quizbridge")
    sub = parser.add_subparsers(dest="command", required=True)
    val = sub.add_parser("validate", help="check question bank JSON files against the schema")
    val.add_argument("files", nargs="+")
    args = parser.parse_args(argv)

    failed = False
    for path in args.files:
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


if __name__ == "__main__":
    sys.exit(main())
