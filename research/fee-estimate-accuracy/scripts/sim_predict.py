"""The Labs fee simulator's prediction for a studionet transaction.

Two predictions per transaction, both in time units (the only layer the simulator models):

  a priori      the happy path the sender budgets for: one normal round, the leader and all
                validators agree (leader + 4 validators AGREE) with the
                transaction's own leader/validator allocations
  a posteriori  the round actually played, rebuilt from consensus_history: every attempt becomes a
                Rotation (a "Leader Rotation" attempt is folded into the next normal round), studio
                votes map agree/disagree/timeout -> same, idle -> TIMEOUT, and the leader votes
                ["LEADER_RECEIPT", <its own validator vote>]. Appealed transactions are not rebuilt.

SIM points at a checkout of genlayer-fee-distribution-simulator (tested at 101c31e).
"""
import os
import sys

SIM = os.environ.get("SIM", "/tmp/labsim")
VOTE = {"agree": "AGREE", "disagree": "DISAGREE", "timeout": "TIMEOUT", "idle": "TIMEOUT",
        "deterministic_violation": "DETERMINISTIC_VIOLATION"}
NORMAL = {"Accepted", "Undetermined", "Leader Timeout", "Validators Timeout"}


def _sim():
    if SIM not in sys.path:
        sys.path.insert(0, os.path.abspath(SIM))
    from src.fee_simulator.protocol.models import Rotation, Round, TransactionRoundResults, TransactionBudget
    from src.fee_simulator.core.transaction_processing import process_transaction
    from src.fee_simulator.core.path_to_transaction import path_to_transaction_results
    from src.fee_simulator.core.round_labeling import label_rounds
    from src.fee_simulator.specification.invariants.checker import check_all_invariants
    return Rotation, Round, TransactionRoundResults, TransactionBudget, process_transaction, path_to_transaction_results, label_rounds, check_all_invariants


def _quiet(fn, *a, **k):
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


def _totals(events, sender):
    cost = sum(e.cost for e in events if e.address == sender)
    refund = sum(e.earned for e in events if e.address == sender)
    return {"sender_deposit": cost, "sender_refund": refund, "sender_net": cost - refund,
            "paid_to_nodes": sum(e.earned for e in events if e.address != sender),
            "burned": sum(e.burned for e in events), "slashed": sum(e.slashed for e in events)}


def _addrs(n):
    return ["0x" + format(i + 1, "040x") for i in range(n)]


def happy(leader_tu, validator_tu, n_validators=5):
    """All-agree single round: the leader plus n_validators-1 validators vote AGREE."""
    Rotation, Round, TRR, TB, process, p2t, label, check = _sim()
    a = _addrs(n_validators)
    sender = "0x" + "f" * 40
    votes = {a[0]: ["LEADER_RECEIPT", "AGREE"], **{x: "AGREE" for x in a[1:]}}
    tr = TRR(rounds=[Round(rotations=[Rotation(votes=votes)])])
    budget = TB(leaderTimeout=leader_tu, validatorsTimeout=validator_tu, appealRounds=0, rotations=[0],
                senderAddress=sender)
    ev, _ = _quiet(process, a + [sender], tr, budget)
    out = _totals(ev, sender)
    check(ev, budget, tr, label(tr))
    out["invariants"] = "pass"
    return out


def _addr(receipt):
    return (((receipt or {}).get("node_config") or {}).get("address") or "").lower()


def _attempt(entry):
    lr = entry.get("leader_result") or []
    lead = next((x for x in lr if x.get("mode") == "leader"), None)
    own = next((x for x in lr if x.get("mode") == "validator"), None)
    votes = {}
    if lead is not None:
        if entry.get("consensus_round") == "Leader Timeout":
            votes[_addr(lead)] = ["LEADER_TIMEOUT", "NA"]
        else:
            v = str((own or {}).get("vote") or "agree").lower()
            votes[_addr(lead)] = ["LEADER_RECEIPT", VOTE.get(v, "DISAGREE")]
    for x in entry.get("validator_results") or []:
        a = _addr(x)
        if a and a not in votes:
            votes[a] = VOTE.get(str(x.get("vote") or "").lower(), "DISAGREE")
    return votes


def rebuild(tx):
    """Return the a-posteriori prediction, or None with a reason when the tx is not rebuildable."""
    if tx.get("appealed") or any("Appeal" in str(e.get("consensus_round"))
                                 for e in (tx.get("consensus_history") or {}).get("consensus_results") or []):
        return None, "appealed: not rebuilt"
    Rotation, Round, TRR, TB, process, p2t, label, check = _sim()
    entries = (tx.get("consensus_history") or {}).get("consensus_results") or []
    rounds, pending = [], []
    for e in entries:
        v = _attempt(e)
        pending.append(Rotation(votes=v))
        if e.get("consensus_round") in NORMAL:
            rounds.append(Round(rotations=pending))
            pending = []
    if pending or not rounds:
        return None, "unterminated round"
    dist = (tx.get("data") or {}).get("fees_distribution") or {}
    L, V = int(dist.get("leaderTimeunitsAllocation", 0)), int(dist.get("validatorTimeunitsAllocation", 0))
    rot = [int(x) for x in dist.get("rotations") or [0]]
    sender = "0x" + "f" * 40
    addrs = sorted({a for r in rounds for ro in r.rotations for a in ro.votes} | {sender})
    tr = TRR(rounds=rounds)
    budget = TB(leaderTimeout=L, validatorsTimeout=V, appealRounds=0, rotations=rot[:1], senderAddress=sender)
    try:
        ev, _ = _quiet(process, addrs, tr, budget)
    except Exception as e:  # the simulator refuses some shapes; report it
        return None, "simulator error: " + str(e)[:200]
    out = _totals(ev, sender)
    try:
        check(ev, budget, tr, label(tr))
        out["invariants"] = "pass"
    except Exception as e:
        out["invariants"] = "fail: " + str(e)[:160]
    return out, "ok"
