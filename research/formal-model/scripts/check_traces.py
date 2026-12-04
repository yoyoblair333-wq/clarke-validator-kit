"""Replay every observed sequence in data/conformance/traces.json through the TLA+ model.

For each sequence and each model variant, writes a tiny module that fixes the trace and runs
TLC on TraceCheck.tla. TLC reporting that TraceNotDone is violated means some behaviour of the
model produces the whole sequence (ACCEPTED). TLC finishing without error means none does
(REJECTED). Results go to results/conformance.json.

Usage: python3 check_traces.py [--jar PATH] [--only ID ...]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SPEC = os.path.join(ROOT, "spec")
TRACES = os.path.join(ROOT, "data", "conformance", "traces.json")
OUT = os.path.join(ROOT, "results", "conformance.json")

# Model variants. "docs" is the reading of the documentation used everywhere else; each other
# variant changes exactly one assumption, to show which one a rejected sequence needs.
DOCS = {"LTAppealAddsFresh": False, "NoMajorityOverturns": True,
        "LeaderAppealFreshWindow": True, "ExcludeActivatorAlways": False,
        "RecomputeViaPending": False}
VARIANTS = {
    "docs": {},
    "recompute-via-pending": {"RecomputeViaPending": True},
    "leader-appeal-keeps-window": {"LeaderAppealFreshWindow": False},
    "lt-appeal-adds-fresh": {"LTAppealAddsFresh": True},
}


def tla_bool(b):
    return "TRUE" if b else "FALSE"


def write_case(workdir, trace, flags):
    seq = ", ".join('"%s"' % x for x in trace["sequence"])
    open(os.path.join(workdir, "TC.tla"), "w").write(
        "---- MODULE TC ----\nEXTENDS TraceCheck\nTK == <<%s>>\n====\n" % seq)
    window = trace.get("window_ticks") or 1
    consts = {
        "Validators": "{%s}" % ", ".join(str(i) for i in range(1, 13)),
        "N0": 5, "Rotations": trace.get("rotations") if trace.get("rotations") is not None else 3,
        "Window": window, "BanThreshold": 3, "MaxOutsideStrikes": 0,
        "TrackStrikes": "FALSE", "MaxReplacements": 0,
        "AppealLabels": tla_bool(trace.get("appeal_labels", False)),
        "Timed": tla_bool(trace.get("timed", False)),
    }
    f = dict(DOCS)
    f.update(flags)
    for k, v in f.items():
        consts[k] = tla_bool(v)
    lines = ["CONSTANTS"] + ["    %s = %s" % (k, v) for k, v in consts.items()]
    lines += ["    T <- TK", "INIT TInit", "NEXT TNext", "INVARIANT TraceNotDone",
              "CHECK_DEADLOCK FALSE"]
    open(os.path.join(workdir, "TC.cfg"), "w").write("\n".join(lines) + "\n")


def run_tlc(jar, workdir, timeout):
    t0 = time.time()
    p = subprocess.run(["java", "-Xmx2g", "-cp", jar, "tlc2.TLC", "-workers", "1",
                        "-config", "TC.cfg", "TC.tla"], cwd=workdir, capture_output=True,
                       text=True, timeout=timeout)
    out = p.stdout + p.stderr
    states = re.findall(r"([\d,]+) distinct states found", out)
    res = {"seconds": round(time.time() - t0, 1),
           "distinct_states": int(states[-1].replace(",", "")) if states else None}
    if "Invariant TraceNotDone is violated" in out:
        res["verdict"] = "accepted"
        res["witness_steps"] = len(re.findall(r"^State \d+:", out, re.M))
    elif "No error has been found" in out:
        res["verdict"] = "rejected"
    else:
        res["verdict"] = "error"
        res["tail"] = out[-1500:]
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jar", default=os.environ.get("TLA2TOOLS", os.path.expanduser("~/tla/tla2tools.jar")))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    traces = json.load(open(TRACES))["traces"]
    results = []
    for t in traces:
        if a.only and t["id"] not in a.only:
            continue
        row = {k: t.get(k) for k in ("id", "group", "source", "count", "sequence", "rotations", "note",
                                     "evidence", "examples")}
        row["variants"] = {}
        for name, flags in VARIANTS.items():
            if name != "docs" and row["variants"]["docs"]["verdict"] == "accepted":
                break  # only diagnose sequences the docs model rejects
            work = tempfile.mkdtemp(prefix="tc_")
            for f in ("OptimisticDemocracy.tla", "TraceCheck.tla"):
                shutil.copy(os.path.join(SPEC, f), work)
            write_case(work, t, flags)
            row["variants"][name] = run_tlc(a.jar, work, a.timeout)
            shutil.rmtree(work, ignore_errors=True)
            print(t["id"], name, row["variants"][name]["verdict"],
                  row["variants"][name].get("distinct_states"), flush=True)
        results.append(row)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if a.only and os.path.exists(OUT):
        old = {r["id"]: r for r in json.load(open(OUT))["results"]}
        old.update({r["id"]: r for r in results})
        results = list(old.values())
    json.dump({"results": results}, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
