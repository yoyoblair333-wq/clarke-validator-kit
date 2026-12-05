#!/usr/bin/env python3
"""Build contracts/py_support_probe.py from scripts/probe_template.py.

    python3.13 -I scripts/build_probe.py

Fills __STDLIB_NAMES__ with sorted(sys.stdlib_module_names) of the running CPython 3.13
interpreter (290 names). The list is a per-minor-version constant in CPython, so any 3.13.x
gives the same list; the script refuses to run on another minor version.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

if sys.version_info[:2] != (3, 13):
    sys.exit("needs CPython 3.13")
names = sorted(sys.stdlib_module_names)
lines = ["["]
row = "   "
for n in names:
    item = ' "%s",' % n
    if len(row) + len(item) > 96:
        lines.append(row)
        row = "   "
    row += item
lines.append(row)
lines.append("]")
tpl = open(os.path.join(HERE, "probe_template.py"), encoding="utf-8").read()
assert tpl.count("__STDLIB_NAMES__") == 1
out = tpl.replace("__STDLIB_NAMES__", "\n".join(lines))
os.makedirs(os.path.join(ROOT, "contracts"), exist_ok=True)
open(os.path.join(ROOT, "contracts", "py_support_probe.py"), "w", encoding="utf-8").write(out)
print(len(names), "stdlib names written")
