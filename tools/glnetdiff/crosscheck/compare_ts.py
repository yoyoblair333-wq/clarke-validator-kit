"""Compare glnetdiff's TS reader with a Node/esbuild evaluation of the same presets.

Needs node and esbuild (npm i esbuild) in ESBUILD_DIR; not part of verify.py's
stdlib-only path. Result is recorded in results/crosscheck_ts.json.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from glnetdiff.abi import normalize_abi  # noqa: E402
from glnetdiff.extract import JS_ROLES, PRESETS, extract_preset  # noqa: E402
from glnetdiff.sources import load_lock  # noqa: E402

sources, esdir = sys.argv[1], sys.argv[2]
srcs = load_lock(os.path.join(os.path.dirname(HERE), "sources.lock.json"), sources)
rows = []
for spec in PRESETS:
    if spec[2] != "ts":
        continue
    ours = extract_preset(srcs, spec)
    env = dict(os.environ, NODE_PATH=os.path.join(esdir, "node_modules"))
    p = subprocess.run(["node", os.path.join(esdir, "ts_eval.mjs"), srcs[spec[1]].root, spec[3], spec[4]],
                       capture_output=True, text=True, env=env, cwd=esdir)
    node = json.loads(p.stdout)
    same = {"chain_id": ours["chain_id"] == node["id"], "rpc": ours["rpc"] == node["rpc"], "explorer": ours["explorer"] == node["explorer"]}
    for k, role in JS_ROLES.items():
        n = node["roles"].get(k)
        o = ours["contracts"].get(role)
        ne, _ = normalize_abi(n["abi"]) if n else ({}, [])
        same[role] = bool(n and o and n["address"] == o["address"] and ne == o["entries"] and len(n["abi"]) == o["abi_len"])
    rows.append({"preset": spec[0], "agree": same, "all_agree": all(same.values())})
res = {"presets": rows, "pass": all(r["all_agree"] for r in rows)}
print(json.dumps(res, indent=1))
sys.exit(0 if res["pass"] else 1)
