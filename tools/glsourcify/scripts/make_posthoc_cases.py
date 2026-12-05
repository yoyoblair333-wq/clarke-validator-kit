"""Post-hoc control, added after the first graded run (README, deviation D2). Not part of the pre-registered 49.

C03 as pre-registered added trailing spaces inside the module docstring, which changes the program, so its
expected verdict was wrong. C03b is what C03 meant: trailing spaces only on lines outside string literals.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = open(os.path.join(ROOT, "contracts", "demo_target.py"), encoding="utf-8").read()
lines = B.split("\n")
# lines 1-5 are the header and the docstring; every later line is outside any string literal
out = [l if i < 5 or not l.strip() else l + "   " for i, l in enumerate(lines)]
open(os.path.join(ROOT, "cases", "posthoc", "C03b.claimed.bin"), "wb").write("\n".join(out).encode("utf-8"))
json.dump({"cases": [{"id": "C03b", "description": "trailing spaces on every code line outside string literals (post-hoc)",
                      "onchain": "base.py", "claimed": "../posthoc/C03b.claimed.bin", "expect": {"source_match": "EQUIVALENT"}}]},
          open(os.path.join(ROOT, "cases", "posthoc_expected.json"), "w"), indent=1)
print("C03b written")
