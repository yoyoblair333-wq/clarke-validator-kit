#!/usr/bin/env python3
"""Independent check of the published numbers. Shares no code with scripts/ or pqv.py.

    python3 verify.py

1. Hashes every file listed in MANIFEST.json.
2. Re-reads the stored transactions (data/raw/transactions.jsonl.gz) and data/raw/runs.jsonl, and
   re-derives from the receipts themselves, per transaction: leader run time, median validator
   run time, decided time, the fee charged, the receipt size and the leader's return value.
3. Rebuilds the cost table and the headline numbers and compares them with data/summary.json:
   the four live per-verification estimators (lowest-seat envelope, above-noop, leader-run
   medians, and the fixed-effects slope, here computed by a different algorithm: within-group
   demeaning (Frisch-Waugh-Lovell) instead of dummy-variable least squares), the receipt fee
   against the execution-benchmark formula, outcomes, sizes, and the GenVM-WASM figures.
4. Checks the vector-run record (870/870 upstream cases agreed, 24/24 signer cases matched).
Exit 0 and "VERIFIED ..." when everything agrees.
"""
import base64
import gzip
import hashlib
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def mono(t):
    rs = t.get("rounds") or []
    return (rs[0].get("monitoring") or {}) if rs else {}


def span(m, a, b):
    if m.get(a) is None or m.get(b) is None:
        return None
    return round(float(m[b]) - float(m[a]), 3)        # receipts are reported to the millisecond


def leader_run(t):
    return span(mono(t), "PROPOSING.LEADER.RUN_START", "PROPOSING.LEADER.RUN_END")


def validator_run(t):
    m = mono(t)
    xs = []
    i = 0
    while "COMMITTING.VALIDATOR_%d.RUN_START" % i in m:
        s = span(m, "COMMITTING.VALIDATOR_%d.RUN_START" % i, "COMMITTING.VALIDATOR_%d.RUN_END" % i)
        if s is not None:
            xs.append(s)
        i += 1
    return statistics.median(xs) if xs else None


def decided(t):
    rs = t.get("rounds") or []
    start = mono(t).get("PENDING")
    last = (rs[-1].get("monitoring") or {}) if rs else {}
    for k in ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT"):
        if last.get(k) is not None and start is not None:
            return round(float(last[k]) - float(start), 3)
    return None


def charged(t):
    fa = t.get("fee_accounting") or {}
    return int(fa["paid_fee_value"]) - int(fa["total_refunded"])


def receipt_bytes(t):
    return int(((t.get("fee_accounting") or {}).get("execution_fee_report") or {}).get("proposalReceipt", {}).get("receiptBytes"))


def returned(t):
    rs = t.get("rounds") or []
    if not rs or not rs[0].get("leader"):
        return None
    b = rs[0]["leader"][0].get("result_b64")
    if not b:
        return None
    raw = base64.b64decode(b)
    return {b"\x00\x10": True, b"\x00\x08": False}.get(raw, "other")


def seats(t):
    rd = (t.get("rounds") or [{}])[0]
    out = []
    for i, x in enumerate(rd.get("leader") or []):
        out.append(("L" if i == 0 else "LV", x))
    out += [("V", x) for x in rd.get("validators") or []]
    return [(role, x) for role, x in out if x.get("processing_time_ms") and x.get("execution_result") == "SUCCESS"]


def fwl_slopes(obs):
    """obs: [(group, {feature: x}, y)]. Demean within group, then solve the small normal equations."""
    groups = {}
    for g, f, y in obs:
        groups.setdefault(g, []).append((f, y))
    feats = sorted({k for _, f, _ in obs for k in f})
    rows = []
    for g, items in groups.items():
        my = sum(y for _, y in items) / len(items)
        mx = {k: sum(f.get(k, 0.0) for f, _ in items) / len(items) for k in feats}
        for f, y in items:
            rows.append(([f.get(k, 0.0) - mx[k] for k in feats], y - my))
    n = len(feats)
    A = [[sum(r[0][i] * r[0][j] for r in rows) for j in range(n)] + [sum(r[0][i] * r[1] for r in rows)] for i in range(n)]
    for c in range(n):                       # Gauss-Jordan
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[p] = A[p], A[c]
        for r in range(n):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * b for a, b in zip(A[r], A[c])]
    return {feats[i]: A[i][n] / A[i][i] for i in range(n)}


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs)


