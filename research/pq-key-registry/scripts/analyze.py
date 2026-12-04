"""Build data/summary.json and data/steps.csv from the saved live run (no network).

    python3 scripts/analyze.py
"""
import base64
import csv
import gzip
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import pqreg  # noqa: E402
from pqreg import lms  # noqa: E402

D = os.path.join(ROOT, "data")
QE = os.path.join(D, "sources", "kit_quantum_exposure.json")
SCHEME_LABEL = {0x0101: "LMS", 0x0201: "ML-DSA-44", 0x0301: "SLH-DSA-SHA2-128s"}


def leader(tx):
    lr = (tx.get("consensus_data") or {}).get("leader_receipt")
    return lr[0] if isinstance(lr, list) and lr else (lr or {})


def code_of(tx):
    import re
    res = leader(tx).get("result")
    raw = res
    if isinstance(res, str):
        try:
            raw = base64.b64decode(res).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            raw = res
    m = re.search(r"PQREG (E_[A-Z_]+)", json.dumps(raw) if not isinstance(raw, str) else raw)
    return m.group(1) if m else None


def main():
    run = json.load(open(os.path.join(D, "live", "run.json")))
    reads = json.load(open(os.path.join(D, "live", "reads.json")))
    txs = {}
    with gzip.open(os.path.join(D, "live", "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            r = json.loads(line)
            txs[r["step"]] = r["tx"]
    rows = []
    for name, s in run["steps"].items():
        tx = txs[name]
        lr = leader(tx)
        got = "ok" if lr.get("execution_result") == "SUCCESS" else code_of(tx)
        fa = (tx.get("data") or {}).get("fee_accounting") or {}
        cd = base64.b64decode((tx.get("data") or {}).get("calldata") or "")
        scheme = s["args"][3] if s.get("method") == "submit" else None
        label = SCHEME_LABEL.get(scheme, "") if scheme else ""
        if scheme == 0x0101:
            label = {56: "LMS-M32", 48: "LMS-M24"}.get(len(s["args"][4]) // 2, "LMS")
        vals = [v.get("processing_time") for v in ((tx.get("consensus_data") or {}).get("validators") or [])
                if v.get("processing_time")]
        rows.append({
            "step": name, "kind": s["kind"], "method": s.get("method") or "deploy", "expect": s["expect"], "outcome": got,
            "as_planned": got == s["expect"], "status": tx.get("status"), "result_name": tx.get("result_name"),
            "tx": s["tx"], "sender": s["sender"], "scheme": label,
            "calldata_bytes": len(cd),
            "leader_processing_ms": lr.get("processing_time"),
            "validator_processing_ms_median": statistics.median(vals) if vals else None,
            "seconds_to_last_vote": int(tx.get("last_vote_timestamp") or 0) - int(tx.get("created_timestamp") or 0),
            "fee_spent_wei": int(fa["primary_fee_spent"]) if fa.get("primary_fee_spent") not in (None, "") else None,
            "votes": ",".join(sorted(str(v) for v in ((tx.get("consensus_data") or {}).get("votes") or {}).values())),
        })
    with open(os.path.join(D, "steps.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    sr = reads["storage_report"]
    per_key = sr["per_key"]
    by_scheme = {}
    for kid, rec in per_key.items():
        fam = rec["params"]
        by_scheme.setdefault(fam, []).append(rec["stored_bytes"])
    vrec = sr["validators"]["bytes"] / max(1, sr["validators"]["entries"])

    schemes = {}
    for label, short, sizes in (("LMS_SHA256_M32_H10/LMOTS_SHA256_N32_W4", "LMS-M32", (56, lms.lms_sig_len(6, 3))),
                                ("LMS_SHA256_M24_H10/LMOTS_SHA256_N24_W4", "LMS-M24", (48, lms.lms_sig_len(11, 7))),
                                ("ML-DSA-44", "ML-DSA-44", pqreg.mldsa_sizes("ML-DSA-44")),
                                ("SLH-DSA-SHA2-128s", "SLH-DSA-SHA2-128s", pqreg.slh_sizes("SLH-DSA-SHA2-128s"))):
        reg_rows = [r for r in rows if r["outcome"] == "ok" and r["kind"] == "register" and r["scheme"] == short]
        schemes[label] = {
            "public_key_bytes": sizes[0], "signature_bytes": sizes[1],
            "stored_bytes_per_key_record": sorted(set(by_scheme.get(label, []))),
            "verified_on_chain": True,
            "register_calldata_bytes": sorted({r["calldata_bytes"] for r in reg_rows}),
            "register_leader_processing_ms": sorted(r["leader_processing_ms"] for r in reg_rows if r["leader_processing_ms"]),
        }

    fees = [r["fee_spent_wei"] for r in rows if r["fee_spent_wei"]]
    codes = {}
    for r in rows:
        if r["outcome"] != "ok":
            codes[r["outcome"]] = codes.get(r["outcome"], 0) + 1

    qe = json.load(open(QE))
    lifetimes = None
    if qe:
        median_tx = qe["bradbury_operator_tx_count"]["median"]
        # Bradbury's first consensus event 2026-11-25 12:18 UTC (upgrade-in-flight); snapshot qe head time
        import datetime as dt
        t0 = dt.datetime(2026, 11, 25, 12, 18, tzinfo=dt.timezone.utc)
        t1 = dt.datetime.fromtimestamp(qe["head_time_unix"], tz=dt.timezone.utc)
        days = (t1 - t0).total_seconds() / 86400
        per_day = median_tx / days
        lifetimes = {"assumption": "median Bradbury operator address sent %d transactions by %s; if all of them "
                                   "accrued since Bradbury's first transaction (%.2f days), the rate is %.0f a day. "
                                   "Earlier activity would make the true rate lower and lifetimes longer."
                                   % (median_tx, qe["head_time_utc"], days, per_day),
                     "median_operator_tx": median_tx, "window_days": round(days, 2), "signatures_per_day": round(per_day),
                     "by_height": {("H%d" % h): {"signatures": 2 ** h, "days_at_that_rate": round(2 ** h / per_day, 1)}
                                   for h in (10, 15, 20, 25)}}

    vstat = reads["status"]
    summary = {
        "schema": "pq-key-registry.summary.v1",
        "network": run["network"], "chain_id": run["chain_id"], "contract": run["contract"],
        "transactions": {"sent": run["sent"], "cap": run["max_tx"],
                         "accepted_as_planned": sum(1 for r in rows if r["expect"] == "ok" and r["outcome"] == "ok"),
                         "rejected_as_planned": sum(1 for r in rows if r["expect"] != "ok" and r["as_planned"]),
                         "unexpected": sum(1 for r in rows if not r["as_planned"]),
                         "first_sent": min(s["sent_at"] for s in run["steps"].values()),
                         "last_sent": max(s["sent_at"] for s in run["steps"].values()),
                         "statuses": sorted({r["status"] for r in rows})},
        "rejections_by_code": codes,
        "registry_final": {"phase": vstat["phase"], "validators": vstat["validators"], "by_status": vstat["by_status"],
                           "keys": vstat["keys"], "lms_leaves_burned": vstat["lms_leaves_burned"],
                           "actions_logged": vstat["actions"], "log_head": vstat["log_head"]},
        "capabilities": reads["capabilities"],
        "schemes": schemes,
        "storage": {"total_bytes": sum(sr[m]["bytes"] for m in ("validators", "keys", "lms_used")),
                    "by_map": {m: sr[m] for m in ("validators", "keys", "lms_used")},
                    "validator_record_bytes_avg": round(vrec, 1),
                    "note": "bytes as stored by the contract: UTF-8 map keys plus JSON values (public keys hex-encoded, so 2 bytes per key byte)"},
        "cost": {"fee_spent_wei": {"n": len(fees), "min": min(fees) if fees else None, "median": statistics.median(fees) if fees else None,
                                   "max": max(fees) if fees else None},
                 "fee_spent_gen_max": (max(fees) / 1e18) if fees else None,
                 "fee_total_wei": sum(fees),
                 "distinct_fees_wei": sorted(set(fees)),
                 "storage_fee_used_wei": sorted({int(((txs[n].get("fees") or {}).get("consumed") or {}).get("storageFeeUsed") or 0)
                                                 for n in txs}),
                 "leader_processing_ms": {
                     "accepted_submit": sorted(r["leader_processing_ms"] for r in rows if r["method"] == "submit" and r["outcome"] == "ok"),
                     "rejected_submit": sorted(r["leader_processing_ms"] for r in rows if r["method"] == "submit" and r["outcome"] != "ok"),
                     "note": "processing_time of the leader receipt, wall-clock ms as studionet reports it; includes host overhead"},
                 "seconds_to_last_vote": {"min": min(r["seconds_to_last_vote"] for r in rows),
                                          "max": max(r["seconds_to_last_vote"] for r in rows)}},
        "lms_lifetime": lifetimes,
        "ethereum_reference": {"xmss_public_key_bytes": 52, "xmss_signature_bytes": 3112, "registry_mib_per_million_validators": 52,
                               "source": "ethresear.ch topic 25040 (see data/sources/ethresearch_25040.md)"},
    }
    vec = json.load(open(os.path.join(D, "vectors", "index.json")))
    summary["test_vectors"] = {k: v["tests"] for k, v in vec["files"].items()}
    summary["test_vectors"]["acvp_commit"] = vec["commit"]
    with open(os.path.join(D, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    print(json.dumps(summary["transactions"], indent=1))
    print(json.dumps(summary["rejections_by_code"]))


if __name__ == "__main__":
    main()
