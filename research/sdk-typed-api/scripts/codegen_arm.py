"""M7 step 2: generate typed readers with genlayer-py main's generate_contract_types and plant two misuses.

Usage: <vmain>/bin/python -I scripts/codegen_arm.py <schema_reads.jsonl> <out dir>
Writes <out>/gen_<B>.py (generated), <out>/use_<B>.py (planted calls, lines tagged PLANT-a / PLANT-b),
and <out>/plan.json. Type-check afterwards with pyright strict (see README).
"""
import json, os, sys
from genlayer_py import generate_contract_types
src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
VALID = {"int": "0", "string": "''", "bool": "False", "bytes": "b''", "address": "CalldataAddress(bytes(20))", "null": "None", "any": "None"}
WRONG = {"int": "'x'", "string": "0", "bool": "'x'", "bytes": "0", "address": "0"}
def valid(t):
    if isinstance(t, str) and t in VALID: return VALID[t]
    if isinstance(t, str) and t == "array" or isinstance(t, list): return "[]"
    if isinstance(t, str) and t == "dict": return "{}"
    if isinstance(t, dict) and set(t) == {"$or"}: return valid(t["$or"][0])
    if isinstance(t, dict) and set(t) == {"$dict"}: return "{}"
    return "cast('Any', None)"
plan = {}
for line in open(src):
    rec = json.loads(line)
    if "result" not in rec["response"]: continue
    b, schema = rec["block"], rec["response"]["result"]
    cls = f"C_{b}"
    entry = {"variant": rec["variant"], "readonly": sorted(m for m, v in schema["methods"].items() if v["readonly"])}
    try:
        code = generate_contract_types(schema, class_name=cls)
    except Exception as e:
        entry["generate_error"] = f"{type(e).__name__}: {e}"; plan[b] = entry; continue
    open(os.path.join(out, f"gen_{b}.py"), "w").write(code)
    entry["skipped_comments"] = [l.strip() for l in code.splitlines() if l.strip().startswith("# Skipped method")]
    lines = ["from typing import Any, cast", "from eth_typing import ChecksumAddress",
             "from genlayer_py.client.genlayer_client import GenLayerClient", "from genlayer_py.types import CalldataAddress",
             f"from gen_{b} import {cls}", "", "", "def use(client: GenLayerClient, addr: ChecksumAddress) -> None:",
             f"    c = {cls}(client, addr)", "    print(CalldataAddress, cast)"]
    ro = [m for m in entry["readonly"] if f"def {m}(" in code]
    if not ro:
        entry["plant_a"] = entry["plant_b"] = "not testable (no generated read-only method)"
    else:
        m = ro[0]; meth = schema["methods"][m]
        args = [valid(t) for _, t in meth["params"]]
        kws = [f"{k}={valid(t)}" for k, t in sorted(meth["kwparams"].items())]
        lines.append(f"    c.{m}({', '.join(args + ['0'] + kws)})  # PLANT-a")
        entry["plant_a"] = {"method": m, "line": len(lines)}
        target = None
        for mm in ro:
            for i, (pn, t) in enumerate(schema["methods"][mm]["params"]):
                if isinstance(t, str) and t in WRONG: target = (mm, i, t); break
            if target: break
        if target:
            mm, i, t = target; mt = schema["methods"][mm]
            a = [valid(x) for _, x in mt["params"]]; a[i] = WRONG[t]
            k = [f"{kk}={valid(tt)}" for kk, tt in sorted(mt["kwparams"].items())]
            lines.append(f"    c.{mm}({', '.join(a + k)})  # PLANT-b")
            entry["plant_b"] = {"method": mm, "param_index": i, "param_type": t, "line": len(lines)}
        else:
            entry["plant_b"] = "not testable (no read-only parameter with a concrete primitive type)"
    open(os.path.join(out, f"use_{b}.py"), "w").write("\n".join(lines) + "\n")
    plan[b] = entry
json.dump(plan, open(os.path.join(out, "plan.json"), "w"), indent=1)
print(len(plan), "schemas;", sum(1 for e in plan.values() if isinstance(e.get("plant_a"), dict)), "plant-a;", sum(1 for e in plan.values() if isinstance(e.get("plant_b"), dict)), "plant-b")
