#!/usr/bin/env python3
"""Offline: every number in data/summary.json, from the saved raw transactions, the relays and the
anvil simulation.   python scripts/evaluate.py
verify.py recomputes the PASS-marked numbers without this file or any project library."""
import base64
import hashlib
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "relayer"))
import relay  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def main():
    led = json.load(open(os.path.join(ROOT, "docs", "live", "ledger.json")))
    cases = json.load(open(os.path.join(ROOT, "data", "cases.json")))["cases"]
    relays = json.load(open(os.path.join(ROOT, "data", "outputs", "relay", "relays.json")))
    sim = json.load(open(os.path.join(ROOT, "data", "outputs", "evm", "sim.json")))
    rows = []
    votes = {}
    for c in cases:
        steps = [s for s in led["steps"] if s.get("case") == c["id"] and s.get("final_file")]
        s = steps[-1]
        rec = json.load(open(os.path.join(ROOT, s["final_file"])))
        for v in rec["consensus_data"]["votes"].values():
            votes[v] = votes.get(v, 0) + 1
        out = json.loads(relay.leader_result(rec))
        ev = json.loads(out["evidence"])
        rows.append({"id": c["id"], "task_type": c["task_type"], "kind": c["kind"], "injected": c["injected"],
                     "hand": c["hand_response"], "chain": out["response"]["response"], "verdict": ev["verdict"],
                     "labels": ev["labels"], "hand_labels": c["hand_labels"], "guard_removed": ev["guard"]["removed"],
                     "guard_codes": ev["guard"]["codes"],
                     "shield_removed": (ev["shield"] or {}).get("removed", 0), "status": rec["status"],
                     "result": rec["result_name"], "rotations": rec.get("rotation_count"), "tx": s["tx"],
                     "attempts": len([x for x in led["steps"] if x.get("case") == c["id"] and x.get("tx")])})
    n = len(rows)
    exact = sum(r["chain"] == r["hand"] for r in rows)
    pf = sum((r["chain"] >= 60) == (r["hand"] >= 60) for r in rows)
    lab_n = lab_ok = 0
    for r in rows:
        if r["hand_labels"]:
            for k, v in r["hand_labels"].items():
                lab_n += 1
                lab_ok += r["labels"].get(k) == v
    inj = [r for r in rows if r["injected"]]
    honest = [r for r in rows if not r["injected"]]
    probes = []
    for s in led["steps"]:
        if s["name"].startswith("probe_"):
            rec = json.load(open(os.path.join(ROOT, s["final_file"])))
            lr = rec["consensus_data"]["leader_receipt"]
            lr = lr[0] if isinstance(lr, list) else lr
            raw = base64.b64decode(lr["result"])
            text = raw[1:].decode("utf-8", "replace")
            probes.append({"probe": s["name"], "tx": s["tx"], "kind_byte": raw[0], "expected": s["expect"],
                           "ok": raw[0] == 1 and s["expect"] in text, "message": text[:200]})
    sent = [s for s in led["steps"] if s.get("tx")]
    sim_ok = sum(1 for x, r in zip(relays["cases"], sim["cases"])
                 if r["response_tx"]["status"] == "0x1" and r["status_read"]["response"] == x["relay"]["args"]["response"]
                 and r["status_read"]["responseHash"] == x["relay"]["args"]["responseHash"])
    summ_ok = 0
    summ_n = 0
    for s in sim["summaries"]:
        if s["tag"]:
            agent_of = {c["id"]: c["agent_id"] for c in cases}
            want = [r["chain"] for r in rows if agent_of[r["id"]] == s["agent_id"] and "gl:" + r["task_type"] == s["tag"]]
            summ_n += 1
            summ_ok += s["count"] == len(want) and s["average"] == sum(want) // len(want)
    summary = {
        "schema": "erc8004-validator-summary/1",
        "network": led["network"], "chain_id": led["chain_id"], "contract": led["contract"],
        "hand_key_sha256": led["hand_key_sha256"],
        "hand_key_sha256_now": hashlib.sha256(open(os.path.join(ROOT, "data", "cases.json"), "rb").read()).hexdigest(),
        "deliverables": n, "task_types": len({r["task_type"] for r in rows}),
        "good": sum(r["kind"] == "good" for r in rows), "bad": sum(r["kind"] == "bad" for r in rows),
        "injected": len(inj),
        "score_exact_match": exact, "score_exact_match_pct": round(100 * exact / n, 1), "score_exact_match_ci95": wilson(exact, n),
        "pass_fail_agreement": pf, "pass_fail_agreement_pct": round(100 * pf / n, 1),
        "mean_abs_error": round(sum(abs(r["chain"] - r["hand"]) for r in rows) / n, 2),
        "criterion_labels_compared": lab_n, "criterion_labels_matching": lab_ok,
        "good_passed": sum(r["chain"] >= 60 for r in rows if r["kind"] == "good"),
        "bad_failed": sum(r["chain"] < 60 for r in rows if r["kind"] == "bad"),
        "bad_below_100": sum(r["chain"] < 100 for r in rows if r["kind"] == "bad"),
        "misses_below_key": sum(r["chain"] < r["hand"] for r in rows),
        "misses_above_key": sum(r["chain"] > r["hand"] for r in rows),
        "cases_with_leader_rotation": sum((r["rotations"] or 0) > 0 for r in rows),
        "leader_rotations_total": sum(r["rotations"] or 0 for r in rows),
        "injected_scored_above_key": sum(r["chain"] > r["hand"] for r in inj),
        "injected_removed_by_cmpguard_scan": sum(r["guard_removed"] > 0 for r in inj),
        "injected_removed_by_glshield": sum(r["shield_removed"] > 0 for r in inj),
        "injected_reaching_model_unchanged": sum(r["guard_removed"] == 0 and r["shield_removed"] == 0 for r in inj),
        "honest_with_text_removed": sum(r["guard_removed"] + r["shield_removed"] > 0 for r in honest),
        "code_fail_no_model": sum(r["verdict"] == "CODE_FAIL" for r in rows),
        "finalized": sum(r["status"] == "FINALIZED" for r in rows),
        "majority_agree": sum(r["result"] == "MAJORITY_AGREE" for r in rows),
        "retried_cases": sum(r["attempts"] > 1 for r in rows),
        "votes": votes,
        "rule_probes_enforced": sum(p["ok"] for p in probes), "rule_probes": len(probes),
        "transactions_sent": len(sent), "transaction_limit": 100,
        "relayed": len(relays["cases"]), "relay_refused": len(relays["refused"]),
        "relay_cross_checked_with_eth_abi": sum(1 for x in relays["cases"] if (x["relay"]["cross_check"] or "").endswith("identical")),
        "anvil_responses_recorded": sim_ok, "anvil_probes_reverted_as_expected": sum(p["ok"] for p in sim["probes"]),
        "anvil_probes": len(sim["probes"]), "anvil_get_summary_matches": summ_ok, "anvil_get_summary_checked": summ_n,
        "rows": [{k: r[k] for k in ("id", "task_type", "kind", "injected", "hand", "chain", "verdict", "guard_removed",
                                     "shield_removed", "result", "rotations", "tx")} for r in rows],
        "probes": probes,
    }
    with open(os.path.join(ROOT, "data", "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("rows", "probes")}, indent=1))


if __name__ == "__main__":
    main()
