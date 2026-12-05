#!/usr/bin/env python3
"""Exploratory (not pre-registered): apply the method-B licence fingerprints to every tracked
non-licence file (<= 2 MB) of each clone, to find licence notices written inline in source files.
Also records files that refer to a NOTICE file, and whether a NOTICE file exists in the repo.

Usage: python3 -I inline_notices.py <clones_dir> <prereg.json> <out.json>
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_spdx import classify, is_licence_file, file_list  # noqa: E402

clones, prereg, out = sys.argv[1:4]
res = {}
for repo in [r["repo"] for r in json.load(open(prereg))["repos"]]:
    root = os.path.join(clones, repo)
    hits, notice_refs = [], []
    files = file_list(root)
    notice_files = [f for f in files if os.path.basename(f).upper().startswith("NOTICE")]
    for f in files:
        p = os.path.join(root, f)
        if is_licence_file(f) or os.path.getsize(p) > 2_000_000:
            continue
        text = open(p, "rb").read().decode("utf-8", "replace")
        c = classify(text)
        if c:
            hits.append({"path": f, "classes": c})
        m = re.search(r"See the NOTICE file", text)
        if m:
            notice_refs.append({"path": f, "line": text.count("\n", 0, m.start()) + 1})
    res[repo] = {"inline_notice_files": hits, "notice_file_references": notice_refs, "notice_files": notice_files}
    print(repo, len(hits), len(notice_refs), notice_files)
json.dump(res, open(out, "w"), indent=1, sort_keys=True)
