"""Turn a studionet transaction (eth_getTransactionByHash) into the Labs fee simulator's inputs.

Studionet records every consensus attempt in consensus_history.consensus_results, each with the
leader's receipt, the leader's own validation receipt and every validator's receipt. We map:

  attempt outcome        -> simulator structure
  "Leader Rotation"      -> an extra Rotation inside the next normal round
  Accepted / Undetermined / Leader Timeout / Validators Timeout -> a normal Round
  "Validator ... Appeal ..." -> an appeal Round with the appeal jury's votes (+ one Appeal entry,
                            appellant = the sender)
  "Leader [Timeout] Appeal ..." -> the simulator's leader-appeal shape: an appeal Round of NA
                            entries (bookkeeping only: fresh placeholders of the appeal size, or the
                            appealed committee for a leader-timeout appeal, as path_to_transaction
                            builds it), then a normal Round with the replay's real votes. Studio
                            numbers these the same way (round 1 "leader_appeal" placeholder, round
                            2 "leader_appeal_replay").

  studio vote            -> simulator vote
  agree / disagree / timeout / deterministic_violation -> same
  idle                   -> TIMEOUT by default (Studio itself reveals IDLE to Consensus as Timeout;
                            see backend/protocol_rpc/fees.py "_fee_alignment_result"); IDLE optional
  leader                 -> ["LEADER_RECEIPT", <leader's own validation vote>] by default, or
                            ["LEADER_RECEIPT", "AGREE"] (protocol convention: the proposal is the
                            leader's implicit agree); a leader that timed out -> ["LEADER_TIMEOUT", "NA"]
"""
import collections
import os
import sys

SIM = os.environ.get("SIM") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim")


def _import_sim():
    if SIM not in sys.path:
        sys.path.insert(0, os.path.abspath(SIM))
    from src.fee_simulator.protocol.models import Appeal, Rotation, Round, TransactionRoundResults, TransactionBudget
    from src.fee_simulator.core.transaction_processing import process_transaction
    from src.fee_simulator.specification.invariants.checker import check_all_invariants
    return Appeal, Rotation, Round, TransactionRoundResults, TransactionBudget, process_transaction, check_all_invariants


VOTE = {"agree": "AGREE", "disagree": "DISAGREE", "timeout": "TIMEOUT",
        "deterministic_violation": "DETERMINISTIC_VIOLATION"}
NORMAL = {"Accepted", "Undetermined", "Leader Timeout", "Validators Timeout"}


def addr(receipt):
    return ((receipt or {}).get("node_config") or {}).get("address", "").lower()


def attempt_votes(entry, idle="TIMEOUT", leader_mode="own"):
    """Votes for one consensus attempt, leader first."""
    lr = entry.get("leader_result") or []
    lead = next((x for x in lr if x.get("mode") == "leader"), None)
    own = next((x for x in lr if x.get("mode") == "validator"), None)
    votes = {}
    timed_out = lead is not None and (
        ((lead.get("genvm_result") or {}).get("error_code") == "CONSENSUS_LEADER_EXEC_TIMEOUT")
        or entry.get("consensus_round") == "Leader Timeout")
    if lead is not None:
        if timed_out:
            votes[addr(lead)] = ["LEADER_TIMEOUT", "NA"]
        else:
            v = str((own or {}).get("vote") or "agree").lower()
            sv = VOTE.get(v, idle if v == "idle" else "DISAGREE")
            votes[addr(lead)] = ["LEADER_RECEIPT", sv if leader_mode == "own" else "AGREE"]
    for x in entry.get("validator_results") or []:
        a = addr(x)
        if a in votes:
            continue
        v = str(x.get("vote") or "").lower()
        if timed_out:
            votes[a] = "NA"
        else:
            votes[a] = VOTE.get(v, idle if v == "idle" else "DISAGREE")
    return votes


LEADER_APPEALS = {"Leader Appeal Successful", "Leader Appeal Failed",
                  "Leader Timeout Appeal Successful", "Leader Timeout Appeal Failed"}
APPEAL_SIZES = (7, 13, 25, 49, 97, 193, 385, 769)


