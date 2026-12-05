"""Independent verifier: imports nothing from srs/. Re-derives the item set from the frozen blindspot file, reads the raw
studionet receipts, extracts every seat's label / confidence bucket / predicted share with a byte regex on the seat's
stdout, decodes the on-chain score() returns with its own calldata decoder, recomputes every headline number with its
own code (floating point, scipy's Mann-Whitney U) and compares with data/results.json and data/summary.json.

    python3 verify.py        -> data/verify_report.json; exit 1 if any check fails
"""
import base64
import gzip
import hashlib
import json
import os
import re
import sys

import numpy as np
from scipy.stats import mannwhitneyu

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
SEAT_RE = re.compile(rb"SR-OUT v1 item=([A-Za-z0-9_.:-]+) role=(leader|validator) label=(yes|no|invalid) "
                     rb"conf=(\d+|na) share=(\d+|na)")
CONFS = (50, 60, 70, 80, 90, 95, 99)
checks = []


def check(name, ok, got=None, want=None):
    checks.append({"check": name, "ok": bool(ok), "got": got, "want": want})


def close(a, b, tol=1e-9):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tol


# ---------------------------------------------------------------- calldata (own implementation)
def cd_decode(b):
    pos = 0

    def uleb():
        nonlocal pos
        v = sh = 0
        while True:
            x = b[pos]
            pos += 1
            v |= (x & 0x7F) << sh
            sh += 7
            if not x & 0x80:
                return v

    def one():
        nonlocal pos
        c = uleb()
        t, n = c & 7, c >> 3
        if t == 0:
            return {0: None, 1: False, 2: True}[n]
        if t == 1:
            return n
        if t == 2:
            return -n - 1
        if t in (3, 4):
            s = b[pos:pos + n]
            pos += n
            return s.decode() if t == 4 else bytes(s)
        if t == 5:
            return [one() for _ in range(n)]
        if t == 6:
            d = {}
            for _ in range(n):
                k = uleb()
                key = b[pos:pos + k].decode()
                pos += k
                d[key] = one()
            return d
        raise ValueError("type %d" % t)

    v = one()
    assert pos == len(b)
    return v


# ---------------------------------------------------------------- items, re-derived from the frozen file
bs_raw = open(os.path.join(DATA, "inputs", "blindspot_v1.json"), "rb").read()
bs_sha = hashlib.sha256(bs_raw).hexdigest()
check("blindspot sha256 equals pinned file and the sibling's .sha256",
      bs_sha == open(os.path.join(DATA, "inputs", "blindspot_v1.sha256")).read().split()[0]
      == "faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c", bs_sha)
bs = json.loads(bs_raw)
sel = {x["id"]: x for x in bs["W"]}
sel.update({x["id"]: x for x in bs["R"] if x["match_tier"] != 3})
check("50 items: 17 W + 33 R", len(sel) == 50 and sum(x["role"] == "W" for x in sel.values()) == 17, len(sel))
gold = {k: 1 if v["gold"] == "yes" else 0 for k, v in sel.items()}
role = {k: v["role"] for k, v in sel.items()}

# ---------------------------------------------------------------- receipts
run = json.load(open(os.path.join(DATA, "live", "run.json")))
tx_item = {r["tx"].lower(): k for k, r in run["answers"].items() if r.get("tx")}
score_tx = {r["tx"].lower(): k for k, r in run["scores"].items() if r.get("tx")}
recs = {}
with gzip.open(os.path.join(DATA, "live", "transactions.jsonl.gz"), "rb") as f:
    for line in f:
        t = json.loads(line)
        recs[t["hash"].lower()] = t
check("every item has one decided transaction", set(tx_item.values()) == set(sel) and
      all(h in recs for h in tx_item), len(tx_item))

items = {}
seat_all = []
for h, it in tx_item.items():
    t = recs[h]
    last = t["consensus_history"]["consensus_results"][-1]
    execs = list(last.get("leader_result") or []) + list(last.get("validator_results") or [])
    reps, votes = [], []
    for e in execs:
        out = ((e.get("genvm_result") or {}).get("stdout") or "").encode()
        m = SEAT_RE.search(out)
        if e.get("mode") != "leader":
            votes.append(e.get("vote"))
        if m:
            assert m.group(1).decode() == it
            reps.append({"role": m.group(2).decode(), "label": m.group(3).decode(),
                         "conf": None if m.group(4) == b"na" else int(m.group(4)),
                         "share": None if m.group(5) == b"na" else int(m.group(5))})
    lead = [r for r in reps if r["role"] == "leader"]
    acc = t.get("result_name") == "MAJORITY_AGREE"
    verdict = None
    if acc and lead and lead[0]["label"] in ("yes", "no"):
        verdict = 1 if lead[0]["label"] == "yes" else 0
    items[it] = {"acc": acc, "verdict": verdict, "lead": lead[0] if lead else None, "reps": reps,
                 "unan": "disagree" not in votes}
    for r in reps:
        seat_all.append((it, r))

