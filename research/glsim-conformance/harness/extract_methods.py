"""Static method inventory (pre-registration input).

Scans pinned checkouts for JSON-RPC method names:
  - SDK call sites: genlayer-js 2.2.0 (87ddb68) src/**/*.ts, genlayer-py 0.20 (38dc2be) genlayer_py/**/*.py
  - GLSim registered methods: genlayer-testing-suite aa8f27f glsim/server.py RPC_METHODS
  - Studio registered methods: genlayer-studio v0.123.6 (41c7366) backend/protocol_rpc/rpc_methods.py @rpc.method(...)

python3 -I harness/extract_methods.py SRC_DIR OUT_JSON
SRC_DIR holds the checkouts named genlayer-js, genlayer-py, genlayer-testing-suite, genlayer-studio.
"""
import json
import os
import re
import sys

NAME = re.compile(r"""["'`]((?:eth|gen|sim|net|personal|wallet)_[A-Za-z]+)["'`]""")


def scan(root, sub, exts):
    hits = {}
    base = os.path.join(root, sub)
    for d, _, fs in os.walk(base):
        if "node_modules" in d or "/tests" in d or "/test" in d.replace(base, ""):
            continue
        for f in sorted(fs):
            if not f.endswith(exts) or f.endswith((".test.ts", ".spec.ts")):
                continue
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            for i, line in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                for m in NAME.finditer(line):
                    hits.setdefault(m.group(1), []).append(f"{rel}:{i}")
    return {k: sorted(set(v), key=lambda s: (s.split(":")[0], int(s.split(":")[1]))) for k, v in sorted(hits.items())}


def glsim_methods(root):
    p = os.path.join(root, "genlayer-testing-suite/glsim/server.py")
    lines = open(p, encoding="utf-8").read().splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("RPC_METHODS = {"))
    out = {}
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("}"):
            break
        m = re.match(r'\s+"([A-Za-z_]+)":', lines[i])
        if m:
            out[m.group(1)] = f"genlayer-testing-suite/glsim/server.py:{i + 1}"
    return out


def studio_methods(root):
    p = os.path.join(root, "genlayer-studio/backend/protocol_rpc/rpc_methods.py")
    out = {}
    for i, l in enumerate(open(p, encoding="utf-8"), 1):
        m = re.search(r'@rpc\.method\(\s*"([A-Za-z_]+)"', l)
        if m:
            out[m.group(1)] = f"genlayer-studio/backend/protocol_rpc/rpc_methods.py:{i}"
    return out


def main():
    root, out = sys.argv[1], sys.argv[2]
    js = scan(root, "genlayer-js/src", (".ts",))
    py = scan(root, "genlayer-py/genlayer_py", (".py",))
    g = glsim_methods(root)
    s = studio_methods(root)
    # wallet_*/personal_* and genlayer-js PROVIDER_METHODS (src/client/client.ts:39-46) go to the browser
    # wallet when the account is an address; sim_config is a request field name, not a method.
    wallet = {"eth_accounts", "eth_requestAccounts", "eth_sendTransaction", "eth_signTransaction"}
    not_rpc = {k for k in set(js) | set(py) if k.startswith(("wallet_", "personal_")) or k == "sim_config" or k in wallet}
    sdk = sorted((set(js) | set(py)) - not_rpc)
    rows = []
    for m in sdk:
        rows.append({"method": m, "js_sites": js.get(m, []), "py_sites": py.get(m, []),
                     "glsim": g.get(m), "studio": s.get(m)})
    doc = {"glsim_registered": g, "studio_registered": s, "sdk_methods": rows,
           "excluded_not_node_rpc": sorted(not_rpc),
           "sdk_called_missing_in_glsim": [r["method"] for r in rows if not r["glsim"]],
           "sdk_called_missing_in_studio": [r["method"] for r in rows if not r["studio"]],
           "glsim_only": sorted(set(g) - set(s)), "counts": {"glsim": len(g), "studio": len(s), "sdk": len(rows)}}
    json.dump(doc, open(out, "w"), indent=1, sort_keys=True)
    open(out, "a").write("\n")
    print(json.dumps(doc["counts"]), "missing in GLSim:", doc["sdk_called_missing_in_glsim"])
    print("missing in Studio:", doc["sdk_called_missing_in_studio"], "glsim-only:", doc["glsim_only"])


main()
