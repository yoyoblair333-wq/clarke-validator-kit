"""Recompute every count in README.md / RESULTS.md from the raw files in data/ and prereg/.

python3 -I verify.py          (standard library only; works offline and from a `git archive` copy)
Exit 0 when every check passes.
"""
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "data")
PREREG_SHA = "3ab9da937918c31c4bc815d4579095767fe6eccea128871080e588637bc98a90"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def junit(path):
    """Return {id: outcome} with outcome in passed/skipped/failed/error (xfail counts as skipped)."""
    out = {}
    for tc in ET.parse(path).getroot().iter("testcase"):
        tid = f"{tc.get('classname')}::{tc.get('name')}"
        if tc.find("error") is not None:
            o = "error"
        elif tc.find("failure") is not None:
            o = "failed"
        elif tc.find("skipped") is not None:
            o = "skipped"
        else:
            o = "passed"
        out[tid] = o
    return out


def outcomes(path):
    for tc in ET.parse(path).getroot().iter("testcase"):
        if tc.find("error") is not None:
            yield "error"
        elif tc.find("failure") is not None:
            yield "failed"
        elif tc.find("skipped") is not None:
            yield "skipped"
        else:
            yield "passed"


def counts(path):
    c = Counter(outcomes(path))
    return {k: c.get(k, 0) for k in ("passed", "skipped", "failed", "error")} | {"total": sum(c.values())}


def tail_exit(path):
    m = re.findall(r"^exit (\d+)$", open(path, encoding="utf-8", errors="replace").read(), re.M)
    return int(m[-1]) if m else None


def p(*a):
    return os.path.join(D, *a)


# 0. pre-registration hash
check("PREREG.md sha256 matches the pushed pre-registration",
      hashlib.sha256(open(os.path.join(ROOT, "PREREG.md"), "rb").read()).hexdigest() == PREREG_SHA)

# 1. unit suite
u1, u2 = counts(p("unit", "run1.xml")), counts(p("unit", "run2.xml"))
check("unit run1: 1959 collected, 1952 passed, 7 skipped, 0 failed, 0 errors",
      u1 == {"passed": 1952, "skipped": 7, "failed": 0, "error": 0, "total": 1959}, u1)
check("unit run2: same counts as run1", u2 == u1, u2)
check("unit run1/run2 exit 0", tail_exit(p("unit", "run1.log")) == 0 and tail_exit(p("unit", "run2.log")) == 0)
j1, j2 = junit(p("unit", "run1.xml")), junit(p("unit", "run2.xml"))
pass1 = {k for k, v in j1.items() if v == "passed"}
pass2 = {k for k, v in j2.items() if v == "passed"}
check("NC2: run1 and run2 have the identical set of passed test ids", pass1 == pass2 and len(pass1) == 1952,
      f"{len(pass1)} vs {len(pass2)}, symmetric difference {len(pass1 ^ pass2)}")
skips = sorted(k for k, v in j1.items() if v == "skipped")
check("unit: all 7 skips are the lua-interpreter skips",
      len(skips) == 7 and all("lua" in k for k in skips), skips)
rate = u1["passed"] / u1["total"]
check("H1: unit pass rate >= 99% of collected tests", rate >= 0.99, f"{rate:.4%} (passed/collected); 100% of non-skipped")
a1 = counts(p("unit", "a1_checkout_named_src.xml"))
a1log = open(p("unit", "a1_checkout_named_src.log"), encoding="utf-8").read()
check("amendment A1 run (checkout folder named 'src'): 18 passed, 1 skipped, 94 collection errors, all errors are"
      " ModuleNotFoundError for 'backend' or 'tests'",
      a1 == {"passed": 18, "skipped": 1, "failed": 0, "error": 94, "total": 113}
      and len(re.findall(r"^E\s+ModuleNotFoundError: No module named '(backend|tests)'$", a1log, re.M)) == 94, a1)
br1 = open(p("supplementary", "br1_repro.log")).read()
check("BR1 reproduction: folder 'studio' fails to import backend, folder 'genlayer-studio' passes",
      "studio: E   ModuleNotFoundError: No module named 'backend'" in br1 and "genlayer-studio: 1 passed" in br1)
fx = counts(p("supplementary", "br1_fix_option2_full_unit.xml"))
check("BR1 fix option 2 (pythonpath in tests/unit/pytest.ini), folder 'studio': full unit suite 1959 passed",
      fx == {"passed": 1959, "skipped": 0, "failed": 0, "error": 0, "total": 1959}, fx)
lua = counts(p("supplementary", "lua54_skipped_tests.xml"))
check("supplementary: the 7 lua-skipped unit tests pass once Lua 5.4 is installed",
      lua == {"passed": 7, "skipped": 0, "failed": 0, "error": 0, "total": 7}, lua)

# 2. database suite
db = counts(p("db", "run1.xml"))
check("db run1 (PostgreSQL 16): 294 collected, 293 passed, 1 xfailed, 0 failed, 0 errors",
      db == {"passed": 293, "skipped": 1, "failed": 0, "error": 0, "total": 294}, db)
