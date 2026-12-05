#!/usr/bin/env python3
"""C4: what the last revealer gains by withholding (pre-registered bound: <= 2x its fair seat probability).

    python3 scripts/withholding.py      writes data/c4_withholding.json and data/c4_by_validator.csv (about 4 min)

Model. In epoch e every validator reveals y_e; beacon_{e+1} hashes the reveals. The last revealer L has seen
every other reveal, so it can compute beacon_{e+1} both with its reveal (B1) and without it (B0). It knows its
own y_{e+1} (committed long ago) but not anyone else's. It therefore knows its own key under B1 and B0, and keeps
the beacon that gives it the smaller key. Its own key becomes the minimum of two independent Exp(w_L) keys, which
is Exp(2 w_L): for one draw, withholding is worth exactly a doubled weight (pqvrf.race, c = 2).

Way 1 (exact): numerical integration over the race with a Poisson-binomial count of rivals, every validator,
       k in {5, 7, 13}.
Way 2 (Monte Carlo, real protocol): pqvrf.core hash functions end to end, 20,000 trials per case for the
       smallest and the largest validator; rivals' outputs and beacons from a SHA-256 counter stream.
Also (not pre-registered): the price of withholding (L forfeits its epoch-e seat), a sustained attacker that is
last every epoch, coalitions of c last revealers (2^c beacons), and per-transaction draws (m draws per epoch).
"""
import csv, hashlib, json, os, sys

import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqvrf import core, race, snapshot  # noqa: E402

KS = (5, 7, 13)
TRIALS = 20000
SEED = 20261205


class Stream:
    def __init__(self, label):
        self.label, self.n = label.encode(), 0

    def take(self):
        self.n += 1
        return hashlib.sha256(self.label + self.n.to_bytes(8, "big")).digest()


def wilson(x, n, z=1.96):
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [float(c - h), float(c + h)]


def mc_case(L, k, weights, ids, trials):
    """Real protocol: returns (fair seats, attack seats, attacker withheld count)."""
    rs = Stream("GLPQVRF/c4-mc/v1/%d/%d" % (L, k))
    fair = att = withheld = 0
    for _ in range(trials):
        beacon_e = rs.take()
        rev_e = {i: rs.take() for i in ids}                       # every y_e, L's included
        b1 = core.pq_next_beacon(7, beacon_e, rev_e)
        rev_e0 = {i: y for i, y in rev_e.items() if i != L}
        b0 = core.pq_next_beacon(7, beacon_e, rev_e0)
        nxt = {i: rs.take() for i in ids}                         # y_{e+1}; only L's is known to L
        c1 = core.pq_draw(nxt, weights, b1, k)
        fair += L in c1
        if core.pq_key(nxt[L], b0, weights[L]) < core.pq_key(nxt[L], b1, weights[L]):
            withheld += 1
            att += L in core.pq_draw(nxt, weights, b0, k)
        else:
            att += L in c1
    return fair, att, withheld


def sustained(w, i, k, steps, rng):
    """Attacker is the last revealer every epoch; myopic rule: reveal iff seat_now + f(K1) >= f(K0)."""
    wn = np.asarray(w, float) / np.sum(w)
    others = np.delete(wn, i)
    grid = np.concatenate([[0], np.geomspace(1e-6, 200, 4000)])
    fg = race.f_seated(grid, others, k)
    f = lambda t: np.interp(t, grid, fg)
    K = rng.exponential() / wn[i]
    seats = 0
    E0 = rng.exponential(size=steps) / wn[i]
    E1 = rng.exponential(size=steps) / wn[i]
    U = rng.random(steps)
    for s in range(steps):
        now = U[s] < f(K)
        if now + f(E1[s]) >= f(E0[s]):
            seats += now
            K = E1[s]
        else:
            K = E0[s]
    return seats / steps


def per_tx(w, i, k, m, trials, rng):
    """m independent draws per epoch (score = H(y || beacon || tx)): L keeps the beacon with more expected seats."""
    wn = np.asarray(w, float) / np.sum(w)
    others = np.delete(wn, i)
    grid = np.concatenate([[0], np.geomspace(1e-6, 200, 4000)])
    fg = race.f_seated(grid, others, k)
    v0 = np.interp(rng.exponential(size=(trials, m)) / wn[i], grid, fg).sum(axis=1)
    v1 = np.interp(rng.exponential(size=(trials, m)) / wn[i], grid, fg).sum(axis=1)
    return float(np.maximum(v0, v1).mean() / m)


