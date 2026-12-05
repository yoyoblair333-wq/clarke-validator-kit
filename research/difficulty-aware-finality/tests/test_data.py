"""The round table matches the pre-registered definitions."""
from dfin import data, evaluate


def test_counts_and_definitions():
    rows = data.load()
    assert len(rows) == 365
    acc = [r for r in rows if r["a"] > r["d"]]
    assert len(acc) == 340 and sum(r["err"] for r in acc) == 68
    assert all(r["err"] in (0, 1) and r["abstain"] in (0, 1) for r in rows)
    assert {r["source"] for r in rows} == {"jvs", "jbr", "pmr", "mlc", "odsec"}


def test_splits_disjoint_and_complete():
    rows = data.load()
    ids = {r["round_id"] for r in rows}
    for c, t in evaluate.splits(rows).values():
        assert not (c & t) and (c | t) == ids


def test_reruns_stay_inside_half():
    rows = data.load()
    c, t = evaluate.splits(rows)["S_time"]
    rr = evaluate.reruns(rows, c)
    assert set(rr) == c
    fam = {r["round_id"]: r["family"] for r in rows}
    for rid, (k, j) in rr.items():
        assert k == sum(1 for r in rows if r["round_id"] in c and r["family"] == fam[rid]
                        and r["tx"] != next(x["tx"] for x in rows if x["round_id"] == rid))
