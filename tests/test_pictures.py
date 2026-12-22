"""Pictures and other files inside Moodle XML questions, on their way to Moodle and Canvas."""
import base64
import io
import json
import xml.etree.ElementTree as ET
import zipfile

from quizbridge.cli import main
from quizbridge.files import dump, load, losses
from quizbridge.validate import validate_bank


def png(shade):
    """A 1x1 grey picture."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes([0, shade]))) + chunk(b"IEND", b""))


def b64(data):
    return base64.b64encode(data).decode()


def file(name, data, path="/"):
    return f'<file name="{name}" path="{path}" encoding="base64">{b64(data)}</file>'


STEM, WRONG, OTHER, TABLE = png(0), png(80), png(160), b"plan;price\nA;10\n"
XML = f"""<quiz>
<question type="multichoice"><name><text>Circuit</text></name>
<questiontext format="html"><text><![CDATA[<p>Which part? <img src="@@PLUGINFILE@@/my%20circuit.png" alt="A circuit"/></p>]]></text>{file("my circuit.png", STEM)}</questiontext>
<generalfeedback format="html"><text><![CDATA[<a href="@@PLUGINFILE@@/data/prices.csv">Prices</a>]]></text>{file("prices.csv", TABLE, "/data/")}</generalfeedback>
<answer fraction="100" format="html"><text>The fuse</text><feedback format="html"><text><![CDATA[<img src="@@PLUGINFILE@@/part.png">]]></text>{file("part.png", STEM)}</feedback></answer>
<answer fraction="0" format="html"><text><![CDATA[<img src="@@PLUGINFILE@@/part.png">]]></text>{file("part.png", WRONG)}<feedback format="html"><text>No</text></feedback></answer>
</question>
<question type="numerical"><name><text>Meter</text></name>
<questiontext format="html"><text><![CDATA[<img src="@@PLUGINFILE@@/part.png"> What does it read?]]></text>{file("part.png", OTHER)}</questiontext>
<answer fraction="100"><text>5</text></answer></question></quiz>"""


def read(text=XML):
    return load("x.xml", text.encode())


def test_files_are_read_with_the_question():
    circuit, meter = read()["questions"]
    assert validate_bank(read()) == []
    assert {f["name"]: base64.b64decode(f["data"]) for f in meter["files"]} == {"part.png": OTHER}
    held = {f["name"]: base64.b64decode(f["data"]) for f in circuit["files"]}
    assert held["my circuit.png"] == STEM and held["data/prices.csv"] == TABLE and held["part.png"] == STEM
    # the same name for another picture in the same question gets a new name, in the text too
    other, = set(held) - {"my circuit.png", "data/prices.csv", "part.png"}
    assert held[other] == WRONG and other in circuit["choices"][1]["text"]


def test_moodle_xml_puts_each_file_next_to_the_text_that_shows_it():
    bank = read()
    xml = dump(bank, ".xml")
    circuit = ET.fromstring(xml).findall("question")[0]
    assert [(f.get("path"), f.get("name")) for f in circuit.findall("questiontext/file")] == [("/", "my circuit.png")]
    assert [(f.get("path"), f.get("name")) for f in circuit.findall("generalfeedback/file")] == [("/data/", "prices.csv")]
    assert base64.b64decode(circuit.find("answer/feedback/file").text) == STEM
    assert base64.b64decode(circuit.findall("answer")[1].find("file").text) == WRONG
    assert load("x.xml", xml) == bank


def test_the_canvas_package_holds_the_files_and_links_to_them():
    package = zipfile.ZipFile(io.BytesIO(dump(read(), ".zip")))
    pictures = {n: package.read(n) for n in package.namelist() if n.startswith("images/")}
    assert sorted(pictures.values()) == sorted([STEM, WRONG, OTHER, TABLE])  # one copy of each
    assert pictures["images/my circuit.png"] == STEM
    quiz = next(package.read(n).decode() for n in package.namelist() if n.endswith(".xml") and b"<questestinterop" in package.read(n))
    assert "@@PLUGINFILE@@" not in quiz
    assert "%24IMS-CC-FILEBASE%24/images/my%20circuit.png" in quiz
    manifest = package.read("imsmanifest.xml").decode()
    assert '<file href="images/my%20circuit.png"' in manifest
    # pictures of two questions with one name are told apart
    names = [n for n, data in pictures.items() if data in (WRONG, OTHER)]
    assert len(set(names)) == 2 and all(n.replace("images/", "") in quiz for n in names)


def test_json_keeps_the_files():
    bank = read()
    assert load("x.json", dump(bank, ".json")) == bank


def test_convert_says_which_pictures_do_not_arrive(tmp_path, capsys):
    src = tmp_path / "x.xml"
    src.write_text(XML, encoding="utf-8")
    for name, lost in (("x.gift", True), ("x.md", True), ("x.qti.xml", True), ("x.zip", False), ("y.xml", False), ("x.json", False)):
        assert main(["convert", str(src), str(tmp_path / name)]) == 0
        assert ("2 question(s) with pictures or other files" in capsys.readouterr().err) == lost, name


def test_a_picture_that_is_not_in_the_source_is_reported():
    without = XML.replace(file("part.png", OTHER), "").replace(b64(STEM), "not base64!", 1)
    bank = load("x.xml", without.encode())
    note, = losses(bank, ".xml")
    assert note == "2 question(s) show pictures or other files that are not in the source file"
    assert json.dumps(bank)  # still a bank


def test_names_that_moodle_would_change_are_changed_in_the_text_too():
    """Moodle drops characters such as & from the names of imported files; a text with the old name shows nothing."""
    bank = read(XML.replace("my circuit.png", "R&amp;D: plan.png").replace("my%20circuit.png", "R%26D%3A%20plan.png"))
    assert "R&D: plan.png" in [f["name"] for f in bank["questions"][0]["files"]]
    stem = ET.fromstring(dump(bank, ".xml")).find("question/questiontext")
    assert stem.find("file").get("name") == "R_D_ plan.png"
    assert "@@PLUGINFILE@@/R_D_%20plan.png" in stem.find("text").text
    package = zipfile.ZipFile(io.BytesIO(dump(bank, ".zip")))
    assert package.read("images/R_D_ plan.png") == STEM


def test_two_names_that_become_equal_stay_apart():
    question = {"id": "a", "type": "essay", "stem": "![](@@PLUGINFILE@@/a%26b.png) ![](@@PLUGINFILE@@/a_b.png)",
                "files": [{"name": "a&b.png", "data": b64(STEM)}, {"name": "a_b.png", "data": b64(WRONG)}]}
    bank = {"schema_version": "0.1", "title": "t", "questions": [question]}
    again = load("x.xml", dump(bank, ".xml"))["questions"][0]
    assert sorted(f["data"] for f in again["files"]) == sorted([b64(STEM), b64(WRONG)])
    assert validate_bank(bank) == [] and losses(load("x.xml", dump(bank, ".xml")), ".xml") == []


def test_wrong_files_in_a_json_bank_are_named():
    bank = read()
    bank["questions"][1]["files"] = [{"name": "a.png", "data": "no base64!"}, {"name": "a.png", "data": b64(STEM)}]
    assert validate_bank(bank) == ["questions[1].files: duplicate file name 'a.png'",
                                   "questions[1].files: the data of 'a.png' is not base64"]


def test_a_picture_on_the_author_s_own_disk_is_reported():
    texts = {'<img alt="a" src="img/a.png">': True, "![a](a.png)": True, "<img src='https://example.org/a.png'>": False,
             "![a](https://example.org/a.png)": False, '<img src="data:image/png;base64,AAAA">': False, "f[x](y) ![not a picture": False}
    for text, absent in texts.items():
        bank = {"schema_version": "0.1", "title": "t", "questions": [{"id": "a", "type": "essay", "stem": text}]}
        assert bool(losses(bank, ".xml")) == absent, text
