"""Inline the vendored glshield and glevidence (byte copies of ../glshield/glshield.py and
../glevidence/glevidence.py, checked by a test) and glmultisource.py into each contract in src/
(GenVM deploys one file). src/source_probe.py has no marker and is copied as is.

    python build.py           writes contracts/<name>.py
    python build.py --check   fails if contracts/ is out of date
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
MARK = "# @@GLMULTISOURCE@@"


def lib() -> str:
    return "\n\n\n".join((HERE / p).read_text().strip() for p in
                         ("vendor/glshield.py", "vendor/glevidence.py", "glmultisource.py"))


def built(src: pathlib.Path) -> str:
    text = src.read_text()
    n = text.count(MARK)
    assert n <= 1, f"{src.name}: at most one '{MARK}' line"
    return text.replace(MARK, lib()) if n else text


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
