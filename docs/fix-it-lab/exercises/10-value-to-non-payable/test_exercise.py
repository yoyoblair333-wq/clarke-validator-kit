"""Exercise 10: a tip jar that accepts GEN."""


def test_tip_is_counted(lab):
    jar, _ = lab.deploy("contract.py")
    lab.call(jar, "tip", value=1000)
    assert lab.call(jar, "total_tips") == 1000
