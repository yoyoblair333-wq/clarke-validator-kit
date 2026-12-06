"""Write repro/test_studio_fee_differential.py: one minimal reproduction per public divergence class,
in the style of Studio's tests/unit/test_studio_fees.py (literal consensus_history, fees.py calls only).

    STUDIO=... SIM=... python scripts/make_repro.py [OUT]

Each case is the shortest path of its class. The literal history, schedule and appeal admissions are
produced by the adapter and embedded verbatim, so the test needs only Studio's fee module.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adapter  # noqa: E402

POOL = [f"0x{i:040x}" for i in range(1, 2001)]
N = {"U": "LEADER_RECEIPT_UNDETERMINED", "A": "LEADER_RECEIPT_MAJORITY_AGREE", "D": "LEADER_RECEIPT_MAJORITY_DISAGREE",
     "T": "LEADER_RECEIPT_MAJORITY_TIMEOUT", "L": "LEADER_TIMEOUT",
     "VA+": "VALIDATOR_APPEAL_SUCCESSFUL", "VA-": "VALIDATOR_APPEAL_UNSUCCESSFUL",
     "LA+": "LEADER_APPEAL_SUCCESSFUL", "LA-": "LEADER_APPEAL_UNSUCCESSFUL",
     "LT+": "LEADER_APPEAL_TIMEOUT_SUCCESSFUL", "LT-": "LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL"}

# (test name, class, path, what is asserted, mode, docstring)
#   mode "studio": asserts Studio's value (the simulator is the side that differs)
#   mode "xfail" : asserts the simulator's value; strict xfail on Studio v0.123.6 (open which is normative)
CASES = [
    ("test_chained_validator_appeal_pays_2_5x_its_own_bond", "C1", "A VA- VA+",
     ("bond_payout", 1), "studio",
     "Second validator appeal after a failed one pays 2.5 x its OWN bond (2,200 -> 5,500). The fee "
     "simulator 101c31e pays 3,500 (2.5 x the first bond); that is the simulator's BR1."),
    ("test_replay_overturned_by_validator_jury_is_skipped", "C2", "D LA+ A VA+",
     ("round_amount", 2), "xfail",
     "A leader-appeal replay that a later validator jury overturns: the simulator skips the replay "
     "round (0); Studio v0.123.6 pays it (1,300) because its skip rule leaves rounds recorded under an "
     "appeal label alone."),
    ("test_leader_timeout_replay_overturned_by_validator_jury_is_skipped", "C2", "L LT+ T VA+",
     ("round_amount", 2), "xfail",
     "Same as above for a leader-timeout-appeal replay: simulator 0, Studio 750."),
    ("test_leader_appeal_replay_ending_in_validators_timeout", "C5", "U LA+ T",
     ("round_amount", 2), "xfail",
     "A leader-appeal replay that ends with a validators-timeout majority: the simulator pays 50 "
     "(LEADER_TIMEOUT_50_PERCENT); Studio pays the leader and the six timeout-aligned validators "
     "(1,300), as it does for an ordinary Validators Timeout round."),
    ("test_failed_leader_appeal_bond_when_a_later_leader_appeal_succeeds", "C6", "U LA- U LA+ A",
     ("round_amount", 2), "xfail",
     "Failed leader appeal, then a successful one: the simulator skips the failed replay and burns its "
     "2,300 bond (round pays 0); Studio pays the replay round 2,300 and distributes 2,299 of the bond "
     "to its committee, the last unit to the sender."),
    ("test_failed_leader_timeout_appeal_bond_when_a_later_one_succeeds", "C6", "L LT- L LT+ A",
     ("bond_paid_out", 0), "xfail",
     "Failed leader-timeout appeal, then a successful one: the simulator burns the 1,100 bond; Studio "
     "pays 550 to the leader and refunds 550 to the sender."),
    ("test_leader_appeal_after_chained_leader_timeout_appeals_bond", "C7", "L LT- L LT+ U LA+ A",
     ("bond_amount", 2), "studio",
     "Third appeal (a leader appeal from round 4): Studio quotes 100 + 47 x 200 = 9,500. The "
     "simulator labels this round APPEAL_VALIDATOR_SUCCESSFUL and charges 5,000."),
]


def case_data(spec):
    path = ["START"] + [N[x] for x in spec.split()] + ["END"]
    tx, budget, plan = adapter.build(path, POOL, sender=POOL[-1], appellants=[POOL[-2]])
    settled, view = adapter.run_studio(plan)
    return path, plan, view, settled


def value(view, settled, what):
    kind, idx = what
    if kind == "round_amount":
        return next(int(r["timeUnitAmount"]) for r in settled["settlement_rounds"] if int(r["round"]) == idx)
    if kind == "bond_payout":
        return int(view["bond_settlements"][idx]["payout"])
    if kind == "bond_amount":
        return int(view["bond_settlements"][idx]["amount"])
    if kind == "bond_paid_out":
        b = view["bond_settlements"][idx]
        return sum(int(b.get(k) or 0) for k in ("bondDistributed", "leaderPayout", "senderRefund"))
    raise ValueError(kind)


def sim_value(rec_path, what, view, plan):
    """The simulator's figure for the same quantity, from the differential records."""
    import gzip
    recs = os.environ.get("RECORDS", "/tmp/w88/runs/main_A2.jsonl.gz")
    for line in gzip.open(recs, "rt"):
        r = json.loads(line)
        if r["path"] == rec_path:
            kind, idx = what
            inv = {int(v): int(k) for k, v in r["map"].items()}
            if kind == "round_amount":
                return int(r["sim"]["paid"][inv[idx]])
            ar = r["appeal_rounds"]
            if kind == "bond_payout":
                lo, hi = ar[idx], (ar[idx + 1] if idx + 1 < len(ar) else len(r["sim"]["paid"]))
                return sum(int(x) for x in r["sim"]["appellant_earned"][lo:hi])
            if kind == "bond_amount":
                return int(r["sim"]["appellant_cost"][ar[idx]])
            if kind == "bond_paid_out":
                lo, hi = ar[idx], (ar[idx + 1] if idx + 1 < len(ar) else len(r["sim"]["paid"]))
                return int(r["sim"]["appellant_cost"][ar[idx]]) - sum(int(x) for x in r["sim"]["appellant_burned"][lo:hi])
    raise KeyError(rec_path)


