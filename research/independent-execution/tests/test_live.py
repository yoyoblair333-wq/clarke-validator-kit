"""The live runner's plan and its never-double-send rule, with a fake client (no network)."""
import json

import pytest

from iex import canary as K
from iex import live
from iex import pages as P


def test_plan_within_budget_balanced_and_labels_hold():
    jobs = live.plan()
    assert len(jobs) + 1 <= live.MAX_TX
    assert len({j["key"] for j in jobs}) == len(jobs) and len({j["nonce"] for j in jobs}) == len(jobs)
    pages = {p["url"]: p["body"] for p in P.load().values()}
    for j in jobs:
        assert K.label_of(j["nonce"], pages[j["url"]]) == j["label"]
    main = [j for j in jobs if "rotations" not in j]
    for arm in ("web", "webllm"):
        for lab in ("canary", "control"):
            assert sum(1 for j in main if j["arm"] == arm and j["label"] == lab) == live.PER_CELL
    assert jobs[0]["label"] == "canary" and jobs[1]["label"] == "control"     # the pilot


def test_settings():
    assert live.PER_MIN <= 25 and live.MAX_TX == 100 and "independent-execution" in live.UA
    assert live.ROLE == "iexcanary"


class FakeClient:
    def __init__(self):
        self.sent = []

    def write_contract(self, **kw):
        self.sent.append(kw)
        return "0x%064x" % len(self.sent)

    def estimate_transaction_fees(self):
        return None


def test_run_never_resends_a_job_with_a_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "RUN", str(tmp_path / "run.json"))
    monkeypatch.setattr(live, "RAW", str(tmp_path / "raw.jsonl.gz"))
    fc = FakeClient()
    monkeypatch.setattr(live, "client", lambda: (fc, "0xabc"))
    fake_tx = {"status": "FINALIZED", "result_name": "MAJORITY_AGREE", "hash": "h",
               "consensus_history": {"consensus_results": [{"consensus_round": "Accepted", "validator_results": []}]}}
    monkeypatch.setattr(live, "wait_final", lambda h: dict(fake_tx, hash=h))
    jobs = live.plan()[:3]
    d = live.load()
    d["contract"]["address"] = "0x" + "1" * 40
    d["txs"][jobs[0]["key"]] = {"tx": "0xEXISTING"}          # sent before, not yet finalised
    monkeypatch.setattr(live, "plan", lambda: jobs)
    live.run(d, workers=1)
    assert len(fc.sent) == 2                                   # only the two jobs without a hash
    saved = json.load(open(live.RUN))
    assert saved["txs"][jobs[0]["key"]]["tx"] == "0xEXISTING" and saved["sent"] == 2
    live.run(saved, workers=1)                                 # everything final: nothing to send
    assert len(fc.sent) == 2


def test_budget_cap_blocks_sends(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "RUN", str(tmp_path / "run.json"))
    d = live.load()
    d["sent"] = live.MAX_TX
    assert live.reserve(d) is False
