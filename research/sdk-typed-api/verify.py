"""Re-derive every headline number of research/sdk-typed-api from the raw tool outputs (stdlib only).

    python3 -I verify.py            # check: recompute everything, compare with data/results.json, run NC3-NC5
    python3 -I verify.py --emit     # (re)write data/results.json from the raw outputs

Offline. Reads only files in this folder.
"""
import hashlib, json, os, re, sys
sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "data", "raw")
def P(*a): return os.path.join(HERE, *a)
def J(*a): return json.load(open(P(*a)))

EMIT = "--emit" in sys.argv
checks = []
def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))

res = {}

# ---------------------------------------------------------------- M1 / M2
def vt(path):
    t = json.load(open(path))["typeCompleteness"]
    c = t["exportedSymbolCounts"]
    return {"score_pct": round(100 * t["completenessScore"], 2), "py_typed": bool(t.get("pyTypedPath")),
            "known": c["withKnownType"], "ambiguous": c["withAmbiguousType"], "unknown": c["withUnknownType"],
            "missing_function_docstrings": t["missingFunctionDocStringCount"],
            "missing_class_docstrings": t["missingClassDocStringCount"],
            "package_root_in_subject_venv": "/usr/local/lib" not in (t.get("packageRootDirectory") or "")}
m1 = {}
for name in ["genlayer_py-0.19.2", "genlayer_py-0.19.2+py.typed", "genlayer_py-0.20.0rc1", "genlayer_py-main-38dc2be",
             "gltest-0.30.2", "gltest-0.30.2+py.typed", "attrs-25.4.0", "NC2-genlayer_py-0.20.0rc1-minus-py.typed"]:
    m1[name] = vt(P("data/raw/verifytypes", name + ".json"))
for name in ["genlayer_py-0.19.2+0001", "gltest-0.30.2+0002", "genlayer_py-main-38dc2be+0003"]:
    m1[name] = vt(P("data/raw/patched", "verifytypes-" + name + ".json"))
res["M1_verifytypes"] = m1
for k, v in m1.items():
    check(f"M1 {k}: pyright resolved the package inside the subject venv", v["package_root_in_subject_venv"])

wheels = {}
cur = None
for ln in open(P("data/raw/pytyped/wheels.txt")):
    if ln.startswith("== "): cur = ln.split()[1]; wheels[cur] = []
    elif "py.typed" in ln and "no py.typed" not in ln: wheels[cur].append(ln.strip())
res["M2_py_typed_in_wheel"] = {k: bool(v) for k, v in wheels.items()}
built = {}
for ln in open(P("data/raw/patched/built_wheels.txt")):
    if ln.startswith("== "): cur = ln.split()[1]; built[cur] = []
    elif "py.typed" in ln and "no py.typed" not in ln: built[cur].append(ln.strip())
res["M2_py_typed_in_rebuilt_wheel"] = built

# ---------------------------------------------------------------- M3
def bug_lines(path):
    return {i: re.search(r"(BUG-\d\d)", l).group(1) for i, l in enumerate(open(path), 1) if re.search(r"(#|//) BUG-\d\d", l)}
PYB = bug_lines(P("corpus/py/client_bugs.py"))
def mypy_errs(path):
    out = []
    for l in open(path):
        m = re.match(r"client_\w+\.py:(\d+): error: .*\[([a-z-]+)\]\s*$", l)
        if m: out.append((int(m.group(1)), m.group(2)))
    return out
def pyright_errs(path):
    d = json.load(open(path))
    return [(x["range"]["start"]["line"] + 1, x.get("rule") or "") for x in d["generalDiagnostics"] if x["severity"] == "error"]
def anyexprs(d):
    for l in open(os.path.join(d, "any-exprs.txt")):
        if l.strip().startswith("Total"):
            _, anys, exprs, _ = l.split(); return {"any_exprs": int(anys), "exprs": int(exprs), "any_pct": round(100 * int(anys) / int(exprs), 1)}
