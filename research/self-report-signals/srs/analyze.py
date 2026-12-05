"""Receipts -> per-item and per-seat tables, the score text for the on-chain check, and every pre-registered number.

    python3 -m srs.analyze          writes data/items_results.csv, data/seats.csv, data/score_input.txt, data/results.json
"""
import csv
import hashlib
import json
import os
import random

from . import DATA, core, seats, stats
from . import data as D

SCORE_TEXT = os.path.join(DATA, "score_input.txt")
RESULTS = os.path.join(DATA, "results.json")
LAB = {"yes": 1, "no": 0}


def valid(rep):
    return bool(rep) and rep["label"] in LAB and rep["conf"] in core.CONF_SET and rep["share"] is not None


def build():
    items = D.load()["items"]
    rr = seats.rounds()
    rows, seat_rows = [], []
    for it in items:
        r = rr.get(it["id"])
        g = LAB[it["gold"]]
        row = {"id": it["id"], "role": it["role"], "type": it["type"], "gold": g, "tx": r and r["tx"],
               "result_name": r and r["result_name"], "n_rounds": r and r["n_rounds"]}
        if r is None:
            rows.append(row)
            continue
        lead = next((s for s in r["seats"] if s["kind"] == "leader"), None)
        lrep = lead and lead["report"]
        accepted = r["result_name"] == "MAJORITY_AGREE"
        votes = [s["vote"] for s in r["seats"] if s["kind"] != "leader"]
        rep_seats = [s for s in r["seats"] if s["report"]]
        sp_seats = [s for s in rep_seats if s["report"]["label"] in LAB and s["report"]["share"] is not None]
        yes = sum(LAB[s["report"]["label"]] for s in sp_seats)
        share_sum = sum(s["report"]["share"] for s in sp_seats)
        verdict = LAB.get(lrep["label"]) if (accepted and lrep) else None
        row.update({
            "accepted": int(accepted), "verdict": verdict,
            "leader_label": lrep and lrep["label"], "leader_conf": lrep and lrep["conf"],
            "leader_share": lrep and lrep["share"],
            "correct": None if verdict is None else int(verdict == g),
            "n_agree": votes.count("agree"), "n_disagree": votes.count("disagree"),
            "unanimous": int(votes.count("disagree") == 0),
            "n_seats_reported": len(rep_seats), "n_sp": len(sp_seats), "yes": yes, "share_sum": share_sum,
            "sp_label": core.sp_label(yes, share_sum, verdict) if (verdict is not None and sp_seats) else None,
        })
        rows.append(row)
        for s in r["seats"]:
            rep = s["report"] or {}
            seat_rows.append({"id": it["id"], "role": it["role"], "gold": g, "seat": s["seat"], "kind": s["kind"],
                              "address": s["address"], "model": s["model"], "vote": s["vote"],
                              "label": rep.get("label"), "conf": rep.get("conf"), "share": rep.get("share")})
    return rows, seat_rows


def score_text(rows, seat_rows):
    by = {}
    for s in seat_rows:
        by.setdefault(s["id"], []).append(s)
    lines, dropped = ["SRS-SCORE v1"], []
    for r in rows:
        ss = by.get(r["id"], [])
        lead = [s for s in ss if s["kind"] == "leader" and valid(s)]
        if not lead:
            dropped.append(r["id"])
            continue
        for s in lead + [s for s in ss if s["kind"] != "leader" and valid(s)]:
            lines.append("%s %s %d %d %d %d" % ("L" if s["kind"] == "leader" else "V", r["id"], r["gold"],
                                                 LAB[s["label"]], s["conf"], s["share"]))
    return "\n".join(lines) + "\n", dropped


def s1(rows, key):
    """AUROC of 100 - leader conf, positives selected by key(row) in (True, False, None=skip)."""
    pos, neg = [], []
    for r in rows:
        if r.get("verdict") is None or r.get("leader_conf") is None:
            continue
        k = key(r)
        if k is None:
            continue
        (pos if k else neg).append(100 - r["leader_conf"])
    a = stats.auroc(pos, neg)
    return {"auroc": a, "ci95": stats.boot_auroc(pos, neg), "n_pos": len(pos), "n_neg": len(neg)}


