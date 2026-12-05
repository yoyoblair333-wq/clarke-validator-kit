"""Data integrity: the gold seat table, the binary identity, pre-registration ordering."""
import json
from datetime import datetime
from pathlib import Path

from decor import data, estimate

ROOT = Path(__file__).resolve().parents[1]


def test_table_counts():
    rows = data.load()
    by = data.rounds_of(rows)
    assert len(rows) == 1323 and len(by) == 380
    assert len({r["seat"] for r in rows}) == 20


def test_rebuild_is_identical():
    a = (ROOT / "data" / "seats_gold.csv").read_bytes()
    data.build()
    assert (ROOT / "data" / "seats_gold.csv").read_bytes() == a


def test_binary_identity_holds_everywhere():
    rows = data.load()
    by = data.rounds_of(rows)
    estimate.ledger(by, set(by), set())   # asserts "answers differ <=> exactly one wrong" on every pair


def test_splits_disjoint_and_cover():
    rows = data.load()
    by = data.rounds_of(rows)
    for tr, te in data.splits(rows).values():
        assert not (tr & te) and (tr | te) == set(by)


def test_prereg_before_results():
    p = json.loads((ROOT / "data" / "prereg.json").read_text())
    t = datetime.fromisoformat(p["written_utc"].replace("Z", "+00:00"))
    s = json.loads((ROOT / "data" / "summary.json").read_text())
    assert t < datetime.fromisoformat(s["generated_utc"].replace("Z", "+00:00"))
