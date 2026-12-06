"""Minimal reproductions from research/studio-fee-differential (Studio v0.123.6 vs fee simulator 101c31e).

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

SENDER = "0x00000000000000000000000000000000000007d0"
APPELLANT = "0x00000000000000000000000000000000000007cf"

def test_chained_validator_appeal_pays_2_5x_its_own_bond():
    """C1 (A VA- VA+). Second validator appeal after a failed one pays 2.5 x its OWN bond (2,200 -> 5,500). The fee simulator 101c31e pays 3,500 (2.5 x the first bond); that is the simulator's BR1."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 2,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Accepted",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "timeout"
                }
            ]
        },
        {
            "consensus_round": "Validator Appeal Failed",
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "disagree"
                }
            ]
        },
        {
            "consensus_round": "Validator Appeal Successful",
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000d"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000e"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000f"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000010"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000011"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000012"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000013"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000014"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000015"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000016"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000017"
                    },
                    "vote": "agree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "ACCEPTED", "live_seats": None}, {"current_round": 1, "status": "ACCEPTED", "live_seats": None}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert settled["appeal_bond_settlements"][1]["payout"] == 5500


@pytest.mark.xfail(
    strict=True,
    reason="C2: Studio v0.123.6 gives 1300, fee simulator 101c31e gives 0",
)
def test_replay_overturned_by_validator_jury_is_skipped():
    """C2 (D LA+ A VA+). A leader-appeal replay that a later validator jury overturns: the simulator skips the replay round (0); Studio v0.123.6 pays it (1,300) because its skip rule leaves rounds recorded under an appeal label alone."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 2,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Undetermined",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "agree"
                }
            ]
        },
        {
            "consensus_round": "Leader Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "disagree"
                }
            ]
        },
        {
            "consensus_round": "Validator Appeal Successful",
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000d"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000e"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000f"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000010"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000011"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000012"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000013"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000014"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000015"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000016"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000017"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000018"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000019"
                    },
                    "vote": "agree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "UNDETERMINED", "live_seats": None}, {"current_round": 2, "status": "ACCEPTED", "live_seats": None}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert _round_amount(settled, 2) == 0


@pytest.mark.xfail(
    strict=True,
    reason="C2: Studio v0.123.6 gives 750, fee simulator 101c31e gives 0",
)
def test_leader_timeout_replay_overturned_by_validator_jury_is_skipped():
    """C2 (L LT+ T VA+). Same as above for a leader-timeout-appeal replay: simulator 0, Studio 750."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 2,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Leader Timeout",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                }
            ],
            "validator_results": []
        },
        {
            "consensus_round": "Leader Timeout Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "timeout"
                }
            ]
        },
        {
            "consensus_round": "Validator Timeout Appeal Successful",
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "agree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "LEADER_TIMEOUT", "live_seats": 5}, {"current_round": 2, "status": "VALIDATORS_TIMEOUT", "live_seats": None}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert _round_amount(settled, 2) == 0


@pytest.mark.xfail(
    strict=True,
    reason="C5: Studio v0.123.6 gives 1300, fee simulator 101c31e gives 50",
)
def test_leader_appeal_replay_ending_in_validators_timeout():
    """C5 (U LA+ T). A leader-appeal replay that ends with a validators-timeout majority: the simulator pays 50 (LEADER_TIMEOUT_50_PERCENT); Studio pays the leader and the six timeout-aligned validators (1,300), as it does for an ordinary Validators Timeout round."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 1,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Undetermined",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "timeout"
                }
            ]
        },
        {
            "consensus_round": "Leader Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "disagree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "UNDETERMINED", "live_seats": None}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert _round_amount(settled, 2) == 50


@pytest.mark.xfail(
    strict=True,
    reason="C6: Studio v0.123.6 gives 2300, fee simulator 101c31e gives 0",
)
def test_failed_leader_appeal_bond_when_a_later_leader_appeal_succeeds():
    """C6 (U LA- U LA+ A). Failed leader appeal, then a successful one: the simulator skips the failed replay and burns its 2,300 bond (round pays 0); Studio pays the replay round 2,300 and distributes 2,299 of the bond to its committee, the last unit to the sender."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 2,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Undetermined",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "timeout"
                }
            ]
        },
        {
            "consensus_round": "Leader Appeal Failed",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "timeout"
                }
            ]
        },
        {
            "consensus_round": "Leader Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000d"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000e"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000f"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000010"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000011"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000012"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000013"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000014"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000015"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000016"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000017"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000018"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000019"
                    },
                    "vote": "disagree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "UNDETERMINED", "live_seats": None}, {"current_round": 2, "status": "UNDETERMINED", "live_seats": None}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert _round_amount(settled, 2) == 0


