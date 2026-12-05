"""Independent re-derivation of the headline numbers. Imports nothing from dfin/: own parsers for data/inputs/,
own feature code written from the text of data/prereg.json, scipy's floating-point binomial instead of the exact
integer one, scipy's Mann-Whitney U for AUROC, and its own reading of the raw studionet receipts.
Writes data/verify_report.json; exits 1 if any check disagrees."""
import csv
import glob
import hashlib
import json
import os
import sys
from datetime import datetime

import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.abspath(__file__))
INP = os.path.join(ROOT, "data", "inputs")
SUM = json.load(open(os.path.join(ROOT, "data", "summary.json")))
checks = []


def check(name, mine, theirs, tol=1e-9):
    if isinstance(mine, (list, tuple)):
        ok = len(mine) == len(theirs) and all(abs(a - b) <= tol for a, b in zip(mine, theirs))
    elif mine is None or theirs is None:
        ok = mine is None and theirs is None
    else:
        ok = abs(mine - theirs) <= tol
    checks.append({"check": name, "verifier": mine, "producer": theirs, "agree": bool(ok)})


def ts_iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ---------------------------------------------------------------- rounds, parsed independently
def load_rounds():
    fam, ts = {}, {}
    for r in csv.DictReader(open(os.path.join(INP, "jvs_items_scored.csv"))):
        fam[r["tx"].lower()] = r["item"]
    with open(os.path.join(INP, "jvs_seats.jsonl")) as f:
        for line in f:
            o = json.loads(line)
            fam.setdefault(o["tx"].lower(), o["item"])
    for r in csv.DictReader(open(os.path.join(INP, "jbr_txs.csv"))):
        fam[r["tx"].lower()] = "jbr:" + r["case"]
    for r in csv.DictReader(open(os.path.join(INP, "pmr_results.csv"))):
        fam[r["tx"].lower()] = "pmr:" + r["qid"]
    with open(os.path.join(INP, "mlc_runs.jsonl")) as f:
        for line in f:
            o = json.loads(line)
            if o.get("tx"):
                fam[o["tx"].lower()] = "mlc:" + o["case"]
                if o.get("sent_at"):
                    ts[o["tx"].lower()] = ts_iso(o["sent_at"])
    for r in csv.DictReader(open(os.path.join(INP, "atlas_created_ts.csv"))):
        if r["created_ts"]:
            ts[r["hash"].lower()] = float(r["created_ts"])
    agree, dis = {}, {}
    for r in csv.DictReader(open(os.path.join(INP, "pps_reports.csv"))):
        if r["report"] == "1":
            agree[r["item"]] = agree.get(r["item"], 0) + 1
        else:
            dis[r["item"]] = dis.get(r["item"], 0) + 1
    R = []
    for it in csv.DictReader(open(os.path.join(INP, "pps_items.csv"))):
        tx = it["tx"].lower()
        R.append(dict(id=it["item"], src=it["source"], fam=fam[tx], tx=tx, rnd=int(it["round"]), ts=ts[tx],
                      lab=it["leader_label"].strip().lower(), a=1 + agree.get(it["item"], 0), d=dis.get(it["item"], 0),
                      ab=int(it["abstain"]), err=0 if it["proposal_correct"] == "1" else 1))
    sent = {}
    with open(os.path.join(INP, "odsec_runs.jsonl")) as f:
        for line in f:
            if line.strip():
                o = json.loads(line)
                if o.get("event") == "sent":
                    sent[o["tx"]] = o["job"]
    gold = {}
    with open(os.path.join(INP, "odsec_items_subset.jsonl")) as f:
        for line in f:
            o = json.loads(line)
            gold[o["id"]] = o["gold"]
    for p in sorted(glob.glob(os.path.join(INP, "odsec_tx", "*.json"))):
        t = json.load(open(p))
        item = sent[t["hash"]].split("|")[2]
        for i, rd in enumerate(t.get("rounds") or []):
            led = [(s["address"].lower(), s["result"]["value"]) for s in rd.get("leader") or []
                   if s.get("mode") == "leader" and (s.get("result") or {}).get("value") in ("yes", "no")]
            if not led:
                continue
            la, lv = led[-1]
            ans = {}
            for s in rd.get("validators") or []:
                v = (s.get("result") or {}).get("value")
                if v in ("yes", "no") and s["address"].lower() != la:
                    ans.setdefault(s["address"].lower(), v)
            R.append(dict(id="odsec:%s:%d" % (t["hash"][2:14], i), src="odsec", fam=item, tx=t["hash"].lower(), rnd=i,
                          ts=ts_iso(t["created_at"]), lab=lv, a=1 + sum(v == lv for v in ans.values()),
                          d=sum(v != lv for v in ans.values()), ab=0, err=int(lv != gold[item])))
    return R


