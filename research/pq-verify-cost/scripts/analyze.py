#!/usr/bin/env python3
"""Turn data/raw/transactions.jsonl.gz + data/metrics.jsonl (+ payloads, offline and WASM timings)
into data/summary.json and data/summary.md. No network access.

Per-verification execution time on studionet, from receipts. Every seat that executes the
call (leader, the leader's own validation, each non-idle validator) reports processing_time
in ms. That timer carries a bimodal jitter of about +150 ms (visible in noop(): 204-240 ms or
362-368 ms for the same work), larger than most verifications, so three estimators are kept:
    envelope  (lowest seat time at reps=8 - lowest at reps=1) / 7        (main live estimate)
    above_noop (lowest seat time at reps=8 - lowest noop() seat time) / 8
    fe        least squares with a fixed effect per (node, role) and a slope per scheme,
              95% CI by bootstrap over transactions (1,000 resamples, fixed seed)
    median    (median leader run at reps=8 - at reps=1) / 7, from monitoring timestamps
The clean per-verification time comes from data/wasm_bench.json (GenVM's own CPython WASM,
offline); data/offline_cost.json has native CPython timings and hash-call counts.
"""
import json
import os
import random
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
B = 10000
SEED = 7


def load_rows():
    return [json.loads(x) for x in open(os.path.join(DATA, "metrics.jsonl"))]


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def boot_diff(a, b, scale=1.0, seed=SEED):
    """CI of (median(a) - median(b)) * scale."""
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    if not a or not b:
        return None
    rnd = random.Random(seed)
    ds = sorted((statistics.median(rnd.choices(a, k=len(a))) - statistics.median(rnd.choices(b, k=len(b)))) * scale
                for _ in range(B))
    return [ds[int(0.025 * B)], ds[int(0.975 * B) - 1]]


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(c - h, 3), round(c + h, 3)]


# ------------------------------------------------------------------ fixed-effects regression
# Every seat that executed (leader, the leader's own validation, each non-idle validator)
# reports its own processing_time in ms, together with its node address. Nodes differ in
# speed (a ~150 ms offset is visible in noop() alone), so the per-verification cost is the
# slope in    ms = alpha[node, role] + sum_s beta_s * (verifications of scheme s)
#                  + gamma_k * (thousands of hash calls of kind k)
# fitted by least squares on noop, hash-loop and valid r1/r8 transactions (tampered ones
# excluded: a verifier may stop early on a bad signature).

def seat_obs(txs, runs):
    """[(tx, cell, group, features{name: x}, ms)] for every executing seat."""
    pay_cells = {}
    out = []
    for t in txs:
        r = runs[t["hash"].lower()]
        cell = r["cell"]
        if cell == "deploy" or cell.endswith("|bad"):
            continue
        feats = {}
        if cell.startswith("hash_"):
            feats["h:" + cell[5:]] = 20.0
        elif "|" in cell:
            feats["v:" + r["payload"]] = float(r["reps"])
        rd = (t.get("rounds") or [{}])[0]
        seats = [("L" if i == 0 else "LV", x) for i, x in enumerate(rd.get("leader") or [])]
        seats += [("V", x) for x in rd.get("validators") or []]
        for role, x in seats:
            ms = x.get("processing_time_ms")
            if ms and x.get("execution_result") == "SUCCESS":
                out.append((t["hash"].lower(), cell, (x.get("node"), role), feats, float(ms)))
        pay_cells[cell] = 1
    return out


def _solve(A, b):
    n = len(b)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            continue
        M[c], M[p] = M[p], M[c]
        pv = M[c][c]
        for r in range(n):
            if r != c and M[r][c]:
                f = M[r][c] / pv
                row, crow = M[r], M[c]
                for k in range(c, n + 1):
                    row[k] -= f * crow[k]
    return [M[i][n] / M[i][i] if abs(M[i][i]) > 1e-12 else 0.0 for i in range(n)]


def fe_fit(obs):
    groups = sorted({o[2] for o in obs}, key=str)
    slopes = sorted({k for o in obs for k in o[3]})
    cols = slopes + [("g",) + g for g in groups]
    idx = {c: i for i, c in enumerate(cols)}
    n = len(cols)
    A = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    for _, _, g, f, y in obs:
        xs = [(idx[k], v) for k, v in f.items()] + [(idx[("g",) + g], 1.0)]
        for i, xi in xs:
            b[i] += xi * y
            for j, xj in xs:
                A[i][j] += xi * xj
    beta = _solve(A, b)
    return {k: beta[idx[k]] for k in slopes}


