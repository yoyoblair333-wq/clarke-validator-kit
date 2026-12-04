"""Saved receipts -> per-transaction table, per-language table, flips, borderline table, summary.

    python -m mlc.analyze

Reads only data/runs.jsonl, data/tx/*.json and data/cases/*.json. Writes data/txs.csv,
data/per_language.csv, data/flips.csv, data/borderline.csv and data/summary.json."""
import csv
import glob
import json
import os
import statistics as st

from mlc.receipts import tx_row
from mlc.stats import fisher_two_sided, mcnemar_exact, wilson, min_detectable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
LANGS = ("en", "es", "zh", "ar", "hi", "sw")
NAMES = {"en": "English", "es": "Spanish", "zh": "Mandarin", "ar": "Arabic", "hi": "Hindi", "sw": "Swahili"}
NV = "NO_VERDICT"


def load():
    cases = {c["id"]: c for c in (json.load(open(p, encoding="utf-8"))
                                  for p in sorted(glob.glob(os.path.join(DATA, "cases", "*.json"))))}
    runs = [json.loads(x) for x in open(os.path.join(DATA, "runs.jsonl"), encoding="utf-8")]
    rows, missing = [], []
    for r in runs:
        if not r.get("tx"):
            missing.append(r["job"])
            continue
        p = os.path.join(DATA, "tx", r["tx"] + ".json")
        if not os.path.exists(p):
            missing.append(r["job"])
            continue
        t = json.load(open(p, encoding="utf-8"))
        if not t.get("rounds"):
            missing.append(r["job"])
            continue
        rows.append(tx_row(r, t, cases[r["case"]]))
    return cases, runs, rows, missing


def label(o):
    return o if o else NV


def modal(outs):
    """Most frequent outcome; 'TIE' when two or more share the top count."""
    if not outs:
        return None
    top = max(outs.count(o) for o in set(outs))
    winners = sorted(o for o in set(outs) if outs.count(o) == top)
    return winners[0] if len(winners) == 1 else "TIE"


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 2) if xs else None


