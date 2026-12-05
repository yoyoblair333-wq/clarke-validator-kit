#!/usr/bin/env python3
"""Producer of data/summary.json: the calibration headline (data/calibration.json) and the live
demo (data/live_run.json + the raw transactions in data/tx/).

    python evaluate.py"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verdictbond as vb  # noqa: E402
from vbtools import cases as CS  # noqa: E402
from vbtools.receipts import signals as receipt_signals  # noqa: E402

DATA = os.path.join(HERE, "data")


def load(p):
    with open(os.path.join(DATA, p)) as f:
        return json.load(f)


def calibration_part(c):
    s, ci = c["test_scores"], c["test_ci95"]
    book = {b["tier"]: b for b in c["test_book"]}
    return {
        "n_verdicts": c["n_verdicts"], "n_questions": c["n_groups"], "n_pairs": c["n_pairs"],
        "by_corpus": c["by_corpus"], "overall_overturn_rate": c["overall_overturn_rate"],
        "train_verdicts": c["split"]["train_verdicts"], "test_verdicts": c["split"]["test_verdicts"],
        "train_questions": c["split"]["train_groups"], "test_questions": c["split"]["test_groups"],
        "train_base_rate": c["train_base_rate"],
        "test_overturn_rate": book["ALL"]["expected_claims_rate"],
        "brier_base": s["base"]["brier"], "brier_tier": s["tier"]["brier"], "brier_logistic": s["logistic"]["brier"],
        "bss_tier": s["tier"]["bss"], "bss_tier_ci95": ci["bss_tier"],
        "bss_logistic": s["logistic"]["bss"], "bss_logistic_ci95": ci["bss_logistic"],
        "auc_tier": s["tier"]["auc"], "auc_logistic": s["logistic"]["auc"],
        "ece_tier": s["tier"]["ece"], "ece_logistic": s["logistic"]["ece"],
        "calm_rate_train": c["tier_table"]["CALM"]["observed_train"],
        "calibration_curve_test": c["calibration_curve_test"],
        "test_loss_ratio_all": book["ALL"]["loss_ratio"], "test_premium_rate_all": book["ALL"]["premium_rate"],
        "test_book": c["test_book"], "tier_table_bps": c["tier_table_bps"],
        "test_without_top_question": c["test_without_top_question"],
        "signals_all": c["signals_all"],
        "signal_rate_ci95": c["signal_rate_ci95"], "placebo": c["placebo"],
        "judge_bias_control": {"verdicts": c["by_corpus"]["judge-bias-replication"]["verdicts"],
                               "observed_overturn_rate": next(x["observed"] for x in c["leave_one_corpus_out"]
                                                              if x["held_out"] == "judge-bias-replication")},
        "leave_one_corpus_out_bss_tier": {x["held_out"]: x["bss_tier"] for x in c["leave_one_corpus_out"]},
    }


def live_part(d):
    steps = {s["name"]: s for s in d["steps"]}
    val = lambda n: ((steps.get(n) or {}).get("decoded") or {}).get("value")
    err = lambda n: ((steps.get(n) or {}).get("decoded") or {}).get("text", "")
    txdir = os.path.join(DATA, "tx")
    cases = []
    for c in CS.load():
        cid = c["id"]
        op = steps.get("open:" + cid) or {}
        o, i, a, st = val("open:" + cid) or {}, val("issue:" + cid) or {}, val("appeal:" + cid) or {}, val("settle:" + cid) or {}
        rec = {"id": cid, "history": c["history"], "gold": c["gold"], "open_tx": op.get("tx"),
               "open_result": op.get("result"), "open_votes": op.get("votes"),
               "verdict": o.get("verdict"), "deadline": o.get("deadline"),
               "signals_stated": d["signals"].get(cid)}
        p = os.path.join(txdir, (op.get("tx") or "") + ".json")
        if op.get("tx") and os.path.exists(p):
            with open(p) as f:
                t = json.load(f)
            full = receipt_signals(t)
            rec["signals_receipt"] = {k: (max(1, full[k]) if k == "rounds" else full[k]) for k in vb.VB_SIGNALS}
            rec["created_at"] = t.get("created_at")
            rec["deadline_is_created_plus_window"] = (o.get("deadline") == vb.vb_epoch(t["created_at"]) + d["window"])
        # families is not a pricing input; at bond time the reader did not yet know studionet's
        # node_config.primary_model shape and stated 0 (see README). Matched separately.
        drop = lambda x: {k: v for k, v in (x or {}).items() if k != "families"}
        rec["signals_match"] = bool(rec["signals_stated"]) and drop(rec.get("signals_receipt")) == drop(rec["signals_stated"])
        rec["families_match"] = (rec.get("signals_receipt") or {}).get("families") == (rec["signals_stated"] or {}).get("families")
        if rec["signals_stated"]:
            q = vb.vb_quote(d["payout"], rec["signals_stated"])
            rec["tier_expected"], rec["premium_expected"] = q["tier"], q["premium"]
        rec.update(bond=i.get("bond"), tier=i.get("tier"), premium=i.get("premium"), premium_bps=i.get("premium_bps"),
                   insured_verdict=i.get("insured_verdict"),
                   underwritten=(steps.get("uw:" + cid) or {}).get("result") == "MAJORITY_AGREE" and bool(val("uw:" + cid)),
                   appeal_verdict=a.get("verdict"), overturned=a.get("overturned"),
                   settle_state=st.get("state"), to_buyer=st.get("to_buyer"), to_underwriter=st.get("to_underwriter"),
                   final_verdict=st.get("final_verdict"))
        cases.append(rec)

    probes = []
    for n, s in steps.items():
        if n.startswith("probe:"):
            dec = s.get("decoded") or {}
            ok = dec.get("status") == "user_error" and s.get("expect", "") in dec.get("text", "")
            probes.append({"probe": n[6:], "tx": s.get("tx"), "expect": s.get("expect"), "outcome": dec.get("status"),
                           "message": dec.get("text", "")[:160], "enforced": ok})
    states = collections.Counter(c["settle_state"] for c in cases if c["settle_state"])
    tiers = collections.Counter(c["tier"] for c in cases if c["tier"])
    prem = sum(c["premium"] or 0 for c in cases)
    paid_in = sum((c["premium"] or 0) + (d["payout"] if c["underwritten"] else 0) for c in cases if c["bond"])
    paid_out = sum((c["to_buyer"] or 0) + (c["to_underwriter"] or 0) for c in cases if c["settle_state"])
    by_hist = {}
    for h in ("HISTORY_UNSTABLE", "HISTORY_OFF_GOLD", "HISTORY_CALM"):
        sub = [c for c in cases if c["history"] == h and c["overturned"] is not None]
        by_hist[h] = {"cases": len(sub), "overturned": sum(1 for c in sub if c["overturned"])}
    by_tier = {}
    for t in vb.VB_TIERS:
        sub = [c for c in cases if c["tier"] == t and c["overturned"] is not None]
        if sub:
            by_tier[t] = {"cases": len(sub), "overturned": sum(1 for c in sub if c["overturned"]),
                          "premium_bps": sub[0]["premium_bps"]}
    # cross-check: the contract's own view reads (get_bond, balance_of) against what the transactions imply
    reads = {r["name"]: r["value"] for r in d.get("reads", [])}
    allow = vb.VB_ALLOWANCE
    buyer_tx = allow - prem + sum(c["to_buyer"] or 0 for c in cases)
    uw_tx = allow - d["payout"] * sum(1 for c in cases if c["underwritten"]) + sum(c["to_underwriter"] or 0 for c in cases)
    chain = {"buyer_balance_read": reads.get("balance:buyer"), "buyer_balance_from_tx": buyer_tx,
             "underwriter_balance_read": reads.get("balance:underwriter"), "underwriter_balance_from_tx": uw_tx,
             "bond_states_read_equal_settle_tx": sum(1 for c in cases if isinstance(reads.get("final_bond:" + c["id"]), dict)
                                                     and reads["final_bond:" + c["id"]].get("state") == c["settle_state"]),
             "case_verdicts_read_equal_appeal_tx": sum(1 for c in cases if isinstance(reads.get("final_case:" + c["id"]), dict)
                                                      and reads["final_case:" + c["id"]].get("verdict") == c["appeal_verdict"])}
    chain["balances_agree"] = chain["buyer_balance_read"] == buyer_tx and chain["underwriter_balance_read"] == uw_tx
    methods = collections.Counter(s["method"] for s in d["steps"] if s.get("tx"))
    stamps = sorted(s["sent_at"] for s in d["steps"] if s.get("tx"))
    return {
        "contract": d.get("contract"), "window_secs": d["window"], "payout_units": d["payout"],
        "tx_sent": sum(methods.values()), "tx_by_method": dict(methods),
        "tx_not_sent": sum(1 for s in d["steps"] if not s.get("tx")),
        "sent_window_utc": [stamps[0], stamps[-1]] if stamps else None,
        "decided_majority_agree": sum(1 for s in d["steps"] if s.get("result") == "MAJORITY_AGREE"),
        "rotations_total": sum(int(s.get("rotations") or 0) for s in d["steps"]),
        "cases_opened": sum(1 for c in cases if c["verdict"]),
        "verdicts_no_verdict": sum(1 for c in cases if c["verdict"] == vb.VB_NO_VERDICT),
        "verdicts_matching_gold": sum(1 for c in cases if c["verdict"] == c["gold"]),
        "open_receipts_with_disagree": sum(1 for c in cases if (c.get("signals_receipt") or {}).get("disagree", 0) > 0),
        "bonds_issued": sum(1 for c in cases if c["bond"]),
        "bonds_underwritten": sum(1 for c in cases if c["underwritten"]),
        "tiers": dict(tiers),
        "signals_match_receipt": sum(1 for c in cases if c["signals_match"]),
        "families_signal_match_receipt": sum(1 for c in cases if c["families_match"]),
        "tier_from_receipt_equals_tier_charged": sum(1 for c in cases if c.get("signals_receipt") and c["tier"] == vb.vb_tier(c["signals_receipt"])),
        "tier_and_premium_match_rules": sum(1 for c in cases if c["bond"] and c["tier"] == c.get("tier_expected")
                                             and c["premium"] == c.get("premium_expected")),
        "deadline_is_created_plus_window": sum(1 for c in cases if c.get("deadline_is_created_plus_window")),
        "appeals": sum(1 for c in cases if c["overturned"] is not None),
        "overturned": sum(1 for c in cases if c["overturned"]),
        "settled": dict(states), "premiums_total": prem,
        "units_escrowed": paid_in, "units_released": paid_out, "conserved": paid_in == paid_out,
        "probes": probes, "probes_enforced": sum(1 for p in probes if p["enforced"]), "probes_total": len(probes),
        "overturns_by_history": by_hist, "overturns_by_tier": by_tier,
        "chain_read_crosscheck": chain,
        "cases": cases, "requests_last_session": d.get("requests_last_session"),
    }


def main():
    out = {"calibration": calibration_part(load("calibration.json"))}
    if os.path.exists(os.path.join(DATA, "live_run.json")):
        out["live"] = live_part(load("live_run.json"))
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    lv = out.get("live", {})
    print(json.dumps({k: v for k, v in lv.items() if k not in ("cases", "probes")}, indent=1))


if __name__ == "__main__":
    main()
