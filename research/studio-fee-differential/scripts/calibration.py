"""Calibration gate: run BEFORE any simulator-vs-Studio comparison counts.

Part A runs Studio's own four simulator-named tests from tests/unit/test_studio_fees.py, extracted
verbatim by AST (with the file's `_fees_distribution` helper), in-process against fees.py.
Part B checks that the ADAPTER reproduces the same vectors when it is driven the way the
differential drives it (simulator path in, Studio settlement out):

  B1  test :5935  path START>LEADER_TIMEOUT>END settles 50 paid / 1050 refunded with the same
                  settlement_rounds record;
  B2  test :9538  the adapter's leader-timeout admission quotes 1100, and 3300 with two funded
                  replacement rotations (via a path, through record_appeal_bond);
  B3  test :9555  all 27 fixture quotes through the adapter's status mapping + admission quote;
  B4  test :9665  a successful appeal through the adapter with bond 10**30+1 pays bond*5//2.

Writes results/calibration.json. Exit 1 if anything fails.

    STUDIO=/tmp/w88/studio SIM=/tmp/w88/sim python scripts/calibration.py
"""
import ast
import json
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adapter  # noqa: E402
from adapter import F  # noqa: E402

ROOT = os.path.dirname(HERE)
TEST_FILE = os.path.join(adapter.STUDIO, "tests", "unit", "test_studio_fees.py")
FIXTURE = os.path.join(adapter.STUDIO, "tests", "fixtures", "fee_simulator_appeal_quotes.json")
TESTS = ["test_leader_timeout_settlement_matches_fee_simulator_50_paid_1050_refunded",
         "test_leader_timeout_bond_matches_fee_simulator_configured_round_vector",
         "test_all_shared_simulator_consensus_appeal_quote_signatures",
         "test_successful_appeal_return_matches_fee_simulator_exact_integer_math"]
POOL = [f"0x{i:040x}" for i in range(1, 2001)]


def part_a():
    tree = ast.parse(open(TEST_FILE).read())
    want = set(TESTS) | {"_fees_distribution"}
    nodes = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in want}
    out = []
    ns = {name: getattr(F, name) for name in dir(F) if not name.startswith("__")}
    ns.update({"json": json, "Path": Path, "__file__": TEST_FILE})
    exec(compile(ast.Module(body=[nodes["_fees_distribution"]], type_ignores=[]), TEST_FILE, "exec"), ns)
    for name in TESTS:
        node = nodes[name]
        exec(compile(ast.Module(body=[node], type_ignores=[]), TEST_FILE, "exec"), ns)
        try:
            ns[name]()
            out.append({"test": name, "line": node.lineno, "result": "pass"})
        except Exception as e:  # noqa: BLE001
            out.append({"test": name, "line": node.lineno, "result": f"FAIL {type(e).__name__}: {e}"[:300]})
    return out