m3 = {}
for v, base in [("v19", "data/raw"), ("v20", "data/raw"), ("vmain", "data/raw"), ("nc2-v20", "data/raw"), ("vempty", "data/raw"),
                ("latent-v19", "data/raw/patched"), ("vp19", "data/raw/patched"), ("vpatched", "data/raw/patched")]:
    my_ok = mypy_errs(P(base, ("mypy/" if base == "data/raw" else "mypy-") + f"{v}-client_ok.txt"))
    my_b = mypy_errs(P(base, ("mypy/" if base == "data/raw" else "mypy-") + f"{v}-client_bugs.txt"))
    pr_ok = pyright_errs(P(base, ("pyright/" if base == "data/raw" else "pyright-") + f"{v}-client_ok.json"))
    pr_b = pyright_errs(P(base, ("pyright/" if base == "data/raw" else "pyright-") + f"{v}-client_bugs.json"))
    ax = anyexprs(P(base, ("mypy/anyexprs-" if base == "data/raw" else "anyexprs-") + f"{v}-client_ok"))
    caught = lambda errs, refined=False: sorted({PYB[l] for l, r in errs if l in PYB and not (refined and r.startswith("reportUnknown"))})
    codes = {}
    for _, c in my_ok: codes[c] = codes.get(c, 0) + 1
    prules = {}
    for _, c in pr_ok: prules[c] = prules.get(c, 0) + 1
    m3[v] = {"mypy_ok_errors": len(my_ok), "mypy_ok_codes": codes, "mypy_any_exprs": ax,
             "mypy_bugs_caught": caught(my_b), "pyright_ok_errors": len(pr_ok), "pyright_ok_rules": prules,
             "pyright_bugs_caught_prereg_rule": caught(pr_b), "pyright_bugs_caught_excluding_reportUnknown": caught(pr_b, True)}
res["M3_python_corpus"] = m3

# ---------------------------------------------------------------- M4
TSB = bug_lines(P("corpus/ts/client_bugs.ts"))
def tsc_errs(path):
    out = []
    for l in open(path):
        m = re.match(r"(\S+)\((\d+),(\d+)\): error (TS\d+)", l)
        if m: out.append((m.group(1), int(m.group(2)), m.group(4)))
    return out
m4 = {}
for v in ["1.2.0", "2.2.0"]:
    e = {}
    for tag in ["ts7", "ts59"]:
        errs = tsc_errs(P("data/raw/ts", f"tsc-{tag}-{v}.txt"))
        lib = tsc_errs(P("data/raw/ts", f"tsc-libcheck-{tag}-{v}.txt"))
        e[tag] = {"bugs_caught": sorted({TSB[l] for f, l, _ in errs if f.endswith("client_bugs.ts") and l in TSB}),
                  "client_ok_errors": [f"{l}:{c}" for f, l, c in errs if f.endswith("client_ok.ts")],
                  "errors_inside_genlayer_js_dts": [f"{os.path.basename(f)}:{l}:{c}" for f, l, c in lib if "genlayer-js" in f]}
    attw = json.load(open(P("data/raw/ts", f"attw-{v}.json")))
    probs = attw.get("analysis", attw).get("problems", [])
    kinds = {}
    for p in probs: kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
    ac = json.load(open(P("data/raw/ts", f"anycount-{v}.json")))
    e.update({"attw_problems": len(probs), "attw_kinds": kinds,
              "any_keywords_dts": ac["total_dts"], "any_keywords_dcts": ac["total_dcts"], "dts_lines": ac["lines_dts"],
              "client_members": len(ac["members"]), "client_members_with_any": sorted(m["name"] for m in ac["members"] if m["any"])})
    check(f"M4 {v}: per-file any counts sum to the total", sum(f["any"] for k, f in ac["files"].items() if not k.endswith(".d.cts")) == ac["total_dts"])
    m4[v] = e
_a5 = json.load(open(P("data/raw/ts/attw-2.2.0+0005.json")))
m4["2.2.0+0005"] = {"attw_problems": len(_a5.get("analysis", _a5).get("problems", []))}
res["M4_typescript"] = m4
nc3 = json.load(open(P("data/raw/ts/nc3_anycount.json")))
check("NC3 any-counter finds exactly 5 in the fixture", nc3["total_dts"] == 5, str(nc3["total_dts"]))

# ---------------------------------------------------------------- M5
sys.path.insert(0, P("scripts"))
import parity  # stdlib only
fx = [P("fixtures", f) for f in ("parity_py.py", "parity_js_clients.ts", "parity_js_staking.ts", "parity_js_vesting.ts")]
_argv = sys.argv; sys.argv = ["parity.py"] + fx
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    r4 = parity.main()
sys.argv = _argv
exp = J("fixtures/parity_expected.json")
check("NC4 parity matcher on fixtures", all(sorted(r4[k]) == sorted(exp[k]) for k in exp))
# pinned sources: git blob ids, then re-run both parity passes on them and re-check every cited line
import subprocess, tempfile
srcs = J("SOURCES.json")
def blob(path):
    b = open(P(path), "rb").read(); return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