check("db run1 exit 0", tail_exit(p("db", "run1.log")) == 0)
a2 = counts(p("db", "a2_harness_server_not_started.xml"))
check("amendment A2 (harness error, server not started): 283 errors, 10 passed (tests that need no database), 1 xfail",
      a2 == {"passed": 10, "skipped": 1, "failed": 0, "error": 283, "total": 294} and "port 55432 failed: Connection refused" in open(p("db", "a2_harness_server_not_started.log")).read(), a2)

# 3. frontend
fe = counts(p("frontend", "run1.xml"))
check("frontend run1: 244 tests, 244 passed", fe == {"passed": 244, "skipped": 0, "failed": 0, "error": 0, "total": 244}, fe)
files = {tc.get("classname") for tc in ET.parse(p("frontend", "run1.xml")).getroot().iter("testcase")}
check("frontend run1: 35 test files", len(files) == 35, len(files))
check("frontend type-check (vue-tsc --build --force) exit 0 and run1 exit 0",
      tail_exit(p("frontend", "type-check.log")) == 0 and tail_exit(p("frontend", "run1.log")) == 0)

# 4. three-run rule
for s in ("unit", "db", "frontend"):
    ids = [x for x in open(p(s, "rerun_ids.txt")).read().splitlines() if x.strip()]
    check(f"{s}: no failing test in run1, so no reruns were needed", ids == [], ids)

# 5. negative controls
nc = {k: counts(p("negative_controls", f"{k}.xml")) for k in ("nc1_clean", "nc1_broken", "nc3_clean", "nc3_broken")}
check("NC1: unmodified test passes, the broken assertion fails",
      nc["nc1_clean"]["passed"] == 1 and nc["nc1_broken"]["failed"] == 1 and nc["nc1_broken"]["passed"] == 0, nc)
check("NC3: frontend file passes 2/2 unmodified; broken assertion gives 1 failed",
      nc["nc3_clean"]["passed"] == 2 and nc["nc3_broken"]["failed"] == 1, nc)

# 6. integration: in-process tests
ia, ib = counts(p("integration", "inprocess", "arm_a.xml")), counts(p("integration", "inprocess", "arm_b.xml"))
alog = open(p("integration", "inprocess", "arm_a.log")).read()
check("in-process arm a (as CI collects): 13 errors, each a refused connection to localhost:4000",
      ia["error"] == 13 and ia["passed"] == 0 and alog.count("ConnectionRefusedError: [Errno 111] Connection refused") == 13, ia)
check("in-process arm b (--noconftest): 13 passed", ib == {"passed": 13, "skipped": 0, "failed": 0, "error": 0, "total": 13}, ib)

# 7. integration classification and studionet plan
orig = json.load(open(os.path.join(ROOT, "prereg", "integration_classification.json")))
a3 = json.load(open(os.path.join(ROOT, "prereg", "integration_classification.A3.json")))
cats = Counter(r["category"] for r in a3)
check("classification: 102 tests = R1 25, R2 2, R3 13, R4 3, R5 59",
      len(a3) == 102 and cats == Counter({"R5_writes": 59, "R1_deselected_by_ci_markers": 25, "R3_in_process": 13,
                                          "R4_read_only": 3, "R2_admin": 2}), dict(cats))
diff_keys = {k for x, y in zip(orig, a3) for k in x if x[k] != y[k]}
nid = sum(1 for x, y in zip(orig, a3) if x["id"] != y["id"])
check("amendment A3 changed only node ids (28 class-qualified), nothing else", diff_keys == {"id"} and nid == 28,
      f"{diff_keys}, {nid}")
loc = Counter(r["file"].split("/")[-1] for r in a3 if r["signs_with_localnet_chain"])
check("36 integration tests sign with the localnet chain: test_upgrade_contract.py 28, test_deploy_reroute_to.py 8",
      loc == Counter({"test_upgrade_contract.py": 28, "test_deploy_reroute_to.py": 8}), dict(loc))
cond = sum(1 for r in a3 if r["conditional_admin"] and r["category"] in ("R4_read_only", "R5_writes"))
check("57 of the 62 R4/R5 tests reach admin methods only conditionally", cond == 57, cond)
plan = json.load(open(os.path.join(ROOT, "prereg", "studionet_plan.A3.json")))
check("studionet plan: 19 tests, projected 34 writes, budget 40",
      len(plan["tests"]) == 19 and plan["projected_total"] == 34 == sum(t["projected_writes"] for t in plan["tests"])
      and plan["budget"] == 40)
coll = open(p("integration", "studionet_collect_only.log")).read()
check("studionet plan node ids all collect (offline collect-only, 19 items)",
      sum(int(x) for x in re.findall(r"\.py: (\d+)$", coll, re.M)) == 19 and "ERROR" not in coll)
st = json.load(open(p("integration", "proxy_selftest.json")))
check("transaction-cap proxy self-test: 40 forwarded, 2 refused, admin refused and never forwarded", st.get("pass") is True, st)

