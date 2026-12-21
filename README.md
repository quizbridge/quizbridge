# quizbridge

[![CI](https://github.com/tarisoy/quizbridge/actions/workflows/ci.yml/badge.svg)](https://github.com/tarisoy/quizbridge/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/tarisoy/quizbridge/blob/main/LICENSE) ![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)

Move quiz question banks between learning management systems without losing questions, and check them before you import.

> Status: early development (0.1). Works and is tested: common schema and validator; GIFT, Moodle XML and text2qti Markdown in both directions; Canvas QTI 1.2 (.zip) out; item analysis from CSV, Canvas and Moodle result exports. GIFT and Moodle XML output is checked in CI against the importer code of Moodle itself; nothing has been tried on a live Moodle or Canvas site yet — see [docs/PROGRESS.md](https://github.com/tarisoy/quizbridge/blob/main/docs/PROGRESS.md). Real (anonymised) files that break it are the most useful contribution.

## Why

Every LMS speaks a slightly different quiz format: Canvas QTI 1.2, QTI 2.1/3.0, Moodle XML, GIFT, Markdown-based text formats, and the JSON that AI tools produce. Most existing converters handle one direction for one LMS. quizbridge reads every format into **one open, validated schema** and writes any format back out — the pandoc model, for assessments.

| Format | Read | Write |
|---|---|---|
| JSON (the common schema) | yes | yes |
| GIFT | yes | yes |
| Moodle XML | yes | yes |
| text2qti Markdown | yes | yes, except matching |
| Canvas QTI 1.2 (`.zip`, `.qti.xml`) | planned | yes, except matching |
| QTI 2.1 / 3.0 | planned | planned |

## Question types

`single_choice`, `multiple_choice`, `true_false`, `short_answer`, `numerical`, `matching`, `essay`

The schema is in [`src/quizbridge/schema/question-bank.schema.json`](https://github.com/tarisoy/quizbridge/blob/main/src/quizbridge/schema/question-bank.schema.json); a 20-question example covering every type is in [`examples/sample-bank.json`](https://github.com/tarisoy/quizbridge/blob/main/examples/sample-bank.json).

## Usage

```bash
pip install quizbridge
git clone https://github.com/tarisoy/quizbridge && cd quizbridge   # only for the example files
quizbridge validate examples/sample-bank.json
quizbridge convert examples/sample-bank.json bank.gift   # JSON -> GIFT
quizbridge convert bank.gift bank.json                   # GIFT -> JSON
quizbridge convert bank.gift bank.xml                    # GIFT -> Moodle XML
quizbridge convert bank.xml bank.md                      # Moodle XML -> text2qti Markdown
quizbridge convert bank.md quiz.qti.xml                  # -> Canvas QTI 1.2 assessment XML
quizbridge convert bank.md quiz.zip                      # -> Canvas import package (Classic Quizzes)
quizbridge convert export.xml bank.json --skip-unsupported   # leave out cloze, drag-and-drop, ...; lists each one
```

Moodle XML stores ids, points, tags, case sensitivity and grader info natively. In GIFT, ids and tags are written as `// [id:...] [tag:...]`, which Moodle imports; points, case sensitivity and a few other fields have no syntax and go in a `// @quizbridge {...}` comment line that Moodle ignores, so a quizbridge → GIFT → quizbridge round trip loses nothing. Choices and answers worth only part of the credit are not treated as correct; their weight is kept in `metadata.partial_credit` and written back to GIFT and Moodle XML, as are the weights of multiple-answer questions that do not use the default (right choices share 100%, wrong ones share −100%). Markdown and Canvas have no place for such weights; `convert` says so when it happens. The Markdown format follows [text2qti](https://github.com/gpoore/text2qti) syntax; text2qti has no matching questions, so those are rejected when writing `.md`. The Canvas QTI writer follows the structure text2qti generates; `.zip` adds the manifest and Canvas quiz settings (unpublished quiz, one attempt). It renders Markdown to HTML and does not support matching questions yet. `tools/check_moodle.py` writes 3,000 random questions and compares them with what Moodle's own importer classes read; the Canvas formats have not been tested on a live import yet.

```python
from quizbridge import validate_bank
errors = validate_bank(bank_dict)   # [] when valid
```

## Item analysis

After a quiz, see which questions worked. Give the bank and a response table (CSV: student id, then one column per question id with the chosen option, typed answer, or 0..1 score):

```bash
quizbridge analyze examples/sample-bank.json examples/sample-responses.csv
```

Per item: difficulty (p), corrected item–total correlation, upper–lower 27% discrimination index, alpha if deleted, omissions and a distractor table; for the test: mean, SD, Cronbach's alpha (= KR-20 for 0/1 items) and the standard error of measurement. Items are flagged with common rules of thumb (very hard/easy, weak or negative discrimination — often a wrong answer key — and distractors nobody picks or that attract strong students). `examples/sample-responses.csv` is simulated data.

From Canvas Classic Quizzes, download the quiz's **Student Analysis** CSV and run:

```bash
quizbridge analyze bank.json student_analysis.csv --from canvas
```

Questions are matched to the bank by their text, answers to choices by their text; each student's last attempt is used, and essay/matching scores come from the points Canvas awarded. The layout was checked against Canvas's source code (escaped commas, skipped questions, anonymous quizzes); it has not been tried on a real export yet.

From Moodle, open the quiz's **Results → Responses** report (with "Question text" shown, so random questions are matched by text), download it as CSV and run:

```bash
quizbridge analyze bank.xml responses.csv --from moodle
```

The report may be in any language (columns are recognised by their order, true/false by the "Right answer" column, decimal commas are read). The format was checked against Moodle's own source code: `Response N` columns, `-` for no answer, several choices joined with `; `, matching answers as `stem -> choice`. Matching is scored as the share of correct pairs; essays carry no score in this report and are left out (a note says so). A student's last attempt in the file is used.

## Contributing

See [CONTRIBUTING.md](https://github.com/tarisoy/quizbridge/blob/main/CONTRIBUTING.md). Security issues: [SECURITY.md](https://github.com/tarisoy/quizbridge/blob/main/SECURITY.md).

## License

MIT. Example questions in this repository are written for the project; do not add question banks you do not have the rights to share.
