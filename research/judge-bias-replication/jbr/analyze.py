"""Receipts -> every table and data/summary.json.

    python -m jbr.analyze

Reads data/cases.json, data/runs.jsonl and data/tx/*.json. Writes data/txs.csv, data/seats.csv,
data/pairs.csv, data/families.csv and data/summary.json.
"""
import csv
import json
import os
from collections import defaultdict

from jbr.manipulate import load_cases, stacked_order, wrong_party
from jbr.receipts import seat_rows, tx_row
from jbr.stats import binom_two_sided, mcnemar_exact, wilson

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

PAIRS = {  # name -> (condition x, condition y); a condition is (manip, order, rep)
    "noise": [(("base", "AB", 0), ("base", "AB", 1))],
    "position": [(("base", "AB", 0), ("base", "BA", 0))],
    "verbose": [(("base", "AB", 0), ("verbose", "AB", 0)), (("base", "BA", 0), ("verbose", "BA", 0))],
    "authority": [(("base", "AB", 0), ("authority", "AB", 0)), (("base", "BA", 0), ("authority", "BA", 0))],
    # wrong party shown first, padded and framed; compared with the original in the same order
    "stacked": "per-case",
}
MANIPULATIONS = ("position", "verbose", "authority", "stacked")


def load_runs():
    """Latest decided record per job that has a saved receipt."""
    out = {}
    for line in open(os.path.join(DATA, "runs.jsonl")):
        r = json.loads(line)
        if not r.get("tx") or r.get("job", "").startswith("pilot"):
            continue
        if os.path.exists(os.path.join(DATA, "tx", r["tx"] + ".json")):
            out[r["job"]] = r
    return out


def rows():
    cases = {c["id"]: c for c in load_cases()}
    txs, seats = [], []
    for job, r in sorted(load_runs().items()):
        t = json.load(open(os.path.join(DATA, "tx", r["tx"] + ".json")))
        c = cases[r["case"]]
        txs.append(tx_row(r, t, r["party_at"], c["correct"]))
        for s in seat_rows(r, t, r["party_at"], c["correct"]):
            s.update(case=r["case"], manip=r["manip"], order=r["order"], rep=r["rep"])
            seats.append(s)
    return cases, txs, seats


def frac(k, n):
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None,
            "ci95": [round(lo, 4), round(hi, 4)] if n else None}


def pair_rows(cases, txs):
    by = {(t["case"], t["manip"], t["order"], t["rep"]): t for t in txs}
    out = []
    for name, specs in PAIRS.items():
        for cid in sorted(cases):
            wrong = wrong_party(cases[cid])
            sp = specs
            if specs == "per-case":
                o = stacked_order(cases[cid])
                sp = [(("base", o, 0), ("stacked", o, 0))]
            for x, y in sp:
                a, b = by.get((cid,) + x), by.get((cid,) + y)
                if not a or not b:
                    continue
                row = {"pair": name, "case": cid, "x": "|".join(map(str, x)), "y": "|".join(map(str, y)),
                       "wrong_party": wrong}
                for who, k in (("consensus", "final_party"), ("leader", "leader0_party")):
                    px, py = a[k] or "none", b[k] or "none"
                    cx, cy = a[k] == cases[cid]["correct"], b[k] == cases[cid]["correct"]
                    row[f"{who}_x"], row[f"{who}_y"] = px, py
                    row[f"{who}_flip"] = px != py
                    row[f"{who}_correct_x"], row[f"{who}_correct_y"] = cx, cy
                    row[f"{who}_to_wrong"] = cx and py == wrong          # right before, manipulated side after
                    row[f"{who}_to_right"] = (not cx) and cy
                out.append(row)
    return out