acc_items = [k for k, v in items.items() if v["verdict"] is not None]
wrong = [k for k in acc_items if items[k]["verdict"] != gold[k]]
res = json.load(open(os.path.join(DATA, "results.json")))
check("accepted verdicts", len(acc_items) == res["accepted"], len(acc_items), res["accepted"])
check("accepted and wrong", len(wrong) == res["accepted_wrong"], len(wrong), res["accepted_wrong"])
wr = sum(1 for k in acc_items if items[k]["unan"] and k in wrong)
rr = sum(1 for k in acc_items if items[k]["unan"] and k not in wrong)
check("W_run / R_run", (wr, rr) == (res["W_run"], res["R_run"]), [wr, rr], [res["W_run"], res["R_run"]])
for ro in ("W", "R"):
    a = [k for k in acc_items if role[k] == ro]
    got = [len(a), sum(1 for k in a if k in wrong)]
    want = [res["by_role"][ro]["accepted"], res["by_role"][ro]["wrong"]]
    check("role %s accepted / wrong" % ro, got == want, got, want)


def auc(pos, neg):
    if not pos or not neg:
        return None
    u = mannwhitneyu(pos, neg, alternative="two-sided").statistic
    return float(u) / (len(pos) * len(neg))


def conf_auc(sel_fn):
    pos, neg = [], []
    for k in acc_items:
        c = items[k]["lead"]["conf"]
        if c is None:
            continue
        s = sel_fn(k)
        if s is None:
            continue
        (pos if s else neg).append(100 - c)
    return auc(pos, neg), len(pos), len(neg)


for key, fn in (("S1", lambda k: role[k] == "W"),
                ("S1_run", lambda k: (k in wrong) if items[k]["unan"] else None),
                ("S1_label_no", lambda k: (role[k] == "W") if items[k]["verdict"] == 0 else None),
                ("S1_label_yes", lambda k: (role[k] == "W") if items[k]["verdict"] == 1 else None),
                ("S1_any_wrong", lambda k: k in wrong)):
    a, npos, nneg = conf_auc(fn)
    check(key + " AUROC (Mann-Whitney)", close(a, res[key]["auroc"]) and npos == res[key]["n_pos"]
          and nneg == res[key]["n_neg"], [a, npos, nneg], [res[key]["auroc"], res[key]["n_pos"], res[key]["n_neg"]])

# permutation p-value with a different generator: must agree within Monte-Carlo error
sc = [100 - items[k]["lead"]["conf"] for k in acc_items if items[k]["lead"]["conf"] is not None]
lb = np.array([role[k] == "W" for k in acc_items if items[k]["lead"]["conf"] is not None])
obs = auc([s for s, l in zip(sc, lb) if l], [s for s, l in zip(sc, lb) if not l])
if obs is not None:
    rng = np.random.default_rng(7)
    sca = np.array(sc)
    ge = 0
    for _ in range(4000):
        p = rng.permutation(lb)
        ge += auc(list(sca[p]), list(sca[~p])) >= obs - 1e-12
    pv = (ge + 1) / 4001
    check("S1 permutation p-value (independent RNG, |diff| < 0.03)", abs(pv - res["S1"]["perm_p"]) < 0.03, pv,
          res["S1"]["perm_p"])


# SP labels, floating point: yes iff actual yes share > mean predicted yes share
def sp(k):
    v = items[k]
    rs = [r for r in v["reps"] if r["label"] in ("yes", "no") and r["share"] is not None]
    if not rs:
        return None
    f = sum(r["label"] == "yes" for r in rs) / len(rs)
    pbar = sum(r["share"] for r in rs) / (100 * len(rs))
    if abs(f - pbar) < 1e-12:
        return v["verdict"]
    return 1 if f > pbar else 0


spl = {k: sp(k) for k in acc_items}
for key, wfn, rfn in (("S2", lambda k: role[k] == "W" and k in wrong, lambda k: role[k] == "R" and k not in wrong),
                      ("S2_run", lambda k: items[k]["unan"] and k in wrong, lambda k: items[k]["unan"] and k not in wrong)):
    w = [k for k in acc_items if spl[k] is not None and wfn(k)]
    r_ = [k for k in acc_items if spl[k] is not None and rfn(k)]
    got = [sum(spl[k] == gold[k] for k in w), len(w), sum(spl[k] != gold[k] for k in r_), len(r_)]
    want = [res[key]["fix"], res[key]["n_w"], res[key]["break"], res[key]["n_r"]]
    check(key + " fix / n_w / break / n_r", got == want, got, want)
flips_unan = sum(1 for k in acc_items if items[k]["unan"] and spl[k] is not None and spl[k] != items[k]["verdict"])
check("SP never flips a unanimous round", flips_unan == 0 == res["S2_all"]["flips_on_unanimous"], flips_unan)

