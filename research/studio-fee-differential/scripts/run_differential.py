"""Run the differential: every frozen simulator path through the simulator and through Studio.

    STUDIO=<genlayer-studio v0.123.6> SIM=<fee simulator 101c31e> python scripts/run_differential.py VARIANT OUT.jsonl.gz

VARIANT:
  paths      : write data/paths_2_8.json (the frozen path set) and exit
  main       : the 1,472 frozen paths, one appellant address for every appeal
  funders    : every frozen path with 2+ appeals, a distinct appellant address per appeal
  replay     : the simulator's own replay-origin jury cases (replay_origin_jury_vectors(),
               round-engine-generated cases only), its 40-address pool and its funders
  br1        : the BR1 path only (for negative control NC2; run once with SIM pointing at the
               unpatched simulator and once at a copy with research/deep-appeal-paths/bug_reports/BR1_fix.diff)
No network, no database: both code bases are imported in-process.
"""
import collections
import gzip
import hashlib
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import adapter  # noqa: E402

from src.fee_simulator.core.transaction_processing import process_transaction  # noqa: E402
from src.fee_simulator.specification.state_machine.graph import TRANSACTION_GRAPH  # noqa: E402
from src.fee_simulator.specification.state_machine.path_analysis.path_generator import generate_all_paths  # noqa: E402
from src.fee_simulator.specification.state_machine.path_analysis.path_types import PathConstraints  # noqa: E402

POOL = [f"0x{i:040x}" for i in range(1, 2001)]
BR1_PATH = ["START", "LEADER_RECEIPT_MAJORITY_AGREE", "VALIDATOR_APPEAL_UNSUCCESSFUL",
            "VALIDATOR_APPEAL_SUCCESSFUL", "LEADER_RECEIPT_MAJORITY_AGREE", "END"]


def frozen_paths():
    return json.load(open(os.path.join(ROOT, "data", "paths_2_8.json")))["paths"]


def sim_summary(tx, budget, addresses):
    events, labels = process_transaction(addresses=addresses, transaction_results=tx, transaction_budget=budget)
    n = len(tx.rounds)
    paid, acost, aearn, aburn = [0] * n, [0] * n, [0] * n, [0] * n
    sender_cost = sender_earned = vburn = slashed = tcost = tearn = 0
    appellants = {a.appealantAddress.lower() for a in budget.appeals}
    net = collections.Counter({a: 0 for a in appellants})
    for e in events:
        tcost += e.cost
        tearn += e.earned
        if e.role in ("LEADER", "VALIDATOR"):
            paid[e.round_index] += e.earned
            vburn += e.burned
            slashed += e.slashed
        elif e.role == "APPEALANT":
            acost[e.round_index] += e.cost
            aearn[e.round_index] += e.earned
            aburn[e.round_index] += e.burned
            net[e.address.lower()] += e.earned - e.cost - e.burned
        elif e.role == "SENDER":
            sender_cost += e.cost
            sender_earned += e.earned
    return {"labels": [str(x) for x in labels], "paid": paid, "appellant_cost": acost, "appellant_earned": aearn,
            "appellant_burned": aburn, "sender_cost": sender_cost, "sender_earned": sender_earned,
            "validator_burned": vburn, "slashed": slashed, "appellant_net": dict(net),
            "total_cost": tcost, "total_earned": tearn, "appellant_burned_total": sum(aburn)}


MAPPING = os.environ.get("MAPPING", "registered")   # "A2" = amendment A2 (PREREG_AMENDMENTS.md)


def run_one(variant, path, addresses, sender, appellants):
    rec = {"variant": variant, "path": path, "mapping": MAPPING}
    try:
        tx, budget, plan = adapter.build(path, addresses, sender=sender, appellants=appellants, mapping=MAPPING)
    except Exception as e:  # noqa: BLE001
        rec["sim"] = {"error": f"{type(e).__name__}: {e}"[:300]}
        rec["studio"] = {"error": "not run (adapter/simulator input failed)"}
        return rec
    rec["map"] = {str(k): v for k, v in adapter.studio_logical_index(plan).items()}
    rec["appeal_rounds"] = [a["sim_round"] for a in plan["appeals"]]
    rec["history_labels"] = [e["consensus_round"] for e in plan["history"]]
    try:
        rec["sim"] = sim_summary(tx, budget, addresses)
    except Exception as e:  # noqa: BLE001
        rec["sim"] = {"error": f"{type(e).__name__}: {e}"[:300]}
    try:
        _, view = adapter.run_studio(plan)
        view.pop("fee_refund_settlements", None)
        rec["studio"] = view
    except Exception as e:  # noqa: BLE001
        rec["studio"] = {"error": f"{type(e).__name__}: {e}"[:300],
                         "where": traceback.extract_tb(e.__traceback__)[-1].lineno}
    return rec


def jobs(variant):
    if variant == "main":
        for p in frozen_paths():
            yield p, POOL, POOL[-1], [POOL[-2]]
    elif variant == "funders":
        for p in frozen_paths():
            k = sum(1 for n in p if "APPEAL" in n)
            if k >= 2:
                yield p, POOL, POOL[-1], [POOL[-2 - i] for i in range(k)]
    elif variant == "replay":
        from src.fee_simulator.core import replay_origin_jury_vectors as R
        for case in R.replay_origin_jury_vectors()["cases"]:
            if case["provenance"] != "round-engine-generated":
                continue
            p = case["sourcePath"]
            k = sum(1 for n in p if "APPEAL" in n)
            yield p, R.ADDRESSES, R.ADDRESSES[-1], [R.ADDRESSES[-2 - i] for i in range(k)]
    elif variant == "br1":
        yield BR1_PATH, POOL, POOL[-1], [POOL[-2]]
    else:
        raise SystemExit(f"unknown variant {variant}")


def main():
    variant = sys.argv[1]
    if variant == "paths":
        ps = generate_all_paths(TRANSACTION_GRAPH, PathConstraints(min_length=2, max_length=8,
                                                                    source_node="START", target_node="END"))
        blob = json.dumps(ps, separators=(",", ":"))
        out = {"source": "generate_all_paths(TRANSACTION_GRAPH, PathConstraints(2, 8, START, END)), simulator 101c31e",
               "count": len(ps), "sha256_of_compact_list": hashlib.sha256(blob.encode()).hexdigest(), "paths": ps}
        json.dump(out, open(os.path.join(ROOT, "data", "paths_2_8.json"), "w"), indent=0)
        print(len(ps), out["sha256_of_compact_list"])
        return
    out_path = sys.argv[2]
    h = hashlib.sha256()
    n = 0
    with gzip.open(out_path, "wt") as fh:
        for path, addrs, sender, appellants in jobs(variant):
            rec = run_one(variant, path, addrs, sender, appellants)
            line = json.dumps(rec, sort_keys=True, separators=(",", ":"))
            h.update(line.encode())
            fh.write(line + "\n")
            n += 1
    print(json.dumps({"variant": variant, "records": n, "sha256": h.hexdigest()}))


if __name__ == "__main__":
    main()
