"""Pictures and other files that belong to a question.

A question holds them in `files`: [{"name": "circuit.png", "data": "<base64>"}]. Its texts show them the way
Moodle does, as `@@PLUGINFILE@@/circuit.png` (URL-encoded).
"""
import base64
import binascii
import html
import re
from urllib.parse import quote, unquote

# in quotes the name may contain spaces, as in exports that did not encode it
REF = re.compile(r"""(?<=")@@PLUGINFILE@@/[^"<>]+|(?<=')@@PLUGINFILE@@/[^'<>]+|@@PLUGINFILE@@/[^\s"'<>)\\]+""")
# a picture on the author's own disk: an address without https:, data:, @@PLUGINFILE@@ or $IMS-CC-FILEBASE$
LOCAL = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*["'](?![@$%/#])([^"':]+)["']|!\[[^\]]*\]\((?![@$%/#])([^):\s]+)(?=[\s)])""", re.I)


def is_base64(data):
    try:
        return bool(base64.b64decode(data, validate=True))
    except (binascii.Error, ValueError):
        return False


def _name(ref):
    return unquote(re.split("[?#]", html.unescape(ref.split("/", 1)[1]))[0])


def shown(text):
    """The names of the files that a text shows or links to."""
    return {_name(ref) for ref in REF.findall(text or "")}


def rename(text, new, prefix="@@PLUGINFILE@@/"):
    """Point a text to the new names of its files: `new` maps an old name to a new one."""
    def address(m):
        name = _name(m[0])
        return prefix + quote(new[name]) if name in new else m[0]
    return REF.sub(address, text)


def free_name(name, taken):
    """circuit.png, circuit-2.png, circuit-3.png ..."""
    stem, dot, ending = name.rpartition(".")
    if not stem:
        stem, dot, ending = name, "", ""
    new, i = name, 2
    while new in taken:
        new = f"{stem}-{i}{dot}{ending}"
        i += 1
    return new


def map_texts(value, change):
    """Apply `change` to every string of a question, except to its files."""
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [map_texts(v, change) for v in value]
    if isinstance(value, dict):
        return {k: v if k == "files" else map_texts(v, change) for k, v in value.items()}
    return value


def with_safe_names(q):
    """The question with file names that Moodle, Canvas and Windows all accept, in its files and in its texts."""
    new = {}
    for f in q.get("files", []):
        name = "/".join("_" if part in ("", ".", "..") else re.sub(r'[\x00-\x1f\x7f&<>"`|\':\\*?]', "_", part)
                        for part in f["name"].split("/"))
        new[f["name"]] = free_name(name, new.values())
    if all(old == name for old, name in new.items()):
        return q
    return {**map_texts(q, lambda text: rename(text, new)), "files": [{**f, "name": new[f["name"]]} for f in q["files"]]}


def missing(q):
    """The names of the files that a question shows but does not hold."""
    names, local = set(), set()
    map_texts(q, lambda text: (names.update(shown(text)), local.update(a or b for a, b in LOCAL.findall(text))))
    return names - {f["name"] for f in q.get("files", [])} | local
