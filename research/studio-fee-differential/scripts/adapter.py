"""Simulator path -> Studio fee-settlement inputs (the adapter).

One simulator path (a list of TRANSACTION_GRAPH node names, START ... END) is first expanded by the
simulator's own `path_to_transaction_results` into rounds and votes. This module turns those rounds
into the three things Studio v0.123.6 `backend/protocol_rpc/fees.py` settles from:

  1. a fees_distribution (the sender's funded schedule),
  2. one `record_appeal_bond` call per appeal, in order, with the round and status that Studio's
     admission path (`endpoints.py:2186` `_current_fee_round`, `:2136` status) would pass, and
  3. a compact `consensus_history` (one entry per completed round, the shape written by
     `UpdateConsensusHistoryEffect` in `backend/consensus/decisions.py`).

Nothing here talks to a network or a database. Both code bases are imported in-process.

MAPPING TABLE (frozen in PREREG.md; simulator node -> Studio `consensus_round` value, with the Studio
line that defines that record shape):

  normal rounds
    LEADER_RECEIPT_MAJORITY_AGREE     -> "Accepted"            decisions.py:356 (decide_accepted, not appealed)
    LEADER_RECEIPT_UNDETERMINED       -> "Undetermined"        decisions.py:91  (decide_undetermined)
    LEADER_RECEIPT_MAJORITY_DISAGREE  -> "Undetermined"        decisions.py:91  (Studio has no separate
                                                                disagree status; with no funded rotation a
                                                                disagree majority ends Undetermined)
    LEADER_RECEIPT_MAJORITY_TIMEOUT   -> "Validators Timeout"  decisions.py:256 (decide_validators_timeout)
    LEADER_TIMEOUT                    -> "Leader Timeout"      decisions.py:177 (decide_leader_timeout;
                                                                validation_results=[])
  validator appeals (one history entry carrying the jury's receipts, leader_receipt None)
    VALIDATOR_APPEAL_SUCCESSFUL   after Accepted            -> "Validator Appeal Successful"          decisions.py:634
    VALIDATOR_APPEAL_SUCCESSFUL   after Validators Timeout  -> "Validator Timeout Appeal Successful"  decisions.py:636
    VALIDATOR_APPEAL_UNSUCCESSFUL after Accepted            -> "Validator Appeal Failed"              decisions.py:359
    VALIDATOR_APPEAL_UNSUCCESSFUL after Validators Timeout  -> "Validators Timeout Appeal Failed"     decisions.py:252
  leader appeals (Studio compacts the appeal round and its replay into ONE entry carrying the
  replay's receipts; history.py:21-27, numbered previous+2 by history.py:232)
    LEADER_APPEAL_SUCCESSFUL + replay node         -> "Leader Appeal Successful"          decisions.py:168/246/350
    LEADER_APPEAL_UNSUCCESSFUL + replay node       -> "Leader Appeal Failed"              decisions.py:87
    LEADER_APPEAL_TIMEOUT_SUCCESSFUL + replay node -> "Leader Timeout Appeal Successful"  fees.py:1013 (fee-module label;
                                                       the state machine itself writes "Accepted",
                                                       decisions.py:356, and returns this value, :473)
    LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL + LEADER_TIMEOUT -> "Leader Timeout Appeal Failed" decisions.py:174

  votes (simulator -> Studio receipt `vote`): AGREE->agree, DISAGREE->disagree, TIMEOUT->timeout,
  IDLE->idle, DETERMINISTIC_VIOLATION->deterministic_violation; NA -> no receipt. The leader
  (["LEADER_RECEIPT", v]) becomes a mode=leader receipt plus its own mode=validator receipt with v,
  both in leader_result, as Studio stores them. ["LEADER_TIMEOUT", ...] becomes a mode=leader
  receipt only.

  schedule: leaderTimeunitsAllocation = budget.leaderTimeout, validatorTimeunitsAllocation =
  budget.validatorsTimeout, appealRounds = budget.appealRounds, rotations = zeros (the simulator's
  generated paths fund no rotation), every other field 0; StudioFeePolicy() defaults (price 0 =
  raw time units, overlay 0). Deposit = required_fee_deposit(...) for 5 initial validators.

  appeal admission: amount = bond + funding from calculate_appeal_charge (exact, no surplus);
  current_round = completed_consensus_round_index(history so far); status = the status of the
  latest decision (ACCEPTED / UNDETERMINED / LEADER_TIMEOUT / VALIDATORS_TIMEOUT, from the latest
  entry's label; after a leader appeal, the status of its replay -- amendment A1);
  appealer = the simulator's appellant for that appeal; pool-dependent arguments
  (terminal_committee_upper_bound, available_appeal_validators) left None (the simulator's pool is
  unbounded); leader_timeout_live_seats = the size of the timed-out committee.
"""
from __future__ import annotations

