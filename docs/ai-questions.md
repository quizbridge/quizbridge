# Questions written by an AI tool

Chatbots write quiz questions quickly, but the result is text, not a file your LMS can import, and it has typical flaws: the longest choice is the right one, two choices say the same, the right answer is nearly always B. This page goes from a chat to an import file, with a check in between.

## 1. Ask for the format

Paste this into the chat, with your own topic in the first line:

````text
Write 10 quiz questions about <topic> for <audience>.
Answer with one JSON object only, no other text, in exactly this form:

{
  "schema_version": "0.1",
  "title": "<title of the quiz>",
  "language": "en",
  "questions": [
    {"id": "q1", "type": "single_choice", "stem": "...", "shuffle": true,
     "choices": [
       {"id": "a", "text": "...", "correct": false, "feedback": "why this is wrong"},
       {"id": "b", "text": "...", "correct": true},
       {"id": "c", "text": "...", "correct": false}]},
    {"id": "q2", "type": "true_false", "stem": "...", "answer": false},
    {"id": "q3", "type": "short_answer", "stem": "...", "answers": ["...", "another accepted spelling"]},
    {"id": "q4", "type": "numerical", "stem": "...", "answer": 3.14, "tolerance": 0.01}
  ]
}

Rules: exactly one correct choice in single_choice; choices of similar length and detail;
no "all of the above" or "none of the above"; if a question asks for the exception, write **not** in bold;
a mix of true and false answers; do not repeat the answer in the question;
formulas in LaTeX between \\( and \\), with every backslash doubled as JSON needs it: "\\(\\frac{1}{2}\\)".
````

Save the answer as `quiz.json`. Sentences before and after the JSON may stay.

## 2. Check it

```bash
quizbridge validate quiz.json   # is it complete and well formed?
quizbridge review quiz.json     # does something give the answer away?
```

`validate` names the place of every error, so you can paste its output back into the chat and ask for a corrected file. `review` lists questions a person should look at; [`examples/ai-draft.json`](../examples/ai-draft.json) is a draft with typical flaws to try it on.

**Then read every question and its answer yourself.** quizbridge cannot tell whether an answer is right, and AI tools do get answers wrong.

## 3. Import it

```bash
quizbridge convert quiz.json quiz.xml   # Moodle: Question bank > Import > Moodle XML
quizbridge convert quiz.json quiz.zip   # Canvas: Settings > Import Course Content > QTI .zip file
```

## 4. After the quiz

[Item analysis](../README.md#item-analysis) shows from the students' answers which questions worked. A clearly negative discrimination often means a wrong key.
