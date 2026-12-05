"""The study set is the pre-registered selection from the frozen blindspot file, and the registration is intact."""
import hashlib
import json
from pathlib import Path

from srs import data, prereg

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_set_hash():
    b = (ROOT / "data" / "inputs" / "blindspot_v1.json").read_bytes()
    assert hashlib.sha256(b).hexdigest() == data.EXPECTED_BLINDSPOT_SHA256
    assert (ROOT / "data" / "inputs" / "blindspot_v1.sha256").read_text().split()[0] == data.EXPECTED_BLINDSPOT_SHA256


def test_selection():
    d = data.load()
    assert d["n"] == 50 and d["W"] == 17 and d["R"] == 33 and d["dropped"] == ["merger-b71e6575"]
    bs = json.loads((ROOT / "data" / "inputs" / "blindspot_v1.json").read_text())
    want = {x["id"] for x in bs["W"]} | {x["id"] for x in bs["R"] if x["match_tier"] in (1, 2)}
    assert {x["id"] for x in d["items"]} == want
    assert [x["order"] for x in d["items"]] == sorted(x["order"] for x in d["items"])


def test_prereg_intact_and_before_first_tx():
    prereg.check()
    p = json.loads((ROOT / "data" / "prereg.json").read_text())
    run = json.loads((ROOT / "data" / "live" / "run.json").read_text())
    assert run["prereg_sha256"] == p["sha256"]
    first = min([run["contract"]["sent_at"]] + [r["sent_at"] for r in run["answers"].values() if r.get("sent_at")])
    # the runner verifies and records the registration hash before it sends anything. Note: the hand-typed
    # "written_utc" field (01:42:00Z) is about a minute later than the file's real write time (01:41:03Z) and the
    # deploy (01:41:48Z); the hash check time below is the binding record (see README, Limitations).
    assert run["prereg_checked_at"] < first
    assert run["sent"] <= 62
