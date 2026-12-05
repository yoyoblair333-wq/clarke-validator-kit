"""SelfReport in genlayer-test direct mode (real GenVM Python SDK, LLM mocked): the verdict is compared on the label
only, self-reports are parsed into buckets, and score() equals the offline integer scoring."""
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from srs import core

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "self_report.py")
Q = "Is this a violation of the Telemarketing Sales Rule?"
T = "Rule: the rule says X. Facts: Acme did Y and did not disclose Z to the customer before the sale."


def test_core_embedded_verbatim():
    core_src = (ROOT / "srs" / "core.py").read_text()
    body = core_src[core_src.index("\nS = 1_000_000\n") + 1:]
    src = Path(C).read_text()
    start = src.index("\n", src.index("# ---- BEGIN verbatim copy")) + 1
    end = src.index("# ---- END verbatim copy ----")
    assert src[start:end] == body


def test_header_matches_kit_sdk_pin():
    first = Path(C).read_text().splitlines()[0]
    assert "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" in first


def test_genvm_lint():
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def sr(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def test_answer_returns_buckets(sr, direct_vm):
    direct_vm.mock_llm(r"careful legal analyst", '{"answer": "no", "confidence": 93, "share_yes": 27}')
    out = json.loads(sr.answer("rule-x1", Q, T))
    assert out == {"label": "no", "conf": 90, "share": 30}


def test_fraction_inputs(sr, direct_vm):
    # wrapped in a code fence: the test harness would otherwise pre-parse JSON and cannot encode floats;
    # on the network exec_prompt(prompt) returns the raw text, which the contract parses itself
    direct_vm.mock_llm(r"careful legal analyst", '```json\n{"answer": "yes", "confidence": 0.95, "share_yes": 0.8}\n```')
    assert json.loads(sr.answer("rule-x2", Q, T)) == {"label": "yes", "conf": 95, "share": 80}


def test_missing_reports_are_na(sr, direct_vm):
    direct_vm.mock_llm(r"careful legal analyst", '{"answer": "yes"}')
    assert json.loads(sr.answer("rule-x3", Q, T)) == {"label": "yes", "conf": None, "share": None}


def test_validator_compares_label_only(sr, direct_vm):
    direct_vm.mock_llm(r"careful legal analyst", '{"answer": "yes", "confidence": 99, "share_yes": 100}')
    sr.answer("rule-x4", Q, T)
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"careful legal analyst", '{"answer": "yes", "confidence": 50, "share_yes": 0}')
    assert direct_vm.run_validator() is True
    direct_vm.clear_mocks()
    direct_vm.mock_llm(r"careful legal analyst", '{"answer": "no", "confidence": 99, "share_yes": 100}')
    assert direct_vm.run_validator() is False


def test_bad_item_id_reverts(sr, direct_vm):
    with direct_vm.expect_revert("item_id must be"):
        sr.answer("bad id!", Q, T)


def _text():
    lines = ["SRS-SCORE v1", "L a 1 1 90 80", "V a 1 1 95 70", "V a 1 0 60 50",
             "L b 0 0 80 20", "V b 0 0 99 10", "L c 1 0 70 60", "V c 1 1 50 40", "V c 1 1 60 30"]
    return "\n".join(lines) + "\n"


def test_score_matches_offline(sr):
    t = _text()
    got = sr.score("unit", t, hashlib.sha256(t.encode()).hexdigest())
    want = core.score_rows(core.parse_score_text(t))
    want = json.loads(json.dumps(want))
    got = {k: v for k, v in got.items() if k not in ("name", "text_sha256")}
    assert json.loads(json.dumps(got)) == want
    # item c: leader says no, 2 of 3 say yes, predicted 130/300 -> SP picks yes and fixes it
    assert want["items"][2][6] == 1 and want["sp_correct"] == 3


def test_score_hash_mismatch_reverts(sr, direct_vm):
    with direct_vm.expect_revert("does not match"):
        sr.score("unit", _text(), "0" * 64)


def test_score_bad_conf_reverts(sr, direct_vm):
    t = "SRS-SCORE v1\nL a 1 1 85 80\n"
    with direct_vm.expect_revert("conf must be"):
        sr.score("unit", t, hashlib.sha256(t.encode()).hexdigest())
