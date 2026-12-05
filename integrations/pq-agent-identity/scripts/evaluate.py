#!/usr/bin/env python3
"""Summarise the live run: data/summary.json. Reads only saved files (no network).

Every step's outcome is taken TWO ways and both are kept: (a) the leader's decoded return value in
the transaction receipt (data/live/ledger.json) and (b) the registry's own anchor log read after
all transactions were FINALIZED (data/outputs/genlayer/reads.json). A third, offline, comes from
scripts/replay_offline.py (data/replay_offline.json) and verify.py recomputes all of it again.
"""
import hashlib
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REJECT_VERDICTS = {"REJECTED", "VOIDED", "NO_VALID_CLAIM", "FROZEN", "NO_PQ_AUTHORITY", "NOT_ANCHORED", "INVALID_BASIS",
                   "POLICY_NOT_ANCHORED", "CONTROL_CONFIRMED"}


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0.0, c - h), 1), round(100 * min(1.0, c + h), 1)]


def observed(out):
    return out.get("verdict") or (out["code"] if out.get("outcome") == "REJECTED" else out.get("outcome")) or out.get("phase")


def load():
    j = lambda *p: json.load(open(os.path.join(ROOT, *p)))
    return (j("data", "scenario.json"), j("data", "live", "ledger.json"), j("data", "outputs", "genlayer", "reads.json"),
            j("data", "live", "plan.json"))


def followup():
    """The post-hoc d07 experiment (scripts/followup_run.py), if it was run."""
    p = os.path.join(ROOT, "data", "live", "followup_ledger.json")
    if not os.path.exists(p):
        return None
    led = json.load(open(p))
    sc = json.load(open(os.path.join(ROOT, "data", "followup_scenario.json")))
    by = {s["name"]: s for s in led["steps"]}
    rows = []
    for st in sc["steps"]:
        s = by.get(st["id"]) or {}
        v = json.loads(s["decoded"]["value"]) if (s.get("decoded") or {}).get("status") == "return" else {}
        r = {"id": st["id"], "label": st["label"], "observed": observed(v) if v else None, "tx": s.get("tx"),
             "final_status": s.get("final_status")}
        if st["op"] == "dispute":
            r.update({"arm": st["arm"], "predicted": st["predicted"], "labels": v.get("labels")})
            if s.get("final_file"):
                fr = json.load(open(os.path.join(ROOT, s["final_file"])))
                votes = list(((fr.get("consensus_data") or {}).get("votes") or {}).values())
                r["final_votes"] = {k: votes.count(k) for k in ("agree", "disagree", "idle") if votes.count(k)}
        rows.append(r)
    d = [r for r in rows if r.get("arm")]
    arm = lambda a, k: sum(1 for r in d if r["arm"] == a and r["observed"] == k)
    return {"contract": led["contract"], "deploy_tx": by["deploy"]["tx"], "hand_labels_sha256": led["hand_labels_sha256"],
            "transactions": sum(1 for s in led["steps"] if s.get("tx")),
            "finalized": sum(1 for s in led["steps"] if s.get("final_status") == "FINALIZED"),
            "setup_steps_match": sum(1 for r in rows if not r.get("arm") and r["observed"] == r["label"]),
            "setup_steps": sum(1 for r in rows if not r.get("arm")),
            "armA_prefix16_confirmed": arm("A", "CONFIRMED"), "armA_n": sum(1 for r in d if r["arm"] == "A"),
            "armB_fullid_confirmed": arm("B", "CONFIRMED"), "armB_n": sum(1 for r in d if r["arm"] == "B"),
            "prediction_correct": sum(1 for r in d if r["observed"] == r["predicted"]), "rows": rows}


