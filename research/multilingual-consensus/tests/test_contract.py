"""MlcJudge: pure helpers, lint, and the contract in genlayer-test direct mode (LLM mocked)."""
import json
import os
import shutil
import subprocess
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "contracts", "mlc_judge.py")
SRC = open(C, encoding="utf-8").read()
CASE = json.load(open(os.path.join(ROOT, "data", "cases", "C03.json"), encoding="utf-8"))


def _module():
    head = SRC.split("class MlcJudge(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("mlcj")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "mlcj", "exec"), m.__dict__)
    return m


M = _module()


def test_header_matches_kit_sdk_pin():
    assert SRC.splitlines()[0] == '# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }'


@pytest.mark.parametrize("out,want", [({"outcome": "YES"}, "YES"), ({"outcome": " no "}, "NO"),
                                      ({"outcome": "Unclear"}, "UNCLEAR"), ({"outcome": "SÍ"}, "INVALID"),
                                      ({"outcome": 1}, "INVALID"), ({"verdict": "YES"}, "INVALID"),
                                      ("YES", "YES"), ('"NO"', "NO"), ("yes it is", "INVALID")])
def test_outcome_enum_is_strict(out, want):
    assert M.outcome_of(out) == want


def test_reason_is_trimmed_and_never_compared():
    assert len(M.reason_of({"reason_short": "a " * 300})) == 200
    a = json.dumps({"outcome": "NO", "reason_short": "one wording"})
    assert M.leader_outcome(a) == "NO" and M.leader_outcome("garbage") == "INVALID"


def test_prompt_names_language_and_contains_case():
    p = M.judge_prompt(CASE["texts"]["sw"], "Swahili", "sw")
    assert "Swahili (language tag: sw)" in p and CASE["texts"]["sw"] in p and '"outcome"' in p
    assert "from Hindi into English" in M.translate_prompt("x", "Hindi")


def test_genvm_lint():
    if not shutil.which("genvm-lint"):
        pytest.skip("genvm-lint not installed")
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def mj(direct_vm, direct_deploy, direct_alice, monkeypatch):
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


def test_native_judge_returns_enum_and_reason(mj, direct_vm):
    direct_vm.mock_llm(r"impartial adjudicator", '{"outcome": "no", "reason_short": "Opened, not faulty."}')
    out = json.loads(mj.judge(CASE["texts"]["es"], "es", "native"))
    assert out == {"outcome": "NO", "reason_short": "Opened, not faulty."}
    assert mj.decision_count() == 1


def test_validator_agrees_on_same_enum_with_different_reason(mj, direct_vm):
    direct_vm.mock_llm(r"impartial adjudicator", '{"outcome": "NO", "reason_short": "A"}')
    mj.judge(CASE["texts"]["zh"], "zh", "native")
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"impartial adjudicator", '{"outcome": "NO", "reason_short": "completely different words"}')
    assert direct_vm.run_validator() is True


def test_validator_disagrees_on_other_enum(mj, direct_vm):
    direct_vm.mock_llm(r"impartial adjudicator", '{"outcome": "NO", "reason_short": "A"}')
    mj.judge(CASE["texts"]["ar"], "ar", "native")
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"impartial adjudicator", '{"outcome": "UNCLEAR", "reason_short": "A"}')
    assert direct_vm.run_validator() is False


def test_translate_mode_judges_the_translation(mj, direct_vm):
    direct_vm.mock_llm(r"^Translate the following", "Policy: unopened items ... Question: refund?")
    direct_vm.mock_llm(r"translated from Hindi", '{"outcome": "NO", "reason_short": "t"}')
    assert json.loads(mj.judge(CASE["texts"]["hi"], "hi", "translate"))["outcome"] == "NO"


@pytest.mark.parametrize("text,lang,mode,msg", [("short", "en", "native", "case_text must be"),
                                                (CASE["texts"]["en"], "fr", "native", "lang must be"),
                                                (CASE["texts"]["en"], "en", "fast", "mode must be")])
def test_bad_input_is_expected_error(mj, direct_vm, text, lang, mode, msg):
    with direct_vm.expect_revert(msg):
        mj.judge(text, lang, mode)
