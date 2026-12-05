"""Exercise 6: a moderator that asks the model for a JSON verdict.

Like real models, the lab's model wraps JSON in a markdown code fence when it was only asked for
text, and returns a clean JSON object when the call asks for JSON.
"""


def test_check_stores_the_verdict(lab):
    fenced = 'Sure! Here is the verdict:\n```json\n{"allowed": true}\n```'
    lab.model.reply(r"family forum", fenced, json={"allowed": True})
    mod, _ = lab.deploy("contract.py")
    lab.call(mod, "check", "Look at the photos from our picnic!")
    assert lab.call(mod, "is_allowed") is True
