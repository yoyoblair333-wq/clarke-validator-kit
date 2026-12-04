"""Part A: what the saved Bradbury aggregates already say (no round-level data needed).

Everything here is computed from files earlier studies saved; validators are reported only as
anonymous ranks. Names are used in memory to join files and never written out."""
from __future__ import annotations

from collections import Counter

import numpy as np
from scipy.stats import spearmanr

from .inputs import HERE, load_csv, load_json, write_csv
from .model import binom_sf, pivot_from_disagree_counts, pivot_upper_bound_rounds

DATA = HERE / "data"


def _fmt_p(p):
    return "<1e-300" if p == 0 else f"{p:.3g}"


def holm(pvals):
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj


def commit_lastness():
    """Who commits last (consensus-timing measured it; we re-test and anonymise it)."""
    ct = load_json("consensus_timing")
    lt = ct["last_to_commit"]
    single, rounds_all = ct["rounds_with_single_last_committer"]
    even = 0.2 * single / rounds_all          # 20% less the rounds with a tie for last
    listed = [("high", r) for r in lt["highest_last"]] + [("low", r) for r in lt["lowest_last"]]
    m_tests = 46                               # validators with >= 150 rounds in that study
    rel = {r[0]: r for r in load_json("reliability")["rows"]}
    vals = {r["name"]: r["validator_wallet"].lower() for r in load_csv("validators_csv") if r["network"] == "bradbury"}
    slash_by_prefix = Counter()
    for r in load_csv("slashes"):
        if r["network"] == "B":
            slash_by_prefix[r["validator_prefix"].lower()] += int(r["strikes"])
    rows = []
    for side, (name, n, last_pct, first_pct) in listed:
        k = round(n * last_pct / 100)
        p_hi = binom_sf(k, n, even)
        p_lo = 1 - binom_sf(k + 1, n, even)
        rel_row = rel.get(name)
        wallet = vals.get(name, "")
        strikes = slash_by_prefix.get(wallet[2:12], 0) if wallet else None
        rows.append({"side": side, "rounds": n, "last_pct": last_pct, "first_pct": first_pct,
                     "p_two_sided": min(1.0, 2 * min(p_hi, p_lo)),
                     "timeout_excess_pts": rel_row[6] if rel_row else None,
                     "timeouts": rel_row[2] if rel_row else None,
                     "idleness_strikes": strikes})
    rows.sort(key=lambda r: -r["last_pct"])
    p_adj = holm(np.array([r["p_two_sided"] for r in rows] + [1.0] * (m_tests - len(rows))))[: len(rows)]
    out = []
    for i, (r, pa) in enumerate(zip(rows, p_adj)):
        r["rank"] = f"C{i + 1:02d}" if r["side"] == "high" else f"C{m_tests - len(rows) + i + 1:02d}"
        r["p_holm"] = float(pa)
        out.append(r)
    write_csv(DATA / "commit_lastness_ranked.csv",
              ["rank", "rounds", "alone_last_pct", "alone_first_pct", "even_share_pct", "p_two_sided", "p_holm_46",
               "timeouts_in_5seat_rounds", "timeout_excess_pts", "idleness_strikes"],
              [[r["rank"], r["rounds"], r["last_pct"], r["first_pct"], round(100 * even, 1),
                _fmt_p(r["p_two_sided"]), _fmt_p(r["p_holm"]), r["timeouts"], r["timeout_excess_pts"],
                r["idleness_strikes"]] for r in out])
    # Is committing last associated with penalties?  (descriptive; the 20 are the extremes)
    joined = [r for r in out if r["timeout_excess_pts"] is not None]
    rho_t, p_t = spearmanr([r["last_pct"] for r in joined], [r["timeout_excess_pts"] for r in joined])
    sj = [r for r in out if r["idleness_strikes"] is not None]
    rho_s, p_s = spearmanr([r["last_pct"] for r in sj], [r["idleness_strikes"] for r in sj])
    hi = [r for r in out if r["side"] == "high"]
    lo = [r for r in out if r["side"] == "low"]
    return {
        "source": "consensus-timing/data/stats.json (last_to_commit), ordinary Bradbury rounds",
        "rounds": rounds_all, "rounds_with_single_last": single, "even_share": even,
        "validators_tested_in_source": m_tests, "listed": len(out),
        "significant_holm_high": sum(r["p_holm"] < 0.05 for r in hi),
        "significant_holm_low": sum(r["p_holm"] < 0.05 for r in lo),
        "top_last_pct": hi[0]["last_pct"], "top_rounds": hi[0]["rounds"],
        "developer_run": lt["genlayer_labs_validators"], "independent": lt["other_validators"],
        "leader_is_last_pct": lt["leader_is_last_pct"],
        "mixed_committees_last_is_independent": ct["mixed_committees_last_committer_is_outside"]["all"],
        "penalties": {
            "spearman_last_vs_timeout_excess": [float(rho_t), float(p_t), len(joined)],
            "spearman_last_vs_idleness_strikes": [float(rho_s), float(p_s), len(sj)],
            "strikes_high_group": sum(r["idleness_strikes"] or 0 for r in hi),
            "strikes_low_group": sum(r["idleness_strikes"] or 0 for r in lo),
            "timeouts_high_group": sum(r["timeouts"] or 0 for r in hi if r["timeouts"] is not None),
            "timeouts_low_group": sum(r["timeouts"] or 0 for r in lo if r["timeouts"] is not None),
            "note": "The 20 validators are the 10 most-often-last and 10 least-often-last of 46, so "
                    "correlations over them are inflated by selection on the extremes; descriptive only.",
        },
    }


