#!/usr/bin/env python3
"""Size L, F and W against the measured latencies (standard library only, exact arithmetic).

Implements prereg.json "sizing" and the H4 ratio. Writes data/sizing.json and data/sizing.md.
    python3 scripts/sizing.py
"""
import itertools, json, os
from fractions import Fraction

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(HERE, "data", "inputs")
P = json.load(open(os.path.join(HERE, "prereg.json")))
K = P["sizing"]["k"]
TOL = 0.005


def samples():
    aw = json.load(open(os.path.join(INP, "appeal_window_stats.json")))
    brad = [x["appeal_filed_after_acceptance"] for x in aw["validator_appeals"]
            if x["appeal_filed_after_acceptance"] <= 30]
    sn = [x["latency_s"] for x in json.load(open(os.path.join(INP, "studionet_timing.json")))["latencies"]]
    return {"pooled": sorted(brad + sn), "bradbury": sorted(brad), "studionet": sorted(sn), "rpc17": [17]}


def cdf_lt(sample):
    n = len(sample)
    return lambda x: Fraction(sum(1 for d in sample if d < x), n)


def excl(a, G, L, F, W):
    slots = [j for j in range(1, min(F + 1, K) + 1) if (j - 1) * L < W]
    miss, subs, reach = Fraction(1), Fraction(0), Fraction(1)
    for j in slots:
        g = G(min(L, W - (j - 1) * L))
        subs += a * reach
        reach *= (1 - a * g)
    miss = reach
    return miss, subs - (1 - miss)


def cum(a, G, L, F, W):
    n = min(F + 1, K)
    miss = Fraction(1)
    for j in range(1, n + 1):
        if (j - 1) * L < W:
            miss *= (1 - a * G(W - (j - 1) * L))
    subs = Fraction(0)
    for j in range(1, n + 1):
        if (j - 1) * L >= W:
            continue
        p = a
        for i in range(1, j):
            p *= (1 - a * G((j - i) * L))
        subs += p
    return miss, subs - (1 - miss)


def best(fn, a, G, W):
    out = None
    for L in range(1, 31):
        for F in range(0, K):
            m, w = fn(a, G, L, F, W)
            key = (m, w, L, F)
            if out is None or key < out:
                out = key
    return {"missed": float(out[0]), "wasted": float(out[1]), "L": out[2], "F": out[3]}


def wstar(fn, a, G, target):
    for W in range(30, 301):
        ok = [(L, F) for L in range(1, 31) for F in range(0, K) if fn(a, G, L, F, W)[0] <= target]
        if ok:
            L, F = min(ok, key=lambda lf: (fn(a, G, lf[0], lf[1], W)[1], lf[0], lf[1]))
            m, w = fn(a, G, L, F, W)
            return {"W": W, "L": L, "F": F, "missed": float(m), "wasted": float(w),
                    "configs_meeting_target": len(ok)}
    return None


def seed_ratio(M=12, K_el=(3, 4, 5)):
    """H4: exact P(one withholder can make e slot 1) / P(e is slot 1 honestly), N = 2 revealers,
    values uniform on 0..M-1, slot 1 = (seed mod |E|) + 1, withheld counts as 0 (SlotSeed's map)."""
    res = {}
    for k in K_el:
        worst = Fraction(0)
        for e in range(1, k + 1):
            hon = adv = 0
            for h, v in itertools.product(range(M), repeat=2):      # h: honest value, v: adversary's
                if (h + v) % M % k + 1 == e:
                    hon += 1
                if (h + v) % M % k + 1 == e or h % M % k + 1 == e:
                    adv += 1
            worst = max(worst, Fraction(adv, hon))
        res[str(k)] = {"max_ratio": float(worst), "exact": f"{worst.numerator}/{worst.denominator}"}
    return res


