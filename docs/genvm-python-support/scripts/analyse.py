#!/usr/bin/env python3
"""Build data/matrix.json, data/behaviour.json, data/results.json and genvm-python-support.json.

    python3 -I scripts/analyse.py

Applies the rules frozen in PREREGISTRATION.md (sections 3, 7, 8, 9) and the deviations
recorded in data/deviations.json. Reads only committed files under data/ and the contract.
"""
import ast
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")


def J(*p):
    return json.load(open(os.path.join(D, *p), encoding="utf-8"))


def names():
    src = open(os.path.join(ROOT, "contracts", "py_support_probe.py"), encoding="utf-8").read()
    core = src[src.index("# --- probe core begin ---"):src.index("# --- probe core end ---")]
    v = {}
    for n in ast.parse(core).body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("STDLIB_NAMES", "EXTRA_NAMES"):
            v[n.targets[0].id] = ast.literal_eval(n.value)
    return v["STDLIB_NAMES"], v["EXTRA_NAMES"]


STD, EXTRA = names()
ALL = STD + EXTRA
PRE = json.load(open(os.path.join(ROOT, "prereg.json")))
ENV = PRE["environment_fields"]


def field_class(group, field, value=None):
    if isinstance(value, str) and value.startswith("<not run in v2"):
        return "not run (D3)"
    if field.endswith(PRE["volatile_suffix"]):
        return "volatile"
    e = ENV.get(group)
    if e == "*" or (isinstance(e, list) and field in e):
        return "environment"
    return "compared"


def failure_class(name, value):
    if value == "ok":
        return None
    m = re.match(r"ModuleNotFoundError: No module named '([^']+)'", value)
    if m:
        x = m.group(1)
        if x == name or x == name.split(".")[0] or name.startswith(x + "."):
            return "not shipped"
        return "missing dependency " + x
    return "other: " + value.split(":")[0]


def strip_volatile(payload):
    d = json.loads(payload)
    return json.dumps({g: {f: v for f, v in fs.items() if field_class(g, f) != "volatile"} for g, fs in d.items()},
                      sort_keys=True, separators=(",", ":"))


def group_of(name):
    if name in STD:
        return "stdlib"
    if name.split(".")[0] in ("numpy", "PIL"):
        return "bundled"
    if name in ("genlayer", "cloudpickle"):
        return "runner"
    if name == "zz_genvm_no_such_module_58":
        return "control"
    return "third-party"


