"""Use the built web page in a real browser: python tools/check_site.py site [folder for screenshots]

Needs playwright and Chrome. PYODIDE_DIR=folder serves Pyodide from disk instead of from its CDN.
"""
import functools
import http.server
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from quizbridge.files import load

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "examples" / "sample-bank.json"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main(site, shots=None):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1100, "height": 900})
        problems, sent = [], []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("request", lambda r: sent.append(r.url) if r.method != "GET" else None)
        if os.environ.get("PYODIDE_DIR"):
            page.route("https://cdn.jsdelivr.net/pyodide/**", lambda route: route.fulfill(
                path=Path(os.environ["PYODIDE_DIR"]) / route.request.url.split("/")[-1], headers={"Access-Control-Allow-Origin": "*"}))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_selector("body[data-ready]", timeout=120_000)

        def shot(name):
            if shots:
                Path(shots).mkdir(exist_ok=True)
                page.screenshot(path=f"{shots}/{name}.png", full_page=True)

        # the example shows its planted flaws
        page.get_by_role("button", name="Try an example").click()
        expect(page.locator("#sheet > li")).to_have_count(10)
        expect(page.locator("#sheet")).to_contain_text("choices b and c say the same")
        half = page.locator("#sheet > li", has_text="choices b and c say the same")  # the choices themselves must be there to read
        expect(half.locator(".options li")).to_have_text(["A1/2", "B1/4", "C0.25", "D1"])
        expect(half.locator(".options .on")).to_have_text(["B"])
        expect(page.locator("#general")).to_contain_text("choice number 2 in 8 of 9")
        shot("example")

        # a file goes to every format, and what comes out is read again
        page.set_input_files("#file", SAMPLE)
        expect(page.locator("#summary")).to_contain_text("20 questions")
        expect(page.locator("#sheet")).to_contain_text("France → Paris")
        for ext in (".xml", ".zip", ".gift", ".json"):
            page.locator(f"input[value='{ext}']").check()
            with page.expect_download() as download:
                page.get_by_role("button", name="Download").click()
            assert download.value.suggested_filename.endswith(ext), download.value.suggested_filename
            assert len(load("x" + ext, Path(download.value.path()).read_bytes())["questions"]) == 20, ext
            expect(page.locator("#done")).to_contain_text("Downloaded")
        page.locator("input[value='.md']").check()  # has no matching questions
        page.get_by_role("button", name="Download").click()
        expect(page.locator("#done .wrong")).to_contain_text("matching")
        shot("sample")

        # a picture goes along to Canvas; GIFT has no place for it, and the page says so
        page.set_input_files("#file", {"name": "picture.xml", "mimeType": "text/xml", "buffer": b"""<quiz><question type="essay">
            <questiontext format="html"><text>&lt;img src="@@PLUGINFILE@@/dot.gif"&gt; What is this?</text>
            <file name="dot.gif" path="/" encoding="base64">R0lGODlhAQABAAAAACw=</file></questiontext></question></quiz>"""})
        expect(page.locator("#summary")).to_contain_text("1 question")
        for ext, there in ((".zip", True), (".gift", False)):
            page.locator(f"input[value='{ext}']").check()
            with page.expect_download() as download:
                page.get_by_role("button", name="Download").click()
            data = Path(download.value.path()).read_bytes()
            assert (b"images/dot.gif" in data) == there, ext
            expect(page.locator("#done .wrong")).to_have_count(0 if there else 1)
        expect(page.locator("#done")).to_contain_text("1 question(s) with pictures or other files; .gift has no place for them")

        # pasted text, one broken question among good ones, and a mistake
        page.get_by_role("button", name="Paste text").click()
        page.locator("#text").fill("Is salt soluble? {T}\n\n::Two keys:: Which? {=a =b ~c}")
        page.get_by_role("button", name="Read this text").click()
        expect(page.locator("#summary")).to_contain_text("1 question")
        expect(page.locator("#skipped")).to_contain_text("'Two keys': more than one choice is marked as the only right one")
        page.locator("#text").fill("Is <b>this</b> <img src=x onerror=alert(1)> safe? {T}")
        page.get_by_role("button", name="Read this text").click()
        expect(page.locator("#summary")).to_contain_text("1 question")
        assert page.locator("#sheet img").count() == 0
        page.locator("#text").fill("ما عاصمة فرنسا؟ {=باريس ~روما}")  # runs from right to left
        page.get_by_role("button", name="Read this text").click()
        expect(page.locator("#sheet .stem")).to_have_text("ما عاصمة فرنسا؟")
        number, stem = (page.locator(f"#sheet {c}").bounding_box()["x"] for c in (".n", ".stem"))
        assert number > stem, "Arabic is shown from left to right"
        shot("arabic")
        page.locator("#text").fill("What? {=a")
        page.get_by_role("button", name="Read this text").click()
        expect(page.locator("#status.wrong")).to_be_visible()
        expect(page.locator("#save")).to_be_hidden()
        page.set_viewport_size({"width": 390, "height": 800})
        page.get_by_role("button", name="Try an example").click()
        expect(page.locator("#sheet > li")).to_have_count(10)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "scrolls sideways on a phone"
        shot("phone")
        browser.close()
    assert not problems, problems
    assert not sent, f"the page sent data: {sent}"
    print("web page works")


if __name__ == "__main__":
    main(*sys.argv[1:])
