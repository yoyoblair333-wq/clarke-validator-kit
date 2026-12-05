"""Post-quantum vote-signature byte budget for GenLayer consensus (Bradbury).

Standard library only, no network. Reads data/inputs/ and data/sources/,
writes data/results.json and data/per_round.csv.
"""
import csv
import json
import math
import os
import statistics
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(HERE, "data", "inputs")
SRC = os.path.join(HERE, "data", "sources")
OUT = os.path.join(HERE, "data")

ECDSA = "ECDSA-secp256k1"
PQ = ["ML-DSA-44", "FN-DSA-512 (Falcon-512)", "SLH-DSA-SHA2-128s", "leanSig/XMSS"]
SEATS = [5, 7, 11, 13, 17, 19, 23, 49]  # observed: Bradbury 5/7/13, studionet 7/11/17/19, retired deployment 23 and 43-49


def load(name, d=INP):
    with open(os.path.join(d, name)) as f:
        return json.load(f)


# ---------- RLP (only what a type-2 transaction needs) ----------
def rlp_decode(b, i=0):
    p = b[i]
    if p < 0x80:
        return b[i:i + 1], i + 1
    if p < 0xb8:
        n = p - 0x80
        return b[i + 1:i + 1 + n], i + 1 + n
    if p < 0xc0:
        ll = p - 0xb7
        n = int.from_bytes(b[i + 1:i + 1 + ll], "big")
        s = i + 1 + ll
        return b[s:s + n], s + n
    if p < 0xf8:
        n, s = p - 0xc0, i + 1
    else:
        ll = p - 0xf7
        n = int.from_bytes(b[i + 1:i + 1 + ll], "big")
        s = i + 1 + ll
    out, j = [], s
    while j < s + n:
        item, j = rlp_decode(b, j)
        out.append(item)
    return out, s + n


