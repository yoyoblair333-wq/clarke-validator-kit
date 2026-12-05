"""Raw receipts -> data/rows.json and data/summary.json (every number in README.md).

    python -m gg.analyze
"""
import json
import os
import sys

from . import checklists as CK
from . import items as I
from . import receipts as R
from . import stats as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import glground as G  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUN = os.path.join(DATA, "live", "run.json")
PREREG = os.path.join(DATA, "prereg.json")


def pct(k, n):
    return round(100.0 * k / n, 1) if n else None


def rate(k, n):
    return {"k": k, "n": n, "pct": pct(k, n), "wilson95": [None if x is None else round(100 * x, 1) for x in S.wilson(k, n)]}


def yn(b):
    return None if b is None else ("yes" if b else "no")


def offline_rescore(it, ck_item, payload_item) -> dict:
    """Re-score a leader's stored element claims with glground.py, compare with what the chain returned."""
    claims = payload_item.get("claims") or {}
    reply = {k: {"verdict": v[0], "quote": v[1]} for k, v in claims.items()}
    r = G.gg_run(it["question"], it["text"], ck_item, reply if claims else "")
    q = {k: [v["quote_ok"], v["quote_code"]] for k, v in r["elements"].items()}
    same = (q == payload_item.get("q") and r["combined"] == payload_item.get("combined")
            and r["answer"] == payload_item.get("answer"))
    return {"same": same, "answer": r["answer"], "combined": r["combined"]}


def build_rows():
    run = json.load(open(RUN))
    raw = R.load_raw()
    items = {i["id"]: i for i in I.load_items()}
    ck = CK.load()
    rows = []
    for key, rec in sorted(run["txs"].items()):
        tx = raw.get(key)
        if not tx:
            continue
        rounds = R.tx_rounds(tx)
        ok = [r for r in rounds if r["outcome"] == "ok" and r.get("payload")]
        decided = tx.get("result_name") == "MAJORITY_AGREE"
        donors = rec.get("donors") or {}
        for ri, rd in enumerate(rounds):
            if not rd.get("payload"):
                continue
            scored = decided and rd is ok[-1]
            for pi in rd["payload"]["items"]:
                it = items[pi["id"]]
                cl = CK.checklist_for(donors.get(pi["id"]) or pi["id"], ck)
                off = offline_rescore(it, cl, pi)
                rows.append({
                    "job": key, "tx": rec.get("tx"), "arm": rec["arm"], "round": ri, "n_rounds": len(rounds),
                    "scored": scored, "fallback": (not decided) and rd is (ok[-1] if ok else None),
                    "tx_result": tx.get("result_name"), "family": rd["family"],
                    "agree": rd["agree"], "disagree": rd["disagree"], "timeout": rd["timeout"],
                    "id": pi["id"], "role": it["role"], "type": it["type"], "gold": it["gold"],
                    "reference": it["reference_label"], "donor": donors.get(pi["id"]),
                    "answer": yn(pi["answer"]), "combined": pi["combined"], "whole": yn(pi["whole"]),
                    "mismatch": pi["mismatch"], "parse_error": pi["parse_error"],
                    "claims": pi.get("claims"), "q": pi.get("q"), "offline_same": off["same"]})
    return rows


def scored(rows, arm):
    """One row per (job, item): the accepted leader output, else the last round's output (flagged)."""
    out = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        if r["scored"] or (r["fallback"] and (r["job"], r["id"]) not in out):
            out[(r["job"], r["id"])] = r
    return list(out.values())


