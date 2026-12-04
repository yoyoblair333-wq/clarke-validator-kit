#!/usr/bin/env python3
"""List every `gl.<path>` attribute chain used in genlayer-docs code and check whether it is
defined in the GenVM Python standard library (runners/genlayer-py-std/src/genlayer) at a given ref.

Usage: python3 contract_api_check.py DOCS_REPO GENVM_REPO REF > data/contract_api_<ref>.json
Resolution is static: a chain gl.a.b is "found" if the std library source defines or re-exports
the final name `b` in the module/namespace reached through `a` (checked by text search for
`def b`, `class b`, `b =`, `import ... b` or `'b'` in __all__ within genlayer/). This is a
coarse check: a "missing" result means the name does not occur anywhere as a definition, so it is
reported for manual review, not as a finding by itself.
"""
import json, os, re, subprocess, sys
from collections import defaultdict

DOCS, GENVM, REF = sys.argv[1:4]
files = subprocess.run(["git", "-C", GENVM, "ls-tree", "-r", "--name-only", REF, "runners/genlayer-py-std/src/genlayer"],
                       capture_output=True, text=True).stdout.split()
src = "\n".join(subprocess.run(["git", "-C", GENVM, "show", f"{REF}:{f}"], capture_output=True, text=True).stdout
                for f in files if f.endswith((".py", ".pyi")))


def defined(name):
    pats = [rf"\bdef {name}\b", rf"\bclass {name}\b", rf"^\s*{name}\s*[:=]", rf"\bimport\b[^\n]*\b{name}\b",
            rf"['\"]{name}['\"]", rf"\bas {name}\b"]
    return any(re.search(p, src, re.M) for p in pats)


uses = defaultdict(list)
for dp, _, fs in os.walk(os.path.join(DOCS, "pages")):
    for f in fs:
        if f.endswith((".md", ".mdx")):
            p = os.path.join(dp, f)
            for n, line in enumerate(open(p, encoding="utf-8"), 1):
                for m in re.finditer(r"\bgl\.([a-zA-Z_][\w]*(?:\.[a-zA-Z_]\w*)*)", line):
                    uses[m.group(1)].append(f"{os.path.relpath(p, DOCS)}:{n}")
res = {"ref": REF, "files": len(files), "checked": {}}
for chain, where in sorted(uses.items()):
    parts = chain.split(".")
    missing = [p for p in parts if not defined(p)]
    res["checked"][chain] = {"n": len(where), "missing_parts": missing, "examples": where[:4]}
json.dump(res, sys.stdout, indent=1)
