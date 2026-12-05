#!/usr/bin/env python3
"""Independent verifier for glweather. Imports nothing from glweather/: its own loaders (pandas), its own
Mantel-Haenszel (statsmodels StratifiedTable), its own CUSUM / scan and permutation code (NumPy, different seed
and twice the replicates), its own reader of the raw studionet receipts, and its own incident overlap check.
Every number is compared with data/summary.json; output data/verify_report.json, one PASS/FAIL per check.

    python verify.py
"""
import glob
import gzip
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from statsmodels.stats.contingency_tables import StratifiedTable

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
ATLAS = os.path.join(KIT, "research", "receipts-atlas", "data")
DATA = os.path.join(HERE, "data")
S = json.load(open(os.path.join(DATA, "summary.json")))
checks = []


def check(name, got, want, tol=0.0):
    if isinstance(want, (float, int)) and isinstance(got, (float, int)) and not isinstance(want, bool):
        ok = abs(float(got) - float(want)) <= tol + 1e-12
    else:
        ok = got == want
    checks.append({"check": name, "recomputed": got, "reported": want, "result": "PASS" if ok else "FAIL"})


def seats():
    sx = pd.read_csv(os.path.join(ATLAS, "atlas_seats.csv.gz"), dtype=str, keep_default_na=False)
    rd = pd.read_csv(os.path.join(ATLAS, "atlas_rounds.csv.gz"), dtype=str, keep_default_na=False)
    tx = pd.read_csv(os.path.join(ATLAS, "atlas_tx.csv.gz"), dtype=str, keep_default_na=False)
    v = sx[(sx.role == "validator") & (sx.vote != "") & (sx.address != "")].copy()
    v["rid"] = v.hash + ":" + v.round_idx.where(v.round_idx != "", "-1")
    rt = rd.set_index(rd.hash + ":" + rd.round_idx.where(rd.round_idx != "", "-1")).pending_ts
    ct = tx.set_index("hash").created_ts
    t = pd.to_numeric(v.rid.map(rt), errors="coerce")
    v["t"] = t.fillna(pd.to_numeric(v.hash.map(ct), errors="coerce"))
    v["address"] = v.address.str.lower()
    return v


def mh(df, exposed, event):
    tabs = []
    for _, g in df.groupby("rid"):
        e, y = exposed(g), event(g)
        t = np.array([[np.sum(e & y), np.sum(e & ~y)], [np.sum(~e & y), np.sum(~e & ~y)]], dtype=float)
        if t.sum() >= 2 and t[0].sum() > 0 and t[1].sum() > 0:
            tabs.append(t)
    st = StratifiedTable(tabs)
    a = np.array(tabs)
    return st.oddsratio_pooled, [int(a[:, 0, 0].sum()), int(a[:, 0].sum())], [int(a[:, 1, 0].sum()), int(a[:, 1].sum())]


def detector(O, E, h_c, h_s, maxw=8):
    """Second implementation of the registered detector (vectorised scan, explicit CUSUM)."""
    s, cus = 0.0, np.zeros(len(O))
    for i in range(len(O)):
        s = max(0.0, s + O[i] * math.log(2) - E[i])
        cus[i] = s
    flag = cus >= h_c
    N = O.sum()
    for w in range(1, maxw + 1):
        if w > len(O):
            break
        o = np.convolve(O, np.ones(w), "valid")
        e = np.convolve(E, np.ones(w), "valid")
        with np.errstate(divide="ignore", invalid="ignore"):
            llr = np.where((o > e) & (e > 0), o * np.log(o / e) + np.where(N - o > 0, (N - o) * np.log((N - o) / (N - e)), 0), 0)
        for a in np.flatnonzero(llr >= h_s):
            flag[a:a + w] = True
    return flag & (E > 0)


