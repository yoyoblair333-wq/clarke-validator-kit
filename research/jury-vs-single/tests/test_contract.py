"""JuryJudge in genlayer-test direct mode (GenVM v0.2.16 SDK in-process, LLM mocked).
strict_eq's validator re-runs the function in vm.spawn_sandbox, which direct mode does not
implement; the fixture runs it in-process, as research/equivalence-benchmark's tests do."""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "jury_judge.py")
Q = "Is there hearsay in the statement described below?"
T = "Rule: Hearsay is an out-of-court statement. Facts: Rebecca told Ronald she was unwell."


def _module():
    src = (ROOT / "contracts" / "jury_judge.py").read_text()
    head = src.split("class JuryJudge(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("jj")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "jj", "exec"), m.__dict__)
    return m


M = _module()


@pytest.mark.parametrize("out,want", [
    ({"answer": "yes"}, "yes"), ({"answer": "No"}, "no"), ({"answer": " YES. "}, "yes"),
    ({"answer": "yes and no"}, "invalid"), ({"answer": "maybe"}, "invalid"), ({"label": "yes"}, "invalid"),
    ({"answer": 1}, "invalid"), ("no", "no"), ("The answer is yes", "yes"), ("", "invalid"),
    ("nobody knows", "invalid"), ("yesterday", "invalid"),
])
def test_answer_of(out, want):
    assert M.answer_of(out) == want


def test_prompt_contains_question_text_and_schema():
    p = M.judge_prompt(Q, T)
    assert Q in p and T in p and '{"answer": "yes"}' in p


@pytest.fixture
def jj(direct_vm, direct_deploy, direct_alice, monkeypatch):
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


def test_judge_returns_canonical_label_and_counts(jj, direct_vm):
    direct_vm.mock_llm(r"yes/no question", '{"answer": "Yes"}')
    assert jj.judge(Q, T) == "yes"
    assert jj.decision_count() == 1


def test_validator_with_same_label_agrees(jj, direct_vm):
    direct_vm.mock_llm(r"yes/no question", '{"answer": "yes"}')
    jj.judge(Q, T)
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"yes/no question", '{"answer": "YES"}')
    assert direct_vm.run_validator() is True


def test_validator_with_other_label_disagrees(jj, direct_vm):
    direct_vm.mock_llm(r"yes/no question", '{"answer": "yes"}')
    jj.judge(Q, T)
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"yes/no question", '{"answer": "no"}')
    assert direct_vm.run_validator() is False


def test_invalid_reply_is_a_label_not_a_guess(jj, direct_vm):
    direct_vm.mock_llm(r"yes/no question", '{"answer": "it depends"}')
    assert jj.judge(Q, T) == "invalid"
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"yes/no question", '{"answer": "no"}')
    assert direct_vm.run_validator() is False


@pytest.mark.parametrize("q,t,msg", [("short", T, "question must be"), (Q, "too short", "text must be"),
                                     (Q, "x" * 4001, "text must be"), ("q" * 401, T, "question must be")])
def test_bad_input_is_an_expected_error(jj, direct_vm, q, t, msg):
    with direct_vm.expect_revert(msg):
        jj.judge(q, t)