def fe_bootstrap(obs, B=1000, seed=SEED):
    by_cell = {}
    for o in obs:
        by_cell.setdefault(o[1], {}).setdefault(o[0], []).append(o)
    rnd = random.Random(seed)
    draws = []
    for _ in range(B):
        sample = []
        for cell in sorted(by_cell):
            txs = sorted(by_cell[cell])
            for h in rnd.choices(txs, k=len(txs)):
                sample += by_cell[cell][h]
        draws.append(fe_fit(sample))
    out = {}
    for k in draws[0]:
        xs = sorted(d[k] for d in draws)
        out[k] = [xs[int(0.025 * B)], xs[int(0.975 * B) - 1]]
    return out


def by_cell(rows):
    out = {}
    for r in rows:
        out.setdefault(r["cell"], []).append(r)
    return out


def col(rs, k):
    return [r.get(k) for r in rs]


def load_txs():
    import gzip
    with gzip.open(os.path.join(DATA, "raw", "transactions.jsonl.gz"), "rt") as f:
        return [json.loads(x) for x in f]


def load_runs():
    return {r["tx"].lower(): r for r in (json.loads(x) for x in open(os.path.join(DATA, "raw", "runs.jsonl"))) if r.get("tx")}


def seat_times(txs, runs):
    """{cell: [processing ms of every executing seat]}"""
    out = {}
    for t in txs:
        cell = runs[t["hash"].lower()]["cell"]
        rd = (t.get("rounds") or [{}])[0]
        for x in (rd.get("leader") or []) + (rd.get("validators") or []):
            if x.get("processing_time_ms") and x.get("execution_result") == "SUCCESS":
                out.setdefault(cell, []).append(x["processing_time_ms"])
    return out


def analyze():
    S = compute(load_rows(), load_txs(), load_runs())
    json.dump(S, open(os.path.join(DATA, "summary.json"), "w"), indent=1, sort_keys=True)
    open(os.path.join(DATA, "summary.md"), "w").write(markdown(S))
    print(json.dumps(S["headline"], indent=1))
    return S


