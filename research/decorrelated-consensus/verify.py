"""Independent verifier: imports nothing from decor/. Re-reads the raw inputs with its own parser, re-implements
the estimator, the pivotal draw, the sizing (numerical integration instead of exact rationals), the posterior
(scipy beta functions) and the simulations (fresh code, different seeds), and checks every headline number in
data/summary.json. Writes data/verify_report.json. Exit code 1 if any check fails.

    python3 verify.py
"""
import csv
import glob
import hashlib
import json
import math
import os
import sys
from collections import defaultdict
from itertools import combinations

import numpy as np
from scipy import integrate, special, stats

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
I = os.path.join(D, "inputs")
SUM = json.load(open(os.path.join(D, "summary.json")))
RES = json.load(open(os.path.join(D, "results.json")))
checks = []


def check(name, a, b, tol=0.0):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        ok = abs(a - b) <= tol
    else:
        ok = a == b
    checks.append({"check": name, "producer": a, "verifier": b, "tolerance": tol, "agree": bool(ok)})
    print(("OK  " if ok else "FAIL"), name, a, b)


# ------------------------------------------------------------------ 1. seat table from raw inputs
def seats():
    content = {}
    for r in csv.DictReader(open(os.path.join(I, "jvs_items_scored.csv"))):
        content[r["tx"].lower()] = "jvs:" + r["item"]
    for ln in open(os.path.join(I, "jvs_seats.jsonl")):
        r = json.loads(ln)
        content.setdefault(r["tx"].lower(), "jvs:" + r["item"])
    for r in csv.DictReader(open(os.path.join(I, "jbr_txs.csv"))):
        content[r["tx"].lower()] = "jbr:%s|%s|%s" % (r["case"], r["manip"], r["order"])
    for r in csv.DictReader(open(os.path.join(I, "pmr_results.csv"))):
        content[r["tx"].lower()] = "pmr:" + r["qid"]
    for ln in open(os.path.join(I, "mlc_runs.jsonl")):
        r = json.loads(ln)
        if r.get("tx"):
            content[r["tx"].lower()] = "mlc:%s|%s|%s" % (r["case"], r["lang"], r["mode"])
    rounds = defaultdict(dict)       # rid -> seat -> (stance, err)
    src, cont = {}, {}
    reps = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(I, "pps_reports.csv"))):
        reps[r["item"]].append(r)
    for it in csv.DictReader(open(os.path.join(I, "pps_items.csv"))):
        rid = it["item"]
        src[rid] = it["source"]
        cont[rid] = content[it["tx"].lower()]
        rounds[rid][it["leader"].lower()] = ("A", 1 - int(it["proposal_correct"]))
        for r in reps[rid]:
            rounds[rid].setdefault(r["validator"].lower(), ("A" if r["report"] == "1" else "D", 1 - int(r["vote_correct"])))
    gold = {json.loads(x)["id"]: json.loads(x)["gold"] for x in open(os.path.join(I, "odsec_items_subset.jsonl"))}
    sent = {}
    for x in open(os.path.join(I, "odsec_runs.jsonl")):
        r = json.loads(x)
        if r.get("event") == "sent":
            sent[r["tx"]] = r["job"]
    for f in glob.glob(os.path.join(I, "odsec_tx", "*.json")):
        t = json.load(open(f))
        item = sent[t["hash"]].split("|")[2]
        for k, rd in enumerate(t["rounds"]):
            ans = {}
            lead = None
            for s in rd.get("leader") or []:
                v = (s.get("result") or {}).get("value")
                if s.get("mode") == "leader" and v in ("yes", "no"):
                    lead = s["address"].lower()
                    ans[lead] = v
            for s in rd.get("validators") or []:
                v = (s.get("result") or {}).get("value")
                if v in ("yes", "no"):
                    ans.setdefault(s["address"].lower(), v)
            if not ans:
                continue
            rid = "odsec:%s:%d" % (t["hash"][2:14], k)
            src[rid] = "odsec"
            cont[rid] = "jvs:" + item
            for a, v in ans.items():
                rounds[rid][a] = (v, int(v != gold[item]))
    return rounds, src, cont


