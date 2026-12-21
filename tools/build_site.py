"""Build the web page into a folder: python tools/build_site.py site   (needs pip and network access)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--quiet", "--wheel-dir", tmp, str(ROOT)], check=True)
        # jsonschema and what it needs come with Pyodide; these two do not
        for name in ("quizbridge", "markdown"):
            wheel, = (w for w in Path(tmp).glob("*.whl") if w.name.lower().startswith(name + "-"))
            shutil.copy(wheel, out / f"{name}.whl")
    shutil.copy(ROOT / "web" / "index.html", out)
    shutil.copy(ROOT / "examples" / "ai-draft.json", out)


if __name__ == "__main__":
    main(sys.argv[1])
