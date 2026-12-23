# Progress log

Working notes so any session can pick up where the last one stopped. Newest first.

## 2026-12-23 — four users (branch `four-users`)

Done:
- Four roles tried the program end to end: a Moodle teacher, a Canvas user, somebody with a chatbot's quiz, a lecturer with results. 20 faults, all fixed; one test each in `tests/test_four_users.py`.
- New `markup.py`: every text in a bank is Markdown; the module turns Moodle's other three formats and Canvas HTML into it, and Markdown into HTML.
- Compared what Moodle shows before and after `convert` on 12,823 real questions: 256 differed with 0.3.0, 3 do now (docs/real-files.md).

Known gaps:
- Formulas between single `$` stay as they are for Moodle; `convert` says so.
- Not tried: a live Canvas.

## 2026-12-22 — other languages (branch `neutral-examples`), released as 0.3.1

- 40 languages, all seven question types, three times 4,040 questions written to six formats and read again: the texts are the same (in Canvas files apart from the HTML around them). Real sentences from Universal Dependencies treebanks for 36 of the languages, short sentences of our own for Bengali, Filipino, Malay and Swahili; not kept here.
- Moodle's result file in 21 translations (words from its language packs, `projectestac/moodle-langpacks`), with and without question texts and right answers: the same table as in English. Without the right answers, true/false questions in other languages are refused with a message, as before.
- Known gaps: the web page and all messages are in English. The rules of `review` that depend on words ("all of the above", "not") know English and Turkish only. How often the new rule for Chinese, Japanese, Thai and Korean is wrong is not measured: no real files in these languages at hand.

## 2026-12-22 — whole program tried again (branch `audit-0.3.1`)

Done:
- Every command of the README and the guide run; all 278 real files read, reviewed, written to the six formats and read again; 1,112 randomly damaged copies: no crash.
- Seven faults found with files as people save them (Excel tables, other encodings, control characters, Windows output), each with a test in `tests/test_other_files.py`.
- CI runs the tests on Windows too.

Known gaps:
- 4,000 questions take about 10 seconds; most of it is the check against the schema.
- Reports of Canvas and Moodle that Excel saved again were tried with our own fixtures only.

## Working agreement

- The repository owner directs the project and approves; an AI coding agent (Claude) does the implementation.
- Feature work happens on branches. Merging to `main`, tagging releases, publishing to PyPI and replying to issues each need the owner's explicit yes.
- Example questions must be original. No third-party question banks.
- Every change is tied to a pass/fail check (tests, round-trip, real LMS import).
- Since 0.3.0 (2026-12-22): no new features, cloze included, until somebody from outside reports a problem. Only bug and security fixes.

## 2026-12-22 — 0.3.0: pictures (branches `pictures`, `release-0.3.0`)

- New `attachments.py`; questions have an optional `files` list, texts keep `@@PLUGINFILE@@/name`. Moodle XML: read from every text, written next to the text that shows them. Canvas package: `images/` in the zip, listed in the manifest, addressed as `%24IMS-CC-FILEBASE%24/images/name` like text2qti does.
- Moodle drops `& < > " ' : |` and others from file names, so those become `_` in the name and in the text (found by the live check, not by reading).
- Real files: 3,361 of 3,371 questions with files are intact (the other 10 have no right answer). See [real-files.md](real-files.md).
- Known gaps: pictures in Canvas files are not read; not tried on a live Canvas.

## 2026-12-22 — 0.2.1 (branch `answer-feedback`)

- Feedback for single answers of short-answer and numerical questions is kept: `answer_notes()` / `keep_notes()` in `gift.py`, in the metadata as `answer_feedback` and `wrong_answers`. Checked in a real Moodle with 500 random questions. All 43 questions of the real files that lost it are intact.
- The web page says how the 292 files went.

## 2026-12-22 — Real files and a real Moodle (branch `real-files`)

- 292 files from 44 public repositories: [real-files.md](real-files.md). The most frequent fault (37 files) was one broken question failing the file: `_set_aside()` in `files.py`, wording in `PROBLEMS` in `validate.py`.
- CI job `moodle-live` installs Moodle 5.1 with PostgreSQL; `tools/moodle_live.php` imports files with `importprocess()` and answers every question in the question engine.
- `release.yml` starts `pages.yml` on `main`: the `github-pages` environment refuses tags. Tried from a branch: the page was deployed. The first real use is the next release.
- Known gaps: pictures; cloze; weights such as 33% that Moodle does not know; Canvas files with scores other than 100 (one author).

