#!/usr/bin/env python3
"""Compare each recorded studionet transaction with the Labs fee simulator, round by round and
appeal by appeal, by role (never by address).

    SIM=<simulator checkout at 101c31e> python3 scripts/compare_deep.py [--write]

Inputs are rebuilt with research/gas-simulator-scenarios/scripts/to_sim.py, loaded unchanged
(its sha256 is frozen in prereg/plan.json). Rules, all frozen before the first transaction:

  rounds   network = settlement_rounds[r].timeUnitAmount + bond distributed to validators in round r
           (appeal_bond_settlements.bondDistributed at outcomeRound r); simulator = leader +
           validator earnings in round r. Equal or not.
  appeals  the k-th network bond (appeal_bond_settlements in bondIndex order) against the k-th
           simulator appeal round: bond (amount vs APPEALANT cost) and payout (payout vs
           APPEALANT earned). Equal or not.
  funders  (H3) for every appealer other than the sender: network net fee-side cost
           = sum of its bonds' funding - fee_refund_settlements credited to it, against the
           simulator's attribution ledger (core/attribution.py settle_attribution) for that payer,
           built by scripts/attribution_case.py.
"""
import collections
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, appeal_rounds, import_to_sim, sim_events, write_json  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")


def network_rounds(fa):
    net = {int(r["round"]): int(r["timeUnitAmount"]) for r in fa.get("settlement_rounds") or []}
    bond_to_validators = collections.Counter()
    for b in fa.get("appeal_bond_settlements") or []:
        if b.get("outcomeRound") is not None and b.get("bondDistributed"):
            bond_to_validators[int(b["outcomeRound"])] += int(b["bondDistributed"])
    return net, bond_to_validators


def network_appeals(fa):
    rows = []
    for b in sorted(fa.get("appeal_bond_settlements") or [], key=lambda x: (int(x.get("bondIndex", 0)), int(x.get("round", 0)))):
        rows.append({"bondIndex": int(b.get("bondIndex", 0)), "appealer": str(b.get("appealer") or "").lower(),
                     "bond": int(b.get("amount", 0)), "payout": int(b.get("payout", 0)),
                     "status": b.get("status"), "outcome": b.get("outcome"), "outcomeRound": b.get("outcomeRound")})
    return rows


def compare_record(tx, to_sim, leader_mode="own"):
    fa = tx["data"]["fee_accounting"]
    out = {"tx": tx.get("hash"), "status": tx.get("status"),
           "attempts": [c.get("consensus_round") for c in (tx.get("consensus_history") or {}).get("consensus_results") or []]}
    try:
        s = to_sim.run(tx, leader_mode=leader_mode)
        events, labels, st = sim_events(tx, to_sim, leader_mode)
    except Exception as e:  # noqa: BLE001  a simulator rejection is itself a result
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        out["match"] = False
        return out
    net, bond_units = network_rounds(fa)
    rows, ok = [], True
    for r in sorted(set(net) | set(s["paid_by_round"])):
        n = net[r] + bond_units.get(r, 0) if r in net else None
        m = int(s["paid_by_round"].get(r, 0))
        rows.append({"round": r, "network": n, "network_fee_units": net.get(r), "network_bond_units": bond_units.get(r, 0),
                     "sim": m, "match": n == m,
                     "network_rule": next((x.get("rule") for x in fa.get("settlement_rounds") or [] if int(x["round"]) == r), None),
                     "sim_label": labels[r] if r < len(labels) else None})
        ok &= n == m
    sim_ap = appeal_rounds(events)
    assert sum(b for b, _ in sim_ap.values()) == s["appellant_cost"], "per-appeal read differs from to_sim.run"
    net_ap = network_appeals(fa)
    sim_list = list(sim_ap.items())
    aps = []
    for k in range(max(len(net_ap), len(sim_list))):
        n = net_ap[k] if k < len(net_ap) else None
        m = sim_list[k] if k < len(sim_list) else None
        row = {"k": k, "network": n, "sim_round": m[0] if m else None,
               "sim_label": labels[m[0]] if m else None,
               "sim_bond": m[1][0] if m else None, "sim_payout": m[1][1] if m else None}
        row["bond_match"] = bool(n and m and n["bond"] == m[1][0])
        row["payout_match"] = bool(n and m and n["payout"] == m[1][1])
        aps.append(row)
        ok &= row["bond_match"] and row["payout_match"]
    # Secondary view (amendment A3, added after the data): Studio numbers a chained validator appeal
    # one logical round later, leaving an "empty_round" with no fee between the two appeals. Drop
    # those empty rounds and compare the remaining amounts in order.
    seq_net = [net[r] + bond_units.get(r, 0) for r in sorted(net)
               if not (net[r] == 0 and next((x.get("rule") for x in fa.get("settlement_rounds") or [] if int(x["round"]) == r), None) == "empty_round")]
    seq_sim = [int(s["paid_by_round"].get(r, 0)) for r in range(len(labels))]
    out["sequence_match"] = seq_net == seq_sim
    out["sequence"] = {"network": seq_net, "sim": seq_sim}
    out.update({"labels": [str(x) for x in labels], "structure": s["structure"], "invariants": s["invariants"],
                "rounds": rows, "appeals": aps, "match": bool(ok),
                "rounds_compared": len(rows), "rounds_matching": sum(r["match"] for r in rows),
                "sim_burned_by_round": s["burned_by_round"]})
    return out


