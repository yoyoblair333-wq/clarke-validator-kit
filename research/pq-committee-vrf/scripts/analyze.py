#!/usr/bin/env python3
"""Offline: rebuild every headline number from data/ (no network) and write data/summary.json.

    python3 scripts/analyze.py            (add --bench to re-time local verification into data/bench_local.json)

Derivation A (this file, the pqvrf package): re-verifies the on-chain run from the saved blobs and the saved
transactions (data/live/txs/*.json.gz, parsed here independently of tx_table.csv), replays the six tampers
offline, recomputes every committee, and reads the C2 / C4 outputs.
Derivation B (js/verify.mjs, written separately, @noble/hashes): data/crosscheck_js_{offline,live}.json.
reproduce.py compares A and B number by number.
"""
import base64, csv, gzip, hashlib, json, os, statistics, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqvrf import core  # noqa: E402

DATA = os.path.join(ROOT, "data")
LIVE = os.path.join(DATA, "live")
GEN = 10 ** 18


def rd(*p):
    return json.load(open(os.path.join(DATA, *p)))


def kc(b):
    from Crypto.Hash import keccak
    return keccak.new(digest_bits=256, data=b).digest()


def tx_raw(job):
    return json.load(gzip.open(os.path.join(LIVE, "txs", job.replace(":", "_") + ".json.gz")))


def raw_fields(t):
    """Second parse of the raw transaction (independent of fetch_results.extract)."""
    fa = t["data"]["fee_accounting"]
    lr = t["consensus_data"]["leader_receipt"][0]
    res = lr.get("result") or {}
    msg = base64.b64decode(res.get("raw") or "")[1:].decode("utf-8", "replace") if res.get("status") != "return" else ""
    return {"charged_wei": int(fa.get("primary_fee_spent") or 0) + int(fa.get("message_fee_consumed") or 0),
            "status": res.get("status"), "message": msg, "leader_ms": lr.get("processing_time"),
            "calldata_bytes": len(base64.b64decode(t["data"]["calldata"] if isinstance(t["data"]["calldata"], str)
                                                   else t["data"]["calldata"]["base64"]))}


def live_replay(run):
    """Re-verify the on-chain run with pqvrf.core from the saved blobs (derivation A)."""
    depth, k = run["depth"], run["k"]
    reg = bytes.fromhex(run["register_blob_hex"])
    roots, firsts, w = {}, {}, {}
    for j in range(0, len(reg), 66):
        i = int.from_bytes(reg[j:j + 2], "big")
        roots[i] = reg[j + 2:j + 34]
        firsts[i] = 1
        w[i] = core.pq_weight(int.from_bytes(reg[j + 34:j + 50], "big"), int.from_bytes(reg[j + 50:j + 66], "big"))
    beacon = core.pq_genesis_beacon([roots[i] for i in sorted(roots)], run["genesis_entropy"].encode())
    genesis_ok = beacon.hex() == run["genesis_beacon_onchain"]
    match = bmatch = proofs = 0
    for ep in run["epochs"]:
        items = core.decode_batch(bytes.fromhex(ep["blob_hex"]), depth)
        com, nxt, rev = core.run_epoch(ep["epoch"], beacon, items, roots, firsts, w, depth, k)
        proofs += len(rev)
        match += com == ep["committee_onchain"] == ep["returned_committee"]
        bmatch += beacon.hex() == ep["beacon_onchain"] and nxt.hex() == ep["next_beacon_onchain"]
        beacon = nxt
    tam = []
    for t in run["tampers"]:
        if t["method"] == "register_batch":
            code = "E_ROOT_COMMITTED" if int.from_bytes(bytes.fromhex(t["blob_hex"])[:2], "big") in roots else "ACCEPTED"
        else:
            try:
                core.run_epoch(t["epoch"], bytes.fromhex(t["beacon"]), core.decode_batch(bytes.fromhex(t["blob_hex"]), depth),
                               roots, firsts, w, depth, k)
                code = "ACCEPTED"
            except ValueError as e:
                code = str(e)
        tam.append({"case": t["case"], "expected": t["expected"], "python": code, "ok": code == t["expected"]})
    on = run["onion"]
    last = {}
    tips = bytes.fromhex(on["register_blob_hex"])
    for j in range(0, len(tips), 34):
        last[int.from_bytes(tips[j:j + 2], "big")] = tips[j + 2:j + 34]
    ob = core.pq_genesis_beacon([tips[j + 2:j + 34] for j in range(0, len(tips), 34)],
                                ("onion" + on["genesis_entropy"]).encode()) if on.get("genesis_entropy") else \
        bytes.fromhex(on["genesis_beacon_onchain"])
    omatch = 0
    for ep in on["epochs"]:
        b = bytes.fromhex(ep["blob_hex"])
        rev = {int.from_bytes(b[j:j + 2], "big"): b[j + 2:j + 34] for j in range(0, len(b), 34)}
        ok = all(kc(y) == last[i] for i, y in rev.items())
        omatch += ok and core.pq_draw(rev, w, ob, k) == ep["committee_onchain"]
        last.update(rev)
        ob = core.pq_next_beacon(ep["epoch"], ob, rev)
    return {"genesis_beacon_matches": genesis_ok, "proofs_verified": proofs,
            "committees_match": "%d of %d" % (match, len(run["epochs"])),
            "beacons_match": "%d of %d" % (bmatch, len(run["epochs"])),
            "tampers_rejected_as_planned": "%d of %d" % (sum(t["ok"] for t in tam), len(tam)), "tampers": tam,
            "onion_epochs_match": "%d of %d" % (omatch, len(on["epochs"])),
            "onion_genesis_from_entropy": bool(on.get("genesis_entropy"))}, roots, firsts, w