def main():
    meta, stakes, w_sqrt, _ = snapshot.load()
    ids = sorted(stakes)
    w = np.array([w_sqrt[i] for i in ids], dtype=float)
    rows, exact = [], {}
    for k in KS:
        for j, i in enumerate(ids):
            p, _ = race.inclusion(w, j, k)
            pa, _ = race.inclusion(w, j, k, c=2.0)
            two = (p * (1 + p) + (1 - p) * pa) / (2 * p)          # price included: forfeits its epoch-e seat
            rows.append({"k": k, "id": i, "stake_gen": stakes[i] // 10 ** 18, "fair_p": round(p, 6),
                         "withhold_p_next_epoch": round(pa, 6), "ratio_next_epoch": round(pa / p, 4),
                         "ratio_over_two_epochs_price_included": round(two, 4)})
    with open(os.path.join(ROOT, "data", "c4_by_validator.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    for k in KS:
        rk = [r for r in rows if r["k"] == k]
        top = max(rk, key=lambda r: r["ratio_next_epoch"])
        low = min(rk, key=lambda r: r["ratio_next_epoch"])
        exact[str(k)] = {"max_ratio": top["ratio_next_epoch"], "max_ratio_validator_stake_gen": top["stake_gen"],
                         "min_ratio": low["ratio_next_epoch"], "min_ratio_validator_stake_gen": low["stake_gen"],
                         "max_ratio_two_epochs_price_included": max(r["ratio_over_two_epochs_price_included"] for r in rk)}
    worst = max(r["ratio_next_epoch"] for r in rows)

    # way 2: real protocol Monte Carlo
    small, large = ids[int(np.argmin(w))], ids[int(np.argmax(w))]
    mc = []
    for L in (small, large):
        for k in KS:
            fair, att, wh = mc_case(L, k, w_sqrt, ids, TRIALS)
            j = ids.index(L)
            p, _ = race.inclusion(w, j, k)
            pa, _ = race.inclusion(w, j, k, c=2.0)
            mc.append({"validator": L, "stake_gen": stakes[L] // 10 ** 18, "k": k, "trials": TRIALS,
                       "fair_mc": fair / TRIALS, "fair_mc_ci95": wilson(fair, TRIALS), "fair_exact": round(p, 6),
                       "attack_mc": att / TRIALS, "attack_mc_ci95": wilson(att, TRIALS), "attack_exact": round(pa, 6),
                       "ratio_mc": round(att / fair, 4), "ratio_exact": round(pa / p, 4),
                       "withheld_share": wh / TRIALS,
                       "z_fair": round((fair - TRIALS * p) / np.sqrt(TRIALS * p * (1 - p)), 3),
                       "z_attack": round((att - TRIALS * pa) / np.sqrt(TRIALS * pa * (1 - pa)), 3),
                       "exact_inside_mc_ci": wilson(att, TRIALS)[0] <= pa <= wilson(att, TRIALS)[1]
                       and wilson(fair, TRIALS)[0] <= p <= wilson(fair, TRIALS)[1]})
            print(mc[-1], flush=True)

    rng = np.random.default_rng(SEED)
    js = ids.index(small)
    extra = {
        "coalition_best_of_2^c_smallest_validator_k5": {str(c): round(race.inclusion(w, js, 5, c=2.0 ** c)[0] /
                                                                      race.inclusion(w, js, 5)[0], 4) for c in (1, 2, 3)},
        "sustained_last_every_epoch_ratio": {},
        "per_transaction_draws_ratio_smallest_validator_k5": {},
    }
    for L in (small, large):
        j = ids.index(L)
        for k in KS:
            p, _ = race.inclusion(w, j, k)
            extra["sustained_last_every_epoch_ratio"]["%d GEN, k=%d" % (stakes[L] // 10 ** 18, k)] = round(
                sustained(w, j, k, 200_000, rng) / p, 4)
    p5, _ = race.inclusion(w, js, 5)
    for m in (1, 10, 100, 600):
        extra["per_transaction_draws_ratio_smallest_validator_k5"][str(m)] = round(per_tx(w, js, 5, m, 20000, rng) / p5, 4)
    out = {"model": "single last revealer, best of 2 beacons, own key known, rivals' outputs unknown",
           "pre_registered_bound": 2.0, "worst_ratio_exact": worst, "pass": worst <= 2.0,
           "exact_by_k": exact, "monte_carlo_real_protocol": mc,
           "mc_ci95_misses": "%d of %d" % (sum((not (r["fair_mc_ci95"][0] <= r["fair_exact"] <= r["fair_mc_ci95"][1])) +
                                                (not (r["attack_mc_ci95"][0] <= r["attack_exact"] <= r["attack_mc_ci95"][1]))
                                                for r in mc), 2 * len(mc)),
           "mc_vs_exact_joint_chi2": {"x2": round(sum(r["z_fair"] ** 2 + r["z_attack"] ** 2 for r in mc), 3),
                                      "df": 2 * len(mc),
                                      "p": float(stats.chi2.sf(sum(r["z_fair"] ** 2 + r["z_attack"] ** 2 for r in mc),
                                                               2 * len(mc)))},
           "not_pre_registered": extra, "numpy_seed": SEED}
    json.dump(out, open(os.path.join(ROOT, "data", "c4_withholding.json"), "w"), indent=1)
    print(json.dumps({k2: out[k2] for k2 in ("worst_ratio_exact", "pass", "exact_by_k", "mc_ci95_misses", "mc_vs_exact_joint_chi2",
                                             "not_pre_registered")}, indent=1))


if __name__ == "__main__":
    main()
