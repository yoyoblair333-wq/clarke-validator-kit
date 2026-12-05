#!/usr/bin/env python3
"""Verify research/appeal-slots with the Python standard library only.

Re-derives every reported number: input extraction, TLC counts and verdicts (from the logs),
the explicit-state cross-check (re-run), the reference implementation's verdicts (re-run),
the sizing tables and seed ratio (re-computed), the timelines (re-generated), the figures
quoted in README.md and RESULTS.md, and the file hashes. Prints N/N.

Hypothesis is not in the standard library, so the property tests are checked from their
recorded output (data/property_tests.json); re-run them with python3 scripts/test_slots_ref.py.
"""
import glob, hashlib, json, os, re, sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "scripts"))
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def J(*p):
    return json.load(open(os.path.join(HERE, *p)))


P = J("prereg.json")
RUNS = {r["id"]: r for r in P["runs"]}
TLC = J("data", "tlc", "runs.json")

# ---------------------------------------------------------------- 1. hashes
man = {}
for line in open(os.path.join(HERE, "MANIFEST.sha256")):
    h, f = line.split(None, 1)
    man[f.strip()] = h
files = sorted(os.path.relpath(p, HERE) for p in glob.glob(os.path.join(HERE, "**", "*"), recursive=True, include_hidden=True)
               if os.path.isfile(p) and "__pycache__" not in p and os.path.basename(p) != "MANIFEST.sha256")
check("MANIFEST lists every file in the folder", sorted(man) == files,
      f"unlisted {sorted(set(files) - set(man))}, missing {sorted(set(man) - set(files))}")
bad = [f for f, h in man.items() if os.path.exists(os.path.join(HERE, f)) and sha(os.path.join(HERE, f)) != h]
check("MANIFEST hashes match", not bad, str(bad))

AMENDED = {"scripts/run_tlc.py": "-noGenerateSpecTE and log hygiene (RESULTS.md, deviation 3)"}
pre = [l.split(None, 1) for l in open(os.path.join(HERE, "PREREGISTRATION.sha256"))]
mism = sorted(f.strip() for h, f in pre if sha(os.path.join(HERE, f.strip())) != h)
check("pre-registered files unchanged except the declared amendment", mism == sorted(AMENDED), str(mism))

# ---------------------------------------------------------------- 2. inputs
src = J("data", "inputs", "SOURCES.json")
aw_src = os.path.join(RES, src["appeal_window_stats.json"]["source"])
if os.path.exists(aw_src):
    check("appeal_window_stats.json is a byte copy of its source",
          sha(aw_src) == src["appeal_window_stats.json"]["sha256"] == sha(os.path.join(HERE, "data/inputs/appeal_window_stats.json")))
    raws = src["studionet_timing.json"]["derived_from"]
    check("studionet raw records unchanged (%d files)" % len(raws),
          all(sha(os.path.join(RES, f)) == h for f, h in raws.items()))
    lat, win = [], []
    for f in sorted(raws):
        d = json.load(open(os.path.join(RES, f)))
        ta, tp = d.get("timestamp_awaiting_finalization"), d.get("timestamp_appeal")
        dl = ((d.get("consensus_history") or {}).get("latestDecision") or {}).get("appealDeadline")
        if ta and tp:
            lat.append(tp - ta)
        elif ta and dl:
            win.append(dl - ta)
    st = J("data", "inputs", "studionet_timing.json")
    check("studionet latencies re-derived (11 s, 12 s)", lat == [x["latency_s"] for x in st["latencies"]] == [11, 12])
    check("studionet window re-derived: 30 s on 41 of 44, 31 s on 3",
          (win.count(30), win.count(31), len(win)) == (41, 3, 44))
    pr = os.path.join(RES, src["willingness_k5.json"]["source"])
    rows = [{"bond_W": c["B"], "a": c["slots"]["a"]} for c in json.load(open(pr))["cells"] if c["k"] == 5]
    mine = [{"bond_W": r["bond_W"], "a": r["a"]} for r in J("data", "inputs", "willingness_k5.json")["rows"]]
    check("willingness a re-derived from appeal-games-real-bonds (97W: 0.4892)",
          sha(pr) == src["willingness_k5.json"]["sha256"] and rows == mine
          and next(r["a"] for r in mine if r["bond_W"] == 97) == 0.4892)
else:
    print("note: sibling folders not present; input re-derivation skipped")

# ---------------------------------------------------------------- 3. TLC from the logs
def parse(log):
    t = open(os.path.join(HERE, log)).read()
    m = re.search(r"(\d[\d,]*) states generated, (\d[\d,]*) distinct states found", t)
    v = re.search(r"Error: Invariant (\w+) is violated", t)
    return (int(m.group(2).replace(",", "")) if m else None, v.group(1) if v else None,
            "Model checking completed. No error has been found." in t, "Deadlock" in t)


