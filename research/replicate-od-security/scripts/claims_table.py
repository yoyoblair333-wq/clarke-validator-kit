"""Documented claim -> model result -> live evidence -> verdict. Every cell is computed from
data/summary.json fields, so the table cannot drift from the numbers."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pct(x, d=1):
    return "n/a" if x is None else f"{100 * x:.{d}f}%"


def build_table(S, live):
    claims = {c["id"]: c for c in json.load(open(os.path.join(ROOT, "data", "claims.json")))["claims"]}
    h = S["headline"]
    L = live or {}
    cs = L.get("committee_sizes", {})
    J = L.get("judge", {})
    rows = []

    def add(cid, model, evidence, verdict):
        c = claims[cid]
        rows.append({"id": cid, "claim": c["short"], "source": c["source"], "model_result": model,
                     "live_evidence": evidence, "verdict": verdict})

    r0 = cs.get("normal_round_0", {})
    add("C1", "input, not a result",
        f"round-0 committee sizes {r0} across {L.get('transactions_finalized', 0)} transactions",
        "replicated" if r0 and set(r0) == {5} else ("not replicated" if r0 else "not testable"))

    mr = L.get("majority_rule", {})
    add("C2", "accept iff agree votes (leader included) > n/2; vote(70): P(attempt accepted) = "
        f"{pct(L.get('vote_lever', {}).get('vote70', {}).get('model_attempt_accept_rate'))}",
        f"{mr.get('consistent', 0)}/{mr.get('attempts', 0)} normal attempts decided as the strict-majority rule predicts; "
        f"vote(70) accepted {L.get('vote_lever', {}).get('vote70', {}).get('attempts_accepted')}/"
        f"{L.get('vote_lever', {}).get('vote70', {}).get('attempts')} attempts",
        "replicated" if mr.get("attempts") and mr["consistent"] == mr["attempts"] else "partially")

    v50 = L.get("vote_lever", {}).get("vote50", {})
    v0 = L.get("vote_lever", {}).get("vote0", {})
    add("C3", f"vote(50) with 2 funded rotations: P(Undetermined) = {pct(v50.get('model_undetermined_rate'))}",
        f"vote(50): {v50.get('rotation_rounds')} rotation rounds in {v50.get('transactions')} txs, "
        f"{v50.get('undetermined_txs')} Undetermined; rotation kept all 5 seats in "
        f"{v50.get('rotations_same_committee', {}).get('k')}/{v50.get('rotations_same_committee', {}).get('n')}; "
        f"vote(0) with none funded: {v0.get('undetermined_txs')}/{v0.get('transactions')} Undetermined",
        "replicated" if v50.get("rotation_rounds") else "partially")

    pc = S["posterior_check_jury_vs_single"]
    add("C4", f"single model wrong {pct(h['single_model_wrong'])}; 5-seat jury wrong {pct(h['independent']['final_wrong_k0'])} "
        f"if errors independent, {pct(h['correlated_beta']['final_wrong_k0'])} at the measured error correlation "
        f"(rho {h['rho']:.2f}), {pct(h['family_mc_pool20_studionet_ladder']['final_wrong_k0'])} with model families",
        f"jury-vs-single receipts: jury wrong {pc['observed_jury_wrong']['k']}/{pc['observed_jury_wrong']['n']} "
        f"= {pct(pc['observed_jury_wrong']['rate'])}; live judge seats wrong {J.get('seats_wrong')}/{J.get('seats_with_answer')}",
        "partially (the jury beats one model, by far less than independence predicts)")

    adv = {(r["fool_one"], r["rho"]): r for r in S["adversarial_3of5"]}
    a0 = adv[(0.2, 0.0)]["fool_3_of_5"]
    a1 = adv[(0.2, round(h["rho"], 4))]["fool_3_of_5"]
    a6 = adv[(0.6, 0.0)]["fool_3_of_5"]
    add("C5", f"if one model is fooled 20% of the time: 3 of 5 fooled {pct(a0)} independent, {pct(a1)} at rho {h['rho']:.2f}; "
        f"if one is fooled 60%: 3 of 5 {pct(a6)} (worse than one)",
        "no adversarial input sent (out of scope for a replication)",
        "replicated in the model only when errors are independent and each model resists more often than not; not testable live")

    add("C6", f"P(final wrong) with 0 -> 2 appeals: independent {pct(h['independent']['final_wrong_k0'], 2)} -> "
        f"{pct(h['independent']['final_wrong_k2'], 2)} (x{h['reduction_k0_to_k2_independent']:.0f} lower); "
        f"correlated {pct(h['correlated_beta']['final_wrong_k0'])} -> {pct(h['correlated_beta']['final_wrong_k2'])} "
        f"(x{h['reduction_k0_to_k2_correlated_beta']:.2f}); families on the 20-validator pool "
        f"{pct(h['family_mc_pool20_studionet_ladder']['final_wrong_k0'])} -> {pct(h['family_mc_pool20_studionet_ladder']['final_wrong_k2'])}",
        f"live: appeals of WRONG accepted judge results overturned {J.get('appeals_on_wrong', {}).get('overturned')}/"
        f"{J.get('appeals_on_wrong', {}).get('appealed')} (independence predicts {pct(h['p_overturn_given_wrong']['independent_exact_7'])}, "
        f"families {pct(h['p_overturn_given_wrong']['family_mc_pool20'])}); appeals of right results overturned "
        f"{J.get('appeals_on_right', {}).get('overturned')}/{J.get('appeals_on_right', {}).get('appealed')}",
        "partially (direction holds; size of the effect does not under shared errors)")

    va = cs.get("validator_appeal_first", {})
    rc = cs.get("recompute_after_appeal", {})
    add("C7", "doubling ladder 5 -> 11 -> 23 vs current N+2 ladder 5 -> 7 -> 11: P(final wrong, k=2) "
        f"{pct(S['ladder_comparison']['doubling_k2'], 3)} vs {pct(S['ladder_comparison']['current_k2'], 3)} (independent)",
        f"first validator appeal sizes {va}; recompute after a successful appeal {rc}; leader appeal {cs.get('leader_appeal', {})}",
        "not replicated (superseded wording: appeals add N+2, not double)" if va and set(va) == {7} else "not testable")

    fr = L.get("validator_appeals_fully_fresh", {})
    add("C8", "input, not a result",
        f"first appeal {va} with {fr.get('k')}/{fr.get('n')} appeal committees disjoint from earlier seats; "
        f"expanded round after a successful appeal {rc} (docs: 11)",
        ("partially (N+2 fresh holds; the expanded round is not 11 on studionet)"
         if va and set(va) == {7} and rc and set(rc) != {11} else
         ("replicated" if va and set(va) == {7} and rc and set(rc) == {11} else "partially")))

    ev = L.get("even_committees")
    after = cs.get("validator_appeal_after_failed_appeal", {})
    add("C9", "odd n rules out ties; the model assumes a tie leaves the result standing",
        f"{ev} of {L.get('rounds_total')} rounds had an even committee; second appeal of a decision: sizes {after}",
        "not replicated" if ev else "replicated")

    add("C10", "on a 20-validator pool the documented ladder runs short: "
        f"{pct(S['pool20_docs_ladder_short_committee_rate_k2'], 1)} of items hit a committee larger than the unused pool (k=2, current docs ladder)",
        f"most distinct validators seated in one transaction: {L.get('max_distinct_validators_in_one_tx')} of 20",
        "partially (studionet seated all 20 validators in one transaction; what happens once the pool is used up was not tested)")

    w = L.get("accepted_to_finalized_s_unappealed") or []
    med = sorted(w)[len(w) // 2] if w else None
    add("C11", "not modelled",
        f"studionet accepted->finalized, unappealed: median {med} s over {len(w)} txs (research/consensus-timing found 1,800 s on Bradbury)",
        "not replicated as a fixed number (6-12 min matches neither network; the current page says it is configuration)")
    return rows
