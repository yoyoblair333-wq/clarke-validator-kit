#!/usr/bin/env python3
"""Offline: build the verdict bundles and data/summary.json from saved data (no network).

    python3 scripts/analyze.py            # keeps the recorded offline-check timing
    python3 scripts/analyze.py --retime   # re-measure it (the README quotes the recorded value)

Reads data/committee.json, deployment.json, onchain_records.json, reuse_test/*, cosigs/,
tx_table.csv, txs/*.json.gz, bench.json, inventory.csv, cbom_validation.json.
Writes data/bundles/<verdict>.json and data/reuse_test/bundles/<verdict>.json
(self-contained, checkable with verify.py alone), data/chain_check.json,
data/leaf_audit.json, data/negative_cases.csv, data/fees_by_kind.csv, data/summary.json.
"""
import csv, gzip, json, os, statistics, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from qdv import lms, receipt  # noqa: E402

DATA = os.path.join(ROOT, "data")
GEN = 10 ** 18
GWEI = 10 ** 9


def rd(p):
    return json.load(open(os.path.join(DATA, p)))


def pinned_of(com):
    return {k: com[k] for k in ("root", "threshold", "size", "pin")}


def build_bundles(onc, dep, by_job, pinned, prefix, outdir):
    os.makedirs(outdir, exist_ok=True)
    out = []
    for vid, rec in sorted(onc["verdicts"].items(), key=lambda kv: kv[1]["body"]["seq"]):
        cos_rec = rec.get("cosig") or {}
        mode = cos_rec.get("mode")
        job = prefix + ("attach:" if mode == "verified" else "anchor:") + vid
        meta_path = os.path.join(DATA, "cosigs", job.replace(":", "_") + ".hex.json")
        cosigs = json.load(open(meta_path))["cosigs"] if mode and os.path.exists(meta_path) else []
        if mode == "anchored":
            blob = bytes.fromhex(receipt.encode_cosigs(cosigs))
            assert receipt.sha256(blob).hex() == cos_rec["bundle_sha256"], vid
        b = {"format": "GLQDV bundle v2", "body": rec["body"], "verdict": rec["verdict"], "cosigs": cosigs,
             "onchain": {"chain_id": rec["body"]["chain_id"], "contract": dep["address"], "cosig_record": cos_rec,
                         "record_tx": (by_job.get(prefix + "record:" + vid) or by_job.get("decide:" + vid) or {}).get("tx"),
                         "cosig_tx": (by_job.get(job) or {}).get("tx")},
             "pinned_committee": pinned}
        json.dump(b, open(os.path.join(outdir, f"{vid}.json"), "w"), indent=1, sort_keys=True)
        out.append(b)
    return out


def leaf_audit(published):
    """published: [(pub_hex, sig_hex, where)]. Every (pub, q) must carry exactly one distinct
    signature byte string; two different signatures from one leaf = a burned one-time key."""
    groups = {}
    for pub, sig, where in published:
        groups.setdefault((pub, lms.lms_sig_q(bytes.fromhex(sig))), {}).setdefault(sig, []).append(where)
    burned = [{"pub": p, "q": q, "distinct_signatures": len(v), "where": sorted(w for ws in v.values() for w in ws)}
              for (p, q), v in sorted(groups.items()) if len(v) > 1]
    return {"published_signatures": len(published), "distinct_leaves": len(groups), "burned_leaves": burned}


