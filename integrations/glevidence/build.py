"""Inline glshield (vendored, byte-identical to ../glshield/glshield.py) and glevidence.py into each
contract in src/ (GenVM contracts deploy as one file).

    python build.py           writes contracts/<name>.py from src/<name>.py
    python build.py --check   fails if contracts/ is out of date
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIB = (HERE / "vendor" / "glshield.py").read_text().strip() + "\n\n\n" + (HERE / "glevidence.py").read_text().strip()
MARK = "# @@GLEVIDENCE@@"


def built(src: pathlib.Path) -> str:
    text = src.read_text()
    assert text.count(MARK) == 1, f"{src.name}: put exactly one '{MARK}' line under 'from genlayer import *'"
    return text.replace(MARK, LIB)


def main(check: bool) -> int:
    bad = 0
    (HERE / "contracts").mkdir(exist_ok=True)
    for src in sorted((HERE / "src").glob("*.py")):
        out = HERE / "contracts" / src.name
        want = built(src)
        if check:
            if not out.exists() or out.read_text() != want:
                print("out of date:", out.relative_to(HERE))
                bad += 1
        else:
            out.write_text(want)
            print("built", out.relative_to(HERE))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