def rlp_len_bytes(n):
    """Encoded length of a byte string of length n. A single byte below 0x80 encodes as itself;
    item_len() handles that case, so here n == 1 means a byte >= 0x80 (2 bytes encoded)."""
    if n <= 55:
        return 1 + n
    return 1 + len(n.to_bytes((n.bit_length() + 7) // 8, "big")) + n


def list_prefix(payload):
    if payload <= 55:
        return 1
    return 1 + len(payload.to_bytes((payload.bit_length() + 7) // 8, "big"))


def item_len(x):
    if isinstance(x, list):
        p = sum(item_len(y) for y in x)
        return list_prefix(p) + p
    n = len(x)
    if n == 1 and x[0] < 0x80:
        return 1
    return rlp_len_bytes(n)


def null_control():
    """Decompose every saved raw signed transaction (legacy and type 2) into envelope, calldata
    and signature fields, check the decomposition re-adds to the raw length, then predict each
    length with a model that uses one constant envelope and signature field per type."""
    s = load("qe_owner_tx_samples.json")["samples"]
    rows = []
    for addr, t in sorted(s.items()):
        raw = bytes.fromhex(t["raw"][2:])
        if raw[0] == 2:
            typ, off, di, sig_idx = 2, 1, 7, (9, 12)
        else:
            assert raw[0] >= 0xc0, "unexpected transaction type"
            typ, off, di, sig_idx = 0, 0, 5, (6, 9)
        fields, end = rlp_decode(raw, off)
        assert end == len(raw) and len(fields) == {2: 12, 0: 9}[typ]
        data_item = item_len(fields[di])
        sig_items = sum(item_len(x) for x in fields[sig_idx[0]:sig_idx[1]])
        payload = sum(item_len(x) for x in fields)
        recomposed = off + list_prefix(payload) + payload
        rows.append({"type": typ, "raw_len": len(raw), "recomposed": recomposed,
                     "calldata": len(fields[di]), "data_item": data_item, "sig_items": sig_items,
                     "envelope": len(raw) - data_item - sig_items})
    med = {}
    for typ in (0, 2):
        rs = [r for r in rows if r["type"] == typ]
        med[typ] = (statistics.median(r["envelope"] for r in rs), statistics.median(r["sig_items"] for r in rs))
    errs = []
    for r in rows:
        e, g = med[r["type"]]
        r["model_pred"] = e + r["data_item"] + g
        errs.append(abs(r["model_pred"] - r["raw_len"]) / r["raw_len"])
    tot_obs = sum(r["raw_len"] for r in rows)
    tot_pred = sum(r["model_pred"] for r in rows)
    exact = sum(r["recomposed"] == r["raw_len"] for r in rows)
    t2 = [r for r in rows if r["type"] == 2]
    with open(os.path.join(OUT, "null_control.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return {
        "n_raw_transactions": len(rows),
        "by_type": {"legacy": len(rows) - len(t2), "type2": len(t2)},
        "exact_decomposition_matches": exact,
        "type2_envelope_bytes_median": med[2][0],
        "type2_envelope_bytes_range": [min(r["envelope"] for r in t2), max(r["envelope"] for r in t2)],
        "type2_signature_field_bytes_median": med[2][1],
        "signature_field_bytes_range_all": [min(r["sig_items"] for r in rows), max(r["sig_items"] for r in rows)],
        "constant_envelope_model_max_rel_err": round(max(errs), 4),
        "constant_envelope_model_median_rel_err": round(statistics.median(errs), 4),
        "constant_envelope_model_total_rel_err": round(abs(tot_pred - tot_obs) / tot_obs, 5),
        "pass_rule": "prereg: max relative error <= 1% over every saved raw transaction",
        "pass_exact_decomposition": exact == len(rows),
        "pass_constant_model_max": max(errs) <= 0.01,
        "pass_constant_model_total": abs(tot_pred - tot_obs) / tot_obs <= 0.01,
        "vote_transactions_raw_saved": False,
        "scope": "owner/admin transactions saved by research/quantum-exposure; no raw Bradbury vote transaction is saved in the kit",
    }


# ---------- consensus transaction sizes (ECDSA today) ----------
def vote_tx_sizes(env, sigf):
    """Calldata per consensus transaction type. Observed values come from the 12 sampled
    Bradbury transactions (calldata length only, no raw bytes); others are estimates."""
    samp = list(csv.DictReader(open(os.path.join(INP, "qe_sample_transactions.csv"))))
    by_topic = {}
    for r in samp:
        by_topic.setdefault(r["first_event_topic0_prefix"], set()).add(int(r["input_bytes"]))
    commit = sorted(by_topic["0xc5dd23f5"])  # VoteCommitted, via validator wallet
    activ = sorted(by_topic["0x1081f763"])   # TransactionActivated, via validator wallet
    final = sorted(by_topic.get("0x321324bd", set()) | by_topic.get("0xf5c94994", set()))  # finalize call, selector 0xd99bf203
    unk740 = sorted(by_topic.get("0xbcc19fbe", set()))
    assert commit == [132] and activ == [548] and final == [68] and unk740 == [740]
    cd = {
        # name: (point, low, high, kind)
        "commit": (132, 132, 132, "observed (4 of 12 samples, VoteCommitted)"),
        # ABI revealVote(bytes32,bytes32,uint8,bytes32,uint256,uint256) = 196 bytes; the wallet
        # wrapper added 32 bytes to commitVote (100 -> 132), so 228; high allows a second wrapper word set
        "reveal": (228, 196, 292, "estimate: genlayer-py consensus ABI revealVote 196 bytes + 32-byte wallet wrapper seen on commits"),
        # proposeReceipt carries the receipt as bytes; one sampled wallet call of 740 bytes emitted an
        # event outside the decoded set. Range from the bare ABI head to a 2 KB receipt
        "proposal": (740, 356, 2048, "estimate: unclassified 740-byte wallet call taken as the point; range from ABI head (356) to a 2 KB receipt"),
        "activation": (548, 548, 548, "observed (1 sample, TransactionActivated)"),
        "finalize": (68, 68, 68, "observed (6 samples, selector 0xd99bf203)"),
    }

    def tx(c):
        return env + rlp_len_bytes(c) + sigf
    return {k: {"calldata": v[0], "calldata_range": [v[1], v[2]], "basis": v[3],
                "tx_bytes": tx(v[0]), "tx_bytes_range": [tx(v[1]), tx(v[2])]} for k, v in cd.items()}


def pq_sig_field(sig, pk, registered):
    """Bytes of the authentication fields when (yParity, r, s) is replaced by one signature
    string, plus a public-key string when the key is not registered."""
    b = rlp_len_bytes(sig)
    if not registered and pk:
        b += rlp_len_bytes(pk)
    return b


def main():
    sizes = load("scheme_sizes.json", SRC)
    agg = load("aggregation.json", SRC)
    fh = load("full_history_stats.json")
    sib = load("sibling_excerpts.json")
    br = fh["bradbury"]

    nc = null_control()
    env, sigf = nc["type2_envelope_bytes_median"], nc["type2_signature_field_bytes_median"]
    txs = vote_tx_sizes(env, sigf)

    # ---- busiest day (no per-day series is saved; derived from 10k-block windows) ----
    t0 = datetime(2026, 11, 25, 12, 18, tzinfo=timezone.utc).timestamp()
    b0 = br["first_block"]
    b1, t1 = sib["quantum_exposure_head"]["head_block"], sib["quantum_exposure_head"]["head_time_unix"]
    bpd = (b1 - b0) / ((t1 - t0) / 86400)
    win = br["set_growth_by_10k_window"]
    counts = [w[1] for w in win]
    k = counts.index(max(counts))
    frac = bpd / 10000 - 1  # share of a day beyond one full window
    neigh = max(counts[k - 1] if k > 0 else 0, counts[k + 1] if k + 1 < len(counts) else 0)
    day_point = max(counts) + frac * neigh
    day_low, day_high = max(counts), max(counts) + neigh
    busiest = {"blocks_per_day": round(bpd, 1), "busiest_window_start_block": win[k][0],
               "busiest_window_txs": max(counts), "txs_point": round(day_point, 1),
               "txs_range": [day_low, day_high],
               "method": "max 10k-block window plus a uniform share of its busier neighbour for the rest of one day; low = the window alone, high = the window plus all of its neighbour"}

    # ---- per-transaction event mix from the full Bradbury history ----
    T = br["txs"]
    mix = {"proposal": br["proposals"] / T, "commit": br["commits"] / T, "reveal": br["reveals"] / T,
           "activation": (T + br["leader_rotations"] + br["validator_replacements"]) / T,
           "finalize": br["finalized"] / T}
    vote_kinds = ["proposal", "commit", "reveal"]

    def day_bytes(ntx, scheme, registered):
        """Return (vote_auth, all_auth, vote_total, all_total) bytes for ntx transactions."""
        s = sizes[scheme]
        if scheme == ECDSA:
            auth = sigf
        else:
            auth = pq_sig_field(s["sig"], s["pk"], registered)
        va = aa = vt = at = 0.0
        for kind, per in mix.items():
            n = ntx * per
            body = txs[kind]["tx_bytes"] - sigf
            aa += n * auth
            at += n * (body + auth)
            if kind in vote_kinds:
                va += n * auth
                vt += n * (body + auth)
        return va, aa, vt, at

    schemes = [ECDSA] + PQ
    per_round, rows = {}, []
    for sch in schemes:
        s = sizes[sch]
        for reg in ([True] if sch == ECDSA else [True, False]):
            per_sig = s["sig"] + (0 if reg else s["pk"])
            key = sch if sch == ECDSA else sch + (" | registered key" if reg else " | key in every tx")
            per_round[key] = {}
            for N in SEATS:
                n_sigs = 1 + 2 * N
                b = n_sigs * per_sig
                per_round[key][str(N)] = b
                rows.append([sch, "registered" if reg else "key-in-tx", N, n_sigs, per_sig, b,
                             round(b / (n_sigs * 65), 2)])
    with open(os.path.join(OUT, "per_round.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scheme", "key_design", "seats_N", "signatures_per_round(1+2N)", "auth_bytes_per_signature", "auth_bytes_per_round", "x_ecdsa"])
        w.writerows(rows)

    ratios = {}
    for sch in PQ:
        s = sizes[sch]
        ratios[sch] = {"registered": round(s["sig"] / 65, 2), "key_in_tx": round((s["sig"] + s["pk"]) / 65, 2)}

    # ---- busiest day, with ranges over tx-size and day-count uncertainty ----
    def scenario(ntx, sizeset):
        saved = {k: v["tx_bytes"] for k, v in txs.items()}
        for k2 in txs:
            txs[k2]["tx_bytes"] = sizeset[k2]
        out = {}
        for sch in schemes:
            for reg in ([True] if sch == ECDSA else [True, False]):
                va, aa, vt, at = day_bytes(ntx, sch, reg)
                out[sch if sch == ECDSA else sch + (" | registered key" if reg else " | key in every tx")] = {
                    "vote_auth_bytes": round(va), "all_consensus_auth_bytes": round(aa),
                    "vote_tx_bytes": round(vt), "all_consensus_tx_bytes": round(at),
                    "auth_share_vote_txs": round(va / vt, 4), "auth_share_all_consensus_txs": round(aa / at, 4)}
        for k2 in txs:
            txs[k2]["tx_bytes"] = saved[k2]
        return out

    pt_sizes = {k: v["tx_bytes"] for k, v in txs.items()}
    lo_sizes = {k: v["tx_bytes_range"][0] for k, v in txs.items()}
    hi_sizes = {k: v["tx_bytes_range"][1] for k, v in txs.items()}
    day = {"point": scenario(day_point, pt_sizes),
           "low_txs_small_tx": scenario(day_low, lo_sizes),
           "high_txs_large_tx": scenario(day_high, hi_sizes),
           "point_txs_small_tx": scenario(day_point, lo_sizes),
           "point_txs_large_tx": scenario(day_point, hi_sizes)}

    # ---- full Bradbury history: control against quantum-exposure's table ----
    sigs_votes = br["commits"] + br["reveals"]
    hist = {}
    for sch in schemes:
        s = sizes[sch]
        hist[sch] = {"commit_plus_reveal_signatures": sigs_votes,
                     "MB_signatures_only": round(sigs_votes * s["sig"] / 1e6, 2),
                     "MB_with_key": round(sigs_votes * (s["sig"] + s["pk"]) / 1e6, 2),
                     "MB_incl_proposals_registered": round((sigs_votes + br["proposals"]) * s["sig"] / 1e6, 2)}

    # ---- aggregation crossover ----
    lean = sizes["leanSig/XMSS"]
    proofs = {r["what"]: r["proof_kib"] * 1024 for r in agg["runs"]}
    pt_proof = proofs["aggregate 1,400 leanXMSS signatures"]
    lo_proof = min(proofs.values())

    def nstar(proof, sig):
        return math.floor(proof / sig) + 1  # smallest N with N * sig > proof

    agg_res = {
        "per_signature_bytes": lean["sig"],
        "proof_bytes_point": pt_proof, "proof_bytes_low": lo_proof,
        "N_star_point": nstar(pt_proof, lean["sig"]),
        "N_star_recursion_proof": nstar(lo_proof, lean["sig"]),
        "N_star_range_over_sig_and_proof": [nstar(lo_proof, lean["sensitivity_range_sig"][1]),
                                            nstar(pt_proof, lean["sensitivity_range_sig"][0])],
        "N_star_vs_mldsa44_registered": nstar(pt_proof, sizes["ML-DSA-44"]["sig"]),
        "N_star_vs_slhdsa128s": nstar(pt_proof, sizes["SLH-DSA-SHA2-128s"]["sig"]),
        "largest_committee_seen": {"bradbury": 13, "studionet": 19, "retired_deployment": 49},
        "note": "N* counts signatures in one phase of one round (N commits, or N reveals). A whole round has 1 + 2N signatures, so aggregating a round pays from about N*/2 seats if one proof can cover commits and reveals together, which the commit-reveal timing makes unlikely.",
        "N_star_whole_round_point": math.ceil((nstar(pt_proof, lean["sig"]) - 1) / 2),
    }

    pre = load("prereg.json", OUT)
    p = day["point"]
    mld = "ML-DSA-44 | registered key"
    res_claims = {
        "C1": {"observed": ratios["ML-DSA-44"]["registered"], "pass": ratios["ML-DSA-44"]["registered"] >= 30},
        "C2": {"observed_ecdsa_share_all": p[ECDSA]["auth_share_all_consensus_txs"],
               "observed_mldsa44_share_all": p[mld]["auth_share_all_consensus_txs"],
               "observed_ecdsa_share_vote": p[ECDSA]["auth_share_vote_txs"],
               "observed_mldsa44_share_vote": p[mld]["auth_share_vote_txs"],
               "ecdsa_share_range": [min(d[ECDSA]["auth_share_all_consensus_txs"] for d in day.values()),
                                     max(d[ECDSA]["auth_share_all_consensus_txs"] for d in day.values())],
               "mldsa44_share_range": [min(d[mld]["auth_share_all_consensus_txs"] for d in day.values()),
                                       max(d[mld]["auth_share_all_consensus_txs"] for d in day.values())]},
        "C3": {"observed": ratios["FN-DSA-512 (Falcon-512)"]["registered"], "pass": ratios["FN-DSA-512 (Falcon-512)"]["registered"] <= 12},
        "C4": {"observed": agg_res["N_star_point"], "pass": agg_res["N_star_point"] > 5,
               "range": agg_res["N_star_range_over_sig_and_proof"]},
        "null": {k: nc[k] for k in ["pass_exact_decomposition", "pass_constant_model_max", "pass_constant_model_total", "constant_envelope_model_max_rel_err", "constant_envelope_model_total_rel_err"]},
    }
    c2 = res_claims["C2"]
    c2["half_a_ecdsa_below_10pct"] = c2["ecdsa_share_range"][1] < 0.10
    c2["half_b_mldsa_above_50pct"] = c2["mldsa44_share_range"][0] > 0.50
    c2["pass"] = c2["half_a_ecdsa_below_10pct"] and c2["half_b_mldsa_above_50pct"]
    for c in ["C1", "C3", "C4"]:
        lo, hi = pre["claims"][c]["range"]
        res_claims[c]["within_prereg_range"] = lo <= res_claims[c]["observed"] <= hi

    results = {"null_control": nc, "tx_sizes_ecdsa": txs, "event_mix_per_tx": {k: round(v, 4) for k, v in mix.items()},
               "busiest_day": busiest, "ratios_vs_ecdsa_per_signature": ratios, "per_round_auth_bytes": per_round,
               "busiest_day_bytes": day, "bradbury_history": hist, "aggregation": agg_res, "claims": res_claims}
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump(results, f, indent=1, sort_keys=True)
    return results


if __name__ == "__main__":
    r = main()
    c = r["claims"]
    print("null:", c["null"])
    for k in ["C1", "C2", "C3", "C4"]:
        print(k, json.dumps(c[k]))
    print("busiest day", r["busiest_day"])