# 8. studionet arm (first run + amendment A5 re-run of the 6 tests that never reached the network)
TXM = ("eth_sendRawTransaction", "sim_fundAccount", "sim_upgradeContractCode")
ADMIN_PREFIX = ("sim_create", "sim_delete", "sim_replace", "sim_update", "sim_addProvider", "sim_resetDefaults",
                "sim_clearDb", "sim_setFinality", "sim_restore", "admin_")


def proxy(d):
    return [json.loads(line) for line in open(p("integration", d, "proxy.jsonl"))]


def tc_outcome(path):
    return next(outcomes(path))


r1, r5 = proxy("studionet"), proxy("studionet_a5")
tx1 = sum(1 for r in r1 if not r["blocked"] for m in r["methods"] if m in TXM)
tx5 = sum(1 for r in r5 if not r["blocked"] for m in r["methods"] if m in TXM)
check("NC4: studionet transactions forwarded: 20 (first run) + 16 (A5) = 36 <= 40", (tx1, tx5) == (20, 16) and tx1 + tx5 <= 40,
      (tx1, tx5))
check("NC4: no admin method forwarded and none blocked (no test reached one)",
      not any(m.startswith(ADMIN_PREFIX) for r in r1 + r5 for m in r["methods"]) and not any(r["blocked"] for r in r1 + r5))
s1 = json.load(open(p("integration", "studionet", "summary.json")))
s5 = json.load(open(p("integration", "studionet_a5", "summary.json")))
check("runner summaries agree with the proxy logs", s1["final_stats"]["tx"] == tx1 and s5["final_stats"]["tx"] == tx5)
raw = open(p("integration", "studionet", "proxy.jsonl")).read() + open(p("integration", "studionet_a5", "proxy.jsonl")).read()
check("studionet logs: node_config blocks scrubbed and no model-provider names left",
      '"node_config": {' not in raw and '"llm": {' not in raw
      and not re.search(r'"(provider|model|plugin)": "(?!<scrubbed>)', raw))
first = {int(t["n"]): tc_outcome(p("integration", "studionet", f"t{t['n']:02d}.xml")) for t in s1["tests"]}
a5 = {int(t["n"]): tc_outcome(p("integration", "studionet_a5", f"t{t['n']:02d}.xml")) for t in s5["tests"] if t["status"] == "ran"}
check("first run: 11 passed, 8 failed/error (2 InvalidChainId + 6 duplicate-contract lookups)",
      sum(v == "passed" for v in first.values()) == 11 and len(first) == 19
      and {n for n, v in first.items() if v != "passed"} == {7, 8, 11, 12, 14, 16, 18, 19})
dup = [n for n in (11, 12, 14, 16, 18, 19) if "Multiple contracts named" in open(p("integration", "studionet", f"t{n:02d}.log")).read()]
chain = [n for n in (7, 8) if "InvalidChainId" in open(p("integration", "studionet", f"t{n:02d}.log")).read()]
check("the 6 environment failures are gltest duplicate-contract errors sent before any transaction; the 2 others are InvalidChainId",
      len(dup) == 6 and chain == [7, 8] and all(t["tx_before"] == t["tx_after"] for t in s1["tests"] if t["n"] in dup))
check("A5: 5 of the 6 re-run tests passed; multi_read_erc20 not run (budget)",
      a5 == {11: "passed", 12: "passed", 14: "passed", 16: "passed", 18: "passed"}
      and [t["status"] for t in s5["tests"] if t["n"] == 19] == ["not_run_budget"])
final = {**first, **a5}
check("combined over the 19 planned tests: 16 passed, 2 failed (local-only chain id, H2 holds), 1 not run",
      sum(v == "passed" for v in final.values()) == 16 and {n for n, v in final.items() if v != "passed"} == {7, 8, 19})

# 9. manifest
man = os.path.join(ROOT, "MANIFEST.sha256")
bad = []
n = 0
for line in open(man):
    h, f = line.rstrip("\n").split("  ", 1)
    n += 1
    if hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() != h:
        bad.append(f)
check(f"MANIFEST.sha256: {n} files, all hashes match", not bad and n > 0, bad)

# 10. optional local key scan (skipped where the key file is absent, e.g. in a git archive copy elsewhere)
kp = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
if os.path.exists(kp):
    vals = [v.lower().removeprefix("0x") for v in json.load(open(kp)).values() if isinstance(v, str) and len(v) >= 64]
    hits = 0
    for d_, _, fs in os.walk(ROOT):
        for f in fs:
            t = open(os.path.join(d_, f), "rb").read().decode("utf-8", "replace").lower()
            hits += sum(1 for v in vals if v in t)
    check("no private key from the local key file appears in this folder", hits == 0, f"{hits} hits")

w = max(len(r[0]) for r in results)
for name, ok, detail in results:
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
npass = sum(1 for r in results if r[1])
print(f"\n{npass}/{len(results)} checks passed")
sys.exit(0 if npass == len(results) else 1)