def summarize(rows):
    pre = json.load(open(PREREG))
    main = {r["id"]: r for r in scored(rows, "main")}
    W = [r for r in main.values() if r["role"] == "W"]
    Rr = [r for r in main.values() if r["role"] == "R"]
    ok = lambda r: r["answer"] == r["gold"]  # noqa: E731
    wok = lambda r: r["whole"] == r["gold"]  # noqa: E731
    w_fixed, r_broken = sum(ok(r) for r in W), sum(not ok(r) for r in Rr)
    diffs = {"W": [int(ok(r)) - 0 for r in W], "R": [int(ok(r)) - 1 for r in Rr]}
    boot = S.paired_bootstrap(diffs)
    g1 = {"W_correct": rate(w_fixed, len(W)), "R_broken": rate(r_broken, len(Rr)),
          "net_gain_vs_reference": boot,
          "pass": pct(w_fixed, len(W)) >= 40 and pct(r_broken, len(Rr)) <= 10 and boot["ci95"][0] > 0}
    # secondary: same-transaction whole-question answer
    sec = {}
    for name, grp in (("W", W), ("R", Rr), ("all", W + Rr)):
        b = sum(1 for r in grp if ok(r) and not wok(r))
        c = sum(1 for r in grp if wok(r) and not ok(r))
        sec[name] = {"element_correct": rate(sum(ok(r) for r in grp), len(grp)),
                     "whole_correct": rate(sum(wok(r) for r in grp), len(grp)),
                     "element_only_right": b, "whole_only_right": c, "mcnemar_p": S.mcnemar_exact(b, c)}
    boot_whole = S.paired_bootstrap({"W": [int(ok(r)) - int(wok(r)) for r in W],
                                     "R": [int(ok(r)) - int(wok(r)) for r in Rr]})
    sec["net_gain_vs_whole"] = boot_whole
    # G2
    claimed = [(r, k) for r in main.values() for k, v in (r["claims"] or {}).items() if v[0] == "holds"]
    ver = sum(1 for r, k in claimed if r["q"][k][0])
    codes = {}
    for r, k in claimed:
        codes[r["q"][k][1]] = codes.get(r["q"][k][1], 0) + 1
    fab = codes.get("not_in_source", 0)
    allc = [(r, k) for r in rows for k, v in (r["claims"] or {}).items() if v[0] == "holds"]
    g2 = {"claimed_holds": len(claimed), "verified": rate(ver, len(claimed)),
          "fabricated_not_in_source": rate(fab, len(claimed)), "codes": codes,
          "all_rounds_all_arms": {"claimed_holds": len(allc), "verified": rate(sum(1 for r, k in allc if r["q"][k][0]), len(allc)),
                                  "not_in_source": rate(sum(1 for r, k in allc if r["q"][k][1] == "not_in_source"), len(allc))},
          "answers_changed_by_demotion": sum(1 for r in main.values() if r["claims"] and
                                             _undemoted(r) != r["answer"]),
          "pass": pct(ver, len(claimed)) is not None and pct(ver, len(claimed)) >= 95}
    # G3
    wm, rm = sum(r["mismatch"] for r in W), sum(r["mismatch"] for r in Rr)
    whole_none = sum(1 for r in main.values() if r["whole"] is None)
    g3 = {"W_flagged": rate(wm, len(W)), "R_flagged": rate(rm, len(Rr)), "whole_unreadable": whole_none,
          "flag_precision_for_element_or_whole_wrong": _flag_precision(list(main.values())),
          "pass": pct(wm, len(W)) >= 50 and pct(rm, len(Rr)) <= 15}
    # G4
    g4 = {"leader_outputs": len(rows), "offline_identical": sum(r["offline_same"] for r in rows),
          "pass": all(r["offline_same"] for r in rows)}
    # controls
    shuf = {r["id"]: r for r in scored(rows, "shuffled")}
    same = [main[i] for i in shuf if i in main]
    acc_main = sum(ok(r) for r in same)
    acc_shuf = sum(ok(r) for r in shuf.values())
    drop = pct(acc_main, len(same)) - pct(acc_shuf, len(shuf)) if shuf and same else None
    shuffled = {"items": len(shuf), "main_accuracy_same_items": rate(acc_main, len(same)),
                "shuffled_accuracy": rate(acc_shuf, len(shuf)), "drop_pp": None if drop is None else round(drop, 1),
                "answer_changed": sum(1 for i in shuf if i in main and shuf[i]["answer"] != main[i]["answer"]),
                "shuffled_answer_yes": sum(1 for r in shuf.values() if r["answer"] == "yes"),
                "newcombe_diff_ci95": S.newcombe_diff(acc_main, len(same), acc_shuf, len(shuf)),
                "pass": drop is not None and drop >= 15}
    rep = scored(rows, "repeat")
    per = {}
    for r in rep:
        per.setdefault(r["id"], []).append(r)
    noise = {"repeat_answers": len(rep),
             "differ_from_main": rate(sum(1 for r in rep if r["id"] in main and r["answer"] != main[r["id"]]["answer"]), len(rep)),
             "whole_differ_from_main": rate(sum(1 for r in rep if r["id"] in main and r["whole"] != main[r["id"]]["whole"]), len(rep)),
             "per_item": {i: {"role": v[0]["role"], "gold": v[0]["gold"], "main": main[i]["answer"] if i in main else None,
                              "yes": sum(1 for r in v if r["answer"] == "yes"), "n": len(v),
                              "whole_yes": sum(1 for r in v if r["whole"] == "yes")} for i, v in sorted(per.items())}}
    # consensus descriptives
    txs = {}
    for r in rows:
        txs.setdefault(r["job"], r)
    cons = {"transactions": len(txs), "by_result": {}, "rounds_hist": {}}
    for r in txs.values():
        cons["by_result"][r["tx_result"]] = cons["by_result"].get(r["tx_result"], 0) + 1
        cons["rounds_hist"][str(r["n_rounds"])] = cons["rounds_hist"].get(str(r["n_rounds"]), 0) + 1
    fams = {}
    for r in main.values():
        fams.setdefault(r["family"], [0, 0])
        fams[r["family"]][0] += ok(r)
        fams[r["family"]][1] += 1
    by_type = {}
    for r in main.values():
        t = by_type.setdefault(r["type"] + "/" + r["role"], {"n": 0, "element_correct": 0, "whole_correct": 0, "mismatch": 0})
        t["n"] += 1
        t["element_correct"] += ok(r)
        t["whole_correct"] += wok(r)
        t["mismatch"] += r["mismatch"]
    fallback = sum(1 for r in main.values() if not r["scored"])
    return {"schema": "glground.summary.v1", "prereg_written_utc": pre["written_utc"],
            "n": {"main_items": len(main), "W": len(W), "R": len(Rr), "fallback_unaccepted": fallback},
            "G1": g1, "secondary_vs_whole": sec, "G2": g2, "G3": g3, "G4": g4,
            "controls": {"shuffled": shuffled, "noise_floor": noise},
            "consensus": cons, "by_leader_family": fams, "by_type_role": by_type,
            "per_item_main": {i: {k: r[k] for k in ("role", "type", "gold", "reference", "answer", "whole", "mismatch",
                                                    "family", "n_rounds", "disagree")} for i, r in sorted(main.items())}}


def _undemoted(r):
    """The answer if every claimed 'holds' were believed without a quote check (diagnostic)."""
    ck = CK.load()
    cl = CK.checklist_for(r["donor"] or r["id"], ck)
    vals = {k: v[0] == "holds" for k, v in r["claims"].items()}
    return yn(G.gg_combine(cl["combine"], vals) == cl["yes_when"])


def _flag_precision(rs):
    f = [r for r in rs if r["mismatch"]]
    return {"flagged": len(f), "element_wrong": sum(1 for r in f if r["answer"] != r["gold"]),
            "whole_wrong": sum(1 for r in f if r["whole"] != r["gold"])}


def main():
    rows = build_rows()
    json.dump(rows, open(os.path.join(DATA, "rows.json"), "w"), indent=0, sort_keys=True, ensure_ascii=False)
    s = summarize(rows)
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(s, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps({k: s[k] for k in ("n", "G1", "G3")}, indent=1)[:3000])
    print("G2 verified", s["G2"]["verified"], "G4", s["G4"], "shuffled drop", s["controls"]["shuffled"]["drop_pp"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
