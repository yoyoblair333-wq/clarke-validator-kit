"""Power analysis, run BEFORE the pre-registration was frozen and before any same-family odds ratio by mode was
computed. It uses only the design: for each stratum, how many seats had a same-family leader and how many
did not, and the stratum's overall disagree rate (same and different leaders pooled, so the exposure-outcome
association is never looked at). Disagree votes are then simulated under chosen odds ratios and the
pre-registered tests are applied to each simulated data set.

    python3 -m anchor.power   -> data/power.json
"""
import json
import math
import os
import random

from . import data as D
from . import stats as S

SEED = 20261205
REPS = 2000


def design(rows, mode_set, stratum=D.stratum_contract):
    st = {}
    for r in rows:
        if r["mode"] not in mode_set:
            continue
        x = st.setdefault(stratum(r), [0, 0, 0])
        x[0 if r["same"] else 1] += 1
        x[2] += r["vote"] == "disagree"          # stratum marginal only
    out = []
    for n1, n0, k in st.values():
        if n1 and n0:
            out.append((n1, n0, k / (n1 + n0)))
    return out


def simulate(des, OR, rng):
    tabs = []
    for n1, n0, p in des:
        p = min(max(p, 0.002), 0.998)
        o1 = p / (1 - p) * OR
        p1 = o1 / (1 + o1)
        a = sum(rng.random() < p1 for _ in range(n1))
        c = sum(rng.random() < p for _ in range(n0))
        tabs.append((a, n1 - a, c, n0 - c))
    return S.mh(tabs)


def power_c1(des, OR, alpha, rng):
    hit = 0
    for _ in range(REPS):
        st = simulate(des, OR, rng)
        hit += st["p"] < alpha and st.get("or_mh", 1) < 1
    return hit / REPS


def power_c2(des_b, des_c, or_b, or_c, rng):
    hit = 0
    for _ in range(REPS):
        b, c = simulate(des_b, or_b, rng), simulate(des_c, or_c, rng)
        rt = S.ratio_test(b, c)
        hit += math.isfinite(rt["ratio"]) and rt["ratio"] >= 1.5 and rt["p"] < 0.05
    return hit / REPS


def main():
    rows = D.exposure_rows()
    rng = random.Random(SEED)
    des = {m: design(rows, {m}) for m in ("comparative", "noncomparative", "blind")}
    des["sighted"] = design(rows, {"comparative", "noncomparative"})
    info = {m: {"informative_strata": len(d), "same_family_seats": sum(x[0] for x in d),
                "other_seats": sum(x[1] for x in d)} for m, d in des.items()}
    res = {"seed": SEED, "reps": REPS, "design": info, "c1": {}, "c2": {}}
    for m in ("comparative", "noncomparative", "sighted", "blind"):
        res["c1"][m] = {f"OR={o}": {"alpha_0.0167": power_c1(des[m], o, 0.05 / 3, rng),
                                    "alpha_0.05": power_c1(des[m], o, 0.05, rng)} for o in (0.26, 0.39, 0.55)}
    for label, ob, oc in (("anchoring_adds_half: blind 0.39, comparative 0.26", 0.39, 0.26),
                          ("anchoring_only: blind 1.0, comparative 0.39", 1.0, 0.39),
                          ("strong_anchoring: blind 1.0, comparative 0.20", 1.0, 0.20)):
        res["c2"][label] = {"comparative": power_c2(des["blind"], des["comparative"], ob, oc, rng),
                            "sighted (comparative + noncomparative)": power_c2(des["blind"], des["sighted"], ob, oc, rng)}
    # C3 (live) feasibility: expected number of informative seats per 100 transactions
    res["c3_feasibility_inputs"] = {
        "note": "computed in anchor/analyze.py from gold-labelled rows (wrong leader rate, same-family share)"}
    json.dump(res, open(os.path.join(D.ROOT, "data", "power.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