n_pred = 0
for rid, run in RUNS.items():
    rec = TLC[rid]
    d, v, ok, dead = parse(rec["count"]["log"])
    good = ok and not dead and v is None and d == rec["count"]["distinct"]
    viol = []
    for r in rec["verdict_runs"]:
        dd, vv, okk, _ = parse(r["log"])
        if vv:
            viol.append(vv)
            good &= os.path.exists(os.path.join(HERE, "data", "tlc", f"{rid}.{vv}.trace.json"))
        else:
            good &= okk and dd == d                       # the last, complete run explores everything
    invs = P["slot_appeal_invariants"] if run["module"] == "SlotAppeal" else P["slot_seed_invariants"]
    verd = {i: ("violated" if i in viol else "holds") for i in invs}
    good &= verd == rec["verdicts"]
    as_pred = sorted(viol) == sorted(run["predict"]["violated"])
    n_pred += as_pred
    check(f"TLC {rid}: {d} states, violated {sorted(viol) or 'none'}, as predicted", good and as_pred)
check("TLC runs as predicted: 18/18", n_pred == 18 == len(RUNS))
NC = {"A05": ["P1a", "P1b"], "B03": ["P3"], "B04": ["P3"], "A09": ["P2s"], "A10": ["P2"], "A11": ["P4b"], "B05": ["P3r"]}
check("negative controls caught their target: 7/7",
      all(all(TLC[r]["verdicts"][i] == "violated" for i in invs) for r, invs in NC.items()))
check("design runs: every invariant holds (A01 A02 A08 A12 B01 B02 B06)",
      all(all(x == "holds" for x in TLC[r]["verdicts"].values()) for r in ["A01", "A02", "A08", "A12", "B01", "B02", "B06"]))

# ---------------------------------------------------------------- 4. explicit-state cross-check (re-run)
import xcheck_bfs as X  # noqa: E402
xs = {}
for rid, run in RUNS.items():
    m = X.SlotAppeal(X.constants(run)) if run["module"] == "SlotAppeal" else X.SlotSeed(X.constants(run))
    xs[rid] = X.explore(m)
cnt = sum(xs[r]["distinct"] == TLC[r]["count"]["distinct"] for r in RUNS)
ver = sum(xs[r]["verdicts"][k] == TLC[r]["verdicts"][k] for r in RUNS for k in TLC[r]["verdicts"])
nver = sum(len(TLC[r]["verdicts"]) for r in RUNS)
check(f"cross-check state counts equal TLC: {cnt}/18", cnt == 18)
check(f"cross-check verdicts equal TLC: {ver}/{nver}", ver == nver == 114)
check("cross-check finds no deadlock", all(xs[r]["deadlocks"] == 0 for r in RUNS))
stored = J("data", "xcheck.json")
check("data/xcheck.json equals the re-run", all(stored[r]["distinct"] == xs[r]["distinct"]
                                                 and stored[r]["verdicts"] == xs[r]["verdicts"] for r in RUNS))

# ---------------------------------------------------------------- 5. reference implementation (re-run)
import slots_ref as R  # noqa: E402
ref = J("data", "reference.json")
for label, scheds, expect in (("preregistered", R.PREREG_SCHEDULES, 95), ("posthoc_three_schedules", R.ALL_SCHEDULES, 96)):
    agree, same = 0, True
    for rid, run in RUNS.items():
        c = dict(P["slot_appeal_base"]) if run["module"] == "SlotAppeal" else {}
        c.update(run["config"])
        n, v, badc = R.verdicts_window(c, scheds) if run["module"] == "SlotAppeal" else R.verdicts_seed(c)
        agree += sum(v[k] == TLC[rid]["verdicts"][k] for k in v)
        same &= ref[label]["runs"][rid]["verdicts"] == v and ref[label]["runs"][rid]["scenarios"] == n
    check(f"reference implementation, {label}: {agree}/96 verdicts agree with TLC", agree == expect)
    check(f"data/reference.json ({label}) equals the re-run", same and ref[label]["agree"] == agree)
dis = [(r, k) for r in RUNS for k, ok in ref["preregistered"]["runs"][r]["agrees_with_tlc"].items() if not ok]
check("the one pre-registered disagreement is A04/P2s", dis == [("A04", "P2s")], str(dis))

# ---------------------------------------------------------------- 6. property tests (recorded)
pt = J("data", "property_tests.json")
check("property tests: 100,000 examples, no counterexample",
      pt["examples"] == 100000 and pt["result"] == "no counterexample"
      and all(pt[k] > 0 for k in ("T1_premise", "T2_premise", "T2_P2s_premise", "T3_premise")))

# ---------------------------------------------------------------- 7. sizing and seed ratio (re-computed)
import sizing as S  # noqa: E402
sz = S.compute()
stored = J("data", "sizing.json")
check("data/sizing.json equals the re-computation", json.loads(json.dumps(sz)) == stored)
check("data/sizing.md equals the re-computation", S.table_md(sz) == open(os.path.join(HERE, "data", "sizing.md")).read())
b = sz["by_sample"]
H = sz["hypotheses"]
check("pooled latency sample: 28 values, 26 Bradbury (median 6 s) + 11 s, 12 s",
      len(sz["samples"]["pooled"]) == 28 and len(sz["samples"]["bradbury"]) == 26
      and sorted(sz["samples"]["bradbury"])[12:14] == [6, 6] and sz["samples"]["studionet"] == [11, 12])
