"""Text files as people save them: which letters the bytes stand for, and what separates the columns of a table."""
import codecs
import csv
import io
import re

DECLARED = re.compile(r"""^(\s*<\?xml[^>]*?)\s+encoding\s*=\s*["']([\w.-]+)["']""")
# not allowed in XML; one of them makes a file unreadable. \x0b is a line break copied from PowerPoint.
CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def decode(data):
    """The text of a file: UTF-8, UTF-16 as Windows writes it, or what an XML file says about itself."""
    utf16 = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    try:
        text = data.decode("utf-16" if utf16 else "utf-8-sig")
    except UnicodeDecodeError:
        declared = DECLARED.match(data[:200].decode("latin-1"))
        try:
            text = data.decode(declared[2])
        except (TypeError, LookupError, UnicodeDecodeError):
            raise ValueError("the file is not saved as UTF-8; open it in the program it comes from, or in a text editor, "
                             "and save it again as UTF-8 (in Excel: \"CSV UTF-8\")") from None
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return DECLARED.sub(r"\1", text, count=1)  # it is text now; what it says about bytes would mislead the XML reader


def xml_safe(xml):
    return CONTROL.sub(lambda m: " " if m[0] in "\x0b\x0c" else "", xml)


def read_table(path):
    """The rows of a CSV file. Excel separates with ; where the decimal sign is a comma, and with tabs in "Unicode text"."""
    with open(path, "rb") as f:
        text = decode(f.read())
    return max((list(csv.reader(io.StringIO(text, newline=""), delimiter=d)) for d in ",;\t"), key=lambda rows: len(rows[0]) if rows else 0)
