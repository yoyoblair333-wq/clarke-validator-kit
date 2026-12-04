#!/usr/bin/env python3
"""Check genlayer-js names used in genlayer-docs against the installed package surface.

Usage: python3 js_docs_compare.py DOCS_REPO data/genlayer_js_<ver>_surface.json > data/js_compare.json
The surface file is produced by scripts/js_surface.mjs (exports, chains and client methods).
Checks: `client.<method>(` calls, names imported from "genlayer-js" and "genlayer-js/chains".
"""
import json, os, re, sys

DOCS, SURF = sys.argv[1], sys.argv[2]
s = json.load(open(SURF))
methods, exports, chains = set(s["clientMethods"]), set(s["exports"]), set(s["chains"])
types_ok = {"TransactionStatus", "TransactionHash", "Address", "GenLayerClient", "CalldataEncodable",
            "ExecutionResult", "Account", "GenLayerChain", "TransactionHashVariant"}
hits = []
for dp, _, fs in os.walk(os.path.join(DOCS, "pages")):
    for f in fs:
        if not f.endswith((".md", ".mdx")):
            continue
        p = os.path.join(dp, f)
        txt = open(p, encoding="utf-8").read()
        rel = os.path.relpath(p, DOCS)
        for m in re.finditer(r"\b(?:client|glClient|genlayerClient|readClient|writeClient)\.([A-Za-z_]\w*)\s*\(", txt):
            if m.group(1) not in methods:
                hits.append({"file": rel, "line": txt[: m.start()].count("\n") + 1, "kind": "client method", "name": m.group(1)})
        for m in re.finditer(r"import\s*(?:type\s*)?\{([^}]*)\}\s*from\s*['\"](genlayer-js(?:/[a-z]+)?)['\"]", txt):
            mod = m.group(2)
            for name in [n.strip().split(" as ")[0].replace("type ", "").strip() for n in m.group(1).split(",")]:
                if not name:
                    continue
                pool = chains if mod == "genlayer-js/chains" else (exports | types_ok if mod == "genlayer-js" else None)
                if pool is not None and name not in pool:
                    hits.append({"file": rel, "line": txt[: m.start()].count("\n") + 1, "kind": "import from " + mod, "name": name})
json.dump(hits, sys.stdout, indent=1)
