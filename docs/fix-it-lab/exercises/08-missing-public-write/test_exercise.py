"""Exercise 8: the owner can pause the shop."""


def test_owner_can_pause(lab):
    shop, _ = lab.deploy("contract.py")
    lab.call(shop, "pause")
    assert lab.call(shop, "is_paused") is True