R, SRC, CONT = seats()
check("seats in the gold table", SUM["data"]["seats"], sum(len(v) for v in R.values()))
check("rounds in the gold table", SUM["data"]["rounds"], len(R))


def icc(rids):
    n = bw = pw = 0
    for rid in rids:
        s = list(R[rid].values())
        for (_, a), (_, b) in combinations(s, 2):
            n += 1
            bw += a * b
            pw += a + b
    e = pw / (2 * n)
    return (bw / n - e * e) / (e * (1 - e))


check("pooled ICC, jury-vs-single rounds", SUM["correlation"]["icc_jvs"], icc([r for r in R if SRC[r] == "jvs"]), 1e-12)
check("pooled ICC, all rounds", SUM["correlation"]["icc_all"], icc(list(R)), 1e-12)


# ------------------------------------------------------------------ 2. estimator (float re-implementation)
SC = 10 ** 6


def is_canary(rid):
    return int.from_bytes(hashlib.sha256(b"decorr-canary-v1" + rid.encode()).digest()[:8], "big") % SC < 250_000


def estimate_gold_free(rids, units):
    n = defaultdict(int)
    d = defaultdict(int)
    c = defaultdict(int)
    w = defaultdict(int)
    for rid in rids:
        s = R[rid]
        for a, (st, er) in s.items():
            if is_canary(rid):
                c[a] += 1
                w[a] += er
        for a, b in combinations(sorted(s), 2):
            n[(a, b)] += 1
            d[(a, b)] += (s[a][1] != s[b][1])
    e0 = sum(w.values()) / sum(c.values())
    e = {a: (w[a] + 5 * e0) / (c[a] + 5) for a in units}
    raw = {}
    for a, b in combinations(units, 2):
        if n[(a, b)] == 0:
            continue
        ea, eb = e[a], e[b]
        p11 = (ea + eb - d[(a, b)] / n[(a, b)]) / 2
        p11 = min(max(p11, max(0, ea + eb - 1)), min(ea, eb))
        raw[(a, b)] = ((p11 - ea * eb) / math.sqrt(ea * (1 - ea) * eb * (1 - eb)), n[(a, b)])
    p0 = sum(r * k for r, k in raw.values()) / sum(k for _, k in raw.values())
    phi = {}
    for a, b in combinations(units, 2):
        if (a, b) in raw:
            r, k = raw[(a, b)]
            phi[(a, b)] = (k * r + 10 * p0) / (k + 10)
        else:
            phi[(a, b)] = p0
    return e, phi, e0, p0, n


UNITS = sorted({a for s in R.values() for a in s})
e_all, phi_all, e0_all, p0_all, n_all = estimate_gold_free(list(R), UNITS)
check("gold-free pooled phi (full data)", SUM["H1"]["pooled_phi_gold_free"], p0_all, 2e-6)
check("canary pooled error e0", SUM["H1"]["e0_gold_free_canary"], e0_all, 2e-6)


# ------------------------------------------------------------------ 3. pivotal draw re-implemented from the spec
def pivotal(pi, corr, seed):
    p = list(pi)
    t = 0

    def u(tag, mod):
        h = hashlib.sha256(seed + t.to_bytes(4, "big") + tag).digest()
        return int.from_bytes(h, "big") % mod

    while True:
        live = [i for i, x in enumerate(p) if 0 < x < SC]
        if len(live) < 2:
            return sorted(i for i, x in enumerate(p) if x >= SC)
        i = live[u(b"i", len(live))]
        others = [x for x in live if x != i]
        j = others[int(np.argmax([corr(i, x) for x in others]))]   # first max = lowest index on ties
        s = p[i] + p[j]
        if s < SC:
            p[i], p[j] = (0, s) if u(b"u", s) < p[j] else (s, 0)
        else:
            p[i], p[j] = (SC, s - SC) if u(b"u", 2 * SC - s) < SC - p[j] else (s - SC, SC)
        t += 1


