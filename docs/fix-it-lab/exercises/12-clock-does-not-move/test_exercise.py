"""Exercise 12: a faucet with a cooldown.

The contract is correct. The mistake is in clock.py, the helper the test uses to let time pass.
"""
import os


def test_claim_again_after_cooldown(lab):
    here = os.path.dirname(__file__)
    from gltest.direct.loader import deploy_contract

    faucet = deploy_contract(os.path.join(here, "contract.py"), lab.vm, 2)
    clock = lab.load_module("clock.py")
    lab.call(faucet, "claim")
    clock.advance(lab.vm, 3)
    lab.call(faucet, "claim")  # the cooldown (2 s) is over, so this must succeed
