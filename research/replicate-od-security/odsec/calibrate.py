"""Error-correlation parameters from research/jury-vs-single's gold-labelled seat receipts.

Input: data/inputs/jury_vs_single_seats.jsonl (a byte copy; its source hash is in MANIFEST).
Each row is one seat of one round: item, gold label, the seat's answer (yes/no; None for
cancelled 'idle' seats), and the model family that answered.

Outputs (all plain numbers, written to data/calibration.json by scripts/build.py):
  seat_error            share of answered seats whose answer != gold
  icc_*                 intra-class correlation of errors between two seats on the same round,
                        all pairs / different-family pairs / same-family pairs
  p_wrong_given_leader_*  the conditional rates jury-vs-single reports (65% / 9%), recomputed
  family_irt            logit P(family wrong on item) = alpha_f + sigma * z_item, fitted by
                        marginal maximum likelihood (Gauss-Hermite) on one answer per
                        (item, family); sigma > 0 is the shared item difficulty
  copy                  P(two seats of the same family give the same answer on one round)
"""
import json
from collections import defaultdict

import numpy as np


def load_seats(path):
    return [json.loads(x) for x in open(path)]


def answered(seats, arms=("jury",)):
    return [s for s in seats if s.get("arm") in arms and s.get("answer") in ("yes", "no")]


def by_round(rows):
    g = defaultdict(list)
    for s in rows:
        g[(s["tx"], s["round"])].append(s)
    return g


def pair_stats(rows):
    """Pairs of answered seats in the same round: counts of (both wrong, pairs) overall and by
    family relation."""
    out = {"all": [0, 0], "cross": [0, 0], "same": [0, 0]}
    agree_same = [0, 0]
    for seats in by_round(rows).values():
        for i in range(len(seats)):
            for j in range(i + 1, len(seats)):
                a, b = seats[i], seats[j]
                wa, wb = a["answer"] != a["gold"], b["answer"] != b["gold"]
                rel = "same" if a["family"] == b["family"] else "cross"
                for k in ("all", rel):
                    out[k][0] += wa and wb
                    out[k][1] += 1
                if rel == "same":
                    agree_same[0] += a["answer"] == b["answer"]
                    agree_same[1] += 1
    return out, agree_same


def conditional_on_leader(rows):
    """Round-0 validators: P(wrong | leader wrong), P(wrong | leader right)."""
    c = {"lw": [0, 0], "lr": [0, 0]}
    for (tx, rnd), seats in by_round(rows).items():
        if rnd != 0:
            continue
        lead = [s for s in seats if s["role"] == "leader"]
        if not lead:
            continue
        lw = lead[0]["answer"] != lead[0]["gold"]
        for s in seats:
            if s["role"] == "validator":
                k = "lw" if lw else "lr"
                c[k][0] += s["answer"] != s["gold"]
                c[k][1] += 1
    return c


def family_item_matrix(rows):
    """One observation per (item, family): the family's first answered seat (by round, then
    leader first) is wrong or not."""
    first = {}
    for s in sorted(rows, key=lambda s: (s["item"], s["round"], s["role"] != "leader", s["address"])):
        k = (s["item"], s["family"])
        if k not in first:
            first[k] = int(s["answer"] != s["gold"])
    items = sorted({k[0] for k in first})
    fams = sorted({k[1] for k in first})
    return items, fams, first


def fit_irt(items, fams, obs, nodes=40, ridge=0.25):
    """Marginal ML for alpha_f (with a weak ridge toward their mean, so a family seen on a few
    items is not pushed to +-infinity) and sigma."""
    from scipy.optimize import minimize
    gh_x, gh_w = np.polynomial.hermite_e.hermegauss(nodes)
    gh_w = gh_w / gh_w.sum()
    fi = {f: i for i, f in enumerate(fams)}
    per_item = defaultdict(list)
    for (it, f), y in obs.items():
        per_item[it].append((fi[f], y))
    blocks = [(np.array([a for a, _ in v]), np.array([y for _, y in v])) for v in per_item.values()]

    def nll(theta):
        a, ls = theta[:-1], theta[-1]
        s = np.exp(ls)
        tot = 0.0
        for idx, y in blocks:
            lo = a[idx][None, :] + s * gh_x[:, None]
            p = 1 / (1 + np.exp(-lo))
            lik = np.prod(np.where(y[None, :] == 1, p, 1 - p), axis=1)
            tot -= np.log(np.dot(gh_w, lik) + 1e-300)
        return tot + ridge * np.sum((a - a.mean()) ** 2)

    x0 = np.concatenate([np.full(len(fams), -1.5), [0.0]])
    r = minimize(nll, x0, method="L-BFGS-B")
    a, s = r.x[:-1], float(np.exp(r.x[-1]))
    # sigma = 0 refit for a likelihood-ratio comparison
    r0 = minimize(lambda t: nll(np.concatenate([t, [-30.0]])), x0[:-1], method="L-BFGS-B")
    return {"alpha": {f: float(v) for f, v in zip(fams, a)}, "sigma": s,
            "nll": float(r.fun), "nll_sigma0": float(r0.fun), "lr_stat": float(2 * (r0.fun - r.fun)),
            "n_obs": len(obs), "n_items": len(blocks), "converged": bool(r.success)}


def pool_families(seats):
    """Address -> family for the studionet validator pool (family as billed on its seats; the
    most common one if a validator was billed under several)."""
    c = defaultdict(lambda: defaultdict(int))
    for s in seats:
        if s.get("family"):
            c[s["address"]][s["family"]] += 1
    return {a: max(v.items(), key=lambda kv: (kv[1], kv[0]))[0] for a, v in sorted(c.items())}


def calibrate(seats_path, exclude_txs=()):
    """exclude_txs: jury-vs-single's superseded transactions; pilot jobs are dropped too, the
    same filter that study used, so its 26/40 and 16/175 are reproduced exactly."""
    ex = set(exclude_txs)
    seats = [s for s in load_seats(seats_path)
             if s["tx"] not in ex and not str(s.get("job", "")).startswith("pilot")]
    rows = answered(seats)
    n_wrong = sum(s["answer"] != s["gold"] for s in rows)
    p = n_wrong / len(rows)
    pairs, agree_same = pair_stats(rows)
    icc = {k: (v[0] / v[1] - p * p) / (p * (1 - p)) for k, v in pairs.items()}
    cond = conditional_on_leader(rows)
    items, fams, obs = family_item_matrix(answered(seats, ("jury", "solo")))
    irt = fit_irt(items, fams, obs)
    pool = pool_families(seats)
    return {
        "source": "research/jury-vs-single/data/seats.jsonl (copied to data/inputs/)",
        "seats_answered": len(rows), "seats_wrong": n_wrong, "seat_error": p,
        "pairs": {k: {"both_wrong": v[0], "pairs": v[1]} for k, v in pairs.items()},
        "icc_all": icc["all"], "icc_cross_family": icc["cross"], "icc_same_family": icc["same"],
        "same_family_same_answer": {"k": agree_same[0], "n": agree_same[1],
                                    "rate": agree_same[0] / agree_same[1]},
        "p_wrong_given_leader_wrong": {"k": cond["lw"][0], "n": cond["lw"][1], "rate": cond["lw"][0] / cond["lw"][1]},
        "p_wrong_given_leader_right": {"k": cond["lr"][0], "n": cond["lr"][1], "rate": cond["lr"][0] / cond["lr"][1]},
        "family_irt": irt,
        "pool": pool,
        "pool_family_counts": {f: sum(1 for v in pool.values() if v == f) for f in sorted(set(pool.values()))},
    }