## 2026-12-22 — 0.2.0 (branch `release-0.2.0`)

- The web page is online: https://tarisoy.github.io/quizbridge/ (Settings > Pages > Source: GitHub Actions is set). Tried there: a Moodle XML sample to a Canvas package, and questions written by Canvas's exporter code to Moodle XML, both pasted as text.

## 2026-12-22 — For people without a command line (branch `for-everyone`)

- Purpose written down in `ROADMAP.md`; the web page and the Canvas reader follow from it.
- `canvas_read.py`: written from `lib/cc/qti/qti_items.rb` and `qti_generator.rb` of instructure/canvas-lms. `tools/check_canvas.py` + `tools/canvas_export.rb` run that exporter file itself (Ruby, small stand-ins for Rails and the builder gem) on the sample bank and about 1,900 random questions: 0 differences. The package layout is only covered by hand-made test files.
- `files.py`: reading and writing by file name, shared by the command line and the web page.
- `web/index.html`: Pyodide from jsDelivr, our wheel and Markdown's next to the page (`tools/build_site.py`); `tools/check_site.py` uses it in Chrome (example, every download read back, pasted text, an error, phone width, nothing sent).
- `pages.yml` publishes the page with a release. Needs the owner: Settings > Pages > Source: GitHub Actions.
- Known gaps: no real export tried; New Quizzes exports not checked; images not carried over.

## 2026-12-22 — Question review (branch `question-review`)

- 0.1.0 is released (PyPI, GitHub).
- `review.py` / `quizbridge review`: rules per question and three patterns over the bank (exact binomial tails, reported below 1%; in 300 random banks of 30 questions under 4% showed any). Kept conservative on purpose: case and punctuation count as differences (CO/Co, commas in grammar questions), `1,000` is not read as 1.
- Tried on Moodle's `examples.txt` and importer fixtures: only repeated questions reported, and they are repeated. The sample bank is clean; `examples/ai-draft.json` has planted flaws.
- `docs/ai-questions.md`: the JSON in the prompt is checked by a test.
- Known gaps: precision and recall on real or AI-written banks not measured; word rules only English and Turkish; near-duplicate questions are not found.

## 2026-12-22 — Ready for 0.1.0 (branch `release-0.1.0`)

- Answer weights survive GIFT and Moodle XML: `choice_weights()` / `uneven_weights()` in `gift.py`; `tools/check_moodle.py` compares every weight. Found by converting a Moodle question with 0% for wrong choices: it came out with −100%. Kept weights are ignored when they contradict the key (`correct` edited afterwards).
- PyPI pending publisher registered by the owner's account `tarisoy` (workflow `release.yml`, environment `pypi`). CI job `package` builds, checks and installs the wheel. `release.yml` stops when the tag and the package version differ.
- Next: owner approves tag `v0.1.0`.

## 2026-12-21 — Correctness round (branch `correctness-round`)

Method: probe every module for wrong results, confirm each against the source code of Moodle or Canvas, then fix with a test that fails on the old code. See CHANGELOG for the list.

- `tools/check_moodle.py` + `tools/moodle_import.php`: run Moodle's real `qformat_gift` / `qformat_xml` classes (PHP, small stand-ins for the rest of Moodle) on the sample bank and 3000 random questions; 0 differences on MOODLE_501_STABLE and main. New CI job `moodle`. Covers parsing, not saving to a Moodle database.
- Moodle's `examples.txt` was read by both importers: same result except partial credit (kept in metadata on purpose) and two numerical questions with several accepted answers (reported as unsupported).
- Canvas Student Analysis reader rewritten from `student_analysis.rb` in instructure/canvas-lms (read only; no code copied).
- `tests/test_round_trip_random.py`: seeded random round trips for GIFT, Moodle XML, Markdown.

Known gaps:
- Moodle accepts only certain answer weights: a multiple-answer question with more than 10 right (or 10 wrong) choices is refused by its importer.
- Numerical questions with several accepted answers have no place in the schema.
- Canvas import still untested on a live site.

## 2026-12-20 — account renamed to `tarisoy`

