"""analyse() on a small synthetic set whose answers are known by construction."""
from jury.analyze import analyse, family_answers

ITEMS = [{"id": f"i{k}", "type": "rule" if k < 3 else "nli", "gold": "yes" if k % 2 == 0 else "no"} for k in range(6)]


GOLD = {i["id"]: i["gold"] for i in ITEMS}


def tx(item, arm, first, final, rounds=1, fee=100):
    return {"tx": f"0x{arm}{item}", "job": f"{arm}|{item}", "arm": arm, "item": item, "outcome": "accepted",
            "rounds": rounds, "first_leader_answer": first, "final_answer": final, "execution_consumed": fee,
            "t_decided_s": 10.0 if arm == "jury" else 4.0, "leader_timeunits": 3,
            "validator_timeunits": 12 if arm == "jury" else 0}


def seat(item, fam, ans, role="validator", vote="agree", inferred=False, rnd=0, arm="jury"):
    return {"item": item, "tx": f"0x{arm}{item}", "job": f"{arm}|{item}", "arm": arm, "family": fam, "answer": ans, "role": role,
            "vote": vote if role == "validator" else "leader", "inferred": inferred, "round": rnd,
            "model_source": "billed", "gold": GOLD[item]}


def build():
    gold = {i["id"]: i["gold"] for i in ITEMS}
    flip = {"yes": "no", "no": "yes"}
    txs, seats = [], []
    for i in ITEMS:
        g = gold[i["id"]]
        if i["id"] == "i1":            # leader A wrong, jury rescues with leader B
            txs.append(tx("i1", "jury", flip[g], g, rounds=2, fee=200))
            seats += [seat("i1", "A", flip[g], role="leader"), seat("i1", "B", g, vote="disagree", inferred=True),
                      seat("i1", "C", g, vote="disagree", inferred=True), seat("i1", "B", g, role="leader", rnd=1),
                      seat("i1", "C", g, rnd=1)]
        elif i["id"] == "i2":          # leader right, jury overturns
            txs.append(tx("i2", "jury", g, flip[g], rounds=2, fee=200))
            seats += [seat("i2", "A", g, role="leader"), seat("i2", "B", flip[g], vote="disagree", inferred=True),
                      seat("i2", "C", flip[g], vote="disagree", inferred=True),
                      seat("i2", "B", flip[g], role="leader", rnd=1), seat("i2", "C", flip[g], rnd=1)]
        else:
            txs.append(tx(i["id"], "jury", g, g))
            seats += [seat(i["id"], "A", g, role="leader"), seat(i["id"], "B", g), seat(i["id"], "C", g)]
    txs.append(tx("i1", "solo", flip[gold["i1"]], flip[gold["i1"]]))
    seats.append(seat("i1", "A", flip[gold["i1"]], role="leader", arm="solo"))
    return txs, seats


def test_family_answers_majority_and_inference():
    txs, seats = build()
    fa = family_answers([s for s in seats if s["arm"] == "jury"])
    assert fa["i1"]["A"]["answer"] == "yes" and fa["i1"]["B"]["answer"] == "no"      # gold of i1 is "no"
    assert fa["i1"]["B"]["n_obs"] == 2 and fa["i1"]["B"]["inferred"] == 1


def test_analyse_counts():
    txs, seats = build()
    S, rows, models = analyse(ITEMS, txs, seats)
    assert S["items"] == 6
    assert S["accuracy"]["consensus"]["k"] == 5            # all but i2
    assert S["accuracy"]["first_leader"]["k"] == 5         # all but i1
    assert S["accuracy"]["solo"]["n"] == 1 and S["accuracy"]["solo"]["k"] == 0
    p = S["paired"]["consensus_vs_first_leader"]
    assert (p["a_right_b_wrong"], p["b_right_a_wrong"]) == (1, 1) and p["mcnemar_p"] == 1.0
    rb = S["robustness"]
    assert rb["rescued_by_jury"] == 1 and rb["overturned_by_jury"] == 1 and rb["rotated"] == 2
    a = next(m for m in models if m["family"] == "A")
    assert a["items"] == 6 and a["right"] == 5             # wrong on i1 (jury and solo agree)
    assert S["cost"]["fee_unit_one_leader_only_round"] == 100
    assert abs(S["cost"]["jury_fee_mean_in_units"] - 800 / 6 / 100) < 1e-9


def test_error_correlation_against_gold():
    txs, seats = build()
    S, _, _ = analyse(ITEMS, txs, seats, min_items=5)
    ec = S["error_correlation"]
    assert (ec["validator_wrong_given_leader_wrong"]["k"], ec["validator_wrong_given_leader_wrong"]["n"]) == (0, 2)
    assert (ec["validator_wrong_given_leader_right"]["k"], ec["validator_wrong_given_leader_right"]["n"]) == (2, 10)
    assert ec["seat_error_rate_round0"]["k"] == 3 and ec["seat_error_rate_round0"]["n"] == 18
    cf = S["independent_counterfactual"]
    p = cf["mean_model_accuracy"]
    assert abs(cf["majority_of_3_if_independent"] - (3 * p * p * (1 - p) + p ** 3)) < 1e-12
