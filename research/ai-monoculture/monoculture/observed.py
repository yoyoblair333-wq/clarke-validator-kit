"""What the saved studionet receipts show about which models decide rounds."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .chains import MAKERS, family_of


def load_seats(path: Path) -> list[dict]:
    rows, seen = [], set()
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        tx = json.loads(line)
        h = tx["hash"].lower()
        if h in seen:
            continue
        seen.add(h)
        rows.append(tx)
    return rows


def hhi(counter: Counter) -> tuple[float, float]:
    """Herfindahl index and its inverse (effective number of distinct items)."""
    tot = sum(counter.values())
    if not tot:
        return 0.0, 0.0
    h = sum((v / tot) ** 2 for v in counter.values())
    return h, 1 / h


def analyse(txs: list[dict], registry: dict[str, dict]) -> dict:
    """registry: output of chains.studionet_chains (address -> label, gateway, chain)."""
    reg_lc = {a.lower(): v for a, v in registry.items()}
    out: dict = {}
    out["transactions"] = len(txs)
    out["by_source"] = dict(Counter("/".join(t["source"].split("/")[:2]) for t in txs).most_common())
    dates = sorted(t["created_at"] for t in txs if t.get("created_at"))
    out["first_created"], out["last_created"] = (dates[0], dates[-1]) if dates else (None, None)
    out["leader_only"] = sum(1 for t in txs if t.get("leader_only"))
    out["rounds"] = sum(len(t["rounds"]) for t in txs)
    out["committee_sizes"] = dict(Counter(
        1 + len(r["validators"]) for t in txs for r in t["rounds"] if not t.get("leader_only")))

    votes = Counter()
    addresses = Counter()
    in_registry = 0
    seats = 0
    llm_seats = 0
    used_own = used_other = 0
    other_examples = Counter()
    fallback_map = defaultdict(set)
    errors = Counter()
    fam_votes = defaultdict(Counter)       # primary family -> vote counts (LLM rounds only)
    decider_family_rounds = Counter()      # n distinct primary families among deciders
    decider_gateway_only = Counter()
    gpt61_in_deciders = 0
    decided_rounds = 0
    answering_family = Counter()           # family actually billed tokens, over LLM seats
    answering_gateway = Counter()
    redraw_same = redraw_diff = 0

    for t in txs:
        prev_set = None
        for r in t["rounds"]:
            lead = [s for s in r["leader"] if s.get("mode") == "leader"][:1]
            seats_r = lead + r["validators"]
            cur_set = frozenset((s.get("address") or "").lower() for s in seats_r)
            if prev_set is not None:
                if cur_set == prev_set:
                    redraw_same += 1
                else:
                    redraw_diff += 1
            prev_set = cur_set
            llm_round = any(s.get("llm_labels_used") for s in seats_r)
            deciders = []
            for s in seats_r:
                seats += 1
                a = (s.get("address") or "").lower()
                addresses[a] += 1
                in_registry += a in reg_lc
                v = s.get("vote") or ("leader" if s.get("mode") == "leader" else None)
                votes[v] += 1
                if s.get("fallback_validator"):
                    fallback_map[a].add(s["fallback_validator"].lower())
                if s.get("genvm_error_code"):
                    errors[s["genvm_error_code"]] += 1
                used = s.get("llm_labels_used") or []
                if used:
                    llm_seats += 1
                    for lab in used:
                        if lab == s.get("label"):
                            used_own += 1
                        else:
                            used_other += 1
                            other_examples[f'{s.get("label")} -> {lab}'] += 1
                        answering_family[family_of(lab)] += 1
                        answering_gateway["openrouter" if "/" in lab else "llm-router"] += 1
                if llm_round and s.get("label") and v in ("agree", "disagree", "timeout"):
                    fam_votes[family_of(s["label"])][v] += 1
                if v in ("leader", "agree", "disagree") and s.get("label"):
                    deciders.append(s)
            if t.get("leader_only") or len(deciders) < 2:
                continue
            decided_rounds += 1
            fams = {family_of(s["label"]) for s in deciders}
            decider_family_rounds[len(fams)] += 1
            gws = {s.get("provider") for s in deciders}
            decider_gateway_only["+".join(sorted(g or "?" for g in gws))] += 1
            gpt61_in_deciders += "gpt-6.1-sol" in fams

    out["seats"] = seats
    out["seats_in_current_registry"] = in_registry
    out["distinct_validator_addresses"] = len(addresses)
    out["votes"] = dict(votes.most_common())
    out["llm_seats"] = llm_seats
    out["llm_label_used_is_own"] = used_own
    out["llm_label_used_is_other"] = used_other
    out["llm_label_used_other_examples"] = dict(other_examples.most_common(10))
    out["answering_family_counts"] = dict(answering_family.most_common())
    out["answering_family_hhi"], out["answering_family_effective_n"] = hhi(answering_family)
    makers = Counter()
    for f, n in answering_family.items():
        makers[MAKERS.get(f, ("unknown",))[0]] += n
    out["answering_maker_counts"] = dict(makers.most_common())
    out["answering_maker_hhi"], out["answering_maker_effective_n"] = hhi(makers)
    out["answering_gateway_counts"] = dict(answering_gateway.most_common())
    out["genvm_error_codes"] = dict(errors.most_common())
    out["fallback_validator_per_address"] = {a: sorted(v) for a, v in sorted(fallback_map.items())}
    out["fallback_validator_stable"] = all(len(v) == 1 for v in fallback_map.values())
    out["rotation_committee_same"] = redraw_same
    out["rotation_committee_different"] = redraw_diff
    out["decided_rounds"] = decided_rounds
    out["distinct_families_among_deciders"] = dict(sorted(decider_family_rounds.items()))
    out["decider_gateways"] = dict(decider_gateway_only.most_common())
    out["rounds_with_gpt61_among_deciders"] = gpt61_in_deciders
    out["votes_by_primary_family_llm_rounds"] = {f: dict(c) for f, c in sorted(fam_votes.items())}
    out["disagree_by_family_chi2"] = disagree_chi2(fam_votes)
    out["appeal_round_sizes"] = dict(Counter(
        1 + len(r["validators"]) for t in txs for r in t["rounds"] if "Appeal" in (r.get("consensus_round") or "")))
    return out


def disagree_chi2(fam_votes) -> dict:
    """Chi-square test of independence: does the disagree share differ by primary family?

    Seats only (agree vs disagree). Confounded by which transactions each family was
    seated on and by Studio's early stop, so it is descriptive, not causal."""
    from scipy.stats import chi2_contingency
    fams = [f for f, c in fam_votes.items() if c.get("agree", 0) + c.get("disagree", 0) >= 20]
    table = [[fam_votes[f].get("agree", 0), fam_votes[f].get("disagree", 0)] for f in fams]
    if len(table) < 2 or not any(r[1] for r in table):
        return None
    chi2, p, dof, _ = chi2_contingency(table)
    rates = {f: round(r[1] / (r[0] + r[1]), 3) for f, r in zip(fams, table)}
    return {"chi2": round(float(chi2), 1), "dof": int(dof), "p": float(p), "families": len(fams),
            "disagree_share": rates, "min": min(rates.values()), "max": max(rates.values())}


