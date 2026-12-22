# AGENTS.md

Guidance for coding agents (Codex, Claude, ...) working in this repository.

## Setup and checks

```bash
pip install -e ".[test]"
pytest -q
```

Every change must keep `pytest -q` green. Add a failing test first when fixing a bug.

## Layout

- `src/quizbridge/schema/question-bank.schema.json` — the common format (JSON Schema 2020-12); `validate.py` adds uniqueness rules.
- `gift.py`, `moodle_xml.py`, `markdown.py` — readers and writers; `canvas_qti.py` — Canvas QTI 1.2 writer and .zip package.
- `item_analysis.py` — scoring and classical test statistics; `lms_results.py` — Canvas and Moodle result exports.
- `canvas_read.py` — Canvas reader; `files.py` — read and write by file name, used by `cli.py` and `web/index.html`.
- `review.py` — writing flaws in valid banks (rules only).
- `tools/check_moodle_live.py` + `moodle_live.php` — import into an installed Moodle (CI job `moodle-live`); it finds what the checks against source code cannot.
- `text.py` — encodings, CSV separators, characters that XML does not allow.
- `cli.py` — `validate`, `review`, `convert` (by file extension), `analyze`.
- `examples/` — the 20-question sample bank and simulated responses; `tests/fixtures/` — hand-written files.
- `docs/PROGRESS.md` — progress log and known gaps; update it in every PR.

## Rules

- Every format must round-trip: `read(write(bank)) == bank` for everything the format can express; extra fields go in a format comment (`// @quizbridge`, `% @quizbridge`, `<!-- quizbridge -->`).
- When a format detail comes from documentation or another project's source, say where in the module docstring; mark anything not checked on a real LMS as such.
- Example questions are original; never add third-party question banks.
- Statistics must be cross-checked in tests (scipy, closed-form formulas).
- Work on a branch and open a pull request; the owner approves merges and releases.
