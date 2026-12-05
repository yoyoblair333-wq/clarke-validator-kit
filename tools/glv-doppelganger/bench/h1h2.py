#!/usr/bin/env python3
"""Judge H1 and H2 (PREREG.md section 3) on 30 seeded synthetic histories.

  python3 bench/h1h2.py            # run, print the summary
  python3 bench/h1h2.py --write    # also write results/h1h2.json
  python3 bench/h1h2.py --check    # run and compare with results/h1h2.json (exit 1 on any difference)

Each history is served by the fake JSON-RPC chain in sim/ on 127.0.0.1 with a
virtual clock, and the tool runs with its default settings (window from the
chain, 10 s polls). No real chain is contacted.
"""
import argparse
import concurrent.futures
import contextlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "sim"))

import glv_doppelganger as gd  # noqa: E402
import synth  # noqa: E402
from fakechain import FakeHost, Server  # noqa: E402

RESULTS = os.path.join(HERE, "results", "h1h2.json")


def one(seed, splice):
    ch, meta = synth.make(seed, splice)
    srv = Server(ch)
    try:
        host = FakeHost(ch, journal="\n".join(meta["sent"]))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = gd.main(["--json", "--rpc", srv.url, "--validator", synth.VALIDATOR,
                          "--operator", synth.OPERATOR, "--config", "/nonexistent", "--no-alert"], host)
        rep = json.loads(buf.getvalue())
    finally:
        srv.close()
    row = {"seed": seed, "splice": splice, "answer": rep["answer"], "reason": rep["reason"], "exit": rc,
           "window_s": rep["window"]["seconds"], "G_s": rep["window"]["longest_gap_s"],
           "true_longest_gap_s": meta["true_longest_gap_s"], "own_duties_7d": rep["window"]["history_duties"],
           "duties_covered": rep["observed"]["duties_covered"], "polls": rep["observed"]["polls"],
           "rpc_calls": rep["rpc_calls"], "signals": sorted({s for e in rep["evidence"] for s in e["signals"]})}
    if splice:
        row["splice_start_after_check_s"] = round(meta["splice_start"] - meta["t_check"], 1)
        row["first_foreign_time"] = meta["first_foreign_time"]
        row["detected_at"] = rep.get("detected_at")
        row["latency_s"] = (rep["detected_at"] - meta["first_foreign_time"]) if rep.get("detected_at") else None
        row["within_one_duty_interval"] = row["latency_s"] is not None and row["latency_s"] <= row["G_s"]
    return row


def run_all(workers):
    jobs = [(s, None) for s in range(1, 31)] + [(s, synth.kind_for(s)) for s in range(1, 31)]
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(one, *zip(*jobs)))
    clean = [r for r in rows if r["splice"] is None]
    spliced = [r for r in rows if r["splice"]]
    h1 = sum(r["answer"] == "START" for r in clean)
    h2 = sum(r["answer"] == "REFUSE" for r in spliced)
    h2t = sum(r["answer"] == "REFUSE" and r["within_one_duty_interval"] for r in spliced)
    lat = sorted(r["latency_s"] for r in spliced if r["latency_s"] is not None)
    summary = {
        "H1": {"start": h1, "of": len(clean), "supported": h1 == len(clean),
               "answers": {a: sum(r["answer"] == a for r in clean) for a in ("START", "WAIT", "REFUSE")}},
        "H2": {"refuse": h2, "refuse_within_one_duty_interval": h2t, "of": len(spliced),
               "supported": h2t == len(spliced),
               "latency_s": {"min": lat[0], "median": lat[len(lat) // 2], "max": lat[-1]} if lat else None,
               "by_kind": {k: sum(r["answer"] == "REFUSE" for r in spliced if r["splice"] == k)
                           for k in ("votes", "leader", "event_only")}},
    }
    return {"prereg": "PREREG.md section 3", "poll_s": 10, "summary": summary, "rows": rows}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    a = p.parse_args(argv)
    res = run_all(a.workers)
    print(json.dumps(res["summary"], indent=2))
    if a.write:
        os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
        with open(RESULTS, "w") as fh:
            json.dump(res, fh, indent=1, sort_keys=True)
            fh.write("\n")
    if a.check:
        want = json.load(open(RESULTS))
        same = json.dumps(want, sort_keys=True) == json.dumps(res, sort_keys=True)
        print("matches results/h1h2.json" if same else "DIFFERS from results/h1h2.json")
        return 0 if same else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
