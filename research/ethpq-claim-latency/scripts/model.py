"""A queue MODEL of one track's research executor, before and after the proposed fixes.

This is a model, not a measurement. Its inputs are measured from the evidence history
(data/model_params.json records every one); its structure is the one frozen in
PREREGISTRATION.md section 8, with the policy list extended in AMENDMENTS.md (A6).

Standard library only. Usage: python3 -I scripts/model.py  -> data/model_results.json
"""
import collections
import heapq
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze as A  # noqa: E402

ROOT = A.ROOT
SEED = 20261205
REPS = 200
DAYS = 14
WARMUP = 2 * 86400
CRON = A.CRON
WINDOW = 300


def measure():
    rows, moves = A.load()
    by = A.claims_from(rows)
    cutoff = A.ts(A.CUTOFF)
    ms = {k: A.milestones(v, cutoff) for k, v in by.items()}
    p = {"repos": {}}
    fail = collections.Counter()
    runs_n = 0
    verify, chain = [], []
    gaps = collections.defaultdict(list)
    for k, v in by.items():
        wins = A.run_windows(v)
        for i, (run, (a, b)) in enumerate(wins.items()):
            snaps = [s for s in v if s["run"] == run]
            last = snaps[-1]
            runs_n += 1
            c = A.classify(last)
            failed = c is not None and not A.terminal(last)
            if failed:
                if c == "OTHER":
                    c = A.subclass(last["error"])
                fail[c] += 1
                later = list(wins.values())[i + 1:]
                if later:
                    gaps[c].append(later[0][0] - b)
            if i == 0:
                reg = next((s["ct"] for s in snaps if "register" in s["tx"]), None)
                if reg is not None:
                    verify.append(reg - a)
                    chain.append(max(0, b - reg))
    p["runs"] = runs_n
    p["fail_per_run"] = {c: n / runs_n for c, n in sorted(fail.items())}
    p["resume_gap_by_class"] = {c: sorted(g) for c, g in sorted(gaps.items())}
    p["first_run_verify_s"] = sorted(verify)
    p["first_run_chain_s"] = sorted(chain)
    for repo in A.REPOS:
        ks = [k for k in by if k[0] == repo]
        tc = sorted(ms[k]["t_comment"] for k in ks)
        span = tc[-1] - tc[0]
        p["repos"][repo] = {"claims": len(ks), "span_days": span / 86400, "arrivals_per_day": (len(ks) - 1) / (span / 86400)}
    p["writes_per_claim"] = 6
    p["storage_writes_per_day"] = {r: v["writes_per_day_at_first_cost"]
                                   for r, v in A.analyse(rows, moves)[0]["A5_storage_budget"]["per_contract"].items()}
    p["expiry_share"] = sum(1 for k in by if ms[k]["final_status"] == "expired") / len(by)
    return p


