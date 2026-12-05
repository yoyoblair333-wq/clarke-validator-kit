#!/usr/bin/env python3
"""
Reruns every check of research/part3-replication and grades the pre-registered claims.

  python3 reproduce.py [--jar PATH] [--scopes A,C] [--skip-xcheck] [--budget-min 45]

1. TLC: every configuration in spec/cfg/plan.json for the selected scopes.
   Runs expected to be violated use one worker (shortest counterexample, BFS).
   Logs go to results/tlc/<run>.log (progress lines removed).
2. Cross-check: xcheck/bfs_model.py once per (scope, transition system).
   Output goes to results/xcheck/<scope>_<system>.json.
3. Compares verdicts, distinct-state counts and BFS depth, grades F5.1-F5.4,
   REPAIR and S6 against prereg.json, writes results/results.json and run_log.txt.
"""
import argparse, json, os, re, subprocess, sys, time, platform

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.join(HERE, "spec")
RES = os.path.join(HERE, "results")
SYSTEM_ARGS = {"PreHotfix": ("inline", "0"), "Hotfix": ("sweep", "1"),
               "Race": ("race", "1"), "CurrentInline": ("inline", "1")}


def log(msg, fh):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + msg
    print(line, flush=True)
    fh.write(line + "\n"); fh.flush()


def parse_tlc(text):
    r = {}
    m = re.findall(r"([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue", text)
    if m:
        g, d, q = m[-1]
        r.update(generated=int(g.replace(",", "")), distinct=int(d.replace(",", "")),
                 left_on_queue=int(q.replace(",", "")))
    m = re.search(r"The depth of the complete state graph search is (\d+)", text)
    if m:
        r["depth"] = int(m.group(1))
    if "Model checking completed. No error has been found." in text:
        r["verdict"] = "holds"
    elif re.search(r"Error: Invariant (\w+) is violated", text):
        r["verdict"] = "violated"
        r["violated"] = re.search(r"Error: Invariant (\w+) is violated", text).group(1)
    elif "Action property" in text and "violated" in text:
        r["verdict"] = "violated"; r["violated"] = "action property"
    elif "Temporal properties were violated" in text:
        r["verdict"] = "violated"; r["violated"] = "temporal"
    elif "Deadlock reached" in text:
        r["verdict"] = "violated"; r["violated"] = "deadlock"
    else:
        r["verdict"] = "incomplete"
    states = re.findall(r"^State (\d+): <(\w+)", text, re.M)
    if states:
        r["trace_states"] = int(states[-1][0])
        r["trace_actions"] = [a for _, a in states]
        last = text[text.rfind("State %s:" % states[-1][0]):]
        st = re.search(r'/\\ status = "(\w+)"', last)
        r["trace_last_status"] = st.group(1) if st else None
    return r


def run_tlc(jar, run, info, budget_s, fh):
    workers = "1" if info["expected"] == "violated" or "exploratory" in info["expected"] else "2"
    meta = os.path.join("/tmp", "p3meta_" + run)
    cmd = ["java", "-Xmx3g", "-XX:+UseParallelGC", "-cp", jar, "tlc2.TLC", "-workers", workers,
           "-noGenerateSpecTE", "-metadir", meta, "-config", os.path.join("cfg", info["cfg"]),
           "Part3Voided.tla"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=SPEC, capture_output=True, text=True, timeout=budget_s)
        text = p.stdout + p.stderr
        timed_out = False
    except subprocess.TimeoutExpired as e:
        text = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        timed_out = True
    secs = round(time.time() - t0, 1)
    keep = [l for l in text.splitlines() if not l.startswith(("Picked up", "Progress(", "Checking temporal",
                                                              "Finished checking temporal"))]
    os.makedirs(os.path.join(RES, "tlc"), exist_ok=True)
    open(os.path.join(RES, "tlc", run + ".log"), "w").write("\n".join(keep) + "\n")
    r = parse_tlc(text)
    if timed_out:
        r["verdict"] = "partial (time budget)"
    r["seconds"] = secs
    r["workers"] = int(workers)
    subprocess.run(["rm", "-rf", meta])
    log(f"TLC {run}: {r.get('verdict')} distinct={r.get('distinct')} depth={r.get('depth')} "
        f"trace={r.get('trace_states')} ({secs}s)", fh)
    return r