def main():
    v = seats()
    # ---------------------------------------------------------------- C3 with statsmodels
    gw = v[v.provider != ""]
    orr, ex, un = mh(gw, lambda g: (g.provider == "llm-router").values, lambda g: (g.vote == "idle").values)
    c3 = S["C3"]["router_cancelled"]["glweather"]
    check("C3 router OR (statsmodels, 4 s.f.)", round(orr, 4), round(c3["or"], 4))
    check("C3 router OR equals atlas 2.08 (2 d.p.)", round(orr, 2), 2.08)
    check("C3 router margins", [ex, un], [c3["exposed"], c3["unexposed"]])
    fam = v[v.family != ""]
    orr, ex, un = mh(fam, lambda g: (g.family == "claude-sonnet-5.5").values, lambda g: (g.vote == "timeout").values)
    c3 = S["C3"]["claude_sonnet_timeouts"]["glweather"]
    check("C3 claude-sonnet OR (statsmodels, 4 s.f.)", round(orr, 4), round(c3["or"], 4))
    check("C3 claude-sonnet OR equals atlas 13.2 (1 d.p.)", round(orr, 1), 13.2)
    check("C3 claude-sonnet margins", [ex, un], [c3["exposed"], c3["unexposed"]])

    # ---------------------------------------------------------------- cluster rounds and the detector
    to = v[v.vote == "timeout"].groupby("rid").size()
    clusters = sorted(to[to >= 2].index)
    check("cluster rounds (>= 2 timeouts)", len(clusters), S["C1"]["cluster_rounds"])
    t0 = (v.t.min() // 3600) * 3600
    nb = int((v.t.max() - t0) // 900) + 1
    v["bin"] = ((v.t - t0) // 900).astype(int)
    v["y"] = (v.vote == "timeout").astype(int)
    rate = v.groupby("address").y.mean()
    E = np.bincount(v.bin, weights=v.address.map(rate).values, minlength=nb)
    O = np.bincount(v.bin, weights=v.y.values, minlength=nb).astype(float)
    cal = S["C1"]["calibration"]
    flag = detector(O, E, cal["h_cusum"], cal["h_scan"])
    rbin = v.groupby("rid").bin.first()
    det = sum(1 for r in clusters if flag[rbin[r]])
    check("C1 cluster rounds detected", det, S["C1"]["detected"])
    check("C1 flagged bins", int(flag.sum()), S["C1"]["flagged_bins"])
    check("C1 pre-registered pass (>= 80% and FAR <= 5%)", bool(det / len(clusters) >= 0.8 and S["C1"]["false_alarm"]["false_alarm_share"] <= 0.05), S["C1"]["pass"])

    # independent false-alarm run: 1,000 fresh permutations, another seed, own shuffle code
    rng = np.random.default_rng(777)
    groups = [np.flatnonzero(v.address.values == a) for a in sorted(v.address.unique())]
    y0 = v.y.values
    alarms = 0
    for _ in range(1000):
        y = y0.copy()
        for g in groups:
            y[g] = y0[g][rng.permutation(len(g))]
        Op = np.bincount(v.bin, weights=y, minlength=nb).astype(float)
        alarms += bool(detector(Op, E, cal["h_cusum"], cal["h_scan"]).any())
    far = alarms / 1000
    checks.append({"check": "C1 false-alarm share, independent 1,000 permutations (seed 777) <= 0.05", "recomputed": far,
                   "reported": S["C1"]["false_alarm"]["false_alarm_share"], "result": "PASS" if far <= 0.05 else "FAIL"})

    # ---------------------------------------------------------------- C2: incidents within 15 min of each episode
    fx = json.load(open(os.path.join(DATA, "status", "fetches.json")))
    inc = []
    for f in fx["fetches"]:
        for i in f.get("incidents_in_window_asked", []) if f["ok"] else []:
            st = i.get("impact_start") or i.get("started_at") or i.get("created_at") or i.get("pubDate")
            en = i.get("impact_end") or i.get("resolved_at") or i.get("pubDate")
            inc.append((pd.Timestamp(st).timestamp(), pd.Timestamp(en).timestamp(), f["provider"]))
    runs, cur = [], None
    for b, fl in enumerate(flag):
        if fl and cur is None:
            cur = b
        if not fl and cur is not None:
            runs.append((cur, b - 1)); cur = None
    if cur is not None:
        runs.append((cur, nb - 1))
    hit = sum(1 for a, b in runs if any(t0 + a * 900 <= e + 900 and t0 + (b + 1) * 900 >= s - 900 for s, e, _ in inc))
    check("C2 detected clusters", len(runs), S["C2"]["detected_clusters"])
    check("C2 clusters within 15 min of a published incident", hit, S["C2"]["within_15min_any_provider"])
    check("C2 share < 25% (GenLayer-side attribution rule)", bool(runs and hit / len(runs) < 0.25), S["C2"]["share_lt_25pct"])

    # ---------------------------------------------------------------- controls
    unf = ~flag
    check("quiet baseline O/E in unflagged bins", round(float(O[unf].sum() / E[unf].sum()), 3), S["controls"]["quiet_unflagged_bins"]["ratio"], 0.001)

    # ---------------------------------------------------------------- raw studionet receipts re-read, own parser
    raw = []
    for p in sorted(glob.glob(os.path.join(DATA, "studionet", "raw-*.jsonl.gz"))):
        with gzip.open(p, "rt") as f:
            raw += [json.loads(l) for l in f if l.strip()]
    rows = []
    for t in raw:
        for i, r in enumerate((t.get("consensus_history") or {}).get("consensus_results") or []):
            for s in r.get("validator_results") or []:
                a = ((s.get("node_config") or {}).get("address") or "").lower()
                if a:
                    rows.append((f"{t['hash']}:{i}", a, (s.get("vote") or "").lower()))
    fresh = pd.DataFrame(rows, columns=["rid", "address", "vote_fresh"])
    m = v.merge(fresh, on=["rid", "address"])
    checks.append({"check": "raw studionet receipts re-read: seats matched to the atlas", "recomputed": int(len(m)), "reported": None,
                   "result": "PASS" if len(m) > 1000 else "FAIL"})
    agree = int((m.vote == m.vote_fresh).sum())
    check("raw re-read: votes identical to the atlas on every matched seat", agree, int(len(m)))

    # ---------------------------------------------------------------- leak scan
    leak = json.load(open(os.path.join(DATA, "leak_scan.json"))) if os.path.exists(os.path.join(DATA, "leak_scan.json")) else None
    check("leak scan clean", bool(leak and leak.get("clean")), True)

    out = {"checks": checks, "pass": sum(c["result"] == "PASS" for c in checks), "total": len(checks)}
    json.dump(out, open(os.path.join(DATA, "verify_report.json"), "w"), indent=1, default=str)
    for c in checks:
        print("%-4s %s: %s (reported %s)" % (c["result"], c["check"], c["recomputed"], c["reported"]))
    print("%d of %d PASS" % (out["pass"], out["total"]))
    return 0 if out["pass"] == out["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
