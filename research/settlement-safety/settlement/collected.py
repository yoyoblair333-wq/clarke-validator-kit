"""Turn a file saved by collector/index.html into survival cohorts with the same shape as risk.accepted_cohort.

Coverage is explicit: a transaction counts only if the blocks it needs have timestamps; the denominator of the risk
set is every accepted, finalized transaction in the range (finalization never comes before the window closes, which
is checked on the timed sample and reported as `earliest_finalization_s`).
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

DECISIONS = {"Accepted", "LeaderTimeout", "Undetermined"}


def load_file(path: Path) -> dict:
    d = json.loads(Path(path).read_text())
    if d.get("schema") != "settlement-safety-collected/v1":
        raise ValueError(f"{path}: not a settlement-safety collector file")
    d["blockTimes"] = {int(k): v for k, v in d["blockTimes"].items()}
    return d


def timelines(d: dict) -> dict:
    by = defaultdict(list)
    for b, i, kind, tx, a, rv in d["events"]:
        by[tx].append((b, i, kind, a, rv))
    for v in by.values():
        v.sort()
    return by


def cohorts(d: dict) -> dict:
    T = d["blockTimes"]
    by = timelines(d)
    acc = {"n": 0, "appeal_times": [], "change_times_conservative": [], "change_times_vote_record": [],
           "finalization_s": [], "recomputed_without_own_appeal": 0, "untimed_appealed": 0}
    neg = {"n": 0, "appeal_times": [], "change_times_conservative": [], "change_times_vote_record": [], "untimed_appealed": 0}
    recipient = {}
    for tx, evs in by.items():
        news = [e for e in evs if e[2] == "New"]
        if news:
            recipient[tx] = news[0][3]
        decs = [e for e in evs if e[2] in DECISIONS]
        fin = next((e for e in evs if e[2] == "Finalized"), None)
        if not decs or fin is None:
            continue
        first = decs[0]
        coh = acc if first[2] == "Accepted" else neg
        coh["n"] += 1
        appeals = [e for e in evs if e[2] == "Appeal" and e[0] >= first[0]]
        if first[2] == "Accepted":
            later_acc = [e for e in decs[1:] if e[2] == "Accepted"]
            if later_acc and not appeals:
                acc["recomputed_without_own_appeal"] += 1
            if first[0] in T and fin[0] in T:
                acc["finalization_s"].append(T[fin[0]] - T[first[0]])
        if not appeals:
            continue
        ap = appeals[0]
        if first[0] not in T or ap[0] not in T:
            coh["untimed_appealed"] += 1
            continue
        t0 = T[first[0]]
        coh["appeal_times"].append(T[ap[0]] - t0)
        # Outcome: the appeal round's closing vote (result 1 = majority agree keeps an Accepted verdict), else the next decision.
        close = next((e for e in evs if e[2] == "Revealed" and e[0] >= ap[0] and e[4] and e[4][1]), None)
        nxt = next((e for e in decs if (e[0], e[1]) > (ap[0], ap[1])), None)
        changed_at = None
        if first[2] == "Accepted" and close is not None and close[4][2] != 1:
            changed_at = close
        elif nxt is not None and nxt[2] != first[2]:
            changed_at = nxt
        if changed_at is not None and changed_at[0] in T:
            dt = T[changed_at[0]] - t0
            coh["change_times_conservative"].append(dt)
            if changed_at is close:
                coh["change_times_vote_record"].append(dt)
    for c in (acc, neg):
        c["appeal_times"].sort()
        c["change_times_conservative"].sort()
        c["change_times_vote_record"].sort()
    acc["earliest_finalization_s"] = min(acc["finalization_s"]) if acc["finalization_s"] else None
    acc["finalization_timed"] = len(acc.pop("finalization_s"))
    acc["label"] = f"{d['deployment']}: Accepted verdicts (collected)"
    neg["label"] = f"{d['deployment']}: 'no result' verdicts (collected)"
    coverage = {"range": d["range"], "complete": d["complete"], "transactions": d["transactions"],
                "appealed": d["appealedTransactions"], "blocks_timed": d["blocksTimed"], "blocks_needed": d["blocksNeeded"],
                "timestamp_mode": d["timestampMode"]}
    return {"deployment": d["deployment"], "accepted": acc, "no_result": neg, "coverage": coverage,
            "contracts_with_appeals": len({recipient.get(t) for t, v in by.items() if any(e[2] == "Appeal" for e in v)} - {None})}


def load_all(directory: Path) -> list[dict]:
    out = []
    for p in sorted(Path(directory).glob("*.json")):
        out.append(cohorts(load_file(p)))
    return out