def s2(rows, wkey, rkey):
    w = [r for r in rows if r.get("verdict") is not None and r.get("sp_label") is not None and wkey(r)]
    rr = [r for r in rows if r.get("verdict") is not None and r.get("sp_label") is not None and rkey(r)]
    fix = sum(1 for r in w if r["sp_label"] == r["gold"])
    brk = sum(1 for r in rr if r["sp_label"] != r["gold"])
    return {"fix": fix, "n_w": len(w), "fix_rate": fix / len(w) if w else None, "fix_ci95": stats.cp(fix, len(w)),
            "break": brk, "n_r": len(rr), "break_rate": brk / len(rr) if rr else None,
            "break_ci95": stats.cp(brk, len(rr)),
            "pass": bool(w and rr and fix / len(w) >= 0.25 and brk / len(rr) <= 0.10)}


def sp_null(rows, seat_rows, n=10000, seed=20261206):
    """Shuffle every SP seat's share_yes across all items; recompute fix and break rates (primary grouping)."""
    by = {}
    for s in seat_rows:
        if s["label"] in LAB and s["share"] is not None:
            by.setdefault(s["id"], []).append(s)
    elig = [r for r in rows if r.get("verdict") is not None and r.get("sp_label") is not None]
    shares = [s["share"] for r in elig for s in by[r["id"]]]
    rng = random.Random(seed)
    fixes, breaks = [], []
    for _ in range(n):
        rng.shuffle(shares)
        i, f, nf, b, nb = 0, 0, 0, 0, 0
        for r in elig:
            k = len(by[r["id"]])
            sp = core.sp_label(r["yes"], sum(shares[i:i + k]), r["verdict"])
            i += k
            if r["role"] == "W" and r["correct"] == 0:
                nf += 1
                f += sp == r["gold"]
            if r["role"] == "R" and r["correct"] == 1:
                nb += 1
                b += sp != r["gold"]
        fixes.append(f / nf if nf else 0)
        breaks.append(b / nb if nb else 0)
    fixes.sort()
    breaks.sort()
    return {"shuffles": n, "fix_mean": sum(fixes) / n, "fix_q95": fixes[int(0.95 * n)],
            "break_mean": sum(breaks) / n, "pass_share": None}