HEADER = '''"""Minimal reproductions from research/studio-fee-differential (Studio v0.123.6 vs fee simulator 101c31e).

Written in the style of tests/unit/test_studio_fees.py so each case can be added there. Each history
is literal; only backend.protocol_rpc.fees is used. Units: leader 100 / validator 200 time units,
StudioFeePolicy() defaults. Written by scripts/make_repro.py; do not edit by hand.

Tests marked xfail(strict=True) assert the fee simulator's figure and fail on Studio v0.123.6; which
of the two Labs references is normative is an open question. Unmarked tests assert Studio's figure
where the simulator is the side that differs.
"""
import pytest

from backend.protocol_rpc.fees import (
    StudioFeePolicy,
    calculate_appeal_charge,
    create_fee_accounting,
    record_appeal_bond,
    required_fee_deposit,
    settle_fee_accounting,
)


def _settle(fees_distribution, history, admissions):
    policy = StudioFeePolicy()
    deposit = required_fee_deposit(fees_distribution, 5, policy)
    accounting = create_fee_accounting(
        fees_distribution=fees_distribution,
        num_of_validators=5,
        submitted_value=deposit,
        user_value=0,
        sender=SENDER,
        policy=policy,
    )
    for admission in admissions:
        charge = calculate_appeal_charge(
            accounting["fees_distribution"],
            current_round=admission["current_round"],
            status=admission["status"],
            leader_timeout_live_seats=admission["live_seats"],
            policy=policy,
        )
        accounting = record_appeal_bond(
            accounting,
            amount=charge["bond"] + charge["funding"],
            appealer=APPELLANT,
            current_round=admission["current_round"],
            status=admission["status"],
            leader_timeout_live_seats=admission["live_seats"],
            policy=policy,
        )
    final_round = admissions_final_round(history)
    return settle_fee_accounting(
        accounting,
        actual_final_round=final_round,
        num_of_validators=5,
        consensus_history={"consensus_results": history},
        policy=policy,
    )


def admissions_final_round(history):
    from backend.consensus.history import completed_consensus_round_index

    return completed_consensus_round_index({"consensus_results": history})


def _round_amount(settled, index):
    return next(
        r["timeUnitAmount"] for r in settled["settlement_rounds"] if r["round"] == index
    )

'''


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "repro", "test_studio_fee_differential.py")
    lines = [HEADER]
    lines.append(f'SENDER = "{POOL[-1]}"\nAPPELLANT = "{POOL[-2]}"\n\n')
    meta = []
    for name, cls, spec, what, mode, doc in CASES:
        path, plan, view, settled = case_data(spec)
        studio_v = value(view, settled, what)
        sim_v = sim_value(path, what, view, plan)
        assert studio_v != sim_v, (name, studio_v, sim_v)
        admissions = []
        for a, adm in zip(plan["appeals"], view["admissions"]):
            admissions.append({"current_round": adm["current_round"], "status": adm["status"], "live_seats": a["live_seats"]})
        hist = json.dumps(plan["history"], indent=4)
        fd = json.dumps(plan["fees_distribution"], indent=4)
        kind, idx = what
        if kind == "round_amount":
            got = f"_round_amount(settled, {idx})"
        elif kind == "bond_payout":
            got = f'settled["appeal_bond_settlements"][{idx}]["payout"]'
        elif kind == "bond_paid_out":
            got = (f'sum(settled["appeal_bond_settlements"][{idx}].get(k, 0) '
                   f'for k in ("bondDistributed", "leaderPayout", "senderRefund"))')
        else:
            got = f'settled["appeal_bond_settlements"][{idx}]["amount"]'
        expected = studio_v if mode == "studio" else sim_v
        deco = ""
        if mode == "xfail":
            deco = (f'@pytest.mark.xfail(\n    strict=True,\n    reason="{cls}: Studio v0.123.6 gives {studio_v}, '
                    f'fee simulator 101c31e gives {sim_v}",\n)\n')
        lines.append(f"{deco}def {name}():\n")
        lines.append(f'    """{cls} ({spec}). {doc}"""\n')
        lines.append("    fees_distribution = " + fd.replace("\n", "\n    ") + "\n")
        lines.append("    history = " + hist.replace("\n", "\n    ").replace("null", "None").replace("true", "True").replace("false", "False") + "\n")
        lines.append("    admissions = " + json.dumps(admissions).replace("null", "None") + "\n")
        lines.append("    settled, _refund = _settle(fees_distribution, history, admissions)\n")
        lines.append(f"    assert {got} == {expected}\n\n\n")
        meta.append({"test": name, "class": cls, "path": spec, "mode": mode, "studio": studio_v, "simulator": sim_v})
    open(out, "w").write("".join(lines).rstrip() + "\n")
    json.dump(meta, open(os.path.join(os.path.dirname(out), "cases.json"), "w"), indent=1)
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
