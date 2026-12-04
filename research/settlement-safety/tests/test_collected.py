"""The collector parser, on a synthetic file with known answers (no network)."""
import json

import pytest

from settlement import collected, inputs, risk

TX = {k: "0x" + str(k) * 64 for k in range(1, 6)}


def fixture(tmp_path):
    ev, bt = [], {}

    def add(b, i, kind, tx, a=None, rv=None, ts=None):
        ev.append([b, i, kind, TX[tx], a, rv])
        if ts is not None:
            bt[b] = ts
    # tx1: accepted, never appealed, finalized at +1810
    add(10, 0, "New", 1, "0xc1"); add(11, 0, "Accepted", 1, ts=1000); add(500, 0, "Finalized", 1, ts=2810)
    # tx2: accepted, appealed at +40, appeal round closes majority disagree at +60 (overturn), re-accepted
    add(20, 0, "New", 2, "0xc1"); add(21, 0, "Accepted", 2, ts=2000); add(30, 0, "Appeal", 2, "0xab", ts=2040)
    add(31, 0, "Revealed", 2, None, [4, 1, 2], ts=2060); add(40, 0, "Accepted", 2, ts=2100); add(600, 0, "Finalized", 2, ts=3950)
    # tx3: accepted, appealed at +5, upheld
    add(50, 0, "New", 3, "0xc2"); add(51, 0, "Accepted", 3, ts=3000); add(52, 0, "Appeal", 3, "0xab", ts=3005)
    add(53, 0, "Revealed", 3, None, [1, 1, 1], ts=3020); add(700, 0, "Finalized", 3, ts=4830)
    # tx4: leader timeout, leader appeal at +1300, then Accepted
    add(60, 0, "New", 4, "0xc2"); add(61, 0, "LeaderTimeout", 4, ts=5000); add(62, 0, "Appeal", 4, "0xab", ts=6300)
    add(63, 0, "Accepted", 4, ts=6330); add(800, 0, "Finalized", 4, ts=8200)
    # tx5: accepted but not finalized in range: excluded from the risk set
    add(70, 0, "New", 5, "0xc1"); add(71, 0, "Accepted", 5, ts=7000)
    d = {"schema": "settlement-safety-collected/v1", "deployment": "test", "range": [0, 900], "complete": True,
         "transactions": 5, "appealedTransactions": 3, "blocksTimed": len(bt), "blocksNeeded": len(bt),
         "timestampMode": "all", "events": ev, "blockTimes": {str(k): v for k, v in bt.items()}}
    p = tmp_path / "test.json"
    p.write_text(json.dumps(d))
    return p


def test_cohorts(tmp_path):
    c = collected.cohorts(collected.load_file(fixture(tmp_path)))
    a, n = c["accepted"], c["no_result"]
    assert a["n"] == 3 and n["n"] == 1
    assert a["appeal_times"] == [5, 40]
    assert a["change_times_conservative"] == [60] and a["change_times_vote_record"] == [60]
    assert n["appeal_times"] == [1300] and n["change_times_conservative"] == [1330]
    assert a["earliest_finalization_s"] == 1810
    assert c["contracts_with_appeals"] == 2
    rows = risk.residual_table(inputs.load(), a, [0, 30])
    assert rows[0].appeals_later == 2 and rows[1].appeals_later == 1


def test_rejects_other_files(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"schema": "something-else"}))
    with pytest.raises(ValueError):
        collected.load_file(p)