def compute(rows, txs, runs):
    cells = by_cell(rows)
    pay = {p["id"]: p for p in json.load(open(os.path.join(DATA, "payloads.json")))["cases"]}
    off = {r["param"]: r for r in json.load(open(os.path.join(DATA, "offline_cost.json")))["rows"]}
    noop = cells.get("noop", [])
    noop_fee = sorted({r["charged"] for r in noop})
    S = {"transactions": len(rows), "deploys": sum(1 for r in rows if r["cell"] == "deploy")}
    S["all_accepted_round1"] = sum(1 for r in rows if r.get("accepted_first_round"))
    S["noop"] = {"n": len(noop), "leader_run_s": med(col(noop, "t_leader_run_s")),
                 "validator_run_s": med(col(noop, "t_validator_run_median_s")),
                 "decided_s": med(col(noop, "t_decided_s")), "fee": noop_fee}
    fees = sorted({r["charged"] for r in rows if r["cell"] != "deploy"})
    S["fee_values_seen"] = fees
    S["fee_identical_to_noop"] = sum(1 for r in rows if r["cell"] != "deploy" and [r["charged"]] == noop_fee)
    S["fee_rows"] = sum(1 for r in rows if r["cell"] != "deploy")
    S["receipt_bytes_seen"] = sorted({r["receipt_bytes"] for r in rows if r["cell"] != "deploy"})
    W = [r for r in rows if r["cell"] != "deploy"]
    S["receipt_fee_values"] = sorted({r["receipt_fee"] for r in W})
    S["time_units_seen"] = sorted({r["time_units"] for r in W})
    S["charged_minus_receipt_fee"] = sorted({r["charged"] - r["receipt_fee"] for r in W})
    # pre-registered prediction from ../execution-benchmark: gas = 314,512 + 16 x (receiptBytes - 1,032)
    S["fee_formula_predicted"] = sum(1 for r in W if r["receipt_fee"] == (314512 + 16 * (r["receipt_bytes"] - 1032)) * 250000000)

    # hash calibration
    cal = {}
    for kind in ("sha256", "shake256"):
        rs = cells.get("hash_" + kind, [])
        if rs and noop:
            n = 20000
            d = med(col(rs, "t_leader_run_s")) - S["noop"]["leader_run_s"]
            ci = boot_diff(col(rs, "t_leader_run_s"), col(noop, "t_leader_run_s"), 1e6 / n)
            cal[kind] = {"n": len(rs), "us_per_hash": round(d * 1e6 / n, 2), "ci": [round(x, 2) for x in ci],
                         "leader_run_s": med(col(rs, "t_leader_run_s"))}
    S["hash_calibration"] = cal
    seats = seat_times(txs, runs)
    obs = seat_obs(txs, runs)
    fe = fe_fit(obs)
    fe_ci = fe_bootstrap(obs)
    S["fe_obs"] = len(obs)
    S["fe_groups"] = len({o[2] for o in obs})
    nmin = min(seats["noop"])
    S["noop"]["seat_ms_min"] = nmin
    S["noop"]["seat_ms"] = sorted(seats["noop"])
    for kind in ("sha256", "shake256"):
        if "hash_" + kind in seats:
            cal[kind]["envelope_us_per_hash"] = round((min(seats["hash_" + kind]) - nmin) * 1000 / 20000, 2)
            cal[kind]["fe_us_per_hash"] = round(fe["h:" + kind], 2)
            cal[kind]["fe_ci"] = [round(x, 2) for x in fe_ci["h:" + kind]]
    wb = json.load(open(os.path.join(DATA, "wasm_bench.json"))) if os.path.exists(os.path.join(DATA, "wasm_bench.json")) else None
    S["wasm"] = {"hash": wb["hash"], "meta": {k: wb["meta"][k] for k in ("cpython_det_wasm_sha256", "softfloat_wasm_sha256", "wasmtime_py", "genvm_release")}} if wb else None

    ec_ms = None
    table = []
    for pid, p in pay.items():
        r1, r8, bad = cells.get(pid + "|r1", []), cells.get(pid + "|r8", []), cells.get(pid + "|bad", [])
        if not (r1 and r8):
            continue
        lr1, lr8 = col(r1, "t_leader_run_s"), col(r8, "t_leader_run_s")
        vr1, vr8 = col(r1, "t_validator_run_median_s"), col(r8, "t_validator_run_median_s")
        slope = (med(lr8) - med(lr1)) / 7 * 1000
        vslope = (med(vr8) - med(vr1)) / 7 * 1000
        single = (med(lr1) - S["noop"]["leader_run_s"]) * 1000
        o = off.get(p["param"]) or off.get(p["id"]) or {}
        if p["scheme"] == "xmss":
            o = off.get(p["source"].split()[-1], o)
        cpy = o.get("cpython_ms")
        valid_ok = sum(1 for r in r1 + r8 if r.get("returned") is True)
        bad_ok = sum(1 for r in bad if r.get("returned") is False)
        row = {
            "id": pid, "scheme": p["scheme"], "param": p["param"] or p["id"],
            "pk_bytes": p["pk_bytes"], "sig_bytes": p["sig_bytes"], "msg_bytes": p["msg_bytes"], "ctx_bytes": p["ctx_bytes"],
            "arg_bytes": med(col(r1, "arg_bytes")), "calldata_chars": med(col(r1, "calldata_chars")),
            "hash_calls": p["hash_calls"], "cpython_ms": cpy,
            "genvm_ms_per_verify": round(slope, 1),
            "genvm_ms_ci": [round(x, 1) for x in boot_diff(lr8, lr1, 1000 / 7)],
            "genvm_ms_single": round(single, 1),
            "validator_ms_per_verify": round(vslope, 1),
            "validator_ms_ci": [round(x, 1) for x in boot_diff(vr8, vr1, 1000 / 7)],
            "leader_run_r1_s": med(lr1), "leader_run_r8_s": med(lr8),
            "decided_r1_s": med(col(r1, "t_decided_s")), "decided_r8_s": med(col(r8, "t_decided_s")),
            "decided_r1_vs_noop_s": round(med(col(r1, "t_decided_s")) - S["noop"]["decided_s"], 2),
            "fees": sorted({r["charged"] for r in r1 + r8 + bad}),
            "valid_true": valid_ok, "valid_n": len(r1 + r8), "tampered_false": bad_ok, "tampered_n": len(bad),
            "accepted_round1": sum(1 for r in r1 + r8 + bad if r.get("accepted_first_round")),
            "n_tx": len(r1 + r8 + bad),
        }
        s1, s8 = sorted(seats[pid + "|r1"]), sorted(seats[pid + "|r8"])
        row["seat_ms_r1"], row["seat_ms_r8"] = s1, s8
        row["envelope_ms"] = round((s8[0] - s1[0]) / 7, 1)
        row["envelope2_ms"] = round((s8[1] - s1[1]) / 7, 1)
        row["above_noop_ms"] = round((s8[0] - nmin) / 8, 1)
        row["fe_ms"] = round(fe["v:" + pid], 1)
        live = [row["envelope_ms"], row["above_noop_ms"], row["fe_ms"], round(slope, 1)]
        row["live_estimates_range"] = [min(live), max(live)]
        row["fe_ci"] = [round(x, 1) for x in fe_ci["v:" + pid]]
        if wb:
            w = wb["payloads"][pid]
            row["wasm_ms"] = round(w["ms_median"], 2)
            row["wasm_ms_range"] = [round(w["ms_min"], 2), round(w["ms_max"], 2)]
            row["wasm_valid"], row["wasm_tampered"] = w["valid"], w["tampered"]
            row["wasm_over_cpython"] = round(w["ms_median"] / cpy, 1) if cpy else None
            # pre-stated agreement rule for the two independent methods (see README, Claims)
            d = abs(row["fe_ms"] - w["ms_median"])
            row["fe_vs_wasm_agree"] = d <= 20 or (row["fe_ms"] > 0 and 1 / 3 <= row["fe_ms"] / w["ms_median"] <= 3)
        row["receipt_fee"] = sorted({r["receipt_fee"] for r in r1 + r8 + bad})
        row["fee_vs_noop"] = "identical" if row["fees"] == noop_fee else "differs"
        if cpy:
            row["genvm_over_cpython"] = round(slope / cpy, 1)
        if p["scheme"] == "ecdsa-k1":
            ec_ms = row.get("wasm_ms") or slope
        table.append(row)
    for row in table:
        row["x_ecdsa"] = round(row.get("wasm_ms", row["genvm_ms_per_verify"]) / ec_ms, 2) if ec_ms else None
        if cal.get("sha256") and row["scheme"] in ("lamport", "wots", "xmss", "slh"):
            us = cal["shake256" if "shake" in row["param"].lower() else "sha256"]["us_per_hash"]
            row["predicted_ms_from_hash_calls"] = round(row["hash_calls"] * us / 1000, 1)
            if wb:
                wus = wb["hash"]["shake256" if "shake" in row["param"].lower() else "sha256"]["us_per_call"]
                row["wasm_predicted_ms_from_hash_calls"] = round(row["hash_calls"] * wus / 1000, 1)
    S["table"] = table
    v_true = sum(r["valid_true"] for r in table)
    v_n = sum(r["valid_n"] for r in table)
    b_false = sum(r["tampered_false"] for r in table)
    b_n = sum(r["tampered_n"] for r in table)
    S["success"] = {"valid_accepted": v_true, "valid_n": v_n, "valid_ci": wilson(v_true, v_n),
                    "tampered_rejected": b_false, "tampered_n": b_n, "tampered_ci": wilson(b_false, b_n)}
    S["runs"] = sum(1 for _ in open(os.path.join(DATA, "raw", "runs.jsonl")))
    S["window"] = [min(r["sent_at"] for r in rows if r.get("sent_at")), max(r["sent_at"] for r in rows if r.get("sent_at"))]
    S["headline"] = headline(S)
    return S


