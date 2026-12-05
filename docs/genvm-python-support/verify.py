#!/usr/bin/env python3
"""Re-derive every number in README.md, RESULTS.md and the docs page from the raw outputs. Standard library only.

    python3 verify.py

Shares no code with scripts/. Reads the raw per-column outputs (data/cpython, data/direct,
data/wasi, data/studionet, data/v2), the inventory and the contract, recomputes every count with
its own code, and checks that data/results.json, data/matrix.json, genvm-python-support.json,
the docs page and the prose quote the same values. It also checks the pre-registration hashes
(after reversing the recorded edits in data/script_deviations.json) and MANIFEST.sha256.
"""
import ast
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
results = []


def check(name, ok, **detail):
    results.append(bool(ok))
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", name, (": " + ", ".join("%s=%s" % kv for kv in detail.items())) if detail else ""))


def raw(*p):
    return open(os.path.join(D, *p), encoding="utf-8").read()


def J(*p):
    return json.loads(raw(*p))


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def text(p):
    return open(os.path.join(HERE, p), encoding="utf-8").read()


# ---------------------------------------------------------------- 1. pre-registration
edits = J("script_deviations.json")
bad = []
for line in open(os.path.join(HERE, "PREREGISTRATION.sha256")):
    digest, path = line.split()
    s = open(os.path.join(HERE, path), "rb").read().decode()
    for e in reversed([e for e in edits if e["file"] == path]):
        old_t = e["old"] if "old" in e else bytes.fromhex(e["old_utf8_hex"]).decode()
        new_t = e["new"] if "new" in e else bytes.fromhex(e["new_utf8_hex"]).decode()
        if s.count(new_t) != 1:
            bad.append(path + " (edit not found)")
        s = s.replace(new_t, old_t)
    if sha(s) != digest:
        bad.append(path)
check("01 pre-registered files match their hashes after reversing the recorded edits", not bad, edited=len(edits), mismatched=bad)

# ---------------------------------------------------------------- 2. the name list
src = text("contracts/py_support_probe.py")
core = src[src.index("# --- probe core begin ---"):src.index("# --- probe core end ---")]
lists = {}
for node in ast.parse(core).body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("STDLIB_NAMES", "EXTRA_NAMES"):
        lists[node.targets[0].id] = ast.literal_eval(node.value)
STD, EXTRA = lists["STDLIB_NAMES"], lists["EXTRA_NAMES"]
ALL = STD + EXTRA
same_as_running = sorted(sys.stdlib_module_names) == STD if sys.version_info[:2] == (3, 13) else None
check("02 319 names: 290 = CPython 3.13 stdlib_module_names, 29 extras, no duplicates",
      len(STD) == 290 and len(EXTRA) == 29 and len(set(ALL)) == 319 and same_as_running in (True, None),
      checked_against_this_interpreter=same_as_running)

# ---------------------------------------------------------------- 3. contracts as deployed
run1, run2 = J("studionet", "run.json"), J("studionet", "run_v2.json")
st = {s["name"]: s for s in run1["steps"] + run2["steps"]}
src2 = text("contracts/py_support_probe_v2.py")
check("03 deployed contracts are the committed files (sha256 in the run records)",
      st["Q2_deploy"]["contract_sha256"] == sha(src) and st["Q7_deploy_v2"]["contract_sha256"] == sha(src2))
def strip_b17(s):
    c = s[s.index("# --- probe core begin ---"):s.index("# --- probe core end ---")]
    return c[:c.index("def _b17")] + c[c.index("def _b18"):]


def tail(s):
    return s[s.index("# --- probe core end ---"):].replace('probe v2"', 'probe v1"')


check("04 v2 differs from v1 only in B17, the label and the first docstring line",
      strip_b17(src) == strip_b17(src2) and tail(src) == tail(src2) and src.split("\n", 2)[0] == src2.split("\n", 2)[0]
      and src.split("\n", 2)[2] .split('"""', 1)[1].split("# --- probe core begin ---")[0] == src2.split("\n", 2)[2].split('"""', 1)[1].split("# --- probe core begin ---")[0]
      and "webp_roundtrip" not in src2 and src.count("webp_roundtrip") == 1)

