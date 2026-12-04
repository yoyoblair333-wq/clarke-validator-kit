"""Control: studionet receipts, where every validator's execution is timed by the simulator.

Studionet is GenLayer's hosted simulator, not a validator network: one process runs all
validators, so 'finishing last' there measures model and provider speed only. It is used to
show that the last-position test finds systematic lateness when it exists, and to show how the
simulator treats the slowest seat (it stops waiting once a quorum is reached)."""
from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict

import numpy as np
from scipy.stats import chi2

from .inputs import HERE, SRC, write_csv


def load(path=None):
    p = path or SRC["studionet"]
    if not p.exists():
        return []
    with gzip.open(p, "rt") as f:
        return [json.loads(l) for l in f]


def seat_times(tx):
    """[(index, run_end, ended)] for the last round's validators, from the monitoring stamps."""
    rounds = tx.get("rounds") or []
    if not rounds:
        return None
    mon = rounds[-1]["monitoring"]
    out = []
    i = 0
    while f"COMMITTING.VALIDATOR_{i}.RUN_START" in mon or f"COMMITTING.VALIDATOR_{i}.RUN_END" in mon:
        end = mon.get(f"COMMITTING.VALIDATOR_{i}.RUN_END")
        ended = any(k.startswith(f"COMMITTING.VALIDATOR_{i}_END.attempt") for k in mon)
        out.append((i, end, ended))
        i += 1
    return out


def analyse(txs, write=False):
    lr = [t for t in txs if (t.get("last_round") or {}).get("round_validators")]
    one_round = [t for t in lr if len(t.get("rounds") or []) == 1]
    idle_is_slowest = idle_total = 0
    mapping_ok = mapping_checked = 0
    last_counts, seats = Counter(), Counter()
    exp_last = defaultdict(float)
    models = {}
    for t in one_round:
        st = seat_times(t)
        vals = t["last_round"]["round_validators"]
        names = t["last_round"].get("validator_votes_name") or []
        if not st or len(st) != len(vals):
            continue
        timed = [(i, e) for i, e, _ in st if e is not None]
        if len(timed) < 3:
            continue
        not_ended = [i for i, _, ended in st if not ended]
        idle_idx = [i for i, n in enumerate(names) if n == "IDLE"]
        if idle_idx or not_ended:
            mapping_checked += 1
            mapping_ok += sorted(idle_idx) == sorted(not_ended)
        slowest = max(timed, key=lambda s: s[1])[0]
        timed_idx = {i for i, _ in timed}
        for i in idle_idx:
            if i in timed_idx:
                idle_total += 1
                idle_is_slowest += i == slowest
        for i, _ in timed:
            seats[vals[i].lower()] += 1
            exp_last[vals[i].lower()] += 1 / len(timed)
        last_counts[vals[slowest].lower()] += 1
        for v in t["rounds"][-1]["validators"]:
            if v.get("address"):
                models[v["address"].lower()] = v.get("model")
    rounds = sum(last_counts.values())
    vals_sorted = sorted(seats, key=lambda a: -seats[a])
    rank = {a: f"S{i + 1:02d}" for i, a in enumerate(vals_sorted)}
    exp = dict(exp_last)   # 1/(timed seats) per round
    x2 = sum((last_counts[a] - exp[a]) ** 2 / exp[a] for a in seats if exp[a] > 0)
    df = len(seats) - 1
    rows = []
    for a in vals_sorted:
        rows.append([rank[a], seats[a], last_counts[a], round(exp[a], 1),
                     round(100 * last_counts[a] / seats[a], 1) if seats[a] else None])
    if write:
        write_csv(HERE / "data" / "studionet_last_finisher.csv",
                  ["rank", "seats", "finished_last", "expected_if_random", "finished_last_pct"], rows)
    # Leader predictability on studionet
    act_is_leader = sum(1 for t in lr if t.get("activator") and t.get("last_leader")
                        and t["activator"].lower() == t["last_leader"].lower())
    seeds = Counter((t.get("random_seed") or "").strip("0x") == "" for t in lr)
    lead_idx = Counter(str((t.get("last_round") or {}).get("leader_index")) for t in lr)
    owner = defaultdict(set)
    hashes = []
    for t in lr:
        r = t["last_round"]
        for a, v, h in zip(r.get("round_validators") or [], r.get("validator_votes") or [], r.get("validator_votes_hash") or []):
            if h and int(h, 16):
                hashes.append(h)
                owner[h].add((a.lower(), v))
    dup = len(hashes) - len(set(hashes))
    repeated = [h for h in owner if hashes.count(h) > 1]
    repeated_same_owner_and_vote = sum(len(owner[h]) == 1 for h in repeated)
    by_model = defaultdict(lambda: [0, 0])
    for a in seats:
        m = models.get(a) or "unknown"
        by_model[m][0] += seats[a]
        by_model[m][1] += last_counts[a]
    return {
        "receipts": len(txs), "with_round_data": len(lr), "single_round": len(one_round), "rounds_timed": rounds,
        "validators": len(seats), "X2_finished_last": x2, "df": df, "p": float(chi2.sf(x2, df)) if df > 0 else None,
        "max_finished_last_pct": max((r[4] for r in rows if r[1] >= 15), default=None),
        "min_finished_last_pct": min((r[4] for r in rows if r[1] >= 15), default=None),
        "idle_seats": idle_total, "idle_seat_was_slowest": idle_is_slowest,
        "index_mapping_checked": mapping_checked, "index_mapping_consistent": mapping_ok,
        "activator_is_leader": [act_is_leader, len(lr)], "random_seed_zero": seeds.get(True, 0),
        "leader_index_counts": dict(lead_idx),
        "commit_hashes": len(hashes), "duplicate_commit_hashes": dup, "repeated_hashes": len(repeated),
        "repeated_hashes_same_validator_and_vote": repeated_same_owner_and_vote,
        "models": len(by_model),
    }


def run():
    txs = load()
    if not txs:
        return {"status": "no studionet file"}
    return analyse(txs, write=True)
