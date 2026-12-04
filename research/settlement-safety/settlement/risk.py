"""Survival of accepted (and 'no result') verdicts on Bradbury, and the residual risk left after waiting.

Vocabulary
  verdict      the decided outcome of a GenLayer transaction (Accepted, or a 'no result' decision:
               LeaderTimeout / Undetermined).
  challenged   an AppealStarted event on the transaction. Visible on chain the moment it happens.
  changed      the decision after an appeal differs from the verdict the consumer saw.
  t            seconds since the verdict's decision block. Finalization ends the risk (the formal model's
               A01_FinalIsStable: a finalized transaction never changes; the docs: nothing can be appealed after
               finality). No accepted Bradbury transaction finalized before t = 1,801 s, so nobody leaves the
               risk set before the window closes except through an event: the Kaplan-Meier curves below are exact
               on [0, 1800] without per-transaction finalization times.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .survival import clopper_pearson, kaplan_meier, survival_at, upper_bound

WAITS = [0, 10, 30, 60, 120, 180, 300, 600, 900, 1200, 1500, 1799]
WINDOW_OBSERVED_S = 1800


def accepted_cohort(inp: dict) -> dict:
    b = inp["bradbury"]
    n = b["accepted_decisions"] - b["accepted_not_finalized_at_scan"]
    appeals = sorted(a["filed_after_acceptance_s"] for a in b["validator_appeals"])
    changes_conservative = sorted(a["filed_after_acceptance_s"] + (a["voting_s"] or 0)
                                  for a in b["validator_appeals"] if a["decision_after"] == "LeaderTimeout")
    return {"n": n, "appeal_times": appeals, "change_times_conservative": changes_conservative,
            "change_times_vote_record": [], "label": "Accepted verdicts followed to finalization"}


def no_result_cohort(inp: dict) -> dict:
    """LeaderTimeout / Undetermined verdicts. Denominator: 73 transactions that ended in a leader timeout without
    rotation (consensus-timing) plus 7 Undetermined (full-history); the 2 appealed leader timeouts are counted in the
    'other' group of consensus-timing, so they are added. About 82; the exact figure needs the collector."""
    b = inp["bradbury"]
    la = b["leader_appeals"]
    n = b["leader_timeout_no_rotation_transactions"] + b["undetermined"] + len(la)
    appeals = sorted(a["filed_after_decision_s"] for a in la)
    changes = sorted(a["filed_after_decision_s"] + a["voting_s"] for a in la if a["decision_after"] != a["first_decision"])
    return {"n": n, "appeal_times": appeals, "change_times_conservative": changes, "change_times_vote_record": changes,
            "label": "'No result' verdicts (LeaderTimeout, Undetermined)"}


@dataclass
class Row:
    wait_s: int
    at_risk: int                 # verdicts still unchallenged at the wait
    appeals_later: int           # appeals filed after the wait
    p_appeal_later: float
    p_appeal_later_u95: float
    p_change_point: float        # Bradbury: appeal later x observed overturn share
    p_change_planning: float     # upper95(appeal later) x upper95(overturn | appeal), Bradbury
    p_change_stress: float       # upper95(appeal later) x overturn share of the retired deployment's scripted appeals
    p_change_worst: float        # upper95(appeal later) x 1 (every late appeal wins)


def overturn_rates(inp: dict, cohort: dict) -> dict:
    k_app = len(cohort["appeal_times"])
    k_chg = len(cohort["change_times_conservative"])
    d3 = inp["d3"]["seven_seat_outcomes"]
    d3_over = d3["overturned to MAJORITY_DISAGREE"]
    d3_n = sum(d3.values())
    return {
        "appeals": k_app, "changes": k_chg,
        "point": k_chg / k_app if k_app else 0.0,
        "u95": upper_bound(k_chg, k_app) if k_app else 1.0,
        "ci95": clopper_pearson(k_chg, k_app) if k_app else (0.0, 1.0),
        "d3_point": d3_over / d3_n, "d3_n": d3_n, "d3_overturned": d3_over,
    }


def residual_table(inp: dict, cohort: dict, waits=WAITS) -> list[Row]:
    o = overturn_rates(inp, cohort)
    rows = []
    for w in waits:
        filed_by = sum(1 for t in cohort["appeal_times"] if t <= w)
        later = len(cohort["appeal_times"]) - filed_by
        n = cohort["n"] - filed_by
        p = later / n
        u = upper_bound(later, n)
        rows.append(Row(w, n, later, p, u, p * o["point"], u * o["u95"], u * o["d3_point"], u))
    return rows


def curves(cohort: dict) -> dict:
    n = cohort["n"]
    out = {}
    for key, times in (("unchallenged", cohort["appeal_times"]),
                       ("unchanged_conservative", cohort["change_times_conservative"]),
                       ("unchanged_vote_record", cohort["change_times_vote_record"])):
        steps = kaplan_meier(times, n)
        out[key] = {"steps": [asdict(s) for s in steps],
                    "at_window_close": survival_at(steps, WINDOW_OBSERVED_S),
                    # no event at all: S = 1 with an exact lower bound
                    "lower_if_no_events": 1 - upper_bound(0, n) if not times else None}
    return out


def appeal_timing_summary(cohort: dict) -> dict:
    t = cohort["appeal_times"]
    n = len(t)
    return {
        "appeals": n,
        "within_8s": sum(1 for x in t if x <= 8),
        "within_60s": sum(1 for x in t if x <= 60),
        "within_180s": sum(1 for x in t if x <= 180),
        "latest_s": max(t) if t else None,
        "share_of_window_latest": (max(t) / WINDOW_OBSERVED_S) if t else None,
        "median_s": sorted(t)[n // 2] if n else None,
    }


def worst_cases(inp: dict) -> list[dict]:
    b = inp["bradbury"]
    va = b["validator_appeals"]
    la = b["leader_appeals"]
    longest_vote = max((a for a in va if a["voting_s"]), key=lambda a: a["voting_s"])
    latest = max(va, key=lambda a: a["filed_after_acceptance_s"])
    stalled = next(a for a in va if a["voting_s"] is None)
    changed = [a for a in va if a["decision_after"] == "LeaderTimeout"]
    out = [
        {"case": "Latest appeal on an Accepted verdict", "tx": latest["tx"], "seconds": latest["filed_after_acceptance_s"],
         "what": "filed 972 s after acceptance; upheld; finalized 1,825 s after acceptance"},
        {"case": "Longest appeal vote (finality pushed back)", "tx": longest_vote["tx"], "seconds": longest_vote["voting_s"],
         "what": f"accepted-to-finalized {longest_vote['accepted_to_finalized_s']} s"},
        {"case": "Stalled appeal round (no decision event)", "tx": stalled["tx"], "seconds": stalled["accepted_to_finalized_s"],
         "what": "three appeal validators committed and never revealed; finalized about 590 s later than usual"},
        {"case": "Slowest ordinary finalization", "tx": None, "seconds": b["ordinary_accepted_to_finalized_s"]["max"],
         "what": "no appeal; finalized about 10 minutes after the window closed"},
    ]
    for a in changed:
        out.append({"case": "Accepted verdict that did not survive (conservative reading)", "tx": a["tx"],
                    "seconds": a["filed_after_acceptance_s"] + a["voting_s"],
                    "what": "validator appeal filed 6 s after acceptance; next decision a LeaderTimeout; finalized 1,812 s after it"})
    for a in la:
        out.append({"case": f"Leader appeal on a {a['first_decision']} verdict", "tx": a["tx"], "seconds": a["filed_after_decision_s"],
                    "what": f"filed {a['filed_after_decision_s']} s into the window; new decision {a['decision_after']}; "
                            f"finalized {a['last_decision_to_finalized_s']} s after it (the window carried over)"})
    return out


def studionet_check(inp: dict) -> list[dict]:
    """Window semantics on Studio's implementation (30 s window, 20% reduction per failed appeal by its config)."""
    out = []
    for name, r in inp["studionet_appeals"].items():
        first = r["rounds"][0]
        t0 = first["end"]
        row = {"record": name, "label": r["label"], "first_decision": first["end_key"],
               "rounds": [{"round": x["round"], "start_after_first_decision_s": None if x["start"] is None else round(x["start"] - t0, 1),
                           "end_after_first_decision_s": None if x["end"] is None else round(x["end"] - t0, 1)} for x in r["rounds"]],
               "final_decision": r["latest_decision"],
               "deadline_after_first_decision_s": round(r["appeal_deadline"] - t0, 1),
               "deadline_after_last_decision_s": round(r["appeal_deadline"] - r["materialized_at"], 1),
               "appeal_failed": r["appeal_failed"], "appeal_processing_time_s": r["appeal_processing_time"]}
        if r["appeal_failed"]:
            row["studio_rule_deadline_after_first_decision_s"] = round(
                (r["awaiting_finalization"] - t0) + r["appeal_processing_time"] + 30 * 0.8 ** r["appeal_failed"], 1)
        out.append(row)
    return out
