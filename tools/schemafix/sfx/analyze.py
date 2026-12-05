"""Every number in README.md: data/rows.json (one row per round) and data/summary.json.

    python -m sfx.analyze
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import schemafix as sf  # noqa: E402
from sfx import items as I  # noqa: E402
from sfx import receipts as R  # noqa: E402
from sfx.stats import cochran_armitage, fisher_two_sided, mann_whitney_p, median, newcombe_diff, wilson  # noqa: E402

RUN = os.path.join(ROOT, "data", "live", "run.json")
CONTROL_SCHEMA = {"order": ["accept", "reason"],
                  "fields": {"accept": {"type": "bool"}, "reason": {"type": "str", "min": 5, "max": 1000}}}


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def tx_table(raw, run):
    gold = I.gold()
    txs = []
    for key, meta in sorted(run["txs"].items()):
        tx = raw.get(key)
        if not tx:
            txs.append({"key": key, "excluded": meta.get("error") or "no raw transaction", **{k: meta.get(k) for k in ("tier", "arm", "item", "rep")}})
            continue
        rounds = R.tx_rounds(tx)
        final = None
        if tx.get("result_name") in ("MAJORITY_AGREE", "AGREE") and rounds and rounds[-1]["outcome"] == "ok":
            final = rounds[-1]["payload"]
        accepted = [r["monitoring_accepted"] for r in rounds if r["monitoring_accepted"]]
        t0 = rounds[0]["monitoring_pending"] if rounds else None
        txs.append({"key": key, "tx": tx.get("hash"), "tier": meta["tier"], "arm": meta["arm"], "item": meta["item"],
                    "rep": meta["rep"], "gold_accept": gold[meta["item"]], "status": tx.get("status"),
                    "result_name": tx.get("result_name"), "rotation_count": tx.get("rotation_count"),
                    "n_rounds": len(rounds),
                    "schema_failure_rounds": sum(r["outcome"] == "schema_failure" for r in rounds),
                    "other_error_rounds": sum(r["outcome"] == "other_error" for r in rounds),
                    "rotations": sum(1 for r in rounds if r["label"] == "Leader Rotation"),
                    "time_to_acceptance": round(accepted[-1] - t0, 3) if accepted and t0 else None,
                    "verdict": (final or {}).get("v"), "pre_ok": (final or {}).get("pre_ok"),
                    "identical": (final or {}).get("identical"), "actions": (final or {}).get("actions"),
                    "rounds": rounds})
    return txs


def _tier_schema(tier, item_id):
    it = I.item_payload(item_id)
    allowed = [it["id"]] + [p["id"] for p in it["prior"]]
    if tier == 1:
        return {"order": ["accept", "reason"],
                "fields": {"accept": {"type": "bool"}, "reason": {"type": "str", "min": 20, "max": 1000}}}
    refs = {"type": "list", "min": 1, "max": 12 if tier == 3 else 6, "values": allowed, "must_include": it["id"]}
    if tier == 2:
        return {"order": ["label", "accept", "score", "reason", "evidence_refs"],
                "fields": {"label": {"type": "enum", "values": ["original", "duplicate", "off_topic"]},
                           "accept": {"type": "bool"}, "score": {"type": "int", "min": 0, "max": 3},
                           "reason": {"type": "str", "min": 20, "max": 2000}, "evidence_refs": refs}}
    band = {"type": "int", "min": 0, "max": 3}
    return {"order": ["accept", "novelty", "significance", "reusability", "reason", "evidence_refs"],
            "fields": {"accept": {"type": "bool"}, "novelty": band, "significance": band, "reusability": band,
                       "reason": {"type": "str", "min": 20, "max": 4000}, "evidence_refs": refs}}


def families(rows):
    return sorted({r["family"] for r in rows if r.get("family")})


def analyse(raw=None, run=None):
    raw = raw if raw is not None else R.load_raw()
    run = run if run is not None else json.load(open(RUN, encoding="utf-8"))
    txs = tx_table(raw, run)
    live = [t for t in txs if "excluded" not in t]
    rounds = [dict(r, tier=t["tier"], arm=t["arm"], key=t["key"]) for t in live for r in t["rounds"]]
    s = {"schema": "schemafix.summary.v1"}

    # ---- transactions sent
    ctl = []
    for key, meta in sorted(run["control"].items()):
        tx = raw.get(key)
        if not tx:
            continue
        rr = R.tx_rounds(tx)
        i = int(key.split("|")[1])
        try:
            v, text, actions = sf.sf_repair(I.CONTROL_INPUTS[i], CONTROL_SCHEMA)
            want = {"ok": True, "text": text, "actions": actions, "identical": text == I.CONTROL_INPUTS[i],
                    "problems": sf.sf_check(v, CONTROL_SCHEMA)}
        except sf.SfReject as e:
            want = {"ok": False, "reject": e.code}
        got = rr[-1].get("payload") if rr else None
        ctl.append({"key": key, "tx": tx.get("hash"), "rounds": len(rr),
                    "rotations": sum(1 for r in rr if r["label"] == "Leader Rotation"),
                    "disagree": sum(r["disagree"] for r in rr), "result_name": tx.get("result_name"),
                    "matches_offline": got == want, "onchain": got})
    times = sorted(t for t in [r["monitoring_pending"] for r in rounds] if t)
    s["live"] = {"network": "studionet", "chain_id": 61999, "sent": run["sent"], "max_tx": run["max_tx"],
                 "contracts": {k: {"address": v.get("address"), "deploy_tx": v.get("tx"),
                                   "source_sha256": v.get("source_sha256")} for k, v in run["contracts"].items()},
                 "probe_planned": len(run["txs"]), "probe_finalised": len(live),
                 "excluded": [{"key": t["key"], "reason": t["excluded"]} for t in txs if "excluded" in t],
                 "results": {k: sum(1 for t in live if t["result_name"] == k) for k in sorted({t["result_name"] for t in live})},
                 "leader_attempts": len(rounds), "window_unix": [times[0], times[-1]] if times else None}

    # ---- C1: malformed-leader rate by tier and family (baseline arm), plus repair-arm views
    fams = families(rounds)
    c1 = {"by_tier": {}, "by_family_tier": {}, "repair_arm_pre_repair_invalid": {}, "repair_arm_failures_after_repair": {}}
    ks, ns = [], []
    for tier in (1, 2, 3):
        b = [r for r in rounds if r["arm"] == "baseline" and r["tier"] == tier]
        k = sum(r["outcome"] == "schema_failure" for r in b)
        c1["by_tier"][str(tier)] = rate(k, len(b))
        ks.append(k)
        ns.append(len(b))
        rp = [r for r in rounds if r["arm"] == "repair" and r["tier"] == tier]
        c1["repair_arm_failures_after_repair"][str(tier)] = rate(sum(r["outcome"] == "schema_failure" for r in rp), len(rp))
        ok = [r for r in rp if r["outcome"] == "ok" and r.get("payload")]
        c1["repair_arm_pre_repair_invalid"][str(tier)] = rate(sum(1 for r in ok if not r["payload"].get("pre_ok")) +
                                                              sum(r["outcome"] == "schema_failure" for r in rp), len(rp))
    c1["trend_baseline"] = cochran_armitage(ks, ns)
    c1["rise_claimed"] = bool(c1["trend_baseline"]["p"] is not None and c1["trend_baseline"]["p"] < 0.05 and
                              c1["by_tier"]["3"]["rate"] is not None and c1["by_tier"]["1"]["rate"] is not None and
                              c1["by_tier"]["3"]["rate"] > c1["by_tier"]["1"]["rate"])
    for fam in fams:
        row = {}
        for arm in ("baseline", "repair"):
            for tier in (1, 2, 3):
                b = [r for r in rounds if r["arm"] == arm and r["tier"] == tier and r["family"] == fam]
                if b:
                    row["%s_t%d" % (arm, tier)] = rate(sum(r["outcome"] == "schema_failure" for r in b), len(b))
            b = [r for r in rounds if r["arm"] == arm and r["family"] == fam]
            row[arm + "_all"] = rate(sum(r["outcome"] == "schema_failure" for r in b), len(b))
        ok = [r for r in rounds if r["arm"] == "repair" and r["family"] == fam and r["outcome"] == "ok" and r.get("payload")]
        fails = [r for r in rounds if r["arm"] == "repair" and r["family"] == fam and r["outcome"] == "schema_failure"]
        row["repair_pre_repair_invalid"] = rate(sum(1 for r in ok if not r["payload"].get("pre_ok")) + len(fails),
                                                len(ok) + len(fails))
        c1["by_family_tier"][fam] = row
    s["C1"] = c1
    tax = {}
    for r in rounds:
        if r["outcome"] == "schema_failure":
            for c in r["codes"] or ["?"]:
                k = "%s|%s|%s" % (r["arm"], r["stage"], c.split(":")[0] + (":" + c.split(":")[1] if c.startswith(("type", "missing", "extra", "gate", "ambiguous")) and ":" in c else ""))
                tax[k] = tax.get(k, 0) + 1
    s["failure_codes"] = dict(sorted(tax.items()))
    s["repair_actions_live"] = {}
    for r in rounds:
        if r["arm"] == "repair" and r["outcome"] == "ok" and r.get("payload"):
            for a in r["payload"].get("actions") or ["(none)"]:
                s["repair_actions_live"][a] = s["repair_actions_live"].get(a, 0) + 1
    # every baseline failure, replayed through sf_repair where the logged reply is complete
    bfail = []
    for t in live:
        for r in t["rounds"]:
            if t["arm"] == "baseline" and r["outcome"] == "schema_failure":
                row = {"key": t["key"], "family": r["family"], "codes": r["codes"]}
                try:
                    logged = json.loads(r["snippet"])
                except ValueError:
                    logged = None
                if isinstance(logged, dict):
                    row["replay"] = "complete reply logged"
                    try:
                        obj, _, actions = sf.sf_repair(logged, _tier_schema(t["tier"], t["item"]))
                        row["repair_actions"] = actions
                        row["passes_after_repair"] = not sf.sf_check(obj, _tier_schema(t["tier"], t["item"]))
                    except sf.SfReject as e:
                        row["repair_actions"] = ["reject:" + e.code]
                        row["passes_after_repair"] = False
                else:
                    row["replay"] = "reply cut at 400 characters; classified from the check codes"
                    row["passes_after_repair"] = False
                    row["why"] = ("reason longer than the schema allows (a bound, not syntax)" if r["codes"] == ["type:reason"]
                                  else "the reply's only key holds a string, not an object, so no envelope rule applies"
                                  if any(c.startswith("extra:") for c in r["codes"]) else "missing keys")
                bfail.append(row)
    s["baseline_failures_replayed"] = {"n": len(bfail), "repairable_by_schemafix": sum(1 for b in bfail if b["passes_after_repair"]),
                                       "rows": bfail}
    s["other_leader_errors"] = [{"key": r["key"], "round": r["round_idx"], "text": r["text"][:160]} for r in rounds
                                if r["outcome"] == "other_error"]

    # ---- C2
    def c2(sel, include_other=False):
        out = {}
        for arm in ("baseline", "repair"):
            ts = [t for t in live if t["arm"] == arm and sel(t)]
            k = sum(1 for t in ts if t["schema_failure_rounds"] + (t["other_error_rounds"] if include_other else 0) > 0)
            out[arm] = dict(rate(k, len(ts)), failure_rounds=sum(t["schema_failure_rounds"] for t in ts),
                            leader_attempts=sum(t["n_rounds"] for t in ts))
        b, r = out["baseline"], out["repair"]
        out["relative_reduction"] = round(1 - r["rate"] / b["rate"], 4) if b["rate"] else None
        out["fisher_p"] = round(fisher_two_sided(b["k"], b["n"] - b["k"], r["k"], r["n"] - r["k"]), 4)
        out["round_level_fisher_p"] = round(fisher_two_sided(
            b["failure_rounds"], b["leader_attempts"] - b["failure_rounds"],
            r["failure_rounds"], r["leader_attempts"] - r["failure_rounds"]), 4)
        out["pass"] = bool(out["relative_reduction"] is not None and out["relative_reduction"] >= 0.70 and out["fisher_p"] < 0.05)
        return out
    s["C2"] = {"pooled": c2(lambda t: True), "tier3": c2(lambda t: t["tier"] == 3),
               "tier2": c2(lambda t: t["tier"] == 2), "tier1": c2(lambda t: t["tier"] == 1),
               "sensitivity_other_errors_counted": c2(lambda t: True, include_other=True)}
    s["C2"]["by_first_leader_family"] = {}
    for fam in fams:
        sub = c2(lambda t, f=fam: t["rounds"] and t["rounds"][0]["family"] == f)
        s["C2"]["by_first_leader_family"][fam] = {"baseline": [sub["baseline"]["k"], sub["baseline"]["n"]],
                                                   "repair": [sub["repair"]["k"], sub["repair"]["n"]]}

    # ---- C3
    c3 = {}
    for arm in ("baseline", "repair"):
        neg = [t for t in live if t["arm"] == arm and not t["gold_accept"] and t["verdict"]]
        pos = [t for t in live if t["arm"] == arm and t["gold_accept"] and t["verdict"]]
        c3[arm] = {"false_accepts": rate(sum(1 for t in neg if t["verdict"].get("accept") is True), len(neg)),
                   "false_rejects": rate(sum(1 for t in pos if t["verdict"].get("accept") is False), len(pos)),
                   "no_verdict": sum(1 for t in live if t["arm"] == arm and not t["verdict"])}
        if arm == "repair":
            rep = [t for t in neg + pos if t["actions"]]
            c3[arm]["verdicts_that_needed_a_repair"] = len(rep)
            c3[arm]["of_those_wrong"] = sum(1 for t in rep if t["verdict"].get("accept") != t["gold_accept"])
    fb, fr = c3["baseline"]["false_accepts"], c3["repair"]["false_accepts"]
    c3["difference_pp"] = round(100 * (fr["rate"] - fb["rate"]), 2) if fb["n"] and fr["n"] else None
    ci = newcombe_diff(fr["k"], fr["n"], fb["k"], fb["n"])
    c3["difference_ci95_pp"] = [round(100 * x, 2) if x is not None else None for x in ci]
    c3["point_estimate_within_2pp"] = c3["difference_pp"] is not None and c3["difference_pp"] <= 2.0
    c3["non_inferiority_shown"] = ci[1] is not None and 100 * ci[1] <= 2.0
    s["C3"] = c3

    # ---- C4
    def times_of(arm, rotated):
        return [t["time_to_acceptance"] for t in live if t["arm"] == arm and t["time_to_acceptance"] is not None
                and (not rotated or t["rotations"] > 0)]
    c4 = {}
    for arm in ("baseline", "repair"):
        c4[arm] = {"rotated_tx": len(times_of(arm, True)), "median_rotated_s": median(times_of(arm, True)),
                   "all_tx": len(times_of(arm, False)), "median_all_s": median(times_of(arm, False))}
    c4["testable"] = c4["baseline"]["rotated_tx"] >= 3 and c4["repair"]["rotated_tx"] >= 3
    mb, mr = c4["baseline"]["median_rotated_s"], c4["repair"]["median_rotated_s"]
    c4["drop_rotated"] = round(1 - mr / mb, 4) if c4["testable"] and mb else None
    c4["pass"] = bool(c4["testable"] and c4["drop_rotated"] is not None and c4["drop_rotated"] >= 0.30)
    ab, ar = c4["baseline"]["median_all_s"], c4["repair"]["median_all_s"]
    c4["drop_all"] = round(1 - ar / ab, 4) if ab and ar else None
    c4["perm_p_all"] = mann_whitney_p(times_of("baseline", False), times_of("repair", False))
    for tier in (1, 2, 3):
        c4["median_all_s_tier%d" % tier] = {arm: median([t["time_to_acceptance"] for t in live if t["arm"] == arm and t["tier"] == tier])
                                           for arm in ("baseline", "repair")}
    s["C4"] = c4

    # ---- controls
    pre_ok = [r for r in rounds if r["arm"] == "repair" and r["outcome"] == "ok" and r.get("payload") and r["payload"].get("pre_ok")]
    s["controls"] = {"deterministic_contract": {"tx": len(ctl), "rotations": sum(c["rotations"] for c in ctl),
                                                "disagree_votes": sum(c["disagree"] for c in ctl),
                                                "matches_offline": sum(c["matches_offline"] for c in ctl), "rows": ctl},
                     "byte_identity_on_valid": {"valid_before_repair": len(pre_ok),
                                                "identical_and_no_actions": sum(1 for r in pre_ok if r["payload"].get("identical") is True and r["payload"].get("actions") == [])}}
    s["controls"]["byte_identity_on_valid"]["pass"] = (s["controls"]["byte_identity_on_valid"]["valid_before_repair"] ==
                                                       s["controls"]["byte_identity_on_valid"]["identical_and_no_actions"])
    s["controls"]["deterministic_contract"]["pass"] = (len(ctl) == len(I.CONTROL_INPUTS) and s["controls"]["deterministic_contract"]["rotations"] == 0 and
                                                       s["controls"]["deterministic_contract"]["disagree_votes"] == 0 and
                                                       s["controls"]["deterministic_contract"]["matches_offline"] == len(ctl))

    # ---- offline + replay
    off = json.load(open(os.path.join(ROOT, "data", "offline.json"), encoding="utf-8"))["summary"]
    rep = json.load(open(os.path.join(ROOT, "data", "ethpq_replay.json"), encoding="utf-8"))
    s["offline"] = {"variants": off["variants"], "by_class": off["by_class"], "silent_changes": off["silent_changes"]}
    s["ethpq_replay"] = {k: rep[k] for k in ("passing_proposals", "identical", "pass_type_check", "error_rounds",
                                              "error_rounds_with_reply_text")}
    s["ethpq_replay"]["matches_preregistered"] = (rep["identical"] == 110 and rep["passing_proposals"] == 110 and
                                                  rep["pass_type_check"] == 110 and rep["error_rounds_with_reply_text"] == 0)
    s["families_seen"] = {f: sum(1 for r in rounds if r["family"] == f) for f in fams}
    return s, txs


def main():
    s, txs = analyse()
    with open(os.path.join(ROOT, "data", "summary.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    with open(os.path.join(ROOT, "data", "rows.json"), "w", encoding="utf-8") as f:
        json.dump(txs, f, indent=0, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print(json.dumps({k: s[k] for k in ("live", "C2", "C3", "C4")}, indent=1)[:4000])


if __name__ == "__main__":
    main()
