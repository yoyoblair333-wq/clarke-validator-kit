"""Inline glshield.py and proposalguard.py into each contract in src/ (GenVM deploys one file).

    python build.py           writes contracts/<name>.py from src/<name>.py
    python build.py --check   fails if contracts/ is out of date

glshield is read from ../glshield/glshield.py (the kit's copy, unchanged). Lines of
proposalguard.py marked "# offline-only" (its offline import of glshield) are dropped.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
GLS = (HERE.parent / "glshield" / "glshield.py").read_text().strip()
PG = "\n".join(l for l in (HERE / "proposalguard.py").read_text().strip().splitlines() if not l.endswith("# offline-only"))
MARKS = {"# @@GLSHIELD@@": GLS, "# @@PROPOSALGUARD@@": PG}


def built(src: pathlib.Path) -> str:
    text = src.read_text()
    for mark, lib in MARKS.items():
        assert text.count(mark) == 1, f"{src.name}: put exactly one '{mark}' line under 'from genlayer import *'"
        text = text.replace(mark, lib)
    return text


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