def part_b():
    res = []
    # B1
    _, _, plan = adapter.build(["START", "LEADER_TIMEOUT", "END"], POOL, sender=POOL[-1], appellants=[POOL[-2]])
    settled, view = adapter.run_studio(plan)
    expected_rounds = [{"round": 0, "outcome": "Leader Timeout", "rule": "leader_timeout", "rotations": 0, "timeUnitAmount": 50}]
    ok = (view["deposit"] == 1100 and settled["primary_fee_spent"] == 50 and view["refund"] == 1050
          and settled["settlement_rounds"] == expected_rounds)
    res.append({"check": "B1 adapter: leader timeout settles 50 paid / 1050 refunded (test :5935)", "ok": ok,
                "got": {"deposit": view["deposit"], "spent": settled["primary_fee_spent"], "refund": view["refund"]}})
    # B2
    path = ["START", "LEADER_TIMEOUT", "LEADER_APPEAL_TIMEOUT_SUCCESSFUL", "LEADER_RECEIPT_MAJORITY_AGREE", "END"]
    _, _, plan = adapter.build(path, POOL, sender=POOL[-1], appellants=[POOL[-2]])
    _, view = adapter.run_studio(plan)
    b_plain = view["admissions"][0]["bond"]
    plan2 = json.loads(json.dumps(plan))
    plan2["sim_to_entry"] = plan["sim_to_entry"]
    plan2["replay_status"] = plan["replay_status"]
    plan2["fees_distribution"]["rotations"] = [0, 2]
    _, view2 = adapter.run_studio(plan2)
    b_rot = view2["admissions"][0]["bond"]
    res.append({"check": "B2 adapter: leader-timeout admission bond 1100, and 3300 with 2 funded rotations (test :9538)",
                "ok": b_plain == 1100 and b_rot == 3300, "got": [b_plain, b_rot]})
    # B3
    fixture = json.load(open(FIXTURE))
    label_of = {"Accepted": "Accepted", "LeaderTimeout": "Leader Timeout", "Undetermined": "Undetermined",
                "ValidatorsTimeout": "Validators Timeout"}
    bad = []
    for q in fixture["quotes"]:
        current_round = int(q["quote_round_index"])
        rotation_index = current_round // 2 + 1
        rotations = [0] * (rotation_index + 1)
        rotations[rotation_index] = int(q["rotations_value"])
        fd = {"leaderTimeunitsAllocation": int(q["leader_unit"]), "validatorTimeunitsAllocation": int(q["validator_unit"]),
              "appealRounds": len(rotations) - 1, "executionBudgetPerRound": 0, "executionConsumed": 0,
              "totalMessageFees": 0, "rotations": rotations, "maxPriceGenPerTimeUnit": 0,
              "storageFeeMaxGasPrice": 0, "receiptFeeMaxGasPrice": 0}
        status = adapter.STATUS_OF_LABEL[label_of[q["source_status"]]]
        live = int(q["committee_size"]) if status == "LEADER_TIMEOUT" else None
        got = int(adapter.admission_charge(fd, current_round, status, live)["bond"])
        if got != int(q["expected_bond"]):
            bad.append({"quote": q, "got": got})
    res.append({"check": f"B3 adapter: {len(fixture['quotes'])} fixture quotes through the adapter's status mapping (test :9555)",
                "ok": not bad and len(fixture["quotes"]) == 27, "got": {"n": len(fixture["quotes"]), "mismatches": bad}})
    # B4
    path = ["START", "LEADER_RECEIPT_UNDETERMINED", "LEADER_APPEAL_SUCCESSFUL", "LEADER_RECEIPT_MAJORITY_AGREE", "END"]
    bond_target = 10**30 + 1
    _, _, plan = adapter.build(path, POOL, sender=POOL[-1], appellants=[POOL[-2]],
                               leader_timeout=bond_target - 11, validators_timeout=1)
    _, view = adapter.run_studio(plan)
    bs = view["bond_settlements"][0]
    res.append({"check": "B4 adapter: successful appeal with bond 10**30+1 pays bond*5//2 (test :9665)",
                "ok": bs["amount"] == bond_target and bs["payout"] == bond_target * 5 // 2 and bs["status"] == "successful",
                "got": {"amount": str(bs["amount"]), "payout": str(bs["payout"])}})
    return res


def main():
    a = part_a()
    b = part_b()
    passed = all(x["result"] == "pass" for x in a) and all(x["ok"] for x in b)
    out = {"studio_tests": a, "adapter_vectors": b, "gate": "PASS" if passed else "FAIL"}
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "results", "calibration.json"), "w"), indent=1)
    for x in a:
        print(f"  Studio test {x['test']} (:{x['line']}): {x['result']}")
    for x in b:
        print(f"  {'PASS' if x['ok'] else 'FAIL'} {x['check']}  {json.dumps(x['got'])[:160]}")
    print("calibration gate:", out["gate"])
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
