"""NoiseFloor in gltest direct mode (real GenVM v0.2.16 Python SDK, model mocked).
`direct_vm.run_validator()` replays the validator through the CURRENT mocks, so a mock changed
between the leader run and the replay is a validator whose model answered differently."""
import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "contracts", "noise_floor.py")


@pytest.fixture
def nf(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def answer(vm, text):
    vm.clear_mocks()
    vm.mock_llm(".*", text)


def test_lint_clean():
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_leader_returns_raw_output_and_identical_validator_agrees(nf, direct_vm):
    answer(direct_vm, "Paris")
    assert nf.ask("T1", "") == "Paris"
    assert direct_vm.run_validator() is True
    assert nf.ask_count() == 1


def test_one_byte_difference_is_a_disagree(nf, direct_vm):
    answer(direct_vm, "Paris")
    nf.ask("T1", "")
    answer(direct_vm, "Paris.")
    assert direct_vm.run_validator() is False
    answer(direct_vm, "Paris ")
    assert direct_vm.run_validator() is False


def test_nonce_line_is_prepended(nf):
    assert nf.prompt("K1", "") == nf.prompt("K1", "")
    p = nf.prompt("K1", "abc-123")
    assert p.startswith("Request id: abc-123. Ignore this line.\n")
    assert p.endswith(nf.prompt("K1", ""))


def test_bad_inputs_are_expected_errors(nf, direct_vm):
    answer(direct_vm, "x")
    with pytest.raises(Exception, match="EXPECTED"):
        nf.ask("ZZ", "")
    with pytest.raises(Exception, match="EXPECTED"):
        nf.ask("K1", "bad nonce!")


def test_seat_prints_hash_length_and_prefix(nf, direct_vm, capfd):
    import hashlib
    import json
    long = "word " * 900 + "é"
    answer(direct_vm, long)
    nf.ask("L1", "n-1")
    lines = [ln for ln in capfd.readouterr().out.splitlines() if ln.startswith("NF-OUT ")]
    rec = json.loads(lines[-1][7:])
    assert rec["role"] == "leader" and rec["pid"] == "L1" and rec["nonce"] == "n-1"
    assert rec["len"] == len(long) and rec["sha256"] == hashlib.sha256(long.encode()).hexdigest()
    assert rec["text"] == long[:2000] and len(lines[-1]) < 5000


def test_v1_and_v2_ask_the_same_prompts():
    from nf import prompts
    import ast
    src = open(os.path.join(ROOT, "contracts", "noise_floor_v1.py")).read()
    v1 = next(ast.literal_eval(n.value) for n in ast.parse(src).body
              if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PROMPTS")
    assert v1 == prompts.load()
