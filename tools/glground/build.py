#!/usr/bin/env python3
"""Paste glground.py (between its BEGIN/END markers) into the probe contract.

    python3 build.py           write contracts/ground_probe.py from src/
    python3 build.py --check   exit 1 if a contract's copy differs from the library by one character
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(ROOT, "glground.py")
BLOCK = re.compile(r"# --- BEGIN glground ---\n.*?# --- END glground ---\n", re.S)
PAIRS = [("src/ground_probe.py", "contracts/ground_probe.py")]


def library_block() -> str:
    return BLOCK.search(open(LIB, encoding="utf-8").read()).group(0)


def vendored_block(path: str) -> str:
    m = BLOCK.search(open(os.path.join(ROOT, path), encoding="utf-8").read())
    return m.group(0) if m else ""


def build(src: str) -> str:
    text = open(os.path.join(ROOT, src), encoding="utf-8").read()
    assert text.count("# @@VENDOR@@\n") == 1, src
    return text.replace("# @@VENDOR@@\n", library_block())


def main(argv):
    if "--check" in argv:
        bad = [dst for src, dst in PAIRS if not os.path.exists(os.path.join(ROOT, dst))
               or open(os.path.join(ROOT, dst), encoding="utf-8").read() != build(src)]
        print("vendored copies:", "OK" if not bad else "DIFFER " + ", ".join(bad))
        return 1 if bad else 0
    for src, dst in PAIRS:
        with open(os.path.join(ROOT, dst), "w", encoding="utf-8") as f:
            f.write(build(src))
        print("wrote", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
