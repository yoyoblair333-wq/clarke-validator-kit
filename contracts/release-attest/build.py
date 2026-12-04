"""Inline glgit (integrations/glgit/glgit.py, MIT, same kit) into src/release_attest.py.
GenVM contracts deploy as one file, so the library is vendored at build time:
    python build.py   ->  contracts/release_attest.py"""
import pathlib
HERE = pathlib.Path(__file__).resolve().parent
lib = (HERE.parents[1] / "integrations" / "glgit" / "glgit.py").read_text().strip()
note = "# Vendored from clarke-validator-kit/integrations/glgit/glgit.py (MIT) by build.py; do not edit here.\n"
for src in sorted((HERE / "src").glob("*.py")):
    text = src.read_text()
    assert "# @@GLGIT@@" in text, src
    (HERE / "contracts" / src.name).write_text(text.replace("# @@GLGIT@@", note + lib))
    print("built", src.name)
