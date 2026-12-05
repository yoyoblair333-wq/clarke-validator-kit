"""Negative controls for the lab's rules layer (PREREG section 5).

NC3: a contract that is already correct gives the same results with the rules on and off.
NC4: each rule R1-R6 fires on a one-line probe and does not fire on its correct twin
     (skipped when FIL_RULES=off, because then no rule is meant to fire).
Run: python -m pytest controls/test_controls.py            (rules on)
     FIL_RULES=off python -m pytest controls/test_controls.py
"""
import os

import pytest

from lab.genvm_rules import RULES_ON, GenVMRefused

HERE = os.path.dirname(os.path.abspath(__file__))
rules_only = pytest.mark.skipif(not RULES_ON, reason="NC4 needs the rules on")


def _deploy(lab, name):
    from gltest.direct.loader import deploy_contract
    return deploy_contract(os.path.join(HERE, name), lab.vm)


def test_nc3_correct_contract_same_with_and_without_rules(lab):
    b = _deploy(lab, "control_bank.py")
    assert lab.call(b, "bump") == 1
    assert lab.call(b, "bump") == 2
    lab.call(b, "deposit", value=250)
    assert lab.call(b, "state") == [2, 250]


def _refused(fn, rule):
    with pytest.raises(GenVMRefused) as e:
        fn()
    assert e.value.rule == rule, e.value.message


@rules_only
def test_nc4_r1_public(lab):
    p = _deploy(lab, "probe.py")
    _refused(lambda: lab.call(p, "hidden"), "R1 public")
    assert lab.call(p, "shown") == 1


@rules_only
def test_nc4_r2_payable(lab):
    p = _deploy(lab, "probe.py")
    _refused(lambda: lab.call(p, "take_np", value=1), "R2 payable")
    lab.call(p, "take_np")  # no value: fine
    lab.call(p, "take_p", value=1)


@rules_only
def test_nc4_r3_view(lab):
    p = _deploy(lab, "probe.py")
    assert lab.call(p, "bump_in_view") == 1
    assert lab.call(p, "get_n") == 0  # the view's write was thrown away
    assert lab.call(p, "bump_in_write") == 1
    assert lab.call(p, "get_n") == 1


@rules_only
def test_nc4_r4_return(lab):
    p = _deploy(lab, "probe.py")
    _refused(lambda: lab.call(p, "ret_float"), "R4 return")
    assert lab.call(p, "ret_str") == "0.5"


@rules_only
def test_nc4_r5_nondet(lab):
    lab.vm.mock_web(r"probe\.example\.test", {"status": 200, "body": "hi"})
    p = _deploy(lab, "probe.py")
    _refused(lambda: lab.call(p, "web_outside"), "R5 nondet")
    lab.call(p, "web_inside")
    assert lab.call(p, "get_seen") == "hi"


@rules_only
def test_nc4_r6_json(lab):
    lab.model.reply(r"probe", '{"a": 1}', json={"a": 1})
    p = _deploy(lab, "probe.py")
    lab.call(p, "prompt_text")
    assert lab.call(p, "get_seen") == "str"
    lab.call(p, "prompt_json")
    assert lab.call(p, "get_seen") == "dict"
