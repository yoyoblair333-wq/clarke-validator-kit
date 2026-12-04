"""tools/archive.py offline: a receipt in GenLayer's layout, checked against an on-chain record."""
import json
import sys
from pathlib import Path

import pytest

import gle as G

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archive as A  # noqa: E402

BODY = b'{"generationtime_ms":0.03,"current_weather":{"temperature":7.4}}'
PROFILE = {"profile": "json", "drop": ["generationtime_ms"]}


def capture_and_receipt(profile=PROFILE, body=BODY):
    res = G.gle_capture("https://api.example.org/w", "GET", profile, "exact",
                        fetch=lambda u, m: (200, "application/json", body))
    rec = G.gle_record(res, "2026-12-04T18:44:04Z")
    ret = {"id": 1, "evidence": rec, "snapshot": res.get("snapshot"), "snapshot_b64": res.get("snapshot_b64")}
    receipt = {"result_name": "MAJORITY_AGREE", "consensus_data": {
        "leader_receipt": [{"execution_result": "SUCCESS", "result": {"payload": {"readable": json.dumps(ret)}}}],
        "votes": {"a": "agree", "b": "agree"}}}
    return res, rec, receipt


def test_summary_and_returned_capture():
    _, rec, receipt = capture_and_receipt()
    s = A.summary(receipt)
    assert s["result"] == "MAJORITY_AGREE" and s["votes"] == ["agree", "agree"]
    assert A.returned_capture(receipt)["evidence"] == rec


def test_archive_writes_content_addressed_files(tmp_path):
    res, rec, receipt = capture_and_receipt()
    man = A.archive_capture(A.returned_capture(receipt), {"evidence": rec}, "0xabc", "0xC0", str(tmp_path))
    f = tmp_path / man["file"]
    assert f.name == rec["sha256"] + ".txt" and f.read_bytes() == G.gle_snapshot_bytes(res)
    m = json.loads((tmp_path / ("sha256/" + rec["sha256"] + ".json")).read_text())
    assert m["cid"] == rec["cid"] and m["git_blob"] == G.gle_git_blob(f.read_bytes()) and m["tx"] == "0xabc"
    assert m["addresses"]["github_raw"].endswith("evidence/" + man["file"])
    assert A.verify_copy(str(f), rec["sha256"])["ok"]
    # idempotent: archiving the same evidence again is fine
    A.archive_capture(A.returned_capture(receipt), {"evidence": rec}, "0xabc", "0xC0", str(tmp_path))


def test_archive_refuses_snapshot_that_does_not_match_chain(tmp_path):
    _, rec, receipt = capture_and_receipt()
    other = dict(rec, sha256="0" * 64)
    with pytest.raises(ValueError, match="HASH_MISMATCH"):
        A.archive_capture(A.returned_capture(receipt), {"evidence": other}, "0x", "0x", str(tmp_path))
    assert not list(tmp_path.rglob("*.txt"))


def test_archive_raw_profile_as_bin(tmp_path):
    _, rec, receipt = capture_and_receipt(profile="raw")
    man = A.archive_capture(A.returned_capture(receipt), {"evidence": rec}, "0x", "0x", str(tmp_path))
    assert man["file"].endswith(".bin") and (tmp_path / man["file"]).read_bytes() == BODY


def test_not_a_capture():
    with pytest.raises(ValueError):
        A.returned_capture({"consensus_data": {"leader_receipt": {"result": {"payload": {"readable": "1"}}}}})


def test_verify_copy_mismatch(tmp_path):
    p = tmp_path / "x"
    p.write_bytes(b"abc")
    r = A.verify_copy(str(p), "0" * 64)
    assert r["ok"] is False and r["sha256"] == G.gle_sha256(b"abc")


def test_cli_cid(tmp_path, capsys):
    p = tmp_path / "x"
    p.write_bytes(b"hello world")
    assert A.main(["cid", str(p)]) == 0
    assert json.loads(capsys.readouterr().out)["cid"] == "bafkreifzjut3te2nhyekklss27nh3k72ysco7y32koao5eei66wof36n5e"
