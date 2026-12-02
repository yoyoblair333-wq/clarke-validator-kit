"""Independent value-conservation sweep for genlayer-fee-distribution-simulator.

For every START->END path in TRANSACTION_GRAPH with lo..hi edges, convert it with the
simulator's own path_to_transaction_results, run process_transaction, and check
    sum(cost) == sum(earned) + sum(burned by APPEALANT)
Run from the simulator repo root:  python conservation_sweep.py 2 8
"""
import sys, time, collections, json
sys.path.insert(0, '.')
from src.fee_simulator.core.transaction_processing import process_transaction
from src.fee_simulator.core.round_labeling import label_rounds
from src.fee_simulator.core.path_to_transaction import path_to_transaction_results
from src.fee_simulator.specification.state_machine.path_analysis.path_generator import generate_all_paths
from src.fee_simulator.specification.state_machine.path_analysis.path_types import PathConstraints
from src.fee_simulator.specification.state_machine.graph import TRANSACTION_GRAPH
from src.fee_simulator.utils import generate_random_eth_address

lo, hi = int(sys.argv[1]), int(sys.argv[2])
pool = [generate_random_eth_address() for _ in range(20000)]
t0 = time.time(); n = 0; by = collections.Counter(); bad = []; errs = []
for path in generate_all_paths(TRANSACTION_GRAPH, PathConstraints(min_length=lo, max_length=hi, source_node="START", target_node="END")):
    n += 1; by[len(path) - 1] += 1
    try:
        tx, b = path_to_transaction_results(path=path, addresses=pool, sender_address=pool[-1], appealant_address=pool[-2])
        lab = label_rounds(tx)
        ev, _ = process_transaction(addresses=pool, transaction_results=tx, transaction_budget=b)
        cost = sum(e.cost for e in ev)
        earned = sum(e.earned for e in ev)
        appealant_burned = sum(e.burned for e in ev if e.role == "APPEALANT")
        if cost != earned + appealant_burned:
            bad.append((path, cost, earned, appealant_burned))
    except Exception as ex:
        errs.append((path, repr(ex)[:200]))
print(json.dumps({"edges": [lo, hi], "paths": n, "seconds": round(time.time() - t0, 1),
                  "by_edges": dict(sorted(by.items())), "conservation_failures": len(bad),
                  "exceptions": len(errs), "examples": bad[:3], "exception_examples": errs[:3]},
                 indent=1, default=str))