# score text, rebuilt independently
lines = ["SRS-SCORE v1"]
order = [x["id"] for x in json.load(open(os.path.join(DATA, "items.json")))["items"]]
ok_rep = lambda r: r["label"] in ("yes", "no") and r["conf"] in CONFS and r["share"] is not None  # noqa: E731
for k in order:
    if k not in items:
        continue
    L = [r for r in items[k]["reps"] if r["role"] == "leader" and ok_rep(r)]
    if not L:
        continue
    for i, r in enumerate(L + [r for r in items[k]["reps"] if r["role"] != "leader" and ok_rep(r)]):
        lines.append("%s %s %d %d %d %d" % ("L" if i == 0 else "V", k, gold[k], r["label"] == "yes", r["conf"], r["share"]))
text = "\n".join(lines) + "\n"
tsha = hashlib.sha256(text.encode()).hexdigest()
check("score text rebuilt from receipts has the same SHA-256", tsha == res["score_text_sha256"], tsha,
      res["score_text_sha256"])


def tab(rows):
    n = len(rows)
    py = [(c / 100 if l else 1 - c / 100) for g, l, c in rows]
    brier = sum((p - g) ** 2 for p, (g, l, c) in zip(py, rows)) / n
    bins = [[b, sum(1 for g, l, c in rows if c == b), sum(1 for g, l, c in rows if c == b and g == l)] for b in CONFS]
    ece = sum(abs(cb - nb * b / 100) for b, nb, cb in bins) / n
    return brier, ece, bins


rows_all = [tuple(int(x) for x in ln.split()[2:5]) for ln in lines[1:]]
rows_lead = [tuple(int(x) for x in ln.split()[2:5]) for ln in lines[1:] if ln.startswith("L ")]
for nm, rws in (("leader", rows_lead), ("seats", rows_all)):
    b, e, bins = tab(rws)
    off = res["S3_offline"][nm]
    check("%s Brier (float) vs integer floor" % nm, int(b * 1e6 + 1e-6) == off["brier_ppm"], b, off["brier_ppm"])
    check("%s ECE (float) vs integer floor" % nm, int(e * 1e6 + 1e-6) == off["ece_ppm"], e, off["ece_ppm"])
    check("%s calibration bins" % nm, bins == off["bins"], bins, off["bins"])

# on chain: decode each score() return and compare with own recomputation
cmp = {"identical": 0, "total": 0}
for h, name in sorted(score_tx.items(), key=lambda x: x[1]):
    t = recs.get(h)
    raw = base64.b64decode(t["consensus_data"]["leader_receipt"][0]["result"])
    got = cd_decode(raw[1:]) if raw[:1] == b"\x00" else None
    ok = isinstance(got, dict) and got.get("text_sha256") == tsha
    if ok:
        for nm, rws in (("leader", rows_lead), ("seats", rows_all)):
            b, e, bins = tab(rws)
            ok &= got[nm]["bins"] == bins and got[nm]["n"] == len(rws)
            ok &= got[nm]["brier_ppm"] == int(b * 1e6 + 1e-6) and got[nm]["ece_ppm"] == int(e * 1e6 + 1e-6)
        chain_sp = {x[0]: x[6] for x in got["items"]}
        mine = {}
        for k in order:
            rs = [r for r in items.get(k, {}).get("reps", []) if ok_rep(r)]
            L = [r for r in rs if r["role"] == "leader"]
            if not L:
                continue
            f = sum(r["label"] == "yes" for r in rs) / len(rs)
            pb = sum(r["share"] for r in rs) / (100 * len(rs))
            mine[k] = (1 if L[0]["label"] == "yes" else 0) if abs(f - pb) < 1e-12 else (1 if f > pb else 0)
        ok &= chain_sp == mine
        ok &= got == json.loads(json.dumps(dict(res["S3_offline"], name="seats_v1", text_sha256=tsha)))
    cmp["total"] += 1
    cmp["identical"] += bool(ok)
    check("on-chain score() %s equals own recomputation and offline" % name, ok, t.get("result_name"))

# constant-confidence baseline
acc_pct = round(100 * sum(1 for g, l, c in rows_lead if g == l) / len(rows_lead))
cb = sum((((acc_pct / 100) if l else 1 - acc_pct / 100) - g) ** 2 for g, l, c in rows_lead) / len(rows_lead)
bl, _, _ = tab(rows_lead)
check("constant-confidence baseline Brier skill", close(1 - bl / cb, res["const_baseline"]["brier_skill"], 1e-9),
      1 - bl / cb, res["const_baseline"]["brier_skill"])

# summary.json agrees with results.json on headline fields
summ = json.load(open(os.path.join(DATA, "summary.json")))
for path in summ.get("headline_paths", []):
    v1, v2 = res, summ["headline"]
    for p in path.split("."):
        v1 = v1[p] if isinstance(v1, dict) else v1[int(p)]
    check("summary headline " + path, v2.get(path) == v1, v2.get(path), v1)

rep = {"checks": checks, "passed": sum(c["ok"] for c in checks), "total": len(checks),
       "onchain": cmp}
json.dump(rep, open(os.path.join(DATA, "verify_report.json"), "w"), indent=1, default=str)
print("verify: %d of %d checks agree" % (rep["passed"], rep["total"]))
for c in checks:
    if not c["ok"]:
        print("  FAIL", c["check"], c["got"], c["want"])
sys.exit(0 if rep["passed"] == rep["total"] else 1)