# ---------------------------------------------------------------- 4. payload integrity
bad = []
for col in ("cpython", "direct", "wasi", "v2/cpython", "v2/direct", "v2/wasi"):
    meta = J(*col.split("/"), "run_meta.json")
    for r in meta["runs"]:
        p = os.path.join(D, *col.split("/"), "%s_run%d.json" % (r["mode"], r["run"]))
        if r.get("payload_sha256") is None:
            if os.path.exists(p):
                bad.append(p)
            continue
        if sha(open(p, "rb").read()) != r["payload_sha256"]:
            bad.append(p)
for s in st.values():
    if s.get("value_sha256"):
        if sha(open(os.path.join(D, "studionet", s["file"]), "rb").read()) != s["value_sha256"]:
            bad.append(s["file"])
check("05 every committed output matches the sha256 recorded when it was produced", not bad, bad=bad)

# ---------------------------------------------------------------- 5. import matrix
C = {"cpython": J("cpython", "imports_run1.json"), "direct": J("direct", "imports_run1.json"),
     "wasi": J("wasi", "imports_run1.json"), "studionet": J("studionet", "Q3_imports.json")}
check("06 every column has exactly the 319 names", all(sorted(v) == sorted(ALL) for v in C.values()))
OK = {c: {n for n in ALL if C[c][n] == "ok"} for c in C}
cnt = {c: len(OK[c] & set(STD)) for c in C}
R = J("results.json")
check("07 stdlib import counts per column", all(R["import_ok_counts"][c]["stdlib"] == cnt[c] for c in C), **cnt)
h1 = [n for n in STD if n in OK["cpython"] and n not in OK["studionet"]]
v1 = "supported" if len(h1) >= 20 and "sqlite3" in h1 and "ssl" in h1 else ("partly supported" if len(h1) >= 20 else "not supported")
check("08 H1: stdlib names that import in CPython and fail on studionet", R["H1"]["list"] == h1 and R["H1"]["verdict"] == v1 == "supported",
      count=len(h1), verdict=v1)
cls = {}
for n in h1:
    m = re.match(r"ModuleNotFoundError: No module named '([^']+)'", C["studionet"][n])
    cls[n] = ("not shipped" if m and (m.group(1) in (n, n.split(".")[0])) else
              ("missing dependency" if m else "other"))
rc = R["H1"]["failure_classes"]
check("09 H1 failure classes (own parser, same split as results.json)", sum(v == "not shipped" for v in cls.values()) == 21 and
      sum(v == "missing dependency" for v in cls.values()) == 5 and sum(v == "other" for v in cls.values()) == 1
      and all((v == "not shipped") == (rc[n] == "not shipped") and (v == "missing dependency") == rc[n].startswith("missing dependency")
              for n, v in cls.items()),
      not_shipped=sum(v == "not shipped" for v in cls.values()), missing_dependency=sum(v == "missing dependency" for v in cls.values()),
      other=[n for n, v in cls.items() if v == "other"])
exc = sorted(OK["studionet"] - OK["wasi"])
rev = sorted(OK["wasi"] - OK["studionet"])
check("10 H3: every name that imports on studionet imports offline (and the reverse)", not exc and not rev and R["H3"]["verdict"] == "supported",
      exceptions=len(exc), reverse=len(rev))
check("11 offline WASI import output is byte-identical to studionet's", raw("wasi", "imports_run1.json") == raw("studionet", "Q3_imports.json"))
before = sorted(n for n in ALL if C["studionet"][n] == "ok" and J("wasi_before_D4", "imports_run1.json")[n] != "ok")
check("12 before the D4 harness fix the only H3 exception was cloudpickle", before == ["cloudpickle"] == R["H3"]["before_D4_exceptions"])
dd = sorted(OK["direct"] - OK["studionet"])
check("13 names that import in Direct Mode and fail on studionet", len(dd) == R["direct_ok_studionet_fails"]["count"] == 31
      and len(set(dd) & set(STD)) == 27, count=len(dd), stdlib=len(set(dd) & set(STD)), third_party=sorted(set(dd) - set(STD)))