def structure(tx, idle="TIMEOUT", leader_mode="own"):
    """[(kind, outcome, [votes per attempt])] in round order."""
    entries = (tx.get("consensus_history") or {}).get("consensus_results") or []
    rounds, pending, expanding = [], [], 0
    for e in entries:
        out = e.get("consensus_round")
        v = attempt_votes(e, idle, leader_mode)
        if out == "Leader Rotation":
            pending.append(v)
            continue
        if out in LEADER_APPEALS:
            if "Timeout" in out and rounds:
                na = {a: "NA" for a in rounds[-1][2][-1]}
            else:
                size = APPEAL_SIZES[min(expanding, len(APPEAL_SIZES) - 1)]
                na = {"0x%040x" % (0xA0 << 152 | (len(rounds) << 16) | i): "NA" for i in range(size)}
                expanding += 1
            rounds.append(("appeal", out + " (appeal bookkeeping)", [na]))
            rounds.append(("normal", out + " (replay)", pending + [v]))
        else:
            kind = "normal" if out in NORMAL else "appeal"
            if kind == "appeal":
                expanding += 1
            rounds.append((kind, out, pending + [v]))
        pending = []
    return rounds


def run(tx, idle="TIMEOUT", leader_mode="own"):
    Appeal, Rotation, Round, TRR, Budget, process_transaction, check_all_invariants = _import_sim()
    dist = (tx.get("data") or {}).get("fee_accounting", {}).get("fees_distribution") or {}
    L = int(dist.get("leaderTimeunitsAllocation", 0))
    V = int(dist.get("validatorTimeunitsAllocation", 0))
    sender = tx["from_address"].lower()
    st = structure(tx, idle, leader_mode)
    rounds = [Round(rotations=[Rotation(votes=v) for v in atts]) for _, _, atts in st]
    n_appeals = sum(1 for k, _, _ in st if k == "appeal")
    appeals = [Appeal(appealantAddress=sender) for _ in range(n_appeals)]
    funded = [int(x) for x in dist.get("rotations", [0])]
    budget = Budget(leaderTimeout=L, validatorsTimeout=V, appealRounds=n_appeals,
                    rotations=(funded + [0] * (n_appeals + 1))[: n_appeals + 1],
                    senderAddress=sender, appeals=appeals)
    addrs = list(dict.fromkeys([a for r in rounds for rot in r.rotations for a in rot.votes] + [sender]))
    events, labels = process_transaction(addrs, TRR(rounds=rounds), budget)
    try:
        check_all_invariants(events, budget, TRR(rounds=rounds), labels)
        inv = "pass"
    except Exception as e:  # noqa: BLE001
        inv = "FAIL: " + str(e)[:200]
    paid = collections.Counter()
    leader_paid = collections.Counter()
    burned = collections.Counter()
    per = collections.defaultdict(lambda: collections.Counter())
    appellant_cost = appellant_earned = sender_cost = sender_refund = 0
    for e in events:
        if e.role in ("LEADER", "VALIDATOR") and e.earned:
            paid[e.round_index] += e.earned
            per[e.round_index][e.address.lower() + ("/leader" if e.role == "LEADER" else "")] += e.earned
            if e.role == "LEADER":
                leader_paid[e.round_index] += e.earned
        if e.burned:
            burned[e.round_index] += e.burned
            per[e.round_index][e.address.lower() + "/burned"] += e.burned
        if e.role == "APPEALANT":
            appellant_cost += e.cost
            appellant_earned += e.earned
        if e.role == "SENDER":
            sender_cost += e.cost
            sender_refund += e.earned
    return {
        "L": L, "V": V, "structure": [(k, o, len(a)) for k, o, a in st],
        "labels": [str(x) for x in labels], "invariants": inv,
        "paid_by_round": dict(paid), "leader_paid_by_round": dict(leader_paid), "burned_by_round": dict(burned),
        "per_participant": {r: dict(c) for r, c in per.items()},
        "appellant_cost": appellant_cost, "appellant_earned": appellant_earned,
        "sender_cost": sender_cost, "sender_refund": sender_refund,
    }
