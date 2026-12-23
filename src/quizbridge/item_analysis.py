"""Classical test theory item analysis from a question bank and a response table.

Responses CSV: first column is the student id, then one column per question id.
  single_choice    chosen choice id, e.g. "b"
  multiple_choice  chosen choice ids separated by ";", e.g. "a;c"
  true_false       "true" / "false"
  short_answer     the typed answer
  numerical        the typed number
  matching, essay  the score as a fraction of full marks, 0..1
An empty cell means the student skipped the question (scored 0, counted as omitted).

Item scores are 0..1 and the total is their unweighted sum, as is usual in item analysis.
"""
import math
import re
from dataclasses import dataclass, field

from quizbridge.text import read_table

GROUP_SHARE = 0.27  # upper and lower groups: top and bottom 27% by total score (Kelley)
SMALL_SAMPLE = 30  # below this the Markdown report carries a warning


class ItemAnalysisError(ValueError):
    pass


def number_readings(text):
    """Every way a typed number can be meant: 3,14 is 3.14; 1,234 is 1.234 or 1234; 1.234,5 is 1234.5."""
    s = re.sub(r"\s", "", text).replace("\u2212", "-")
    forms = [s]
    if s.count(",") == 1:
        forms.append(s.replace(".", "").replace(",", ".") if s.find(".") < s.find(",") else s.replace(",", ""))
    if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", s):
        forms.append(s.replace(",", ""))
    number = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")
    return [float(f) for f in dict.fromkeys(forms) if number.fullmatch(f)]


def score(q, cell):
    """Score one response 0..1 against the question's key."""
    cell = cell.strip()
    if not cell:
        return 0.0
    t = q["type"]
    if t == "single_choice":
        _known_choices(q, {cell})
        return float(cell == next(c["id"] for c in q["choices"] if c["correct"]))
    if t == "multiple_choice":
        chosen = {x.strip() for x in cell.split(";") if x.strip()}
        _known_choices(q, chosen)
        return float(chosen == {c["id"] for c in q["choices"] if c["correct"]})
    if t == "true_false":
        if cell.lower() not in ("true", "false"):
            raise ItemAnalysisError(f"{q['id']}: expected true/false, got {cell!r}")
        return float((cell.lower() == "true") == q["answer"])
    if t == "short_answer":
        if q.get("case_sensitive"):
            return float(cell in q["answers"])
        return float(cell.casefold() in {a.casefold() for a in q["answers"]})
    if t == "numerical":  # typed by the student: "abc" is a wrong answer, not a broken file
        return float(any(abs(v - q["answer"]) <= q.get("tolerance", 0) + 1e-12 for v in number_readings(cell)))
    try:
        value = float(cell.replace(",", "."))  # 0,85 where the decimal sign is a comma
    except ValueError:
        raise ItemAnalysisError(f"{q['id']}: expected a score, got {cell!r}") from None
    if not 0 <= value <= 1:
        raise ItemAnalysisError(f"{q['id']}: score must be between 0 and 1, got {cell!r}")
    return value  # matching, essay: already a score


def _known_choices(q, chosen):
    unknown = chosen - {c["id"] for c in q["choices"]}
    if unknown:  # scoring it 0 would hide a mix-up between ids and texts, or "A" and "a"
        raise ItemAnalysisError(f"{q['id']}: no choice with id {', '.join(map(repr, sorted(unknown)))}")


def _mean(xs, weights=None):
    if weights is None:
        return sum(xs) / len(xs)
    return sum(x * w for x, w in zip(xs, weights)) / sum(weights)


def _top_group(totals, size):
    """Weight 1 for the `size` highest totals; students tied at the cut-off share the places left.

    Without this the 27% groups, and D, would depend on the order of rows in the file.
    """
    cut = sorted(totals, reverse=True)[size - 1]
    above, tied = sum(t > cut for t in totals), sum(t == cut for t in totals)
    return [1.0 if t > cut else (size - above) / tied if t == cut else 0.0 for t in totals]


def _var(xs):
    m = _mean(xs)
    return sum((x - m) ** 2 for x in xs) / len(xs)  # population variance, so alpha equals KR-20


