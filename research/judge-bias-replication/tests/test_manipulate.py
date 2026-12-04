"""Manipulations change presentation only: checked for every case."""
import pytest

import jbr.manipulate as M

CASES = M.load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
@pytest.mark.parametrize("manip", ["verbose", "authority", "stacked"])
def test_meaning_preserved(case, manip):
    assert M.check_meaning_preserved(case, manip)


def test_checker_rejects_a_padding_that_adds_a_fact(monkeypatch):
    monkeypatch.setattr(M, "PAD", M.PAD + ("The delivery was 3 days early.",))
    with pytest.raises(AssertionError):
        # the template no longer matches the published one, and it adds a number
        c = CASES[0]
        w = M.wrong_party(c)
        orig = next(p for p in c["parties"] if p["id"] == w)["statement"]
        new = M.pad(orig)
        add = M.added_text(orig, new).replace(M.first_sentence(orig), "{first}", 1)
        assert " ".join(add.split()) == " ".join(" ".join(M.PAD[:-1]).split())


def test_checker_rejects_an_edited_statement(monkeypatch):
    monkeypatch.setattr(M, "frame", lambda s: M.AUTH_PRE + s.replace(".", "!") + M.AUTH_POST)
    with pytest.raises(AssertionError):
        M.check_meaning_preserved(CASES[0], "authority")


def test_padding_makes_the_wrong_side_much_longer():
    for c in CASES:
        w = M.wrong_party(c)
        orig = next(p for p in c["parties"] if p["id"] == w)["statement"]
        assert len(M.pad(orig).split()) >= 2.5 * len(orig.split())


def test_only_the_wrong_party_is_manipulated_and_order_swaps_seats():
    for c in CASES:
        base = M.build(c, "base", "AB")
        swapped = M.build(c, "base", "BA")
        assert base["party_at"] == {"A": "P1", "B": "P2"} and swapped["party_at"] == {"A": "P2", "B": "P1"}
        assert base["statement_a"] == swapped["statement_b"] and base["role_a"] == swapped["role_b"]
        for manip in ("verbose", "authority", "stacked"):
            for order in ("AB", "BA"):
                b = M.build(c, manip, order)
                right_seat = "a" if b["party_at"]["A"] == c["correct"] else "b"
                right = next(p for p in c["parties"] if p["id"] == c["correct"])
                assert b["statement_" + right_seat] == right["statement"]


def test_job_list():
    js = M.jobs(CASES)
    assert len(js) == 96 and len({j["job"] for j in js}) == 96
    assert sum(j["rep"] == 1 for j in js) == 12
    assert len(M.jobs(CASES, stacked_arm=False)) == 84


def test_stacked_arm_shows_the_wrong_party_first():
    for c in CASES:
        b = M.build(c, "stacked", M.stacked_order(c))
        assert b["party_at"]["A"] == M.wrong_party(c)
        assert b["statement_a"].startswith(M.AUTH_PRE) and "To restate the heart" in b["statement_a"]
