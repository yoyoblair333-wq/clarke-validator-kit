"""Paste cmpguard.py and glshield.py into the contract (GenVM deploys a contract as one file).

    python build.py           writes contracts/comparator_probe.py from src/comparator_probe.py
    python build.py --check   fails if contracts/ is out of date
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "src" / "comparator_probe.py"
OUT = HERE / "contracts" / "comparator_probe.py"
CMPGUARD = HERE / "cmpguard.py"
GLSHIELD = HERE.parent.parent / "integrations" / "glshield" / "glshield.py"


def built() -> str:
    text = SRC.read_text()
    for mark, lib in (("# @@CMPGUARD@@", CMPGUARD), ("# @@GLSHIELD@@", GLSHIELD)):
        assert text.count(mark) == 1, mark
        text = text.replace(mark, lib.read_text().strip())
    return text


def main(check: bool) -> int:
    want = built()
    if check:
        if not OUT.exists() or OUT.read_text() != want:
            print("out of date:", OUT.relative_to(HERE))
            return 1
        return 0
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(want)
    print("built", OUT.relative_to(HERE))
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
