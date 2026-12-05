"""Exercise 1: a guestbook that remembers every message."""


def test_guestbook_keeps_both_messages(lab):
    book, _ = lab.deploy("contract.py")
    lab.call(book, "sign", "hello")
    lab.call(book, "sign", "gm")
    assert lab.call(book, "count") == 2
