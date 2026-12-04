"""Inline glshield (reused unchanged from ../glshield/glshield.py) and src/courtlib.py into the
RefundCourt contract: GenVM deploys a contract as one file.

    python build.py           writes contracts/refund_court.py from src/refund_court.py
    python build.py --check   fails if contracts/ is out of date
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
PARTS = {
    "# @@GLSHIELD@@": HERE.parent / "glshield" / "glshield.py",
    "# @@COURTLIB@@": HERE / "src" / "courtlib.py",
}


def built() -> str:
    text = (HERE / "src" / "refund_court.py").read_text()
    for mark, path in PARTS.items():
        assert text.count(mark) == 1, f"put exactly one '{mark}' line in src/refund_court.py"
        text = text.replace(mark, path.read_text().strip())
    return text


def main(check: bool) -> int:
    out = HERE / "contracts" / "refund_court.py"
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
