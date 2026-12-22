import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from quizbridge.canvas_qti import write_canvas_qti
from quizbridge.cli import main

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))
NO_MATCHING = {**SAMPLE, "questions": [q for q in SAMPLE["questions"] if q["type"] != "matching"]}
NS = {"q": "http://www.imsglobal.org/xsd/ims_qtiasiv1p2"}


@pytest.fixture(scope="module")
def items():
    root = ET.fromstring(write_canvas_qti(NO_MATCHING))
    return {i.get("ident"): i for i in root.iterfind(".//q:item", NS)}


def meta(item, label):
    for f in item.iterfind(".//q:qtimetadatafield", NS):
        if f.find("q:fieldlabel", NS).text == label:
            return f.find("q:fieldentry", NS).text
    return None


def scoring(item):
    """The respcondition that sets SCORE to 100."""
    return next(rc for rc in item.iterfind(".//q:respcondition", NS) if rc.find("q:setvar", NS) is not None)


def test_every_question_becomes_one_item(items):
    assert len(items) == 18
    types = {meta(i, "question_type") for i in items.values()}
    assert types == {"multiple_choice_question", "multiple_answers_question", "true_false_question",
                     "short_answer_question", "numerical_question", "essay_question"}


def test_single_choice(items):
    item = items["qb_sc-capital"]
    assert meta(item, "points_possible") == "1"
    labels = [l.get("ident") for l in item.iterfind(".//q:response_label", NS)]
    assert labels == ["qb_sc-capital_a", "qb_sc-capital_b", "qb_sc-capital_c", "qb_sc-capital_d"]
    assert meta(item, "original_answer_ids") == ",".join(labels)
    assert scoring(item).find(".//q:varequal", NS).text == "qb_sc-capital_b"
    # per-choice feedback is linked and defined
    assert item.find(".//q:displayfeedback[@linkrefid='qb_sc-capital_a_fb']", NS) is not None
    assert item.find("q:itemfeedback[@ident='qb_sc-capital_a_fb']", NS) is not None


def test_multiple_answers_require_exact_set(items):
    cond = scoring(items["qb_mc-primes"]).find("q:conditionvar/q:and", NS)
    plain = [v.text for v in cond.findall("q:varequal", NS)]
    negated = [v.text for v in cond.findall("q:not/q:varequal", NS)]
    assert plain == ["qb_mc-primes_a", "qb_mc-primes_b", "qb_mc-primes_d"]
    assert negated == ["qb_mc-primes_c"]
    assert items["qb_mc-primes"].find(".//q:response_lid", NS).get("rcardinality") == "Multiple"


def test_true_false_and_its_feedback(items):
    item = items["qb_tf-sun"]
    texts = [m.text for m in item.iterfind(".//q:response_label//q:mattext", NS)]
    assert texts == ["<p>True</p>", "<p>False</p>"]
    assert scoring(item).find(".//q:varequal", NS).text == "qb_tf-sun_false"
    assert item.find("q:itemfeedback[@ident='general_incorrect_fb']", NS) is not None


def test_short_answer_and_numerical(items):
    sa = [v.text for v in scoring(items["qb_sa-motion"]).iterfind(".//q:varequal", NS)]
    assert sa == ["Newton", "Isaac Newton"]
    cond = scoring(items["qb_num-gravity"]).find("q:conditionvar/q:or", NS)
    assert cond.find("q:varequal", NS).text == "9.81"
    assert cond.find("q:and/q:vargte", NS).text == "9.76"
    assert cond.find("q:and/q:varlte", NS).text == "9.86"
    assert items["qb_num-gravity"].find(".//q:render_fib", NS).get("fibtype") == "Decimal"


