"""Aggregate the crawl, the on-chain consensus records, the replay outcomes and the static scan into ../data.

Nothing that names a contract or a wallet is written: sources are labelled S001.. in order of their
sha256, and per-transaction rows carry only that label, the transaction type and outcome classes.

Usage: python analyze.py    (after collect.py, sample_blocks.py, replay.py)
"""
import base64
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict

from replay import RAW_DIR, load_light
from scan import RULES, scan_source

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
PERT = ["hashseed_1", "clock_plus_37s", "random_seed"]


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def main():
    os.makedirs(DATA, exist_ok=True)
    light, codes = load_light()
    txs = list(light.values())
    graph = json.load(open(os.path.join(RAW_DIR, "graph.json")))
    blocks = json.load(open(os.path.join(RAW_DIR, "block_hits.json"))) if os.path.exists(os.path.join(RAW_DIR, "block_hits.json")) else None

    # ---------------- corpus: every distinct source reachable ----------------
    corpus = {}
    sd = os.path.join(RAW_DIR, "sources")
    for f in os.listdir(sd):
        src = open(os.path.join(sd, f), errors="replace").read()
        corpus[sha(src)] = src
    for k, c in codes.items():
        corpus.setdefault(k, c)
    label = {h: f"S{i + 1:03d}" for i, h in enumerate(sorted(corpus))}

    scan = {}
    for h, src in corpus.items():
        scan[h] = scan_source(src)
    parsed = [h for h in scan if "parse_error" not in scan[h]]
    rule_src = Counter()
    rule_sites = Counter()
    rule_nondet_only = Counter()
    any_det = 0
    for h in parsed:
        det = {x["rule"] for x in scan[h]["hits"]}
        nd = {x["rule"] for x in scan[h]["nondet_hits"]}
        for r in det:
            rule_src[r] += 1
        for x in scan[h]["hits"]:
            rule_sites[x["rule"]] += 1
        for r in nd - det:
            rule_nondet_only[r] += 1
        any_det += bool(det)
    uses_nondet = sum(1 for h in parsed if any(k in corpus[h] for k in ("eq_principle", "run_nondet", "gl.nondet", "exec_prompt")))

    # ---------------- on-chain consensus audit ----------------
    fin = [t for t in txs if t.get("status") == "FINALIZED" and t.get("type") in (1, 2)]
    votes = Counter()
    agree_result_same = agree_result_diff = agree_state_same = agree_state_diff = 0
    disagree_with_nondet_flag = disagree_total = 0
    det_viol_txs = 0
    leader_only = sum(1 for t in fin if t.get("leader_only"))
    with_validators = 0
    by_origin = Counter()
    receipts_agree_diff_examples = []
    agree_nonnull_state = agree_nonnull_result = 0
    legacy_disagree = Counter()
    first_snapshot = None
    months = Counter()
    for t in fin:
        months[(t.get("created_at") or "")[:7]] += 1
        if t["type"] == 2 and t.get("code_sha") and (first_snapshot is None or t["created_at"] < first_snapshot):
            first_snapshot = t["created_at"]
        by_origin[",".join(sorted(t["sources"]))] += 1
        vs = t.get("validators") or []
        lr = t.get("leader") or {}
        if any(v.get("vote") not in (None, "idle") for v in vs):
            with_validators += 1
        if any(t.get("det_violation_flags") or []) or any(v.get("vote") == "deterministic_violation" for v in vs):
            det_viol_txs += 1
        for v in vs:
            vote = v.get("vote") or "none"
            votes[vote] += 1
            if vote == "agree":
                agree_nonnull_state += v.get("contract_state_hash") is not None
                agree_nonnull_result += bool(v.get("result"))
                if v.get("result") == lr.get("result"):
                    agree_result_same += 1
                else:
                    agree_result_diff += 1
                    receipts_agree_diff_examples.append(t["hash"])
                if v.get("contract_state_hash") == lr.get("contract_state_hash"):
                    agree_state_same += 1
                else:
                    agree_state_diff += 1
            if vote == "disagree":
                disagree_total += 1
                disagree_with_nondet_flag += v.get("nondet_disagree") is not None
                if v.get("nondet_disagree") is None:
                    legacy_disagree[("same_result" if v.get("result") == lr.get("result") else "result_differs") + "/" +
                                    ("same_state" if v.get("contract_state_hash") == lr.get("contract_state_hash") else "state_differs") +
                                    f"/validator_{v.get('execution_result')}_leader_{lr.get('execution_result')}"] += 1
    block_fin = [t for t in fin if "block_sample" in t["sources"]]

    # ---------------- replay ----------------
    rr = [json.loads(l) for l in open(os.path.join(RAW_DIR, "replay_results.jsonl"))]
    status = Counter(r["status"] for r in rr)
    skipped = Counter(r.get("reason") for r in rr if r["status"] == "skipped")
    unsupported = Counter((r.get("reason") or "")[:70] for r in rr if r["status"] == "unsupported")
    herr = Counter((r.get("reason") or "")[:70] for r in rr if r["status"] == "harness_error")
    ran = [r for r in rr if r["status"] == "ran"]
    cls = Counter()
    for r in ran:
        sm = r["state_match"]
        cls["exact" if r["result_match"] and sm else
            "result_matches_state_not_recorded" if r["result_match"] and sm is None else
            "result_only_differs" if not r["result_match"] and sm is not False else
            "state_only_differs" if r["result_match"] else "both_differ"] += 1
    pert = {p: Counter(r.get("perturb", {}).get(p, "not_run") for r in ran) for p in PERT}
    dep_tx = Counter()
    dep_src = defaultdict(set)
    for r in ran:
        pr = r.get("perturb") or {}
        hs = any(pr.get(p) not in (None, "same", "error") for p in ("hashseed_1",))
        ck = pr.get("clock_plus_37s") not in (None, "same", "error")
        rd = pr.get("random_seed") not in (None, "same", "error")
        for name, flag in (("string_hash", hs), ("clock", ck), ("random", rd)):
            if flag:
                dep_tx[name] += 1
                dep_src[name].add(r["source_sha"])
    ran_src = {r["source_sha"] for r in ran}
    with_messages = sum(1 for r in ran if r.get("messages"))
    with_nondet = sum(1 for r in ran if r.get("nondet_recorded"))
    mism = [{"source": label.get(r["source_sha"]), "type": r["type"], "result_match": r["result_match"],
             "state_match": r["state_match"], "local_code": r["result_code"], "chain_code": r["recorded_code"],
             "chain_head": bytes.fromhex(r["chain_head"])[:40].decode("utf-8", "replace"), "messages": r.get("messages")}
            for r in ran if not r["result_match"] or r["state_match"] is False]
    exact_src = {r["source_sha"] for r in ran if r["result_match"] and r["state_match"] is not False}

    # static flag vs replay-confirmed dependence (per source with >=1 exactly reproduced tx)
    def flagged(h, rules):
        return h in scan and "parse_error" not in scan[h] and any(x["rule"] in rules for x in scan[h]["hits"])
    confirm = {}
    for name, rules in (("string_hash", {"SET_ORDER", "BUILTIN_HASH"}), ("clock", {"WALL_CLOCK"}), ("random", {"RANDOM"})):
        tested = [h for h in exact_src if h in scan]
        fl = {h for h in tested if flagged(h, rules)}
        dep = dep_src[name] & set(tested)
        confirm[name] = {"sources_replayed": len(tested), "flagged_static": len(fl), "dependent_by_replay": len(dep),
                         "flagged_and_dependent": len(fl & dep), "dependent_not_flagged": len(dep - fl),
                         "flagged_not_dependent": len(fl - dep)}

    tx_rows = []
    for r in rr:
        if r["status"] == "skipped":
            continue
        tx_rows.append({"source": label.get(r.get("source_sha"), "?"), "type": r.get("type"), "status": r["status"],
                        "reason": (r.get("reason") or "")[:70], "result_match": r.get("result_match"),
                        "state_match": r.get("state_match"), "nondet_blocks": r.get("nondet_recorded"),
                        **{f"perturb_{p}": (r.get("perturb") or {}).get(p, "") for p in PERT}})
    with open(os.path.join(DATA, "replay_transactions.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(tx_rows[0].keys()))
        w.writeheader()
        w.writerows(sorted(tx_rows, key=lambda x: (x["source"], x["status"])))

    with open(os.path.join(DATA, "static_scan_by_source.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "lines", "uses_nondet"] + sorted(RULES) + ["nondet_only_rules"])
        for h in sorted(parsed, key=lambda h: label[h]):
            det = Counter(x["rule"] for x in scan[h]["hits"])
            nd = sorted({x["rule"] for x in scan[h]["nondet_hits"]} - set(det))
            w.writerow([label[h], corpus[h].count("\n") + 1,
                        any(k in corpus[h] for k in ("eq_principle", "run_nondet", "gl.nondet", "exec_prompt"))]
                       + [det.get(k, 0) for k in sorted(RULES)] + ["|".join(nd)])

    stats = {
        "collected_utc": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
        "network": "GenLayer studionet (https://studio.genlayer.com/api, chain id 61999)",
        "crawl": {"addresses_seen": len(graph["kind"]), "contracts": sum(1 for v in graph["kind"].values() if v == "contract"),
                  "wallets": sum(1 for v in graph["kind"].values() if v == "wallet"),
                  "addresses_left_unvisited": len(graph.get("unvisited", []))},
        "block_sample": None if not blocks else {
            "window_days": blocks["days"], "seconds_probed": blocks["calls"], "failed_probes": blocks["failed_calls"],
            "seconds_with_a_tx": blocks["seconds_with_tx"], "txs_found": sum(len(h[1]) for h in blocks["hits"]),
            "finalized_deploy_or_call_records": len(block_fin)},
        "transactions": {"first_created": min(months) if months else None, "last_created": max(months) if months else None,
                         "per_month": dict(sorted(months.items())), "first_call_with_retained_snapshot": first_snapshot,
                         "records": len(txs), "finalized_deploy_or_call": len(fin), "leader_only": leader_only,
                         "with_at_least_one_validator_vote": with_validators, "by_origin": dict(by_origin)},
        "onchain_audit": {"validator_receipts_by_vote": dict(votes),
                          "agree_receipts_result_equal_to_leader": agree_result_same,
                          "agree_receipts_result_differs_from_leader": agree_result_diff,
                          "agree_receipts_state_hash_equal": agree_state_same,
                          "agree_receipts_state_hash_differs": agree_state_diff,
                          "disagree_receipts": disagree_total, "disagree_receipts_with_nondet_flag": disagree_with_nondet_flag,
                          "txs_with_deterministic_violation": det_viol_txs,
                          "agree_receipts_with_recorded_state_hash": agree_nonnull_state,
                          "agree_receipts_with_recorded_result": agree_nonnull_result,
                          "disagree_without_nondet_flag_breakdown": dict(legacy_disagree)},
        "replay": {"status": dict(status), "skipped_reasons": dict(skipped), "unsupported_reasons": dict(unsupported),
                   "harness_errors": dict(herr), "ran_classes": dict(cls), "sources_ran": len(ran_src),
                   "ran_with_recorded_nondet_blocks": with_nondet, "ran_with_emitted_messages": with_messages,
                   "contracts_ran": len({r["to"] for r in ran}), "mismatches": mism,
                   "ran_by_selection": dict(Counter(r.get("selected_by") for r in ran)),
                   "exact_by_selection": dict(Counter(r.get("selected_by") for r in ran if r["result_match"] and r["state_match"])),
                   "sources_with_exact_reproduction": len(exact_src),
                   "perturbation_outcomes": {p: dict(c) for p, c in pert.items()},
                   "dependent_txs": dict(dep_tx), "dependent_sources": {k: len(v) for k, v in dep_src.items()}},
        "static_scan": {"unique_sources": len(corpus), "parsed": len(parsed), "uses_nondet": uses_nondet,
                        "with_any_deterministic_hazard": any_det, "sources_per_rule": dict(rule_src),
                        "sites_per_rule": dict(rule_sites), "sources_with_rule_only_inside_nondet": dict(rule_nondet_only)},
        "static_vs_replay": confirm,
    }
    sel_path = os.path.join(RAW_DIR, "replay_selection.json")
    stats["replay"]["selection"] = json.load(open(sel_path)) if os.path.exists(sel_path) else None
    json.dump(stats, open(os.path.join(DATA, "stats.json"), "w"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
