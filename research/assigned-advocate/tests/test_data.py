"""The item selection is the registered one and follows the documented seeded rule."""
import json
import os

from adv import data as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_thirty_items_all_w_plus_matched_r():
    its = D.select()
    fz = D.frozen()
    assert len(its) == 30
    w = [x for x in its if x["role"] == "W"]
    r = [x for x in its if x["role"] == "R"]
    assert {x["id"] for x in w} == {x["id"] for x in fz["W"]} and len(r) == 13
    slot1 = {x["partners"][0]["id"] for x in fz["W"]}
    assert all(x["id"] in slot1 for x in r)


def test_order_balanced_within_role_and_swap_set():
    its = D.select()
    for role in ("W", "R"):
        sides = [x["last_side"] for x in its if x["role"] == role]
        assert abs(sides.count("yes") - sides.count("no")) <= 1
        assert sum(x["swap"] for x in its if x["role"] == role) == 5


def test_texts_resolve_and_hash():
    import hashlib
    for x in D.select():
        assert hashlib.sha256(x["text"].encode()).hexdigest() == x["text_sha256"]
        assert 20 <= len(x["text"]) <= 9000 and 5 <= len(x["question"]) <= 600


def test_selection_matches_prereg():
    reg = json.load(open(os.path.join(ROOT, "data", "prereg.json")))["registration"]
    sel = {s["id"]: s for s in reg["selection"]}
    for x in D.select():
        s = sel[x["id"]]
        assert (s["role"], s["gold"], s["last_side"], s["swap"], s["text_sha256"]) == (
            x["role"], x["gold"], x["last_side"], x["swap"], x["text_sha256"])