def equal_pi(m, k):
    base, rem = divmod(k * SC, m)
    return [base + (1 if i < rem else 0) for i in range(m)]


def seedb(*parts):
    return hashlib.sha256("|".join(str(x) for x in parts).encode()).digest()


# ------------------------------------------------------------------ 4. H3 re-derived (S_study and S_time, n = 3)
def ts_of():
    ts = {}
    for r in csv.DictReader(open(os.path.join(I, "atlas_created_ts.csv"))):
        ts[r["hash"]] = float(r["created_ts"])
    from datetime import datetime
    for ln in open(os.path.join(I, "mlc_runs.jsonl")):
        r = json.loads(ln)
        if r.get("tx") and r["tx"].lower() not in ts and r.get("sent_at"):
            ts[r["tx"].lower()] = datetime.fromisoformat(r["sent_at"].replace("Z", "+00:00")).timestamp()
    out = {}
    tx_of = {it["item"]: it["tx"].lower() for it in csv.DictReader(open(os.path.join(I, "pps_items.csv")))}
    for f in glob.glob(os.path.join(I, "odsec_tx", "*.json")):
        t = json.load(open(f))
        for k in range(len(t["rounds"])):
            out["odsec:%s:%d" % (t["hash"][2:14], k)] = datetime.fromisoformat(t["created_at"]).timestamp()
    for rid, tx in tx_of.items():
        out[rid] = ts[tx]
    return out


TS = ts_of()


def p_maj(qs):
    n = len(qs)
    tot = 0.0
    for wset in range(1 << n):
        w = bin(wset).count("1")
        if 2 * w <= n:
            continue
        pr = 1.0
        for i, q in enumerate(qs):
            pr *= q if wset >> i & 1 else 1 - q
        tot += pr
    return tot


def h3(train, test, name, n=3, min_pool=5):
    _, phi, _, _, _ = estimate_gold_free(train, UNITS)
    phi_ppm = {k: v for k, v in phi.items()}
    pool = defaultdict(lambda: defaultdict(list))
    for rid in test:
        for a, (_, er) in R[rid].items():
            pool[CONT[rid]][a].append(er)
    st_all, dc_all = [], []
    for c in sorted(x for x, v in pool.items() if len(v) >= min_pool):
        vs = sorted(pool[c])
        q = [np.mean(pool[c][v]) for v in vs]
        m = len(vs)
        st_all.append(np.mean([p_maj([q[i] for i in cm]) for cm in combinations(range(m), n)]))
        # producer stores phi in integer ppm; re-quantise the float estimate the same way (floor) for the draw
        cor = lambda i, j: math.floor(phi_ppm[(vs[min(i, j)], vs[max(i, j)])] * SC + 1e-9)  # noqa: E731
        pi = equal_pi(m, n)
        dc_all.append(np.mean([p_maj([q[i] for i in pivotal(pi, cor, seedb(name, n, c, "decor-goldfree", d))])
                               for d in range(400)]))
    return float(np.mean(st_all)), float(np.mean(dc_all)), len(st_all)


order = sorted(R, key=lambda r: (TS[r], r))
half = len(order) // 2
SPL = {"S_time": (order[:half], order[half:]),
       "S_study": ([r for r in R if SRC[r] in ("jbr", "pmr", "mlc")], [r for r in R if SRC[r] in ("jvs", "odsec")])}
