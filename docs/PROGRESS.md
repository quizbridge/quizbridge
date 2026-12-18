# Progress log

Working notes so any session can pick up where the last one stopped. Newest first.

## Working agreement

- The repository owner directs the project and approves; an AI coding agent (Claude) does the implementation.
- Feature work happens on branches. Merging to `main`, tagging releases, publishing to PyPI and replying to issues each need the owner's explicit yes.
- Example questions must be original. No third-party question banks.
- Every change is tied to a pass/fail check (tests, round-trip, real LMS import).

## 2026-12-18 — repository moved

- Owner renamed the account and repository: the project now lives at `quizbridge/quizbridge`. Old URLs redirect. Updated `project.urls` and the schema `$id`.

## 2026-12-18 — v0.1 skeleton (branch `v0.1-iskelet`)

Done:
- Common schema `0.1` (JSON Schema 2020-12), 7 question types, per-type allowed fields via `propertyNames` so typos and misplaced fields give one clear error.
- `validate_bank()` adds the rules the schema cannot express: unique question ids, unique choice ids, unique matching prompts.
- CLI: `quizbridge validate FILE...` (exit 0 / 1).
- 20 original sample questions covering every type; 8 tests; CI on Python 3.10–3.13.
- Checked locally: tests pass, wheel builds with the schema inside, installed CLI validates the sample bank.

Open:
- PyPI name `quizbridge`: not confirmed free.

Next:
1. GIFT reader + writer with round-trip tests (simplest text format).
2. Moodle XML reader + writer; import test on a real Moodle.
3. Markdown (text2qti-compatible) reader + writer.
4. Canvas QTI 1.2 writer; import test on a real Canvas.
