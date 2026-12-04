"""Mine the atlas for findings no single study could show, with multiple-comparison control and a
held-out check.

Protocol (fixed before looking at held-out numbers, applied identically to every test family):
  1. Discovery half = transactions created before 12:00 UTC on Dec 4 (session A); held-out half = after
     (session B). The two sessions were sent by different studies to different contracts.
  2. In the discovery half, each family of tests is corrected with Benjamini-Hochberg; q < 0.05 passes.
  3. Each passing hypothesis is re-tested on the held-out half, Holm-corrected across the passing set;
     it SURVIVES if the held-out effect has the same direction and Holm p < 0.05.
  4. Robustness: the same protocol with a split by study (alternate studies in sorted order).
  Effects are Mantel-Haenszel odds ratios stratified by round (or by contract x family), so every
  comparison is between seats that judged the same transaction or the same contract.

    python -m atlas.analyze   -> data/discoveries.json, data/summary.json, data/disagreement_matrix.csv,
                                 data/slices/*.csv, data/claims.json
"""
import csv
import gzip
import hashlib
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict

from . import stats as S

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
SEED = 20261204
SPLIT_HOUR = 12


def load(data=DATA):
    def rd(name):
        with gzip.open(os.path.join(data, name), "rt") as f:
            return list(csv.DictReader(f))
    return rd("atlas_tx.csv.gz"), rd("atlas_rounds.csv.gz"), rd("atlas_seats.csv.gz")


def num(x):
    if x in (None, ""):
        return None
    try:
        return float(x)
    except ValueError:
        return None


def prepare(tx, rounds, seats):
    T = {t["hash"]: t for t in tx}
    studies = sorted({t["origin_study"] for t in tx})
    half = {s: i % 2 for i, s in enumerate(studies)}
    for s in seats:
        t = T[s["hash"]]
        ts = num(t["created_ts"])
        s["session"] = "A" if ts is not None and (int(ts) % 86400) // 3600 < SPLIT_HOUR else "B"
        s["study_half"] = half[t["origin_study"]]
        s["study"] = t["origin_study"]
        s["contract"] = t["contract"] or "?"
        s["rid"] = s["hash"] + ":" + (s["round_idx"] if s["round_idx"] != "" else "-1")
    leaders = {}
    for s in seats:
        if s["role"] == "leader":
            leaders[s["rid"]] = s
    return T, half, leaders


# ----------------------------------------------------------------------------- test families

def sig(v, n=6):
    """Round to n significant digits (keeps tiny p-values readable instead of 0.0)."""
    return float(f"{v:.{n}g}")