check(f"pinned sources match their upstream git blobs ({len(srcs)} files)", all(blob(s["vendored"]) == s["git_blob"] for s in srcs))
PYD, JSD = "pinned/genlayer-py-38dc2be", "pinned/genlayer-js-87ddb68"
with tempfile.TemporaryDirectory() as td:
    o1 = os.path.join(td, "p1.json"); o2 = os.path.join(td, "p2.json")
    subprocess.run([sys.executable, "-I", P("scripts/parity.py"), P(PYD, "genlayer_py/client/genlayer_client.py"), P(JSD, "src/types/clients.ts"),
                    P(JSD, "src/types/staking.ts"), P(JSD, "src/types/vesting.ts"), o1], check=True, capture_output=True)
    t = open(o1).read().replace(P(PYD) + "/", "genlayer-py@38dc2be:").replace(P(JSD) + "/", "genlayer-js@87ddb68:")
    open(o1, "w").write(t)
    subprocess.run([sys.executable, "-I", P("scripts/parity_pass2.py"), o1, P(PYD), o2], check=True, capture_output=True)
    check("parity pass 1 re-derived from pinned sources == data/raw/parity/parity_raw.json", json.load(open(o1)) == J("data/raw/parity/parity_raw.json"))
    check("parity pass 2 re-derived == data/parity_pass2.json", json.load(open(o2)) == J("data/parity_pass2.json"))
raw = J("data/raw/parity/parity_raw.json"); p2 = J("data/parity_pass2.json")
sigc = {}
for m in raw["match_detail"]: sigc[m["signature"]] = sigc.get(m["signature"], 0) + 1
sig2 = {}
for s in p2["signature_recheck"]: sig2[s["class_after_renames"]] = sig2.get(s["class_after_renames"], 0) + 1
res["M5_parity"] = {"python_client_ops": raw["python_ops"], "js_client_ops": raw["js_ops"], "pass1_matches": len(raw["pass1_matches"]),
                    "pass1_python_only": len(raw["python_only"]), "pass1_js_only": len(raw["js_only"]),
                    "pass2_semantic_pairs": len(p2["semantic_pairs"]), "pass2_js_method_python_free_function": len(p2["js_method_python_free_function"]),
                    "pass2_python_only": p2["python_only_after_pass2"], "pass2_js_only_count": len(p2["js_only_after_pass2"]),
                    "one_sdk_only_after_pass2": p2["one_sdk_only_after_pass2"], "signature_classes_prereg": sigc, "signature_classes_after_renames": sig2}
bad = 0
for k, v in raw["js"].items():
    f = P(v["file"].replace("genlayer-js@87ddb68:", JSD + "/"))
    if not re.match(r"\s*" + k + r"\??\s*:", open(f).read().split("\n")[v["line"] - 1]): bad += 1
for k, v in raw["python"].items():
    if f"def {k}(" not in open(P(PYD, "genlayer_py/client/genlayer_client.py")).read().split("\n")[v["line"] - 1]: bad += 1
check(f"every cited parity line holds the named member ({len(raw['js']) + len(raw['python'])} citations)", bad == 0)
check("M5 pass-2 one-SDK-only = python-only + js-only", p2["one_sdk_only_after_pass2"] == len(p2["python_only_after_pass2"]) + len(p2["js_only_after_pass2"]))
check("M5 every JS op is accounted for exactly once", len(raw["pass1_matches"]) + len({s["js"] for s in p2["semantic_pairs"]}) + len(p2["js_method_python_free_function"]) + len(p2["js_only_after_pass2"]) == raw["js_ops"])

# ---------------------------------------------------------------- M6
RA_C = {"S01": r"account", "S02": r"address", "S03": r"float|encod|type", "S04": r"decod|invalid|unexpected|unknown", "S05": r"method not found|-32601",
        "S06": r"500|server error|internal", "S07": r"refused|connect", "S08": r"result", "S09": r"timeout|timed out|retries|exceeded",
        "S10": r"FAILED|status", "S11": r"key", "S12": r"hash|hex"}
