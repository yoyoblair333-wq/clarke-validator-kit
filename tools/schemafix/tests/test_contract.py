"""The two contracts in gltest direct mode (the real GenVM v0.2.16 Python SDK in-process). Model calls
are mocked; the validator is run through the captured run_nondet validator."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sfx import items as I  # noqa: E402

PROBE = os.path.join(ROOT, "contracts", "schema_probe.py")
CONTROL = os.path.join(ROOT, "contracts", "control_probe.py")
ITEM = I.item_payload("sub-01-euler")
GOOD3 = {"accept": True, "novelty": 2, "significance": 2, "reusability": 2,
         "reason": "Generalises the credited Fermat record to all moduli.", "evidence_refs": ["sub-01-euler", "rec-001-fermat"]}


@pytest.fixture
def sandboxed(monkeypatch):
    def patch():
        m = sys.modules["genlayer.gl.vm"]

        def sandbox(fn, *a, **k):
            try:
                return m.Return(fn())
            except m.UserError as e:
                return e
        monkeypatch.setattr(m, "spawn_sandbox", sandbox)
    return patch


@pytest.fixture
def text_mode(monkeypatch):
    """gltest's mock JSON-parses every mocked reply, even for response_format='text'. Real GenVM returns
    text in text mode, so keep the reply a string when the contract did not ask for JSON."""
    import gltest.direct.wasi_mock as wm
    orig = wm._handle_llm_request

    def handler(vm, data):
        if data.get("response_format", "text") == "text":
            r = vm._match_llm_mock(data.get("prompt", ""))
            if r is not None:
                return {"ok": r}
        return orig(vm, data)
    monkeypatch.setattr(wm, "_handle_llm_request", handler)


@pytest.fixture
def probe(direct_vm, direct_deploy, direct_alice, sandboxed, text_mode):
    direct_vm.sender = direct_alice
    c = direct_deploy(PROBE)
    sandboxed()
    return c


def test_vendored_copy_is_identical():
    assert subprocess.run([sys.executable, os.path.join(ROOT, "build.py"), "--check"]).returncode == 0


@pytest.mark.parametrize("path", [PROBE, CONTROL])
def test_genvm_lint(path):
    r = subprocess.run(["genvm-lint", "check", path], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_repair_arm_fixes_a_fenced_reply(probe, direct_vm):
    direct_vm.mock_llm(r"adjudicate", "Here you go:\n```json\n" + json.dumps(GOOD3) + ",\n```")
    out = json.loads(probe.judge(3, "repair", json.dumps(ITEM)))
    assert out["v"] == GOOD3 and out["pre_ok"] is False and "fence" in out["actions"]
    assert direct_vm.run_validator() is True


def test_repair_arm_leaves_a_valid_reply_byte_identical(probe, direct_vm):
    raw = json.dumps(GOOD3)
    direct_vm.mock_llm(r"adjudicate", raw)
    out = json.loads(probe.judge(3, "repair", json.dumps(ITEM)))
    assert out["pre_ok"] is True and out["identical"] is True and out["actions"] == [] and out["raw_head"] == raw


def test_repair_arm_rejects_two_objects(probe, direct_vm):
    other = dict(GOOD3, accept=False)
    direct_vm.mock_llm(r"adjudicate", json.dumps(GOOD3) + "\n" + json.dumps(other))
    with pytest.raises(Exception) as e:
        probe.judge(3, "repair", json.dumps(ITEM))
    assert "SFX|repair|repair_reject|ambiguous:multiple_objects" in str(e.value)


def test_baseline_fails_on_extra_key_and_names_it(probe, direct_vm):
    direct_vm.mock_llm(r"adjudicate", json.dumps(dict(GOOD3, confidence=3)))
    with pytest.raises(Exception) as e:
        probe.judge(3, "baseline", json.dumps(ITEM))
    assert "SFX|baseline|check|extra:confidence" in str(e.value)


def test_gate_is_not_repairable(probe, direct_vm):
    direct_vm.mock_llm(r"adjudicate", json.dumps(dict(GOOD3, novelty=0)))
    with pytest.raises(Exception) as e:
        probe.judge(3, "repair", json.dumps(ITEM))
    assert "gate:accept_needs_bands" in str(e.value)


def test_string_boolean_is_not_coerced(probe, direct_vm):
    direct_vm.mock_llm(r"adjudicate", json.dumps(dict(GOOD3, accept="true")))
    with pytest.raises(Exception) as e:
        probe.judge(3, "repair", json.dumps(ITEM))
    assert "type:accept" in str(e.value)


def test_unknown_reference_fails(probe, direct_vm):
    direct_vm.mock_llm(r"adjudicate", json.dumps(dict(GOOD3, evidence_refs=["sub-01-euler", "Fermat 1640"])))
    with pytest.raises(Exception) as e:
        probe.judge(3, "baseline", json.dumps(ITEM))
    assert "type:evidence_refs" in str(e.value)


@pytest.mark.parametrize("tier,reply", [
    (1, {"accept": True, "reason": "New, on-objective and the proof supports it."}),
    (2, {"label": "original", "accept": True, "score": 2, "reason": "New and on-objective lemma, checked.",
         "evidence_refs": ["sub-01-euler"]})])
def test_lower_tiers_accept_valid_replies(probe, direct_vm, tier, reply):
    direct_vm.mock_llm(r"review", json.dumps(reply))
    out = json.loads(probe.judge(tier, "baseline", json.dumps(ITEM)))
    assert out["v"] == reply and direct_vm.run_validator() is True


def test_prompts_differ_only_in_the_format_request():
    sys.path.insert(0, ROOT)
    src = open(PROBE, encoding="utf-8").read()
    assert 'response_format="json"' in src and "sf_schema_prompt(schema)" in src


def test_control_contract_matches_offline(direct_vm, direct_deploy, direct_alice):
    import schemafix as sf
    direct_vm.sender = direct_alice
    c = direct_deploy(CONTROL)
    schema = {"order": ["accept", "reason"],
              "fields": {"accept": {"type": "bool"}, "reason": {"type": "str", "min": 5, "max": 1000}}}
    for raw in I.CONTROL_INPUTS:
        got = json.loads(c.run(raw))
        try:
            v, text, actions = sf.sf_repair(raw, schema)
            want = {"ok": True, "text": text, "actions": actions, "identical": text == raw, "problems": sf.sf_check(v, schema)}
        except sf.SfReject as e:
            want = {"ok": False, "reject": e.code}
        assert got == want