def run_xcheck(scope, system, consts, budget_s, fh):
    hang, ra = SYSTEM_ARGS[system]
    out = os.path.join(RES, "xcheck", f"{scope}_{system}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = [sys.executable, "-I", os.path.join(HERE, "xcheck", "bfs_model.py"), str(consts["N"]),
           str(consts["NormalSize"]), str(consts["AppealSize"]), str(consts["MaxRound"]), hang, ra, "1", "1" if consts["Tribunals"] else "0", out]
    t0 = time.time()
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=budget_s, check=True)
    except subprocess.TimeoutExpired:
        log(f"xcheck {scope}_{system}: partial (time budget)", fh)
        return None
    except subprocess.CalledProcessError as e:
        log(f"xcheck {scope}_{system}: failed rc={e.returncode} {e.stderr[-300:]}", fh)
        return None
    d = json.load(open(out))
    log(f"xcheck {scope}_{system}: distinct={d['distinct_states']} levels={d['bfs_levels']} "
        f"({round(time.time() - t0, 1)}s)", fh)
    return d


def py_verdict(x, prop):
    if x is None:
        return None
    if prop in x["invariants"]:
        return x["invariants"][prop]["verdict"]
    if prop in x["action_properties"]:
        return x["action_properties"][prop]
    if prop in ("L1", "L2"):
        return x["liveness"][prop]
    if prop == "RaceBothEnabled":
        r = x.get("race")
        return None if r is None else ("holds" if r["hanging_states"] == r["hanging_states_with_both_outcomes_as_described"] else "violated")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jar", default=os.environ.get("TLA2TOOLS", os.path.expanduser("~/tla/tla2tools.jar")))
    ap.add_argument("--scopes", default="A,C")
    ap.add_argument("--skip-xcheck", action="store_true")
    ap.add_argument("--budget-min", type=float, default=45)
    ap.add_argument("--runs", default="", help="regex; only TLC runs whose name matches")
    ap.add_argument("--rebuild-from-logs", action="store_true",
                    help="regrade from the kept results/tlc/*.log files without running TLC")
    a = ap.parse_args()
    budget = a.budget_min * 60
    scopes = a.scopes.split(",")
    os.makedirs(RES, exist_ok=True)
    plan = json.load(open(os.path.join(SPEC, "cfg", "plan.json")))
    fh = open(os.path.join(HERE, "run_log.txt"), "a")
    jv = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr.splitlines()
    log("start; python " + platform.python_version() + "; java " +
        next((l for l in jv if "version" in l), "?") + "; jar " + a.jar, fh)
    tlc = {}
    old = {}
    rp = os.path.join(RES, "results.json")
    if os.path.exists(rp):
        old = json.load(open(rp))
    tlc.update(old.get("tlc", {}))
    if a.rebuild_from_logs:
        for run in plan:
            lp = os.path.join(RES, "tlc", run + ".log")
            if os.path.exists(lp):
                r = parse_tlc(open(lp).read())
                r["rebuilt_from_log"] = True
                tlc[run] = r
        log("rebuilt TLC verdicts from %d kept logs" % sum(1 for r in plan if r in tlc), fh)
    for run, info in plan.items():
        if a.rebuild_from_logs:
            break
        if info["scope"] in scopes and re.search(a.runs, run):
            tlc[run] = run_tlc(a.jar, run, info, budget, fh)
    xc = dict(old.get("xcheck_summary", {}))
    xfull = {}
    if not a.skip_xcheck:
        for sc in scopes:
            consts = next(i for i in plan.values() if i["scope"] == sc)
            for system in SYSTEM_ARGS:
                if not any(re.search(a.runs, r) and i["scope"] == sc and i["system"] == system
                           for r, i in plan.items()):
                    continue
                d = run_xcheck(sc, system, consts, budget, fh)
                if d is not None:
                    xfull[f"{sc}_{system}"] = d
    for key in list(xc):
        pass
    for sc_sys in [f"{sc}_{s}" for sc in ("A", "A2", "B", "C") for s in SYSTEM_ARGS]:
        pth = os.path.join(RES, "xcheck", sc_sys + ".json")
        if sc_sys not in xfull and os.path.exists(pth):
            xfull[sc_sys] = json.load(open(pth))
    # ---- agreement table -------------------------------------------------
    agree = []
    for run, info in plan.items():
        if run not in tlc:
            continue
        t = tlc[run]
        x = xfull.get(f"{info['scope']}_{info['system']}")
        props = info["invariants"] + info["properties"]
        pv = {p: py_verdict(x, p) for p in props}
        if t["verdict"] == "holds":
            py_all = all(v == "holds" for v in pv.values()) if x else None
        elif t["verdict"] == "violated" and x is not None:
            py_all = t.get("violated") in pv and pv[t["violated"]] == "violated"
        else:
            py_all = None
        row = {"run": run, "expected": info["expected"], "tlc": t["verdict"], "tlc_violated": t.get("violated"),
               "python": pv, "verdicts_agree": py_all,
               "tlc_distinct": t.get("distinct"), "tlc_depth": t.get("depth"),
               "tlc_trace_states": t.get("trace_states")}
        if x is not None:
            row["python_distinct"] = x["distinct_states"]
            row["python_levels"] = x["bfs_levels"]
            if t["verdict"] == "holds":
                row["state_count_agrees"] = t.get("distinct") == x["distinct_states"]
                row["depth_agrees"] = t.get("depth") == x["bfs_levels"]
            if t["verdict"] == "violated" and t.get("violated") in x["invariants"]:
                row["python_trace_states"] = x["invariants"][t["violated"]].get("trace_states")
                row["trace_length_agrees"] = row["python_trace_states"] == t.get("trace_states")
        row["meets_expectation"] = (t["verdict"] == info["expected"]) if info["expected"] in ("holds", "hold", "violated") else None
        if info["expected"] == "hold":
            row["meets_expectation"] = t["verdict"] == "holds"
        agree.append(row)
    # ---- grading -----------------------------------------------------------
    def rowof(r):
        return next((x for x in agree if x["run"] == r), None)
    grades = {}
    for sc in [s for s in ("A", "A2", "B") if any(r["run"].startswith(s + "_") for r in agree)]:
        g = {}
        pre = rowof(f"{sc}_PreHotfix_all")
        xh = xfull.get(f"{sc}_Hotfix")
        for claim, prop, want_status in (("F5.2", "CR2s", "Revealing"), ("F5.3", "S3s", "Revealing"),
                                         ("F5.4", "S5s", "Accepted")):
            h = rowof(f"{sc}_Hotfix_{prop}")
            ok_pre = pre is not None and pre["tlc"] == "holds"
            ok_tlc = (h is not None and h["tlc"] == "violated" and h["tlc_violated"] == prop
                      and tlc[f"{sc}_Hotfix_{prop}"].get("trace_last_status") == want_status
                      and tlc[f"{sc}_Hotfix_{prop}"].get("trace_actions", [""])[-1] == "SweepHang")
            last = None
            if xh is not None and xh["invariants"][prop]["verdict"] == "violated":
                last = xh["invariants"][prop]["trace"][-1]
            shape = last is not None and last["status"] == want_status and last["round_kind"] == "appeal" \
                and set(last["commits"]) != set(last["committee"]) and last["leader"] == 0
            if prop == "S5s" and last is not None:
                shape = shape and last["result"] == "MajorityAgree" and \
                    sum(1 for v in last["ballots"].values() if v == "agree") < len(last["committee"]) // 2 + 1
            if xh is None:   # TLC-only scope: judge the TLC trace alone
                shape = None
            g[claim] = {"reproduced": bool(ok_pre and ok_tlc and (shape is None or shape)),
                        "cross_checked": xh is not None, "prehotfix_holds": ok_pre,
                        "tlc_counterexample_via_sweep": ok_tlc, "final_state_shape_as_paper": shape,
                        "final_state": last}
        xr = xfull.get(f"{sc}_Race")
        w = rowof(f"{sc}_Race_witness")
        r_ok = (w is not None and w["tlc"] == "holds"
                and all(rowof(f"{sc}_Race_{n}") and rowof(f"{sc}_Race_{n}")["tlc"] == "violated"
                        for n in ("NoHanging", "NoSweep", "NoInline"))
                and (xr is None or (xr["race"]["hanging_states"] > 0 and
                     xr["race"]["hanging_states"] == xr["race"]["hanging_states_with_both_outcomes_as_described"])))
        g["F5.1"] = {"reproduced": bool(r_ok), "cross_checked": xr is not None,
                     "race": xr["race"] if xr else None}
        for claim, prop in (("F5.2", "CR2p"), ("F5.4", "S5p")):
            rr = rowof(f"{sc}_Hotfix_{prop}")
            g[claim]["partial_commit_counterexample"] = bool(rr and rr["tlc"] == "violated")
            if xh is not None and xh["invariants"].get(prop, {}).get("verdict") == "violated":
                g[claim]["partial_commit_final_state"] = xh["invariants"][prop]["trace"][-1]
        rep = rowof(f"{sc}_Repaired_all")
        g["REPAIR"] = {"reproduced": bool(rep and rep["tlc"] == "holds" and rep["verdicts_agree"] is not False),
                       "cross_checked": bool(rep and rep["verdicts_agree"])}
        s6old = rowof(f"{sc}_Repaired_S6old")
        g["S6"] = {"holds_in_scope": bool(rep and rep["tlc"] == "holds" and pre and pre["tlc"] == "holds"),
                   "identity_reuse_witness_reachable": bool(s6old and s6old["tlc"] == "violated"),
                   "witness_trace": (xr["invariants"]["S6old"]["trace"] if xr and
                                     xr["invariants"]["S6old"]["verdict"] == "violated" else None)}
        g["agreement_score"] = f"{sum(g[c]['reproduced'] for c in ('F5.1', 'F5.2', 'F5.3', 'F5.4'))}/4"
        grades[sc] = g
    live = {r["run"]: r["tlc"] for r in agree if r["run"].startswith("C_")}
    out = {"tlc": tlc, "agreement": agree, "grades": grades, "liveness_scope_C_tlc": live,
           "xcheck_summary": {k: {"distinct_states": v["distinct_states"], "bfs_levels": v["bfs_levels"],
                                  "edges": v["edges"], "liveness": v["liveness"],
                                  "action_properties": v["action_properties"],
                                  "invariants": {p: q["verdict"] for p, q in v["invariants"].items()},
                                  "race": ({kk: vv for kk, vv in v["race"].items() if kk != "example"}
                                           if "race" in v else None),
                                  "seconds": v["seconds"]} for k, v in xfull.items()}}
    json.dump(out, open(rp, "w"), indent=1, default=list)
    bad = [r["run"] for r in agree if r.get("verdicts_agree") is False or r.get("state_count_agrees") is False
           or r.get("depth_agrees") is False or r.get("trace_length_agrees") is False]
    log("done; cross-check disagreements: " + (", ".join(bad) if bad else "none"), fh)
    for sc, g in grades.items():
        log(f"scope {sc}: agreement {g['agreement_score']}; REPAIR {g['REPAIR']['reproduced']}; "
            f"S6 holds {g['S6']['holds_in_scope']} (reuse witness {g['S6']['identity_reuse_witness_reachable']})", fh)


if __name__ == "__main__":
    main()