import copy
import os
import sys

STUDIO = os.environ.get("STUDIO", "/tmp/w88/studio")
SIM = os.environ.get("SIM", "/tmp/w88/sim")
for _p in (STUDIO, SIM):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.consensus.history import completed_consensus_round_index, logical_fee_round_entries  # noqa: E402
from backend.protocol_rpc import fees as F  # noqa: E402
from src.fee_simulator.core.path_to_transaction import path_to_transaction_results  # noqa: E402

VOTE = {"AGREE": "agree", "DISAGREE": "disagree", "TIMEOUT": "timeout", "IDLE": "idle",
        "DETERMINISTIC_VIOLATION": "deterministic_violation"}

NORMAL_LABEL = {
    "LEADER_RECEIPT_MAJORITY_AGREE": "Accepted",
    "LEADER_RECEIPT_UNDETERMINED": "Undetermined",
    "LEADER_RECEIPT_MAJORITY_DISAGREE": "Undetermined",
    "LEADER_RECEIPT_MAJORITY_TIMEOUT": "Validators Timeout",
    "LEADER_TIMEOUT": "Leader Timeout",
}
LEADER_APPEAL_LABEL = {
    "LEADER_APPEAL_SUCCESSFUL": "Leader Appeal Successful",
    "LEADER_APPEAL_UNSUCCESSFUL": "Leader Appeal Failed",
    "LEADER_APPEAL_TIMEOUT_SUCCESSFUL": "Leader Timeout Appeal Successful",
    "LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL": "Leader Timeout Appeal Failed",
}
STATUS_OF_LABEL = {
    "Accepted": "ACCEPTED", "Validator Appeal Failed": "ACCEPTED",
    "Undetermined": "UNDETERMINED", "Leader Appeal Failed": "UNDETERMINED",
    "Leader Timeout": "LEADER_TIMEOUT", "Leader Timeout Appeal Failed": "LEADER_TIMEOUT",
    "Validators Timeout": "VALIDATORS_TIMEOUT", "Validators Timeout Appeal Failed": "VALIDATORS_TIMEOUT",
}


def _receipt(address, mode, vote=None):
    r = {"mode": mode, "node_config": {"address": address}}
    if vote is not None:
        r["vote"] = vote
    return r


def _entry(label, votes, *, with_leader=True):
    """One Studio history entry from one simulator rotation's vote dict (leader first)."""
    leader_result, validator_results = [], []
    for address, v in votes.items():
        if isinstance(v, list) and v[0] == "LEADER_RECEIPT":
            if with_leader:
                leader_result.append(_receipt(address, "leader"))
                leader_result.append(_receipt(address, "validator", VOTE[v[1]]))
            else:  # an appeal-jury entry never carries a leader (decisions.py: leader_receipt=None)
                validator_results.append(_receipt(address, "validator", VOTE[v[1]]))
        elif isinstance(v, list) and v[0] == "LEADER_TIMEOUT":
            leader_result.append(_receipt(address, "leader"))
        elif v == "NA":
            continue
        else:
            validator_results.append(_receipt(address, "validator", VOTE[v]))
    e = {"consensus_round": label}
    if leader_result:
        e["leader_result"] = leader_result
    e["validator_results"] = validator_results
    return e


def _rotation_entries(round_obj, final_label):
    """Leader Rotation events for prior rotations, then the final entry."""
    out = []
    for rot in round_obj.rotations[:-1]:
        out.append(_entry("Leader Rotation", rot.votes))
    out.append(_entry(final_label, round_obj.rotations[-1].votes))
    return out