check("target 3.977%, full fallback 3.477%",
      round(100 * sz["target"], 3) == 3.977 and round(100 * sz["full_fallback_missed"], 3) == 3.477)
check("H1 holds: no exclusive (L, F) meets the target at 30 s; best 17.9% at L = 9", H["H1"]["holds"]
      and round(100 * b["pooled"]["excl_best_W30"]["missed"], 1) == 17.9 and b["pooled"]["excl_best_W30"]["L"] == 9)
check("H2: W* = 61 s (L = 13, F = 4, missed 3.83%); Bradbury 57, studionet 65, 17 s RPC 90",
      (b["pooled"]["excl_Wstar"]["W"], b["pooled"]["excl_Wstar"]["L"], b["pooled"]["excl_Wstar"]["F"]) == (61, 13, 4)
      and round(100 * b["pooled"]["excl_Wstar"]["missed"], 2) == 3.83
      and [b[k]["excl_Wstar"]["W"] for k in ("bradbury", "studionet", "rpc17")] == [57, 65, 90])
cl = sz["cum_L1to4_F4_pooled"]
check("H3 holds: cumulative meets the target at 30 s for L = 1..5 (pooled)", H["H3"]["L_values_with_F4"] == [1, 2, 3, 4, 5])
check("cumulative L=4: 3.48% / 0.50 wasted; L=5: 3.83% / 0.40 wasted",
      (round(100 * cl["4"]["missed"], 2), round(cl["4"]["wasted"], 2), round(100 * cl["5"]["missed"], 2),
       round(cl["5"]["wasted"], 2)) == (3.48, 0.5, 3.83, 0.4))
check("cumulative meets at 30 s on every sample (L max 5, 5, 4, 3)",
      [max(L for L, F in b[k]["cum_meets_W30"]) for k in ("pooled", "bradbury", "studionet", "rpc17")] == [5, 5, 4, 3])
r97 = next(r for r in sz["rungs_pooled"] if r["bond_W"] == 97)
check("race at 97W, k=5: 3.69% missed, 1.45 duplicates; cumulative wastes 66-72% fewer",
      round(100 * r97["race_missed"], 2) == 3.69 and round(r97["race_redundant"], 2) == 1.45
      and round(100 * (1 - cl["4"]["wasted"] / r97["race_redundant"])) == 66
      and round(100 * (1 - cl["5"]["wasted"] / r97["race_redundant"])) == 72)
check("cumulative (L=4, F=4) meets each rung's target at 30 s and wastes less than the race on every rung",
      all(r["cum_meets_W30_L4"] and r["cum_L4_F4_W30"]["wasted"] < r["race_redundant"] for r in sz["rungs_pooled"]))
check("Bradbury 1,800 s: exclusive L=13, F=4 misses exactly 3.477% (pooled, Bradbury, studionet)",
      all(abs(b[k]["excl_W1800_L13_F4"] - sz["full_fallback_missed"]) < 1e-15 for k in ("pooled", "bradbury", "studionet")))
check("H4: seed-bias ratios 5/3, 7/4, 11/6 (all <= 2)",
      [sz["H4_seed_ratio"][k]["exact"] for k in ("3", "4", "5")] == ["5/3", "7/4", "11/6"] and H["H4"]["holds"])

# ---------------------------------------------------------------- 8. timelines
import timelines as T  # noqa: E402
check("data/timelines.md equals a fresh rendering of the 17 traces",
      T.build() == open(os.path.join(HERE, "data", "timelines.md")).read()
      and len(glob.glob(os.path.join(HERE, "data", "tlc", "*.trace.json"))) == 17)

# ---------------------------------------------------------------- 9. figures quoted in the write-ups
readme = open(os.path.join(HERE, "README.md")).read()
results = open(os.path.join(HERE, "RESULTS.md")).read()
quoted = ["17.9%", "61 s", "3.83%", "3.48%", "0.40", "0.50", "1.45", "3.69%", "66–72%", "18 of 18", "18 / 18",
          "114 / 114", "96 / 96", "95 / 96", "100,000", "1.67–1.83×", "57 s", "65 s", "90 s", "7 / 7"]
miss = [q for q in quoted if q not in readme]
check(f"README quotes the verified figures ({len(quoted)})", not miss, str(miss))
quoted_r = ["357,696", "233,280", "74,400", "3,576", "95 of 96", "96 of 96", "4,972", "12,921", "5,378", "1,499",
            "5/3", "7/4", "11/6", "17.9%", "W\\* = 61 s", "0.004"]
miss = [q for q in quoted_r if q not in results]
check(f"RESULTS quotes the verified figures ({len(quoted_r)})", not miss, str(miss))
for rid in RUNS:
    d = f"{TLC[rid]['count']['distinct']:,}"
    if f"| {rid} |" in results and d not in results.split(f"| {rid} |")[1].split("\n")[0]:
        check(f"RESULTS state count for {rid}", False, d)

passed = sum(ok for _, ok in CHECKS)
print(f"\n{passed}/{len(CHECKS)} checks passed")
sys.exit(0 if passed == len(CHECKS) else 1)
