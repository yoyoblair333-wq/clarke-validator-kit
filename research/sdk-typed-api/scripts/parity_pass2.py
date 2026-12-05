"""M5 pass 2 (stdlib only): pairs that match by meaning, plus JS client methods that exist in Python
only as free functions (not bound on GenLayerClient). Also the post-hoc signature re-check with the two
systematic renames (transaction_hash<->hash, transaction_id<->tx_id) and 'opaque' JS options types.

Usage: python3 -I scripts/parity_pass2.py <parity_raw.json> <genlayer-py checkout> <out.json>
"""
import ast, json, os, sys
raw = json.load(open(sys.argv[1])); gp = sys.argv[2]
# Manual semantic pairs, frozen in this file: python client name -> (js name, kind, reason)
SEMANTIC = {
    "active_validators": ("getActiveValidators", "rename", "same read, JS adds get_ prefix"),
    "active_validators_count": ("getActiveValidatorsCount", "rename", "same read, JS adds get_ prefix"),
    "joined_validators": ("getJoinedValidators", "rename", "same read, JS adds get_ prefix"),
    "joined_validators_count": ("getJoinedValidatorsCount", "rename", "same read, JS adds get_ prefix"),
    "banned_validators": ("getBannedValidators", "rename", "same read, JS adds get_ prefix"),
    "staking_epoch": ("getCurrentEpoch", "rename", "current staking epoch"),
    "get_validator_join_context": ("getValidatorRegistrationContext", "rename", "both return OperatorRegistrationContext"),
    "validator_min_stake": ("getEpochInfo", "partial", "JS exposes it only as EpochInfo.validatorMinStake"),
    "delegator_min_stake": ("getEpochInfo", "partial", "JS exposes it only as EpochInfo.delegatorMinStake"),
}
def snake(n):
    import re; return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", n).lower()
free = {}
for mod in ("genlayer_py/staking/actions.py", "genlayer_py/vesting/actions.py", "genlayer_py/contracts/actions.py", "genlayer_py/transactions/actions.py", "genlayer_py/accounts/actions.py"):
    p = os.path.join(gp, mod)
    for n in ast.parse(open(p).read()).body:
        if isinstance(n, ast.FunctionDef) and not n.name.startswith("_"):
            free[n.name] = {"file": "genlayer-py@38dc2be:" + mod, "line": n.lineno}
js = raw["js"]; py = raw["python"]
semantic = []
for p, (j, kind, why) in SEMANTIC.items():
    assert p in raw["python_only"] and j in js, (p, j)
    semantic.append({"python": p, "py_line": py[p]["line"], "js": j, "js_file": js[j]["file"], "js_line": js[j]["line"], "kind": kind, "reason": why})
used_js = {s["js"] for s in semantic}
free_only = []
for j in sorted(js):
    if snake(j) in raw["js_only"] and j not in used_js and snake(j) in free:
        free_only.append({"js": j, "js_file": js[j]["file"], "js_line": js[j]["line"], "python_free_function": snake(j), **{"py_" + k: v for k, v in free[snake(j)].items()}})
py_only = [p for p in raw["python_only"] if p not in SEMANTIC]
js_only = sorted(snake(j) for j in js if snake(j) in raw["js_only"] and j not in used_js and snake(j) not in free)
# post-hoc signature re-check
RENAME = {"transaction_hash": "hash", "transaction_id": "tx_id"}
sig = []
for m in raw["match_detail"]:
    a = {RENAME.get(x, x) for x in m["py_params"]}; b = set(m["js_params"])
    if b in ({"options"}, {"args"}) and a != b: cls = "opaque (JS takes a named options type)"
    elif a == b: cls = "same"
    elif b < a: cls = "python-only params"
    elif a < b: cls = "js-only params"
    else: cls = "both differ"
    sig.append({"python": m["python"], "class_prereg": m["signature"], "class_after_renames": cls, "python_only_params": sorted(a - b), "js_only_params": sorted(b - a)})
out = {"semantic_pairs": semantic, "js_method_python_free_function": free_only, "python_only_after_pass2": py_only,
       "js_only_after_pass2": js_only, "one_sdk_only_after_pass2": len(py_only) + len(js_only), "signature_recheck": sig}
json.dump(out, open(sys.argv[3], "w"), indent=1)
from collections import Counter
print("semantic pairs", len(semantic), "| JS method = Python free function", len(free_only), "| python-only", py_only, "| js-only", len(js_only))
print(Counter(s["class_after_renames"] for s in sig))