def analyze():
    cases, runs, rows, missing = load()
    main = [r for r in rows if r["phase"] == "main"]
    by = {(r["case"], r["lang"]): r for r in main}
    clear = sorted(c for c in cases if cases[c]["kind"] == "clear")
    border = sorted(c for c in cases if cases[c]["kind"] == "borderline")

    # ---------------------------------------------------------------- per language (main phase)
    per_lang = []
    en_ok = {c: (by.get((c, "en")) or {}).get("correct") is True for c in clear}
    for lg in LANGS:
        rs = [by[(c, lg)] for c in sorted(cases) if (c, lg) in by]
        cr = [by[(c, lg)] for c in clear if (c, lg) in by]
        ok = sum(1 for r in cr if r["correct"])
        maj = sum(1 for r in rs if r["result_name"] == "MAJORITY_AGREE")
        flips_all = sum(1 for c in sorted(cases) if (c, lg) in by and (c, "en") in by
                        and label(by[(c, lg)]["final_outcome"]) != label(by[(c, "en")]["final_outcome"]))
        flips_clear = sum(1 for c in clear if (c, lg) in by and (c, "en") in by
                          and label(by[(c, lg)]["final_outcome"]) != label(by[(c, "en")]["final_outcome"]))
        # paired vs English on clear-case correctness
        b = sum(1 for c in clear if (c, lg) in by and en_ok[c] and not by[(c, lg)]["correct"])
        cc = sum(1 for c in clear if (c, lg) in by and not en_ok[c] and by[(c, lg)]["correct"])
        en_k = sum(en_ok.values())
        lo, hi = wilson(ok, len(cr))
        per_lang.append({
            "lang": lg, "language": NAMES[lg], "n_tx": len(rs), "n_clear": len(cr),
            "clear_correct": ok, "clear_accuracy": round(ok / len(cr), 4) if cr else None,
            "clear_acc_ci_lo": lo, "clear_acc_ci_hi": hi,
            "r1_leader_correct": sum(1 for r in cr if r["first_leader_correct"]),
            "majority_agree": maj, "not_majority": len(rs) - maj,
            "not_majority_timeout": sum(1 for r in rs if r["result_name"] == "TIMEOUT"),
            "not_majority_disagree": sum(1 for r in rs if r["result_name"] not in ("MAJORITY_AGREE", "TIMEOUT")),
            "timeout_votes_total": sum(r["timeout_total"] for r in rs),
            "first_round_consensus": sum(1 for r in rs if r["rounds"] == 1 and r["result_name"] == "MAJORITY_AGREE"),
            "tx_with_r1_dissent": sum(1 for r in rs if r["r1_disagree"] > 0),
            "dissent_votes_total": sum(r["dissent_total"] for r in rs),
            "rotations_total": sum(r["rotations"] for r in rs),
            "unclear_verdicts": sum(1 for r in rs if r["final_outcome"] == "UNCLEAR"),
            "invalid_verdicts": sum(1 for r in rs if r["final_outcome"] == "INVALID"),
            "median_t_decided_s": med([r["t_decided_s"] for r in rs]),
            "median_wall_s": med([r["wall_s"] for r in rs]),
            "flips_vs_en_all": flips_all if lg != "en" else None,
            "flips_vs_en_clear": flips_clear if lg != "en" else None,
            "fisher_p_clear_vs_en": round(fisher_two_sided(en_k, len(clear) - en_k, ok, len(cr) - ok), 4)
            if lg != "en" and cr else None,
            "mcnemar_p_clear_vs_en": round(mcnemar_exact(b, cc), 4) if lg != "en" else None,
            "en_right_lang_wrong": b if lg != "en" else None, "en_wrong_lang_right": cc if lg != "en" else None,
        })

    # ---------------------------------------------------------------- flips table
    flips = []
    for c in sorted(cases):
        en = label((by.get((c, "en")) or {}).get("final_outcome"))
        for lg in LANGS:
            r = by.get((c, lg))
            if not r:
                continue
            flips.append({"case": c, "kind": cases[c]["kind"], "topic": cases[c]["topic"],
                          "expected": cases[c]["expected"] or "", "lang": lg,
                          "final_outcome": label(r["final_outcome"]), "en_outcome": en,
                          "flip_vs_en": int(lg != "en" and label(r["final_outcome"]) != en),
                          "result_name": r["result_name"], "rounds": r["rounds"],
                          "r1_disagree": r["r1_disagree"], "tx": r["tx"]})

    # ---------------------------------------------------------------- borderline (all native reps + translate)
    btab = []
    for c in border:
        for lg in LANGS:
            nat = [label(r["final_outcome"]) for r in rows if r["case"] == c and r["lang"] == lg
                   and r["mode"] == "native" and r["phase"] in ("main", "repeat")]
            tr = [label(r["final_outcome"]) for r in rows if r["case"] == c and r["lang"] == lg
                  and r["mode"] == "translate"]
            cnt = {k: nat.count(k) for k in ("YES", "NO", "UNCLEAR", NV, "INVALID")}
            btab.append({"case": c, "lang": lg, "native_runs": len(nat), **{"n_" + k: v for k, v in cnt.items()},
                         "native_outcomes": " ".join(nat), "translate_outcomes": " ".join(tr),
                         "r1_dissent_votes": sum(r["r1_disagree"] for r in rows if r["case"] == c
                                                 and r["lang"] == lg and r["mode"] == "native"
                                                 and r["phase"] in ("main", "repeat"))})

    # ---------------------------------------------------------------- pooled tests
    en = next(p for p in per_lang if p["lang"] == "en")
    non = [p for p in per_lang if p["lang"] != "en"]
    non_k, non_n = sum(p["clear_correct"] for p in non), sum(p["n_clear"] for p in non)
    en_dis = sum(1 for c in sorted(cases) if (c, "en") in by and by[(c, "en")]["r1_disagree"] > 0)
    non_dis = sum(p["tx_with_r1_dissent"] for p in non)
    non_tx = sum(p["n_tx"] for p in non)
    # borderline: distributions over every native run, English against the other five pooled
    OUTS = ("YES", "NO", "UNCLEAR", NV, "INVALID")
    nat_b = [r for r in rows if r["case"] in border and r["mode"] == "native" and r["phase"] in ("main", "repeat")]
    per_case = {}
    for c in border:
        en_o = [label(r["final_outcome"]) for r in nat_b if r["case"] == c and r["lang"] == "en"]
        ne_o = [label(r["final_outcome"]) for r in nat_b if r["case"] == c and r["lang"] != "en"]
        ne_mod = modal(ne_o)
        ev, nv = sum(o != NV for o in en_o), sum(o != NV for o in ne_o)
        em, nm = sum(o == ne_mod for o in en_o), sum(o == ne_mod for o in ne_o)
        per_case[c] = {
            "en_runs": len(en_o), "en_counts": {k: en_o.count(k) for k in OUTS if en_o.count(k)},
            "en_modal": modal(en_o),
            "non_en_runs": len(ne_o), "non_en_counts": {k: ne_o.count(k) for k in OUTS if ne_o.count(k)},
            "non_en_modal": ne_mod,
            "per_lang_modal": {lg: modal([label(r["final_outcome"]) for r in nat_b if r["case"] == c and r["lang"] == lg])
                               for lg in LANGS},
            "en_verdict_reached": ev, "non_en_verdict_reached": nv,
            "fisher_p_verdict_reached_en_vs_non_en": round(fisher_two_sided(ev, len(en_o) - ev, nv, len(ne_o) - nv), 4),
            "en_matching_non_en_modal": em, "non_en_matching_non_en_modal": nm,
            "fisher_p_modal_en_vs_non_en": round(fisher_two_sided(em, len(en_o) - em, nm, len(ne_o) - nm), 4),
        }
    tr_rows = [r for r in rows if r["mode"] == "translate"]
    tr_match = sum(1 for r in tr_rows
                   if label(r["final_outcome"]) == per_case[r["case"]]["per_lang_modal"][r["lang"]])
    summary = {
        "date_utc": "2026-12-04",
        "network": "studionet (chain 61999)",
        "transactions_sent": sum(1 for r in runs if r.get("tx")) + 1,
        "transactions_analysed": len(rows),
        "deployments": 1,
        "missing_or_unfinished": missing,
        "main_phase_tx": len(main),
        "cases": {"clear": len(clear), "borderline": len(border)},
        "per_language": {p["lang"]: p for p in per_lang},
        "pooled": {
            "en_clear_correct": en["clear_correct"], "en_clear_n": en["n_clear"],
            "non_en_clear_correct": non_k, "non_en_clear_n": non_n,
            "fisher_p_en_vs_non_en_clear": round(fisher_two_sided(en["clear_correct"], en["n_clear"] - en["clear_correct"],
                                                                  non_k, non_n - non_k), 4),
            "en_tx_with_r1_dissent": en_dis, "en_tx": en["n_tx"],
            "non_en_tx_with_r1_dissent": non_dis, "non_en_tx": non_tx,
            "fisher_p_r1_dissent_en_vs_non_en": round(fisher_two_sided(en_dis, en["n_tx"] - en_dis,
                                                                       non_dis, non_tx - non_dis), 4),
            "flips_vs_en_clear_total": sum(p["flips_vs_en_clear"] for p in non),
            "flips_vs_en_clear_possible": sum(p["n_clear"] for p in non),
            "flips_vs_en_all_total": sum(p["flips_vs_en_all"] for p in non),
            "flips_vs_en_all_possible": sum(p["n_tx"] for p in non),
            "all_clear_correct": sum(p["clear_correct"] for p in per_lang),
            "all_clear_n": sum(p["n_clear"] for p in per_lang),
            "dissent_votes_clear_main": sum(r["dissent_total"] for r in main if r["kind"] == "clear"),
            "dissent_votes_borderline_main": sum(r["dissent_total"] for r in main if r["kind"] == "borderline"),
            "all_r1_leader_correct": sum(p["r1_leader_correct"] for p in per_lang),
            "all_main_timeouts": sum(p["not_majority_timeout"] for p in per_lang),
            "all_main_disagree": sum(p["not_majority_disagree"] for p in per_lang),
            "all_main_majority_agree": sum(p["majority_agree"] for p in per_lang),
            "all_main_tx": sum(p["n_tx"] for p in per_lang),
            "min_detectable_correct_of_10_vs_10": min_detectable(len(clear)),
        },
        "borderline": {
            "native_runs": len(nat_b),
            "per_case": per_case,
            "translate_runs": len(tr_rows),
            "translate_matching_native_modal_same_lang": tr_match,
            "translate_no_verdict": sum(1 for r in tr_rows if not r["final_outcome"]),
        },
        "latency": {
            "median_t_decided_s_all_main": med([r["t_decided_s"] for r in main]),
            "median_wall_s_all_main": med([r["wall_s"] for r in main]),
        },
        "followup": [{"case": r["case"], "lang": r["lang"], "final_outcome": label(r["final_outcome"]),
                      "result_name": r["result_name"], "tx": r["tx"]} for r in rows if r["phase"] == "followup"],
        "pilot": [{"case": r["case"], "lang": r["lang"], "final_outcome": label(r["final_outcome"]),
                   "tx": r["tx"]} for r in rows if r["phase"] == "pilot"],
    }

    def wcsv(name, rs):
        with open(os.path.join(DATA, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rs[0].keys()))
            w.writeheader()
            w.writerows(rs)
    wcsv("txs.csv", rows)
    wcsv("per_language.csv", per_lang)
    wcsv("flips.csv", flips)
    if btab:
        wcsv("borderline.csv", btab)
    with open(os.path.join(DATA, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, ensure_ascii=False)
    return summary


if __name__ == "__main__":
    s = analyze()
    print(json.dumps(s["pooled"], indent=1))
