"""BurdenFlip in genlayer-test direct mode. The default-no prompt is byte-identical to JuryJudge's; the flipped and
neutral prompts differ from it only in the rule sentence; FlipGate and gate_batch behave as specified."""
import hashlib
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "burden_flip.py")
Q = "Is there hearsay in the statement described below?"
T = "Rule: Hearsay is an out-of-court statement. Facts: Rebecca told Ronald she was unwell."


def _module(path, cls):
    src = Path(path).read_text()
    head = src.split("class %s(gl.Contract):" % cls)[0].replace("from genlayer import *", "")
    m = types.ModuleType(cls)
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, cls, "exec"), m.__dict__)
    return m


M = _module(C, "BurdenFlip")
J = _module(ROOT / "data" / "inputs" / "jvs_contract.py", "JuryJudge")


def test_default_no_prompt_is_juryjudge_verbatim():
    for it in [json.loads(l) for l in open(ROOT / "data" / "inputs" / "jvs_items.jsonl")][:20]:
        assert M.judge_prompt(it["question"], it["text"], "no") == J.judge_prompt(it["question"], it["text"])


def test_flip_prompt_changes_only_the_default():
    a, b = M.judge_prompt(Q, T, "no"), M.judge_prompt(Q, T, "yes")
    assert a.replace("answer is yes, answer no.", "answer is no, answer yes.") == b
    n = M.judge_prompt(Q, T, "neutral")
    assert "undetermined" in n and "establish" not in n


@pytest.mark.parametrize("out,mode,want", [
    ({"answer": "yes"}, "yes", "yes"), ({"answer": "No"}, "yes", "no"), ({"answer": "undetermined"}, "yes", "invalid"),
    ({"answer": "Undetermined"}, "neutral", "undetermined"), ({"answer": "yes"}, "neutral", "yes"),
    ({"answer": "yes or no"}, "neutral", "invalid"), ("nobody", "no", "invalid"), ({"answer": 1}, "no", "invalid"),
])
def test_answer_of(out, mode, want):
    assert M.answer_of(out, mode) == want


@pytest.mark.parametrize("prior,label,want", [
    ("no", "no", "finalize"), ("no", "yes", "abstain"), ("yes", "yes", "finalize"), ("yes", "no", "abstain"),
    ("invalid", "invalid", "abstain"), ("invalid", "yes", "abstain"), ("undetermined", "undetermined", "abstain"),
])
def test_flipgate(prior, label, want):
    assert M.flipgate(prior, label) == want


@pytest.fixture
def bf(direct_vm, direct_deploy, direct_alice, monkeypatch):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    vm = sys.modules["genlayer.gl.vm"]

    def sandbox(fn, *a, **k):
        try:
            return vm.Return(fn())
        except vm.UserError as e:
            return e
    monkeypatch.setattr(vm, "spawn_sandbox", sandbox)
    return c


def test_judge_returns_label_and_decision(bf, direct_vm):
    direct_vm.mock_llm(r"yes/no question", '{"answer": "Yes"}')
    assert bf.judge(Q, T, "yes", "no") == "yes|abstain"
    assert bf.judge(Q, T, "yes", "yes") == "yes|finalize"
    assert bf.decision_count() == 2


def test_validator_with_other_label_disagrees(bf, direct_vm):
    direct_vm.mock_llm(r"yes/no question", '{"answer": "yes"}')
    bf.judge(Q, T, "yes", "no")
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"yes/no question", '{"answer": "no"}')
    assert direct_vm.run_validator() is False


def test_bad_mode_reverts(bf, direct_vm):
    with direct_vm.expect_revert("mode must be"):
        bf.judge(Q, T, "maybe", "no")


def test_gate_batch_and_pin(bf, direct_vm):
    text = "FLIPGATE v1\nno no\nno yes\nyes yes\ninvalid yes\n"
    h = hashlib.sha256(text.encode()).hexdigest()
    assert bf.gate_batch(text, h) == {"sha256": h, "n": 4, "finalized": 2, "bits": "1010"}
    with direct_vm.expect_revert("does not match"):
        bf.gate_batch(text, "0" * 64)
    bad = "FLIPGATE v1\nno maybe\n"
    with direct_vm.expect_revert("each gate line"):
        bf.gate_batch(bad, hashlib.sha256(bad.encode()).hexdigest())