def headline(S):
    t = {r["id"]: r for r in S["table"]}
    h = {
        "transactions": S["transactions"],
        "accepted_round1": S["all_accepted_round1"],
        "receipt_fee_identical": "%d/%d" % (S["fee_formula_predicted"], S["fee_rows"]),
        "receipt_fee_base_units": S["receipt_fee_values"],
        "charged_minus_receipt_fee": S["charged_minus_receipt_fee"],
        "fee_identical_to_noop": f"{S['fee_identical_to_noop']}/{S['fee_rows']}",
        "valid_accepted": f"{S['success']['valid_accepted']}/{S['success']['valid_n']}",
        "tampered_rejected": f"{S['success']['tampered_rejected']}/{S['success']['tampered_n']}",
        "noop_seat_ms_min": S["noop"]["seat_ms_min"],
        "noop_decided_s": S["noop"]["decided_s"],
    }
    for pid, r in t.items():
        k = pid.replace("-", "_")
        h[k + "_wasm_ms"] = r.get("wasm_ms")
        h[k + "_live_envelope_ms"] = r["envelope_ms"]
        h[k + "_live_above_noop_ms"] = r["above_noop_ms"]
        h[k + "_sig_bytes"] = r["sig_bytes"]
        h[k + "_pk_bytes"] = r["pk_bytes"]
    h["fe_vs_wasm_agree"] = "%d/%d" % (sum(1 for r in t.values() if r.get("fe_vs_wasm_agree")), len(t))
    h["max_live_estimate_ms"] = max(r["live_estimates_range"][1] for r in t.values())
    h["max_live_above_noop_ms"] = max(r["above_noop_ms"] for r in t.values())
    h["max_wasm_ms"] = max(r.get("wasm_ms") or 0 for r in t.values())
    return h


