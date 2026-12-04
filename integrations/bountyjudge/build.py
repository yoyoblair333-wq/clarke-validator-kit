"""Inline glgit, glshield and bountyjudge into each contract in src/ (GenVM deploys one file).

The two libraries are read from their own folders in this kit (../glgit, ../glshield), not copied,
so a fix there reaches BountyJudge on the next build.

    python build.py           writes contracts/<name>.py from src/<name>.py
    python build.py --check   fails if contracts/ is out of date
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIBS = {
    "# @@GLGIT@@": HERE.parent / "glgit" / "glgit.py",
    "# @@GLSHIELD@@": HERE.parent / "glshield" / "glshield.py",
    "# @@BOUNTYJUDGE@@": HERE / "bountyjudge.py",
}


def built(src: pathlib.Path) -> str:
    text = src.read_text()
    for mark, lib in LIBS.items():
        assert text.count(mark) == 1, f"{src.name}: needs exactly one '{mark}' line"
        text = text.replace(mark, lib.read_text().strip())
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