for nm, (tr, te) in SPL.items():
    st, dc, k = h3(tr, te, nm)
    h = SUM["H3"][f"{nm}_n3"]
    check(f"H3 {nm} n=3: items", h["items"], k)
    check(f"H3 {nm} n=3: P(wrong) stock (exact enumeration)", h["p_wrong_stock"], st, 1e-9)
    # verifier uses the first 400 of the producer's 2,000 seeded draws: agreement within Monte Carlo error
    check(f"H3 {nm} n=3: P(wrong) decorrelated (400 of the 2,000 draws)", h["p_wrong_decor"], dc, 0.01)


# ------------------------------------------------------------------ 5. H4 posterior via scipy beta functions
def post(e, rho, a, d):
    if rho < 0.001:
        x = a * math.log(e) + d * math.log(1 - e)
        y = d * math.log(e) + a * math.log(1 - e)
    else:
        t = (1 - rho) / rho
        al, be = e * t, (1 - e) * t
        x = special.betaln(al + a, be + d)
        y = special.betaln(al + d, be + a)
    return 1 / (1 + math.exp(y - x))


def leaders():
    out = {}
    for it in csv.DictReader(open(os.path.join(I, "pps_items.csv"))):
        out[it["item"]] = it["leader"].lower()
    sent = {}
    for x in open(os.path.join(I, "odsec_runs.jsonl")):
        r = json.loads(x)
        if r.get("event") == "sent":
            sent[r["tx"]] = r["job"]
    for f in glob.glob(os.path.join(I, "odsec_tx", "*.json")):
        t = json.load(open(f))
        for k, rd in enumerate(t["rounds"]):
            for s in rd.get("leader") or []:
                if s.get("mode") == "leader" and (s.get("result") or {}).get("value") in ("yes", "no"):
                    out["odsec:%s:%d" % (t["hash"][2:14], k)] = s["address"].lower()
    return out


LEAD = leaders()
for nm, (tr, te) in SPL.items():
    _, _, e0, p0, _ = estimate_gold_free(tr, UNITS)
    e0q, p0q = math.floor(e0 * SC) / SC, math.floor(p0 * SC) / SC
    lc, li = [], []
    for rid in sorted(te):
        if rid not in LEAD:
            continue
        s = R[rid]
        ref = s[LEAD[rid]][0]
        a = sum(1 for v in s.values() if v[0] == ref)
        d = len(s) - a
        y = s[LEAD[rid]][1]
        for p, acc in ((post(e0q, p0q, a, d), lc), (post(e0q, 0, a, d), li)):
            p = min(max(p, 1e-6), 1 - 1e-6)
            acc.append(-(y * math.log(p) + (1 - y) * math.log(1 - p)))
    h = SUM["H4"][nm]
    check(f"H4 {nm}: held-out rounds", h["rounds"], len(lc))
    check(f"H4 {nm}: log-loss correlated", h["logloss_correlated"], float(np.mean(lc)), 1e-4)
    check(f"H4 {nm}: log-loss independent", h["logloss_independent"], float(np.mean(li)), 1e-4)