def close(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


def main():
    man = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    for rel, sha in man["files"].items():
        p = os.path.join(ROOT, rel)
        got = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
        check(got == sha, "hash mismatch: " + rel)
    nfiles = len(man["files"])

    store = {}
    with gzip.open(os.path.join(DATA, "raw", "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            t = json.loads(line)
            store[t["hash"].lower()] = t
    runs = [json.loads(x) for x in open(os.path.join(DATA, "raw", "runs.jsonl"))]
    runs = [r for r in runs if r.get("tx")]
    check(len(runs) <= 100, "more than 100 transactions")
    check(all(r["tx"].lower() in store for r in runs), "a sent transaction is missing from the store")
    cells = {}
    for r in runs:
        t = store[r["tx"].lower()]
        cells.setdefault(r["cell"], []).append((r, t))
    S = json.load(open(os.path.join(DATA, "summary.json")))

    noop = [t for _, t in cells["noop"]]
    noop_fee = {charged(t) for t in noop}
    writes = [t for c, xs in cells.items() if c != "deploy" for _, t in xs]
    same_fee = sum(1 for t in writes if charged(t) in noop_fee and len(noop_fee) == 1)
    check("%d/%d" % (same_fee, len(writes)) == S["headline"]["fee_identical_to_noop"], "fee-identical count")
    check(sorted({receipt_bytes(t) for t in writes}) == S["receipt_bytes_seen"], "receipt bytes")
    rfee = [int(((t["fee_accounting"]["execution_fee_report"] or {}).get("chargeableExecution") or {}).get("receipt")) for t in writes]
    pred = sum(1 for t, f in zip(writes, rfee) if f == (314512 + 16 * (receipt_bytes(t) - 1032)) * 250000000)
    check("%d/%d" % (pred, len(writes)) == S["headline"]["receipt_fee_identical"], "receipt fee formula")
    check(sorted(set(rfee)) == S["headline"]["receipt_fee_base_units"], "receipt fee value")
    check(sorted({charged(t) - f for t, f in zip(writes, rfee)}) == S["headline"]["charged_minus_receipt_fee"], "time-unit residue")
    acc1 = sum(1 for _, xs in cells.items() for _, t in xs
               if (t.get("rounds") or [{}])[0].get("consensus_round") == "Accepted")
    check(acc1 == S["headline"]["accepted_round1"], "accepted in round 1")
    noop_lr = med([leader_run(t) for t in noop])
    check(close(noop_lr, S["noop"]["leader_run_s"], 1e-6), "noop leader run")

    for kind in ("sha256", "shake256"):
        xs = [t for _, t in cells.get("hash_" + kind, [])]
        if xs:
            us = (med([leader_run(t) for t in xs]) - noop_lr) * 1e6 / 20000
            check(close(us, S["hash_calibration"][kind]["us_per_hash"], 0.01), "calibration " + kind)

    pay = {p["id"]: p for p in json.load(open(os.path.join(DATA, "payloads.json")))["cases"]}
    table = {r["id"]: r for r in S["table"]}
    wasm = json.load(open(os.path.join(DATA, "wasm_bench.json")))
    noop_min = min(x["processing_time_ms"] for t in noop for _, x in seats(t))
    check(noop_min == S["headline"]["noop_seat_ms_min"], "noop seat min")
    obs = []
    for c, xs in cells.items():
        if c == "deploy" or c.endswith("|bad"):
            continue
        for r, t in xs:
            f = {}
            if c.startswith("hash_"):
                f["h:" + c[5:]] = 20.0
            elif "|" in c:
                f[r["payload"]] = float(r["reps"])
            for role, x in seats(t):
                obs.append(((x.get("node"), role), f, float(x["processing_time_ms"])))
    fe = fwl_slopes(obs)
    ec = None
    mine = {}
    vt = vn = bf = bn = 0
    for pid, p in pay.items():
        r1 = [t for _, t in cells.get(pid + "|r1", [])]
        r8 = [t for _, t in cells.get(pid + "|r8", [])]
        bad = [t for _, t in cells.get(pid + "|bad", [])]
        if not r1 or not r8:
            continue
        ms = (med([leader_run(t) for t in r8]) - med([leader_run(t) for t in r1])) / 7 * 1000
        vms = (med([validator_run(t) for t in r8]) - med([validator_run(t) for t in r1])) / 7 * 1000
        row = table[pid]
        s1 = sorted(x["processing_time_ms"] for t in r1 for _, x in seats(t))
        s8 = sorted(x["processing_time_ms"] for t in r8 for _, x in seats(t))
        check(close((s8[0] - s1[0]) / 7, row["envelope_ms"], 0.051), "envelope " + pid)
        check(close((s8[0] - noop_min) / 8, row["above_noop_ms"], 0.051), "above-noop " + pid)
        check(close(fe[pid], row["fe_ms"], 0.051), "fixed-effects " + pid)
        w = wasm["payloads"][pid]
        check(close(w["ms_median"], row["wasm_ms"], 0.006) and w["valid"] and not w["tampered"], "wasm " + pid)
        mine[pid] = w["ms_median"]
        if p["scheme"] == "ecdsa-k1":
            ec = w["ms_median"]
        check(close(ms, row["genvm_ms_per_verify"], 0.051), "GenVM ms " + pid)
        check(close(vms, row["validator_ms_per_verify"], 0.051), "validator ms " + pid)
        check(close(med([decided(t) for t in r1]), row["decided_r1_s"], 1e-6), "decided " + pid)
        check(sorted({charged(t) for t in r1 + r8 + bad}) == row["fees"], "fees " + pid)
        # payload sizes from the stored payload bytes themselves
        check(len(base64.b64decode(p["pk"])) == row["pk_bytes"] and len(base64.b64decode(p["sig"])) == row["sig_bytes"],
              "sizes " + pid)
        v = sum(1 for t in r1 + r8 if returned(t) is True)
        b = sum(1 for t in bad if returned(t) is False)
        check(v == row["valid_true"] and b == row["tampered_false"], "outcomes " + pid)
        vt, vn, bf, bn = vt + v, vn + len(r1 + r8), bf + b, bn + len(bad)
    for pid, ms in mine.items():
        check(close(ms / ec, table[pid]["x_ecdsa"], 0.006), "x ECDSA " + pid)
    h = S["headline"]
    check("%d/%d" % (vt, vn) == h["valid_accepted"] and "%d/%d" % (bf, bn) == h["tampered_rejected"], "success rate")
    nh = 0
    for pid in mine:
        k = pid.replace("-", "_")
        check(close(mine[pid], h[k + "_wasm_ms"], 0.006), "headline wasm " + pid)
        check(close(table[pid]["envelope_ms"], h[k + "_live_envelope_ms"], 1e-9), "headline envelope " + pid)
        nh += 2

    vr = json.load(open(os.path.join(DATA, "vector_results_full.json")))
    check(vr["total"]["verify_cases"] == vr["total"]["agree"] == 870, "vector results")
    check(vr["total"]["siggen_cases"] == vr["total"]["siggen_match"] == 24, "siggen results")

    if fails:
        print("NOT VERIFIED:")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("VERIFIED: %d transactions re-read from receipts; %d per-scheme rows (4 live estimators incl. a separate "
          "fixed-effects algorithm, fees, outcomes, sizes) and %d headline numbers re-derived independently; "
          "%d files hash-checked; 870/870 vector cases and 24/24 signer cases on record."
          % (len(runs), len(mine), nh + 8, nfiles))


if __name__ == "__main__":
    main()
