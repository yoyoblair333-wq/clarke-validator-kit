import base64

from jury.receipts import decode_result, family_of, seats_of, tx_row, seat_model


def b64(raw):
    return base64.b64encode(raw).decode()


def test_decode_result_strings_and_idle():
    assert decode_result("ABx5ZXM=") == {"status": "return", "value": "yes"}     # seen on studionet
    assert decode_result("ABRubw==") == {"status": "return", "value": "no"}
    assert decode_result(b64(b"\x00" + bytes([7 << 3 | 4]) + b"invalid"))["value"] == "invalid"
    assert decode_result("AmlkbGU=") == {"status": "vm_error", "text": "idle"}
    assert decode_result(b64(b"\x01[EXPECTED] text must be"))["status"] == "user_error"
    assert decode_result(None) == {"status": "none"}
    assert decode_result("!!!")["status"] in ("undecodable", "other")


def test_family_of():
    assert family_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert family_of("policy:prd-deepseek-v4.1-flash-1017") == "deepseek-v4.1-flash"
    assert family_of("policy:prd-gemma-4-31b-it") == "gemma-4-31b"
    assert family_of("anthropic/claude-sonnet-5.5") == "claude-sonnet-5.5"
    assert family_of(None) is None


def test_billed_model_wins_over_configured():
    assert seat_model({"billed_models": ["x/b"], "configured_model": "x/a"}) == ("x/b", "billed")
    assert seat_model({"billed_models": [], "configured_model": "x/a"}) == ("x/a", "configured")
    assert seat_model({"billed_models": ["b", "c"], "configured_model": "a"})[1] == "configured_multi_billed"


def seat(mode, vote, model, res):
    return {"mode": mode, "vote": vote, "address": "0x" + model[-2:], "configured_model": model,
            "billed_models": [model] if vote != "idle" else [], "result": res}


YES = {"status": "return", "value": "yes"}
NO = {"status": "return", "value": "no"}
IDLE = {"status": "vm_error", "text": "idle"}

# Shape of the studionet pilot: round 0 leader says yes, 2 of 4 agree; round 1 leader says no,
# accepted with two idle seats.
TX = {"hash": "0xabc", "lifecycle": {"outcome": "accepted"},
      "fees": {"consumed": {"executionConsumed": "157300000000000", "leaderTimeunitsUsed": 6,
                            "validatorTimeunitsUsed": 59, "perRound": [{"leaderTimeunits": 3}, {"leaderTimeunits": 3}]}},
      "rounds": [
          {"consensus_round": "Leader Rotation", "monitoring": {"PENDING": 100.0},
           "leader": [seat("leader", None, "openai/gpt-6.1-sol", YES)],
           "validators": [seat("validator", "disagree", "p/m1", YES), seat("validator", "agree", "p/m2", YES),
                          seat("validator", "disagree", "p/m3", YES), seat("validator", "timeout", "p/m4", IDLE)]},
          {"consensus_round": "Accepted", "monitoring": {"ACCEPTED": 156.2},
           "leader": [seat("leader", None, "p/m1", NO)],
           "validators": [seat("validator", "idle", "p/m5", IDLE), seat("validator", "agree", "p/m3", NO),
                          seat("validator", "agree", "p/m6", NO), seat("validator", "idle", "p/m2", IDLE)]}]}
RUN = {"job": "jury|rule-1", "arm": "jury", "item": "rule-1", "tx": "0xabc"}
ITEM = {"id": "rule-1", "type": "rule", "gold": "yes"}


def test_seats_inference_from_votes():
    rows = seats_of(RUN, TX, ITEM)
    assert len(rows) == 10
    r0 = [r for r in rows if r["round"] == 0]
    assert [r["answer"] for r in r0] == ["yes", "no", "yes", "no", None]
    assert [r["inferred"] for r in r0] == [False, True, False, True, False]
    r1 = [r for r in rows if r["round"] == 1]
    assert [r["answer"] for r in r1] == ["no", None, "no", "no", None]
    assert all(r["gold"] == "yes" and r["type"] == "rule" for r in rows)


def test_tx_row_final_answer_is_last_round_leader():
    t = tx_row(RUN, TX, ITEM)
    assert t["final_answer"] == "no" and t["first_leader_answer"] == "yes"
    assert t["rounds"] == 2 and t["first_round"] == "Leader Rotation"
    assert t["t_decided_s"] == 56.2 and t["execution_consumed"] == 157300000000000


def test_undetermined_has_no_consensus_answer():
    tx = dict(TX, lifecycle={"outcome": "undetermined"})
    assert tx_row(RUN, tx, ITEM)["final_answer"] is None
