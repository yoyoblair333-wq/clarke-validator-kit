"""Analysis of the live studionet runs (data/live/runs.jsonl + data/live/tx/*.json)."""
import glob
import json
import os
from collections import Counter, defaultdict

from .receipts import rounds
from . import model as M

NORMAL = ("Accepted", "Undetermined", "Leader Rotation", "Leader Timeout", "Validators Timeout")
VAL_APPEAL = ("Validator Appeal Failed", "Validator Appeal Successful")
LEAD_APPEAL = ("Leader Appeal Failed", "Leader Appeal Successful")


def effective_agree(pct):
    """vote(p) agrees when os.urandom(1)[0] % 100 < p: a byte is 0-255, so the modulo is biased
    (p=50 -> 150/256 = 58.6%, p=70 -> 196/256 = 76.6%). The model uses this exact rate."""
    return sum(1 for b in range(256) if b % 100 < pct) / 256


def wilson(k, n, z=1.959963984540054):
    if not n:
        return None
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * ((ph * (1 - ph) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def load(live_dir, items_path):
    runs = [json.loads(x) for x in open(os.path.join(live_dir, "runs.jsonl")) if x.strip()]
    job_of = {r["tx"]: r["job"] for r in runs if r.get("event") == "sent"}
    txs = {}
    for f in sorted(glob.glob(os.path.join(live_dir, "tx", "*.json"))):
        t = json.load(open(f))
        if t.get("hash") in job_of:
            txs[t["hash"]] = t
    items = {i["id"]: i for i in (json.loads(x) for x in open(items_path))}
    return runs, job_of, txs, items


def tx_count(runs):
    """Transactions this study sent: deploy + writes + appeals that went out (failed appeal
    sends are counted too, conservatively)."""
    c = Counter(r["event"] for r in runs)
    return {"deploy_and_writes": c.get("sent", 0), "appeals_sent": c.get("appeal_sent", 0),
            "appeal_send_errors": c.get("appeal_failed", 0), "lost_hash": c.get("lost_hash", 0),
            "total": c.get("sent", 0) + c.get("appeal_sent", 0) + c.get("appeal_failed", 0) + c.get("lost_hash", 0)}


def votes_for(r):
    return r["agree"] + (1 if r.get("leader_vote") == "agree" and r["has_leader"] else 0)


def majority_rule_check(all_rounds):
    """Every normal attempt with a leader: accepted <=> agree votes (leader's own included)
    > size/2, counting idle/timeout as not-agree. Returns (consistent, total, exceptions)."""
    ok, tot, bad = 0, 0, []
    for job, r in all_rounds:
        if r["kind"] not in ("Accepted", "Undetermined", "Leader Rotation") or not r["has_leader"]:
            continue
        tot += 1
        acc = r["kind"] == "Accepted"
        pred = votes_for(r) * 2 > r["size"]
        if acc == pred:
            ok += 1
        else:
            bad.append({"job": job, "kind": r["kind"], "size": r["size"], "votes_for": votes_for(r),
                        "leader_vote": r.get("leader_vote")})
    return ok, tot, bad


def appeal_rule_check(all_rounds):
    """Validator appeals: successful <=> disagree (idle counted as disagree, Studio's outcome
    rule) > m/2."""
    ok, tot, bad = 0, 0, []
    for job, r in all_rounds:
        if r["kind"] not in VAL_APPEAL:
            continue
        tot += 1
        succ = r["kind"].endswith("Successful")
        pred = (r["disagree"] + r["idle"] + r["timeout"]) * 2 > r["size"]
        if succ == pred:
            ok += 1
        else:
            bad.append({"job": job, "kind": r["kind"], "size": r["size"], "agree": r["agree"],
                        "disagree": r["disagree"], "idle": r["idle"]})
    return ok, tot, bad


def ladders(txs, job_of):
    """Sequence of (kind, size, fresh?) per transaction; fresh = no address seen earlier in it."""
    out = {}
    for h, t in txs.items():
        seen, seq = set(), []
        for r in rounds(t):
            a = set(r["addresses"])
            seq.append({"kind": r["kind"], "size": r["size"], "overlap_with_earlier": len(a & seen),
                        "has_leader": r["has_leader"]})
            seen |= a
        out[job_of[h]] = {"tx": h, "rounds": seq, "distinct_validators": len(seen)}
    return out


def analyse(live_dir, items_path, seat_error_model=None, mc=None):
    runs, job_of, txs, items = load(live_dir, items_path)
    all_rounds = [(job_of[h], r) for h, t in txs.items() for r in rounds(t)]
    S = {"tx_budget": tx_count(runs), "transactions_finalized": len(txs)}

    # -- committee sizes and ladder
    lad = ladders(txs, job_of)
    S["ladders"] = lad
    sizes = defaultdict(Counter)
    for job, L in lad.items():
        normal_level = 0
        prev = None
        for i, r in enumerate(L["rounds"]):
            k = r["kind"]
            if k in NORMAL:
                if normal_level == 0:
                    tag = "normal_round_0" if i == 0 else "normal_round_0_after_rotation"
                else:
                    tag = "recompute_after_appeal"
                sizes[tag][r["size"]] += 1
            elif k in VAL_APPEAL:
                tag = "validator_appeal_first" if (prev is None or prev in NORMAL) else "validator_appeal_after_failed_appeal"
                sizes[tag][r["size"]] += 1
                if k.endswith("Successful"):
                    normal_level += 1
            elif k in LEAD_APPEAL:
                sizes["leader_appeal"][r["size"]] += 1
                normal_level += 1
            prev = k
    S["committee_sizes"] = {k: dict(sorted(v.items())) for k, v in sizes.items()}
    fresh = [r["overlap_with_earlier"] for L in lad.values() for r in L["rounds"] if r["kind"] in VAL_APPEAL]
    S["validator_appeals_fully_fresh"] = {"k": sum(1 for x in fresh if x == 0), "n": len(fresh)}
    S["even_committees"] = sum(1 for _, r in all_rounds if r["size"] % 2 == 0)
    S["rounds_total"] = len(all_rounds)
    S["max_distinct_validators_in_one_tx"] = max((L["distinct_validators"] for L in lad.values()), default=0)

    # -- majority and appeal rules
    ok, tot, bad = majority_rule_check(all_rounds)
    S["majority_rule"] = {"consistent": ok, "attempts": tot, "exceptions": bad}
    ok, tot, bad = appeal_rule_check(all_rounds)
    S["appeal_rule"] = {"consistent": ok, "appeals": tot, "exceptions": bad}

    # -- vote(p): attempts accepted vs binomial; rotations
    vp = {}
    for p in (50, 70, 0):
        tag = {50: "E1", 70: "E2", 0: "E3"}[p]
        jobs = [(h, job_of[h]) for h in txs if job_of[h].startswith(tag + "|")]
        att = acc = und = 0
        rot_rounds = 0
        same_committee = [0, 0]
        for h, j in jobs:
            rs = rounds(txs[h])
            first = []
            for r in rs:
                if r["kind"] in ("Leader Rotation", "Accepted", "Undetermined"):
                    first.append(r)
                    if r["kind"] != "Leader Rotation":
                        break
                else:
                    break
            att += len(first)
            acc += sum(1 for r in first if r["kind"] == "Accepted")
            und += 1 if first and first[-1]["kind"] == "Undetermined" else 0
            rot_rounds += sum(1 for r in first if r["kind"] == "Leader Rotation")
            for a, b in zip(first, first[1:]):
                va = set(a["addresses"]) - {a["leader"]}
                vb = set(b["addresses"]) - {b["leader"]}
                same_committee[1] += 1
                same_committee[0] += (set(a["addresses"]) == set(b["addresses"])) or (va == vb)
        pe = effective_agree(p)
        a_model = M.tail(5, 3, pe)
        acc_m, und_m, att_m = M.random_vote_round(5, pe, rotations=0 if p == 0 else 2)
        vp[f"vote{p}"] = {"transactions": len(jobs), "attempts": att, "attempts_accepted": acc,
                          "seat_agree_probability": pe,
                          "attempt_accept_rate": acc / att if att else None,
                          "attempt_accept_ci95": wilson(acc, att),
                          "model_attempt_accept_rate": a_model,
                          "undetermined_txs": und, "model_undetermined_rate": und_m,
                          "rotation_rounds": rot_rounds,
                          "rotations_same_committee": {"k": same_committee[0], "n": same_committee[1]}}
    S["vote_lever"] = vp

    # -- appeal outcomes on vote(50): model P(success) = P(majority of m disagree) = tail(m, m//2+1, 0.5)
    ap = Counter()
    for job, r in all_rounds:
        if job.startswith("E1|") and r["kind"] in VAL_APPEAL:
            ap[(r["size"], r["kind"].endswith("Successful"))] += 1
    S["vote50_appeals"] = [{"size": m, "successful": s, "count": c,
                            "model_success_rate": M.tail(m, m // 2 + 1, 1 - effective_agree(50))} for (m, s), c in sorted(ap.items())]

    # -- judge: per-seat answers vs gold, appeal outcomes on wrong / right results
    S["judge"] = judge_analysis(txs, job_of, items, seat_error_model, mc)

    # -- timing: accepted -> finalized on unappealed transactions (appeal window)
    win = []
    for h, t in txs.items():
        if job_of[h].startswith("E2|") and t.get("timestamp_awaiting_finalization") and t.get("last_vote_timestamp"):
            pass
        rs = t.get("rounds") or []
        if job_of[h].startswith("E2|") and len(rs) >= 1:
            mon = rs[-1].get("monitoring") or {}
            fin = None
            acc = mon.get("ACCEPTED")
            cm = t.get("current_monitoring") or {}
            fin = cm.get("FINALIZED") if isinstance(cm, dict) else None
            if acc and fin:
                win.append(fin - acc)
    S["accepted_to_finalized_s_unappealed"] = sorted(round(x, 1) for x in win)
    return S


def judge_analysis(txs, job_of, items, seat_error_model=None, mc=None):
    seats, per_tx = [], []
    for h, t in txs.items():
        j = job_of[h]
        if not j.startswith("E4|"):
            continue
        item = items[j.split("|", 2)[2]]
        gold = item["gold"]
        rs = rounds(t)
        r0 = rs[0] if rs else None
        rec = {"item": item["id"], "gold": gold, "tx": h,
               "previous_consensus": item["jury_vs_single"]["consensus"],
               "rounds": [(r["kind"], r["size"]) for r in rs]}
        # the answer each seat stands for: leader label; agree -> same; disagree -> other label
        prev_label = None
        for i, r in enumerate(rs):
            label = r.get("leader_value")
            if r["kind"] in VAL_APPEAL:
                label = prev_label
            if label in ("yes", "no"):
                other = "no" if label == "yes" else "yes"
                if r["has_leader"] and r["kind"] not in VAL_APPEAL:
                    seats.append({"item": item["id"], "round": i, "role": "leader", "family": r["leader_family"],
                                  "answer": label, "wrong": label != gold})
                for v, fam in zip(r["votes"], r["families"]):
                    if v in ("agree", "disagree"):
                        ans = label if v == "agree" else other
                        seats.append({"item": item["id"], "round": i, "role": "validator", "family": fam,
                                      "answer": ans, "wrong": ans != gold})
            if r["kind"] in ("Accepted",):
                prev_label = label
            elif r["kind"] in NORMAL:
                prev_label = label
        accepted = [(i, r) for i, r in enumerate(rs) if r["kind"] == "Accepted"]
        first_acc = accepted[0][1].get("leader_value") if accepted else None
        final = None
        if t.get("result_name") and accepted:
            final = accepted[-1][1].get("leader_value")
        appeal = next((r for r in rs if r["kind"] in VAL_APPEAL), None)
        rec.update({"first_accepted": first_acc, "first_accepted_wrong": (first_acc != gold) if first_acc else None,
                    "appeal": appeal["kind"] if appeal else None, "appeal_size": appeal["size"] if appeal else None,
                    "final_accepted": final, "final_wrong": (final != gold) if final else None,
                    "same_as_jury_vs_single": first_acc == item["jury_vs_single"]["consensus"] if first_acc else None})
        per_tx.append(rec)
    n_w = sum(1 for s in seats if s["wrong"])
    wrong_first = [r for r in per_tx if r["first_accepted_wrong"]]
    right_first = [r for r in per_tx if r["first_accepted_wrong"] is False]
    ov_w = sum(1 for r in wrong_first if r["appeal"] == "Validator Appeal Successful")
    ap_w = sum(1 for r in wrong_first if r["appeal"])
    ov_r = sum(1 for r in right_first if r["appeal"] == "Validator Appeal Successful")
    ap_r = sum(1 for r in right_first if r["appeal"])
    fam = defaultdict(lambda: [0, 0])
    for s in seats:
        fam[s["family"]][0] += s["wrong"]
        fam[s["family"]][1] += 1
    out = {"transactions": len(per_tx), "seats_with_answer": len(seats), "seats_wrong": n_w,
           "seat_error": n_w / len(seats) if seats else None,
           "seat_error_ci95": wilson(n_w, len(seats)),
           "first_accepted_wrong": len(wrong_first),
           "first_accepted_right": len(right_first),
           "undetermined_or_none": sum(1 for r in per_tx if r["first_accepted"] is None),
           "repeat_of_jury_vs_single_answer": {"k": sum(1 for r in per_tx if r["same_as_jury_vs_single"]),
                                               "n": sum(1 for r in per_tx if r["same_as_jury_vs_single"] is not None)},
           "appeals_on_wrong": {"appealed": ap_w, "overturned": ov_w, "ci95": wilson(ov_w, ap_w)},
           "appeals_on_right": {"appealed": ap_r, "overturned": ov_r},
           "final_wrong": sum(1 for r in per_tx if r["final_wrong"]),
           "final_known": sum(1 for r in per_tx if r["final_wrong"] is not None),
           "by_family": {f: {"wrong": v[0], "seats": v[1]} for f, v in sorted(fam.items())},
           "per_tx": per_tx}
    if seat_error_model is not None:
        # independence: a fresh 7-seat appeal overturns a wrong result unless >= 4 of 7 err
        out["model_independent_overturn_wrong"] = M.appeal_success(7, seat_error_model, True)
    if mc is not None:
        out["model_family_overturn_wrong"] = mc
    return out
