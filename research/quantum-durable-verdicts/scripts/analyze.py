#!/usr/bin/env python3
"""Offline: build the verdict bundles and data/summary.json from saved data (no network).

    python3 scripts/analyze.py

Reads data/committee.json, deployment.json, onchain_records.json, cosigs/, tx_table.csv,
txs/*.json.gz, bench.json, inventory.csv, cbom_validation.json.
Writes data/bundles/<verdict>.json (self-contained, checkable with verify.py alone),
data/chain_check.json, data/negative_cases.csv, data/fees_by_kind.csv, data/summary.json.
"""
import csv, gzip, json, os, statistics, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from qdv import receipt  # noqa: E402

DATA = os.path.join(ROOT, "data")
GEN = 10 ** 18


def rd(p):
    return json.load(open(os.path.join(DATA, p)))


def main():
    com, dep, onc = rd("committee.json"), rd("deployment.json"), rd("onchain_records.json")
    rows = list(csv.DictReader(open(os.path.join(DATA, "tx_table.csv"))))
    by_job = {r["job"]: r for r in rows}
    root = com["root"]
    os.makedirs(os.path.join(DATA, "bundles"), exist_ok=True)

    # ---- bundles
    bundles = []
    for vid, rec in sorted(onc["verdicts"].items(), key=lambda kv: kv[1]["body"]["seq"]):
        cos_rec = rec.get("cosig") or {}
        mode = cos_rec.get("mode")
        job = ("attach:" if mode == "verified" else "anchor:") + vid
        meta_path = os.path.join(DATA, "cosigs", job.replace(":", "_") + ".hex.json")
        cosigs = json.load(open(meta_path))["cosigs"] if mode and os.path.exists(meta_path) else []
        if mode == "anchored":
            blob = bytes.fromhex(receipt.encode_cosigs(cosigs))
            assert receipt.sha256(blob).hex() == cos_rec["bundle_sha256"], vid
        b = {"format": "GLQDV bundle v1", "body": rec["body"], "verdict": rec["verdict"], "cosigs": cosigs,
             "onchain": {"chain_id": rec["body"]["chain_id"], "contract": dep["address"], "cosig_record": cos_rec,
                         "record_tx": (by_job.get("record:" + vid) or by_job.get("decide:" + vid) or {}).get("tx"),
                         "cosig_tx": (by_job.get(job) or {}).get("tx")},
             "pinned_committee_root": root}
        json.dump(b, open(os.path.join(DATA, "bundles", f"{vid}.json"), "w"), indent=1, sort_keys=True)
        bundles.append(b)

    t = time.perf_counter()
    chain = receipt.check_chain(bundles, root)
    check_ms = (time.perf_counter() - t) * 1000
    head_ok = chain["head"] == onc["info"]["head"]
    json.dump({"pinned_root": root, "head_matches_contract": head_ok, **chain}, open(os.path.join(DATA, "chain_check.json"), "w"),
              indent=1)
    # signer/leaf use recorded on chain equals what the signatures carry
    leaf_ok = all(
        sorted((s["index"], s["q"]) for s in (b["onchain"]["cosig_record"].get("signers") or [])) ==
        sorted((c["index"], int(c["sig"][:8], 16)) for c in b["cosigs"])
        for b in bundles if b["onchain"]["cosig_record"].get("mode") == "verified")

    # ---- negatives
    neg = []
    for r in rows:
        if r["expect"] != "reject":
            continue
        rejected = r["leader_result_status"] != "return"
        neg.append({"job": r["job"], "rejected_on_chain": rejected, "message": r["leader_error"], "tx": r["tx"],
                    "consensus_result": r["consensus_result"]})
    # the same five negative cases, replayed offline against the bundles (no chain, no ECDSA)
    ordered = sorted(bundles, key=lambda b: b["body"]["seq"])
    for n in neg:
        meta = json.load(open(os.path.join(DATA, "cosigs", n["job"].replace(":", "_") + ".hex.json")))
        vid = meta["vid"]
        cand = {"body": meta["body"], "verdict": onc["verdicts"][vid]["verdict"], "cosigs": meta["cosigs"]}
        alone = receipt.check_bundle(cand, root)
        swapped = [cand if b["body"]["verdict_id"] == vid else b for b in ordered]
        whole = receipt.check_chain(swapped, root)
        n["offline_detected"] = (not alone["ok"]) or (not whole["ok"])
        n["offline_reason"] = "; ".join(alone["reasons"] or whole["problems"])[:160]
    with open(os.path.join(DATA, "negative_cases.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(neg[0].keys()))
        w.writeheader()
        w.writerows(neg)
    accepted_expected = [r for r in rows if r["expect"] == "accept"]
    accepted_ok = sum(1 for r in accepted_expected if r["leader_result_status"] == "return")

    # ---- fees
    def kind_of(r):
        if r["expect"] == "reject":
            return "attach (rejected)"
        if r["kind"] == "attach":
            return f"attach verified, {r['n_cosigs']} co-signatures"
        return r["kind"]

    groups = {}
    for r in rows:
        groups.setdefault(kind_of(r), []).append(r)
    fee_rows = []
    for k, rs in sorted(groups.items()):
        fee_rows.append({"kind": k, "n": len(rs),
                         "median_charged_gen": statistics.median(int(x["charged_wei"]) for x in rs) / GEN,
                         "median_calldata_bytes": statistics.median(int(x["calldata_bytes"]) for x in rs),
                         "median_receipt_bytes": statistics.median(int(x["receipt_bytes"] or 0) for x in rs),
                         "median_storage_fee_wei": statistics.median(int(x["storage_fee_wei"] or 0) for x in rs),
                         "median_leader_ms": statistics.median(int(x["leader_processing_time_ms"] or 0) for x in rs),
                         "median_decided_wall_s": statistics.median(float(x["decided_wall_s"] or 0) for x in rs)})
    with open(os.path.join(DATA, "fees_by_kind.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fee_rows[0].keys()))
        w.writeheader()
        w.writerows(fee_rows)
    fk = {r["kind"]: r for r in fee_rows}

    bench = rd("bench.json")
    proto = [r for r in bench["rows"] if r["scheme"] == "LMS_SHA256_M24_H10 / LMOTS_SHA256_N24_W8"][0]
    mldsa44 = [r for r in bench["rows"] if r["scheme"] == "ML-DSA-44"][0]
    slh128s = [r for r in bench["rows"] if r["scheme"] == "SLH-DSA-SHA2-128s"][0]
    ecdsa = [r for r in bench["rows"] if r["family"] == "ECDSA (today)"][0]
    one = bundles[0]["cosigs"][0]
    cosig_bytes = len(bytes.fromhex(receipt.encode_cosigs([one]))) - 1
    inv = list(csv.DictReader(open(os.path.join(DATA, "inventory.csv"))))
    cv = rd("cbom_validation.json")
    a2, a3 = fk.get("attach verified, 2 co-signatures"), fk.get("attach verified, 3 co-signatures")
    rec_fee = fk["record"]["median_charged_gen"]
    summary = {
        "date": "2026-12-04",
        "network": "studionet (chain 61999)",
        "contract": dep["address"],
        "transactions_sent": len(rows),
        "transaction_budget": 100,
        "accepted_as_expected": f"{accepted_ok} of {len(accepted_expected)}",
        "negative_cases_rejected_on_chain": f"{sum(n['rejected_on_chain'] for n in neg)} of {len(neg)}",
        "negative_cases_detected_offline": f"{sum(n['offline_detected'] for n in neg)} of {len(neg)}",
        "verdicts_recorded": len(bundles),
        "verdicts_pq_cosigned_and_verified_in_genvm": sum(1 for b in bundles if b["onchain"]["cosig_record"].get("mode") == "verified"),
        "verdicts_anchored_hash_only": sum(1 for b in bundles if b["onchain"]["cosig_record"].get("mode") == "anchored"),
        "offline_bundles_valid": sum(1 for x in chain["bundles"] if x["ok"]),
        "offline_chain_intact": not [p for p in chain["problems"] if "reused" not in p] and head_ok,
        "offline_leaf_reuse_flags": sum(1 for p in chain["problems"] if "reused" in p),
        "offline_check_ms_all_bundles": round(check_ms, 1),
        "onchain_leaf_records_match_signatures": leaf_ok,
        "parameter_set": com["parameter_set"],
        "committee": {"size": com["size"], "threshold": com["threshold"], "root": root},
        "lms_public_key_bytes": proto["public_key_bytes"],
        "lms_signature_bytes": proto["signature_bytes"],
        "cosignature_bytes_with_key_and_proof": cosig_bytes,
        "lms_signatures_per_key": proto["signatures_per_key"],
        "lms_keygen_ms": proto["keygen_ms"], "lms_sign_ms": proto["sign_ms"], "lms_verify_ms": proto["verify_ms"],
        "lms_verify_ms_contract_code_cpython": proto["verify_ms_contract_code"],
        "ecdsa_signature_bytes": ecdsa["signature_bytes"],
        "mldsa44_signature_bytes": mldsa44["signature_bytes"], "mldsa44_public_key_bytes": mldsa44["public_key_bytes"],
        "slhdsa128s_signature_bytes": slh128s["signature_bytes"], "slhdsa128s_sign_ms": slh128s["sign_ms"],
        "slh_dsa_acvp_sigver": bench["info"].get("slh_dsa_acvp_sigver"),
        "fee_record_gen": rec_fee,
        "fee_attach_2_cosigs_gen": a2 and a2["median_charged_gen"],
        "fee_attach_3_cosigs_gen": a3 and a3["median_charged_gen"],
        "fee_anchor_gen": fk["anchor"]["median_charged_gen"],
        "fee_decide_llm_gen": fk["decide"]["median_charged_gen"],
        "attach_3_cosigs_calldata_bytes": a3 and a3["median_calldata_bytes"],
        "attach_leader_ms_median_3_cosigs": a3 and a3["median_leader_ms"],
        "record_leader_ms_median": fk["record"]["median_leader_ms"],
        "storage_fee_charged_wei_max": max(int(r["storage_fee_wei"] or 0) for r in rows),
        "inventory_rows": len(inv),
        "inventory_by_exposure": {e: sum(1 for r in inv if r["exposure"] == e) for e in sorted({r["exposure"] for r in inv})},
        "inventory_high_impact": sum(1 for r in inv if r["impact"].startswith("High")),
        "inventory_forgery_high": [r["id"] for r in inv if r["exposure"] == "forgery" and r["impact"].startswith("High")],
        "cbom_spec": "CycloneDX 1.6", "cbom_components": cv["components"], "cbom_crypto_assets": cv["crypto_assets"],
        "cbom_schema_errors": len(cv.get("errors", [])) if cv.get("validated") else None,
    }
    json.dump(summary, open(os.path.join(DATA, "summary.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
