#!/usr/bin/env python3
"""Method B: a standard-library licence scan of one source tree.

For one tree it records:
  * every licence file (LICENSE*, LICENCE*, COPYING*, NOTICE*, UNLICENSE*, LICENSES/*),
    its sha256, and its class by fixed text fingerprints (see FINGERPRINTS);
  * every in-file `SPDX-License-Identifier:` tag, with file and line;
  * for each tagged file, the nearest enclosing licence file (walking up to the root)
    and whether the tag agrees with that file's class (inconsistency type I3);
  * identifiers for which no licence text exists anywhere in the tree;
  * files that import the contract-side `genlayer` module or carry a
    `"Depends": "py-genlayer` header (input to inconsistency type I5).

File universe: `git ls-files` when the tree is a git checkout, otherwise every
regular file under the root. Licence files are not counted as "files needing a tag",
matching the REUSE tool's treatment.

Usage: python3 -I scan_spdx.py <tree> <label> <out.json>
"""
import hashlib
import json
import os
import re
import subprocess
import sys

LICENCE_NAME = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE|UNLICENSE)([._-].*)?$", re.I)
SPDX_TAG = re.compile(r"SPDX-License-Identifier:\s*([^\n\r]*)")
IMPORT_GENLAYER = re.compile(r"^\s*(from\s+genlayer(\.\w+)*\s+import\b|import\s+genlayer(\.\w+)*\s*(,|$|\s+as\b))", re.M)
DEPENDS_HEADER = re.compile(r'"Depends"\s*:\s*"py-genlayer')

# Fixed fingerprints, frozen in PREREGISTRATION.md. Order does not matter; every match is kept.
FINGERPRINTS = [
    ("BUSL-1.1", [r"Business Source License\s+1\.1"]),
    ("MIT", [r"Permission is hereby granted, free of charge, to any person obtaining a copy"]),
    ("Apache-2.0", [r"Apache License", r"Version 2\.0"]),
    ("CC-BY-4.0", [r"Attribution 4\.0 International"]),
    ("BSD-3-Clause", [r"Redistribution and use in source and binary forms", r"Neither the name"]),
    ("BSD-2-Clause", [r"Redistribution and use in source and binary forms", r"(?s)^(?!.*Neither the name)"]),
    ("PSF-2.0", [r"PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2"]),
    ("Zlib", [r"This software is provided 'as-is', without any express or implied\s+warranty"]),
    ("ISC", [r"Permission to use, copy, modify, and(/or)? distribute this software for any\s+purpose with or without fee"]),
    ("GPL", [r"GNU GENERAL PUBLIC LICENSE"]),
    ("LGPL", [r"GNU LESSER GENERAL PUBLIC LICENSE"]),
    ("MPL-2.0", [r"Mozilla Public License,? [Vv]ersion 2\.0"]),
    ("Unlicense", [r"This is free and unencumbered software released into the public domain"]),
]

# SPDX ids each class satisfies when compared with an in-file tag (I3).
CLASS_IDS = {
    "BUSL-1.1": {"BUSL-1.1"}, "MIT": {"MIT"}, "Apache-2.0": {"Apache-2.0"},
    "CC-BY-4.0": {"CC-BY-4.0"}, "BSD-3-Clause": {"BSD-3-Clause"}, "BSD-2-Clause": {"BSD-2-Clause"},
    "PSF-2.0": {"PSF-2.0", "Python-2.0"}, "Zlib": {"Zlib"}, "ISC": {"ISC"},
    "GPL": {"GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "GPL-2.0", "GPL-3.0"},
    "LGPL": {"LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later"},
    "MPL-2.0": {"MPL-2.0"}, "Unlicense": {"Unlicense"},
}


def classify(text):
    hits = []
    for name, pats in FINGERPRINTS:
        if all(re.search(p, text) for p in pats):
            hits.append(name)
    if "BSD-3-Clause" in hits and "BSD-2-Clause" in hits:
        hits.remove("BSD-2-Clause")
    return hits


def first_line_of(text, pattern):
    m = re.search(pattern, text)
    return text.count("\n", 0, m.start()) + 1 if m else None


def file_list(root):
    if os.path.isdir(os.path.join(root, ".git")):
        out = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, check=True).stdout
        files = [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]
        return sorted(p for p in files if os.path.isfile(os.path.join(root, p)) and not os.path.islink(os.path.join(root, p)))
    acc = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in fs:
            full = os.path.join(d, f)
            if os.path.isfile(full) and not os.path.islink(full):
                acc.append(os.path.relpath(full, root))
    return sorted(acc)


