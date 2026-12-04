#!/usr/bin/env python3
"""
Paste the two libraries into the single-file arena contract.

    python tools/vendor.py           rewrite contracts/league_arena.py in place
    python tools/vendor.py --check   exit 1 if the contract's copies differ from the libraries

The contract keeps everything outside the BEGIN/END markers (its header and its class); only the
library blocks are replaced. league/greybox_lib.py is itself a verbatim copy of
../greyboxing-contracts/greybox_contract.py (tests/test_core.py checks that too).
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, "contracts", "league_arena.py")
BLOCKS = (("greybox_contract", os.path.join(ROOT, "league", "greybox_lib.py")),
          ("arena_core", os.path.join(ROOT, "league", "arena_core.py")))


def block(path, name):
    src = open(path, encoding="utf-8").read()
    m = re.search(r"# --- BEGIN %s ---\n.*?# --- END %s ---\n" % (name, name), src, re.S)
    if not m:
        raise SystemExit("no %s block in %s" % (name, path))
    return m.group(0)


def build(current):
    out = current
    for name, path in BLOCKS:
        out, n = re.subn(r"# --- BEGIN %s ---\n.*?# --- END %s ---\n" % (name, name),
                         lambda _m, b=block(path, name): b, out, flags=re.S)
        if n != 1:
            raise SystemExit("contract must hold exactly one %s block" % name)
    return out


if __name__ == "__main__":
    cur = open(CONTRACT, encoding="utf-8").read()
    new = build(cur)
    if "--check" in sys.argv:
        print("contract copies match the libraries" if new == cur else "contract copies are STALE")
        sys.exit(0 if new == cur else 1)
    open(CONTRACT, "w", encoding="utf-8").write(new)
    print("wrote", os.path.relpath(CONTRACT, ROOT))