def simulate(p, repo, policy, rng):
    lam = p["repos"][repo]["arrivals_per_day"] / 86400
    cap = p["storage_writes_per_day"].get(repo, min(p["storage_writes_per_day"].values()))
    if "budget" in policy:
        cap *= 2  # halve the per-write snapshot size
    fail = dict(p["fail_per_run"])
    allgaps = [g for gs in p["resume_gap_by_class"].values() for g in gs]
    horizon = DAYS * 86400
    t = 0.0
    arrivals = []
    while True:
        t += rng.expovariate(lam)
        if t > horizon:
            break
        arrivals.append(t)
    # event queue: (ready_time, seq, claim, attempt)
    ready = [(a, i, i, 0) for i, a in enumerate(arrivals)]
    heapq.heapify(ready)
    server_free = 0.0
    writes = collections.deque()
    done = {}
    seq = len(arrivals)
    budget_classes = {"OTHER/STORAGE_BUDGET"}
    while ready:
        rt, _, cid, attempt = heapq.heappop(ready)
        start = max(rt, server_free)
        if start > horizon * 1.5:
            break
        v = rng.choice(p["first_run_verify_s"]) if attempt == 0 else 0.0
        c = rng.choice(p["first_run_chain_s"])
        c = max(c, WINDOW)
        if "parallel_verify" in policy:
            start = max(rt + v, server_free)  # proof check outside the lock
            work = c
        else:
            work = v + c
        # storage budget: rolling 24 h of contract writes
        while writes and writes[0] <= start - 86400:
            writes.popleft()
        outcome = None
        if "stress" in policy and len(writes) + p["writes_per_claim"] > cap:
            outcome = "OTHER/STORAGE_BUDGET"
        else:
            r = rng.random()
            acc = 0.0
            for cls, pr in fail.items():
                if cls in budget_classes:
                    continue
                acc += pr
                if r < acc:
                    outcome = cls
                    break
        extra = 0.0
        if outcome == "RATE_LIMIT" and "retry_after" in policy and rng.random() < 0.9:
            extra, outcome = rng.uniform(1, 46) + rng.uniform(1, 46), None
        if outcome == "AMBIGUOUS" and "ambiguous" in policy:
            extra, outcome = 120 + rng.uniform(0, 15), None
        if outcome is None:
            end = start + work + extra
            for _ in range(p["writes_per_claim"]):
                writes.append(end)
            server_free = end
            done[cid] = end - arrivals[cid]
            continue
        if outcome in budget_classes:
            server_free = start + (60 if "budget" in policy else work * 0.3)
            k = max(1, len(writes) + p["writes_per_claim"] - math.floor(cap))
            free_at = writes[min(k, len(writes)) - 1] + 86400
            nxt = math.ceil(max(free_at, start) / CRON) * CRON
        else:
            server_free = start + work * rng.random() + extra
            gaps = p["resume_gap_by_class"].get(outcome) or allgaps
            nxt = server_free + rng.choice(gaps)
        seq += 1
        heapq.heappush(ready, (nxt, seq, cid, attempt + 1))
    lat = sorted(v for cid, v in done.items() if arrivals[cid] >= WARMUP and arrivals[cid] <= horizon - 86400)
    unfinished = sum(1 for cid, a in enumerate(arrivals) if WARMUP <= a <= horizon - 86400 and cid not in done)
    return lat, unfinished


# Calibrated scenario: no storage budget (it bound only on the last day of data). Stress scenario:
# the per-contract daily budget at today's measured write cost applies from day 0.
POLICIES = {
    "baseline": set(),
    "P1_retry_after": {"retry_after"},
    "P2_ambiguous_in_run": {"ambiguous"},
    "P1+P2": {"retry_after", "ambiguous"},
    "P3_verify_outside_lock": {"parallel_verify"},
    "P1+P2+P3": {"retry_after", "ambiguous", "parallel_verify"},
    "stress_baseline": {"stress"},
    "stress_P1+P2+P3": {"stress", "retry_after", "ambiguous", "parallel_verify"},
    "stress_P5_half_snapshot_cost": {"stress", "budget"},
    "stress_all": {"stress", "retry_after", "ambiguous", "parallel_verify", "budget"},
}


def main():
    p = measure()
    with open(os.path.join(ROOT, "data", "model_params.json"), "w") as fh:
        json.dump(p, fh, indent=1, sort_keys=True)
    out = {"label": "MODEL, not a measurement", "seed": SEED, "reps": REPS, "days": DAYS, "results": {}}
    for repo in A.REPOS:
        out["results"][repo] = {}
        for name, pol in POLICIES.items():
            rng = random.Random(f"{SEED}-{repo}-{name}")
            med, p90, unf, n = [], [], 0, 0
            for _ in range(REPS):
                lat, u = simulate(p, repo, pol, rng)
                if lat:
                    med.append(A.pct(lat, 0.5))
                    p90.append(A.pct(lat, 0.9))
                unf += u
                n += len(lat) + u
            out["results"][repo][name] = {"median_s": sorted(med)[len(med) // 2], "p90_s": sorted(p90)[len(p90) // 2],
                                          "unfinished_share": unf / n if n else None}
    for repo in A.REPOS:
        for name in POLICIES:
            b = out["results"][repo]["stress_baseline" if name.startswith("stress") else "baseline"]["p90_s"]
            r = out["results"][repo][name]
            r["p90_change"] = (r["p90_s"] - b) / b if b else None
    with open(os.path.join(ROOT, "data", "model_results.json"), "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    for repo in A.REPOS:
        for name, r in out["results"][repo].items():
            print(f"{repo:26s} {name:24s} median {r['median_s']/60:7.1f} min  p90 {r['p90_s']/60:7.1f} min  "
                  f"unfinished {r['unfinished_share']:.3f}  p90 change {r['p90_change']:+.0%}")


if __name__ == "__main__":
    main()