RA_L = {"S01": r"account", "S02": r"0x123", "S03": r"1\.5|float", "S04": r"ff|0xff|byte", "S05": r"gen_call|eth_call", "S06": r"500",
        "S07": r"127\.0\.0\.1|localhost", "S08": r"gen_|eth_", "S09": r"0x", "S10": r"FAILED", "S11": r"0x1234|length|32", "S12": r"0xzz"}
RA_F = r"\b(use|pass|provide|set|call|check|try|ensure|make sure|did you mean|expected|must|should|supported)\b"
def rater_a(sid, msg):
    if msg == "NO_ERROR": return {"C": 0, "L": 0, "F": 0, "D": 0}
    f = lambda pat: int(bool(re.search(pat, msg, re.I)))
    return {"C": f(RA_C[sid]), "L": f(RA_L[sid]), "F": f(RA_F), "D": int("http" in msg.lower() or "docs" in msg.lower())}
nc5 = all(rater_a(c["scenario"], c["message"]) == c["expected"] for c in J("fixtures/rater_fixture.json"))
check("NC5 rater A on the fixture", nc5)
B = J("data/errors_rater_b.json")["scores"]
m6 = {}; pairs = {k: [] for k in "CLFD"}
for lab, f in [("py-0.19.2", "py-0.19.2.json"), ("py-main-38dc2be", "py-main-38dc2be.json"), ("js-2.2.0", "js-2.2.0.json")]:
    d = J("data/raw/errors", f); ta = tb = 0; per = {}
    for r in d["results"]:
        msg = r.get("message", "NO_ERROR") if r["outcome"] == "ERROR" else "NO_ERROR"
        a = rater_a(r["scenario"], msg); b = B[lab][r["scenario"]]
        per[r["scenario"]] = {"A": sum(a.values()), "B": sum(b.values()), "exc": r.get("exc_type")}
        ta += sum(a.values()); tb += sum(b.values())
        for k in "CLFD": pairs[k].append((a[k], b[k]))
    m6[lab] = {"rater_A_total": ta, "rater_B_total": tb, "max": 48, "per_scenario": per,
               "rater_B_by_criterion": {k: sum(B[lab][s][k] for s in B[lab]) for k in "CLFD"},
               "builtin_exceptions": sum(1 for r in d["results"] if (r.get("exc_type") or "").startswith("builtins."))}
def kappa(pr):
    n = len(pr); po = sum(1 for a, b in pr if a == b) / n
    pa = sum(a for a, _ in pr) / n; pb = sum(b for _, b in pr) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3), round(po, 3)
m6["agreement"] = {k: {"kappa": kappa(v)[0], "raw_agreement": kappa(v)[1], "n": len(v)} for k, v in pairs.items()}
res["M6_error_messages"] = m6

# ---------------------------------------------------------------- M7
plan = J("data/raw/codegen/plan.json")
def cg(path, plan):
    d = json.load(open(path)); errs = [x for x in d["generalDiagnostics"] if x["severity"] == "error"]
    gen_files = sorted({os.path.basename(x["file"]) for x in errs if "/gen_" in x["file"]})
    caught = {"a": 0, "b": 0}; total = {"a": 0, "b": 0}
    for b, e in plan.items():
        for k in "ab":
            p = e.get("plant_" + k)
            if isinstance(p, dict):
                total[k] += 1
                if any(x["file"].endswith(f"use_{b}.py") and x["range"]["start"]["line"] + 1 == p["line"] and not (x.get("rule") or "").startswith("reportUnknown") for x in errs):
                    caught[k] += 1
    return {"generated_modules_with_errors": len(gen_files), "gen_error_rules": sorted({x.get("rule") for x in errs if "/gen_" in x["file"]}), "caught": caught, "testable": total}
reads = [json.loads(l) for l in open(P("data/raw/schema_reads.jsonl"))]
res["M7_codegen"] = {"schema_requests": len(reads), "schemas": len(plan), "from_corrected_block": sorted(b for b, e in plan.items() if e["variant"] == "corrected"),
                     "generate_errors": sorted(b for b, e in plan.items() if "generate_error" in e),
                     "strict": cg(P("data/raw/codegen_pyright_strict.json"), plan), "standard": cg(P("data/raw/codegen_pyright_standard.json"), plan),
                     "strict_with_patch_0004": cg(P("data/raw/codegen_0004_pyright_strict.json"), J("data/raw/codegen_0004/plan.json"))}