def clean(x):
    """NaN -> None, recursively, so the JSON files are strict JSON."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def strata_tables(rows, stratum, exposed, event):
    """rows -> {stratum: [a, b, c, d]}"""
    tab = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        e, y = exposed(r), event(r)
        t = tab[stratum(r)]
        t[(0 if e else 2) + (0 if y else 1)] += 1
    return tab


def compress(tables):
    """Identical 2x2 strata -> (a, b, c, d, weight). CMH sums are linear in strata, so this is lossless."""
    c = Counter(tuple(t) for t in tables.values())
    return sorted((a, b, c_, d, w) for (a, b, c_, d), w in c.items())


def cmh_w(weighted):
    exp = []
    for a, b, c, d, w in weighted:
        exp += [(a, b, c, d)] * w
    return S.cmh(exp)


def run_family(name, rows, levels, level_of, stratum, event, split_key, splits):
    """One family of hypotheses (one per level), discovery/held-out protocol on one split."""
    a_val, b_val = splits
    out = []
    for L in levels:
        res = {}
        for part, val in (("discovery", a_val), ("held_out", b_val), ("all", None)):
            rr = rows if val is None else [r for r in rows if r[split_key] == val]
            tabs = strata_tables(rr, stratum, lambda r, L=L: level_of(r) == L, event)
            w = compress(tabs)
            st = cmh_w(w)
            res[part] = {k: (sig(v) if isinstance(v, float) and math.isfinite(v) else
                             (str(v) if isinstance(v, float) else v)) for k, v in st.items()}
        out.append({"level": L, **res})
    q = S.bh([o["discovery"]["p"] for o in out])
    for o, qq in zip(out, q):
        o["q_discovery"] = sig(qq)
        o["passes_discovery"] = qq < 0.05
    passing = [o for o in out if o["passes_discovery"]]
    hp = S.holm([o["held_out"]["p"] for o in passing]) if passing else []
    for o in out:
        o["holm_held_out"] = None
        o["survives"] = False
    for o, h in zip(passing, hp):
        o["holm_held_out"] = sig(h)
        d, k = o["discovery"]["or_mh"], o["held_out"]["or_mh"]
        same = isinstance(d, float) and isinstance(k, float) and ((d > 1) == (k > 1))
        o["survives"] = bool(same and h < 0.05)
    return {"family": name, "split": split_key, "tests": len(levels), "passing_discovery": len(passing),
            "surviving": [o["level"] for o in out if o["survives"]], "results": out}


def both_splits(name, rows, levels, level_of, stratum, event):
    s1 = run_family(name, rows, levels, level_of, stratum, event, "session", ("A", "B"))
    s2 = run_family(name, rows, levels, level_of, stratum, event, "study_half", (0, 1))
    robust = sorted(set(s1["surviving"]) & set(s2["surviving"]))
    return {"family": name, "by_session": s1, "by_study": s2, "survives_both_splits": robust}


# ----------------------------------------------------------------------------- correlated timeouts

def timeout_clustering(seats, n_perm=2000, seed=SEED):
    """Do timeouts co-occur in the same round more than each validator's own timeout rate predicts?
    Statistic: rounds with >= 2 timed-out validator seats. Null: shuffle each address's timeout flags
    across the rounds it sat in (keeps every validator's rate and every round's seating)."""
    by_addr = defaultdict(list)
    for s in seats:
        by_addr[s["address"]].append((s["rid"], s["vote"] == "timeout"))

    def stat(assign):
        cnt = Counter()
        for addr, lst in assign.items():
            for rid, y in lst:
                if y:
                    cnt[rid] += 1
        return sum(1 for v in cnt.values() if v >= 2)

    obs = stat(by_addr)
    rng = random.Random(seed)
    ge = 0
    null = []
    for _ in range(n_perm):
        perm = {}
        for addr, lst in by_addr.items():
            ys = [y for _, y in lst]
            rng.shuffle(ys)
            perm[addr] = [(rid, y) for (rid, _), y in zip(lst, ys)]
        v = stat(perm)
        null.append(v)
        ge += v >= obs
    return {"observed_rounds_with_2plus_timeouts": obs, "null_mean": round(sum(null) / len(null), 3),
            "null_p95": S.quantile(null, 0.95), "p_perm": round((ge + 1) / (n_perm + 1), 6), "n_perm": n_perm,
            "timeout_seats": sum(1 for s in seats if s["vote"] == "timeout")}


# ----------------------------------------------------------------------------- main analysis

def analyze(data=DATA):
    tx, rounds, seats = load(data)
    T, half, leaders = prepare(tx, rounds, seats)
    vseats = [s for s in seats if s["role"] == "validator" and s["vote"] and s["address"]]
    dseats = [s for s in vseats if s["vote"] in ("agree", "disagree")]
    addrs = sorted({s["address"] for s in vseats})
    fams = sorted({s["family"] for s in vseats if s["family"]})
    by_round = lambda r: r["rid"]
    fam = {}

    fam["timeout_by_family"] = both_splits("timeout_by_family", [s for s in vseats if s["family"]], fams,
                                           lambda r: r["family"], by_round, lambda r: r["vote"] == "timeout")
    fam["timeout_by_validator"] = both_splits("timeout_by_validator", vseats, addrs, lambda r: r["address"],
                                              by_round, lambda r: r["vote"] == "timeout")
    fam["idle_by_family"] = both_splits("idle_by_family", [s for s in vseats if s["family"]], fams,
                                        lambda r: r["family"], by_round, lambda r: r["vote"] == "idle")
    fam["idle_by_validator"] = both_splits("idle_by_validator", vseats, addrs, lambda r: r["address"],
                                           by_round, lambda r: r["vote"] == "idle")
    fam["disagree_by_validator_family"] = both_splits(
        "disagree_by_validator_family", [s for s in dseats if s["family"]], fams, lambda r: r["family"],
        by_round, lambda r: r["vote"] == "disagree")
    gw = [s for s in vseats if s["provider"]]
    fam["idle_by_gateway"] = both_splits("idle_by_gateway", gw, ["llm-router"], lambda r: r["provider"],
                                         by_round, lambda r: r["vote"] == "idle")
    fam["disagree_by_gateway"] = both_splits("disagree_by_gateway", [s for s in dseats if s["provider"]],
                                             ["llm-router"], lambda r: r["provider"], by_round,
                                             lambda r: r["vote"] == "disagree")
    # same-family affinity: a validator judging a leader of its own model family, within contract x family
    aff = []
    for s in dseats:
        L = leaders.get(s["rid"])
        if L and L["family"] and s["family"]:
            s2 = dict(s)
            s2["same_family"] = "same" if L["family"] == s["family"] else "different"
            s2["leader_family"] = L["family"]
            aff.append(s2)
    fam["same_family_affinity"] = both_splits(
        "same_family_affinity", aff, ["same"], lambda r: r["same_family"],
        lambda r: r["contract"] + "|" + r["family"], lambda r: r["vote"] == "disagree")
    # robustness: leave each same-family family out in turn
    loo = {}
    for f_out in sorted({r["family"] for r in aff if r["same_family"] == "same"}):
        rr = [r for r in aff if r["family"] != f_out]
        st = cmh_w(compress(strata_tables(rr, lambda r: r["contract"] + "|" + r["family"],
                                          lambda r: r["same_family"] == "same", lambda r: r["vote"] == "disagree")))
        loo[f_out] = {"or_mh": sig(st["or_mh"]), "p": sig(st["p"]), "exposed": [st["exposed_events"], st["exposed_n"]]}
    fam["same_family_affinity"]["leave_one_family_out"] = loo
    # leader family: rounds led by family X draw at least one disagree, within contract
    lrows = []
    rv = defaultdict(list)
    for s in dseats:
        rv[s["rid"]].append(s["vote"])
    for rid, L in leaders.items():
        if rid in rv and L["family"]:
            lrows.append({"rid": rid, "family": L["family"], "contract": L["contract"],
                          "session": L["session"], "study_half": L["study_half"],
                          "any_disagree": "disagree" in rv[rid]})
    fam["leader_family_draws_disagree"] = both_splits(
        "leader_family_draws_disagree", lrows, sorted({r["family"] for r in lrows}), lambda r: r["family"],
        lambda r: r["contract"], lambda r: r["any_disagree"])
    # time of day: session B vs A, within validator (address), for timeouts: only the study split can hold it out
    tod = run_family("timeout_evening_vs_morning", vseats, ["B"], lambda r: r["session"], lambda r: r["address"],
                     lambda r: r["vote"] == "timeout", "study_half", (0, 1))
    fam["timeout_time_of_day"] = {"family": "timeout_time_of_day", "by_study": tod,
                                  "survives_both_splits": tod["surviving"],
                                  "note": "session is the exposure, so only the study split can hold it out"}

    # ---- 95% intervals that respect clustering: resample whole transactions (1,000 times, seeded)
    def boot(rows, stratum, exposed, event, reps=1000, seed=SEED):
        by_tx = defaultdict(list)
        for r in rows:
            by_tx[r["hash"]].append(r)
        keys = sorted(by_tx)
        rng = random.Random(seed)
        ors = []
        for _ in range(reps):
            pick_ = [by_tx[keys[rng.randrange(len(keys))]] for _ in keys]
            st = cmh_w(compress(strata_tables([r for grp in pick_ for r in grp], stratum, exposed, event)))
            if isinstance(st["or_mh"], float) and math.isfinite(st["or_mh"]) and st["or_mh"] > 0:
                ors.append(st["or_mh"])
        return [sig(S.quantile(ors, 0.025), 4), sig(S.quantile(ors, 0.975), 4)] if ors else None
    bootstrap = {
        "same_family_affinity:same": boot(aff, lambda r: r["contract"] + "|" + r["family"],
                                          lambda r: r["same_family"] == "same", lambda r: r["vote"] == "disagree"),
        "timeout_by_family:claude-sonnet-5.5": boot([s for s in vseats if s["family"]], by_round,
                                                    lambda r: r["family"] == "claude-sonnet-5.5", lambda r: r["vote"] == "timeout"),
        "idle_by_gateway:llm-router": boot(gw, by_round, lambda r: r["provider"] == "llm-router", lambda r: r["vote"] == "idle"),
        "idle_by_family:grok-4.3": boot([s for s in vseats if s["family"]], by_round,
                                        lambda r: r["family"] == "grok-4.3", lambda r: r["vote"] == "idle"),
    }

    # ---- counter-argument checks for same-family affinity
    # (a) natural experiment: the SAME transaction judged by leaders of different families in different rounds
    #     (strata = transaction x validator family: prompt, contract and inputs are identical)
    nat_rows = [r for r in aff if T[r["hash"]]["n_rounds"] not in ("", "1", "1.0")]
    nat = cmh_w(compress(strata_tables(nat_rows, lambda r: r["hash"] + "|" + r["family"],
                                       lambda r: r["same_family"] == "same", lambda r: r["vote"] == "disagree")))
    # (b) is the leader drawn independently of family? Under a uniform draw among the five seated members, the
    #     expected number of (validator, same-family leader) pairs follows from each round's seating alone.
    members = defaultdict(list)
    for s_ in seats:
        if s_["role"] in ("leader", "validator") and s_["family"] and s_["address"]:
            members[s_["rid"]].append(s_)
    obs_pairs = exp_pairs = 0.0
    n_rounds_chk = 0
    for rid, ms in members.items():
        lead = [m for m in ms if m["role"] == "leader"]
        vals = [m for m in ms if m["role"] == "validator"]
        if len(lead) != 1 or len(vals) != 4:
            continue
        n_rounds_chk += 1
        obs_pairs += sum(1 for v in vals if v["family"] == lead[0]["family"])
        allm = lead + vals
        # leader uniform among the 5; the other 4 are its validators
        exp_pairs += sum(sum(1 for o in allm if o is not c and o["family"] == c["family"]) for c in allm) / 5.0
    counter = {"within_transaction": {k: (sig(v) if isinstance(v, float) and math.isfinite(v) else v) for k, v in nat.items()},
               "within_transaction_transactions": len({r["hash"] for r in nat_rows}),
               "leader_draw_check": {"rounds": n_rounds_chk, "observed_same_family_pairs": int(obs_pairs),
                                     "expected_if_uniform": round(exp_pairs, 2),
                                     "ratio": round(obs_pairs / exp_pairs, 4) if exp_pairs else None}}

    # ---- disagreement matrix (descriptive; the tested part is the diagonal, above)
    mat = defaultdict(lambda: [0, 0])
    for r in aff:
        mat[(r["leader_family"], r["family"])][0] += r["vote"] == "disagree"
        mat[(r["leader_family"], r["family"])][1] += 1
    with open(os.path.join(data, "disagreement_matrix.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["leader_family", "validator_family", "disagree", "votes", "share"])
        for (lf, vf), (d, n) in sorted(mat.items()):
            w.writerow([lf, vf, d, n, f"{d / n:.4f}"])

    # ---- correlated timeouts beyond each validator's own rate (and held out: each session on its own)
    clus = timeout_clustering(vseats)
    clus["by_session"] = {ses: timeout_clustering([s for s in vseats if s["session"] == ses], n_perm=1000)
                          for ses in ("A", "B")}
    clus["survives"] = bool(clus["p_perm"] < 0.05 and all(v["p_perm"] < 0.05 for v in clus["by_session"].values()))

    # ---- early-quorum cancellation: complete final rounds of 1-round accepted transactions
    full = defaultdict(list)
    for s in seats:
        if s["role"] in ("validator", "leader_check") and s["vote"]:
            full[s["rid"]].append(s)
    eq_rows = []
    for rid, ss in full.items():
        t = T[rid.split(":")[0]]
        if len(ss) == 5 and t["n_rounds"] in ("1", "1.0") and t["result_name"] == "MAJORITY_AGREE":
            c = Counter(x["vote"] for x in ss)
            eq_rows.append({"session": ss[0]["session"], "idle": c.get("idle", 0)})
    def eq_stats(rows):
        n = len(rows)
        k2 = sum(1 for r in rows if r["idle"] == 2)
        k0 = sum(1 for r in rows if r["idle"] == 0)
        lo, hi = S.wilson(k2, n)
        return {"rounds": n, "exactly_two_cancelled": k2, "share_two": round(k2 / n, 4) if n else None,
                "wilson95": [round(lo, 4), round(hi, 4)], "none_cancelled": k0,
                "idle_hist": dict(sorted(Counter(r["idle"] for r in rows).items()))}
    early = {"all": eq_stats(eq_rows), "session_A": eq_stats([r for r in eq_rows if r["session"] == "A"]),
             "session_B": eq_stats([r for r in eq_rows if r["session"] == "B"])}
    a, b = early["session_A"], early["session_B"]
    early["held_out_consistent"] = bool(b["wilson95"][0] <= a["share_two"] <= b["wilson95"][1]
                                        or a["wilson95"][0] <= b["share_two"] <= a["wilson95"][1])

    # ---- rounds vs rotations (deterministic invariant)
    rr = [t for t in tx if t["n_rounds"] and t["rotation_count"]]
    eq = [t for t in rr if int(float(t["n_rounds"])) - 1 == int(float(t["rotation_count"]))]
    exc = [t for t in rr if t not in eq]
    rot = {"with_both_fields": len(rr), "rotation_equals_rounds_minus_1": len(eq),
           "exceptions": [{"hash": t["hash"], "study": t["origin_study"], "n_rounds": t["n_rounds"],
                           "rotation_count": t["rotation_count"], "appealed": t["appealed"],
                           "result_name": t["result_name"]} for t in exc],
           "rounds_hist": dict(sorted(Counter(int(float(t["n_rounds"])) for t in rr).items())),
           "four_round_results": dict(Counter(t["result_name"] for t in rr if int(float(t["n_rounds"])) == 4))}

    # ---- cost per verdict (tokens from per-seat token bills)
    tok = defaultdict(lambda: [0, 0, 0])
    for s in seats:
        ti, to = num(s["tokens_in"]), num(s["tokens_out"])
        if ti is not None or to is not None:
            tok[s["hash"]][0] += int(ti or 0)
            tok[s["hash"]][1] += int(to or 0)
            tok[s["hash"]][2] += 1 if (ti or 0) + (to or 0) > 0 else 0
    cost_rows = []
    for h, (ti, to, calls) in tok.items():
        t = T[h]
        if calls and t["n_rounds"] and t["result_name"]:
            cost_rows.append({"hash": h, "tokens": ti + to, "calls": calls, "rounds": int(float(t["n_rounds"])),
                              "session": "A" if (int(num(t["created_ts"])) % 86400) // 3600 < SPLIT_HOUR else "B",
                              "decided": t["result_name"] in ("MAJORITY_AGREE", "MAJORITY_DISAGREE"),
                              "consumed": num(t["execution_consumed"])})
    def qs(v):
        return {"n": len(v), "p10": S.quantile(v, .1), "median": S.quantile(v, .5), "p90": S.quantile(v, .9),
                "max": max(v) if v else None}
    cost = {"transactions_with_token_bills": len(cost_rows),
            "tokens_per_verdict": qs([r["tokens"] for r in cost_rows if r["decided"]]),
            "llm_calls_per_verdict": qs([r["calls"] for r in cost_rows if r["decided"]]),
            "tokens_by_rounds": {k: qs([r["tokens"] for r in cost_rows if r["rounds"] == k]) for k in (1, 2, 3, 4)},
            "execution_consumed_by_rounds": {k: qs([r["consumed"] for r in cost_rows if r["rounds"] == k
                                                    and r["consumed"] is not None]) for k in (1, 4)}}
    m1A = S.quantile([r["tokens"] for r in cost_rows if r["rounds"] == 1 and r["session"] == "A"], .5)
    m4A = S.quantile([r["tokens"] for r in cost_rows if r["rounds"] == 4 and r["session"] == "A"], .5)
    m1B = S.quantile([r["tokens"] for r in cost_rows if r["rounds"] == 1 and r["session"] == "B"], .5)
    m4B = S.quantile([r["tokens"] for r in cost_rows if r["rounds"] == 4 and r["session"] == "B"], .5)
    cost["median_ratio_4_vs_1_round"] = {"session_A": round(m4A / m1A, 3) if m1A else None,
                                         "session_B": round(m4B / m1B, 3) if m1B else None}

    # ---- model mix: is each validator's configured model stable, and do bills match the label?
    labels = defaultdict(set)
    for s in seats:
        if s["address"] and s["configured_model"]:
            labels[s["address"]].add(s["family"])
    billed = [s for s in seats if s["billed_family"] and s["family"]]
    mism = [s for s in billed if s["billed_family"] != s["family"]]
    borrowed = [s for s in seats if s["borrowed"] not in ("", None)]
    mix = {"validators": len(labels), "validators_with_one_family_all_day": sum(1 for v in labels.values() if len(v) == 1),
           "seats_with_token_bill_and_label": len(billed), "bill_family_differs_from_label": len(mism),
           "mismatches": dict(Counter(f"{s['family']} -> {s['billed_family']}" for s in mism)),
           "seats_with_bill_node": len(borrowed),
           "bill_node_differs_from_seat": sum(1 for s in borrowed if s["borrowed"] in ("1", 1)),
           "family_seat_share_by_session": {
               ses: {f: round(sum(1 for s in vseats if s["session"] == ses and s["family"] == f) /
                              max(1, sum(1 for s in vseats if s["session"] == ses and s["family"])), 4)
                     for f in fams} for ses in ("A", "B")}}
    return {"families": fam, "timeout_clustering": clus, "bootstrap": bootstrap, "counter_checks": counter, "early_quorum": early, "rotations": rot,
            "cost": cost, "model_mix": mix, "n": {"tx": len(tx), "rounds": len(rounds), "seats": len(seats),
                                                   "validator_vote_seats": len(vseats),
                                                   "agree_disagree_seats": len(dseats),
                                                   "affinity_seats": len(aff), "leader_rounds": len(lrows)},
            "_rows": {"vseats": vseats, "dseats": dseats, "aff": aff}}


# ----------------------------------------------------------------------------- slices and claims

def slice_text(weighted, kind="cmh"):
    lines = ["a,b,c,d,w"] + [f"{a},{b},{c},{d},{w}" for a, b, c, d, w in weighted]
    return "\n".join(lines) + "\n"


def make_slices(res, data=DATA):
    rows = res["_rows"]
    out = {}

    def add(key, rws, stratum, exposed, event):
        w = compress(strata_tables(rws, stratum, exposed, event))
        txt = slice_text(w)
        p = os.path.join(data, "slices", key + ".csv")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="") as f:
            f.write(txt)
        out[key] = {"path": "data/slices/" + key + ".csv", "sha256": hashlib.sha256(txt.encode()).hexdigest(),
                    "bytes": len(txt.encode()), "strata_rows": len(w), "stats": cmh_w(w)}
    add("same_family_affinity", rows["aff"], lambda r: r["contract"] + "|" + r["family"],
        lambda r: r["same_family"] == "same", lambda r: r["vote"] == "disagree")
    add("timeout_claude_sonnet", [s for s in rows["vseats"] if s["family"]], lambda r: r["rid"],
        lambda r: r["family"] == "claude-sonnet-5.5", lambda r: r["vote"] == "timeout")
    add("idle_router", [s for s in rows["vseats"] if s["provider"]], lambda r: r["rid"],
        lambda r: r["provider"] == "llm-router", lambda r: r["vote"] == "idle")
    add("idle_grok", [s for s in rows["vseats"] if s["family"]], lambda r: r["rid"],
        lambda r: r["family"] == "grok-4.3", lambda r: r["vote"] == "idle")
    # the family with the highest raw disagree share: does it still stand out within the same rounds?
    ds = [s for s in rows["dseats"] if s["family"]]
    raw = Counter(s["family"] for s in ds if s["vote"] == "disagree")
    tot = Counter(s["family"] for s in ds)
    top = max(sorted(tot), key=lambda f: raw[f] / tot[f])
    add("disagree_top_raw_family", ds, lambda r: r["rid"], lambda r: r["family"] == top,
        lambda r: r["vote"] == "disagree")
    out["disagree_top_raw_family"]["family"] = top
    out["disagree_top_raw_family"]["raw_share_range"] = [round(min(raw[f] / tot[f] for f in tot), 4),
                                                         round(max(raw[f] / tot[f] for f in tot), 4)]
    return out


def onchain_summary(data=DATA):
    """Outcome of the live certification run, if it happened (data/live_run.json + data/history.json)."""
    p = os.path.join(data, "live_run.json")
    if not os.path.exists(p):
        return None
    run = json.load(open(p))
    claims = {c["id"]: c for c in json.load(open(os.path.join(data, "claims.json")))["claims"]}
    hist = {}
    hp = os.path.join(data, "history.json")
    if os.path.exists(hp):
        hist = {t["run_id"]: t for t in json.load(open(hp))["transactions"]}
    rows = []
    for st in run["steps"]:
        if st.get("method") != "certify":
            continue
        r = st.get("returned") if isinstance(st.get("returned"), dict) else {}
        c = claims[st["claim_id"]]
        h = hist.get(st["run_id"], {})
        rows.append({"run_id": st["run_id"], "claim_id": st["claim_id"], "kind": st["kind"], "truth": c["truth"],
                     "tx": st["tx"], "result": st.get("result"), "rotations": st.get("rotations"),
                     "rounds": h.get("rounds_count"), "gate": r.get("gate"), "faithful": r.get("faithful"),
                     "claim_direction": r.get("claim_direction"), "certified": r.get("certified"),
                     "or_mh": (r.get("stats") or {}).get("or_mh"), "p": (r.get("stats") or {}).get("p"),
                     "share": (r.get("stats") or {}).get("share"),
                     "slice_sha_onchain_matches": r.get("slice_sha256") == c["slice_sha256"] if r else None,
                     "votes": sorted((st.get("votes") or {}).values())})
    main_rows = [x for x in rows if x["kind"] == "claim"]
    true_rows = [x for x in main_rows if x["truth"]]
    false_rows = [x for x in main_rows if not x["truth"]]
    rep = {x["claim_id"]: x for x in rows if x["kind"] == "repeat"}
    first = {x["claim_id"]: x for x in main_rows}
    # recommended stricter rule: also require the sentence's direction (as the models read it) to equal the
    # direction the contract computed; applied offline to the stored records
    for x in rows:
        st = next((s for s in run["steps"] if s.get("run_id") == x["run_id"]), {})
        r = st.get("returned") if isinstance(st.get("returned"), dict) else {}
        x["expected_direction"] = r.get("expected_direction")
        x["certified_strict"] = bool(r.get("certified") is True and r.get("claim_direction") == r.get("expected_direction"))
    strict_changed = [x["run_id"] for x in rows if x["certified_strict"] != bool(x["certified"])]
    return {"strict_rule_changes": strict_changed,
            "true_certified_strict": sum(1 for x in main_rows if x["truth"] and x["certified_strict"]),
            "contract": run.get("contract"), "transactions_sent": sum(1 for s in run["steps"] if s.get("tx")),
            "claims": rows, "true_claims": len(true_rows),
            "true_certified": sum(1 for x in true_rows if x["certified"] is True),
            "false_controls": len(false_rows),
            "false_rejected": sum(1 for x in false_rows if x["certified"] is False and x["result"] == "MAJORITY_AGREE"),
            "majority_agree": sum(1 for x in main_rows if x["result"] == "MAJORITY_AGREE"),
            "repeats_same_outcome": sum(1 for k, v in rep.items() if k in first and v["certified"] == first[k]["certified"]),
            "repeats": len(rep), "slices_hash_match": sum(1 for x in rows if x["slice_sha_onchain_matches"])}


def write_summary(res, sl, data=DATA):
    f = res["families"]

    def pick(fam, level, split="by_session"):
        o = next(x for x in f[fam][split]["results"] if x["level"] == level)
        return {"or_all": o["all"]["or_mh"], "p_all": o["all"]["p"],
                "exposed": [o["all"]["exposed_events"], o["all"]["exposed_n"]],
                "rest": [o["all"]["unexposed_events"], o["all"]["unexposed_n"]],
                "or_ci95": [o["all"]["ci95_low"], o["all"]["ci95_high"]],
                "or_ci95_cluster_bootstrap": res["bootstrap"].get(fam + ":" + level),
                "exposed_rate": sig(o["all"]["exposed_events"] / o["all"]["exposed_n"], 4),
                "exposed_rate_ci95": [sig(x, 4) for x in S.wilson(o["all"]["exposed_events"], o["all"]["exposed_n"])],
                "rest_rate": sig(o["all"]["unexposed_events"] / o["all"]["unexposed_n"], 4),
                "rest_rate_ci95": [sig(x, 4) for x in S.wilson(o["all"]["unexposed_events"], o["all"]["unexposed_n"])],
                "or_discovery_session_A": o["discovery"]["or_mh"], "or_held_out_session_B": o["held_out"]["or_mh"],
                "or_held_out_session_B_ci95": [o["held_out"]["ci95_low"], o["held_out"]["ci95_high"]],
                "p_held_out_session_B": o["held_out"]["p"],
                "p_held_out_study_split": next(x for x in f[fam]["by_study"]["results"] if x["level"] == level)["held_out"]["p"],
                "holm_p_held_out_session": o["holm_held_out"],
                "or_held_out_study_split": next(x for x in f[fam]["by_study"]["results"] if x["level"] == level)["held_out"]["or_mh"],
                "survives_both_splits": level in f[fam]["survives_both_splits"]}
    tx, rounds, seats = load(data)
    ts = sorted(float(t["created_ts"]) for t in tx if t["created_ts"])
    import datetime as _dt
    iso = lambda x: _dt.datetime.fromtimestamp(x, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = json.load(open(os.path.join(data, "inputs.json")))
    tested = sum(v.get("by_session", v.get("by_study"))["tests"] for v in f.values())
    surv = {k: v["survives_both_splits"] for k, v in f.items()}
    top = sl["disagree_top_raw_family"]
    summary = {
        "kit_commit": meta["kit_commit"], "transactions": len(tx), "rounds": len(rounds), "seats": len(seats),
        "origin_studies": len({t["origin_study"] for t in tx}), "input_files": len(meta["inputs"]),
        "hashes_seen": meta["hashes_seen"], "validators": len(meta["studio_validators"]),
        "time_span_utc": [iso(ts[0]), iso(ts[-1])],
        "transactions_with_per_seat_data": sum(1 for t in tx if t["kind"] in ("raw_history", "compact_rounds", "seat_rows")),
        "hypotheses_tested": tested, "test_families": len(f),
        "surviving_by_family": surv,
        "surviving_count": sum(len(v) for v in surv.values()),
        "same_family_affinity": dict(pick("same_family_affinity", "same"),
                                     leave_one_family_out=f["same_family_affinity"]["leave_one_family_out"]),
        "transactions_in_several_studies": sum(1 for t in tx if "|" in t["studies"]),
        "claude_sonnet_timeouts": pick("timeout_by_family", "claude-sonnet-5.5"),
        "router_cancelled": pick("idle_by_gateway", "llm-router"),
        "grok_cancelled": pick("idle_by_family", "grok-4.3"),
        "validators_with_unusual_cancellation": len(surv["idle_by_validator"]),
        "family_disagree_differences_surviving": len(surv["disagree_by_validator_family"]),
        "family_disagree_raw_share_range": top["raw_share_range"],
        "top_raw_disagree_family": top["family"], "top_raw_disagree_within_round": {
            "or": round(top["stats"]["or_mh"], 4), "p": round(top["stats"]["p"], 4),
            "exposed": [top["stats"]["exposed_events"], top["stats"]["exposed_n"]]},
        "timeout_clustering": {k: res["timeout_clustering"][k] for k in (
            "observed_rounds_with_2plus_timeouts", "null_mean", "p_perm", "timeout_seats", "survives")},
        "early_quorum": res["early_quorum"]["all"], "early_quorum_held_out_consistent": res["early_quorum"]["held_out_consistent"],
        "rotations": {k: v for k, v in res["rotations"].items() if k != "exceptions"},
        "tokens_per_verdict": res["cost"]["tokens_per_verdict"],
        "llm_calls_per_verdict": res["cost"]["llm_calls_per_verdict"],
        "median_tokens_ratio_4_vs_1_round": res["cost"]["median_ratio_4_vs_1_round"],
        "model_mix": {k: v for k, v in res["model_mix"].items() if k != "family_seat_share_by_session"},
        "onchain": onchain_summary(data),
        "counter_checks": res["counter_checks"],
        "data_scope": "one UTC day (2026-12-04) on studionet only",
    }
    with open(os.path.join(data, "summary.json"), "w") as fo:
        json.dump(clean(summary), fo, indent=1, sort_keys=True, default=str)
    return summary


def main():
    res = analyze()
    sl = make_slices(res)
    pub = {k: v for k, v in res.items() if k != "_rows"}
    pub["slices"] = {k: {kk: vv for kk, vv in v.items()} for k, v in sl.items()}
    with open(os.path.join(DATA, "discoveries.json"), "w") as f:
        json.dump(clean(pub), f, indent=1, sort_keys=True, default=str)
    write_summary(res, sl)
    for k, v in res["families"].items():
        print(f"{k:34s} survives both splits: {v['survives_both_splits']}")
    print("timeout clustering", res["timeout_clustering"])
    print("early quorum", res["early_quorum"]["all"], res["early_quorum"]["held_out_consistent"])
    print("rotations", {k: v for k, v in res["rotations"].items() if k != "exceptions"})
    print("cost", res["cost"]["tokens_per_verdict"], res["cost"]["median_ratio_4_vs_1_round"])
    print("mix", {k: v for k, v in res["model_mix"].items() if k != "family_seat_share_by_session"})
    for k, v in sl.items():
        print(k, v["strata_rows"], v["bytes"], {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v["stats"].items()})


if __name__ == "__main__":
    sys.exit(main())