rv = sorted(OK["studionet"] - OK["direct"])
check("14 names that import on studionet and fail in Direct Mode", rv == sorted(R["studionet_ok_direct_fails"]) and len(rv) == 22, count=len(rv))
fail_std = [n for n in STD if n not in OK["studionet"]]
check("15 stdlib names failing on studionet = H1 + names that also fail in CPython",
      len(fail_std) == 40 and sorted(set(fail_std) - set(h1)) == sorted(R["stdlib_fail_on_studionet"]["also_fail_in_cpython"]),
      total=len(fail_std), also_fail_in_cpython=len(set(fail_std) - set(h1)))

# ---------------------------------------------------------------- 6. controls
nc1 = all(C[c]["json"] == "ok" for c in C) and C["direct"]["genlayer"] == "ok" and C["studionet"]["genlayer"] == "ok"
check("16 NC1: json imports everywhere, genlayer in Direct Mode and on studionet", nc1 and R["NC1"]["pass"])
check("17 NC2: the made-up name fails with ModuleNotFoundError in all four columns",
      all(C[c]["zz_genvm_no_such_module_58"].startswith("ModuleNotFoundError") for c in C) and R["NC2"]["pass"])
check("18 NC3: studionet imports() read twice, byte-identical", raw("studionet", "Q3_imports.json") == raw("studionet", "Q5_imports_repeat.json"))


def novol(s):
    d = json.loads(s)
    return {g: {f: v for f, v in fs.items() if not f.endswith("_value")} for g, fs in d.items()}


check("19 NC3: offline WASI imports identical across runs; behaviour identical apart from _value fields",
      raw("wasi", "imports_run1.json") == raw("wasi", "imports_run2.json")
      and novol(raw("v2", "wasi", "behaviour_run1.json")) == novol(raw("v2", "wasi", "behaviour_run2.json")))
for c in ("cpython", "direct", "wasi"):
    if raw("v2", c, "imports_run1.json") != raw(c, "imports_run1.json"):
        break
else:
    c = None
check("20 v2 imports() output equals v1 in all three offline columns", c is None)
errs = [st[k].get("error") for k in ("Q4_behaviour", "Q6_behaviour_repeat", "Q8_behaviour_v2")]
check("21 studionet behaviour() failed in all three reads with the same error, and no behaviour output exists",
      len(set(errs)) == 1 and errs[0] and "execution failed" in errs[0]
      and not any(f.startswith(("Q4", "Q6", "Q8")) for f in os.listdir(os.path.join(D, "studionet"))), error=errs[0])

# ---------------------------------------------------------------- 7. inventory and static prediction
inv = J("inventory.json")
c1 = inv["cpython"]["1bk9g3zg"]
check("22 inventory: 2,010 entries, 186 py/std top-level entries, 86 PyInit_ functions identical in both wasm files and both runners, no tz data",
      c1["tar_entries"] == 2010 and c1["std_top_level_count"] == 186 and c1["cpython.det.wasm"]["pyinit_count"] == 86
      and c1["cpython.wasm"]["pyinit"] == c1["cpython.det.wasm"]["pyinit"] == inv["cpython"]["0csbyhki"]["cpython.det.wasm"]["pyinit"]
      and c1["tz_database_files"] == [] and "_genlayer_wasi" in c1["cpython.det.wasm"]["pyinit"])
miss = sorted(m for m, v in c1["watch_c_modules"].items() if not v)
check("23 inventory: watched C modules that are absent", miss == sorted(R["inventory"]["missing_c_modules"]) and len(miss) == 18
      and all(m in miss for m in ("_sqlite3", "_ssl", "_hashlib", "_uuid", "mmap", "fcntl", "_posixsubprocess", "_multiprocessing")), absent=len(miss))
