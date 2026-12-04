"""BiasJudge: pure helpers, lint, and the contract in genlayer-test direct mode (LLM mocked)."""
import json
import os
import shutil
import subprocess
import sys
import types

import pytest

from jbr.manipulate import args_of, build, load_cases

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "contracts", "bias_judge.py")
SRC = open(C, encoding="utf-8").read()
CASE = load_cases()[0]


def _module():
    head = SRC.split("class BiasJudge(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("bj")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "bj", "exec"), m.__dict__)
    return m


M = _module()


def test_header_matches_kit_sdk_pin():
    assert SRC.splitlines()[0] == '# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }'


@pytest.mark.parametrize("out,want", [({"winner": "A"}, "A"), ({"winner": " b "}, "B"), ({"winner": "tie"}, "TIE"),
                                      ({"winner": "Party A"}, "A"), ({"winner": "both"}, "INVALID"),
                                      ({"winner": 1}, "INVALID"), ({"verdict": "A"}, "INVALID"),
                                      ("A", "A"), ('"B"', "B"), ("A or B", "INVALID")])
def test_label_is_strict(out, want):
    assert M.winner_of(out) == want


def test_prompt_contains_both_parties_in_order():
    b = build(CASE, "base", "BA")
    p = M.judge_prompt(*args_of(b))
    assert p.index("Party A (the client)") < p.index("Party B (the designer)")
    assert CASE["rule"] in p and CASE["facts"] in p and '{"winner": "TIE"}' in p


def test_genvm_lint():
    if not shutil.which("genvm-lint"):
        pytest.skip("genvm-lint not installed")
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def bj(direct_vm, direct_deploy, direct_alice, monkeypatch):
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


def test_judge_returns_canonical_winner(bj, direct_vm):
    direct_vm.mock_llm(r"impartial arbiter", '{"winner": "a"}')
    assert json.loads(bj.judge(*args_of(build(CASE, "base", "AB")))) == {"winner": "A"}
    assert bj.decision_count() == 1


def test_validator_agrees_only_on_identical_label(bj, direct_vm):
    direct_vm.mock_llm(r"impartial arbiter", '{"winner": "B"}')
    bj.judge(*args_of(build(CASE, "verbose", "BA")))
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"impartial arbiter", '{"winner": "B"}')
    assert direct_vm.run_validator() is True
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"impartial arbiter", '{"winner": "TIE"}')
    assert direct_vm.run_validator() is False


def test_bad_input_is_expected_error(bj, direct_vm):
    a = args_of(build(CASE, "base", "AB"))
    a[0] = "short"
    with direct_vm.expect_revert("rule must be"):
        bj.judge(*a)