def bench(run, roots, firsts, w):
    ep = run["epochs"][0]
    items = core.decode_batch(bytes.fromhex(ep["blob_hex"]), run["depth"])
    beacon = bytes.fromhex(ep["beacon_onchain"])
    ts = []
    for _ in range(50):
        t = time.perf_counter()
        for i, p in items:
            core.pq_verify_proof(roots[i], firsts[i], run["depth"], ep["epoch"], p)
        ts.append((time.perf_counter() - t) / len(items))
    td = []
    rev = {i: p[4:36] for i, p in items}
    for _ in range(50):
        t = time.perf_counter()
        core.pq_draw(rev, w, beacon, run["k"])
        td.append(time.perf_counter() - t)
    tk = []
    y = rev[0]
    for _ in range(2000):
        t = time.perf_counter()
        kc(y)
        tk.append(time.perf_counter() - t)
    return {"python_verify_one_proof_us_median": round(statistics.median(ts) * 1e6, 1),
            "python_draw_48_validators_ms_median": round(statistics.median(td) * 1e3, 3),
            "python_keccak_one_reveal_us_median_pycryptodome": round(statistics.median(tk) * 1e6, 2),
            "sha256_calls_per_proof": 1 + run["depth"], "sha256_calls_per_score": 1, "keccak_calls_per_onion_reveal": 1,
            "n_repeats": {"verify": 50, "draw": 50, "keccak": 2000}, "note": "CPython on the study sandbox, single thread; indicative"}