def main():
    retime = "--retime" in sys.argv
    com, dep, onc = rd("committee.json"), rd("deployment.json"), rd("onchain_records.json")
    rcom, rdep, ronc = rd("reuse_test/committee.json"), rd("reuse_test/deployment.json"), rd("reuse_test/onchain_records.json")
    pinned, rpinned = pinned_of(com), pinned_of(rcom)
    assert receipt.pinned_params(com["root"], com["threshold"], com["size"])["pin"] == com["pin"]
    rows = list(csv.DictReader(open(os.path.join(DATA, "tx_table.csv"))))
    by_job = {r["job"]: r for r in rows}

    bundles = build_bundles(onc, dep, by_job, pinned, "", os.path.join(DATA, "bundles"))
    rbundles = build_bundles(ronc, rdep, by_job, rpinned, "rt-", os.path.join(DATA, "reuse_test", "bundles"))

    old = rd("summary.json") if os.path.exists(os.path.join(DATA, "summary.json")) else {}
    t = time.perf_counter()
    chain = receipt.check_chain(bundles, pinned)
    check_ms = round((time.perf_counter() - t) * 1000, 1)
    if not retime and old.get("offline_check_ms_all_bundles") and old.get("contract") == dep["address"]:
        check_ms = old["offline_check_ms_all_bundles"]
    head_ok = chain["head"] == onc["info"]["head"]
    rchain = receipt.check_chain(rbundles, rpinned)
    json.dump({"pinned": pinned, "head_matches_contract": head_ok, **chain,
               "reuse_test": {"pinned": rpinned, "head_matches_contract": rchain["head"] == ronc["info"]["head"], **rchain}},
              open(os.path.join(DATA, "chain_check.json"), "w"), indent=1)
    leaf_ok = all(
        sorted((s["index"], s["q"]) for s in (b["onchain"]["cosig_record"].get("signers") or [])) ==
        sorted((c["index"], int(c["sig"][:8], 16)) for c in b["cosigs"])
        for b in bundles + rbundles if b["onchain"]["cosig_record"].get("mode") == "verified")

    # ---- one-time-key audit over EVERY signature published, accepted or rejected
    prod_pubs, rt_pubs = set(com["public_keys"]), set(rcom["public_keys"])
    published = {"production": [], "reusetest": []}
    for f in sorted(os.listdir(os.path.join(DATA, "cosigs"))):
        if not f.endswith(".hex.json"):
            continue
        for c in json.load(open(os.path.join(DATA, "cosigs", f)))["cosigs"]:
            k = "production" if c["pub"] in prod_pubs else "reusetest" if c["pub"] in rt_pubs else None
            if k:
                published[k].append((c["pub"], c["sig"], f[:-9]))
    audit = {k: leaf_audit(v) for k, v in published.items()}
    json.dump(audit, open(os.path.join(DATA, "leaf_audit.json"), "w"), indent=1)

    # ---- negatives, replayed offline against the bundles (no chain, no ECDSA)
    neg = []
    for r in rows:
        if r["expect"] != "reject":
            continue
        meta = json.load(open(os.path.join(DATA, "cosigs", r["job"].replace(":", "_") + ".hex.json")))
        is_rt = r["contract"] == "reusetest"
        pin, bl, rec = (rpinned, rbundles, ronc) if is_rt else (pinned, bundles, onc)
        vid = meta["vid"]
        cand = {"body": meta["body"], "verdict": rec["verdicts"][vid]["verdict"], "cosigs": meta["cosigs"]}
        alone = receipt.check_bundle(cand, pin)
        ordered = sorted(bl, key=lambda b: b["body"]["seq"])
        swapped = [cand if b["body"]["verdict_id"] == vid else b for b in ordered]
        if vid not in [b["body"]["verdict_id"] for b in ordered]:
            swapped = sorted(ordered + [cand], key=lambda b: b["body"]["seq"])
        whole = receipt.check_chain(swapped, pin)
        neg.append({"job": r["job"], "contract": r["contract"], "rejected_on_chain": r["leader_result_status"] != "return",
                    "message": r["leader_error"], "tx": r["tx"], "consensus_result": r["consensus_result"],
                    "offline_detected": (not alone["ok"]) or (not whole["ok"]),
                    "offline_reason": "; ".join(alone["reasons"] or whole["problems"])[:160]})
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
        ch = [int(x["charged_wei"]) for x in rs]
        fee_rows.append({"kind": k, "n": len(rs),
                         "median_charged_gen": statistics.median(ch) / GEN,
                         "min_charged_gwei": round(min(ch) / GWEI, 3), "max_charged_gwei": round(max(ch) / GWEI, 3),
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
    non_llm = [int(r["charged_wei"]) for r in rows if r["kind"] != "decide"]
    llm = [int(r["charged_wei"]) for r in rows if r["kind"] == "decide"]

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
    xv = rd("pyhsslms_crosscheck.json") if os.path.exists(os.path.join(DATA, "pyhsslms_crosscheck.json")) else {}
    summary = {
        "date": "2026-12-04",
        "receipt_format": 2,
        "network": "studionet (chain 61999)",
        "contract": dep["address"],
        "reuse_test_contract": rdep["address"],
        "transactions_sent": len(rows),
        "transactions_production": sum(1 for r in rows if r["contract"] == "production"),
        "transactions_reuse_test": sum(1 for r in rows if r["contract"] == "reusetest"),
        "transaction_budget": 45,
        "accepted_as_expected": f"{accepted_ok} of {len(accepted_expected)}",
        "negative_cases_rejected_on_chain": f"{sum(n['rejected_on_chain'] for n in neg)} of {len(neg)}",
        "negative_cases_detected_offline": f"{sum(n['offline_detected'] for n in neg)} of {len(neg)}",
        "verdicts_recorded": len(bundles),
        "verdicts_pq_cosigned_and_verified_in_genvm": sum(1 for b in bundles if b["onchain"]["cosig_record"].get("mode") == "verified"),
        "verdicts_anchored_hash_only": sum(1 for b in bundles if b["onchain"]["cosig_record"].get("mode") == "anchored"),
        "offline_bundles_valid": sum(1 for x in chain["bundles"] if x["ok"]),
        "offline_chain_intact": not [p for p in chain["problems"] if "reused" not in p] and head_ok,
        "offline_leaf_reuse_flags": sum(1 for p in chain["problems"] if "reused" in p),
        "offline_check_ms_all_bundles": check_ms,
        "onchain_leaf_records_match_signatures": leaf_ok,
        "production_signatures_published": audit["production"]["published_signatures"],
        "production_leaves_burned": len(audit["production"]["burned_leaves"]),
        "reuse_test_leaves_burned_by_design": len(audit["reusetest"]["burned_leaves"]),
        "pyhsslms_crosscheck": xv.get("result"),
        "parameter_set": com["parameter_set"],
        "committee": pinned,
        "reuse_test_committee": rpinned,
        "superseded_v1_root": rd("superseded-v1/committee.json")["root"],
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
        "fee_record_gen": fk["record"]["median_charged_gen"],
        "fee_attach_2_cosigs_gen": a2 and a2["median_charged_gen"],
        "fee_attach_3_cosigs_gen": a3 and a3["median_charged_gen"],
        "fee_anchor_gen": fk["anchor"]["median_charged_gen"],
        "fee_decide_llm_gen": fk["decide"]["median_charged_gen"],
        "fee_non_llm_gwei_min": round(min(non_llm) / GWEI, 3), "fee_non_llm_gwei_max": round(max(non_llm) / GWEI, 3),
        "fee_llm_decide_gwei_min": round(min(llm) / GWEI, 3), "fee_llm_decide_gwei_max": round(max(llm) / GWEI, 3),
        "attach_2_cosigs_calldata_bytes": a2 and a2["median_calldata_bytes"],
        "attach_3_cosigs_calldata_bytes": a3 and a3["median_calldata_bytes"],
        "attach_leader_ms_median_2_cosigs": a2 and a2["median_leader_ms"],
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
