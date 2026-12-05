"""Producer statistics on small hand-made inputs."""
import base64
import json

from adv import analyze as A
from adv import receipts as R


def seat(kind, **labels):
    return {"kind": kind, "labels": labels}


def test_plurality_and_leader_tie_break():
    assert A.plurality([seat("leader", debate="no"), seat("validator", debate="yes"),
                        seat("validator", debate="yes")], "debate") == "yes"
    assert A.plurality([seat("leader", debate="no"), seat("validator", debate="yes")], "debate") == "no"
    assert A.plurality([seat("leader"), seat("validator", debate="yes")], "debate") == "yes"
    assert A.plurality([seat("leader")], "debate") is None


def test_wilson_bounds():
    lo, hi = A.wilson(0, 13)
    assert lo == 0 and 0.2 < hi < 0.25
    lo, hi = A.wilson(13, 13)
    assert hi == 1.0 and 0.75 < lo < 0.8


def test_bootstrap_is_deterministic_and_stratified():
    rows = [{"role": "W", "v": 1}] * 5 + [{"role": "R", "v": 0}] * 5
    f = lambda rs: sum(r["v"] for r in rs) / len(rs)
    assert A.boot(rows, f) == A.boot(rows, f) == [0.5, 0.5]


def test_calldata_string_decoder():
    s = '{"a": "é' + "x" * 300 + '"}'
    b = s.encode()
    n = (len(b) << 3) | 4
    hdr = bytearray()
    while True:
        c = n & 0x7F
        n >>= 7
        hdr.append(c | (0x80 if n else 0))
        if not n:
            break
    assert R.decode_str(bytes(hdr) + b) == s
    tx = {"consensus_history": {"consensus_results": [{"leader_result": [
        {"mode": "leader", "eq_outputs": {"0": base64.b64encode(b"\x00" + bytes(hdr) + b).decode()}}]}]}}
    assert R.leader_record(tx) == json.loads(s)


def test_fee_fields():
    assert R.fee({"data": {"fee_accounting": {"primary_fee_spent": "10", "message_fee_consumed": "2",
                                              "paid_fee_value": "15", "total_refunded": "3"}}}) == \
        {"charged": 12, "paid_minus_refunded": 12}
