#!/usr/bin/env python3
"""Compare every recorded studionet scenario with the Labs fee simulator.

    SIM=<path to genlayer-fee-distribution-simulator> python scripts/compare.py

For each transaction in data/raw/ (the full eth_getTransactionByHash record):
  * network side: Studio's fee settlement (data.fee_accounting.settlement_rounds: per round, the
    rule applied and the time units paid), the appeal-bond settlement, and the sender's bill;
  * simulator side: the same consensus attempts rebuilt as simulator rounds (scripts/to_sim.py),
    run through process_transaction and its 24 invariants;
  * comparison: time units paid per round (leader + validators). Studionet does not report
    per-participant payouts or burns, so those are simulator output only (shown, not scored).

Writes results/comparison.json and results/comparison.txt.
"""
import collections
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import to_sim  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
SCEN = os.path.join(ROOT, "data", "scenarios")
OUT = os.path.join(ROOT, "results")


def sender_bill(tx):
    """Studio's sender charge must equal execution + time units x price + 15% overlay + the
    appellant's profit when an appeal succeeded (Studio funds that profit from the sender's pool)."""
    fa = tx["data"]["fee_accounting"]
    tu = sum(int(r["timeUnitAmount"]) for r in fa.get("settlement_rounds") or [])
    ex = int(tx["fees"]["consumed"]["executionConsumed"])
    ov = int(fa.get("time_unit_overlay_spent") or 0)
    price = int(fa["locked_prices"]["genPerTimeUnit"])
    bps = int(fa.get("time_unit_overlay_settlement_bps") or 0)
    profit = int(fa.get("appeal_profit_spent") or 0)
    return {
        "appeal_profit_spent": profit,
        "time_units": tu, "overlay": ov, "overlay_rule": tu * bps // (10000 - bps) if bps else 0,
        "execution_wei": ex, "primary_fee_spent_wei": int(fa["primary_fee_spent"]),
        "identity_holds": int(fa["primary_fee_spent"]) == ex + tu * price + ov + profit * price,
        "overlay_rule_holds": ov == (tu * bps // (10000 - bps) if bps else 0),
    }


def compare(name, tx, meta):
    fa = tx["data"]["fee_accounting"]
    net = {int(r["round"]): r for r in fa.get("settlement_rounds") or []}
    out = {"name": name, "scenario": meta.get("scenario"), "tx": tx["hash"], "status": tx.get("status"),
           "result_name": tx.get("result_name"),
           "attempts": [c.get("consensus_round") for c in tx["consensus_history"].get("consensus_results") or []],
           "network_rounds": [net[k] for k in sorted(net)],
           "appeal_bonds": fa.get("appeal_bonds"), "appeal_bond_settlements": fa.get("appeal_bond_settlements"),
           "sender_bill": sender_bill(tx), "meta": {k: v for k, v in meta.items() if k not in ("settlement_rounds",)}}
    for mode in ("own", "agree"):
        try:
            s = to_sim.run(tx, leader_mode=mode)
        except Exception as e:  # noqa: BLE001  (a simulator rejection is itself a result)
            out["sim_" + mode] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
            continue
        rows, ok = [], True
        # Studio reports a forfeited bond separately from the round's fee units; the simulator
        # pays it inside the appeal round. Add it back so both sides count what validators got.
        bond_to_validators = collections.Counter()
        for b in fa.get("appeal_bond_settlements") or []:
            if b.get("outcomeRound") is not None and b.get("bondDistributed"):
                bond_to_validators[int(b["outcomeRound"])] += int(b["bondDistributed"])
        for r in sorted(set(net) | set(s["paid_by_round"])):
            n = int(net[r]["timeUnitAmount"]) + bond_to_validators.get(r, 0) if r in net else None
            m = int(s["paid_by_round"].get(r, 0))
            rows.append({"round": r, "network": n, "network_fee_units": int(net[r]["timeUnitAmount"]) if r in net else None,
                         "network_bond_units": bond_to_validators.get(r, 0), "sim": m, "match": n == m,
                         "network_rule": net.get(r, {}).get("rule"),
                         "sim_label": s["labels"][r] if r < len(s["labels"]) else None})
            ok &= n == m
        bonds = fa.get("appeal_bond_settlements") or []
        net_bond = sum(int(b.get("amount", 0)) for b in bonds)
        net_appellant = sum(int(b.get("payout", 0)) for b in bonds)
        s["appellant"] = {"network_bond": net_bond, "sim_bond": s["appellant_cost"],
                          "network_payout": net_appellant, "sim_payout": s["appellant_earned"],
                          "match": net_bond == s["appellant_cost"] and net_appellant == s["appellant_earned"]}
        ok &= s["appellant"]["match"]
        s["rounds"] = rows
        s["match"] = ok
        out["sim_" + mode] = s
    return out


def main():
    metas = {os.path.basename(p)[:-5]: json.load(open(p)) for p in glob.glob(os.path.join(SCEN, "*.json"))}
    results = []
    for p in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        name = os.path.basename(p)[:-5]
        meta = metas.get(name, {})
        if meta.get("also_recorded_as"):
            continue  # the same transaction is already compared under its try name
        tx = json.load(open(p))
        if tx.get("status") not in ("FINALIZED", "CANCELED") or not tx["data"]["fee_accounting"].get("settlement_rounds"):
            results.append({"name": name, "skip": f"not settled (status {tx.get('status')})"})
            continue
        results.append(compare(name, tx, meta))
    os.makedirs(OUT, exist_ok=True)
    json.dump({"results": results}, open(os.path.join(OUT, "comparison.json"), "w"), indent=1, default=str)

    done = [r for r in results if "skip" not in r]
    lines = [f"Settled studionet transactions compared: {len(done)}",
             f"Exact per-round match, leader vote as recorded by Studio: {sum(r['sim_own'].get('match', False) for r in done)}/{len(done)}",
             f"Exact per-round match, leader vote forced to AGREE:       {sum(r['sim_agree'].get('match', False) for r in done)}/{len(done)}",
             f"Simulator invariants pass: {sum(r['sim_own'].get('invariants') == 'pass' for r in done)}/{len(done)}",
             f"Sender bill identity (execution + units x price + overlay + appellant profit): {sum(r['sender_bill']['identity_holds'] for r in done)}/{len(done)}",
             f"Overlay = floor(units x 1500 / 8500): {sum(r['sender_bill']['overlay_rule_holds'] for r in done)}/{len(done)}", ""]
    for r in results:
        if "skip" in r:
            lines.append(f"SKIP  {r['name']}: {r['skip']}")
            continue
        s, a = r["sim_own"], r["sim_agree"]
        tag = "MATCH" if s.get("match") else "DIFF "
        lines.append(f"{tag} {r['name']:<36} {r['tx'][:12]} {r['status']:<9} attempts={r['attempts']}")
        if "error" in s:
            lines.append(f"      simulator error: {s['error']}")
            continue
        for row in s["rounds"]:
            bond = f" incl. bond {row['network_bond_units']}" if row["network_bond_units"] else ""
            lines.append(f"      round {row['round']}: network {row['network']}{bond} ({row['network_rule']})  sim {row['sim']} ({row['sim_label']})"
                         + ("" if row["match"] else "   <-- differs"))
        if a.get("match") != s.get("match"):
            lines.append(f"      leader forced to AGREE: {'match' if a.get('match') else 'differs: ' + str([(x['network'], x['sim']) for x in a.get('rounds', [])])}")
        ap = s["appellant"]
        if ap["network_bond"] or ap["sim_bond"]:
            lines.append(f"      appellant: bond {ap['network_bond']}={ap['sim_bond']}  payout {ap['network_payout']}={ap['sim_payout']}"
                         + ("" if ap["match"] else "   <-- differs"))
        lines.append(f"      simulator burns {s['burned_by_round']}  invariants {s['invariants'][:60]}")
    txt = "\n".join(lines)
    open(os.path.join(OUT, "comparison.txt"), "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
