"""Offline lazy-validator simulation, run on the real seats with the same detector that is applied
to the real (honest) votes. No malicious validator was run on any network.

Strategies, applied to each real validator's own voting seats (same transactions, same labels):
    honest            the votes the validator actually cast
    always_agree      copy-the-leader: agree on every seat, no fetch, so no witness and no model bill
    skip_q            on each seat, with probability q, skip the work and agree (no witness, no bill);
                      otherwise cast the real vote (q = 0.5, 0.25, 0.1)
    always_disagree   disagree on every seat without working
    coin              agree or disagree at random without working

Detectors (both one-sided count tests at a fixed false-flag budget alpha, honest error rates set
leave-one-validator-out to the exact 95% upper bound measured on all OTHER validators' seats):
    votes             flag if agreements on canaries >= t_c or disagreements on controls >= t_d
                      (alpha split in two). Needs only votes: works on any network.
    witness           flag if voting seats without the correct printed witness >= t_w. Needs the
                      validators' stdout, which Studio keeps and a public chain may not.
"""
import random

from iex import stats

STRATS = ("honest", "always_agree", "skip_0.5", "skip_0.25", "skip_0.1", "always_disagree", "coin")
SEAT_P_BRADBURY = {"median outside validator": 0.0554904, "least-seated tabled validator": 0.0292821}
SEAT_P_SOURCE = "research/canary-transactions/data/summary.json: traffic.profiles_p_scored_seat_per_canary"


def _cast(strat, seat, rng):
    """(vote, witness_ok) a validator following `strat` casts on this seat."""
    if strat == "honest":
        return seat["vote"], bool(seat["witness_ok"])
    if strat == "always_agree":
        return "agree", False
    if strat == "always_disagree":
        return "disagree", False
    if strat == "coin":
        return rng.choice(("agree", "disagree")), False
    q = float(strat.split("_", 1)[1])
    if rng.random() < q:
        return "agree", False
    return seat["vote"], bool(seat["witness_ok"])


def _rates_without(voting, v):
    o = [s for s in voting if s["validator"] != v]
    oc = [s for s in o if s["label"] == "canary"]
    on = [s for s in o if s["label"] == "control"]
    return (stats.cp_upper(sum(s["vote"] == "agree" for s in oc), len(oc)),
            stats.cp_upper(sum(s["vote"] == "disagree" for s in on), len(on)),
            stats.cp_upper(sum(not s["witness_ok"] for s in o), len(o)))


def flag_votes(cast, labels, m_c, m_d, alpha):
    kc = sum(1 for lab in labels if lab == "canary")
    kd = len(labels) - kc
    ac = sum(1 for v, lab in zip(cast, labels) if lab == "canary" and v == "agree")
    dd = sum(1 for v, lab in zip(cast, labels) if lab == "control" and v == "disagree")
    return (kc > 0 and ac >= stats.threshold(kc, m_c, alpha / 2)) or (kd > 0 and dd >= stats.threshold(kd, m_d, alpha / 2))


def flag_witness(wits, m_w, alpha):
    k = len(wits)
    return k > 0 and sum(1 for w in wits if not w) >= stats.threshold(k, m_w, alpha)


def power_curve(m0, alpha, qs=(1.0, 0.5, 0.25, 0.1), kmax=60):
    out = {}
    for q in qs:
        pq = q + (1 - q) * m0
        row = []
        for k in range(1, kmax + 1):
            t = stats.threshold(k, m0, alpha)
            row.append(round(stats.binom_sf(t, k, pq), 6))
        k95 = next((k for k, p in enumerate(row, 1) if p >= 0.95), None)
        out[str(q)] = {"power_by_canary_seats": row, "seats_for_95pct": k95}
    return out


def canaries_needed(p_seat, m0, alpha, q=1.0, target=0.95, nmax=2000):
    """Canaries (in one detection window) for P(flag) >= target, when each canary seats the validator
    with probability p_seat and the threshold adapts to the number of seats it got."""
    pq = q + (1 - q) * m0
    tcache = {}
    for n in range(1, nmax + 1):
        p = 0.0
        for k in range(1, n + 1):
            w = stats.binom_pmf(k, n, p_seat)
            if w < 1e-12 and k > n * p_seat:
                break
            t = tcache.get(k)
            if t is None:
                t = tcache[k] = stats.threshold(k, m0, alpha)
            p += w * stats.binom_sf(t, k, pq)
        if p >= target:
            return n
    return None


def simulate(seats, alpha=0.01, seed=20261204, reps=2000):
    voting = [s for s in seats if s["role"] == "validator" and s["vote"] in ("agree", "disagree")]
    vals = sorted({s["validator"] for s in voting})
    rng = random.Random(seed)
    per_val, agg = {}, {st: {"votes": 0.0, "witness": 0.0} for st in STRATS}
    for v in vals:
        mine = [s for s in voting if s["validator"] == v]
        labels = [s["label"] for s in mine]
        m_c, m_d, m_w = _rates_without(voting, v)
        res = {"canary_seats": labels.count("canary"), "control_seats": labels.count("control"),
               "m_c": round(m_c, 4), "m_d": round(m_d, 4), "m_w": round(m_w, 4)}
        for st in STRATS:
            n = 1 if st in ("honest", "always_agree", "always_disagree") else reps
            fv = fw = 0
            for _ in range(n):
                cast = [_cast(st, s, rng) for s in mine]
                fv += flag_votes([c[0] for c in cast], labels, m_c, m_d, alpha)
                fw += flag_witness([c[1] for c in cast], m_w, alpha)
            res[st] = {"p_flag_votes": round(fv / n, 4), "p_flag_witness": round(fw / n, 4)}
            agg[st]["votes"] += fv / n
            agg[st]["witness"] += fw / n
        per_val[v] = res
    can = [s for s in voting if s["label"] == "canary"]
    m0 = stats.cp_upper(sum(s["vote"] == "agree" for s in can), len(can))
    curve = power_curve(m0, alpha)
    need = {}
    for name, p in SEAT_P_BRADBURY.items():
        for q in (1.0, 0.5):
            need["%s|q=%s" % (name, q)] = canaries_needed(p, m0, alpha, q)
    with_canary = [v for v in vals if per_val[v]["canary_seats"] > 0]
    head = {
        "validators_simulated": len(vals),
        "validators_with_canary_seats": len(with_canary),
        "honest_rate_used_m0": round(m0, 4),
        "flagged_expected": {st: {"votes": round(agg[st]["votes"], 3), "witness": round(agg[st]["witness"], 3)}
                             for st in STRATS},
        "seats_for_95pct": {q: curve[q]["seats_for_95pct"] for q in curve},
        "bradbury_canaries_needed_95pct": need,
        "bradbury_seat_p_source": SEAT_P_SOURCE,
    }
    return {"alpha": alpha, "seed": seed, "reps": reps, "per_validator": per_val, "power_curve": curve,
            "headline": head}