- Owner renamed the GitHub account from `quizbridge` to `tarisoy`; the project now lives at `tarisoy/quizbridge`. Old URLs redirect, but the old name is free for others to take, so all links were updated: README, CONTRIBUTING, SECURITY, `project.urls`, the schema `$id`, and the release workflow comment.

## 2026-12-20 — Open-source readiness (branch `oss-readiness`)

- Repository is public. Added CONTRIBUTING, SECURITY, CHANGELOG, issue and PR templates, Dependabot (actions + pip), README badges and install-from-GitHub instructions, AGENTS.md.
- `release.yml`: builds sdist + wheel and publishes to PyPI with trusted publishing, only when a `v*` tag is pushed. Not run yet: needs the owner to register the project on PyPI (pending publisher) and approve the first tag.
- Owner to set in repository settings: description, topics, private vulnerability reporting.

## 2026-12-19 — Moodle results for item analysis (branch `moodle-results`)

Done:
- `read_moodle_responses()`; `quizbridge analyze BANK EXPORT.csv --from moodle`.
- Format verified in Moodle's source (main, 6.0dev): headers `Question N` / `Response N` / `Right answer N` (lang strings `questionx`, `responsex`, `rightanswerx`), `-` when there is no response, multichoice answers joined with `"; "`, matching as `stem -> choice; ...`, true/false as `True`/`False`.
- Questions matched by text when `Question N` columns are present (works for random questions), else by position. Numerical answers lose a trailing unit. Matching scored as share of correct pairs. Essays left out with a note. Student id: Email address / ID number / Username, else the first two columns; last attempt in the file wins.
- CI moved to current action versions (checkout/setup-python v7). 59 tests.

Known gaps:
- Not tried on a real download. Non-English Moodle sites translate the headers and True/False.

## 2026-12-19 — Canvas results for item analysis (branch `lms-results`)

Done:
- `quizbridge.lms_results.read_canvas_student_analysis()`; `quizbridge analyze BANK EXPORT.csv --from canvas`.
- Layout from university guides (UBC, UNCO, U of Toronto): 8 student columns, then `<id>: <question text>` + points-possible column pairs, summary columns. Questions matched by normalised text (HTML stripped, bank Markdown rendered first), choices by text, last attempt per student, essay/matching scored as points earned / possible.
- Errors for unknown questions and answers that match no choice. 56 tests.

Known gaps:
- Not tried on a real export: separator for several chosen answers (comma assumed), blank answers, New Quizzes exports.

## 2026-12-19 — Item analysis (branch `item-analysis`)

Done:
- `quizbridge.item_analysis` + `quizbridge analyze BANK RESPONSES.csv [--format json]` (bank in any readable format).
- Scoring per type against the key (choice ids, `a;c` sets, true/false, short answers with case rule, numerical tolerance, 0..1 scores for matching/essay); empty = omitted.
- Item: p, corrected item–total r, D index (Kelley 27% groups), alpha if deleted, distractor shares overall/upper/lower; test: mean, SD, alpha (population variances, so alpha = KR-20 exactly for 0/1 items), SEM. Rule-of-thumb flags.
- `examples/sample-responses.csv`: 40 simulated students (Rasch model, seed 2026).
- Checks: r against `scipy.stats.pearsonr`, alpha against the KR-20 formula, D against a direct computation, a deliberately wrong key gives negative discrimination. 53 tests.

Known gaps:
- Response tables are our own CSV; Moodle/Canvas result exports are not read yet.
- Ties at the 27% cut are broken by input order. No IRT.

## 2026-12-19 — Canvas .zip package (branch `canvas-package`)

Done:
- `write_canvas_package()`; CLI writes `.zip`. Layout follows text2qti `qti.py`: `imsmanifest.xml`, empty `non_cc_assessments/`, `<id>/assessment_meta.xml`, `<id>/<id>.xml`.
- Manifest and Canvas `assessment_meta.xml` (cccv1p0) built with the same elements and fixed values as text2qti's templates (read from text2qti `xml_imsmanifest.py` / `xml_assessment_meta.py`, own implementation). Quiz is imported unpublished, one attempt, points = sum of question points.
- Identifiers derive from a hash of the bank title and question ids, so the same bank gives the same package.
- 46 tests pass.

Known gaps:
- Not yet imported into a live Canvas. No images. Quiz options (shuffle, one question at a time, ...) use defaults.

## 2026-12-19 — Canvas QTI 1.2 assessment writer (branch `canvas-qti`)

