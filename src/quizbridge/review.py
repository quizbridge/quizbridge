"""Point out questions that a person should look at again, before students see them.

validate_bank() says whether a bank is well formed; this looks for writing flaws that let students
guess the answer or that make the key wrong. They are common in questions written by AI tools, and
in ours. Rules only, no model: a finding is a reason to look, not a verdict, and no finding does not
mean that a question is good or that its key is right.

The rules are a small part of published item-writing guidelines (Haladyna, Downing & Rodriguez 2002).
Rules that depend on words know English and Turkish; the others work in any language.
"""
import html
import re
from fractions import Fraction

import markdown as md

CHOICE_TYPES = ("single_choice", "multiple_choice")
ALL_OR_NONE = re.compile(
    r"(all|none|both|neither|any) (of )?(the )?(above|these|them|choices|options|answers)( are correct)?"
    r"|(yukarıdakilerin |bunların )?(hepsi|hiçbiri|tümü|her ikisi)( de)?"
    r"|(both |hem )?[a-e] (and|or|ve|veya|ile|hem) [a-e]( both)?|yalnız(ca)? [a-e]|only [a-e]", re.I)
NEGATIVE = re.compile(
    r"\b(which|what)\b[^.?!]*\b(cannot|(is|are|was|were|do|does|did|can|could|would|should|has|have|had|will) (not|never))\b"
    r"|\bexcept\b\W*$|\b(değildir|yanlıştır|olamaz|yoktur)\b\W*$", re.I)
