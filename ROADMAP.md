# Where quizbridge is going

**Purpose:** a teacher's questions should outlive the system they were typed into.

Schools change their learning system, teachers change schools, and years of questions stay behind in a format the next system cannot read. Chatbots now add questions that look finished and are not.

## What it has to be best at

1. **Losing nothing silently.** Every question that cannot be converted, and every detail that has no place in the other format, is named. This matters more than supporting one more format.
2. **Being right about the formats.** Checked against the code of the learning systems themselves, not against our reading of a specification.
3. **Being usable by the person who has the problem.** That is a teacher with a file, not a developer: a web page, no account, no upload.

## How we know it works

- A real export from a school converts without help, and the teacher finds every question in the new system.
- People open issues with files that break it, and those files become tests.
- Other tools use the schema or the library instead of writing their own converter.

Stars and downloads are not on this list.

## Next

1. People: teachers who try it with their own files. ([292 public files](docs/real-files.md) and a real Moodle are done; a live Canvas is not.)
2. Images: carry them over inside Moodle XML and Canvas packages. Today they are only counted.
3. QTI 2.1 / 3.0 (Canvas New Quizzes, Inspera, TAO and national exam systems).
4. The web page in more languages, starting with Turkish and Spanish.
5. Blackboard and Brightspace, once somebody who uses them can test.

## Not planned

Running quizzes, storing questions on a server, generating questions, or judging whether an answer is right.