def test_markdown_is_rendered_and_escaped(items):
    stem = items["qb_mc-primes"].find("q:presentation/q:material/q:mattext", NS)
    assert stem.get("texttype") == "text/html"
    assert stem.text == "<p>Select <strong>all</strong> prime numbers.</p>"
    bank = {"schema_version": "0.1", "title": "A & B", "questions": [
        {"id": "e", "type": "essay", "stem": "Is 1 < 2 & 3 > 2?"}]}
    root = ET.fromstring(write_canvas_qti(bank))  # parses, so special characters were escaped
    assert "1 &lt; 2 &amp; 3 &gt; 2" in root.find(".//q:mattext", NS).text


def test_essay_has_no_scoring(items):
    item = items["qb_essay-spacing"]
    assert meta(item, "points_possible") == "5"
    assert item.find(".//q:setvar", NS) is None
    assert item.find(".//q:respcondition/q:conditionvar/q:other", NS) is not None


def test_matching():
    q = next(q for q in SAMPLE["questions"] if q["type"] == "matching")
    item = ET.fromstring(write_canvas_qti({**SAMPLE, "questions": [q]})).find(".//q:item", NS)
    assert meta(item, "question_type") == "matching_question"
    lids = item.findall(".//q:response_lid", NS)
    assert len(lids) == len(q["pairs"])
    options = {l.get("ident"): l.find(".//q:mattext", NS).text for l in lids[0].iterfind(".//q:response_label", NS)}
    assert list(options.values()) == list(dict.fromkeys([p["match"] for p in q["pairs"]] + q.get("distractors", [])))
    right = [options[v.text] for v in item.iterfind(".//q:respcondition/q:conditionvar/q:varequal", NS)]
    assert right == [p["match"] for p in q["pairs"]]
    shares = [float(s.text) for s in item.iterfind(".//q:setvar", NS)]
    assert sum(shares) == pytest.approx(100, abs=0.05)


def test_cli_writes_qti(tmp_path):
    src, out = tmp_path / "in.json", tmp_path / "quiz.qti.xml"
    src.write_text(json.dumps(NO_MATCHING), "utf-8")
    assert main(["convert", str(src), str(out)]) == 0
    assert len(ET.parse(out).getroot().findall(".//q:item", NS)) == 18


def test_package_layout_and_references(tmp_path):
    import io
    import zipfile

    from quizbridge.canvas_qti import write_canvas_package

    data = write_canvas_package(NO_MATCHING, date="2026-12-19")
    assert data == write_canvas_package(NO_MATCHING, date="2026-12-19")  # deterministic
    zf = zipfile.ZipFile(io.BytesIO(data))
    assert {e.date_time[0] for e in zf.infolist()} == {1980}  # not the time of day, or it changes every two seconds
    names = set(zf.namelist())
    cp = {"cp": "http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1"}
    manifest = ET.fromstring(zf.read("imsmanifest.xml"))
    hrefs = {f.get("href") for f in manifest.iterfind(".//cp:file", cp)}
    assert hrefs <= names  # every file the manifest points to is in the zip
    assert "non_cc_assessments/" in names and len(names) == 4

    qti_href = manifest.find(".//cp:resource[@type='imsqti_xmlv1p2']/cp:file", cp).get("href")
    assessment = ET.fromstring(zf.read(qti_href)).find("q:assessment", NS)
    assert qti_href == f"{assessment.get('ident')}/{assessment.get('ident')}.xml"

    cc = {"c": "http://canvas.instructure.com/xsd/cccv1p0"}
    meta = ET.fromstring(zf.read(qti_href.split("/")[0] + "/assessment_meta.xml"))
    assert meta.get("identifier") == assessment.get("ident")
    assert meta.find("c:assignment/c:quiz_identifierref", cc).text == assessment.get("ident")
    total = sum(q.get("points", 1) for q in NO_MATCHING["questions"])
    assert meta.find("c:points_possible", cc).text == f"{float(total):.1f}"
    assert meta.find("c:title", cc).text == NO_MATCHING["title"]

    src, out = tmp_path / "in.json", tmp_path / "quiz.zip"
    src.write_text(json.dumps(NO_MATCHING), "utf-8")
    assert main(["convert", str(src), str(out)]) == 0
    assert zipfile.is_zipfile(out)