def feats(R, ids):
    out = []
    for r in R:
        if r["id"] not in ids or not r["a"] > r["d"]:
            continue
        peers = [q for q in R if q["id"] in ids and q["fam"] == r["fam"] and q["tx"] != r["tx"]]
        k, j = len(peers), sum(q["lab"] != r["lab"] for q in peers)
        v = (r["d"] * 10 ** 6) // (r["a"] + r["d"])
        rr = (j * 10 ** 6) // k if k else 150000
        m1 = min(10 ** 6, 2 * v + rr + 300000 * r["ab"] + 200000 * (r["rnd"] > 0))
        out.append(dict(r, k=k, j=j, m1=m1, b1=min(10 ** 6, 2 * v)))
    return out


def ltt(cal, key, alpha, delta=0.10):
    thr = -1
    for lam in range(0, 10 ** 6 + 1, 50000):
        sel = [x["err"] for x in cal if x[key] <= lam]
        p = stats.binom.cdf(sum(sel), len(sel), alpha) if sel else 1.0
        if p > delta:
            break
        thr = lam
    return thr


def outcome(test, key, thr):
    fin = [x for x in test if thr >= 0 and x[key] <= thr]
    return len(fin) / len(test), (sum(x["err"] for x in fin) / len(fin) if fin else None), len(fin)


R = load_rounds()
acc = [r for r in R if r["a"] > r["d"]]
check("rounds", len(R), SUM["data"]["rounds"])
check("accepted", len(acc), SUM["data"]["accepted"])
check("accepted_wrong", sum(r["err"] for r in acc), SUM["data"]["accepted_wrong"])