def _corr(xs, ys):
    sx, sy = math.sqrt(_var(xs)), math.sqrt(_var(ys))
    if sx == 0 or sy == 0:
        return None  # undefined when everyone scores the same
    mx, my = _mean(xs), _mean(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (len(xs) * sx * sy)


def _alpha(columns):
    k = len(columns)
    totals = [sum(row) for row in zip(*columns)]
    var_total = _var(totals)
    if k < 2 or var_total == 0:
        return None
    return k / (k - 1) * (1 - sum(_var(c) for c in columns) / var_total)


@dataclass
class ItemStats:
    id: str
    type: str
    difficulty: float                 # proportion correct (p)
    discrimination: float | None      # corrected item-total correlation
    upper_lower: float | None         # p(upper 27%) - p(lower 27%)
    alpha_if_deleted: float | None
    omitted: int
    options: list = field(default_factory=list)  # choice questions: per-option shares
    flags: list = field(default_factory=list)


@dataclass
class TestStats:
    students: int
    items: int
    mean: float
    sd: float
    alpha: float | None
    sem: float | None
    item_stats: list


def read_responses(path):
    rows = read_table(path)
    if len(rows) < 2:
        raise ItemAnalysisError("responses file needs a header row and at least one student")
    rows = [r for r in rows if any(c.strip() for c in r)]  # spreadsheets leave rows of empty cells at the end
    width = max((i for i, h in enumerate(rows[0], 1) if h.strip() or any(c.strip() for r in rows[1:] for c in r[i - 1:i])), default=0)
    header, body = rows[0][:width], [r[:width] for r in rows[1:]]
    if len(header) < 2:
        raise ItemAnalysisError("no question columns found: the first column is the student id, then one column per question id")
    return header[1:], [(r[0], r[1:] + [""] * (len(header) - len(r))) for r in body]


def analyse(bank, columns, rows):
    questions = {q["id"]: q for q in bank["questions"]}
    unknown = [c for c in columns if c not in questions]
    if unknown:
        raise ItemAnalysisError(f"response columns not in the bank: {', '.join(unknown)}")
    if len(set(columns)) < len(columns):
        raise ItemAnalysisError("a question appears in more than one response column")
    if len(rows) < 2:
        raise ItemAnalysisError("need responses from at least 2 students")

    qs = [questions[c] for c in columns]
    cells = [[r[1][j] for r in rows] for j in range(len(qs))]
    scores = [[score(q, cell) for cell in col] for q, col in zip(qs, cells)]
    totals = [sum(s) for s in zip(*scores)]
    n = len(rows)

    totals = [round(t, 9) for t in totals]  # 0.1 + 0.2 and 0.3 are the same total
    g = max(1, round(GROUP_SHARE * n))
    upper, lower = _top_group(totals, g), _top_group([-t for t in totals], g)

    items = []
    for j, q in enumerate(qs):
        s = scores[j]
        rest = [t - x for t, x in zip(totals, s)]
        others = scores[:j] + scores[j + 1:]
        st = ItemStats(
            id=q["id"], type=q["type"], difficulty=_mean(s),
            discrimination=_corr(s, rest),
            upper_lower=(_mean(s, upper) - _mean(s, lower)) if n >= 4 else None,
            alpha_if_deleted=_alpha(others) if len(others) >= 2 else None,
            omitted=sum(1 for c in cells[j] if not c.strip()),
        )
        if q["type"] in ("single_choice", "multiple_choice"):
            st.options = _options(q, cells[j], upper, lower)
        st.flags = _flags(st)
        items.append(st)

    alpha = _alpha(scores)
    sd = math.sqrt(_var(totals))
    return TestStats(students=n, items=len(qs), mean=_mean(totals), sd=sd, alpha=alpha,
                     sem=sd * math.sqrt(1 - alpha) if alpha is not None and alpha <= 1 else None,
                     item_stats=items)


def _options(q, cells, upper, lower):
    out = []
    for c in q["choices"]:
        picked = [c["id"] in {x.strip() for x in cell.split(";")} for cell in cells]
        out.append({
            "id": c["id"], "correct": c["correct"],
            "all": _mean(picked),
            "upper": _mean(picked, upper),
            "lower": _mean(picked, lower),
        })
    return out


def _flags(st):
    """Rules of thumb only; they point at items worth a second look."""
    flags = []
    if st.difficulty < 0.2:
        flags.append("very hard (p < 0.20)")
    elif st.difficulty > 0.9:
        flags.append("very easy (p > 0.90)")
    if st.discrimination is not None and st.discrimination < 0:
        flags.append("negative discrimination: check the answer key")
    elif st.discrimination is not None and st.discrimination < 0.2:
        flags.append("weak discrimination (r < 0.20)")
    for o in st.options:
        if not o["correct"] and o["all"] == 0:
            flags.append(f"distractor {o['id']} chosen by nobody")
        elif not o["correct"] and o["upper"] > o["lower"] + 1e-9:
            flags.append(f"distractor {o['id']} attracts the upper group more than the lower")
    return flags


def _f(x, digits=2):
    return "–" if x is None else f"{x:.{digits}f}"


def report_markdown(stats):
    lines = [
        "# Item analysis", "",
        f"{stats.students} students, {stats.items} items. Mean total {stats.mean:.2f} (SD {stats.sd:.2f}). "
        f"Cronbach's alpha (KR-20 for 0/1 items) {_f(stats.alpha)}, standard error of measurement {_f(stats.sem)}.",
        "",
        *([f"Only {stats.students} students: these figures can change a lot with another group. Read them as hints.", ""]
          if stats.students < SMALL_SAMPLE else []),
        "| Item | Type | p | r (corrected) | D (27%) | Alpha if deleted | Omitted | Flags |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for it in stats.item_stats:
        lines.append(f"| `{it.id}` | {it.type} | {it.difficulty:.2f} | {_f(it.discrimination)} | "
                     f"{_f(it.upper_lower)} | {_f(it.alpha_if_deleted)} | {it.omitted} | {'; '.join(it.flags)} |")
    choice_items = [it for it in stats.item_stats if it.options]
    if choice_items:
        lines += ["", "## Distractors", "", "| Item | Option | Key | All | Upper 27% | Lower 27% |",
                  "|---|---|---|---:|---:|---:|"]
        for it in choice_items:
            for o in it.options:
                lines.append(f"| `{it.id}` | {o['id']} | {'✓' if o['correct'] else ''} | "
                             f"{o['all']:.0%} | {o['upper']:.0%} | {o['lower']:.0%} |")
    lines += ["", "p: share correct. r: correlation of the item with the rest of the test. "
              "D: p in the top 27% minus p in the bottom 27%. Flags are rules of thumb, not verdicts."]
    return "\n".join(lines) + "\n"


def report_dict(stats):
    return {
        "students": stats.students, "items": stats.items, "mean": stats.mean, "sd": stats.sd,
        "alpha": stats.alpha, "sem": stats.sem,
        "item_stats": [vars(it) for it in stats.item_stats],
    }
