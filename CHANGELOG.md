# Changelog

All notable changes are listed here. The project follows [Semantic Versioning](https://semver.org/).

## 0.3.1

Found by going through the whole program again with files as people really save them.

- Fixed: `analyze` stopped with a traceback on response tables that Excel separates with `;` (its default in Turkey, Germany, France and most countries with a decimal comma) or with tabs. Scores such as `0,85` are read.
- Fixed: on Windows, `quizbridge analyze ... > report.md` stopped with a traceback. Redirected output is UTF-8 now.
- Fixed: one control character in a question, such as the line break that PowerPoint puts into copied text, made the written Moodle XML or Canvas file unreadable as a whole.
- Fixed: a text with a line break from Word or PowerPoint, or a title over two lines, was written to text2qti Markdown or GIFT in a way that could not be read back.
- Fixed: XML files in another encoding that they name themselves, and UTF-16 files, can be read. For other files that are not UTF-8, the message says what to do.
- Fixed: `validate` accepts every format that `convert` reads, and a pasted ``` fence.
- Fixed: a target that cannot be written, and a table without question columns, give a message instead of a traceback. `--skip-unsupported` is suggested only when it helps.

Tried in other languages:

- Fixed: Moodle result files in Chinese, Basque and Romanian were not recognised or mixed up ("回答1", "1 erantzuna"), and Italian ones when true/false questions were in them.
- Fixed: recent versions of Moodle write `'-2` for the answer `-2`. Negative numbers were counted as wrong or stopped the analysis.
- Fixed: `review` did not see an answer that is already in the question in Chinese, Japanese, Thai and Korean.
- Fixed: the web page shows questions in Arabic, Hebrew, Persian and Urdu from right to left.
- Changed: the example draft is about general knowledge.

Used as a teacher, a Canvas user, somebody with a chatbot's quiz and a lecturer would, and compared with what Moodle shows for [12,823 real questions](docs/real-files.md#does-moodle-show-the-same):

- Fixed: Moodle has four formats for a text, and all were read as Markdown. `__init__`, `2*3*4`, line breaks and indented code changed or disappeared. Now each format is read as Moodle shows it.
- Fixed: formulas between `\(` and `\)` lost their backslashes on the way to Moodle and to text2qti, and equations of Canvas were dropped. `convert` says when a text has formulas between single `$`, which Moodle does not know.
- Fixed: tables, code blocks and numbered lists reach Canvas as such, not as running text.
- Fixed: numbers such as `1.602e-19` became 0.
- Fixed: a chatbot's whole reply can be read, with the sentences around the JSON. Broken JSON, a formula with single backslashes and a missing mark for the right answer get a message in plain words that names the question.
- Fixed: `convert` says when categories, hints, units, templates and feedback for partly correct answers are left out.
- Fixed: `analyze` mixed up choices that differ only in case or spaces, did not know `*` in a Moodle key, and counted empty rows as students.
- Fixed: one unreadable grade cost the whole Moodle XML file; damaged, encrypted and oversized packages give a message.

## 0.3.0

- Added: pictures and other files inside Moodle XML questions are carried over to Moodle XML, Canvas packages (`.zip`) and JSON (`files` in a question: name and base64 data). `convert` says when a format has no place for them, and when a text shows a file that the source does not contain, or a picture on the author's own disk.
- Fixed: the same bank now gives the same Canvas package, byte for byte, whatever the time of day.
- Not yet: pictures in files that come from Canvas are still left behind; `convert` and the web page say so.

## 0.2.1

Found by trying [292 real files](docs/real-files.md) and by importing into a real Moodle.

- Fixed: one broken question no longer costs the whole file. It is treated like an unsupported one: named, with the reason in plain words, and left out with `--skip-unsupported` and on the web page. `review` looks at the rest.
- Fixed: minus points for a wrong choice in a single-choice question became 0 without a word.
- Fixed: Moodle stopped the whole import when an id had more than 100 characters, when a GIFT question had the numerical answer 0, or when a numerical answer was not a number.
- Fixed: a GIFT question that stands entirely between the `::` marks was read as having no text; a short answer listed twice made the file invalid.
- Fixed: feedback for single answers of short-answer and numerical questions was dropped without a word. It is kept in Moodle XML and GIFT; for Canvas and Markdown, `convert` says that it has no place.
- Changed: the web page shows the text of the choices and pairs, not only the letters.
- Changed: a release now updates the web page by itself.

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
