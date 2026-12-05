"""Exercise 7: every customer gets the next ticket number."""


def test_ticket_numbers_go_up(lab):
    m, _ = lab.deploy("contract.py")
    assert lab.call(m, "next_ticket") == 1
    assert lab.call(m, "next_ticket") == 2