def markdown(S):
    L = ["# Summary (generated by scripts/analyze.py)", "",
         f"Transactions: {S['transactions']} ({S['deploys']} deploy), accepted in round 1: {S['all_accepted_round1']}. "
         f"Window: {S['window'][0]} to {S['window'][1]}.", "",
         f"Receipt (execution) fee: {S['receipt_fee_values']} in all {S['fee_rows']} writes; matches the execution-benchmark formula in "
         f"{S['fee_formula_predicted']}/{S['fee_rows']}. Total charged minus receipt fee (time units): {S['charged_minus_receipt_fee']} base units; "
         f"time units seen {S['time_units_seen']}. Receipt bytes seen: {S['receipt_bytes_seen']}.", "",
         f"noop(): lowest seat processing time {S['noop']['seat_ms_min']} ms; all noop seats {S['noop']['seat_ms']}; decided {S['noop']['decided_s']} s.", ""]
    for k, v in S["hash_calibration"].items():
        L.append(f"Hash calibration {k} (live): envelope {v.get('envelope_us_per_hash')} us/call; fixed-effects {v.get('fe_us_per_hash')} us/call "
                 f"(95% CI {v.get('fe_ci')}); leader-run medians {v['us_per_hash']} us/call (CI {v['ci']}).")
    if S.get("wasm"):
        L.append(f"Hash calibration in GenVM's CPython WASM (offline): {S['wasm']['hash']}.")
    L += ["", "| Payload | pk B | sig B | args B | hash calls | CPython ms | GenVM-WASM ms | live envelope ms/verify | live above-noop ms | fixed-effects ms [95% CI] | leader-median ms | x ECDSA (WASM) | fee vs noop (receipt fee) | valid true | tampered false |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in S["table"]:
        L.append(f"| {r['id']} | {r['pk_bytes']} | {r['sig_bytes']} | {r['arg_bytes']} | {r['hash_calls']} | {r['cpython_ms']} | {r.get('wasm_ms')} | "
                 f"{r['envelope_ms']} | {r['above_noop_ms']} | {r['fe_ms']} [{r['fe_ci'][0]}, {r['fe_ci'][1]}] | {r['genvm_ms_per_verify']} | {r['x_ecdsa']} | "
                 f"{'identical' if r['receipt_fee'] == S['receipt_fee_values'] else 'differs'} | {r['valid_true']}/{r['valid_n']} | {r['tampered_false']}/{r['tampered_n']} |")
    s = S["success"]
    L += ["", f"Valid signatures accepted: {s['valid_accepted']}/{s['valid_n']} (Wilson {s['valid_ci']}); "
              f"tampered rejected: {s['tampered_rejected']}/{s['tampered_n']} (Wilson {s['tampered_ci']}).",
          f"Fixed-effects fit: {S['fe_obs']} seat observations, {S['fe_groups']} (node, role) groups.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    analyze()
