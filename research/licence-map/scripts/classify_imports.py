#!/usr/bin/env python3
"""Sort the method-B `genlayer` import hits into three kinds (refinement, not pre-registered):

  contract_file   the `"Depends": "py-genlayer` header sits on a line that starts with `#`
                  within the first 10 lines (the GenLayer contract header convention);
  runtime_import  no such header, but an `import genlayer` / `from genlayer ... import` statement;
  string_mention  only a header string inside code (for example a linter test fixture).

It also stores the verbatim hit lines so the classification can be re-checked without the clones.

Usage: python3 -I classify_imports.py <clones_dir> <scan_dir> <out.json>
"""
import json
import os
import sys

clones, scan_dir, out = sys.argv[1:4]
res = {}
for fn in sorted(os.listdir(scan_dir)):
    s = json.load(open(os.path.join(scan_dir, fn)))
    rows = []
    for h in s["genlayer_contract_imports"]:
        lines = open(os.path.join(clones, s["label"], h["path"]), encoding="utf-8", errors="replace").read().split("\n")
        dl = lines[h["depends_line"] - 1] if h["depends_line"] else None
        il = lines[h["import_line"] - 1] if h["import_line"] else None
        if dl is not None and h["depends_line"] <= 10 and dl.startswith("#"):
            kind = "contract_file"
        elif il is not None:
            kind = "runtime_import"
        else:
            kind = "string_mention"
        rows.append({**h, "depends_text": dl, "import_text": il, "kind": kind})
    res[s["label"]] = rows
json.dump(res, open(out, "w"), indent=1, sort_keys=True)
for k, v in res.items():
    if v:
        print(k, {kk: sum(1 for x in v if x["kind"] == kk) for kk in ("contract_file", "runtime_import", "string_mention")})