def build(path, addresses, *, sender, appellants, leader_timeout=100, validators_timeout=200,
          sim_kwargs=None, mapping="registered"):
    """Return (sim_tx, sim_budget, studio_plan). studio_plan carries everything Studio needs."""
    sim_kwargs = dict(sim_kwargs or {})
    tx, budget = path_to_transaction_results(path=path, addresses=addresses, sender_address=sender,
                                             appealant_address=appellants[0],
                                             leader_timeout=leader_timeout,
                                             validators_timeout=validators_timeout, **sim_kwargs)
    if len(appellants) > 1:
        from src.fee_simulator.protocol.models import Appeal
        budget = budget.model_copy(update={"appeals": [Appeal(appealantAddress=appellants[min(i, len(appellants) - 1)])
                                                       for i in range(len(budget.appeals))]})
    nodes = path[1:-1]
    assert len(nodes) == len(tx.rounds)
    history = []          # Studio consensus_results, in order
    appeals = []          # (history_len_before, sim_round_index, appeal_ordinal, live_seats)
    sim_to_entry = {}     # sim round index -> index into history of its Studio entry (or None for a placeholder)
    i, ordinal, last_normal_label = 0, 0, None
    replay_status = {}    # history index of a leader-appeal entry -> status of its replay (A1)
    while i < len(nodes):
        node = nodes[i]
        rnd = tx.rounds[i]
        if node in NORMAL_LABEL:
            label = NORMAL_LABEL[node]
            history.extend(_rotation_entries(rnd, label))
            sim_to_entry[i] = len(history) - 1
            last_normal_label = label
            i += 1
        elif node.startswith("VALIDATOR_APPEAL"):
            ok = node == "VALIDATOR_APPEAL_SUCCESSFUL"
            after_timeout = last_normal_label == "Validators Timeout"
            if ok:
                label = "Validator Timeout Appeal Successful" if after_timeout else "Validator Appeal Successful"
            else:
                label = "Validators Timeout Appeal Failed" if after_timeout else "Validator Appeal Failed"
            appeals.append({"history_len": len(history), "sim_round": i, "ordinal": ordinal, "live_seats": None})
            ordinal += 1
            history.append(_entry(label, rnd.rotations[-1].votes, with_leader=False))
            sim_to_entry[i] = len(history) - 1
            i += 1
        elif node in LEADER_APPEAL_LABEL:
            label = LEADER_APPEAL_LABEL[node]
            if (mapping == "A2" and node == "LEADER_APPEAL_SUCCESSFUL"
                    and nodes[i + 1] == "LEADER_RECEIPT_MAJORITY_DISAGREE"):
                # Amendment A2: a replay that ends in a disagree majority is Undetermined in
                # Studio (decisions.py:87 -> "Leader Appeal Failed"), and the simulator's own
                # round labeling also calls it APPEAL_LEADER_UNSUCCESSFUL.
                label = "Leader Appeal Failed"
            live = None
            if node.startswith("LEADER_APPEAL_TIMEOUT"):
                live = len(tx.rounds[i - 1].rotations[-1].votes) if i > 0 else 0
            appeals.append({"history_len": len(history), "sim_round": i, "ordinal": ordinal, "live_seats": live})
            ordinal += 1
            replay = tx.rounds[i + 1]
            history.extend(_rotation_entries(replay, label))
            replay_status[len(history) - 1] = STATUS_OF_LABEL[NORMAL_LABEL[nodes[i + 1]]]
            sim_to_entry[i] = None              # the appeal bookkeeping round (Studio: leader_appeal placeholder)
            sim_to_entry[i + 1] = len(history) - 1
            replay_node = nodes[i + 1]
            last_normal_label = NORMAL_LABEL.get(replay_node, last_normal_label)
            i += 2
        else:
            raise ValueError(f"unmapped node {node}")
    fees_distribution = {
        "leaderTimeunitsAllocation": int(budget.leaderTimeout),
        "validatorTimeunitsAllocation": int(budget.validatorsTimeout),
        "appealRounds": int(budget.appealRounds),
        "executionBudgetPerRound": 0, "executionConsumed": 0, "totalMessageFees": 0,
        "rotations": [0] * (int(budget.appealRounds) + 1),
        "maxPriceGenPerTimeUnit": 0, "storageFeeMaxGasPrice": 0, "receiptFeeMaxGasPrice": 0,
    }
    plan = {"fees_distribution": fees_distribution, "history": history, "appeals": appeals,
            "sim_to_entry": sim_to_entry, "replay_status": replay_status, "sender": sender,
            "appellants": [a.appealantAddress for a in budget.appeals]}
    return tx, budget, plan


