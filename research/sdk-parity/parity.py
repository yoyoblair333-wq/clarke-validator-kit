#!/usr/bin/env python3 -I
"""parity.py JS_DTS PY_CLIENT_FILE PY_VESTING_FILE OUT.json
Method names on the client object: genlayer-js (types in the published index d.ts) vs genlayer-py (class GenLayerClient
plus module-level vesting functions in the published wheel). Static, offline."""
import sys, re, ast, json, os
dts, pyclient, pyvest, out = sys.argv[1:5]
def snake(s): return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", s).lower()
src = open(dts).read().split("\n")
def block(start_pat, end_pat):
    i = next(k for k, l in enumerate(src) if re.match(start_pat, l))
    names = set()
    for l in src[i + 1:]:
        if re.match(end_pat, l): break
        m = re.match(r"^    ([a-zA-Z]\w*)\??:", l)
        if m: names.add(m.group(1))
    return names
staking = block(r"^interface StakingActions \{", r"^\}")
vesting = block(r"^interface VestingActions \{", r"^\}")
client = block(r"^type GenLayerClient<", r"^\} & StakingActions")
client -= {"request", "advanced"}
js = {"client": client, "staking": staking - {"getStakingContract", "parseStakingAmount", "formatStakingAmount"}, "vesting": vesting}
tree = ast.parse(open(pyclient).read())
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "GenLayerClient")
pyc = {n.name for n in cls.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")}
vt = ast.parse(open(pyvest).read())
pyv = {n.name for n in vt.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")}
py_all = pyc | pyv
def pymatch(j):
    s = snake(j)
    for c in (s, re.sub(r"^get_", "", s)):
        if c in py_all: return c
    return None
res = {"js_client": len(js["client"]), "js_staking": len(js["staking"]), "js_vesting": len(js["vesting"]),
       "py_client_class": len(pyc), "py_vesting_module_functions": len(pyv)}
alljs = js["client"] | js["staking"] | js["vesting"]
matched = {j: pymatch(j) for j in alljs}
res["js_with_py_match"] = sum(1 for v in matched.values() if v)
res["only_js"] = sorted(j for j, v in matched.items() if not v)
used = {v for v in matched.values() if v}
res["only_py"] = sorted(py_all - used)
res["py_vesting_on_client_class"] = sorted(pyv & pyc)
json.dump(res, open(out, "w"), indent=1)
print(json.dumps(res, indent=1))