def compute():
    S = samples()
    rows = json.load(open(os.path.join(INP, "willingness_k5.json")))["rows"]
    a97 = next(r for r in rows if r["bond_W"] == P["sizing"]["headline_rung_W"])
    a = Fraction(a97["a"]).limit_denominator(10**6)
    full = (1 - a) ** K
    target = full + Fraction(TOL).limit_denominator(10**6)
    out = {"a_97W": float(a), "full_fallback_missed": float(full), "target": float(target), "samples": S}

    # primary table: exclusive rule at W = 30, every (L, F)
    G = cdf_lt(S["pooled"])
    grid = []
    for L in range(1, 31):
        for F in range(0, K):
            me, we = excl(a, G, L, F, 30)
            mc, wc = cum(a, G, L, F, 30)
            grid.append({"L": L, "F": F, "excl_missed": float(me), "excl_wasted": float(we),
                         "cum_missed": float(mc), "cum_wasted": float(wc)})
    out["grid_W30_pooled"] = grid
    out["by_sample"] = {}
    for name, smp in S.items():
        G = cdf_lt(smp)
        out["by_sample"][name] = {
            "excl_best_W30": best(excl, a, G, 30),
            "cum_best_W30": best(cum, a, G, 30),
            "excl_Wstar": wstar(excl, a, G, target),
            "cum_Wstar": wstar(cum, a, G, target),
            "excl_meets_W30": [(r["L"], r["F"]) for r in
                               [{"L": L, "F": F} for L in range(1, 31) for F in range(K)]
                               if excl(a, G, r["L"], r["F"], 30)[0] <= target],
            "cum_meets_W30": [(L, F) for L in range(1, 31) for F in range(K) if cum(a, G, L, F, 30)[0] <= target],
            "excl_W1800_L13_F4": float(excl(a, G, 13, 4, 1800)[0]),
        }
    G = cdf_lt(S["pooled"])
    out["cum_L1to4_F4_pooled"] = {str(L): {"missed": float(cum(a, G, L, 4, 30)[0]), "wasted": float(cum(a, G, L, 4, 30)[1])}
                                  for L in range(1, 6)}
    # every rung, k = 5, pooled sample
    rung = []
    for r in rows:
        ar = Fraction(r["a"]).limit_denominator(10**6)
        fr = (1 - ar) ** K
        tr = fr + Fraction(TOL).limit_denominator(10**6)
        rung.append({"bond_W": r["bond_W"], "a": r["a"], "full_fallback_missed": float(fr),
                     "race_missed": r["race_missed"], "race_redundant": r["race_redundant"],
                     "excl_best_W30": best(excl, ar, G, 30), "excl_Wstar": wstar(excl, ar, G, tr),
                     "cum_L4_F4_W30": {"missed": float(cum(ar, G, 4, 4, 30)[0]), "wasted": float(cum(ar, G, 4, 4, 30)[1])},
                     "cum_meets_W30_L4": cum(ar, G, 4, 4, 30)[0] <= tr})
    out["rungs_pooled"] = rung
    out["H4_seed_ratio"] = seed_ratio()
    b = out["by_sample"]["pooled"]
    out["hypotheses"] = {
        "H1": {"holds": not b["excl_meets_W30"], "best_excl_missed_W30": b["excl_best_W30"]["missed"],
               "prediction_band": [0.10, 0.25],
               "in_band": 0.10 <= b["excl_best_W30"]["missed"] <= 0.25},
        "H2": {"Wstar": b["excl_Wstar"]["W"], "prediction_band": [50, 65],
               "in_band": 50 <= b["excl_Wstar"]["W"] <= 65},
        "H3": {"holds": bool(b["cum_meets_W30"]),
               "L_values_with_F4": sorted(L for L, F in b["cum_meets_W30"] if F == 4),
               "predicted_L": [1, 2, 3, 4]},
        "H4": {"holds": all(v["max_ratio"] <= 2 for v in out["H4_seed_ratio"].values())},
    }
    return out


def table_md(out):
    grid, a, S, target = out["grid_W30_pooled"], out["a_97W"], out["samples"], out["target"]
    md = ["| L (s) | F | exclusive: missed | exclusive: wasted / decision | cumulative: missed | cumulative: wasted / decision |",
          "|---:|---:|---:|---:|---:|---:|"]
    for r in grid:
        if r["F"] == 4 and r["L"] <= 15:
            md.append(f"| {r['L']} | {r['F']} | {100*r['excl_missed']:.2f}% | {r['excl_wasted']:.3f} | "
                      f"{100*r['cum_missed']:.2f}% | {r['cum_wasted']:.3f} |")
    return ("# Sizing at W = 30 s, k = 5, 97W (a = %.4f), pooled latency sample (n = %d), F = 4\n\n"
            "Target: missed <= %.3f%%. Full table (every L and F): `sizing.json`, `grid_W30_pooled`.\n\n"
            % (float(a), len(S["pooled"]), 100 * float(target)) + "\n".join(md) + "\n")


def main():
    out = compute()
    json.dump(out, open(os.path.join(HERE, "data", "sizing.json"), "w"), indent=1)
    open(os.path.join(HERE, "data", "sizing.md"), "w").write(table_md(out))
    print(json.dumps(out["hypotheses"], indent=1))
    for k, v in out["by_sample"].items():
        print(k, "excl best", v["excl_best_W30"], "W*", v["excl_Wstar"], "cum best", v["cum_best_W30"],
              "cum W*", v["cum_Wstar"])
    print("cum L1-5", out["cum_L1to4_F4_pooled"])
    print("H4", out["H4_seed_ratio"])


if __name__ == "__main__":
    main()
