#!/usr/bin/env python3
"""Explain, file by file, why the REUSE tool's file count differs from method B's
(files tracked by git, regular, not symlinks, not licence files).

Usage: python3 -I universe_diff.py <clones_dir> <reuse_dir> <out.json>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_spdx import file_list, is_licence_file  # noqa: E402

clones, reuse_dir, out = sys.argv[1:4]
res = {}
for fn in sorted(os.listdir(reuse_dir)):
    if not fn.endswith(".json"):
        continue
    repo = fn[:-5]
    a = {f["path"] for f in json.load(open(os.path.join(reuse_dir, fn)))["files"]}
    b = {f for f in file_list(os.path.join(clones, repo)) if not is_licence_file(f)}
    only_b = sorted(b - a)
    causes = {}
    for f in only_b:
        size = os.path.getsize(os.path.join(clones, repo, f))
        cause = "empty file (REUSE skips zero-byte files)" if size == 0 else "other"
        causes.setdefault(cause, []).append(f)
    res[repo] = {"A": len(a), "B": len(b), "only_in_A": sorted(a - b), "only_in_B": causes}
    print(repo, len(a), len(b), len(a - b), {k: len(v) for k, v in causes.items()})
json.dump(res, open(out, "w"), indent=1, sort_keys=True)
