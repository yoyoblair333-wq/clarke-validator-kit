"""Compare glnetdiff's static reading of genlayer-py presets with the installed package.

Run with a Python that has the pinned genlayer-py installed (pip install <sources>/genlayer-py).
Result is recorded in results/crosscheck_py.json.
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from glnetdiff.abi import normalize_abi  # noqa: E402
from glnetdiff.extract import PRESETS, PY_ROLES, extract_preset  # noqa: E402
from glnetdiff.sources import load_lock  # noqa: E402

srcs = load_lock(os.path.join(os.path.dirname(HERE), "sources.lock.json"), sys.argv[1])
rows = []
for spec in PRESETS:
    if spec[2] != "py":
        continue
    ours = extract_preset(srcs, spec)
    modname = spec[3][:-3].replace("/", ".")
    importlib.import_module(modname)
    chain = getattr(sys.modules[modname], spec[4])
    get = (lambda o, k: o[k] if isinstance(o, dict) else getattr(o, k))
    same = {"chain_id": ours["chain_id"] == chain.id,
            "rpc": ours["rpc"] == get(chain, "rpc_urls")["default"]["http"][0],
            "explorer": ours["explorer"] == get(chain, "block_explorers")["default"]["url"]}
    for k, role in PY_ROLES.items():
        c = getattr(chain, k)
        ne, _ = normalize_abi(c["abi"])
        o = ours["contracts"][role]
        same[role] = c["address"] == o["address"] and ne == o["entries"] and len(c["abi"]) == o["abi_len"]
    rows.append({"preset": spec[0], "agree": same, "all_agree": all(same.values())})
res = {"presets": rows, "pass": all(r["all_agree"] for r in rows)}
print(json.dumps(res, indent=1))
sys.exit(0 if res["pass"] else 1)
