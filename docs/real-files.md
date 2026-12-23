# Tried on real files

On 2026-12-22 we read 292 quiz files with 26,932 questions from 44 public repositories. Teachers and course authors wrote
them, or generated them with their own scripts; none of them is ours. The files are not copied here.

**A question counts as intact** when Moodle's own importer understands our copy exactly as it understands the original: type,
text, answers, weights, feedback, pairs (white space aside). Files from Canvas and text2qti, which Moodle cannot read, count when
they are the same after being written as a Canvas package and read again. 163 GIFT questions are counted as intact although Moodle
shows them without a text: their authors put the whole question between the `::` marks, and we use that as the text.
A question with pictures or other files counts only when, besides that, every file is in our copy byte for byte, next to the same text.

| Format | Files | Questions | Intact with 0.2.0 | Intact with 0.2.1 | Intact with 0.3.0 |
|---|---:|---:|---:|---:|---:|
| Moodle XML | 137 | 17,481 | 8,459 (48%) | 10,812 (62%) | 14,173 (81%) |
| GIFT | 119 | 8,535 | 7,503 (88%) | 8,463 (99%) | 8,463 (99%) |
| Canvas QTI 1.2 | 23 | 776 | 706 (91%) | 706 (91%) | 706 (91%) |
| text2qti Markdown | 13 | 140 | 140 (100%) | 140 (100%) | 140 (100%) |
| **All** | **292** | **26,932** | **16,808 (62.4%)** | **20,121 (74.7%)** | **23,482 (87.2%)** |

One repository holds 13,000 of the questions (100 variants of each) and another 6,205. The average of the 44 repositories, each
counted once, went from 69.6% to 83.8% and, with pictures, 88.4%.

## What was in the way

| Questions | Files | Repositories | Reason | Now |
|---:|---:|---:|---|---|
| 3,196 | 37 | 12 | one broken question cost the whole file | fixed: that question is named and left out |
| 3,209 | 28 | 6 | cloze, calculated and other types that are not supported | listed, left out |
| 3,359 | 19 | 5 | pictures and other files were not carried over | carried over to Moodle XML, Canvas and JSON |
| 462 | 8 | 3 | minus points for a wrong single choice became 0, without a word | fixed |
| 124 | 37 | 14 | broken in the file (no right answer, an empty choice, ...) or scored in a way we do not read | listed, left out |
| 87 | 8 | 4 | the XML is damaged; Moodle cannot read it either | reported |
| 43 | 27 | 9 | feedback of single short and numerical answers was dropped, without a word | fixed; Canvas and Markdown have no place for it, and `convert` says so |

(Rows 2 and 3 grew a little when whole files stopped failing; the numbers are the ones after the fix.)

## Pictures

3,371 questions of supported types have a file: 2,866 a picture, 505 an Excel table (all from one repository). 3,361 are intact
(99.7%); the other 10 have no right answer and are left out with that reason. The 3,359 in the table above are the ones that failed only because of the file.

We opened 3,360 of them in the installed Moodle, in a browser: 2,855 pictures were shown, 505 tables could be downloaded, none was
broken. The last one has its picture in another place than the question text and was only compared byte for byte.

- 6 GIFT questions name a picture on their author's own disk. They are copied as they are and count as intact, and `convert` says that the picture is not there.
- 1,185 cloze questions have pictures too; they are left out with their type.
- For Canvas, its own conversion tool finds a file in the package for each of the 5,110 addresses. A live Canvas was not tried.

## Does Moodle show the same?

The table compares what Moodle stores. On 2026-12-23 we also compared what it shows: 12,823 questions from the 207 files that are
Moodle XML or GIFT and below 4 MB, turned into HTML by Moodle's own code before and after `convert`, for the question, the choices
and the feedback. With 0.3.0, 256 of them (2.0%) looked different: mostly code, `_` and `*`, line breaks and formulas in texts that
are not Markdown. Now 3 do. All three have a tag that is broken in the original (`</p` and `<pCannot`), or the tag `<h1>` as a word in the middle of a sentence.

## Into a real Moodle

Everything that could be read was also imported, as Moodle XML and as GIFT, into an installed Moodle 5.1
(`tools/check_moodle_live.py`): 47,024 questions in 548 imports. Each was compared with the site's database and answered once in
its question engine. 5 differ: two questions, each in both formats, carry weights of 0.33 that Moodle refuses in the original
too, and one text loses a space. The first try was much worse, 4,379, for three reasons that no check against Moodle's source code had shown:

