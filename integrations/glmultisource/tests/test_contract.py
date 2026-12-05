"""MultiSourceResolver in gltest direct mode (real GenVM Python SDK, web and model mocked by regex).
`direct_vm.run_validator()` replays the validator through the CURRENT mocks: a validator that fetched or
decided differently."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from gms.lib import gms

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "multisource_resolver.py")
TASK = r"A prediction market asked"
DL = "2025-06-30"
CUT = gms.gms_cutoff(DL)
RV = gms.gms_rvstart(CUT)
WP = "https://en.wikipedia.org/w/api.php?action=query&rvdir=older&%s&titles=Race" % RV
WD = "https://www.wikidata.org/w/api.php?action=query&rvdir=older&%s&titles=Q1" % RV
SOURCES = [{"ch": "wikipedia", "url": WP}, {"ch": "wikidata", "url": WD}]
PAGE = json.dumps({"query": {"pages": [{"title": "Race", "revisions": [{"revid": 11, "timestamp": "2025-06-01T00:00:00Z",
       "slots": {"main": {"content": "The Riverside City Marathon took place on 5 May 2025 as planned. " * 3}}}]}]}})


def ans(outcome):
    return json.dumps({"outcome": outcome, "basis": "EXPLICIT"})


@pytest.fixture
def mr(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def web(vm, url, status, body):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"application/json"}, "body": body.encode()}})


def setup(vm, reply, wp=(200, PAGE), wd=(503, "")):
    vm.clear_mocks()
    vm.mock_llm(TASK, reply)
    web(vm, WP, *wp)
    web(vm, WD, *wd)


def call(mr, arm="multi", sources=SOURCES, qid="q-1"):
    return mr.resolve(qid, "Will the Riverside City Marathon take place in May 2025?",
                      "Resolves YES if the race is held in May 2025.", DL, json.dumps(sources), arm)


def test_build_is_current_and_lint_clean():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"]).returncode == 0
    for c in (C, str(ROOT / "contracts" / "source_probe.py")):
        r = subprocess.run(["genvm-lint", "check", c], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_multi_arm_falls_through_to_a_working_source_and_validator_agrees(mr, direct_vm):
    setup(direct_vm, ans("YES"))
    rec = call(mr)
    assert rec["status"] == "OK" and rec["outcome"] == "YES" and rec["source"] == "wikipedia"
    assert rec["ts"] == ["2025-06-01T00:00:00Z"] and rec["evidence_sha256"] and "Riverside" in rec["evidence"]
    assert direct_vm.run_validator() is True
    stored = mr.get("multi:q-1")
    assert stored["outcome"] == "YES" and "evidence" not in stored and stored["sources_sha256"]


def test_validator_with_other_outcome_disagrees(mr, direct_vm):
    setup(direct_vm, ans("YES"))
    call(mr)
    setup(direct_vm, ans("NO"))
    assert direct_vm.run_validator() is False


def test_validator_whose_sources_all_fail_disagrees(mr, direct_vm):
    setup(direct_vm, ans("YES"))
    call(mr)
    setup(direct_vm, ans("YES"), wp=(429, ""))
    assert direct_vm.run_validator() is False


def test_leader_without_evidence_is_never_accepted(mr, direct_vm):
    setup(direct_vm, ans("YES"), wp=(429, ""))
    rec = call(mr)
    assert rec["status"] == "NO_EVIDENCE" and rec["model_calls"] == 0
    setup(direct_vm, ans("YES"))
    assert direct_vm.run_validator() is False


def test_unknown_is_a_failed_source(mr, direct_vm):
    setup(direct_vm, ans("UNKNOWN"))
    rec = call(mr)
    assert rec["status"] == "NO_EVIDENCE" and rec["model_calls"] == 1


def test_single_arm_reads_wikipedia_only(mr, direct_vm):
    setup(direct_vm, ans("NO"))
    rec = call(mr, arm="single")
    assert rec["order"] == ["wikipedia"] and rec["outcome"] == "NO"
    assert direct_vm.run_validator() is True


def test_revision_after_the_cutoff_is_not_evidence(mr, direct_vm):
    late = PAGE.replace("2025-06-01T00:00:00Z", "2025-07-02T00:00:00Z")
    setup(direct_vm, ans("YES"), wp=(200, late))
    rec = call(mr, arm="single")
    assert rec["status"] == "NO_EVIDENCE" and rec["trail"][0]["fail"] == "AFTER_CUTOFF"


@pytest.mark.parametrize("bad", [
    [{"ch": "wikipedia", "url": "https://example.org/w/api.php?rvdir=older&" + RV}],
    [{"ch": "wikipedia", "url": WP.replace(RV, gms.gms_rvstart("2030-01-01T04:59:59Z"))}],
    [{"ch": "gdelt", "url": "https://api.gdeltproject.org/api/v2/doc/doc?query=x"}],
])
def test_unpinned_sources_are_refused(mr, direct_vm, bad):
    setup(direct_vm, ans("YES"))
    with pytest.raises(Exception):
        call(mr, sources=bad)
