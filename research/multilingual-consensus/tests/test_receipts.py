"""Parser on synthetic calldata and on the saved receipts."""
import base64
import glob
import json
import os

import pytest

from mlc.receipts import decode_result, parse_verdict, tx_row, final_outcome

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def enc(s):
    b = s.encode()
    n, out = (len(b) << 3) | 4, bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n:
            break
    return base64.b64encode(b"\x00" + bytes(out) + b).decode()


def test_decode_roundtrip_long_string_and_errors():
    s = json.dumps({"outcome": "NO", "reason_short": "x" * 300})
    assert decode_result(enc(s)) == {"status": "return", "value": s}
    assert decode_result(base64.b64encode(b"\x02idle").decode())["status"] == "vm_error"
    assert decode_result(base64.b64encode(b"\x01[EXPECTED] bad").decode())["status"] == "user_error"
    assert decode_result("") == {"status": "none"}


@pytest.mark.parametrize("val,want", [('{"outcome": "YES", "reason_short": "r"}', "YES"),
                                      ('{"outcome": "INVALID", "reason_short": ""}', "INVALID"),
                                      ('{"outcome": "maybe"}', None), ("not json", None)])
def test_parse_verdict(val, want):
    assert parse_verdict({"status": "return", "value": val})[0] == want


def test_non_majority_has_no_final_outcome():
    t = {"result_name": "UNDETERMINED", "rounds": [{"leader": [{"result": {"status": "return",
                                                                            "value": '{"outcome": "YES"}'}}]}]}
    assert final_outcome(t) is None


RUNS = [json.loads(x) for x in open(os.path.join(ROOT, "data", "runs.jsonl"), encoding="utf-8")] \
    if os.path.exists(os.path.join(ROOT, "data", "runs.jsonl")) else []
SAVED = [r for r in RUNS if r.get("tx") and os.path.exists(os.path.join(ROOT, "data", "tx", r["tx"] + ".json"))]


def test_saved_receipts_exist_for_every_sent_transaction():
    assert RUNS, "no runs saved"
    assert len(SAVED) == sum(1 for r in RUNS if r.get("tx"))


@pytest.mark.parametrize("run", SAVED, ids=[r["job"] for r in SAVED])
def test_saved_receipt_parses(run):
    t = json.load(open(os.path.join(ROOT, "data", "tx", run["tx"] + ".json"), encoding="utf-8"))
    case = json.load(open(os.path.join(ROOT, "data", "cases", run["case"] + ".json"), encoding="utf-8"))
    row = tx_row(run, t, case)
    assert row["rounds"] >= 1
    assert row["result_name"] == run.get("result_name") or (t.get("lifecycle") or {}).get("state") == "finalized"
    if row["result_name"] == "MAJORITY_AGREE":
        assert row["final_outcome"] in ("YES", "NO", "UNCLEAR", "INVALID")
    # the leader's raw base64 is kept, so the verifier can decode it independently
    lead = t["rounds"][-1]["leader"][0]
    assert lead.get("result_b64")
    assert decode_result(lead["result_b64"]) == lead["result"]
