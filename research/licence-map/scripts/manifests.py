#!/usr/bin/env python3
"""Read the licence fields of the frozen package manifests (stdlib only).

For each manifest in prereg.json "manifests" it records the declared licence field(s)
with the line they sit on, verbatim:
  package.json   -> "license"
  pyproject.toml -> [project] license / license-files, and "License ::" classifiers
  Cargo.toml     -> [package] license / license-file (and the class of that file)

Usage: python3 -I manifests.py <clones_dir> <prereg.json> <out.json>
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_spdx import classify  # noqa: E402


def line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def read_manifest(path):
    text = open(path, encoding="utf-8").read()
    rec = {"fields": []}
    base = os.path.basename(path)
    if base == "package.json":
        data = json.loads(text)
        rec["name"] = data.get("name")
        rec["version"] = data.get("version")
        rec["private"] = data.get("private")
        if "license" in data:
            m = re.search(r'"license"\s*:', text)
            rec["fields"].append({"key": "license", "value": data["license"], "line": line_of(text, m.start())})
    elif base == "pyproject.toml":
        m = re.search(r'^name\s*=\s*"([^"]+)"', text, re.M)
        rec["name"] = m.group(1) if m else None
        m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
        rec["version"] = m.group(1) if m else None
        for m in re.finditer(r'^(license(?:-files)?)\s*=\s*(.+)$', text, re.M):
            rec["fields"].append({"key": m.group(1), "value": m.group(2).strip(), "line": line_of(text, m.start())})
        for m in re.finditer(r'"(License ::[^"]+)"', text):
            rec["fields"].append({"key": "classifier", "value": m.group(1), "line": line_of(text, m.start())})
    elif base == "Cargo.toml":
        m = re.search(r'^name\s*=\s*"([^"]+)"', text, re.M)
        rec["name"] = m.group(1) if m else None
        m = re.search(r'^version\s*=\s*(.+)$', text, re.M)
        rec["version"] = m.group(1).strip() if m else None
        for m in re.finditer(r'^(license(?:-file)?(?:\.workspace)?)\s*=\s*(.+)$', text, re.M):
            f = {"key": m.group(1), "value": m.group(2).strip(), "line": line_of(text, m.start())}
            if m.group(1) == "license-file":
                lf = os.path.join(os.path.dirname(path), m.group(2).strip().strip('"'))
                if os.path.isfile(lf):
                    f["file_classes"] = classify(open(lf, encoding="utf-8", errors="replace").read())
            rec["fields"].append(f)
        m = re.search(r'^publish\s*=\s*(.+)$', text, re.M)
        rec["publish"] = m.group(1).strip() if m else None
    return rec


def main(clones, prereg, out):
    spec = json.load(open(prereg))
    res = []
    for m in spec["manifests"]:
        path = os.path.join(clones, m["repo"], m["path"])
        if not os.path.isfile(path):
            res.append({**m, "present": False})
            continue
        res.append({**m, "present": True, **read_manifest(path)})
    json.dump(res, open(out, "w"), indent=1, sort_keys=True)
    for r in res:
        print(r["repo"], r["path"], r.get("name"), r.get("version"), [(f["key"], f["value"]) for f in r.get("fields", [])])


if __name__ == "__main__":
    main(*sys.argv[1:4])
