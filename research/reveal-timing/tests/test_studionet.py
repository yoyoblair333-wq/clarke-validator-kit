from reveal import studionet


def _tx(ends, idle):
    vals = ["0x" + format(i + 1, "040x") for i in range(5)]
    mon = {}
    for i, e in enumerate(ends):
        mon[f"COMMITTING.VALIDATOR_{i}.RUN_START"] = 1.0
        mon[f"COMMITTING.VALIDATOR_{i}.RUN_END"] = e
        if i != idle:
            mon[f"COMMITTING.VALIDATOR_{i}_END.attempt_0"] = e + 0.01
    names = ["AGREE"] * 5
    names[idle] = "IDLE"
    return {"hash": "0x1", "activator": vals[0], "last_leader": vals[0], "random_seed": "0x" + "0" * 64,
            "last_round": {"round_validators": vals, "validator_votes_name": names, "validator_votes": [1] * 5, "leader_index": "0",
                           "validator_votes_hash": ["0x" + format(i + 7, "064x") for i in range(5)]},
            "rounds": [{"monitoring": mon, "validators": []}]}


def test_idle_seat_is_identified_and_compared_with_slowest():
    r = studionet.analyse([_tx([3, 4, 9, 5, 6], idle=2), _tx([3, 4, 5, 9, 6], idle=0)])
    assert r["index_mapping_checked"] == 2 and r["index_mapping_consistent"] == 2
    assert r["idle_seats"] == 2 and r["idle_seat_was_slowest"] == 1
    assert r["duplicate_commit_hashes"] == 5    # the two fake receipts reuse the same hashes
    assert r["repeated_hashes_same_validator_and_vote"] == 5
    assert r["activator_is_leader"] == [2, 2] and r["random_seed_zero"] == 2