srt = sorted(R, key=lambda r: (r["ts"], r["id"]))
t_cal = {r["id"] for r in srt[:len(R) // 2]}
allid = {r["id"] for r in R}
splits = {"S_time": (t_cal, allid - t_cal),
          "S_study": ({r["id"] for r in R if r["src"] in ("jbr", "pmr", "mlc")}, {r["id"] for r in R if r["src"] in ("jvs", "odsec")})}
for name, (c, t) in splits.items():
    cal, test = feats(R, c), feats(R, t)
    for alpha, tag in ((0.05, "a50"), (0.10, "a100")):
        for key in ("m1", "b1"):
            thr = ltt(cal, key, alpha)
            cov, err, nf = outcome(test, key, thr)
            p = SUM[name]["%s_%s" % (key.upper(), tag)]
            check("%s %s %s threshold" % (name, key, tag), thr, p["threshold"])
            check("%s %s %s coverage" % (name, key, tag), cov, p["coverage"])
            check("%s %s %s error_finalized" % (name, key, tag), err, p["error_finalized"])
    un = [x for x in test if x["d"] == 0]
    check("%s unanimity coverage" % name, len(un) / len(test), SUM[name]["B0_unanimity"]["coverage"])
    check("%s unanimity error" % name, sum(x["err"] for x in un) / len(un), SUM[name]["B0_unanimity"]["error_finalized"])
    check("%s finalize-all error" % name, sum(x["err"] for x in test) / len(test), SUM[name]["B2_finalize_all"]["error_finalized"])
    e = np.array([x["err"] for x in test])
    s = np.array([x["m1"] for x in test], float)
    u = stats.mannwhitneyu(s[e == 1], s[e == 0]).statistic
    check("%s AUROC M1" % name, float(u / ((e == 1).sum() * (e == 0).sum())), SUM[name]["auroc_M1"], 1e-9)

# Mondrian under the study split: no calibration rounds for jvs/odsec -> nothing finalized
check("S_study Mondrian finalized", 0, SUM["S_study"]["M1_mondrian_a50"]["finalized"])

# exploratory X1: wrong verdicts that look safe on every signal
allf = feats(R, allid)
safe = [x for x in allf if x["d"] == 0 and x["ab"] == 0 and x["rnd"] == 0 and x["k"] > 0 and x["j"] == 0]
check("X1 wrong and safe-looking", sum(x["err"] for x in safe), SUM["X1"]["wrong_and_safe_looking"])
check("X1 safe-looking", len(safe), SUM["X1"]["safe_looking"])
e = np.array([x["err"] for x in allf])
s = np.array([x["m1"] for x in allf], float)
check("X6 AUROC M1 all accepted", float(stats.mannwhitneyu(s[e == 1], s[e == 0]).statistic / ((e == 1).sum() * (e == 0).sum())),
      SUM["X6"]["M1"], 1e-9)
vs = np.array([x["d"] / (x["a"] + x["d"]) for x in allf])
check("X6 AUROC vote split all accepted", float(stats.mannwhitneyu(vs[e == 1], vs[e == 0]).statistic / ((e == 1).sum() * (e == 0).sum())),
      SUM["X6"]["vote_split"], 1e-9)

# X4 minimum calibration sizes via scipy
for a, tag in ((0.05, "a50"), (0.10, "a100")):
    for z in range(2):
        m = next(m for m in range(1, 1000) if stats.binom.cdf(z, m, a) <= 0.10)
        check("X4 %s errors %d" % (tag, z), m, SUM["X4"][tag]["errors_%d" % z])

# H1b: 500 random family-grouped splits, re-implemented from the prereg text
fams = sorted({r["fam"] for r in R})
rec = {0.05: [], 0.10: []}
for i in range(500):
    cf = {f for f in fams if hashlib.sha256(("dfin-split|%d|%s" % (i, f)).encode()).digest()[0] % 2 == 1}
    c = {r["id"] for r in R if r["fam"] in cf}
    cal, test = feats(R, c), feats(R, allid - c)
    for a in rec:
        cov, err, nf = outcome(test, "m1", ltt(cal, "m1", a))
        rec[a].append((cov, err))
for a, tag in ((0.05, "a50"), (0.10, "a100")):
    covs = [x[0] for x in rec[a]]
    errs = [x[1] for x in rec[a] if x[1] is not None]
    check("H1b %s mean coverage" % tag, float(np.mean(covs)), SUM["H1b"][tag]["mean_coverage"], 1e-9)
    check("H1b %s splits finalizing" % tag, len(errs), SUM["H1b"][tag]["splits_finalizing"])
    check("H1b %s mean error finalized" % tag, float(np.mean(errs)) if errs else None, SUM["H1b"][tag]["mean_error_finalized"], 1e-9)

# H4: recount from raw receipts
lc = os.path.join(ROOT, "data", "live_run.json")
if os.path.exists(lc) and "H4" in SUM:
    run = json.load(open(lc))
    plan = json.load(open(os.path.join(ROOT, "data", "live", "plan.json")))
    exp = {"calibrate_" + c["name"]: c["expected"] for c in plan["calibrations"]}
    exp.update({"decide_" + d["name"]: d["expected"] for d in plan["decisions"]})
    exp["decide_repeat_" + plan["decisions"][3]["name"]] = plan["decisions"][3]["expected"]
    same = total = dsame = dtotal = 0
    for st in run["steps"]:
        if st["name"] not in exp:
            continue
        raw = json.load(open(os.path.join(ROOT, "data", "live", st["tx"] + ".json")))
        got = None
        for l in ((raw.get("consensus_data") or {}).get("leader_receipt") or []):
            pl = ((l or {}).get("result") or {}).get("payload") or {}
            if isinstance(pl, dict) and isinstance(pl.get("readable"), str):
                got = json.loads(pl["readable"])
        e = exp[st["name"]]
        total += 1
        same += int(isinstance(got, dict) and all(got.get(k) == v for k, v in e.items()))
        if "items" in e:
            dtotal += len(e["items"])
            dsame += sum(1 for a, b in zip((got or {}).get("items") or [], e["items"]) if a == b)
    check("H4 outputs identical (raw receipts)", same, SUM["H4"]["identical"])
    check("H4 outputs total", total, SUM["H4"]["total"])
    check("H4 decisions identical", dsame, SUM["H4"]["decisions_identical"])
    check("H4 decisions total", dtotal, SUM["H4"]["decisions_total"])

rep = {"checks": checks, "agree": sum(c["agree"] for c in checks), "total": len(checks)}
json.dump(rep, open(os.path.join(ROOT, "data", "verify_report.json"), "w"), indent=1, default=str)
print("verify: %d of %d checks agree" % (rep["agree"], rep["total"]))
for c in checks:
    if not c["agree"]:
        print("  DISAGREE:", c)
sys.exit(0 if rep["agree"] == rep["total"] else 1)
