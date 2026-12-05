"""Exercise 5: two nodes must agree on a review's sentiment.

The lab's model words a free-form answer differently on each node, as real models do. When the
prompt asks for exactly one word, it answers with that word (with its own capitals and full stop).
"""


def test_validator_agrees_with_leader(lab):
    review = "Arrived early and works perfectly. Would buy again."
    # the leader's node
    lab.model.reply(r"exactly one word", "Positive.")
    lab.model.reply(r".*", "The customer is clearly happy with the product.")
    desk, _ = lab.deploy("contract.py")
    lab.call(desk, "classify", review)
    # a validator's node: same meaning, different words
    lab.model.clear()
    lab.model.reply(r"exactly one word", "positive")
    lab.model.reply(r".*", "Overall the sentiment of this review is positive.")
    assert lab.run_validator() is True
