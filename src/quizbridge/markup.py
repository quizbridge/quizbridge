"""Texts are Markdown in a bank. This turns other kinds of text into Markdown that looks the same, and Markdown into HTML."""
import html
import re
import textwrap

import markdown as md

# $x_1$ as text2qti knows it, and \(x_1\) as MathJax, Moodle and most chatbots do. Markdown would eat \( and see *...* in it.
FORMULA = re.compile(r"(?<![\\$])\$(?=[^\s$])([^$\n]*[^\s$\\])\$(?![\d$])|(?<!\\)\\\((.+?)(?<!\\)\\\)")

EXTENSIONS = ["markdown.extensions.tables", "markdown.extensions.fenced_code", "markdown.extensions.sane_lists"]


def _entities(latex):
    """< and & written for HTML, unless they are already."""
    return re.sub(r"&(?!#?\w+;)", "&amp;", latex).replace("<", "&lt;").replace(">", "&gt;")


def math(latex):
    """A formula inside Markdown, between \\( and \\), which Moodle shows as a formula."""
    return "\\\\(" + re.sub(r"([\\`*_\[\]])", r"\\\1", _entities(latex)) + "\\\\)"


def dollars(text):
    """The other way round, as text2qti wants it."""
    return re.sub(r"\\\\\((.+?)\\\\\)", lambda m: "$" + html.unescape(re.sub(r"\\([\\`*_\[\]])", r"\1", m[1])) + "$", text)


def protect(text):
    """\\(...\\) written so that it is still there after Markdown."""
    if "\\(" not in text:
        return text
    # Markdown leaves HTML blocks and code alone: there \_ stays \_, and so does \(
    places = re.findall("\ue000(\\\\?)_", md.markdown(FORMULA.sub("\ue000\\\\_", text), extensions=EXTENSIONS))
    left = iter(places if len(places) == len(FORMULA.findall(text)) else [])
    return FORMULA.sub(lambda m: m[0] if next(left, "") or m[2] is None else math(m[2]), text)


def render(text):
    """Markdown as HTML, with formulas left alone."""
    kept = []

    def keep(m):
        kept.append(_entities(m[0]))
        return f"\ue000{len(kept) - 1}\ue001"
    out = md.markdown(FORMULA.sub(keep, text), extensions=EXTENSIONS)
    return re.sub("\ue000(\\d+)\ue001", lambda m: kept[int(m[1])], out)


def _words(page):
    page = re.sub(r"</?(b|strong|i|em|u|s|sub|sup|span|code|a|font)\b[^>]*>", "", page, flags=re.I)  # H<sub>2</sub>O
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def plain(text):
    """Text as a student reads it: no Markdown, tags, entities or extra spaces."""
    return _words(render(text))


def _shows(text, wanted):
    """Whether Markdown shows this, both where $...$ is left alone and where it is not (Moodle)."""
    # Moodle's Markdown also sees *...* in б_в_г
    return plain(text) == wanted == _words(md.markdown(text)) and not re.search(r"(?<!\\)_[^\x00-\x7f]|[^\x00-\x7f]_", text)


def escape(text):
    """Plain text as Markdown; unchanged when Markdown would show it unchanged anyway."""
    wanted = " ".join(text.split())
    if _shows(text, wanted):
        return text
    careful = re.sub(r"([\\`*_\[\]])", r"\\\1", html.escape(text, quote=False))
    careful = re.sub(r"^(\s*)([#>+-]|&gt;)", r"\1\\\2", careful, flags=re.M).replace("\\&gt;", "&gt;")
    careful = re.sub(r"^(\s*\d+)([.)])", r"\1\\\2", careful, flags=re.M)
    return careful if _shows(careful, wanted) else f"<p>{html.escape(text, quote=False)}</p>"


def from_html(text):
    if len(re.findall(r"<div\b", text, re.I)) != len(re.findall(r"</div>", text, re.I)):
        text = re.sub(r"</?div\b[^>]*>", "\n", text, flags=re.I)  # Moodle's Markdown shows a tag that is never closed as text
    m = re.fullmatch(r"<div>(.*)</div>", text.strip(), re.S)  # Canvas wraps every question text in one
    text = m[1].strip() if m and "<div" not in m[1] else text.strip()
    m = re.fullmatch(r"<p[^>]*>(.*)</p>", text, re.S)
    inner = m[1].strip() if m and not re.search(r"</?p\b", m[1]) else text
    if not re.search(r"<[a-zA-Z/!]", inner):
        return escape(" ".join(html.unescape(inner).split()))
    if render(inner) == md.markdown(inner) == f"<p>{inner}</p>":
        return inner
    # indented lines between two blocks would be code; inside <pre> they are what they are
    text = "".join(part if part.lower().startswith("<pre") else re.sub(r"\s*\n\s*", "\n", part)
                   for part in re.split(r"(<pre\b.*?</pre>)", text, flags=re.S | re.I))
    return text if re.match(r"<(p|div|h\d|ul|ol|dl|table|pre|blockquote|figure)\b", text) else f"<p>{text}</p>"


def from_lines(text):
    """Plain text whose line breaks are shown, as Markdown."""
    paragraphs = re.split(r"\n\s*\n", text)
    return "\n\n".join("  \n".join(escape(line.strip()) for line in p.split("\n") if line.strip()) for p in paragraphs)


def from_moodle(text, kind):
    """A text in one of Moodle's four formats as Markdown."""
    text = text.strip()
    if kind == "markdown" or not text:  # the lines of a question are often indented as a whole
        first, _, rest = text.partition("\n")
        return f"{first}\n{textwrap.dedent(rest)}" if rest else first
    if kind == "plain_text":
        return from_lines(text)
    if kind == "html":
        return from_html(text)
    # Moodle's own: HTML is allowed and line breaks are shown, except between tags
    if not re.search(r"<[a-zA-Z/!]", text):
        return from_lines(html.unescape(text))
    return from_html(re.sub(r">\s+<", "><", text).replace("\n", "<br>\n"))