def registry_exposure(registry: dict[str, dict]) -> dict:
    """Share of validators whose chain depends on each family / maker / gateway."""
    n = len(registry)
    prim_f, any_f, prim_m, any_m, gw = Counter(), Counter(), Counter(), Counter(), Counter()
    only_one_gateway = 0
    for v in registry.values():
        ch = v["chain"]
        prim_f[ch[0].family] += 1
        prim_m[ch[0].maker] += 1
        for f in {c.family for c in ch}:
            any_f[f] += 1
        for m in {c.maker for c in ch}:
            any_m[m] += 1
        gws = {c.gateway for c in ch}
        for g in gws:
            gw[g] += 1
        only_one_gateway += len(gws) == 1
    return {
        "validators": n,
        "primary_family": dict(prim_f.most_common()),
        "family_anywhere_in_chain": dict(any_f.most_common()),
        "primary_maker": dict(prim_m.most_common()),
        "maker_anywhere_in_chain": dict(any_m.most_common()),
        "gateway": dict(gw.most_common()),
        "validators_with_a_single_gateway": only_one_gateway,
        "primary_family_effective_n": hhi(prim_f)[1],
        "primary_maker_effective_n": hhi(prim_m)[1],
        "gateway_effective_n": hhi(gw)[1],
    }
