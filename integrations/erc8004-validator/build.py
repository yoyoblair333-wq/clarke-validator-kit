"""Inline glshield (../glshield/glshield.py), cmpguard (../../research/comparator-greyboxing/cmpguard.py),
both unchanged, and src/ercval.py into the contract: GenVM deploys a contract as one file.

    python build.py           writes contracts/erc8004_validator.py from src/erc8004_validator.py
    python build.py --check   fails if contracts/ is out of date
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
KIT = HERE.parent.parent
PARTS = {
    "# @@GLSHIELD@@": HERE.parent / "glshield" / "glshield.py",
    "# @@CMPGUARD@@": KIT / "research" / "comparator-greyboxing" / "cmpguard.py",
    "# @@ERCVAL@@": HERE / "src" / "ercval.py",
}


def built() -> str:
    text = (HERE / "src" / "erc8004_validator.py").read_text()
    for mark, path in PARTS.items():
        assert text.count(mark) == 1, f"put exactly one '{mark}' line in src/erc8004_validator.py"
        text = text.replace(mark, path.read_text().strip())
    return text


def main(check: bool) -> int:
    out = HERE / "contracts" / "erc8004_validator.py"
    want = built()
    if check:
        if not out.exists() or out.read_text() != want:
            print("out of date:", out.relative_to(HERE))
            return 1
        return 0
    out.parent.mkdir(exist_ok=True)
    out.write_text(want)
    print("built", out.relative_to(HERE))
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
