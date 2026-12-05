"""Run the W2xx checks of genvm-linter-direct-mode.patch over the corpus and compare with the amended detectors.

Usage: python3 lint_patch/corpus_counts.py <genvm-linter checkout with the patch applied>/src
Writes lint_patch/corpus_counts.json. Needs data/raw/sources (not in the public repository).
"""
import collections
import csv
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1]
for name, path in (("genvm_linter", "genvm_linter"), ("genvm_linter.lint", "genvm_linter/lint")):
    m = types.ModuleType(name)      # load the lint package without the CLI's network dependencies
    m.__path__ = [os.path.join(src, path)]
    sys.modules[name] = m
from genvm_linter.lint.direct_mode import check_direct_mode  # noqa: E402

S = [s for s in csv.DictReader(open(os.path.join(ROOT, "data", "sources.csv"))) if s["parses"] == "1"]
by = collections.defaultdict(set)
for s in S:
    text = open(os.path.join(ROOT, "data", "raw", "sources", s["key"] + ".py"), encoding="utf-8", errors="replace").read()
    for w in check_direct_mode(text):
        by[w.code].add(s["label"])
a1 = collections.defaultdict(set)
for f in csv.DictReader(open(os.path.join(ROOT, "data", "findings_a1.csv"))):
    a1[f["rule"]].add(f["label"])
out = {}
for code in sorted(by):
    r = "R" + code[2:]
    out[code] = {"sources": len(by[code]), "amended_detector_sources": len(a1[r]),
                 "only_linter": len(by[code] - a1[r]), "only_detector": len(a1[r] - by[code])}
json.dump(out, open(os.path.join(ROOT, "lint_patch", "corpus_counts.json"), "w"), indent=1, sort_keys=True)
print(json.dumps(out, indent=1))
