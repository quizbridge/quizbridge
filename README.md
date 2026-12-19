# quizbridge

[![CI](https://github.com/quizbridge/quizbridge/actions/workflows/ci.yml/badge.svg)](https://github.com/quizbridge/quizbridge/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) ![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)

Move quiz question banks between learning management systems without losing questions, and check them before you import.

> Status: early development (0.0.x), not on PyPI yet. Works and is tested: common schema and validator; GIFT, Moodle XML and text2qti Markdown in both directions; Canvas QTI 1.2 (.zip) out; item analysis from CSV, Canvas and Moodle result exports. Not yet tried on live Moodle/Canvas imports — see [docs/PROGRESS.md](docs/PROGRESS.md). Real (anonymised) files that break it are the most useful contribution.

## Why

Every LMS speaks a slightly different quiz format: Canvas QTI 1.2, QTI 2.1/3.0, Moodle XML, GIFT, Markdown-based text formats, and the JSON that AI tools produce. Most existing converters handle one direction for one LMS. quizbridge reads every format into **one open, validated schema** and writes any format back out — the pandoc model, for assessments.

Planned:

- Readers and writers: Markdown (text2qti-compatible), Moodle XML, GIFT, Canvas QTI 1.2, QTI 2.1 / 3.0
- Round-trip tests for every format, plus import checks against real LMS instances
- A JSON Schema that language models can target directly
- Item analysis from LMS result exports (difficulty, discrimination, distractor analysis, reliability)

## Question types

`single_choice`, `multiple_choice`, `true_false`, `short_answer`, `numerical`, `matching`, `essay`

The schema is in [`src/quizbridge/schema/question-bank.schema.json`](src/quizbridge/schema/question-bank.schema.json); a 20-question example covering every type is in [`examples/sample-bank.json`](examples/sample-bank.json).

## Usage

```bash
pip install git+https://github.com/quizbridge/quizbridge
quizbridge validate examples/sample-bank.json
quizbridge convert examples/sample-bank.json bank.gift   # JSON -> GIFT
quizbridge convert bank.gift bank.json                   # GIFT -> JSON
quizbridge convert bank.gift bank.xml                    # GIFT -> Moodle XML
quizbridge convert bank.xml bank.md                      # Moodle XML -> text2qti Markdown
quizbridge convert bank.md quiz.qti.xml                  # -> Canvas QTI 1.2 assessment XML
quizbridge convert bank.md quiz.zip                      # -> Canvas import package (Classic Quizzes)
```

Moodle XML stores ids, points, tags, case sensitivity and grader info natively. GIFT has no syntax for question ids, points, tags and a few other fields. quizbridge keeps them in a `// @quizbridge {...}` comment line (Moodle ignores comments), so a quizbridge → GIFT → quizbridge round trip loses nothing. The Markdown format follows [text2qti](https://github.com/gpoore/text2qti) syntax; text2qti has no matching questions, so those are rejected when writing `.md`. The Canvas QTI writer follows the structure text2qti generates; `.zip` adds the manifest and Canvas quiz settings (unpublished quiz, one attempt). It renders Markdown to HTML and does not support matching questions yet. None of the formats has been tested on a live LMS import yet; the GIFT "missing word" format (answer block in the middle of the text) is not supported yet.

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

Questions are matched to the bank by their text, answers to choices by their text; each student's last attempt is used, and essay/matching scores come from the points Canvas awarded. This reader follows the documented column layout but has not been tried on a real export yet.

From Moodle, open the quiz's **Results → Responses** report (with "Question text" shown, so random questions are matched by text), download it as CSV and run:

```bash
quizbridge analyze bank.xml responses.csv --from moodle
```

The format was checked against Moodle's own source code: `Response N` columns, `-` for no answer, several choices joined with `; `, matching answers as `stem -> choice`. Matching is scored as the share of correct pairs; essays carry no score in this report and are left out (a note says so). A student's last attempt in the file is used.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).

## License

MIT. Example questions in this repository are written for the project; do not add question banks you do not have the rights to share.
