"""Inputs, read from files that earlier studies in this repository saved. Nothing here touches the network.

build_snapshot() reads the sibling studies and writes data/inputs.json with the provenance of every number.
load() returns that snapshot, so the analysis reproduces even if a sibling study is later edited.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # research/settlement-safety
RESEARCH = HERE.parent                                  # research/
SNAPSHOT = HERE / "data" / "inputs.json"

SOURCES = {
    "appeal_window": "appeal-window/data/stats.json",
    "consensus_timing": "consensus-timing/data/stats.json",
    "full_history": "full-history/data/stats.json",
    "appeal_economics": "appeal-economics/data/stats.json",
    "jury_fairness": "jury-fairness/data/summary.json",
    "formal_model": "formal-model/results/model_checking.json",
    "studionet_raw": "gas-simulator-scenarios/data/raw",
}
# Studionet records whose appeal path is the point (gas-simulator-scenarios study).
STUDIONET_APPEALS = {
    "S06_appeal_kept_try1": "validator appeal, outcome kept",
    "S07_appeal_flipped_try4": "validator appeal, outcome flipped",
    "S08_undetermined_appeal_success_try3": "leader appeal after Undetermined, succeeded",
    "S09_undetermined_appeal_fail_try2": "leader appeal after Undetermined, failed",
    "X_extra_4abe8795": "second successful leader appeal",
    "S01_agree_100_200": "no appeal (control)",
}


def _read(rel: str):
    return json.loads((RESEARCH / rel).read_text())


def _studionet_timeline(rec: dict) -> dict:
    """Decision and appeal timestamps (unix seconds, Studio's monitoring clock) from one studionet record."""
    rounds = []
    for r in rec["consensus_history"]["consensus_results"]:
        mon = r.get("monitoring") or {}
        start = min((v for k, v in mon.items() if isinstance(v, (int, float)) and "." not in k), default=None)
        decided = None
        for k in ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT"):
            if k in mon:
                decided = (k, mon[k])
        if decided is None:  # appeal rounds record no terminal key: use the last top-level timestamp
            tops = [(k, v) for k, v in mon.items() if isinstance(v, (int, float)) and "." not in k]
            if tops:
                k, v = max(tops, key=lambda kv: kv[1])
                decided = ("END_" + k, v)
        rounds.append({"round": r.get("consensus_round"), "start": start, "end_key": decided[0] if decided else None,
                       "end": decided[1] if decided else None})
    latest = rec["consensus_history"].get("latestDecision") or {}
    return {
        "hash": rec.get("hash"), "status": rec.get("status"), "rounds": rounds,
        "latest_decision": latest.get("status"), "appeal_deadline": latest.get("appealDeadline"),
        "materialized_at": latest.get("materializedAt"),
        "awaiting_finalization": rec.get("timestamp_awaiting_finalization"),
        "appeal_processing_time": rec.get("appeal_processing_time"), "appeal_failed": rec.get("appeal_failed"),
    }


def build_snapshot() -> dict:
    aw = _read(SOURCES["appeal_window"])
    ct = _read(SOURCES["consensus_timing"])
    fh = _read(SOURCES["full_history"])
    ae = _read(SOURCES["appeal_economics"])
    jf = _read(SOURCES["jury_fairness"])
    fm = _read(SOURCES["formal_model"])

    validator_appeals = [
        {"tx": a["tx"], "filed_after_acceptance_s": a["appeal_filed_after_acceptance"], "voting_s": a["voting"],
         "accepted_to_finalized_s": a["accepted_to_finalized"], "decision_after": "Accepted (upheld)"}
        for a in aw["validator_appeals"]
    ]
    # The one validator appeal whose next decision was a LeaderTimeout: the accepted result did not survive.
    excl = aw["excluded_case"]["tx"]
    for a in validator_appeals:
        if a["tx"] == excl:
            a["decision_after"] = "LeaderTimeout"
    nd = aw["no_decision_case"]
    validator_appeals.append({"tx": nd["tx"], "filed_after_acceptance_s": nd["appeal_filed_after"], "voting_s": None,
                              "accepted_to_finalized_s": nd["accepted_to_finalized"],
                              "decision_after": "none recorded (stalled appeal round)"})
    leader_appeals = [
        {"tx": a["tx"], "first_decision": a["first_decision"], "filed_after_decision_s": a["appeal_filed_after"],
         "voting_s": a["voting"], "decision_after": a["decision_after_appeal"],
         "first_decision_to_finalized_s": a["first_decision_to_finalized"],
         "last_decision_to_finalized_s": a["last_decision_to_finalized"]}
        for a in aw["leader_appeals_detail"]
    ]
    b = fh["bradbury"]
    tx = ct["transactions"]
    budget7 = [x for x in jf["budget"] if x["n"] == 7 and not x["leader_too"]]
    safety = next(r for r in fm["runs"] if r["config"] == "MC_safety.cfg")

    studionet = {}
    raw = RESEARCH / SOURCES["studionet_raw"]
    for name, label in STUDIONET_APPEALS.items():
        p = raw / f"{name}.json"
        if p.exists():
            studionet[name] = {"label": label, **_studionet_timeline(json.loads(p.read_text()))}

    snap = {
        "note": "Every number below is copied from a file another study in this repository saved; 'source' gives the file. "
                "Seconds are block-timestamp differences on Bradbury (chain 4221) to head block 807,454, unless stated.",
        "sources": SOURCES,
        "bradbury": {
            "transactions": b["txs"],
            "accepted_decisions": b["accepted"],
            "finalized": b["finalized"],
            "leader_timeout_no_rotation_transactions": tx["other_leader_timeout_no_rotation"],
            "undetermined": b["undetermined"],
            "accepted_not_finalized_at_scan": tx["other_accepted_not_finalized"],
            "appeals_total": b["appeals"]["count"],
            "overturned_in_vote_record": b["appeals"]["overturned"],
            "appeal_outcomes_vote_record": b["appeals"]["outcomes"],
            "appeal_sizes": b["appeals"]["sizes"],
            "bonds_returned": ae["bradbury"]["bond_returned"],
            "bonds_returned_over_bond": ae["bradbury"]["returned_over_bond"],
            "validator_appeals": validator_appeals,
            "leader_appeals": leader_appeals,
            "ordinary_accepted_to_finalized_s": ct["seconds"]["accepted_to_finalized"],
            "ordinary_accepted_to_finalized_buckets": ct["seconds"]["accepted_to_finalized_buckets"],
            "ordinary_timed": ct["seconds"]["n"],
            "submit_to_accepted_s": ct["seconds"]["submit_to_accepted"],
            "submit_to_finalized_s": ct["seconds"]["submit_to_finalized"],
            "other_submit_to_finalized_s": ct["seconds"]["other_transactions_submit_to_finalized"],
            "result_at_last_vote": b["result_at_last_vote"],
        },
        "d3": {
            "note": "Retired third deployment on chain 4221 (Oct 22 - Nov 30). Appeals there were scripted by 7 wallets.",
            "accepted": fh["d3"]["accepted"],
            "appeals": fh["d3"]["appeals"]["count"],
            "seven_seat_outcomes": fh["d3"]["appeals"]["outcomes_7"],
            "appellants": fh["d3"]["appeals"]["appellants"],
        },
        "jury_capture_7_seat_appeal": [{"target_probability": x["target"], "share_of_total_stake": x["share_of_total_stake"]} for x in budget7],
        "formal_model_safety": {"config": safety["config"], "verdict": safety["verdict"],
                                "distinct_states": safety["distinct_states"], "properties": " ".join(safety["checked"]).split()},
        "studionet_appeals": studionet,
    }
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(snap, indent=1))
    return snap


def load(rebuild: bool = False) -> dict:
    if rebuild or not SNAPSHOT.exists():
        return build_snapshot()
    return json.loads(SNAPSHOT.read_text())
