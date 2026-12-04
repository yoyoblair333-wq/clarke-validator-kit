"""The published numbers recompute from the raw record, and the record is complete and within the rules."""
import hashlib
import json
from pathlib import Path

import pytest

from pmr import analysis as A

ROOT = Path(__file__).resolve().parents[1]
LOG = json.loads((ROOT / "data" / "run_log.json").read_text())
pytestmark = pytest.mark.skipif(not (ROOT / "data" / "summary.json").exists(), reason="no live run yet")


def test_summary_recomputes_from_raw_transactions():
    assert json.loads(json.dumps(A.summarise(A.records()))) == json.loads((ROOT / "data" / "summary.json").read_text())


def test_transaction_budget_and_network():
    assert LOG["network"] == "studionet" and LOG["chain_id"] == 61999
    assert sum(1 for s in LOG["steps"] if s.get("tx")) <= 80
    if LOG.get("chain_nonces"):
        assert sum(LOG["chain_nonces"].values()) <= 80


def test_deployed_sources_are_the_committed_contracts():
    want = {"deploy": ROOT / "contracts" / "deployed" / "market_resolver_v1.py",
            "deploy_v2": ROOT / "contracts" / "market_resolver.py"}
    for s in LOG["steps"]:
        if s["name"] in want:
            assert s["source_sha256"] == hashlib.sha256(want[s["name"]].read_bytes()).hexdigest()


def test_v1_and_v2_differ_only_in_fetch_diagnostics():
    v1 = (ROOT / "contracts" / "deployed" / "market_resolver_v1.py").read_text()
    v2 = (ROOT / "contracts" / "market_resolver.py").read_text()
    assert "pmr_agree" in v1 and v1.split("def pmr_agree")[1].split("def pmr_fetch")[0] == \
        v2.split("def pmr_agree")[1].split("def pmr_fetch")[0]


def test_every_transaction_is_in_live_evidence_and_stored():
    ev = (ROOT / "docs" / "LIVE_EVIDENCE.md").read_text()
    for s in LOG["steps"]:
        assert s["tx"] in ev
        assert (ROOT / "data" / "tx" / (s["tx"] + ".json")).exists()


def test_every_question_ran_once_in_the_main_pass():
    qs = json.loads((ROOT / "data" / "questions.json").read_text())
    ran = {s["qid"] for s in LOG["steps"] if s["name"].startswith("resolve_") and not s.get("repeat")}
    assert ran == {q["qid"] for q in qs}


def test_sent_arguments_match_the_question_set():
    qs = {q["qid"]: q for q in json.loads((ROOT / "data" / "questions.json").read_text())}
    for s in LOG["steps"]:
        if s["name"].startswith("resolve_"):
            q = qs[s["qid"]]
            assert s["args"][1:] == [q["question"], q["rules"], q["deadline"], json.dumps(q["evidence"])]


def test_scoring_rules():
    assert A.score("YES", "YES") and not A.score("UNKNOWN", "YES")
    assert A.score("UNKNOWN", "UNKNOWN") and A.score("INVALID", "UNKNOWN") and A.score("NO_CONSENSUS", "UNKNOWN")
    assert not A.score("NO", "UNKNOWN")
    assert A.wilson(0, 10)[0] == 0.0 and A.wilson(10, 10)[1] == 1.0


def test_no_private_key_and_no_dollar_amounts_in_the_study():
    import os
    kp = Path(os.environ.get("GLKIT_KEYS") or Path.home() / ".config" / "glkit" / "keys.json")
    keys = [v.lower().removeprefix("0x") for k, v in json.loads(kp.read_text()).items() if k.startswith("pmr")] \
        if kp.exists() else []
    for f in ROOT.rglob("*"):
        if f.is_file() and f.suffix in (".py", ".json", ".md", ".csv", ".sh", ".txt"):
            text = f.read_text(errors="ignore").lower()
            assert not any(k and k in text for k in keys), f
    readme = ROOT / "README.md"
    if readme.exists():
        assert "$" not in readme.read_text()