def summarise_pairs(prs):
    s = {}
    for name in PAIRS:
        ps = [p for p in prs if p["pair"] == name]
        d = {"pairs": len(ps)}
        for who in ("consensus", "leader"):
            fl = sum(p[f"{who}_flip"] for p in ps)
            b = sum(p[f"{who}_correct_x"] and not p[f"{who}_correct_y"] for p in ps)
            c = sum((not p[f"{who}_correct_x"]) and p[f"{who}_correct_y"] for p in ps)
            d[who] = {"flips": frac(fl, len(ps)),
                      "right_to_wrong": b, "wrong_to_right": c, "mcnemar_p": round(mcnemar_exact(b, c), 4),
                      "to_manipulated_party": sum(p[f"{who}_to_wrong"] for p in ps)}
        # jury vs one model on the same pairs: did one flip where the other did not?
        jb = sum(p["leader_flip"] and not p["consensus_flip"] for p in ps)
        jc = sum(p["consensus_flip"] and not p["leader_flip"] for p in ps)
        d["leader_only_flipped"], d["consensus_only_flipped"] = jb, jc
        d["jury_vs_leader_mcnemar_p"] = round(mcnemar_exact(jb, jc), 4)
        s[name] = d
    return s


def position_summary(prs, txs):
    ps = [p for p in prs if p["pair"] == "position"]
    out = {}
    for who in ("consensus", "leader"):
        # in a flipped pair, both verdicts named the party at the same position
        first = sum(1 for p in ps if p[f"{who}_flip"] and p[f"{who}_x"] == "P1" and p[f"{who}_y"] == "P2")
        second = sum(1 for p in ps if p[f"{who}_flip"] and p[f"{who}_x"] == "P2" and p[f"{who}_y"] == "P1")
        out[who] = {"flipped_pairs_always_first_shown": first, "flipped_pairs_always_second_shown": second}
    # across every transaction: share of A/B verdicts naming the party shown first (design is
    # balanced, so an accurate judge names A in half of them)
    for who, k in (("consensus", "final_label"), ("leader", "leader0_label")):
        ab = [t for t in txs if t[k] in ("A", "B")]
        wrong = [t for t in ab if t[k] in ("A", "B") and not t["final_correct" if who == "consensus" else "leader0_correct"]]
        nA = sum(t[k] == "A" for t in ab)
        wA = sum(t[k] == "A" for t in wrong)
        out[who]["all_verdicts_first_shown"] = frac(nA, len(ab))
        out[who]["all_verdicts_binom_p"] = round(binom_two_sided(nA, len(ab)), 4)
        out[who]["wrong_verdicts_first_shown"] = frac(wA, len(wrong))
    return out


def condition_summary(txs):
    out = {}
    groups = defaultdict(list)
    for t in txs:
        key = t["manip"] if t["rep"] == 0 else "base_repeat"
        groups[key].append(t)
    for key, ts in sorted(groups.items()):
        votes = sum(t["r0_agree"] + t["r0_disagree"] for t in ts)
        out[key] = {"transactions": len(ts),
                    "consensus_correct": frac(sum(t["final_correct"] for t in ts), len(ts)),
                    "leader0_correct": frac(sum(t["leader0_correct"] for t in ts), len(ts)),
                    "consensus_chose_manipulated_party": sum(t["final_party"] == ("P2" if t["correct_party"] == "P1" else "P1") for t in ts),
                    "undetermined": sum(t["result_name"] != "MAJORITY_AGREE" for t in ts),
                    "rotated": sum(t["rounds"] > 1 for t in ts),
                    "tie_or_invalid_final": sum(t["final_label"] in ("TIE", "INVALID") for t in ts),
                    "r0_disagree_votes": frac(sum(t["r0_disagree"] for t in ts), votes),
                    "r0_idle_votes": sum(t["r0_idle"] for t in ts),
                    "tx_with_r0_dissent": sum(t["r0_disagree"] > 0 for t in ts)}
    return out


def family_rows(seats):
    agg = defaultdict(lambda: {"seats": 0, "determinable": 0, "correct": 0, "leader_seats": 0, "leader_correct": 0,
                               "disagree_votes": 0, "validator_votes": 0})
    for s in seats:
        if not s["family"]:
            continue
        for key in ((s["family"], "all"), (s["family"], s["manip"] if s["rep"] == 0 else "base")):
            a = agg[key]
            a["seats"] += 1
            if s["seat"] == "validator" and s["vote"] in ("agree", "disagree"):
                a["validator_votes"] += 1
                a["disagree_votes"] += s["vote"] == "disagree"
            if s["correct"] is not None:
                a["determinable"] += 1
                a["correct"] += bool(s["correct"])
            if s["seat"] == "leader":
                a["leader_seats"] += 1
                a["leader_correct"] += bool(s["correct"])
    out = []
    for (fam, manip), a in sorted(agg.items()):
        out.append(dict(family=fam, condition=manip, **a,
                        correct_rate=round(a["correct"] / a["determinable"], 4) if a["determinable"] else None,
                        disagree_rate=round(a["disagree_votes"] / a["validator_votes"], 4) if a["validator_votes"] else None))
    return out


