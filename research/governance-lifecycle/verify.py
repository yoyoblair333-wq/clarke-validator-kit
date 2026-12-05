#!/usr/bin/env python3
"""Re-derive every reported number from committed files. Python standard library only.

  A. the pre-registration files are unchanged since their commit;
  B. the ABI inventory: 13 artifacts, function/error/event totals, every ABI name the
     pre-registration cites is in it (and, given clone paths, the inventory is re-built);
  C. every configuration's bounds, recomputed from the formula in prereg.json;
  D. every TLC log, re-read: outcome, violated property, distinct states, against data/results.json;
  E. every counterexample replayed step by step through scripts/twin.py, an independent
     transcription of the transition rules; the property fails on the last state only;
  F. the two negative controls violate the property they test;
  G. state counts: twin.bfs() against TLC's distinct-state count for XC1-XC3;
  H. the headline numbers quoted in README.md and RESULTS.md;
  I. data/timelines.md is what scripts/timeline.py renders from the traces;
  J. MANIFEST.sha256.

Usage: python3 verify.py [--quick] [genlayer-networks checkout] [POC checkout]
--quick skips G (about two minutes). Prints N/N checks passed; exits 1 on any failure.
"""
import glob, hashlib, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))
import twin  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
QUICK = "--quick" in sys.argv
checks = []


def check(name, ok, detail=""):
    checks.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))


def rel(p):
    return os.path.join(HERE, p)


def sha(p):
    return hashlib.sha256(open(rel(p), "rb").read()).hexdigest()


# A ------------------------------------------------------------------------------------
bad = [p for d, p in (l.split() for l in open(rel("PREREGISTRATION.sha256"))) if sha(p) != d]
check("A pre-registration unchanged", not bad, f"changed={bad}")

# B ------------------------------------------------------------------------------------
inv = json.load(open(rel("data/abi_inventory.json")))["artifacts"]
tot = {k: sum(len(v[k]) for v in inv.values()) for k in ("function", "error", "event")}
check("B1 ABI inventory totals", len(inv) == 13 and tot == {"function": 304, "error": 283, "event": 112},
      f"artifacts={len(inv)} {tot}")