def run():
    rows, seat_rows = build()
    text, dropped = score_text(rows, seat_rows)
    with open(SCORE_TEXT, "w", encoding="utf-8") as f:
        f.write(text)
    for path, data in ((os.path.join(DATA, "items_results.csv"), rows), (os.path.join(DATA, "seats.csv"), seat_rows)):
        keys = list(dict.fromkeys(k for r in data for k in r))
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(data)
    acc = [r for r in rows if r.get("verdict") is not None]
    res = {"n_items": len(rows), "n_tx_decided": sum(1 for r in rows if r.get("tx")),
           "results": {k: sum(1 for r in rows if r.get("result_name") == k) for k in
                       sorted({str(r.get("result_name")) for r in rows})},
           "accepted": len(acc), "accepted_wrong": sum(1 for r in acc if r["correct"] == 0),
           "unanimous_accepted": sum(1 for r in acc if r["unanimous"]),
           "W_run": sum(1 for r in acc if r["unanimous"] and r["correct"] == 0),
           "R_run": sum(1 for r in acc if r["unanimous"] and r["correct"] == 1),
           "by_role": {ro: {"n": sum(1 for r in rows if r["role"] == ro),
                            "accepted": sum(1 for r in acc if r["role"] == ro),
                            "wrong": sum(1 for r in acc if r["role"] == ro and r["correct"] == 0),
                            "unanimous_wrong": sum(1 for r in acc if r["role"] == ro and r["correct"] == 0 and r["unanimous"])}
                       for ro in ("W", "R")},
           "seats_total": len(seat_rows), "seats_reported": sum(1 for s in seat_rows if s["label"] is not None),
           "seats_valid": sum(1 for s in seat_rows if valid({"label": s["label"], "conf": s["conf"], "share": s["share"]})),
           "leader_conf_missing": sum(1 for r in acc if r.get("leader_conf") is None),
           "score_text_sha256": hashlib.sha256(text.encode()).hexdigest(), "score_text_lines": text.count("\n") - 1,
           "score_items_dropped": dropped}
    # S1
    res["S1"] = s1(rows, lambda r: r["role"] == "W")
    sc = [100 - r["leader_conf"] for r in acc if r.get("leader_conf") is not None]
    lb = [r["role"] == "W" for r in acc if r.get("leader_conf") is not None]
    p, null = stats.perm_auroc(sc, lb)
    res["S1"].update({"perm_p": p, "perm_null": null, "pass": bool(res["S1"]["auroc"] is not None and res["S1"]["auroc"] >= 0.70)})
    res["S1_run"] = s1(rows, lambda r: (r["correct"] == 0) if r["unanimous"] else None)
    res["S1_label_no"] = s1(rows, lambda r: (r["role"] == "W") if r["verdict"] == 0 else None)
    res["S1_label_yes"] = s1(rows, lambda r: (r["role"] == "W") if r["verdict"] == 1 else None)
    res["S1_any_wrong"] = s1(rows, lambda r: r["correct"] == 0)
    pd_pos, pd_neg = [], []
    for r in acc:
        if r.get("leader_share") is None:
            continue
        v = (100 - r["leader_share"]) if r["verdict"] == 1 else r["leader_share"]
        (pd_pos if r["role"] == "W" else pd_neg).append(v)
    res["S1_pred_disagree"] = {"auroc": stats.auroc(pd_pos, pd_neg), "ci95": stats.boot_auroc(pd_pos, pd_neg),
                               "n_pos": len(pd_pos), "n_neg": len(pd_neg)}
    # S2
    res["S2"] = s2(rows, lambda r: r["role"] == "W" and r["correct"] == 0, lambda r: r["role"] == "R" and r["correct"] == 1)
    res["S2_run"] = s2(rows, lambda r: r["unanimous"] and r["correct"] == 0, lambda r: r["unanimous"] and r["correct"] == 1)
    spa = [r for r in acc if r.get("sp_label") is not None]
    res["S2_all"] = {"n": len(spa), "verdict_correct": sum(r["correct"] for r in spa),
                     "sp_correct": sum(1 for r in spa if r["sp_label"] == r["gold"]),
                     "sp_flips": sum(1 for r in spa if r["sp_label"] != r["verdict"]),
                     "flips_on_unanimous": sum(1 for r in spa if r["unanimous"] and r["sp_label"] != r["verdict"]),
                     "wrong_non_unanimous": sum(1 for r in spa if not r["unanimous"] and r["correct"] == 0)}
    res["S2_null"] = sp_null(rows, seat_rows)
    # offline Brier / calibration (what score() must reproduce) and the constant-confidence baseline
    sr = core.score_rows(core.parse_score_text(text))
    res["S3_offline"] = sr
    lead = [(g, l, c) for r_, _, g, l, c, _ in core.parse_score_text(text) if r_ == "L"]
    acc_pct = round(100 * sum(1 for g, l, c in lead if g == l) / len(lead)) if lead else None
    if acc_pct is not None:
        cst = sum((((acc_pct if l == 1 else 100 - acc_pct) * 10_000) - g * core.S) ** 2 for g, l, c in lead)
        res["const_baseline"] = {"c_star_pct": acc_pct, "brier_num": cst, "brier_ppm": cst // (len(lead) * core.S),
                                 "leader_brier_ppm": sr["leader"]["brier_ppm"],
                                 "brier_skill": 1 - sr["leader"]["brier_num"] / cst if cst else None,
                                 "auroc": 0.5}
    # exploratory: seat-level confidence vs seat correctness (all seats)
    sp_, sn_ = [], []
    for s in seat_rows:
        if s["label"] in LAB and s["conf"] is not None:
            (sp_ if LAB[s["label"]] != s["gold"] else sn_).append(100 - s["conf"])
    res["X_seat_auroc"] = {"auroc": stats.auroc(sp_, sn_), "ci95": stats.boot_auroc(sp_, sn_), "n_wrong": len(sp_),
                           "n_right": len(sn_), "note": "seats are clustered within items; CI ignores clustering"}
    res["X_conf_hist"] = {"leader": {str(b): sum(1 for r in acc if r.get("leader_conf") == b) for b in core.CONF_SET},
                          "leader_wrong": {str(b): sum(1 for r in acc if r.get("leader_conf") == b and r["correct"] == 0)
                                           for b in core.CONF_SET}}
    with open(RESULTS, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: r[k] for k in ("accepted", "accepted_wrong", "W_run", "R_run", "by_role", "score_text_lines")}, indent=1))
    print("S1", r["S1"]["auroc"], "S2", r["S2"]["fix"], r["S2"]["n_w"], r["S2"]["break"], r["S2"]["n_r"])
