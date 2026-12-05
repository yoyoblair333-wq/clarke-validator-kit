"""Independent recomputation of the headline numbers.

Shares no code with budget.py: it re-reads the inputs, re-derives transaction sizes from the
raw-transaction length arithmetic (raw length minus calldata item minus signature item), uses
exact fractions, and compares every headline with data/results.json. Also checks the cited
scheme sizes against the sizes research/pq-verify-cost measured, and the Bradbury totals against
research/quantum-exposure's signature table. Writes data/crosscheck.json; exits 1 on mismatch.
"""
import csv
import json
import os
import sys
from fractions import Fraction as F

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(HERE, "data")


def j(*p):
    with open(os.path.join(D, *p)) as f:
        return json.load(f)


def enc_len(n):
    """RLP-encoded length of an n-byte string (n >= 2, or one byte >= 0x80)."""
    if n <= 55:
        return n + 1
    k = 0
    m = n
    while m:
        m >>= 8
        k += 1
    return n + 1 + k


def main():
    res = j("results.json")
    sizes = j("sources", "scheme_sizes.json")
    agg = j("sources", "aggregation.json")
    st = j("inputs", "full_history_stats.json")["bradbury"]
    sib = j("inputs", "sibling_excerpts.json")
    checks = []

    def chk(name, mine, theirs, tol=0.0):
        ok = abs(float(mine) - float(theirs)) <= tol * max(1.0, abs(float(theirs)))
        checks.append({"check": name, "recomputed": float(mine), "reported": float(theirs), "ok": ok})

    # 1. sizes vs measured sizes in research/pq-verify-cost
    m = sib["pq_verify_cost_measured_sizes"]
    chk("ML-DSA-44 sig vs pq-verify-cost", sizes["ML-DSA-44"]["sig"], m["mldsa_44_sig_bytes"])
    chk("ML-DSA-44 pk vs pq-verify-cost", sizes["ML-DSA-44"]["pk"], m["mldsa_44_pk_bytes"])
    chk("SLH-DSA-128s sig vs pq-verify-cost", sizes["SLH-DSA-SHA2-128s"]["sig"], m["slh_sha2_128s_sig_bytes"])
    chk("SLH-DSA-128s pk vs pq-verify-cost", sizes["SLH-DSA-SHA2-128s"]["pk"], m["slh_sha2_128s_pk_bytes"])
    chk("ECDSA sig vs pq-verify-cost", sizes["ECDSA-secp256k1"]["sig"], m["ecdsa_k1_sig_bytes"])
    lo, hi = sizes["leanSig/XMSS"]["sensitivity_range_sig"]
    xmss_measured = [m["xmss_sha2_10_256_sig_bytes"], m["xmss_sha2_20_256_sig_bytes"]]
    in_range = all(lo <= x <= hi for x in xmss_measured + [sizes["leanSig/XMSS"]["sig"]])
    checks.append({"check": "leanSig 3,112 and measured RFC 8391 XMSS sigs (2,500 / 2,820) inside eprint 2025/055 range",
                   "recomputed": in_range, "reported": True, "ok": in_range})

    # 2. Bradbury totals vs research/quantum-exposure's table
    qe = {r["scheme"]: r for r in csv.DictReader(open(os.path.join(D, "inputs", "qe_signature_sizes.csv")))}
    n = st["commits"] + st["reveals"]
    for name, mine in [("ECDSA secp256k1 (r,s,v)", "ECDSA-secp256k1"), ("ML-DSA-44", "ML-DSA-44"),
                       ("SLH-DSA-128s (SHA2 or SHAKE)", "SLH-DSA-SHA2-128s")]:
        s = sizes[mine]
        chk(f"{mine} MB sig-only vs quantum-exposure", round(n * s["sig"] / 1e6, 2), float(qe[name]["bradbury_MB_signature_only"]))
        chk(f"{mine} MB with key vs quantum-exposure", round(n * (s["sig"] + s["pk"]) / 1e6, 2), float(qe[name]["bradbury_MB_signature_plus_key"]))

    # 3. per-round ratios and bytes
    for sch, key in [("ML-DSA-44", "C1"), ("FN-DSA-512 (Falcon-512)", "C3")]:
        r = F(sizes[sch]["sig"], 65)
        chk(f"{key} ratio {sch}", round(float(r), 2), res["claims"][key]["observed"])
    for sch in ["ML-DSA-44", "FN-DSA-512 (Falcon-512)", "SLH-DSA-SHA2-128s", "leanSig/XMSS"]:
        for N in (5, 7, 11, 19):
            chk(f"round bytes {sch} registered N={N}", (2 * N + 1) * sizes[sch]["sig"],
                res["per_round_auth_bytes"][sch + " | registered key"][str(N)])
            chk(f"round bytes {sch} key-in-tx N={N}", (2 * N + 1) * (sizes[sch]["sig"] + sizes[sch]["pk"]),
                res["per_round_auth_bytes"][sch + " | key in every tx"][str(N)])

    # 4. busiest day and the C2 shares (point scenario), recomputed with fractions
    hd = sib["quantum_exposure_head"]
    t0 = 1795609080  # 2026-11-25T12:18:00Z (first Bradbury consensus event, research/full-history)
    bpd = F(hd["head_block"] - st["first_block"]) * 86400 / (hd["head_time_unix"] - t0)
    w = [x[1] for x in st["set_growth_by_10k_window"]]
    i = w.index(max(w))
    ntx = max(w) + (bpd / 10000 - 1) * max(w[i - 1], w[i + 1])
    chk("busiest-day txs", round(float(ntx), 1), res["busiest_day"]["txs_point"], 1e-6)
    # tx sizes: raw = envelope + enc(calldata) + sigfield, with envelope and sigfield from the
    # type-2 raw samples (median), recomputed here from raw lengths
    s = j("inputs", "qe_owner_tx_samples.json")["samples"]
    env, sigf = [], []
    for t in s.values():
        if t["raw"].startswith("0x02"):
            raw = bytes.fromhex(t["raw"][2:])
            # last three items: yParity (1 byte, either 0x80 or 0x01), r and s (0xa0+32 unless leading zeros)
            # parse from the end is ambiguous, so walk forward with a minimal decoder
            k = 1
            k += 1 if raw[k] < 0xf8 else 1 + (raw[k] - 0xf7)
            items = []
            while k < len(raw):
                p = raw[k]
                if p < 0x80:
                    ln = 1
                elif p < 0xb8:
                    ln = 1 + p - 0x80
                elif p < 0xc0:
                    ll = p - 0xb7
                    ln = 1 + ll + int.from_bytes(raw[k + 1:k + 1 + ll], "big")
                elif p < 0xf8:
                    ln = 1 + p - 0xc0
                else:
                    ll = p - 0xf7
                    ln = 1 + ll + int.from_bytes(raw[k + 1:k + 1 + ll], "big")
                items.append(ln)
                k += ln
            sg = sum(items[9:12])
            sigf.append(sg)
            env.append(len(raw) - items[7] - sg)
    env.sort()
    sigf.sort()
    med = lambda a: F(a[len(a) // 2 - 1] + a[len(a) // 2], 2) if len(a) % 2 == 0 else F(a[len(a) // 2])
    E, G = med(env), med(sigf)
    chk("type-2 envelope median", float(E), res["null_control"]["type2_envelope_bytes_median"])
    calldata = {"proposal": 740, "commit": 132, "reveal": 228, "activation": 548, "finalize": 68}
    per_tx = {"proposal": F(st["proposals"], st["txs"]), "commit": F(st["commits"], st["txs"]),
              "reveal": F(st["reveals"], st["txs"]),
              "activation": F(st["txs"] + st["leader_rotations"] + st["validator_replacements"], st["txs"]),
              "finalize": F(st["finalized"], st["txs"])}
    for sch, auth in [("ECDSA-secp256k1", G), ("ML-DSA-44 | registered key", F(enc_len(2420)))]:
        tot = a = F(0)
        for kind, c in calldata.items():
            cnt = ntx * per_tx[kind]
            tot += cnt * (E + enc_len(c) + auth)
            a += cnt * auth
        chk(f"busiest-day auth share {sch}", round(float(a / tot), 4),
            res["busiest_day_bytes"]["point"][sch]["auth_share_all_consensus_txs"], 1e-3)
        chk(f"busiest-day total bytes {sch}", float(tot),
            res["busiest_day_bytes"]["point"][sch]["all_consensus_tx_bytes"], 1e-6)

    # 5. aggregation crossover
    sig = sizes["leanSig/XMSS"]["sig"]
    proof = [r for r in agg["runs"] if r["what"].startswith("aggregate 1,400")][0]["proof_kib"] * 1024
    nstar = next(N for N in range(1, 10 ** 6) if N * sig > proof)
    chk("N* point (1,400-signature proof)", nstar, res["aggregation"]["N_star_point"])
    proof_r = min(r["proof_kib"] for r in agg["runs"]) * 1024
    chk("N* recursion proof", next(N for N in range(1, 10 ** 6) if N * sig > proof_r), res["aggregation"]["N_star_recursion_proof"])

    ok = all(c["ok"] for c in checks)
    with open(os.path.join(D, "crosscheck.json"), "w") as f:
        json.dump({"all_ok": ok, "n_checks": len(checks), "checks": checks}, f, indent=1)
    print(f"{sum(c['ok'] for c in checks)}/{len(checks)} checks agree")
    for c in checks:
        if not c["ok"]:
            print("MISMATCH", c)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
