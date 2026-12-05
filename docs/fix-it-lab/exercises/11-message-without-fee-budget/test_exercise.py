"""Exercise 11: a contract pings another contract with a message.

The contract is correct. The mistake is in send_plan.py, which prices the transaction.
"""
import os


def test_ping_is_accepted_and_delivered(lab):
    here = os.path.dirname(__file__)
    from gltest.direct.loader import deploy_contract, create_address

    notifier = deploy_contract(os.path.join(here, "contract.py"), lab.vm)
    from genlayer.py.types import Address  # importable once a contract is loaded
    notifier_addr = Address(lab.vm._contract_address)
    counter_addr = create_address("counter")  # another contract, with a public bump() method

    client = lab.client()
    client.add(notifier_addr, notifier)

    plan = lab.load_module("send_plan.py")
    fees = plan.fees_for(client, notifier_addr, "ping", [counter_addr])
    receipt = client.write_contract(notifier_addr, "ping", [counter_addr], fees)

    assert receipt["status"] == "ACCEPTED", receipt
    assert client.delivered == [(counter_addr.as_hex, "bump")]
    assert lab.call(notifier, "ping_count") == 1
