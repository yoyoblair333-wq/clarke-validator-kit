#!/usr/bin/env python3
"""Copy the library block of greybox_contract.py into examples/claim_check_guarded.py.
   python tools/vendor.py          rewrite the contract
   python tools/vendor.py --check  exit 1 if the contract's copy differs from the library"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "greybox_contract.py")
DST = os.path.join(ROOT, "examples", "claim_check_guarded.py")
BLOCK = re.compile(r"# --- BEGIN greybox_contract ---\n.*?# --- END greybox_contract ---\n", re.S)


def library_block() -> str:
    return BLOCK.search(open(LIB, encoding="utf-8").read()).group(0)


def vendored_block() -> str:
    m = BLOCK.search(open(DST, encoding="utf-8").read())
    return m.group(0) if m else ""


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if library_block() == vendored_block() else 1)
    src = open(DST, encoding="utf-8").read()
    block = library_block()
    src = BLOCK.sub(lambda m: block, src) if BLOCK.search(src) else src.replace("# @@VENDOR@@\n", block)
    open(DST, "w", encoding="utf-8").write(src)
    print("vendored", len(block), "characters")