@pytest.mark.xfail(
    strict=True,
    reason="C6: Studio v0.123.6 gives 1100, fee simulator 101c31e gives 0",
)
def test_failed_leader_timeout_appeal_bond_when_a_later_one_succeeds():
    """C6 (L LT- L LT+ A). Failed leader-timeout appeal, then a successful one: the simulator burns the 1,100 bond; Studio pays 550 to the leader and refunds 550 to the sender."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 2,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Leader Timeout",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                }
            ],
            "validator_results": []
        },
        {
            "consensus_round": "Leader Timeout Appeal Failed",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    }
                }
            ],
            "validator_results": []
        },
        {
            "consensus_round": "Leader Timeout Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "disagree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "LEADER_TIMEOUT", "live_seats": 5}, {"current_round": 2, "status": "LEADER_TIMEOUT", "live_seats": 4}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert sum(settled["appeal_bond_settlements"][0].get(k, 0) for k in ("bondDistributed", "leaderPayout", "senderRefund")) == 0


def test_leader_appeal_after_chained_leader_timeout_appeals_bond():
    """C7 (L LT- L LT+ U LA+ A). Third appeal (a leader appeal from round 4): Studio quotes 100 + 47 x 200 = 9,500. The simulator labels this round APPEAL_VALIDATOR_SUCCESSFUL and charges 5,000."""
    fees_distribution = {
        "leaderTimeunitsAllocation": 100,
        "validatorTimeunitsAllocation": 200,
        "appealRounds": 3,
        "executionBudgetPerRound": 0,
        "executionConsumed": 0,
        "totalMessageFees": 0,
        "rotations": [
            0,
            0,
            0,
            0
        ],
        "maxPriceGenPerTimeUnit": 0,
        "storageFeeMaxGasPrice": 0,
        "receiptFeeMaxGasPrice": 0
    }
    history = [
        {
            "consensus_round": "Leader Timeout",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000001"
                    }
                }
            ],
            "validator_results": []
        },
        {
            "consensus_round": "Leader Timeout Appeal Failed",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000002"
                    }
                }
            ],
            "validator_results": []
        },
        {
            "consensus_round": "Leader Timeout Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000003"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "timeout"
                }
            ]
        },
        {
            "consensus_round": "Leader Appeal Successful",
            "leader_result": [
                {
                    "mode": "leader",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    }
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000004"
                    },
                    "vote": "agree"
                }
            ],
            "validator_results": [
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000005"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000006"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000007"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000008"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x0000000000000000000000000000000000000009"
                    },
                    "vote": "agree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000a"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000b"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000c"
                    },
                    "vote": "disagree"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000d"
                    },
                    "vote": "timeout"
                },
                {
                    "mode": "validator",
                    "node_config": {
                        "address": "0x000000000000000000000000000000000000000e"
                    },
                    "vote": "disagree"
                }
            ]
        }
    ]
    admissions = [{"current_round": 0, "status": "LEADER_TIMEOUT", "live_seats": 5}, {"current_round": 2, "status": "LEADER_TIMEOUT", "live_seats": 4}, {"current_round": 4, "status": "UNDETERMINED", "live_seats": None}]
    settled, _refund = _settle(fees_distribution, history, admissions)
    assert settled["appeal_bond_settlements"][2]["amount"] == 9500
