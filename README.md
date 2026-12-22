# quizbridge

[![CI](https://github.com/tarisoy/quizbridge/actions/workflows/ci.yml/badge.svg)](https://github.com/tarisoy/quizbridge/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/tarisoy/quizbridge/blob/main/LICENSE) ![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)

**A teacher's questions should outlive the system they were typed into.** quizbridge moves quiz questions between Moodle, Canvas, plain text and AI-written JSON, tells you what does not fit instead of dropping it silently, and shows what gives an answer away before students see it.

Three ways to use it:

- **In the browser:** the [web page](https://tarisoy.github.io/quizbridge/) for people who do not use a command line. The conversion runs inside the page, so the file never leaves the computer.
- **On the command line:** see below.
- **From Python:** `from quizbridge import validate_bank, review_bank`.

> Status: early development (0.3). What we write is imported into a real Moodle for every change, and what Canvas's own exporter code writes is read by us, with random questions each. Of 26,932 questions in 292 real files from public repositories, 87.2% come through intact; [what stops the others](https://github.com/tarisoy/quizbridge/blob/main/docs/real-files.md) is mostly cloze questions. Pictures come along from Moodle XML, **but not yet from Canvas files**. Not tried on a live Canvas yet; see [docs/PROGRESS.md](https://github.com/tarisoy/quizbridge/blob/main/docs/PROGRESS.md). Real (anonymised) files that break it are the most useful contribution. Where this is going: [ROADMAP.md](https://github.com/tarisoy/quizbridge/blob/main/ROADMAP.md).

## Quick start

```bash
pip install quizbridge
```

Save this as `quiz.gift`:

```
::capital::What is the capital of Australia? {=Canberra ~Sydney#The largest city, not the capital. ~Perth}

::primes::Which are prime? {~%50%2 ~%50%3 ~%0%4}
```

Then turn it into a file for Moodle's question import, or into JSON to edit and check:

```console
$ quizbridge convert quiz.gift quiz.xml
quiz.gift -> quiz.xml: 2 questions
$ quizbridge convert quiz.gift quiz.json
quiz.gift -> quiz.json: 2 questions
$ quizbridge validate quiz.json
quiz.json: ok
```

A question with two right answers where only one is allowed, a repeated id or a missing field is reported with its place in the file, and nothing is written.

## Why

Every LMS speaks a slightly different quiz format: Canvas QTI 1.2, QTI 2.1/3.0, Moodle XML, GIFT, Markdown-based text formats, and the JSON that AI tools produce. Most existing converters handle one direction for one LMS. quizbridge reads each format into **one open, validated schema** and writes from it — the pandoc model, for assessments. With one format per side, every new reader reaches all the writers at once.

| Format | Read | Write |
|---|---|---|
| JSON (the common schema) | yes | yes |
| GIFT | yes | yes |
| Moodle XML | yes | yes |
| text2qti Markdown | yes | yes, except matching |
| Canvas Classic Quizzes, QTI 1.2 (`.zip`, `.qti.xml`; course exports `.imscc`) | yes | yes |
| QTI 2.1 / 3.0 | planned | planned |

## Question types

`single_choice`, `multiple_choice`, `true_false`, `short_answer`, `numerical`, `matching`, `essay`

The schema is in [`src/quizbridge/schema/question-bank.schema.json`](https://github.com/tarisoy/quizbridge/blob/main/src/quizbridge/schema/question-bank.schema.json); a 20-question example covering every type is in [`examples/sample-bank.json`](https://github.com/tarisoy/quizbridge/blob/main/examples/sample-bank.json).

## Usage

The file extensions choose the formats. To try it with the example files, clone the repository:

```bash
git clone https://github.com/tarisoy/quizbridge && cd quizbridge
quizbridge validate examples/sample-bank.json
quizbridge review examples/ai-draft.json
quizbridge convert examples/sample-bank.json bank.gift   # JSON -> GIFT
quizbridge convert bank.gift bank.json                   # GIFT -> JSON
quizbridge convert bank.gift bank.xml                    # GIFT -> Moodle XML
quizbridge convert bank.xml quiz.qti.xml                 # Moodle XML -> Canvas QTI 1.2 assessment XML
quizbridge convert bank.xml quiz.zip                     # Moodle XML -> Canvas import package (Classic Quizzes)
quizbridge convert examples/ai-draft.json draft.md       # JSON -> text2qti Markdown
quizbridge convert canvas_export.zip bank.xml            # Canvas quiz export -> Moodle XML
quizbridge convert export.xml bank.json --skip-unsupported   # leave out cloze, drag-and-drop, ...; lists each one
```

### What each format keeps

- **Moodle XML** stores ids, points, tags, case sensitivity and grader info natively.
- **GIFT:** ids and tags are written as `// [id:...] [tag:...]`, which Moodle imports; points, case sensitivity and a few other fields have no syntax and go in a `// @quizbridge {...}` comment line that Moodle ignores, so a quizbridge → GIFT → quizbridge round trip loses nothing.
- **Partial credit:** choices and answers worth only part of the credit are not treated as correct; their weight is kept in `metadata.partial_credit` and written back to GIFT and Moodle XML, as are the weights of multiple-answer questions that do not use the default (right choices share 100%, wrong ones share −100%) and minus points in single-choice questions. Markdown and Canvas have no place for such weights; `convert` says so when it happens.
- **Markdown** follows [text2qti](https://github.com/gpoore/text2qti) syntax; text2qti has no matching questions, so those are rejected when writing `.md`.
- **Canvas, writing:** follows the structure text2qti generates, and Canvas's own exporter for matching questions; `.zip` adds the manifest and Canvas quiz settings (unpublished quiz, one attempt). It renders Markdown to HTML; tags, shuffling, case sensitivity and grader notes have no place in it. Not tested on a live import yet.
- **Canvas, reading:** quiz exports, question banks and course exports of Classic Quizzes; several quizzes become one bank with the quiz title as a tag. Formula, fill-in-several-blanks, drop-down and file upload questions are not supported (`--skip-unsupported` lists them). Texts keep their HTML where they need it.

`tools/check_moodle_live.py` imports the sample bank and 500 random questions into an installed Moodle and answers each one there. `tools/check_moodle.py` writes 3,000 random questions and compares them with what Moodle's own importer classes read. `tools/check_canvas.py` goes the other way: Canvas's own exporter code writes about 1,900 questions, and we compare what we read.

### From Python

```python
from quizbridge import review_bank, validate_bank
errors = validate_bank(bank_dict)   # [] when valid
findings = review_bank(bank_dict)   # [{"rule": ..., "message": ..., "questions": [...]}]
```

## Questions from an AI tool

`validate` says whether a file is well formed. `review` looks for flaws that let students guess the answer or that make the key wrong, which are common in questions written by chatbots (and by people in a hurry):

```console
$ quizbridge review examples/ai-draft.json
half: choices b and c say the same, but only one is marked correct [same-answer-right-and-wrong]
erosion: the correct choice is much longer than the others (89 against at most 11 characters) [longest-is-correct]
...
moon: asks for the exception without emphasis; write the word in bold or capitals [unmarked-negative]
...
price-elastic, half, erosion, compost, moon, ...: the correct answer is choice number 2 in 8 of 9 single-choice questions; turn on shuffling or reorder the choices [position-pattern]
examples/ai-draft.json: 11 thing(s) to look at in 10 questions
```

It works on every format quizbridge reads. In the first line, 1/4 and 0.25 are the same number. Patterns over the whole bank (the longest choice, the position, true or false) are reported only when chance alone would produce them less than 1% of the time. The rules are fixed and run on your computer; no AI is involved, and **it cannot tell whether an answer is right**. [From a chatbot to Moodle or Canvas](https://github.com/tarisoy/quizbridge/blob/main/docs/ai-questions.md) has a prompt to paste and the steps.

The rules are a small, deterministic part of the published item-writing guidelines; [SAQUET](https://arxiv.org/abs/2405.20529) is a research toolkit that covers more of them, with language models. Rules that depend on words know English and Turkish.

## Item analysis

After a quiz, see which questions worked. Give the bank and a response table (CSV: student id, then one column per question id with the chosen option, typed answer, or 0..1 score):

```bash
quizbridge analyze examples/sample-bank.json examples/sample-responses.csv
```

```
40 students, 8 items. Mean total 4.02 (SD 1.75). Cronbach's alpha (KR-20 for 0/1 items) 0.56, standard error of measurement 1.16.
```

| Item | Type | p | r (corrected) | D (27%) | Alpha if deleted | Omitted | Flags |
|---|---|---:|---:|---:|---:|---:|---|
| `sc-capital` | single_choice | 0.70 | 0.21 | 0.45 | 0.55 | 0 |  |
| `sc-derivative` | single_choice | 0.30 | 0.15 | 0.45 | 0.57 | 1 | weak discrimination (r < 0.20) |

(two of the eight rows shown). Per item: difficulty (p), corrected item–total correlation, upper–lower 27% discrimination index, alpha if deleted, omissions and a distractor table; for the test: mean, SD, Cronbach's alpha (= KR-20 for 0/1 items) and the standard error of measurement. Items are flagged with common rules of thumb (very hard/easy, weak or negative discrimination — often a wrong answer key — and distractors nobody picks or that attract strong students). `examples/sample-responses.csv` is simulated data.

### Results from Canvas

From Canvas Classic Quizzes, download the quiz's **Student Analysis** CSV and run:

```bash
quizbridge analyze bank.json student_analysis.csv --from canvas
```

Questions are matched to the bank by their text, answers to choices by their text; each student's last attempt is used, and essay/matching scores come from the points Canvas awarded. The layout was checked against Canvas's source code (escaped commas, skipped questions, anonymous quizzes); it has not been tried on a real export yet.

### Results from Moodle

Open the quiz's **Results → Responses** report (with "Question text" shown, so random questions are matched by text), download it as CSV and run:

```bash
quizbridge analyze bank.xml responses.csv --from moodle
```

The report may be in any language (columns are recognised by their order, true/false by the "Right answer" column, decimal commas are read). The format was checked against Moodle's own source code: `Response N` columns, `-` for no answer, several choices joined with `; `, matching answers as `stem -> choice`. Matching is scored as the share of correct pairs; essays carry no score in this report and are left out (a note says so). A student's last attempt in the file is used.

## Known limits

- Nothing has been tried on a live Canvas site, or on real result exports of Canvas or Moodle.
- Feedback that belongs to one answer of a short-answer or numerical question has no place in Canvas and Markdown files; `convert` says so.
- `*` stands for any text in a Moodle short answer, but not in Canvas; it is copied as it is.
- **Pictures in files that come from Canvas (`.zip`, `.imscc`, QTI) are not carried over**, to any format. The question arrives with a broken picture; `convert` and the web page say how many questions are affected.
- Pictures and other files in Moodle XML are carried over to Moodle XML, Canvas packages (`.zip`) and JSON. GIFT, Markdown and a single `.qti.xml` have no place for them; `convert` says so. That Canvas finds the pictures was checked with its conversion tool and its source code, not on a live site.
- Numerical questions with several accepted answers, cloze, calculated and drag-and-drop questions are not supported. `--skip-unsupported` leaves them out, and broken questions too, names each one, and converts the rest.
- `review` has been tried on our own examples and on the example questions in Moodle's source code, not on a large real bank; how often its findings are useful is not measured.
- Exports of Canvas New Quizzes may differ from what we read; they were not checked.

## Contributing

See [CONTRIBUTING.md](https://github.com/tarisoy/quizbridge/blob/main/CONTRIBUTING.md). Security issues: [SECURITY.md](https://github.com/tarisoy/quizbridge/blob/main/SECURITY.md).

## License

MIT. Example questions in this repository are written for the project; do not add question banks you do not have the rights to share.
