#!/usr/bin/env python3
"""Write consensus_vectors/studionet_deep_appeal_paths.json: one case per produced studionet path, in
the field layout of the simulator's own consensus_vectors sidecars (schemaVersion 2, as in
consensus_vectors/f_b01_replay_origin_jury.json at 101c31e).

    SIM=<simulator checkout at 101c31e> python3 scripts/vectors.py [--write] [record.json ...]

Without record arguments it uses every qualifying try named in data/scenarios/<scenario>.json.
Observed (network) and simulator values are kept apart: appealBond / appealPayer / appealPayout
and observedRoundUnits come from studionet's fee_accounting; roundLabels, jurorAwards and
remedyAwards come from the simulator (studionet reports round totals, not per-seat credits), and
each case carries simulatorMatches so a consumer can see whether the two agreed.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, appeal_rounds, import_to_sim, sim_events, write_json  # noqa: E402
import compare_deep  # noqa: E402

NODE = {"NORMAL_ROUND": None}


def majority(votes):
    from collections import Counter
    vals = []
    for v in votes.values():
        vals.append(v[1] if isinstance(v, list) and v[0] == "LEADER_RECEIPT" else ("TIMEOUT" if isinstance(v, list) else v))
    c = Counter(vals)
    n = len(vals)
    for k in ("AGREE", "DISAGREE", "TIMEOUT"):
        if c.get(k, 0) > n // 2:
            return k
    return "UNDETERMINED"


def case_for(name, tx, to_sim):
    fa = tx["data"]["fee_accounting"]
    events, labels, st = sim_events(tx, to_sim)
    cmp = compare_deep.compare_record(tx, to_sim)
    net_ap = compare_deep.network_appeals(fa)
    sim_ap = list(appeal_rounds(events).items())
    ap_by_round = {r: (net_ap[k] if k < len(net_ap) else None) for k, (r, _) in enumerate(sim_ap)}
    net_units, bond_units = compare_deep.network_rounds(fa)
    inputs = []
    for i, (kind, outcome, atts) in enumerate(st):
        votes = atts[-1]
        first = next(iter(votes.items()), (None, None))
        action = first[1][0] if isinstance(first[1], list) else None
        a = ap_by_round.get(i)
        inputs.append({
            "roundIndex": i, "studioOutcome": outcome, "kind": kind,
            "bookkeepingOnly": "(appeal bookkeeping)" in outcome,
            "rotations": len(atts),
            "leaderAddress": first[0] if action else None, "leaderAction": action,
            "majorityVote": majority(votes),
            "seats": [{"seat": s, "address": addr, "rawVote": v,
                       "normalizedVote": (v[1] if isinstance(v, list) and v[0] == "LEADER_RECEIPT" else ("TIMEOUT" if isinstance(v, list) else v))}
                      for s, (addr, v) in enumerate(votes.items())],
            "appealBond": str(a["bond"]) if a else None,
            "appealPayer": a["appealer"] if a else None,
            "appealPayout": str(a["payout"]) if a else None,
            "observedRoundUnits": str(net_units[i] + bond_units.get(i, 0)) if i in net_units else None,
        })
    per = {}
    for e in events:
        if e.role in ("LEADER", "VALIDATOR") and e.earned:
            per.setdefault(e.round_index, []).append({"address": e.address, "role": e.role, "earned": str(e.earned)})
    return {
        "caseId": f"studionet-{name}-{tx['hash'][2:12]}",
        "provenance": "studionet-observed",
        "transaction": tx["hash"],
        "studioAttempts": cmp["attempts"],
        "payers": {"sender": tx["from_address"].lower(),
                   "appellants": [a["appealer"] for a in net_ap]},
        "admittedAppeals": [{"roundIndex": r, "bond": str(net_ap[k]["bond"]) if k < len(net_ap) else None,
                             "payer": net_ap[k]["appealer"] if k < len(net_ap) else None,
                             "simulatorLabel": labels[r]} for k, (r, _) in enumerate(sim_ap)],
        "roundInputs": inputs,
        "roundLabels": [str(x) for x in labels],
        "simulatorAwards": {str(k): v for k, v in sorted(per.items())},
        "appellants": [{"principalDeposited": str(a["bond"]), "totalPayout": str(a["payout"]),
                        "status": a["status"], "payer": a["appealer"]} for a in net_ap],
        "fees": {k: fa["fees_distribution"].get(k) for k in ("leaderTimeunitsAllocation", "validatorTimeunitsAllocation", "rotations", "appealRounds")},
        "simulatorMatches": {"rounds": all(r["match"] for r in cmp.get("rounds", [])),
                             "appeals": all(a["bond_match"] and a["payout_match"] for a in cmp.get("appeals", []))},
    }


def main(argv):
    to_sim = import_to_sim()
    paths = [a for a in argv if a.endswith(".json")]
    named = []
    if paths:
        named = [(os.path.basename(p)[:-5], p) for p in paths]
    else:
        for p in sorted(glob.glob(os.path.join(ROOT, "data", "scenarios", "*.json"))):
            m = json.load(open(p))
            if "qualifying_try" in m and m.get("qualifying_try"):
                named.append((m["name"], os.path.join(ROOT, "data", "raw", m["qualifying_try"] + ".json")))
    cases = [case_for(n, json.load(open(p)), to_sim) for n, p in named]
    out = {"schemaVersion": 2, "finding": "studionet-deep-appeal-paths",
           "units": {"leader": "100", "validator": "200", "price": "1"},
           "validatorFixtureCount": None if not named else json.load(open(named[0][1]))["data"]["fee_accounting"].get("selection_pool_count"),
           "note": "Observed on GenLayer studionet (Studio v0.123.6), not generated. Committees are studionet's (5-seat first round, 20-validator pool); only role-level quantities transfer to the 40-validator fixture.",
           "cases": cases}
    print(f"{len(cases)} cases:", [c["caseId"] for c in cases])
    if "--write" in argv:
        write_json(os.path.join(ROOT, "consensus_vectors", "studionet_deep_appeal_paths.json"), out)
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
