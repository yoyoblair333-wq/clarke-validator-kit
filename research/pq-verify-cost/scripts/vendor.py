#!/usr/bin/env python3
"""Paste the library block of pqv.py into contracts/pq_verify.py.
   python scripts/vendor.py          rewrite the contract's library block
   python scripts/vendor.py --check  exit 1 if the contract's copy differs from pqv.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "pqv.py")
DST = os.path.join(ROOT, "contracts", "pq_verify.py")
BLOCK = re.compile(r"# --- BEGIN pqv ---\n.*?# --- END pqv ---\n", re.S)


def library_block():
    return BLOCK.search(open(LIB, encoding="utf-8").read()).group(0)


def vendored_block():
    m = BLOCK.search(open(DST, encoding="utf-8").read())
    return m.group(0) if m else ""


if __name__ == "__main__":
    if "--check" in sys.argv:
        same = library_block() == vendored_block()
        print("contract copy of pqv:", "identical" if same else "DIFFERS")
        sys.exit(0 if same else 1)
    src = open(DST, encoding="utf-8").read()
    block = library_block()
    src = BLOCK.sub(lambda m: block, src)
    open(DST, "w", encoding="utf-8").write(src)
    print("vendored", len(block), "characters")