# Chinese, Japanese and Thai put no spaces between words, Korean joins endings to them. Two signs can be a whole answer.
UNSPACED = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]")
SHORT_WORDS = re.compile("[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
LONGER = 1.5       # the right choice stands out when it is this much longer than any other ...
LONGER_CHARS = 15  # ... and by at least this many characters
RARE = 0.01        # a pattern over the whole bank is reported when chance alone would do it less often


def plain(text):
    """Text as a student reads it: no Markdown, tags, entities or extra spaces."""
    text = re.sub(r"</?(b|strong|i|em|u|s|sub|sup|span|code|a|font)\b[^>]*>", "", md.markdown(text), flags=re.I)  # H<sub>2</sub>O
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def _number(text):
    m = re.fullmatch(r"([-+−]?\d+(?:[.,]\d+)?)(?: ?/ ?(\d+))?( ?%)?", text.strip("$ "))
    if not m or (m[2] and not int(m[2])) or re.match(r"\D*0*[1-9]\d*[.,]\d{3}$", m[1]):  # 1,000: thousand or one?
        return None
    value = Fraction(m[1].replace("−", "-").replace(",", ".")) / int(m[2] or 1)
    return value / 100 if m[3] else value


def _same(text):
    """Key under which two choices count as the same answer: 1/2 = 0.5, "Paris." = "Paris".

    Case and other punctuation can be what the question is about (CO and Co, let's and lets).
    """
    number = _number(text)
    return text.rstrip(" .") if number is None else number


def _tail(hits, chances):
    """Probability of at least `hits` successes in independent trials with these chances."""
    dist = [1.0]
    for p in chances:
        dist = [a * (1 - p) + b * p for a, b in zip(dist + [0.0], [0.0] + dist)]
    return sum(dist[hits:])


def _longest(texts):
    """Index of the choice that is longer than all others, or None."""
    lengths = [len(t) for t in texts]
    i = lengths.index(max(lengths))
    return i if lengths.count(lengths[i]) == 1 else None


def _question(q):
    """Yield (rule, message) for one question."""
    stem = plain(q["stem"])
    if q["type"] in CHOICE_TYPES:
        choices = [(c["id"], plain(c["text"]), c["correct"]) for c in q["choices"]]
        seen = {}
        for cid, text, correct in choices:
            if not text:  # an image, say
                continue
            other = seen.setdefault(_same(text), (cid, correct))
            if other[0] != cid:
                if other[1] != correct:
                    yield "same-answer-right-and-wrong", f"choices {other[0]} and {cid} say the same, but only one is marked correct"
                else:
                    yield "same-choice-twice", f"choices {other[0]} and {cid} say the same"
        if all(c for _, _, c in choices):
            yield "all-correct", "every choice is marked correct"
        for cid, text, _ in choices:
            if ALL_OR_NONE.fullmatch(text.strip(" .")):
                yield "all-or-none", f"choice {cid} ({text!r}) refers to other choices; it breaks when choices are shuffled and is easier to guess"
        right = [t for _, t, c in choices if c]
        wrong = [t for _, t, c in choices if not c]
        if len(right) == 1 and wrong:
            longest = max(map(len, wrong))
            if len(right[0]) >= max(LONGER * longest, longest + LONGER_CHARS):
                yield "longest-is-correct", f"the correct choice is much longer than the others ({len(right[0])} against at most {longest} characters)"
            if _mentions(stem, right[0]) and not any(_mentions(stem, t) for t in wrong):
                yield "answer-in-stem", f"the question already contains the correct answer ({right[0]!r}) and none of the others"
    elif q["type"] == "short_answer":
        for a in q["answers"]:
            if _mentions(stem, plain(a)):
                yield "answer-in-stem", f"the question already contains the answer ({a!r})"
                break
    elif q["type"] == "matching":
        matches = {_same(plain(p["match"])) for p in q["pairs"]}
        for d in q.get("distractors", []):
            if _same(plain(d)) in matches:
                yield "same-answer-right-and-wrong", f"the extra option {d!r} is also the right match of a pair"
    # a student who skims misses a plain "not"; NOT or **not** is fine
    unmarked = re.sub(r"\*\*.+?\*\*|__.+?__|<(b|strong|em|u|i)>.+?</\1>|\*.+?\*|\b[A-ZÇĞİÖŞÜ]{3,}\b", " ", q["stem"])
    if q["type"] in CHOICE_TYPES and NEGATIVE.search(plain(unmarked)):
        yield "unmarked-negative", "asks for the exception without emphasis; write the word in bold or capitals"


def _mentions(stem, answer):
    if len(answer) < (2 if SHORT_WORDS.search(answer) else 4) or _number(answer) is not None:
        return False
    if SHORT_WORDS.search(answer) or UNSPACED.search(answer):
        return answer.casefold() in stem.casefold()
    return bool(re.search(rf"(?<!\w){re.escape(answer)}(?!\w)", stem, re.I))


def _bank(questions):
    """Yield (rule, message, ids) for patterns that only show over many questions."""
    single = [(q, [plain(c["text"]) for c in q["choices"]], [c["correct"] for c in q["choices"]].index(True))
              for q in questions if q["type"] == "single_choice"]

    longest = [(q, len(texts), _longest(texts) == right) for q, texts, right in single if _longest(texts) is not None]
    hits = [q["id"] for q, _, hit in longest if hit]
    if _tail(len(hits), [1 / n for _, n, _ in longest]) < RARE:
        yield ("longest-pattern", f"in {len(hits)} of {len(longest)} single-choice questions the longest choice is the correct one; "
               f"guessing that way beats chance (about {sum(1 / n for _, n, _ in longest):.0f})", hits)

    # a shuffled question has no fixed position
    fixed = [(q, len(texts), right) for q, texts, right in single if not q.get("shuffle")]
    size = max((n for _, n, _ in fixed), default=0)
    for i in range(size):
        have = [(q, n, right) for q, n, right in fixed if n > i]
        ids = [q["id"] for q, _, right in have if right == i]
        if _tail(len(ids), [1 / n for _, n, _ in have]) * size < RARE:
            yield ("position-pattern", f"the correct answer is choice number {i + 1} in {len(ids)} of {len(have)} single-choice questions; "
                   "turn on shuffling or reorder the choices", ids)

    judged = [(q["id"], q["answer"]) for q in questions if q["type"] == "true_false"]
    for value in (True, False):
        ids = [i for i, a in judged if a is value]
        if 2 * _tail(len(ids), [0.5] * len(judged)) < RARE:
            yield ("true-false-pattern", f"the answer is {str(value).lower()} in {len(ids)} of {len(judged)} true/false questions", ids)

    seen = {}
    for q in questions:
        options = frozenset(str(_same(plain(c["text"]))) for c in q.get("choices", []))
        pairs = frozenset(plain(p["prompt"]) for p in q.get("pairs", []))
        pictures = tuple(re.findall(r"!\[[^\]]*\]\([^)]*\)|<img[^>]*>", q["stem"]))
        seen.setdefault((plain(q["stem"]).casefold(), options, pairs, pictures), []).append(q["id"])
    for ids in seen.values():
        if len(ids) > 1:
            yield "same-question-twice", "these questions are the same", ids


def review_bank(bank):
    """Return a list of findings: {"rule": ..., "message": ..., "questions": [ids]}. The bank must be valid."""
    findings = [{"rule": rule, "message": message, "questions": [q["id"]]}
                for q in bank["questions"] for rule, message in _question(q)]
    return findings + [{"rule": rule, "message": message, "questions": ids} for rule, message, ids in _bank(bank["questions"])]