names = {s.split("(")[0] for v in inv.values() for k in ("function", "error", "event") for s in v[k]}
md = open(rel("PREREGISTRATION.md")).read()
tables = md.split("### Action-to-ABI map")[1].split("### Assumptions")[0]
cited = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)\(", tables)) | set(re.findall(r"`([A-Z][A-Za-z]+)`", tables))
model_names = {"Create", "FreezeStart", "DOpen", "DClose", "LateVote", "Settle", "DVetoEnd", "Veto", "ExtendVeto",
               "Override", "GLFApprove", "DRRExpire", "DTLEnd", "Execute", "DQExpire", "MechVoid", "CSpam", "CVoid",
               "CRaise", "CRR", "CDrop", "Unfreeze", "MaintOn", "MaintOff", "Tick", "Frozen"}
missing = sorted(x for x in cited - model_names if x not in names and x[0].isupper() and x not in
                 {"Pending", "Active", "Timelock", "Queued", "Spam", "Voided", "Vetoed", "Expired", "Executed",
                  "Succeeded", "ExecFailed", "RR", "TL", "GLF", "POC", "ABI", "RM", "SANY", "TLC"})
cited_fn = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)\(", tables)) - model_names - {"proposalNextAction"}
bad_fn = [x for x in cited_fn if x not in names]
check("B2 every ABI name cited in the two maps exists", not bad_fn and not missing,
      f"{len(cited_fn)} function/error/event names checked; missing={bad_fn + missing}")
if len(args) >= 2:
    net, poc = args[0], args[1]
    import tempfile, shutil
    tmp = tempfile.mkdtemp()
    shutil.copytree(rel("scripts"), os.path.join(tmp, "scripts"))
    subprocess.run([sys.executable, os.path.join(tmp, "scripts/abi_inventory.py"), net, poc], check=True,
                   stdout=subprocess.DEVNULL)
    same = all(open(os.path.join(tmp, "data", f), "rb").read() == open(rel("data/" + f), "rb").read()
               for f in ("abi_inventory.json", "sources.json"))
    shutil.rmtree(tmp)
    check("B3 inventory re-built from the clones is byte-identical", same)

# C ------------------------------------------------------------------------------------
P = json.load(open(rel("prereg.json")))
X = json.load(open(rel("posthoc.json")))
plans = {r["id"]: (r, "pre") for r in P["runs"]}
plans.update({r["id"]: (r, "post") for r in X["runs"]})


def cfg_consts(rid):
    c = {}
    for line in open(rel(f"model/cfg/{rid}.cfg")):
        m = re.match(r"\s+(\w+)\s*(=|<-)\s*(\S+)", line)
        if m:
            v = m.group(3)
            c[m.group(1)] = -1 if v == "NegOne" else True if v == "TRUE" else False if v == "FALSE" else int(v)
    return c


def expected_bounds(run, kind):
    b = dict(P["base"])
    if kind == "post" and run.get("scope") == "S":
        b.update(X["scope_S"])
    b.update(run.get("config", {})); b.update(run.get("bound_overrides", {}))
    life = (b["MaxClass"] + 1) * b["Prep"] + b["Vote"] + b["MaxLateExt"] * b["LateExt"]
    tail = max(b["VetoW"], b["VetoExtW"]) + max(b["ReviewW"], b["TL"]) + b["ExecW"]
    u = life + max(tail, b["SettleDelay"])
    return {"UBound": u, "WBound": u + b["Budget"], "P4Bound": b["Budget"], "P5Bound": b["SettleDelay"] + b["Budget"]}


cfgs = sorted(os.path.basename(p)[:-4] for p in glob.glob(rel("model/cfg/*.cfg")))
badb = []
for rid in cfgs:
    run, kind = plans[rid.split(".h")[0]]
    if kind == "post" and run.get("scope") == "S":
        pass
    c = cfg_consts(rid)
    if any(c[k] != v for k, v in expected_bounds(run, kind).items()):
        badb.append(rid)
check("C bounds recomputed for every configuration", not badb, f"{len(cfgs)} configurations, mismatches={badb}")

# D ------------------------------------------------------------------------------------
R = json.load(open(rel("data/results.json")))
mism = []
for log in sorted(glob.glob(rel("data/tlc/*.log"))):
    rid = os.path.basename(log)[:-4]
    text = open(log).read()
    m = re.search(r"Error: Invariant (\w+) is violated", text)
    outcome = "violation" if m else "hold" if "No error has been found" in text else "incomplete"
    dist = re.findall(r"states generated, ([\d,]+) distinct states found, [\d,]+ states left on queue\.", text)
    d = int(dist[-1].replace(",", "")) if dist else None
    r = R.get(rid, {})
    if (outcome, m.group(1) if m else None, d) != (r.get("outcome"), r.get("violated"), r.get("distinct")):
        mism.append(rid)
check("D TLC logs re-read agree with data/results.json", not mism and len(R) == len(glob.glob(rel("data/tlc/*.log"))),
      f"{len(R)} logs, mismatches={mism}")
complete = {k: v for k, v in R.items() if v["outcome"] != "incomplete"}
pred = sum(1 for v in complete.values() if v["as_predicted"])
unpred = sorted(k for k, v in complete.items() if not v["as_predicted"])
check("D2 completed runs and predictions", len(complete) == 25 and unpred == ["R01", "X12", "X15"],
      f"{len(complete)} completed, {pred} as predicted, {len(complete) - pred} not; "
      f"{sum(1 for v in R.values() if v['outcome'] == 'incomplete')} stopped; not predicted: {unpred}")

# E ------------------------------------------------------------------------------------
traces = sorted(glob.glob(rel("data/tlc/*.trace.json")))
bad_e, steps_total = [], 0
for path in traces:
    rid = os.path.basename(path).split(".trace")[0]
    c = cfg_consts(rid)
    invs = open(rel(f"model/cfg/{rid}.cfg")).read().split("INVARIANTS")[1].split()
    ce = json.load(open(path))["counterexample"]
    states = [twin.from_tlc(x[1]) for x in ce["state"]]
    ok = twin.freeze_state(states[0]) in {twin.freeze_state(s) for s in twin.inits(c)}
    for a in ce["action"]:
        s0, s1, name = twin.from_tlc(a[0][1]), twin.from_tlc(a[2][1]), a[1]["name"]
        ok &= (name, twin.freeze_state(s1)) in {(n, twin.freeze_state(x)) for n, x in twin.successors(c, s0)}
        steps_total += 1
    props = twin.props(c)
    violated = R[rid]["violated"]
    ok &= not props[violated](states[-1])
    ok &= all(props[p](s) for p in invs for s in states[:-1])
    if not ok:
        bad_e.append(rid)
check("E every counterexample replays through the independent transcription", not bad_e,
      f"{len(traces)} traces, {steps_total} steps, failures={bad_e}")

# F ------------------------------------------------------------------------------------
check("F1 NC1 (timelock removed) violates P3", R["NC1"]["outcome"] == "violation" and R["NC1"]["violated"] == "P3a")
check("F2 NC2 (unbounded freeze) violates P4", R["NC2"]["outcome"] == "violation" and R["NC2"]["violated"] == "P4"
      and R["XN2"]["violated"] == "P4w")

# G ------------------------------------------------------------------------------------
if not QUICK:
    for rid in ("XC1", "XC2", "XC3"):
        run, _ = plans[rid]
        n = twin.bfs(cfg_consts(rid), run.get("action_constraint"))
        check(f"G {rid} state count, twin vs TLC", R[rid]["outcome"] == "hold" and n == R[rid]["distinct"],
              f"twin={n:,} TLC={R[rid]['distinct']:,}")

# H ------------------------------------------------------------------------------------
readme, results = open(rel("README.md")).read(), open(rel("RESULTS.md")).read()
nums = {f"{R['X01']['distinct']:,}", f"{R['X06']['distinct']:,}"}
check("H headline state counts appear in README and RESULTS", all(n in readme and n in results for n in nums),
      ", ".join(sorted(nums)))
nq = len(re.findall(r"^\| Q\d+ \|", readme, re.M))
check("H2 handoff question count", nq == int(re.search(r"(\d+) handoff questions", readme).group(1)), f"{nq} questions")

# I ------------------------------------------------------------------------------------
r = subprocess.run([sys.executable, rel("scripts/timeline.py"), "--check"])
check("I timelines up to date", r.returncode == 0)

# J ------------------------------------------------------------------------------------
badm = [p for d, p in (l.split() for l in open(rel("MANIFEST.sha256"))) if sha(p) != d]
check("J manifest", not badm, f"changed={badm}")

print(f"\n{sum(checks)}/{len(checks)} checks passed")
sys.exit(0 if all(checks) else 1)
