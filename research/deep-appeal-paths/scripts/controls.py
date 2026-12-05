#!/usr/bin/env python3
"""Offline negative controls (no network). Writes data/controls/*.json with --write.

    SIM=<simulator checkout at 101c31e> python3 scripts/controls.py [--write]

C1  harness drift: the earlier study's recorded S06 and S07 transactions
    (research/gas-simulator-scenarios/data/raw/) through this folder's comparator must still
    match on every round and every appeal. (The live arm re-runs S06 and S07 on studionet too.)
C2  comparator sensitivity: a synthetic D1 record (Accepted -> Validator Appeal Failed ->
    Validator Appeal Successful -> Accepted) whose network side is written from the simulator's
    own output must match; the same record with the second appeal's bond raised by 1 unit must
    be reported as a mismatch on that appeal's bond, and on nothing else.
C3  the simulator's own F-B01 reference cases through to_sim.py in reverse (scripts/f_b01_reverse.py)
    must reproduce their published numbers.
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KIT, ROOT, appeal_rounds, import_to_sim, sha256_file, sim_events, write_json  # noqa: E402
import compare_deep  # noqa: E402
import f_b01_reverse  # noqa: E402

EARLIER = os.path.join(KIT, "research", "gas-simulator-scenarios", "data", "raw")
C1_RECORDS = ("S06_appeal_kept_try1", "S07_appeal_flipped_try4")
SENDER = "0x" + "5e" * 20


def _addr(i):
    return "0x%040x" % (0xD1 << 152 | i)


def _r(addr, mode, vote=None):
    x = {"mode": mode, "node_config": {"address": addr}}
    if vote:
        x["vote"] = vote
    return x


def synthetic_d1(to_sim):
    """Network side written from the simulator's own output, so the baseline matches by construction."""
    seats = iter(range(1, 200))
    def committee(n, vote, leader=True):
        a = [_addr(next(seats)) for _ in range(n)]
        lr = [_r(a[0], "leader"), _r(a[0], "validator", vote)] if leader else []
        vr = [_r(x, "validator", vote) for x in (a[1:] if leader else a)]
        return lr, vr
    entries = []
    for name, n, vote, leader in (("Accepted", 5, "agree", True), ("Validator Appeal Failed", 7, "agree", False),
                                  ("Validator Appeal Successful", 8, "disagree", False), ("Accepted", 11, "agree", True)):
        lr, vr = committee(n, vote, leader)
        entries.append({"consensus_round": name, "leader_result": lr, "validator_results": vr})
    tx = {"hash": "0x" + "d1" * 32, "from_address": SENDER, "status": "FINALIZED", "synthetic": True,
          "consensus_history": {"consensus_results": entries},
          "data": {"fee_accounting": {"fees_distribution": {"leaderTimeunitsAllocation": 100, "validatorTimeunitsAllocation": 200,
                                                            "rotations": [0, 0, 0], "appealRounds": 2}}}}
    s = to_sim.run(tx)
    events, labels, _ = sim_events(tx, to_sim)
    ap = list(appeal_rounds(events).items())
    paid_validators = {}
    for e in events:
        if e.role == "VALIDATOR" and e.earned:
            paid_validators[e.round_index] = paid_validators.get(e.round_index, 0) + 1
    settlements, bond_units = [], {}
    for k, (r, (bond, payout)) in enumerate(ap):
        failed = labels[r] == "APPEAL_VALIDATOR_UNSUCCESSFUL"
        n = paid_validators.get(r, 0)
        dist = bond // n * n if failed and n else 0
        bond_units[r] = dist
        settlements.append({"round": r - 1, "bondIndex": k, "amount": bond, "payout": payout, "appealer": SENDER,
                            "status": "failed" if failed else "successful", "outcomeRound": r,
                            **({"bondDistributed": dist} if dist else {})})
    fa = tx["data"]["fee_accounting"]
    fa["settlement_rounds"] = [{"round": r, "rule": labels[r], "timeUnitAmount": int(s["paid_by_round"].get(r, 0)) - bond_units.get(r, 0)}
                               for r in range(len(labels))]
    fa["appeal_bond_settlements"] = settlements
    return tx


def c1(to_sim):
    rows = []
    for n in C1_RECORDS:
        p = os.path.join(EARLIER, n + ".json")
        r = compare_deep.compare_record(json.load(open(p)), to_sim)
        rows.append({"record": os.path.relpath(p, KIT), "sha256": sha256_file(p), "match": r["match"],
                     "rounds_compared": r["rounds_compared"], "rounds_matching": r["rounds_matching"],
                     "appeals": [{k: a[k] for k in ("sim_bond", "sim_payout", "bond_match", "payout_match")} for a in r["appeals"]]})
    return {"rows": rows, "pass": all(x["match"] for x in rows)}


def c2(to_sim):
    base = synthetic_d1(to_sim)
    rb = compare_deep.compare_record(base, to_sim)
    mut = copy.deepcopy(base)
    mut["data"]["fee_accounting"]["appeal_bond_settlements"][1]["amount"] += 1
    rm = compare_deep.compare_record(mut, to_sim)
    flagged = [("appeal", a["k"], f) for a in rm["appeals"] for f in ("bond_match", "payout_match") if not a[f]] + \
              [("round", x["round"]) for x in rm["rounds"] if not x["match"]]
    return {"synthetic_record": base, "baseline_match": rb["match"], "mutated_match": rm["match"],
            "mutated_flags": flagged, "pass": rb["match"] and not rm["match"] and flagged == [("appeal", 1, "bond_match")]}


def main():
    to_sim = import_to_sim()
    out = {"C1_harness_drift": c1(to_sim), "C2_bond_plus_one": c2(to_sim)}
    f = f_b01_reverse.main()
    out["C3_f_b01_reverse"] = {"generated_cases": f["generated_cases"], "passed": f["passed"],
                               "pass": f["passed"] == f["generated_cases"] == 4}
    for k, v in out.items():
        print(k, "PASS" if v["pass"] else "FAIL")
    print("C2 mutated flags:", out["C2_bond_plus_one"]["mutated_flags"])
    if "--write" in sys.argv:
        syn = out["C2_bond_plus_one"].pop("synthetic_record")
        write_json(os.path.join(ROOT, "data", "synthetic", "D1_synthetic.json"), syn)
        write_json(os.path.join(ROOT, "data", "controls", "offline_controls.json"), out)
        f_b01_reverse.main.__globals__["sys"].argv = ["x", "--write"]
        f_b01_reverse.main()
    return out


if __name__ == "__main__":
    main()
