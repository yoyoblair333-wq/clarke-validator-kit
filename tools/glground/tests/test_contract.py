"""GroundProbe in gltest direct mode (the real GenVM v0.2.16 Python SDK in-process). Model calls are mocked;
the validator is run through the captured run_nondet validator."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import glground as G  # noqa: E402

PROBE = os.path.join(ROOT, "contracts", "ground_probe.py")
TEXT = ("Rule: hearsay is an out-of-court statement offered for its truth. Facts: At trial, a witness repeats what "
        "her neighbour told her last week, that the defendant was at the bank, to prove the defendant was at the bank.")
CL = {"elements": [{"id": "e1", "text": "The statement was made out of court."},
                   {"id": "e2", "text": "It is offered for its truth."}],
      "combine": {"op": "AND", "args": ["e1", "e2"]}, "yes_when": True}
ITEM = {"id": "rule-x", "arm": "main", "question": "Is there hearsay?", "text": TEXT, "text_sha256": G.gg_sha256(TEXT),
        "checklist": CL}
GOOD = {"e1": {"verdict": "holds", "quote": "what her neighbour told her last week"},
        "e2": {"verdict": "holds", "quote": "to prove the defendant was at the bank"}}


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
def probe(direct_vm, direct_deploy, direct_alice, sandboxed):
    direct_vm.sender = direct_alice
    c = direct_deploy(PROBE)
    sandboxed()
    return c


def test_vendored_copy_is_identical():
    assert subprocess.run([sys.executable, os.path.join(ROOT, "build.py"), "--check"]).returncode == 0


def test_genvm_lint():
    r = subprocess.run(["genvm-lint", "check", PROBE], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_grounded_yes_and_validator_agrees(probe, direct_vm):
    direct_vm.mock_llm(r"careful legal analyst", json.dumps({"answer": "yes"}))
    direct_vm.mock_llm(r"element by element", json.dumps(GOOD))
    out = json.loads(probe.ground(json.dumps([ITEM])))["items"][0]
    assert out["answer"] is True and out["combined"] is True and out["whole"] is True and out["mismatch"] is False
    assert out["q"] == {"e1": [True, "ok"], "e2": [True, "ok"]}
    assert direct_vm.run_validator() is True


def test_fabricated_quote_is_demoted_and_flagged(probe, direct_vm):
    bad = dict(GOOD, e2={"verdict": "holds", "quote": "offered to prove that the defendant robbed the bank"})
    direct_vm.mock_llm(r"careful legal analyst", json.dumps({"answer": "yes"}))
    direct_vm.mock_llm(r"element by element", json.dumps(bad))
    out = json.loads(probe.ground(json.dumps([ITEM])))["items"][0]
    assert out["answer"] is False and out["q"]["e2"] == [False, "not_in_source"] and out["mismatch"] is True
    assert out["claims"]["e2"][0] == "holds"
    assert direct_vm.run_validator() is True          # validator gets the same mocked reply: same combined value


def test_wrong_pin_is_refused(probe, direct_vm):
    with pytest.raises(Exception) as e:
        probe.ground(json.dumps([dict(ITEM, text_sha256="0" * 64)]))
    assert "pinned SHA-256" in str(e.value)


def test_bad_checklist_is_refused(probe, direct_vm):
    with pytest.raises(Exception) as e:
        probe.ground(json.dumps([dict(ITEM, checklist=dict(CL, combine="e1"))]))
    assert "bad checklist" in str(e.value)


def test_batch_of_three(probe, direct_vm):
    direct_vm.mock_llm(r"careful legal analyst", json.dumps({"answer": "no"}))
    direct_vm.mock_llm(r"element by element", json.dumps(GOOD))
    items = [dict(ITEM, id="a"), dict(ITEM, id="b", arm="shuffled"), dict(ITEM, id="c")]
    out = json.loads(probe.ground(json.dumps(items)))["items"]
    assert [o["id"] for o in out] == ["a", "b", "c"] and all(o["mismatch"] for o in out)
    assert direct_vm.run_validator() is True