check("M7 read cap respected (<= 30 schema requests)", len(reads) <= 30)

# ---------------------------------------------------------------- unit tests around patches
ut = {n: open(P("data/raw/unit_tests", n + ".txt")).read() for n in ("gpy-main", "gpy-patched", "gpy-cg", "gpy-0192", "gpy-0192p")}
res["unit_tests"] = {n: {"passed": t.count("PASSED "), "failed": t.count("FAILED ")} for n, t in ut.items()}
check("0003 leaves every unit-test outcome unchanged", ut["gpy-main"] == ut["gpy-patched"])
check("0004 leaves every unit-test outcome unchanged", ut["gpy-main"] == ut["gpy-cg"])
check("0001 leaves every unit-test outcome unchanged (v0.19.2 tests)", ut["gpy-0192"] == ut["gpy-0192p"])

# ---------------------------------------------------------------- hypotheses and controls
H = {}
H["H1"] = {"stated": "latest PyPI release (0.19.2) scores 0% to checkers", "value_pct": m1["genlayer_py-0.19.2"]["score_pct"], "holds": m1["genlayer_py-0.19.2"]["score_pct"] == 0}
H["H2"] = {"stated": "0.20.0rc1 stays below 90%", "value_pct": m1["genlayer_py-0.20.0rc1"]["score_pct"], "holds": m1["genlayer_py-0.20.0rc1"]["score_pct"] < 90}
H["H3"] = {"stated": ">= 10 client operations in one SDK only (after pass 2)", "value": p2["one_sdk_only_after_pass2"], "holds": p2["one_sdk_only_after_pass2"] >= 10}
H["S-a"] = {"stated": "mypy strict catches >= 8/12 with py.typed (rc1, main) vs <= 2/12 on 0.19.2",
            "values": {v: len(m3[v]["mypy_bugs_caught"]) for v in ("v19", "v20", "vmain")},
            "holds": len(m3["v20"]["mypy_bugs_caught"]) >= 8 and len(m3["vmain"]["mypy_bugs_caught"]) >= 8 and len(m3["v19"]["mypy_bugs_caught"]) <= 2}
H["S-b"] = {"stated": "genlayer-js 2.2.0 tsc --strict catches >= 10/12", "value": len(m4["2.2.0"]["ts7"]["bugs_caught"]), "holds": len(m4["2.2.0"]["ts7"]["bugs_caught"]) >= 10}
res["hypotheses"] = H
NC = {"NC1": m1["attrs-25.4.0"]["score_pct"] >= 95,
      "NC2": m1["NC2-genlayer_py-0.20.0rc1-minus-py.typed"]["score_pct"] == 0 and not m1["NC2-genlayer_py-0.20.0rc1-minus-py.typed"]["py_typed"] and m3["nc2-v20"]["mypy_ok_codes"].get("import-untyped", 0) > 0,
      "NC3": nc3["total_dts"] == 5, "NC4": checks[[c[0] for c in checks].index("NC4 parity matcher on fixtures")][1], "NC5": nc5,
      "NC6": m3["vempty"]["mypy_ok_codes"].get("import-not-found", 0) == 5}
res["negative_controls"] = NC
for k, v in NC.items(): check(f"{k} passes", v)

# ---------------------------------------------------------------- compare / emit
def stable(o): return json.loads(json.dumps(o, sort_keys=True))
if EMIT:
    json.dump(stable(res), open(P("data/results.json"), "w"), indent=1, sort_keys=True); print("wrote data/results.json")
else:
    stored = J("data/results.json")
    for k in res: check(f"recomputed {k} == data/results.json", stable(res[k]) == stored.get(k))

# MANIFEST
man = P("MANIFEST.sha256")
if os.path.exists(man) and not EMIT:
    bad = 0; n = 0
    for l in open(man):
        h, f = l.rstrip("\n").split("  ", 1); n += 1
        if hashlib.sha256(open(P(f), "rb").read()).hexdigest() != h: bad += 1; print("MANIFEST mismatch:", f)
    check(f"MANIFEST.sha256 ({n} files)", bad == 0)

ok = sum(1 for c in checks if c[1])
for name, good, detail in checks:
    print(("PASS " if good else "FAIL ") + name + (f"  [{detail}]" if detail and not good else ""))
print(f"{ok}/{len(checks)} checks pass")
sys.exit(0 if ok == len(checks) else 1)
