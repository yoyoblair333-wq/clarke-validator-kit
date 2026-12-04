"""Inline glsports.py into each contract in src/ (GenVM contracts are deployed as one file)."""
import pathlib
HERE = pathlib.Path(__file__).resolve().parent
lib = (HERE / "glsports.py").read_text().strip()
for src in sorted((HERE / "src").glob("*.py")):
    text = src.read_text()
    assert "# @@GLSPORTS@@" in text, src
    (HERE / "contracts" / src.name).write_text(text.replace("# @@GLSPORTS@@", lib))
    print("built", src.name)