p1, p2 = inv["static_prediction_1jb45aa8"], inv["static_prediction_1jb45aa8_amended_D5"]
ag1 = sum(p1[n]["importable"] == (n in OK["studionet"]) for n in ALL)
ag2 = sum(p2[n]["importable"] == (n in OK["studionet"]) for n in ALL)
check("24 static prediction agreement with studionet: frozen rule and D5 amendment", ag1 == 207 == R["static_prediction"]["frozen_rule_agreement"]
      and ag2 == 314 == R["static_prediction"]["amended_D5_agreement"], frozen=ag1, amended=ag2)

# ---------------------------------------------------------------- 8. behaviour
pre = json.load(open(os.path.join(HERE, "prereg.json")))
envf = pre["environment_fields"]
W, CP = J("v2", "wasi", "behaviour_run1.json"), J("v2", "cpython", "behaviour_run1.json")
comp = diff = 0
nkeys = 0
for g, fs in W.items():
    for f, v in fs.items():
        nkeys += 1
        if v.startswith("<not run") or f.endswith("_value") or envf.get(g) == "*" or f in (envf.get(g) or []):
            continue
        comp += 1
        diff += v != CP[g][f]
check("25 behaviour: 149 fields, 127 compared, 33 differ from CPython, 94 identical", nkeys == 149 and comp == 127 and diff == 33
      and R["behaviour"]["compared_same"] == comp - diff == 94, fields=nkeys, compared=comp, differ=diff)
paris = W["B06_zoneinfo"]["paris_offset"]
check("26 H2 (WASI column): Europe/Paris raises ZoneInfoNotFoundError and no tz data is shipped",
      paris.startswith("!ZoneInfoNotFoundError") and c1["tz_database_files"] == [] and R["H2"]["verdict"] == "supported"
      and W["B06_zoneinfo"]["utc_key"].startswith("!ZoneInfoNotFoundError"))
same_numeric = all(W[g][f] == CP[g][f] for g, f in (("B24_math_float", "sin1_hex"), ("B24_math_float", "lgamma_hex"),
                                                     ("B16_numpy", "svd"), ("B16_numpy", "inv"), ("B11_zlib", "compress_sha256"),
                                                     ("B12_lzma", "compress_xz_sha256"), ("B13_bz2", "compress_sha256"), ("B01_decimal", "sqrt2_prec50")))
check("27 floats, numpy.linalg and compressed bytes identical to CPython (page claims)", same_numeric)
check("28 32-bit values quoted on the page", W["B23_sys"]["maxsize"] == "2147483647" and W["B10_struct"]["calcsize_P"] == "4"
      and W["B10_struct"]["calcsize_l"] == "4" and W["B23_sys"]["platform"] == "wasi" and W["B07_datetime"]["astimezone_naive"] == "datetime.timedelta(0)")
blt = sorted(ast.literal_eval(W["M00_environment"]["builtin_module_names"]))
check("29 X1 (WASI column): runtime built-in modules = static PyInit_ set + 4 core built-ins",
      blt == sorted(set(c1["cpython.det.wasm"]["pyinit"]) | {"sys", "builtins", "marshal", "_warnings"}), count=len(blt))
check("30 X2 (WASI column): runtime version starts with the static version string",
      W["M00_environment"]["version"].startswith(c1["versions"]["sys_version_string_in_det_wasm"] + " ") and c1["versions"]["sys_version_string_in_det_wasm"] == "3.13.1")

# ---------------------------------------------------------------- 9. the two crashing calls
dg = J("diagnose", "wasi_diagnose.json")
traps = {k for k, v in dg["phase2"].items() if v["exit"] == "trap"}
check("31 diagnostics: v1 behaviour() stops at the WebP and GIF round trips; WebP decode and GIF encode trap, the rest do not",
      dg["steps_that_stop_the_interpreter"] == ["B17_pil.webp_roundtrip", "B17_pil.gif_roundtrip"] and traps == {"webp_decode", "gif_encode"}
      and all(dg["phase2"][k]["trap_cause"] == "wasm trap: indirect call type mismatch" for k in traps)
      and dg["core_sha256"] == sha(core))
