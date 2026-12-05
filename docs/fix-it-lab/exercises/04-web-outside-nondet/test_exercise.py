"""Exercise 4: a price feed that reads a price from the web."""


def test_refresh_stores_the_price(lab):
    lab.vm.mock_web(r"prices\.example\.test", {"status": 200, "body": '{"cents": 1234}'})
    feed, _ = lab.deploy("contract.py")
    lab.call(feed, "refresh")
    assert lab.call(feed, "price") == 1234