def studio_logical_index(plan):
    """Studio logical round for every sim round index (placeholder = replay round - 1)."""
    hist = {"consensus_results": plan["history"]}
    by_entry = {}
    completed = [k for k, e in enumerate(plan["history"]) if e["consensus_round"] not in ("Leader Rotation", "Leader Rotation Appeal")]
    logical = [r for r, _ in logical_fee_round_entries(hist)]
    for k, r in zip(completed, logical):
        by_entry[k] = r
    out = {}
    for s, k in plan["sim_to_entry"].items():
        if k is not None:
            out[s] = by_entry[k]
    for s, k in plan["sim_to_entry"].items():
        if k is None:
            out[s] = out[s + 1] - 1
    return out


def admission_charge(fees_distribution, current_round, status, live_seats=None, policy=None):
    """The quote Studio's admission computes (endpoints.py:2762 -> fees.py calculate_appeal_charge)."""
    return F.calculate_appeal_charge(fees_distribution, current_round=current_round, status=status,
                                     leader_timeout_live_seats=live_seats, policy=policy or F.StudioFeePolicy())


def run_studio(plan, *, num_of_validators=5, policy=None):
    """Settle the plan in Studio's fee module. Returns the settled accounting and a compact view."""
    policy = policy or F.StudioFeePolicy()
    fd = plan["fees_distribution"]
    deposit = F.required_fee_deposit(fd, num_of_validators, policy)
    acc = F.create_fee_accounting(fees_distribution=fd, num_of_validators=num_of_validators,
                                  submitted_value=deposit, user_value=0, sender=plan["sender"], policy=policy)
    admissions = []
    for a in plan["appeals"]:
        partial = {"consensus_results": copy.deepcopy(plan["history"][: a["history_len"]])}
        completed = [e for e in partial["consensus_results"] if e["consensus_round"] not in ("Leader Rotation", "Leader Rotation Appeal")]
        last_index = max(k for k, e in enumerate(plan["history"][: a["history_len"]])
                         if e["consensus_round"] not in ("Leader Rotation", "Leader Rotation Appeal"))
        # A1: after a leader appeal the decision's status is its replay's status
        status = plan["replay_status"].get(last_index) or STATUS_OF_LABEL[completed[-1]["consensus_round"]]
        current_round = completed_consensus_round_index(partial)
        charge = admission_charge(acc["fees_distribution"], current_round, status, a["live_seats"], policy)
        amount = int(charge["bond"]) + int(charge["funding"])
        acc = F.record_appeal_bond(acc, amount=amount, appealer=plan["appellants"][a["ordinal"]],
                                   current_round=current_round, status=status,
                                   leader_timeout_live_seats=a["live_seats"], policy=policy)
        admissions.append({"current_round": current_round, "status": status, "bond": int(charge["bond"]),
                           "funding": int(charge["funding"]), "extendsSchedule": bool(charge["extendsSchedule"])})
    hist = {"consensus_results": copy.deepcopy(plan["history"])}
    final_round = completed_consensus_round_index(hist)
    settled, refund = F.settle_fee_accounting(acc, actual_final_round=final_round,
                                              num_of_validators=num_of_validators, consensus_history=hist,
                                              policy=policy)
    view = {
        "deposit": int(deposit),
        "admissions": admissions,
        "final_round": final_round,
        "settlement_rounds": [{k: r[k] for k in ("round", "outcome", "rule", "timeUnitAmount")}
                              for r in settled.get("settlement_rounds") or []],
        "bond_settlements": [{k: b.get(k) for k in ("appealer", "amount", "round", "status", "payout", "outcomeRound",
                                                     "outcome", "distribution", "bondDistributed", "leaderPayout",
                                                     "senderRefund") if b.get(k) is not None}
                             for b in settled.get("appeal_bond_settlements") or []],
        "primary_fee_spent": int(settled["primary_fee_spent"]),
        "appeal_profit_spent": int(settled.get("appeal_profit_spent", 0)),
        "appeal_funding_total": int(settled.get("appeal_funding_total", 0) or 0),
        "refund": int(refund),
        "appeal_bond_sender_refunded": int(settled.get("appeal_bond_sender_refunded", 0)),
        "fee_refund_settlements": settled.get("fee_refund_settlements"),
    }
    return settled, view
