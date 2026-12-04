"""CircuitBreaker in gltest direct mode: the real GenVM v0.2.16 Python SDK in-process, web and model
mocked by regex, fed with payloads GenVM actually fetched on studionet (tests/payloads)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import payload

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "circuit_breaker.py")
ASK = r"You answer ONE task about untrusted content"
REPORTS1 = json.dumps({"label": "REPORTS", "evidence": 1})
NOEV = json.dumps({"label": "NO_EVIDENCE", "evidence": 0})
SUBJECTS = [{"subject": "Cosmos Hub", "aliases": ["Cosmos", "ATOM"], "wiki": "", "forum": "", "k": 2},
            {"subject": "Aave", "aliases": [], "wiki": "Aave", "forum": "governance.aave.com", "k": 2}]
NOW = "2026-12-04T19:00:00Z"


def empty_web(vm):
    vm.mock_web(r"^https://hn\.algolia\.com/", {"method": "GET", "response": {
        "status": 200, "headers": {}, "body": b'{"hits": [], "nbHits": 0}'}})
    vm.mock_web(r"^https://en\.wikipedia\.org/.*Current_events", {"method": "GET", "response": {
        "status": 200, "headers": {}, "body": b'{"query": {"pages": []}}'}})


def statuspages(vm):
    for name in ("coinbase", "kraken", "gemini", "circle", "paxos"):
        vm.mock_web("^" + re.escape("https://status.%s.com/api/v2/incidents.json" % name) + "$",
                    {"method": "GET", "response": {"status": 200, "headers": {}, "body": payload("status_" + name)}})


@pytest.fixture
def cb(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    direct_vm.warp(NOW)
    c = direct_deploy(C)
    c.register(json.dumps(SUBJECTS))
    c.guard("ATOM-lending", "Cosmos Hub", "HALT")
    c.guard("AAVE-lending", "Aave", "EXPLOIT")
    return c


def test_build_is_current_and_lint_clean():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"], capture_output=True).returncode == 0
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    if r.returncode == 127:
        pytest.skip("genvm-lint not installed")
    assert r.returncode == 0, r.stdout + r.stderr


def test_three_exchange_status_pages_trip_the_breaker(cb, direct_vm):
    empty_web(direct_vm)
    statuspages(direct_vm)
    direct_vm.mock_llm(ASK, REPORTS1)
    r = cb.check("Cosmos Hub", "HALT", "2026-11-30T00:00:00Z", "2026-12-01T12:00:00Z")
    assert r["verdict"] == "CONFIRMED" and r["reports"] == 3
    rep = {s["op"] for s in r["sources"] if s["label"] == "REPORTS"}
    assert rep == {"Coinbase", "Kraken", "Gemini"}
    assert all("Cosmos" in s["quote"] for s in r["sources"] if s["label"] == "REPORTS")
    assert cb.is_paused("ATOM-lending") is True and cb.is_paused("AAVE-lending") is False
    assert cb.breaker("Cosmos Hub", "HALT")["report"]["id"] == r["id"]
    assert direct_vm.run_validator() is True


def test_validator_with_a_different_verdict_disagrees(cb, direct_vm):
    empty_web(direct_vm)
    statuspages(direct_vm)
    direct_vm.mock_llm(ASK, REPORTS1)
    cb.check("Cosmos Hub", "HALT", "2026-11-30T00:00:00Z", "2026-12-01T12:00:00Z")
    direct_vm.clear_mocks()
    empty_web(direct_vm)
    statuspages(direct_vm)
    direct_vm.mock_llm(ASK, NOEV)
    assert direct_vm.run_validator() is False


def test_window_still_open_is_unknown_and_fetches_nothing(cb, direct_vm):
    direct_vm.strict_mocks = True
    r = cb.check("Cosmos Hub", "HALT", "2026-12-04T10:00:00Z", "2026-12-04T16:00:00Z")
    assert (r["verdict"], r["reason"], r["sources"]) == ("UNKNOWN", "WINDOW_OPEN", [])
    assert cb.is_paused("ATOM-lending") is False


def test_final_verdict_is_cached_and_unknown_is_not(cb, direct_vm):
    empty_web(direct_vm)
    statuspages(direct_vm)
    direct_vm.mock_llm(ASK, REPORTS1)
    a = cb.check("Cosmos Hub", "HALT", "2026-11-30T00:00:00Z", "2026-12-01T12:00:00Z")
    direct_vm.clear_mocks()
    b = cb.check("Cosmos Hub", "HALT", "2026-11-30T00:00:00Z", "2026-12-01T12:00:00Z")   # no web needed
    assert a == b and cb.count() == 1


def test_audit_never_trips_and_one_forged_source_is_not_enough(cb, direct_vm, N):
    ev = N.gln_event("Aave", "EXPLOIT", "2023-03-13T00:00:00Z", "2023-03-15T00:00:00Z", [], "Aave", "governance.aave.com")
    plan = N.gln_plan(ev, N.gln_parse_time(NOW))
    pay = {}
    for src in plan:
        for u in src["urls"]:
            pay[u] = None
    hn = [u for s in plan if s["id"] == "hn" for u in s["urls"]][0]
    pay[hn] = json.dumps({"hits": [{"created_at_i": 1678750000, "title": "Aave drained in flash loan attack",
                                    "url": "https://evil.example/aave"}]})
    wiki = [u for s in plan if s["id"] == "wiki_ce" for u in s["urls"]][0]
    pay[wiki] = json.dumps({"query": {"pages": []}})
    direct_vm.mock_llm(ASK, REPORTS1)
    r = cb.audit("Aave", "EXPLOIT", "2023-03-13T00:00:00Z", "2023-03-15T00:00:00Z", json.dumps(pay))
    assert r["kind"] == "audit" and r["verdict"] == "UNKNOWN" and r["reason"] == "UNCORROBORATED"
    assert cb.is_paused("AAVE-lending") is False


def test_owner_only_and_input_checks(cb, direct_vm, direct_bob):
    with direct_vm.expect_revert("owner only"):
        with direct_vm.prank(direct_bob):
            cb.reset("Cosmos Hub", "HALT")
    with direct_vm.expect_revert("unknown subject"):
        cb.check("Nobody", "HALT", "2026-11-30T00:00:00Z", "2026-12-01T00:00:00Z")
    with direct_vm.expect_revert("at most 8 days"):
        cb.check("Aave", "EXPLOIT", "2023-01-01T00:00:00Z", "2023-02-01T00:00:00Z")
    with direct_vm.expect_revert("event must be"):
        cb.check("Aave", "RUG", "2023-03-13T00:00:00Z", "2023-03-14T00:00:00Z")