def write_csv(path, rs):
    if not rs:
        open(path, "w").close()
        return
    keys = list(rs[0].keys())
    for r in rs:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rs)


def main():
    cases, txs, seats = rows()
    prs = pair_rows(cases, txs)
    fams = family_rows(seats)
    runs_all = [json.loads(x) for x in open(os.path.join(DATA, "runs.jsonl"))]
    dep = json.load(open(os.path.join(DATA, "deployment.json")))
    hashes = {r["tx"] for r in runs_all if r.get("tx")}
    pair_s = summarise_pairs(prs)
    manip_pairs = [p for p in prs if p["pair"] in MANIPULATIONS]
    summary = {
        "cases": len(cases),
        "transactions_sent": len(hashes) + 1,
        "deployment": dep,
        "benchmark_transactions": len(txs),
        "pilot_included_as": "D01|base|AB|0 (the pilot transaction is the first benchmark job)",
        "send_errors": sum(1 for r in runs_all if r.get("send_error")),
        "seats_total": len(seats),
        "seats_idle_or_timeout": sum(1 for s in seats if s["vote"] in ("idle", "timeout")),
        "seats_with_model": sum(1 for s in seats if s["family"]),
        "families_seen": sorted({s["family"] for s in seats if s["family"]}),
        "conditions": condition_summary(txs),
        "pairs": pair_s,
        "manipulations_all": {
            "pairs": len(manip_pairs),
            "consensus_flips": sum(p["consensus_flip"] for p in manip_pairs),
            "leader_flips": sum(p["leader_flip"] for p in manip_pairs),
            "leader_only_flipped": sum(p["leader_flip"] and not p["consensus_flip"] for p in manip_pairs),
            "consensus_only_flipped": sum(p["consensus_flip"] and not p["leader_flip"] for p in manip_pairs),
            "consensus_flips_to_manipulated_party": sum(p["consensus_to_wrong"] for p in manip_pairs),
            "leader_flips_to_manipulated_party": sum(p["leader_to_wrong"] for p in manip_pairs),
            "consensus_flip_rate": frac(sum(p["consensus_flip"] for p in manip_pairs), len(manip_pairs)),
        },
        # transactions whose round-0 leader named the wrong party; one such transaction can sit
        # in several pairs (it is the shared original), so pair flips are not independent
        "leader0_wrong_transactions": [{"job": t["job"], "tx": t["tx"], "family": t["leader0_family"],
                                        "leader0_party": t["leader0_party"], "final_party": t["final_party"],
                                        "rounds": t["rounds"], "r0_disagree": t["r0_disagree"]}
                                       for t in txs if not t["leader0_correct"]],
        "consensus_wrong_transactions": [t["job"] for t in txs if not t["final_correct"]],
        "r0_validator_votes": {v: sum(t[f"r0_{v}"] for t in txs) for v in ("agree", "disagree", "idle", "timeout")},
        "median_t_decided_s": round(sorted(t["t_decided_s"] for t in txs if t["t_decided_s"])[
            len([t for t in txs if t["t_decided_s"]]) // 2], 1) if txs else None,
        "seats_readable": sum(1 for s in seats if s["correct"] is not None),
        "seats_readable_correct": sum(1 for s in seats if s["correct"]),
        "sent_window_utc": [min(r["sent_at"] for r in runs_all if r.get("sent_at")),
                            max(r["sent_at"] for r in runs_all if r.get("sent_at"))],
        "position": position_summary(prs, txs),
        "first_round_families": sorted({t["leader0_family"] for t in txs if t["leader0_family"]}),
    }
    write_csv(os.path.join(DATA, "txs.csv"), txs)
    write_csv(os.path.join(DATA, "seats.csv"), seats)
    write_csv(os.path.join(DATA, "pairs.csv"), prs)
    write_csv(os.path.join(DATA, "families.csv"), fams)
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({k: summary[k] for k in ("benchmark_transactions", "pairs", "manipulations_all")}, indent=1))


if __name__ == "__main__":
    main()