def main():
    inv = J("inventory.json")
    cols = {"cpython": J("cpython", "imports_run1.json"), "direct": J("direct", "imports_run1.json"),
            "wasi": J("wasi", "imports_run1.json"), "studionet": J("studionet", "Q3_imports.json")}
    pred = inv["static_prediction_1jb45aa8"]
    pred2 = inv["static_prediction_1jb45aa8_amended_D5"]
    ok = {c: {n: v[n] == "ok" for n in ALL} for c, v in cols.items()}

    matrix = []
    for n in ALL:
        row = {"name": n, "group": group_of(n)}
        for c in cols:
            row[c] = cols[c][n]
        row["studionet_failure_class"] = failure_class(n, cols["studionet"][n])
        row["static_prediction"] = pred[n]["importable"]
        row["static_prediction_why"] = pred[n]["why"]
        row["static_prediction_amended_D5"] = pred2[n]["importable"]
        matrix.append(row)
    json.dump(matrix, open(os.path.join(D, "matrix.json"), "w"), indent=1)

    R = {}
    R["names"] = {"total": len(ALL), "stdlib": len(STD), "extra": len(EXTRA)}
    R["import_ok_counts"] = {c: {"stdlib": sum(ok[c][n] for n in STD), "all": sum(ok[c][n] for n in ALL)} for c in cols}
    h1 = [n for n in STD if ok["cpython"][n] and not ok["studionet"][n]]
    R["H1"] = {"list": h1, "count": len(h1), "includes_sqlite3": "sqlite3" in h1, "includes_ssl": "ssl" in h1}
    R["H1"]["verdict"] = ("supported" if len(h1) >= 20 and "sqlite3" in h1 and "ssl" in h1 else
                          "partly supported" if len(h1) >= 20 else "not supported")
    R["H1"]["failure_classes"] = {n: failure_class(n, cols["studionet"][n]) for n in h1}
    st_fail_std = [n for n in STD if not ok["studionet"][n]]
    R["stdlib_fail_on_studionet"] = {"count": len(st_fail_std), "list": st_fail_std,
                                     "also_fail_in_cpython": [n for n in st_fail_std if not ok["cpython"][n]]}
    h3_exc = [n for n in ALL if ok["studionet"][n] and not ok["wasi"][n]]
    rev = [n for n in ALL if ok["wasi"][n] and not ok["studionet"][n]]
    R["H3"] = {"exceptions": h3_exc, "reverse": rev, "verdict": "supported" if not h3_exc else "not supported",
               "wasi_equals_studionet_bytes": open(os.path.join(D, "wasi", "imports_run1.json"), "rb").read() ==
               open(os.path.join(D, "studionet", "Q3_imports.json"), "rb").read(),
               "before_D4_exceptions": [n for n in ALL if ok["studionet"][n] and J("wasi_before_D4", "imports_run1.json")[n] != "ok"]}
    agree = sum(pred[n]["importable"] == ok["studionet"][n] for n in ALL)
    agree2 = sum(pred2[n]["importable"] == ok["studionet"][n] for n in ALL)
    R["static_prediction"] = {
        "frozen_rule_agreement": agree, "amended_D5_agreement": agree2, "of": len(ALL),
        "frozen_false_negatives": sum((not pred[n]["importable"]) and ok["studionet"][n] for n in ALL),
        "frozen_false_positives": sum(pred[n]["importable"] and not ok["studionet"][n] for n in ALL),
        "amended_false_negatives": [n for n in ALL if (not pred2[n]["importable"]) and ok["studionet"][n]],
        "amended_false_positives": [n for n in ALL if pred2[n]["importable"] and not ok["studionet"][n]],
    }
    find_out_on_deploy = [n for n in ALL if ok["direct"][n] and not ok["studionet"][n]]
    R["direct_ok_studionet_fails"] = {"count": len(find_out_on_deploy), "list": find_out_on_deploy,
                                      "stdlib_count": sum(n in STD for n in find_out_on_deploy)}
    R["studionet_ok_direct_fails"] = [n for n in ALL if ok["studionet"][n] and not ok["direct"][n]]

    # controls
    R["NC1"] = {"json": {c: ok[c]["json"] for c in cols}, "genlayer": {c: ok[c]["genlayer"] for c in cols}}
    R["NC1"]["pass"] = all(R["NC1"]["json"].values()) and R["NC1"]["genlayer"]["direct"] and R["NC1"]["genlayer"]["studionet"]
    nc2 = {c: cols[c]["zz_genvm_no_such_module_58"] for c in cols}
    R["NC2"] = {"values": nc2, "pass": all(v.startswith("ModuleNotFoundError") for v in nc2.values())}

    def same(a, b, behaviour=False):
        x = open(os.path.join(D, *a), encoding="utf-8").read()
        y = open(os.path.join(D, *b), encoding="utf-8").read()
        return {"raw_identical": x == y, "identical_without_volatile": (strip_volatile(x) == strip_volatile(y)) if behaviour else x == y}
    run = J("studionet", "run.json")
    steps = {s["name"]: s for s in run["steps"]}
    nc3 = {"studionet_imports_Q3_Q5": same(("studionet", "Q3_imports.json"), ("studionet", "Q5_imports_repeat.json")),
           "studionet_behaviour_Q4_Q6": {"not_run": "both reads failed", "Q4_error": steps["Q4_behaviour"].get("error"),
                                         "Q6_error": steps["Q6_behaviour_repeat"].get("error")},
           "wasi_imports": same(("wasi", "imports_run1.json"), ("wasi", "imports_run2.json")),
           "wasi_behaviour_v2": same(("v2", "wasi", "behaviour_run1.json"), ("v2", "wasi", "behaviour_run2.json"), True),
           "cpython_imports": same(("cpython", "imports_run1.json"), ("cpython", "imports_run2.json")),
           "direct_imports": same(("direct", "imports_run1.json"), ("direct", "imports_run2.json")),
           "cpython_behaviour_v2": same(("v2", "cpython", "behaviour_run1.json"), ("v2", "cpython", "behaviour_run2.json"), True),
           "direct_behaviour_v2": same(("v2", "direct", "behaviour_run1.json"), ("v2", "direct", "behaviour_run2.json"), True),
           "v2_imports_equal_v1": {c: open(os.path.join(D, "v2", c, "imports_run1.json"), "rb").read() ==
                                   open(os.path.join(D, c, "imports_run1.json"), "rb").read() for c in ("cpython", "direct", "wasi")}}
    nc3["pass_studionet_imports_and_wasi"] = (nc3["studionet_imports_Q3_Q5"]["raw_identical"] and nc3["wasi_imports"]["raw_identical"]
                                             and nc3["wasi_behaviour_v2"]["identical_without_volatile"])
    R["NC3"] = nc3

    # behaviour (v2 core in every offline column; studionet behaviour() failed)
    B = {c: J("v2", c, "behaviour_run1.json") for c in ("cpython", "direct", "wasi")}
    B1 = {c: J(c, "behaviour_run1.json") for c in ("cpython", "direct")}
    rows = []
    for g, fs in B["wasi"].items():
        for f in fs:
            r = {"probe": g, "field": f, "class": field_class(g, f, fs[f])}
            for c in B:
                r[c] = B[c][g].get(f)
            r["studionet"] = None
            r["wasi_differs_from_cpython"] = r["wasi"] != r["cpython"]
            rows.append(r)
    json.dump(rows, open(os.path.join(D, "behaviour.json"), "w"), indent=1)
    comp = [r for r in rows if r["class"] == "compared"]
    diff = [r for r in comp if r["wasi_differs_from_cpython"]]
    R["behaviour"] = {"probes": len(B["wasi"]), "fields": len(rows),
                      "by_class": {k: sum(r["class"] == k for r in rows) for k in ("compared", "volatile", "environment", "not run (D3)")},
                      "compared_differ_wasi_vs_cpython": len(diff),
                      "compared_differ_list": [r["probe"] + "." + r["field"] for r in diff],
                      "probes_with_a_difference": sorted({r["probe"] for r in diff}),
                      "compared_same": len(comp) - len(diff),
                      "direct_differs_from_cpython": [r["probe"] + "." + r["field"] for r in comp if r["direct"] != r["cpython"]],
                      "v1_cpython_b17_roundtrips": {c: {f: B1[c]["B17_pil"].get(f) for f in ("webp_roundtrip", "gif_roundtrip")} for c in B1}}
    # H2 (fallback column: WASI, marked)
    paris = B["wasi"]["B06_zoneinfo"]["paris_offset"]
    tzfiles = len(inv["cpython"]["1bk9g3zg"]["tz_database_files"])
    R["H2"] = {"column": "wasi (pre-registered fallback: studionet behaviour() failed)", "paris_offset": paris,
               "tz_database_files": tzfiles,
               "verdict": ("supported" if paris.startswith("!ZoneInfoNotFoundError") and tzfiles == 0 else
                           "refuted" if not paris.startswith("!") else "not supported as stated"),
               "utc_key": B["wasi"]["B06_zoneinfo"]["utc_key"], "available_count": B["wasi"]["B06_zoneinfo"]["available_count"]}
    # X1, X2 (fallback column: WASI)
    m00 = B["wasi"]["M00_environment"]
    blt = sorted(ast.literal_eval(m00["builtin_module_names"]))
    static = sorted(set(inv["cpython"]["1bk9g3zg"]["cpython.det.wasm"]["pyinit"]) | set(PRE["core_builtins"]))
    R["X1"] = {"column": "wasi", "equal": blt == static, "runtime_only": sorted(set(blt) - set(static)),
               "static_only": sorted(set(static) - set(blt)), "count": len(blt)}
    sv = inv["cpython"]["1bk9g3zg"]["versions"]["sys_version_string_in_det_wasm"]
    R["X2"] = {"column": "wasi", "static": sv, "runtime": m00["version"], "pass": m00["version"].startswith(sv + " ")}
    # diagnostics
    dg = J("diagnose", "wasi_diagnose.json")
    R["crashing_steps"] = {"steps": dg["steps_that_stop_the_interpreter"],
                           "phase2": {k: {"exit": v["exit"], "trap_cause": v["trap_cause"], "result": v["result_line"]}
                                      for k, v in dg["phase2"].items()}}
    # studionet requests
    v2 = J("studionet", "run_v2.json")
    allsteps = run["steps"] + v2["steps"]
    rpc = {}
    for d in (run, v2):
        for k, v in d["rpc_calls_by_method_this_session"].items():
            rpc[k] = rpc.get(k, 0) + v
    R["studionet"] = {"requests": len(allsteps), "planned": PRE["studionet"]["planned_requests"],
                      "cap": PRE["studionet"]["cap_requests"],
                      "transactions": sum(s.get("kind") == "transaction" for s in allsteps),
                      "view_reads": sum(s.get("kind") == "read" or s["name"].startswith(("Q4", "Q6", "Q8")) for s in allsteps),
                      "faucet": sum(s.get("kind") == "faucet" for s in allsteps),
                      "steps": [{k: s.get(k) for k in ("name", "at", "tx", "result", "execution", "error", "value_sha256", "address")}
                                for s in allsteps],
                      "rpc_calls_total": sum(rpc.values()), "rpc_calls_by_method": dict(sorted(rpc.items()))}
    R["inventory"] = {k: inv["cpython"]["1bk9g3zg"][k] for k in ("tar_entries", "std_top_level_count", "libs_top_level", "versions")}
    R["inventory"]["pyinit_count_det"] = inv["cpython"]["1bk9g3zg"]["cpython.det.wasm"]["pyinit_count"]
    R["inventory"]["pyinit_same_in_both_wasm"] = not inv["cpython"]["1bk9g3zg"]["pyinit_only_in_wasm"] and not inv["cpython"]["1bk9g3zg"]["pyinit_only_in_det"]
    R["inventory"]["missing_c_modules"] = [m for m, v in inv["cpython"]["1bk9g3zg"]["watch_c_modules"].items() if not v]
    R["inventory"]["tz_database_files"] = tzfiles
    R["inventory"]["runners_identical_listing"] = inv["cpython"]["1bk9g3zg"]["std_top_level"] == inv["cpython"]["0csbyhki"]["std_top_level"]
    R["inventory"]["pyinit_identical_across_runners"] = inv["cpython"]["1bk9g3zg"]["cpython.det.wasm"]["pyinit"] == inv["cpython"]["0csbyhki"]["cpython.det.wasm"]["pyinit"]
    json.dump(R, open(os.path.join(D, "results.json"), "w"), indent=1, sort_keys=True)

    # machine-readable list for genvm-lint / gltest
    lst = {"schema": "genvm-python-support/1", "measured": "2026-12-05",
           "runner": PRE["runner"], "cpython_runner": PRE["cpython_runner"],
           "python": m00["version"].split()[0], "source": "docs/genvm-python-support (studionet import matrix; behaviour from the runner's own interpreter offline)",
           "modules": {}, "crashes_interpreter": [
               {"call": "PIL.Image.open(<WebP data>).load()", "effect": "wasm trap: indirect call type mismatch; the whole call fails"},
               {"call": "PIL.Image.Image.save(<file>, 'GIF')", "effect": "wasm trap: indirect call type mismatch; the whole call fails"}],
           "imports_but_fails_at_use": {}}
    for r in matrix:
        if r["group"] == "control":
            continue
        e = {"genvm": "ok" if r["studionet"] == "ok" else "fails", "cpython": "ok" if r["cpython"] == "ok" else "fails"}
        if r["studionet"] != "ok":
            e["reason"] = r["studionet_failure_class"]
            e["error"] = r["studionet"]
        lst["modules"][r["name"]] = e
    for r in rows:
        if r["class"] == "compared" and r["wasi"] != r["cpython"] and isinstance(r["wasi"], str) and r["wasi"].startswith("!") \
                and not (r["cpython"] or "").startswith("!"):
            lst["imports_but_fails_at_use"][r["probe"] + "." + r["field"]] = r["wasi"][1:]
    json.dump(lst, open(os.path.join(ROOT, "genvm-python-support.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps({k: R[k]["verdict"] for k in ("H1", "H2", "H3")}), "H1 count", R["H1"]["count"],
          "direct->deploy fail", R["direct_ok_studionet_fails"]["count"], "behaviour diff", len(diff), "/", len(comp),
          "requests", R["studionet"]["requests"], "rpc", R["studionet"]["rpc_calls_total"])


if __name__ == "__main__":
    main()
