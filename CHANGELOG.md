# Changelog

All notable changes are listed here. The project follows [Semantic Versioning](https://semver.org/).

## 0.2.0

- Added: Canvas can be read: quiz exports (`.zip`), course exports (`.imscc`) and single QTI files. Checked in CI against Canvas's own exporter code.
- Added: a [web page](https://tarisoy.github.io/quizbridge/) that converts and checks files in the browser, without uploading them. Tested in CI in a real browser.
- Added: matching questions in Canvas files.
- Added: `.txt` files are recognised by their content (Moodle saves GIFT as `.txt`), and `.xml` files as Moodle or Canvas; a ``` fence around pasted chatbot output is ignored.
- Added: `quizbridge review` points out questions with writing flaws: the same answer marked right and wrong, a correct choice that is much longer or already in the question, "all of the above", an unmarked "not", repeated questions, and patterns in the key over the whole bank. `review_bank()` from Python.
- Added: [docs/ai-questions.md](docs/ai-questions.md), a prompt and the steps from a chatbot to a Moodle or Canvas import file; `examples/ai-draft.json`.

## 0.1.0

First release on PyPI. See [docs/PROGRESS.md](docs/PROGRESS.md) for details and known gaps.

- Fixed: converting Moodle to Moodle changed the scoring: a multiple-answer question without a penalty for wrong choices (0%) came out with one (up to −100%), and partial credit was dropped. The weights are now kept and written back.
- Fixed: a half-right choice (`~%50%` in GIFT, `fraction="50"` in Moodle XML) was read as a correct answer.
- Fixed: `3,14` in a Moodle export was scored as 3; one non-numeric answer or one skipped Canvas question stopped the whole analysis; all students of an anonymous Canvas quiz were counted as one; choices containing `,` or `; ` were not recognised.
- Fixed: an unknown choice id in a response table was silently scored 0 (now an error); upper/lower groups depended on row order when totals were tied.
- Fixed: line breaks next to HTML tags were lost when Moodle read our XML; blank lines were lost in Markdown; feedback of short-answer, numerical and essay questions was dropped in Moodle XML.
- Added: GIFT missing-word format, numerical ranges, Moodle ids and tags; `convert --skip-unsupported`; a note when questions use files stored in Moodle, which are not carried over; Moodle reports in any language.
- Added: CI check of GIFT and Moodle XML output against Moodle's own importer code.
- Common question schema (7 types) and validator.
- Readers and writers: GIFT, Moodle XML, text2qti Markdown; writers: Canvas QTI 1.2 XML and Canvas .zip package.
- Item analysis: difficulty, discrimination, distractors, alpha/KR-20, SEM; from CSV, Canvas Student Analysis and Moodle Responses exports.