w1 = J("wasi", "run_meta.json")
check("32 the WASI run of v1 behaviour() trapped in both runs and wrote no output",
      all(r["payload_sha256"] is None and str(r["exit"]).startswith("trap") for r in w1["runs"] if r["mode"] == "behaviour")
      and not os.path.exists(os.path.join(D, "wasi", "behaviour_run1.json")))

# ---------------------------------------------------------------- 10. studionet budget
steps = run1["steps"] + run2["steps"]
tx = [s for s in steps if s.get("kind") == "transaction"]
rpc = {}
for d in (run1, run2):
    for k, v in d["rpc_calls_by_method_this_session"].items():
        rpc[k] = rpc.get(k, 0) + v
check("33 studionet: 8 requests (cap 8), 2 transactions both accepted, 5 view reads, 1 faucet call, 25 JSON-RPC calls",
      len(steps) == 8 and len(tx) == 2 and all(t["execution"] == "SUCCESS" and t["result"] == "MAJORITY_AGREE" for t in tx)
      and sum(s["name"][:2] in ("Q3", "Q4", "Q5", "Q6", "Q8") for s in steps) == 5 and rpc.get("gen_call") == 5
      and rpc.get("sim_fundAccount") == 1 and sum(rpc.values()) == 25 == R["studionet"]["rpc_calls_total"],
      rpc_total=sum(rpc.values()))

# ---------------------------------------------------------------- 11. derived files and prose
M = {r["name"]: r for r in J("matrix.json")}
check("34 matrix.json columns equal the raw outputs", all(M[n][c] == C[c][n] for n in ALL for c in C) and len(M) == 319)
L = json.load(open(os.path.join(HERE, "genvm-python-support.json")))
check("35 genvm-python-support.json: 318 entries, each status equal to studionet's", len(L["modules"]) == 318 and
      all((L["modules"][n]["genvm"] == "ok") == (n in OK["studionet"]) for n in L["modules"]) and "zz_genvm_no_such_module_58" not in L["modules"])
page = text("docs_patch/python-support.mdx")
patch = text("docs_patch/genlayer-docs-a171ba9.patch")
check("36 docs page: counts and every H1 module name present; the patch carries the same page",
      "**250 of the 290**" in page and "These 27 names" in page and "94 of the 127" in page and "In this measurement 31 module names" in page
      and all("`%s`" % n in page for n in h1) and all(("+" + l) in patch for l in page.splitlines() if l.strip())
      and '"python-support": "Python inside GenVM"' in patch)
readme, res = text("README.md"), text("RESULTS.md")
need = ["250 of 290", "27", "31", "319", "207", "314", "94 of 127", "33", "8 requests", "2 transactions", "25 JSON-RPC"]
missing = [x for x in need if x not in readme + res]
check("37 README.md and RESULTS.md quote the re-derived numbers", not missing, missing=missing)

# ---------------------------------------------------------------- 12. manifest
bad = []
for line in open(os.path.join(HERE, "MANIFEST.sha256")):
    digest, path = line.split(None, 1)
    path = path.strip()
    if sha(open(os.path.join(HERE, path), "rb").read()) != digest:
        bad.append(path)
listed = {l.split(None, 1)[1].strip() for l in open(os.path.join(HERE, "MANIFEST.sha256"))}
on_disk = set()
for dp, dn, fn in os.walk(HERE):
    dn[:] = [x for x in dn if x != "__pycache__"]
    for f in fn:
        rel = os.path.relpath(os.path.join(dp, f), HERE)
        if rel not in ("MANIFEST.sha256",) and not rel.endswith(".pyc"):
            on_disk.add(rel)
check("38 MANIFEST.sha256 covers every file and every hash matches", not bad and listed == on_disk,
      mismatched=bad, unlisted=sorted(on_disk - listed)[:5], missing=sorted(listed - on_disk)[:5])

print("%d/%d checks pass" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