- an id longer than 100 characters stops the whole import with a database error,
- GIFT with a numerical answer 0 is refused as a whole ("no answers found"),
- a numerical answer such as `Inf` stops the import half way.

All three are fixed. The same import with pictures gave the same 5 differences. CI now installs a Moodle for every change.

## How the files were chosen

GitHub's code search for typical lines of each format; repositories with an open licence (no NonCommercial ones); course
material only, no test files of software; at most 12 files per repository (17 for PollQR). The choice was made before looking at any result.

[abalvet/ACE](https://github.com/abalvet/ACE), [andres-merino/MatematicaIII-05-N0051](https://github.com/andres-merino/MatematicaIII-05-N0051), [babash/Babash-NSI-SNT](https://github.com/babash/Babash-NSI-SNT), [balintdecsi/ceu-deep-learning](https://github.com/balintdecsi/ceu-deep-learning), [BooksByGorgo/cpp](https://github.com/BooksByGorgo/cpp), [c4software/bts-sio](https://github.com/c4software/bts-sio), [cyberkhalil/ISSE-1201](https://github.com/cyberkhalil/ISSE-1201), [eugene100hickey/ATU-2026](https://github.com/eugene100hickey/ATU-2026), [Falmouth-Games-Academy/bsc-assignment-briefs](https://github.com/Falmouth-Games-Academy/bsc-assignment-briefs), [FCENA-PUCE/AlgebraLineal-05-N0048](https://github.com/FCENA-PUCE/AlgebraLineal-05-N0048), [FCENA-PUCE/AlgLinealyGeomAnalitica-05-N0068](https://github.com/FCENA-PUCE/AlgLinealyGeomAnalitica-05-N0068), [fsbmat-ufv/RExams](https://github.com/fsbmat-ufv/RExams), [Geobatpo07/Maths-pour-l-Informatique](https://github.com/Geobatpo07/Maths-pour-l-Informatique), [gilberto-sassi/material-didatico](https://github.com/gilberto-sassi/material-didatico), [IFSP-HTO/BancoFisica](https://github.com/IFSP-HTO/BancoFisica), [indraniel/linear-algebra](https://github.com/indraniel/linear-algebra), [it-p-lodz-pl/TUL.Courses](https://github.com/it-p-lodz-pl/TUL.Courses), [JanithThathsara/moodle](https://github.com/JanithThathsara/moodle), [juan-alvarado-uk/UAM](https://github.com/juan-alvarado-uk/UAM), [kgary/ser422asu_public](https://github.com/kgary/ser422asu_public), [kipiek-ksu/term-paper-2021-bohdana-belza](https://github.com/kipiek-ksu/term-paper-2021-bohdana-belza), [MatPomGit/aisd](https://github.com/MatPomGit/aisd), [matteobaccan/CorsoCSS](https://github.com/matteobaccan/CorsoCSS), [matteobaccan/CorsoHTML](https://github.com/matteobaccan/CorsoHTML), [matteobaccan/CorsoJavascript](https://github.com/matteobaccan/CorsoJavascript), [mcroitor/app_containerization](https://github.com/mcroitor/app_containerization), [mcroitor/app_containerization_ro](https://github.com/mcroitor/app_containerization_ro), [moondec/Termodynamika](https://github.com/moondec/Termodynamika), [picuino/test](https://github.com/picuino/test), [PollQR/quiz-library](https://github.com/PollQR/quiz-library), [radiotutor/radiotutor](https://github.com/radiotutor/radiotutor), [ReproNim/module-dataprocessing](https://github.com/ReproNim/module-dataprocessing), [ReproNim/module-FAIR-data](https://github.com/ReproNim/module-FAIR-data), [ReproNim/module-reproducible-basics](https://github.com/ReproNim/module-reproducible-basics), [robfentress/cpacc-practice](https://github.com/robfentress/cpacc-practice), [robfentress/was-practice](https://github.com/robfentress/was-practice), [schcs/AlgebraNotesPt](https://github.com/schcs/AlgebraNotesPt), [sjweston/datasci410](https://github.com/sjweston/datasci410), [skhuang/dsvisual](https://github.com/skhuang/dsvisual), [softservedata/playwright](https://github.com/softservedata/playwright), [TehraniD/Nursing-Science-Education](https://github.com/TehraniD/Nursing-Science-Education), [trevorflahardy/The-Foundations-Resource-Hub](https://github.com/trevorflahardy/The-Foundations-Resource-Hub), [vergissberlin/learning-azure](https://github.com/vergissberlin/learning-azure), [VicdeJuan/DAM](https://github.com/VicdeJuan/DAM)
