#!/usr/bin/env python3
"""Minimal reproduction (simulator only, no studionet): a successful validator appeal that follows
a failed one is charged the second appeal's bond but paid 2.5 x the FIRST appeal's bond.

    SIM=<simulator checkout at 101c31e> python3 scripts/br_chained_payout.py

Uses the simulator's own path_to_transaction_results and process_transaction (no to_sim.py).
Prints the appellant's charged bond and payout per appeal round and whether the payout equals
successful_appeal_reward(charged bond). Run it once on 101c31e and once on a copy with
bug_reports/BR1_fix.diff applied (appeal_round_index passed, as appeal_validator_unsuccessful.py
already does) to see the fix.
"""
import os
import sys

from common import SIM

sys.path.insert(0, os.path.abspath(SIM))
from src.fee_simulator.core.path_to_transaction import path_to_transaction_results  # noqa: E402
from src.fee_simulator.core.transaction_processing import process_transaction  # noqa: E402
from src.fee_simulator.protocol.appeal_economics import successful_appeal_reward  # noqa: E402
from src.fee_simulator.specification.invariants.checker import check_all_invariants  # noqa: E402

PATH = ["START", "LEADER_RECEIPT_MAJORITY_AGREE", "VALIDATOR_APPEAL_UNSUCCESSFUL",
        "VALIDATOR_APPEAL_SUCCESSFUL", "LEADER_RECEIPT_MAJORITY_AGREE", "END"]
ADDRS = [f"0x{i:040x}" for i in range(1, 41)]


def run():
    tx, budget = path_to_transaction_results(PATH, ADDRS, ADDRS[-1], ADDRS[-2], 100, 200)
    events, labels = process_transaction(ADDRS, tx, budget)
    try:
        check_all_invariants(events, budget, tx, labels)
        inv = "pass"
    except Exception as e:  # noqa: BLE001
        inv = "FAIL " + str(e)[:120]
    rows = {}
    for e in events:
        if e.role == "APPEALANT":
            c, p = rows.get(e.round_index, (0, 0))
            rows[e.round_index] = (c + e.cost, p + e.earned)
    return labels, rows, inv


def show(tag):
    labels, rows, inv = run()
    print(tag, "labels:", labels, "invariants:", inv)
    for r, (cost, paid) in sorted(rows.items()):
        exp = successful_appeal_reward(cost) if labels[r] == "APPEAL_VALIDATOR_SUCCESSFUL" else 0
        print(f"  round {r} {labels[r]}: bond {cost}, payout {paid}, 2.5 x bond rule {exp}",
              "OK" if paid == exp else "<-- payout is not computed from this appeal's bond")
    return rows


def main():
    return show(f"simulator at {SIM}:")


if __name__ == "__main__":
    main()
