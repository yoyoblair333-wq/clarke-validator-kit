"""Shared paths and helpers. No network, no keys."""
import hashlib
import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(ROOT))
TO_SIM = os.path.join(KIT, "research", "gas-simulator-scenarios", "scripts", "to_sim.py")
SIM = os.environ.get("SIM") or os.path.join(ROOT, "sim")


def sha256_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def import_to_sim():
    """Load research/gas-simulator-scenarios/scripts/to_sim.py unchanged (by path), pointed at SIM."""
    os.environ["SIM"] = SIM
    spec = importlib.util.spec_from_file_location("to_sim", TO_SIM)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.SIM = SIM
    return mod


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
        f.write("\n")


def sim_events(rec, to_sim, leader_mode="own"):
    """The simulator FeeEvents for a record, built exactly as to_sim.run builds its inputs
    (same structure, same budget), so per-round and per-appeal amounts can be read."""
    Appeal, Rotation, Round, TRR, Budget, process_transaction, _ = to_sim._import_sim()
    dist = (rec.get("data") or {}).get("fee_accounting", {}).get("fees_distribution") or {}
    st = to_sim.structure(rec, "TIMEOUT", leader_mode)
    rounds = [Round(rotations=[Rotation(votes=v) for v in atts]) for _, _, atts in st]
    n = sum(1 for k, _, _ in st if k == "appeal")
    sender = rec["from_address"].lower()
    funded = [int(x) for x in dist.get("rotations", [0])]
    budget = Budget(leaderTimeout=int(dist.get("leaderTimeunitsAllocation", 0)),
                    validatorsTimeout=int(dist.get("validatorTimeunitsAllocation", 0)), appealRounds=n,
                    rotations=(funded + [0] * (n + 1))[: n + 1], senderAddress=sender,
                    appeals=[Appeal(appealantAddress=sender) for _ in range(n)])
    addrs = list(dict.fromkeys([a for r in rounds for rot in r.rotations for a in rot.votes] + [sender]))
    events, labels = process_transaction(addrs, TRR(rounds=rounds), budget)
    return events, labels, st


def appeal_rounds(events):
    """{round_index: (bond, payout)} from the simulator's APPEALANT events."""
    out = {}
    for e in events:
        if e.role == "APPEALANT":
            b, p = out.get(e.round_index, (0, 0))
            out[e.round_index] = (b + int(e.cost or 0), p + int(e.earned or 0))
    return dict(sorted(out.items()))