def funders(tx, to_sim):
    """H3: per non-sender appealer, network net fee-side cost vs the simulator attribution ledger."""
    import attribution_case
    fa = tx["data"]["fee_accounting"]
    sender = tx["from_address"].lower()
    appealers = []
    for b in sorted(fa.get("appeal_bonds") or [], key=lambda x: int(x.get("appealRound", 0))):
        a = str(b.get("appealer") or "").lower()
        if a and a != sender and a not in appealers:
            appealers.append(a)  # in appeal order: funder1 paid the first appeal
    if not appealers:
        return None
    net = {}
    for a in appealers:
        funding = sum(int(b.get("funding", 0)) for b in fa.get("appeal_bonds") or [] if str(b.get("appealer") or "").lower() == a)
        refunds = sum(int(r.get("amount", 0)) for r in fa.get("fee_refund_settlements") or [] if str(r.get("recipient") or "").lower() == a)
        net[a] = {"funding": funding, "fee_refunds": refunds, "net": funding - refunds}
    try:
        case, ledger = attribution_case.ledger_for(tx, to_sim)
    except Exception as e:  # noqa: BLE001
        return {"network": net, "error": f"{type(e).__name__}: {str(e)[:300]}", "match": False}
    sim = {}
    for row in ledger["byPayer"]:
        p = row["payer"].lower()
        if p in net:
            sim[p] = sum(v for k, v in row["consumed"].items() if k != "primary")
    rows = [{"payer_role": f"funder{i + 1}", "network_net": net[a]["net"], "sim_consumed": sim.get(a),
             "match": net[a]["net"] == sim.get(a), **net[a]} for i, a in enumerate(appealers)]
    return {"rows": rows, "match": all(r["match"] for r in rows), "case": case, "ledger": ledger}


def main():
    to_sim = import_to_sim()
    scen = {os.path.basename(p)[:-5]: json.load(open(p)) for p in glob.glob(os.path.join(ROOT, "data", "scenarios", "*.json"))}
    results = []
    for p in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        name = os.path.basename(p)[:-5]
        tx = json.load(open(p))
        fa = (tx.get("data") or {}).get("fee_accounting") or {}
        if tx.get("status") not in ("FINALIZED", "CANCELED") or not fa.get("settlement_rounds"):
            results.append({"name": name, "skip": f"not settled (status {tx.get('status')})"})
            continue
        r = {"name": name, "scenario": scen.get(name, {}).get("scenario"), **compare_record(tx, to_sim)}
        r["leader_forced_agree_match"] = compare_record(tx, to_sim, "agree").get("match")
        f = funders(tx, to_sim)
        if f is not None:
            r["funders"] = f
        results.append(r)
    done = [r for r in results if "skip" not in r]
    lines = [f"Settled studionet transactions compared: {len(done)}",
             f"Exact match (every round and every appeal), leader vote as recorded: {sum(r.get('match', False) for r in done)}/{len(done)}"]
    for r in results:
        if "skip" in r:
            lines.append(f"SKIP  {r['name']}: {r['skip']}")
            continue
        lines.append(f"{'MATCH' if r.get('match') else 'DIFF '} {r['name']:<34} {str(r['tx'])[:12]} attempts={r['attempts']}")
        if "error" in r:
            lines.append(f"      simulator error: {r['error']}")
            continue
        for row in r["rounds"]:
            lines.append(f"      round {row['round']}: network {row['network']} ({row['network_rule']})  sim {row['sim']} ({row['sim_label']})"
                         + ("" if row["match"] else "   <-- differs"))
        for a in r["appeals"]:
            n = a["network"] or {}
            lines.append(f"      appeal {a['k']}: bond {n.get('bond')}/{a['sim_bond']} payout {n.get('payout')}/{a['sim_payout']} ({a['sim_label']})"
                         + ("" if a["bond_match"] and a["payout_match"] else "   <-- differs"))
        if "funders" in r:
            for f in r["funders"].get("rows", []):
                lines.append(f"      {f['payer_role']}: network net {f['network_net']}  ledger {f['sim_consumed']}" + ("" if f["match"] else "   <-- differs"))
    txt = "\n".join(lines)
    print(txt)
    if "--write" in sys.argv:
        write_json(os.path.join(ROOT, "results", "comparison.json"), {"results": results})
        open(os.path.join(ROOT, "results", "comparison.txt"), "w").write(txt + "\n")


if __name__ == "__main__":
    main()