def is_licence_file(rel):
    parts = rel.split("/")
    if len(parts) >= 2 and parts[-2] == "LICENSES":
        return True
    return bool(LICENCE_NAME.match(parts[-1]))


def split_expr(expr):
    expr = expr.strip().rstrip("*/-> \t").strip()
    ids = re.findall(r"[A-Za-z0-9][A-Za-z0-9.+-]*", expr)
    return expr, [i for i in ids if i not in ("AND", "OR", "WITH")]


def main(root, label, out_path):
    files = file_list(root)
    lic, tagged, imports = [], [], []
    texts = {}
    for rel in files:
        raw = open(os.path.join(root, rel), "rb").read()
        text = raw.decode("utf-8", "replace")
        if is_licence_file(rel):
            cls = classify(text)
            entry = {"path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "classes": cls}
            if "BUSL-1.1" in cls:
                fields = {}
                for key in ("Licensor", "Licensed Work", "Additional Use Grant", "Change Date", "Change License"):
                    m = re.search(r"^" + re.escape(key) + r":[ \t]*(.*)$", text, re.M)
                    if m:
                        fields[key] = {"line": text.count("\n", 0, m.start()) + 1, "value": m.group(1).strip()}
                entry["busl_fields"] = fields
            for name, pats in FINGERPRINTS:
                if name in cls:
                    entry.setdefault("fingerprint_line", {})[name] = first_line_of(text, pats[0])
            lic.append(entry)
            texts[rel] = cls
            continue
        for m in SPDX_TAG.finditer(text):
            expr, ids = split_expr(m.group(1))
            tagged.append({"path": rel, "line": text.count("\n", 0, m.start()) + 1, "expr": expr, "ids": ids})
        if rel.endswith(".py"):
            im = IMPORT_GENLAYER.search(text)
            dh = DEPENDS_HEADER.search(text)
            if im or dh:
                imports.append({
                    "path": rel,
                    "import_line": text.count("\n", 0, im.start()) + 1 if im else None,
                    "depends_line": text.count("\n", 0, dh.start()) + 1 if dh else None,
                })

    lic_dirs = {}
    for e in lic:
        d = os.path.dirname(e["path"])
        if os.path.basename(d) == "LICENSES":
            continue
        lic_dirs.setdefault(d, []).append(e)

    def nearest(rel):
        d = os.path.dirname(rel)
        while True:
            if d in lic_dirs:
                return d
            if d == "":
                return None
            d = os.path.dirname(d)

    texts_ids = set()
    for e in lic:
        for c in e["classes"]:
            texts_ids |= CLASS_IDS.get(c, set())
        base = os.path.basename(e["path"])
        if os.path.basename(os.path.dirname(e["path"])) == "LICENSES":
            texts_ids.add(os.path.splitext(base)[0])

    i3, unknown = [], []
    tagged_files = sorted({t["path"] for t in tagged})
    for t in tagged:
        nd = nearest(t["path"])
        t["nearest_licence_dir"] = nd
        if nd is None:
            t["nearest_classes"] = []
            continue
        classes = sorted({c for e in lic_dirs[nd] for c in e["classes"]})
        t["nearest_classes"] = classes
        allowed = set()
        for c in classes:
            allowed |= CLASS_IDS.get(c, set())
        if classes and not (set(t["ids"]) & allowed):
            i3.append({"path": t["path"], "line": t["line"], "expr": t["expr"], "nearest_licence_dir": nd, "nearest_classes": classes})
        for i in t["ids"]:
            if i not in texts_ids:
                unknown.append({"path": t["path"], "line": t["line"], "id": i})

    root_lic = [e for e in lic if "/" not in e["path"] or os.path.dirname(e["path"]) == "LICENSES"]
    non_licence = [f for f in files if not is_licence_file(f)]
    result = {
        "label": label,
        "files_total": len(files),
        "files_needing_tag": len(non_licence),
        "files_with_spdx_tag": len(tagged_files),
        "spdx_tags": tagged,
        "licence_files": lic,
        "root_licence_files": [e["path"] for e in root_lic],
        "root_classes": sorted({c for e in root_lic for c in e["classes"]}),
        "i3_header_vs_nearest_licence": i3,
        "ids_without_licence_text": unknown,
        "genlayer_contract_imports": imports,
    }
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1, sort_keys=True)
    print(f"{label}: files={len(files)} needing_tag={len(non_licence)} tagged={len(tagged_files)} "
          f"licence_files={len(lic)} root={result['root_classes']} I3={len(i3)} unknown_ids={len(unknown)} "
          f"genlayer_imports={len(imports)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
