#!/usr/bin/env python3
"""
Independent re-derivation of the headline numbers in data/summary.json.

It does NOT import odsec/. Every number is recomputed with separate code:
  * calibration       re-counted from the raw seat file with plain loops
  * exact model       scipy.stats.binom + scipy.integrate.quad over the Beta density
                      (the build uses hand-written binomial sums and quantile nodes)
  * family model      a vectorised numpy simulator written from the README's description
                      (the build uses a per-item loop), compared within Monte Carlo error
  * live data         committee sizes, appeal outcomes and the transaction count recounted
                      from data/live/runs.jsonl and data/live/tx/*.json
  * MANIFEST.json     every listed file's SHA-256

    python3 verify.py          # exit code 0 = every check passed
"""
import glob
import hashlib
import json
import math
import os
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy import integrate, stats

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
S = json.load(open(os.path.join(DATA, "summary.json")))
FAIL = []
XCHECK = []


def check(name, ok, detail="", build=None, independent=None):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAIL.append(name)
    if build is not None:
        XCHECK.append({"quantity": name, "build_py": build, "verify_py": independent, "agree": bool(ok)})


def close(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


# ------------------------------------------------------------------ 1. calibration
rep = json.load(open(os.path.join(DATA, "inputs", "jury_vs_single_reported.json")))
sup = set(rep["superseded_txs"])
seats = []
for line in open(os.path.join(DATA, "inputs", "jury_vs_single_seats.jsonl")):
    s = json.loads(line)
    if s["tx"] in sup or s["job"].startswith("pilot") or s["arm"] != "jury" or s["answer"] not in ("yes", "no"):
        continue
    seats.append(s)
wrong = [s["answer"] != s["gold"] for s in seats]
p = sum(wrong) / len(wrong)
check("seat error rate", close(p, S["calibration"]["seat_error"], 1e-12), f"{sum(wrong)}/{len(wrong)} = {p:.4f}",
      S["calibration"]["seat_error"], p)

groups = defaultdict(list)
for s in seats:
    groups[(s["tx"], s["round"])].append(s["answer"] != s["gold"])
both = pairs = 0
for g in groups.values():
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            both += g[i] and g[j]
            pairs += 1
icc = (both / pairs - p * p) / (p * (1 - p))
check("error correlation (ICC) between seats of one round", close(icc, S["calibration"]["icc_all"], 1e-12),
      f"{both}/{pairs} pairs both wrong -> rho {icc:.4f}", S["calibration"]["icc_all"], icc)

lw = [0, 0]
lr = [0, 0]
by = defaultdict(list)
for s in seats:
    if s["round"] == 0:
        by[s["tx"]].append(s)
for tx, ss in by.items():
    lead = [s for s in ss if s["role"] == "leader"]
    if not lead:
        continue
    bucket = lw if lead[0]["answer"] != lead[0]["gold"] else lr
    for s in ss:
        if s["role"] == "validator":
            bucket[0] += s["answer"] != s["gold"]
            bucket[1] += 1
check("P(validator wrong | leader wrong) = jury-vs-single's 26/40", lw == [26, 40], str(lw))
check("P(validator wrong | leader right) = jury-vs-single's 16/175", lr == [16, 175], str(lr))


# ------------------------------------------------------------------ 2. exact model, separate code
def tailp(n, k, q):
    return float(stats.binom.sf(k - 1, n, q))


def round3(n, w, rot):
    """(accept wrong, accept right) for one round with rot rotations inside the committee."""
    L = min(rot + 1, n)
    pmf = stats.binom.pmf(np.arange(n + 1), n, w)
    aw = sum(pmf[j] * (1 - math.comb(n - j, L) / math.comb(n, L)) for j in range(n + 1) if 2 * j > n)
    ar = sum(pmf[j] * (1 - math.comb(j, L) / math.comb(n, L)) for j in range(n + 1) if 2 * (n - j) > n)
    return aw, ar


def p_final_wrong(w, appeals, normal=(5, 11, 23, 47), appeal=(7, 13, 25, 49), rot=2):
    # iterative form: track probability mass of "currently accepted wrong" at each level
    total = 0.0
    mass_round = 1.0                    # probability we are running normal round `lvl`
    for lvl in range(len(normal)):
        aw, ar = round3(normal[lvl], w, rot)
        mw = mass_round * aw            # accepted wrong at this level
        if appeals > 0 and lvl < len(appeal) and lvl + 1 < len(normal):
            ps = tailp(appeal[lvl], appeal[lvl] // 2 + 1, 1 - w)
            total += mw * (1 - ps)
            mass_round = mw * ps
            appeals -= 1
        else:
            total += mw
            break
    return total


def integrated(mean, rho, appeals):
    if rho == 0:
        return p_final_wrong(mean, appeals)
    sc = (1 - rho) / rho
    a, b = mean * sc, (1 - mean) * sc
    f = lambda x: p_final_wrong(x, appeals) * stats.beta.pdf(x, a, b)  # noqa: E731
    # split at the median so quad sees the singular end-points separately
    m = stats.beta.median(a, b)
    return integrate.quad(f, 0, m, limit=200)[0] + integrate.quad(f, m, 1, limit=200)[0]


H = S["headline"]
rho = S["calibration"]["icc_all"]
for k in (0, 1, 2):
    v = p_final_wrong(p, k)
    check(f"independent P(final wrong), {k} appeals", close(v, H["independent"][f"final_wrong_k{k}"], 1e-9), f"{v:.6g}",
          H["independent"][f"final_wrong_k{k}"], v)
for k in (0, 2):
    v = integrated(p, rho, k)
    check(f"correlated (Beta, rho {rho:.3f}) P(final wrong), {k} appeals",
          close(v, H["correlated_beta"][f"final_wrong_k{k}"], 2e-3), f"{v:.5f} vs {H['correlated_beta'][f'final_wrong_k{k}']:.5f}",
          H["correlated_beta"][f"final_wrong_k{k}"], v)
red_i = p_final_wrong(p, 0) / p_final_wrong(p, 2)
red_c = integrated(p, rho, 0) / integrated(p, rho, 2)
check("appeals cut P(final wrong) >10x if independent, <1.5x at the measured correlation",
      red_i > 10 and red_c < 1.5, f"x{red_i:.1f} vs x{red_c:.2f}")
ov = tailp(7, 4, 1 - p)
check("independent P(7-seat appeal overturns a wrong result)",
      close(ov, H["p_overturn_given_wrong"]["independent_exact_7"], 1e-9), f"{ov:.4f}",
      H["p_overturn_given_wrong"]["independent_exact_7"], ov)

# ------------------------------------------------------------------ 3. family model, separate simulator
cal = json.load(open(os.path.join(DATA, "calibration.json")))
alpha, sigma, copy = cal["family_irt"]["alpha"], cal["family_irt"]["sigma"], cal["same_family_same_answer"]["rate"]
pool = [cal["pool"][a] for a in sorted(cal["pool"])]
fams = sorted(set(pool))
fidx = np.array([fams.index(f) for f in pool])
A = np.array([alpha[f] for f in fams])
rng = np.random.default_rng(99)
N = 60000
z = rng.standard_normal(N)
pf = 1 / (1 + np.exp(-(A[None, :] + sigma * z[:, None])))               # items x families
famw = rng.random(pf.shape) < pf
own = rng.random((N, len(pool))) < pf[:, fidx]
cp = rng.random((N, len(pool))) < copy
ans = np.where(cp, famw[:, fidx], own)                                    # items x validators: wrong?
perm = np.argsort(rng.random((N, len(pool))), axis=1)
com = perm[:, :5]                                                         # committee; leaders = com[:,0..2]
cw = np.take_along_axis(ans, com, axis=1)
nwrong = cw.sum(axis=1)
maj_wrong = nwrong >= 3
# with 2 rotations the wrong answer is accepted iff the majority is wrong and one of the first
# three leaders is wrong (a 5-seat committee always has a strict majority)
any_wrong_lead = cw[:, :3].any(axis=1)
first_wrong = maj_wrong & any_wrong_lead
v0 = first_wrong.mean()
se = math.sqrt(v0 * (1 - v0) / N)
mc0 = H["family_mc_pool20_studionet_ladder"]["final_wrong_k0"]
se_b = math.sqrt(mc0 * (1 - mc0) / 20000)
check("family model, 5-seat round wrong (independent simulator)", abs(v0 - mc0) < 3 * math.hypot(se, se_b),
      f"{v0:.4f} vs {mc0:.4f}", mc0, float(v0))
app = perm[:, 5:12]
aw_ = np.take_along_axis(ans, app, axis=1)
over = (aw_.sum(axis=1) <= 3)[first_wrong].mean()                         # >= 4 of 7 right
ref = H["p_overturn_given_wrong"]["family_mc_pool20"]
check("family model, P(fresh 7-seat appeal overturns | wrong) (independent simulator)",
      abs(over - ref) < 0.03, f"{over:.3f} vs {ref:.3f}", ref, float(over))
check("jury-vs-single's observed jury error sits nearer the family model than independence",
      abs(12 / 88 - v0) < abs(12 / 88 - H["independent"]["final_wrong_k0"]),
      f"observed {12/88:.3f}, family {v0:.3f}, independent {H['independent']['final_wrong_k0']:.3f}")

# ------------------------------------------------------------------ 4. live data
live_dir = os.path.join(DATA, "live")
if os.path.exists(os.path.join(live_dir, "runs.jsonl")) and "live" in S:
    runs = [json.loads(x) for x in open(os.path.join(live_dir, "runs.jsonl")) if x.strip()]
    ev = Counter(r["event"] for r in runs)
    sent = ev["sent"] + ev["appeal_sent"] + ev["appeal_failed"] + ev["lost_hash"]
    check("live transactions sent <= 100", sent <= 100, f"{sent} ({ev['sent']} deploy+writes, {ev['appeal_sent']} appeals)")
    check("transaction count matches summary", sent == S["live"]["tx_budget"]["total"])
    job = {r["tx"]: r["job"] for r in runs if r.get("event") == "sent"}
    first_sizes, rec_sizes, r0 = Counter(), Counter(), Counter()
    wrong_appealed = wrong_overturned = 0
    items = {json.loads(x)["id"]: json.loads(x) for x in open(os.path.join(DATA, "items_subset.jsonl"))}
    for f in glob.glob(os.path.join(live_dir, "tx", "*.json")):
        t = json.load(open(f))
        j = job.get(t["hash"])
        if not j:
            continue
        rs = t["rounds"]

        def size(r):
            a = {s["address"] for s in r["leader"] + r["validators"] if s.get("address")}
            return len(a)
        kinds = [r["consensus_round"] for r in rs]
        r0[size(rs[0])] += 1
        for i, r in enumerate(rs):
            if r["consensus_round"].startswith("Validator Appeal") and (i == 0 or not kinds[i - 1].startswith("Validator Appeal")):
                first_sizes[size(r)] += 1
        if j.startswith("E4|"):
            gold = items[j.split("|", 2)[2]]["gold"]
            acc = next((r for r in rs if r["consensus_round"] == "Accepted"), None)
            if acc:
                lab = next((s["result"].get("value") for s in acc["leader"] if s["mode"] == "leader"), None)
                ap = next((r for r in rs if r["consensus_round"].startswith("Validator Appeal")), None)
                if lab and lab != gold and ap:
                    wrong_appealed += 1
                    wrong_overturned += ap["consensus_round"].endswith("Successful")
    L = S["live"]
    check("round-0 committee sizes (first attempt)", dict(r0) == {int(k): v for k, v in L["committee_sizes"]["normal_round_0"].items()}, str(dict(r0)))
    check("first validator-appeal sizes", dict(first_sizes) == {int(k): v for k, v in L["committee_sizes"]["validator_appeal_first"].items()}, str(dict(first_sizes)))
    jw = L["judge"]["appeals_on_wrong"]
    check("appeals of wrong judge results: overturned / appealed",
          (wrong_overturned, wrong_appealed) == (jw["overturned"], jw["appealed"]), f"{wrong_overturned}/{wrong_appealed}",
          f"{jw['overturned']}/{jw['appealed']}", f"{wrong_overturned}/{wrong_appealed}")
    # control: the vote(p) lever has independent seats by construction, so live acceptance must
    # sit inside the binomial prediction (a correlation effect must NOT appear here)
    for key in ("vote50", "vote70"):
        v = L["vote_lever"][key]
        pe = sum(1 for b in range(256) if b % 100 < (50 if key == "vote50" else 70)) / 256
        pred = float(stats.binom.sf(2, 5, pe))
        pv = 2 * min(stats.binom.cdf(v["attempts_accepted"], v["attempts"], pred),
                     stats.binom.sf(v["attempts_accepted"] - 1, v["attempts"], pred))
        check(f"CONTROL {key}: live attempt acceptance consistent with independent binomial (p > 0.05)",
              pv > 0.05, f"{v['attempts_accepted']}/{v['attempts']} vs {pred:.3f}, two-sided p = {min(pv, 1):.2f}",
              v["model_attempt_accept_rate"], pred)
    ar = L["judge"]["appeals_on_right"]
    check("CONTROL: appeals of RIGHT judge results are not overturned", ar["overturned"] == 0,
          f"{ar['overturned']}/{ar['appealed']}")
else:
    print("SKIP live checks (no live data in this checkout)")

with open(os.path.join(DATA, "crosscheck.json"), "w") as f:
    json.dump({"checks_passed": not FAIL, "failed": FAIL, "pairs": XCHECK}, f, indent=1)
    f.write("\n")
# ------------------------------------------------------------------ 5. manifest
mp = os.path.join(ROOT, "MANIFEST.json")
if os.path.exists(mp):
    man = json.load(open(mp))
    bad = [f["path"] for f in man["files"]
           if hashlib.sha256(open(os.path.join(ROOT, f["path"]), "rb").read()).hexdigest() != f["sha256"]]
    check("MANIFEST.json hashes", not bad, ", ".join(bad[:5]))

print("\n%d check(s) failed" % len(FAIL) if FAIL else "\nall checks passed")
sys.exit(1 if FAIL else 0)