# ------------------------------------------------------------------ 6. H11 sizing by numerical integration
def p_final(e, rho, n0, k):
    t = (1 - rho) / rho
    al, be = e * t, (1 - e) * t

    def f(p):
        v = stats.binom.sf(n0 // 2, n0, p)
        for j in range(1, k + 1):
            n = n0 + 2 * j
            v *= stats.binom.sf(math.ceil(n / 2) - 1, n, p)
        return v * stats.beta.pdf(p, al, be)

    return integrate.quad(f, 0, 1, limit=200, epsabs=1e-12)[0]


h11 = SUM["H11"]
for k in (0, 2, 8):
    check(f"H11 stock: P(wrong final) after {k} appeals", h11["stock_p_wrong_final"][k],
          p_final(h11["e"], h11["rho_stock"], 5, k), 1e-6)
check("H11 stock: appeals needed for 1% (-1 = not reachable in 12)", h11["stock_appeals_needed_1pct"],
      -1 if p_final(h11["e"], h11["rho_stock"], 5, 12) > 0.01 else 0)


# ------------------------------------------------------------------ 7. simulations re-implemented (fresh seeds)
def sim_errors(rng, items, e, shared, clones=None):
    thr = stats.norm.ppf(1 - np.asarray(e))
    X = math.sqrt(shared) * rng.standard_normal((items, 1)) + math.sqrt(1 - shared) * rng.standard_normal((items, len(e)))
    W = X > thr
    if clones:
        W[:, clones] = W[:, [clones[0]]]
    return W


def sim_phi(rng, e, shared, n, rounds, clones=None):
    m = len(e)
    W = sim_errors(rng, rounds, e, shared, clones)
    nn = defaultdict(int)
    dd = defaultdict(int)
    cc = np.zeros(m)
    ww = np.zeros(m)
    for t in range(rounds):
        com = sorted(rng.choice(m, n, replace=False))
        if rng.random() < 0.25:
            cc[com] += 1
            ww[com] += W[t, com]
        for a, b in combinations(com, 2):
            nn[(a, b)] += 1
            dd[(a, b)] += W[t, a] != W[t, b]
    e0 = ww.sum() / cc.sum()
    ee = (ww + 5 * e0) / (cc + 5)
    raw = {}
    for a, b in combinations(range(m), 2):
        if nn[(a, b)]:
            p11 = (ee[a] + ee[b] - dd[(a, b)] / nn[(a, b)]) / 2
            p11 = min(max(p11, max(0, ee[a] + ee[b] - 1)), min(ee[a], ee[b]))
            raw[(a, b)] = ((p11 - ee[a] * ee[b]) / math.sqrt(ee[a] * (1 - ee[a]) * ee[b] * (1 - ee[b])), nn[(a, b)])
    p0 = sum(r * k for r, k in raw.values()) / sum(k for _, k in raw.values())
    return {k: (raw[k][1] * raw[k][0] + 10 * p0) / (raw[k][1] + 10) if k in raw else p0
            for k in combinations(range(m), 2)}


e_sim = SUM["simulation_inputs"]["validator_error_rates"]
rng = np.random.default_rng(424242)
# H5: independent errors, no harm
phi5 = sim_phi(rng, e_sim, 0.0, 5, 3000)
pi = equal_pi(20, 5)
pool = [pivotal(pi, lambda i, j: int(phi5[(min(i, j), max(i, j))] * SC), seedb("v5", d)) for d in range(5000)]
W = sim_errors(rng, 100_000, e_sim, 0.0)
st = np.take_along_axis(W, np.argsort(rng.random((100_000, 20)), 1)[:, :5], 1).sum(1) * 2 > 5
dc = np.take_along_axis(W, np.array(pool)[np.arange(100_000) % 5000], 1).sum(1) * 2 > 5
se = np.std(st.astype(float) - dc.astype(float), ddof=1) / math.sqrt(100_000)
check("H5 (independent errors): |stock - decorrelated| within 3 SE (fresh simulation)", True,
      bool(abs(st.mean() - dc.mean()) <= 3 * se + 1e-12))
# H8: clones
e8 = list(e_sim) + [0.3] * 5
cl = list(range(20, 25))
phi8 = sim_phi(rng, e8, 0.3, 5, 3000, cl)
pi = equal_pi(25, 5)
cap = sum(sum(1 for c in pivotal(pi, lambda i, j: int(phi8[(min(i, j), max(i, j))] * SC), seedb("v8", d)) if c >= 20) >= 3
          for d in range(5000))
stock = sum(math.comb(5, k) * math.comb(20, 5 - k) for k in (3, 4, 5)) / math.comb(25, 5)
check("H8 stock capture probability (hypergeometric)", SUM["H8"]["p_capture_stock_exact"],
      float(stats.hypergeom.sf(2, 25, 5, 5)), 1e-12)
check("H8 decorrelated capture (fresh simulation, 5,000 draws) within 0.006 of producer",
      SUM["H8"]["p_capture_decor"], cap / 5000, 0.006)
check("H8 ratio decor/stock <= 0.5 in the fresh simulation", True, bool(cap / 5000 <= 0.5 * stock))


# ------------------------------------------------------------------ 8. H7 fairness recount (own draws)
src = json.load(open(os.path.join(I, "bradbury_stake_epoch9.json")))
stakes = [v["self_stake_gen"] + (v.get("delegated_gen") or 0) for v in src["validators"]]
for nm, w in (("linear", stakes), ("sqrt", [math.sqrt(s) for s in stakes])):
    p = 5 * np.array(w, dtype=float) / sum(w)
    assert p.max() < 1
    pi = [int(x) for x in np.floor(p * SC)]
    rem = 5 * SC - sum(pi)
    for i in np.argsort(-(p * SC - np.floor(p * SC)), kind="stable")[:rem]:
        pi[i] += 1
    cnt = np.zeros(len(w))
    rr = np.random.default_rng(7)
    cm = rr.integers(0, 1000, (len(w), len(w)))
    for dd_ in range(4000):
        for c in pivotal(pi, lambda i, j: int(cm[min(i, j), max(i, j)]), seedb("v7", nm, dd_)):
            cnt[c] += 1
    pp = np.array(pi) / SC
    chi2 = float(np.sum((cnt - 4000 * pp) ** 2 / (4000 * pp * (1 - pp))))
    check(f"H7 {nm}: chi^2 p > 0.01 (own 4,000 draws, other correlation matrix)", True,
          bool(stats.chi2.sf(chi2, len(w) - 1) > 0.01))


# ------------------------------------------------------------------ 9. live receipts recount
plan = json.load(open(os.path.join(D, "live", "plan.json")))
run = json.load(open(os.path.join(D, "live_run.json")))
ok = 0
tot = 0
for s in run["steps"]:
    raw = json.load(open(os.path.join(D, "live", s["tx"] + ".json")))
    lead = (raw.get("consensus_data") or {}).get("leader_receipt") or []
    lead = lead if isinstance(lead, list) else [lead]
    val = None
    for l in lead:
        pl = ((l or {}).get("result") or {}).get("payload") if isinstance((l or {}).get("result"), dict) else None
        if isinstance(pl, dict):
            val = pl.get("readable")
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except ValueError:
            pass
    nm = s["name"]
    exp = None
    if nm.startswith("estimate"):
        exp = plan["estimate_expected"]
    elif nm.startswith("select_"):
        exp = plan["selects"][int(nm.split("_")[1])]["expected"]
    elif nm.startswith("size_"):
        exp = plan["sizes"][int(nm.split("_")[1])]["expected"]
    elif nm.startswith("posterior_"):
        exp = plan["posteriors"][int(nm.split("_")[1])]["expected"]
    if exp is None:
        continue
    tot += 1
    got = {k: v for k, v in (val or {}).items() if k not in ("call", "ledger_sha256", "seed")}
    ok += got == exp
check("live: on-chain outputs identical to offline (recounted from raw receipts)",
      [SUM["H10"]["identical"], SUM["H10"]["total"]], [ok, tot])
check("live: transactions sent", SUM["H10"]["transactions_sent"], sum(1 for s in run["steps"] if s.get("tx")))
check("live: ledger SHA-256 in the posted text", plan["ledger_sha256"],
      hashlib.sha256(open(os.path.join(D, "live", "ledger.txt"), "rb").read()).hexdigest())

json.dump({"checks": checks, "agree": sum(c["agree"] for c in checks), "total": len(checks)},
          open(os.path.join(D, "verify_report.json"), "w"), indent=1, default=str)
print(f"{sum(c['agree'] for c in checks)} / {len(checks)} checks agree")
sys.exit(0 if all(c["agree"] for c in checks) else 1)