Done:
- `quizbridge.canvas_qti.write_canvas_qti()`; CLI writes `*.qti.xml`. New dependency: `markdown` (question text is rendered to HTML).
- Structure follows text2qti's `xml_assessment.py` (BSD-3), which the owner shared: Canvas question types, `points_possible` / `original_answer_ids` / `assessment_question_identifierref` metadata, `SCORE` response processing (all-or-nothing `and`/`not` for multiple answers; exact-or-range `or` for numerical), `general_fb` / `correct_fb` / `general_incorrect_fb` / `<choice>_fb` feedback. Own implementation with ElementTree, no copied code.
- 45 tests pass.

Known gaps:
- Only the assessment XML (the .zip package followed in `canvas-package`).
- Matching questions raise `CanvasQTIError` (text2qti has no matching output to compare with).
- Not written: tags, metadata, grader_info, case_sensitive, shuffle. LaTeX `$...$` is left as text (Canvas uses its own equation images).
- Not yet imported into a live Canvas.

## 2026-12-18 — text2qti Markdown reader/writer (branch `markdown-format`)

Done:
- `quizbridge.markdown`: `read_markdown()` / `write_markdown()`; CLI extension `.md`.
- text2qti syntax: `Quiz title:`, `Title:`, `Points:`, numbered questions, `a)`/`*a)`, `[ ]`/`[*]`, `*` short answers, `=` numerical (exact, `+-` margin, `%` margin, `[lo, hi]` range), `____` essay, `...`/`+`/`-` feedback, `%` and COMMENT blocks, indented continuation lines.
- True/false is written as a two-choice question (text2qti has no T/F type) and restored via `% @quizbridge` meta.
- Writer rejects matching questions and points that are not whole or half numbers (text2qti limits).
- 36 tests pass.

Known gaps:
- Output not yet run through text2qti itself (not installable in this environment).
- Question groups, text regions and file-upload questions raise `MarkdownError`; quiz-level options are ignored.
- Numeric ranges and % margins are converted to answer ± tolerance.

## 2026-12-18 — Moodle XML reader/writer (branch `moodle-xml`)

Done:
- `quizbridge.moodle_xml`: `read_moodle_xml()` / `write_moodle_xml()`; CLI extension `.xml`.
- Native mapping: idnumber ↔ id, name ↔ title, defaultgrade ↔ points (1 = default, not stored), tags, usecase, shuffleanswers (choice questions only), correct/incorrect/general feedback, graderinfo, matching distractors as empty subquestions. Free `metadata`, non-default choice ids and bank title/language go in `<!-- quizbridge {...} -->` comments ("--" escaped).
- Lossless round trip, stable output, GIFT → XML → JSON equals the sample; Moodle-export-style fixture with HTML text, categories and partial credit.
- 25 tests pass.

Known gaps:
- Not yet imported into a live Moodle.
- Unsupported Moodle types (cloze, calculated, ddwtos, description, ...) raise `MoodleXMLError`.
- Short-answer answers with partial credit are read as fully correct; partially correct multiple-choice weights become plain correct/incorrect.
- HTML question text is stored as-is (Markdown allows inline HTML).

## 2026-12-18 — GIFT reader/writer (branch `gift-format`)

Done:
- `quizbridge.gift`: `read_gift()` / `write_gift()`; CLI `quizbridge convert SRC DST` (by extension: .json, .gift).
- Lossless round trip via `// @quizbridge {...}` meta comments; writer output is stable (write → read → write is identical).
- Reads Moodle-style GIFT without meta: titles, `$CATEGORY` lines, per-answer and general feedback, `%weight%` partial credit, T/F feedback, numerical tolerance, matching, essay, escapes.
- 16 tests pass.

Known gaps:
- Not yet imported into a live Moodle (needs the owner's sign-in or a sandbox).
- Multiple-choice weights use 100/k and -100/(n-k); confirm Moodle accepts e.g. 33.33333.
- Missing-word format and numeric ranges (`{#1..5}`, multiple numeric answers) raise `GiftError`.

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
1. Check the Canvas and Moodle readers on real (anonymised) exports; translated Moodle headers (e.g. Turkish).
2. Import test of the .zip on a real Canvas.
3. Check `.md` output with text2qti.
4. Live import test of GIFT and Moodle XML on a real Moodle.
