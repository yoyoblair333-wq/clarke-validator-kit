"""Exercise 9: list who has voted."""


def test_voters_are_listed(lab):
    poll, _ = lab.deploy("contract.py")
    lab.call(poll, "vote", "bob", "yes")
    lab.call(poll, "vote", "ada", "no")
    assert sorted(lab.call(poll, "voters")) == ["ada", "bob"]
