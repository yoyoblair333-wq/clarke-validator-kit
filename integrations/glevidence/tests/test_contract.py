"""EvidenceCourt in gltest direct mode: the real GenVM v0.2.16 Python SDK in-process, web and model
mocked by regex. `direct_vm.run_validator()` replays the validator function through the CURRENT
mocks, so changing the web mock between the leader run and the replay simulates a validator that
saw a different page, and changing it after the verdict simulates the page changing before an appeal."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import gle as G

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "evidence_court.py")
URL = "https://api.example.org/weather?city=london"
ARCHIVE = "https://raw.githubusercontent.com/o/r/main/evidence/x.txt"
Q = "Does this weather report say the current temperature is above 0 degrees Celsius?"
SHIELD = r"You answer ONE task about untrusted content"
YES, NO = json.dumps({"answer": "YES"}), json.dumps({"answer": "NO"})
BODY1 = b'{"generationtime_ms":0.031,"current_weather":{"temperature":7.4,"time":"2026-12-04T10:00"}}'
BODY1_REGEN = b'{"current_weather":{"time":"2026-12-04T10:00","temperature":7.4},"generationtime_ms":0.057}'
BODY2 = b'{"generationtime_ms":0.029,"current_weather":{"temperature":-1.2,"time":"2026-12-04T11:00"}}'
DROP = json.dumps({"profile": "json", "drop": ["generationtime_ms"]})


@pytest.fixture
def ec(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def web(vm, body, url=URL, status=200, ctype=b"application/json"):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": ctype}, "body": body}})


def setup(vm, body=BODY1, answer=YES, extra=()):
    vm.clear_mocks()
    web(vm, body)
    for u, b in extra:
        web(vm, b, url=u, ctype=b"text/plain")
    vm.mock_llm(SHIELD, answer)


def test_build_is_current_and_lint_clean():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"], capture_output=True).returncode == 0
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    if r.returncode == 127:
        pytest.skip("genvm-lint not installed")
    assert r.returncode == 0, r.stdout + r.stderr


def test_capture_records_hash_and_returns_snapshot(ec, direct_vm):
    setup(direct_vm)
    r = ec.capture(URL, "GET", DROP, "exact")
    snap = b'{"current_weather":{"temperature":7.4,"time":"2026-12-04T10:00"}}'
    ev = r["evidence"]
    assert r["snapshot"].encode() == snap
    assert ev["sha256"] == G.gle_sha256(snap) and ev["cid"] == G.gle_cid(snap) and ev["status"] == 200
    assert ev["fetched_at"].endswith("Z") and ev["url"] == URL
    assert ec.get(r["id"])["evidence"] == ev
    assert direct_vm.run_validator() is True


def test_validator_with_same_data_reserialised_agrees(ec, direct_vm):
    setup(direct_vm)
    ec.capture(URL, "GET", DROP, "exact")
    setup(direct_vm, BODY1_REGEN)           # key order and generation time differ, evidence the same
    assert direct_vm.run_validator() is True


def test_validator_that_saw_other_data_disagrees(ec, direct_vm):
    setup(direct_vm)
    ec.capture(URL, "GET", DROP, "exact")
    setup(direct_vm, BODY2)
    assert direct_vm.run_validator() is False


def test_raw_profile_splits_where_canonical_agrees(ec, direct_vm):
    setup(direct_vm)
    ec.capture(URL, "GET", "raw", "exact")
    setup(direct_vm, BODY1_REGEN)
    assert direct_vm.run_validator() is False


def test_judge_appeal_after_page_changed(ec, direct_vm):
    setup(direct_vm, BODY1, YES)
    v = ec.judge(Q, URL, "GET", DROP, "exact")
    assert v["answer"] == "YES" and v["status"] == "OK"
    # the model was shown the evidence snapshot byte for byte: glshield's input digest is its sha256 prefix
    assert ec.get(v["id"])["digest"] == v["evidence"]["sha256"][:16]
    snapshot = v["snapshot"]
    setup(direct_vm, BODY2, NO)              # the page changed after the verdict
    rc = ec.recheck(v["id"])
    assert rc["same_snapshot"] is False and rc["live"]["sha256"] != v["evidence"]["sha256"]
    setup(direct_vm, BODY2, YES)             # the appeal jury reads the archived snapshot, not the page
    a = ec.appeal(v["id"], snapshot)
    assert a["evidence_verified"] is True and a["check"] == "MATCH" and a["upheld"] is True and a["same_digest"]


def test_appeal_rejects_tampered_snapshot_without_model(ec, direct_vm):
    setup(direct_vm, BODY1, YES)
    v = ec.judge(Q, URL, "GET", DROP, "exact")
    direct_vm.clear_mocks()                  # no model and no web: rejection is deterministic
    a = ec.appeal(v["id"], v["snapshot"].replace("7.4", "-7.4"))
    assert a["evidence_verified"] is False and a["status"] == "EVIDENCE_REJECTED" and a["upheld"] is None


def test_failed_fetch_is_unknown_not_no(ec, direct_vm):
    direct_vm.clear_mocks()
    web(direct_vm, b"rate limited", status=429)
    direct_vm.mock_llm(SHIELD, NO)
    v = ec.judge(Q, URL, "GET", DROP, "exact")
    assert v["answer"] == "UNKNOWN" and v["status"] == "UNAVAILABLE" and v["evidence"]["ok"] is False


def test_verify_archive(ec, direct_vm):
    setup(direct_vm)
    v = ec.capture(URL, "GET", DROP, "exact")
    setup(direct_vm, extra=[(ARCHIVE, v["snapshot"].encode())])
    a = ec.verify_archive(v["id"], ARCHIVE)
    assert a["ok"] is True and a["reason"] == "MATCH"
    setup(direct_vm, extra=[(ARCHIVE, v["snapshot"].encode() + b"\n")])
    b = ec.verify_archive(v["id"], ARCHIVE)
    assert b["ok"] is False and b["reason"] == "SIZE_MISMATCH"


def test_views(ec, direct_vm):
    setup(direct_vm)
    v = ec.capture(URL, "GET", DROP, "exact")
    assert ec.check(v["id"], v["snapshot"])["ok"] is True
    assert ec.check(v["id"], v["snapshot"] + " ")["ok"] is False
    c = ec.canonical(BODY1.decode(), "application/json", DROP)
    assert c["sha256"] == v["evidence"]["sha256"]
    assert ec.info()["entries"] == 1


def test_bad_arguments_rejected(ec, direct_vm):
    setup(direct_vm)
    for args in (("http://a.b/", "GET", "auto", "exact"), (URL, "POST", "auto", "exact"),
                 (URL, "GET", "nope", "exact"), (URL, "GET", "auto", "fuzzy"),
                 (URL, "GET", '{"profile":"raw","drop":["x"]}', "exact")):
        with pytest.raises(Exception):
            ec.capture(*args)
