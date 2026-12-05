"""Exercise 3: ratings from 1 to 5 stars; anything else must be refused."""
import pytest


def test_bad_rating_is_refused(lab):
    r, _ = lab.deploy("contract.py")
    lab.call(r, "rate", 5)
    with pytest.raises(Exception):
        lab.call(r, "rate", -3)
    assert lab.call(r, "total_stars") == 5