def pivotality():
    vi = load_json("vote_independence")
    res = {}
    for net in ("bradbury", "d3"):
        s = vi[net]
        dk = s["disagree"]["rounds_by_count_0_to_5"]
        tk = s["timeout"]["rounds_by_count_0_to_5"]
        rounds = s["rounds"]
        lower = pivot_from_disagree_counts(dk)
        upper = pivot_upper_bound_rounds(dk, tk, s["splits"]["with_timeouts"])
        res[net] = {"rounds": rounds, "pivotal_expected_lower": lower, "pivotal_rounds_upper": upper,
                    "pivotal_share_lower": lower / rounds, "pivotal_share_upper": upper / rounds,
                    "decided_before_last_reveal_at_least": 1 - upper / rounds,
                    "disagree_counts": dk, "timeout_counts": tk,
                    "contested_with_timeouts": s["splits"]["with_timeouts"]}
    write_csv(DATA / "pivotality.csv",
              ["network", "five_seat_rounds", "pivotal_lower_expected", "pivotal_upper_bound",
               "pivotal_share_lower_pct", "pivotal_share_upper_pct"],
              [[k, v["rounds"], round(v["pivotal_expected_lower"], 1), v["pivotal_rounds_upper"],
                round(100 * v["pivotal_share_lower"], 2), round(100 * v["pivotal_share_upper"], 2)]
               for k, v in res.items()])
    return res


def unrevealed(piv):
    fh = load_json("full_history")
    out = {}
    for net, key in (("bradbury", "bradbury"), ("d3", "d3")):
        s = fh[key]
        miss = s["commits"] - s["reveals"]
        up = piv[net]["pivotal_share_upper"]
        out[net] = {"commits": s["commits"], "reveals": s["reveals"], "unrevealed": miss,
                    "share": miss / s["commits"], "validators_with_unrevealed": s["validators_with_unrevealed"],
                    "expected_in_pivotal_rounds_if_random_upper": miss * up}
    return out


def phases():
    ct = load_json("consensus_timing")
    b = ct["blocks"]
    return {"proposed_to_all_committed_blocks": b["proposed_to_all_committed"],
            "all_committed_to_last_reveal_blocks": b["all_committed_to_last_reveal"],
            "proposed_to_each_commit_blocks": b["proposed_to_each_commit"],
            "submit_to_accepted_seconds": ct["seconds"]["submit_to_accepted"]}


def dissent_order():
    """Commit order vs dissent, from speed-vs-dissent (cited, plus the within-validator file)."""
    rows = load_csv("within_bradbury")
    diffs = [float(r["diff"]) for r in rows]
    return {"source": "speed-vs-dissent README and data/within_bradbury.csv",
            "mean_position_dissent": 0.587, "mean_position_agree": 0.462, "permutation_p": 0.0005,
            "lone_dissenter_committed_last": [22, 54], "validators_later_when_dissenting": [sum(d > 0 for d in diffs), len(diffs)]}


def leaders():
    j = load_json("jury_summary")
    fh = load_json("full_history")["bradbury"]
    ct = load_json("consensus_timing")["transactions"]
    return {"source": "jury-fairness/data/summary.json and full-history",
            "leader_uniform_within_committee": {"X": j["leaders"]["X"], "df": j["leaders"]["df"],
                                                "p_mc": j["leaders"]["p_mc"], "validators": j["leaders"]["validators"],
                                                "first_leaders": j["leaders"]["first_leaders"]},
            "activator_uniform": {"X": j["activators"]["X_uniform"], "p": j["activators"]["p_uniform_mc"],
                                  "activations": j["activators"]["activations"]},
            "leader_timeouts": fh["leader_timeouts"], "leader_rotations": fh["leader_rotations"],
            "validator_replacements": fh["validator_replacements"],
            "transactions_with_activator_replaced": ct["other_with_activator_replaced"],
            "transactions": fh["txs"]}


def run():
    piv = pivotality()
    return {"commit_lastness": commit_lastness(), "pivotality": piv, "unrevealed": unrevealed(piv),
            "phases": phases(), "dissent_order": dissent_order(), "leaders": leaders()}