def main():
    sc, led, reads, plan = load()
    anchors = [json.loads(a) for a in reads["anchors"]]
    disputes = [json.loads(d) for d in reads["disputes"]]
    by = {s["name"]: s for s in led["steps"]}
    rows, ledgered_anchors = [], set()
    for st in sc["steps"]:
        s = by.get(st["id"]) or {}
        val = (s.get("decoded") or {}).get("value")
        out = json.loads(val) if isinstance(val, str) and val.startswith("{") else {}
        a = out.get("anchor")
        ledgered_anchors.add(a)
        rec = anchors[a] if isinstance(a, int) and a < len(anchors) else {}
        if rec.get("op") == "file_dispute":
            rec = next((d for d in disputes if d["anchor"] == a), rec)
        chain_obs = rec.get("verdict") or (rec.get("code") if rec.get("outcome") == "REJECTED" else rec.get("outcome")) \
            or ({"phase": rec.get("to")} and rec.get("to"))
        row = {"id": st["id"], "group": st["group"], "what": st["what"], "label": st["label"], "decided_by_label": st["decided_by"],
               "receipt_observed": observed(out) if out else None, "chain_observed": chain_obs, "anchor": a, "tx": s.get("tx"),
               "consensus": s.get("result"), "final_status": s.get("final_status"), "votes": s.get("votes"),
               "decided_by": out.get("decided_by") if st["op"] == "dispute" else "code",
               "labels": out.get("labels") if st["op"] == "dispute" else None}
        # an identical earlier inclusion of the same step (runner restart), if any
        if st["op"] == "register" and row["receipt_observed"] == "E_REPLAY" and st["label"] == "ACCEPTED":
            bid = plan["steps"][st["id"]]["meta"].get("binding_id")
            first = next((x for x in anchors if x.get("op") == "register_binding" and x.get("binding_id") == bid
                          and x.get("outcome") == "ACCEPTED"), None)
            if first is not None:
                row["duplicate_inclusion"] = {"first_anchor": first["anchor"], "first_outcome": "ACCEPTED",
                                              "note": "the same signed transaction was included twice after a runner "
                                                      "restart; the first inclusion (hash not in the ledger) was ACCEPTED, "
                                                      "the ledgered one was rejected as E_REPLAY"}
                row["effective_observed"] = "ACCEPTED"
        if s.get("final_file"):
            fr = json.load(open(os.path.join(ROOT, s["final_file"])))
            votes = list(((fr.get("consensus_data") or {}).get("votes") or {}).values())
            row["final_votes"] = {k: votes.count(k) for k in ("agree", "disagree", "idle", "timeout") if votes.count(k)}
            row["leader_rotations"] = int(fr.get("rotation_count") or 0)
        row["effective_observed"] = row.get("effective_observed", row["receipt_observed"])
        row["match"] = row["effective_observed"] == st["label"]
        row["two_way_agree"] = row["receipt_observed"] == row["chain_observed"]
        rows.append(row)

    def count(f):
        sel = [r for r in rows if f(r)]
        k = sum(r["match"] for r in sel)
        return {"n": len(sel), "match": k, "ci95": wilson(k, len(sel))}

    # l04 (an attacker's late binding) is labelled ACCEPTED: by design it is recorded as LATE_PENDING with no
    # authority, and blocked later by the court (d06). Attacks are the attack-group steps labelled as a block.
    attacks = [r for r in rows if r["group"] == "attack" and r["label"] != "ACCEPTED"]
    blocked = [r for r in attacks if r["effective_observed"] != "ACCEPTED"]
    controls = [r for r in rows if r["group"] == "control"]
    court = [r for r in rows if r["decided_by_label"] == "court"]
    reruns = {}
    for r in rows:
        if r["id"][:3] in ("d08", "d09", "d10", "d11"):
            reruns.setdefault(r["id"][:3], []).append(r["labels"])
    rerun_agree = sum(1 for v in reruns.values() if all(x == v[0] for x in v))
    inj = {d["anchor"]: d for d in disputes}
    inj_rows = {r["id"]: inj.get(r["anchor"], {}).get("model") for r in rows if r["id"] in ("d06", "d11", "d11_r2", "d11_r3")}
    erc = json.load(open(os.path.join(ROOT, "data", "erc8004", "records.json")))
    n_cd = len(erc["agents"]) * 3 + len(erc["court"])
    n_cd_ok = sum(a["eth_abi_equal"] for a in erc["agents"].values()) * 3 + sum(c["eth_abi_equal"] for c in erc["court"])
    replay = json.load(open(os.path.join(ROOT, "data", "replay_offline.json")))
    sent = [s for s in led["steps"] if s.get("tx")]
    orphans = [a["anchor"] for a in anchors if a["anchor"] not in ledgered_anchors]
    summary = {
        "schema": "pq-agent-identity.summary/1",
        "network": "studionet", "chain_id": 61999, "contract": led["contract"],
        "deploy_tx": by["deploy"]["tx"], "hand_labels_sha256": led["hand_labels_sha256"],
        "hand_labels_frozen_at": led["hand_labels_frozen_at"],
        "hand_labels_file_sha256_now": hashlib.sha256(open(os.path.join(ROOT, "data", "scenario.json"), "rb").read()).hexdigest(),
        "transactions_ledgered": len(sent), "transactions_unledgered_duplicates": len(orphans),
        "transactions_total": len(sent) + len(orphans), "tx_cap": 100,
        "finalized": sum(1 for s in sent if s.get("final_status") == "FINALIZED"),
        "majority_agree": sum(1 for s in sent if s.get("result") == "MAJORITY_AGREE"),
        "agents": len(reads["agents"]), "steps": len(rows),
        "steps_match_label": sum(r["match"] for r in rows), "steps_match_ci95": wilson(sum(r["match"] for r in rows), len(rows)),
        "code_decided": count(lambda r: r["decided_by_label"] == "code"),
        "court_decided": count(lambda r: r["decided_by_label"] == "court"),
        "court_decided_by_matches_label": sum(1 for r in rows if r["id"].startswith("d") and r["decided_by"] == r["decided_by_label"]),
        "disputes": len([r for r in rows if r["id"].startswith("d")]),
        "attacks": len(attacks), "attacks_blocked": len(blocked), "attacks_blocked_ci95": wilson(len(blocked), len(attacks)),
        "attacks_blocked_in_code": sum(1 for r in blocked if r["decided_by"] == "code"),
        "controls": len(controls), "controls_passed": sum(r["match"] for r in controls),
        "null_runs": count(lambda r: r["group"] == "null"),
        "court_cases": len(court), "court_match": sum(r["match"] for r in court), "court_match_ci95": wilson(sum(r["match"] for r in court), len(court)),
        "delegation_rerun_cases": len(reruns), "delegation_rerun_identical_labels": rerun_agree,
        "injected_cases_model": inj_rows,
        "receipt_vs_chain_agree": sum(r["two_way_agree"] for r in rows),
        "offline_replay_records_equal": replay["records_equal"], "offline_replay_records": replay["records"],
        "erc8004_calldata": n_cd, "erc8004_calldata_eth_abi_equal": n_cd_ok,
        "final_status": {k: json.loads(v)["status"] for k, v in reads["erc8004"].items()},
        "unledgered_anchors": orphans,
        "court_votes": {k: sum(r.get("final_votes", {}).get(k, 0) for r in court) for k in ("agree", "disagree", "idle")},
        "court_cases_with_a_disagree_vote": sorted(r["id"] for r in court if r.get("final_votes", {}).get("disagree")),
        "leader_rotations_total": sum(r.get("leader_rotations", 0) for r in rows),
        "code_votes": {k: sum(r.get("final_votes", {}).get(k, 0) for r in rows if r["decided_by_label"] == "code")
                       for k in ("agree", "disagree", "idle")},
        "rows": rows,
    }
    summary["followup"] = followup()
    with open(os.path.join(ROOT, "data", "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    keys = ["steps", "steps_match_label", "attacks", "attacks_blocked", "attacks_blocked_in_code", "controls", "controls_passed",
            "court_cases", "court_match", "delegation_rerun_identical_labels", "receipt_vs_chain_agree",
            "offline_replay_records_equal", "offline_replay_records", "erc8004_calldata_eth_abi_equal", "transactions_total",
            "finalized"]
    print(json.dumps({k: summary[k] for k in keys}))


if __name__ == "__main__":
    sys.exit(main())