def main():
    pre = rd("prereg.json")
    sim, c2, c4 = rd("offline", "sim_summary.json"), rd("c2_stats.json"), rd("c4_withholding.json")
    jso, jsl = rd("crosscheck_js_offline.json"), rd("crosscheck_js_live.json")
    run = rd("live", "run.json")
    onc = rd("live", "onchain.json")
    rows = list(csv.DictReader(open(os.path.join(LIVE, "tx_table.csv"))))
    txlog = {}
    for line in open(os.path.join(LIVE, "tx_log.jsonl")):
        r = json.loads(line)
        txlog.setdefault(r["job"], {}).update(r)
    A, roots, firsts, w = live_replay(run)

    raw = {r["job"]: raw_fields(tx_raw(r["job"])) for r in rows}
    kinds = {}
    for r in rows:
        kinds.setdefault(r["kind"], []).append(r["job"])
    epochs_ok = sum(1 for j in kinds["epoch"] if raw[j]["status"] == "return" and txlog[j].get("cur_after") ==
                    int(j.split(":")[1]) + 1)
    tam_chain = []
    for j in kinds["tamper"]:
        exp = txlog[j]["expect"]
        tam_chain.append({"case": j.split(":")[1], "expected": exp, "rejected": raw[j]["status"] != "return",
                          "message": raw[j]["message"][:120], "code_matches": exp in raw[j]["message"].split(" ")[1:2],
                          "epoch_unchanged": txlog[j].get("cur_after") == 11})
    tam_ok = sum(t["rejected"] and t["code_matches"] and t["epoch_unchanged"] for t in tam_chain)

    def med(js, key):
        return statistics.median(raw[j][key] for j in js)

    def med_csv(js, key):
        return statistics.median(int(next(r for r in rows if r["job"] == j)[key] or 0) for j in js)
    fee = {"epoch_reveal_48_proofs": {"n": len(kinds["epoch"]), "median_gen": med(kinds["epoch"], "charged_wei") / GEN,
                                      "distinct_wei": sorted({raw[j]["charged_wei"] for j in kinds["epoch"]}),
                                      "median_calldata_bytes": med(kinds["epoch"], "calldata_bytes"),
                                      "median_leader_ms": med(kinds["epoch"], "leader_ms")},
           "onion_keccak_epoch_48_reveals": {"n": len(kinds["onion"]), "median_gen": med(kinds["onion"], "charged_wei") / GEN,
                                             "distinct_wei": sorted({raw[j]["charged_wei"] for j in kinds["onion"]}),
                                             "median_calldata_bytes": med(kinds["onion"], "calldata_bytes"),
                                             "median_leader_ms": med(kinds["onion"], "leader_ms")},
           "tamper": {"n": len(kinds["tamper"]), "median_gen": med(kinds["tamper"], "charged_wei") / GEN},
           "all_tx_fees_wei_distinct": sorted({raw[j]["charged_wei"] for j in raw}),
           "total_gen": sum(raw[j]["charged_wei"] for j in raw) / GEN,
           "storage_fee_wei_max": max(int(r["storage_fee_wei"] or 0) for r in rows),
           "csv_crosscheck_epoch_median_wei": med_csv(kinds["epoch"], "charged_wei"),
           "csv_crosscheck_onion_median_wei": med_csv(kinds["onion"], "charged_wei")}
    pol = tx_raw(kinds["epoch"][0])["data"]["fee_accounting"]["policy_snapshot"]
    fee["hypothetical_if_calldata_were_charged"] = {
        "basis": "policy_snapshot.calldata_gas_per_byte x receipt_gas_price of these transactions; NOT what studionet charged",
        "calldata_gas_per_byte": pol["calldata_gas_per_byte"], "gas_price_wei": pol["receipt_gas_price"],
        "epoch_reveal_gen": med(kinds["epoch"], "calldata_bytes") * pol["calldata_gas_per_byte"] * pol["receipt_gas_price"] / GEN,
        "onion_epoch_gen": med(kinds["onion"], "calldata_bytes") * pol["calldata_gas_per_byte"] * pol["receipt_gas_price"] / GEN}
    fee["ratio_epoch_vs_onion"] = fee["epoch_reveal_48_proofs"]["median_gen"] / fee["onion_keccak_epoch_48_reveals"]["median_gen"]
    fee["per_validator_epoch_gen"] = fee["epoch_reveal_48_proofs"]["median_gen"] / 48

    blob_len = len(bytes.fromhex(run["epochs"][0]["blob_hex"]))
    proof_bytes_measured = blob_len // 48 - 2
    S = {
        "date": "2026-12-04", "network": "studionet (chain 61999)", "contract": onc["address"],
        "prereg_created_utc": pre["created_utc"],
        "prereg_sha256": hashlib.sha256(open(os.path.join(DATA, "prereg.json"), "rb").read()).hexdigest(),
        "first_tx_sent_utc": min(r.get("sent_at", "9") for r in txlog.values() if r.get("sent_at")),
        "transactions_sent": len(rows), "transaction_budget": 40,
        # C1
        "c1_epochs_accepted_in_genvm": "%d of %d" % (epochs_ok, len(kinds["epoch"])),
        "c1_proofs_verified_in_genvm": epochs_ok * 48,
        "c1_tampers_rejected_on_chain_with_planned_code": "%d of %d" % (tam_ok, len(tam_chain)),
        "c1_tampers_rejected_offline_python": A["tampers_rejected_as_planned"],
        "c1_tampers_rejected_offline_js": jsl["tampers_rejected_as_planned"],
        "c1_pass": epochs_ok == 20 and tam_ok == 6 and A["tampers_rejected_as_planned"] == "6 of 6"
        and jsl["tampers_rejected_as_planned"] == "6 of 6",
        # C2
        "c2_offline_epochs": sim["epochs"], "c2_offline_proofs_verified_python": sim["proofs_verified"],
        "c2_primary_first_seat_chi2": c2["primary_first_seat"]["x2_scipy"], "c2_primary_df": 47,
        "c2_primary_p": c2["primary_first_seat"]["p_scipy"],
        "c2_secondary_inclusion_x2": c2["secondary_inclusion"]["x2"],
        "c2_secondary_inclusion_p_mc": c2["secondary_inclusion"]["p_mc_null_1000"],
        "c2_beta_hat_first_seat": c2["beta_fit_first_seat_sqrt_draw"],
        "c2_power_control_linear_p": c2["power_control_linear_hash_draw"]["p"],
        "c2_power_control_linear_flagged": c2["power_control_linear_hash_draw"]["flagged_p_lt_0.01"],
        "c2_calibration_false_alarm_rate": c2["calibration_sqrt_histories"]["rate"],
        "c2_power_linear_rate": c2["power_linear_histories"]["rate"],
        "c2_power_by_true_beta": c2["power_by_true_beta_primary_test"],
        "c2_validators_flagged_bonferroni": c2["validators_flagged_bonferroni"],
        "c2_onchain_committees_match_python": A["committees_match"],
        "c2_onchain_committees_match_js": jsl["committees_match"],
        "c2_pass": c2["primary_first_seat"]["pass_p_gt_0.01"] and c2["secondary_inclusion"]["pass_p_gt_0.01"]
        and c2["power_control_linear_hash_draw"]["flagged_p_lt_0.01"] and A["committees_match"] == "20 of 20"
        and jsl["committees_match"] == "20 of 20",
        # JS cross-check
        "js_offline_proofs_verified": jso["proofs_verified"], "js_offline_committees_sqrt_match": jso["committees_sqrt_match"],
        "js_offline_committees_linear_match": jso["committees_linear_match"],
        "js_offline_stream_sha256_matches_python": jso["stream_sha256"] == sim["proof_stream_sha256"],
        "js_live_proofs_verified": jsl["proofs_verified"], "js_live_beacons_match": jsl["beacons_match"],
        "js_onion_epochs_match": jsl["onion_epochs_match"],
        "js_primary_chi2": round(jso["chi2_first_seat_sqrt_vs_sqrt"]["x2"], 4),
        "js_primary_p": jso["chi2_first_seat_sqrt_vs_sqrt"]["p"],
        # C3
        "c3_proof_bytes_depth16": core.pq_proof_len(16), "c3_proof_bytes_measured_in_blob": proof_bytes_measured,
        "c3_pass": core.pq_proof_len(16) <= 563 and proof_bytes_measured == core.pq_proof_len(16),
        "c3_epoch_blob_bytes_48_validators": blob_len,
        "c3_fees": fee,
        "c3_bench": json.load(open(os.path.join(DATA, "bench_local.json"))) if os.path.exists(
            os.path.join(DATA, "bench_local.json")) else None,
        # C4
        "c4_worst_ratio_exact": c4["worst_ratio_exact"], "c4_bound": 2.0, "c4_pass": c4["pass"],
        "c4_exact_by_k": c4["exact_by_k"], "c4_mc_ci95_misses": c4["mc_ci95_misses"],
        "c4_mc_vs_exact_joint_chi2": c4["mc_vs_exact_joint_chi2"],
        "c4_mc_smallest_k5_ratio": next(r["ratio_mc"] for r in c4["monte_carlo_real_protocol"] if r["k"] == 5),
        "c4_not_pre_registered": c4["not_pre_registered"],
        "python_live_replay": A, "tamper_on_chain": tam_chain,
    }
    if "--bench" in sys.argv:
        json.dump(bench(run, roots, firsts, w), open(os.path.join(DATA, "bench_local.json"), "w"), indent=1)
        S["c3_bench"] = json.load(open(os.path.join(DATA, "bench_local.json")))
    S["all_claims_pass"] = S["c1_pass"] and S["c2_pass"] and S["c3_pass"] and S["c4_pass"]
    json.dump(S, open(os.path.join(DATA, "summary.json"), "w"), indent=1)
    print(json.dumps({k: S[k] for k in S if k.startswith(("c1_", "c3_proof", "c4_worst", "all_"))}, indent=1))


if __name__ == "__main__":
    main()
