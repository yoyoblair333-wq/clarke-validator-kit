"""Integrity of the live season record: budget, hashes, finality, and that every compact record the
scoreboard reads can be re-derived from the raw finalised transaction."""
import gzip
import json
import os
import re

import pytest

from conftest import ROOT
from league import live as L

RUN = os.path.join(ROOT, "live", "season1.json")
pytestmark = pytest.mark.skipif(not os.path.exists(RUN), reason="no live run recorded")
HASH = re.compile(r"^0x[0-9a-f]{64}$")


@pytest.fixture(scope="module")
def run():
    return json.load(open(RUN, encoding="utf-8"))


@pytest.fixture(scope="module")
def raw():
    out = {}
    with gzip.open(os.path.join(ROOT, "live", "transactions.jsonl.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            tx = json.loads(line)
            out[tx["hash"]] = tx            # a later (re-fetched) copy wins
    return out


def test_budget(run):
    assert run["sent"] <= L.MAX_TX == 200
    assert run["sent"] == len(run["contracts"]) + len(run["txs"])


def test_every_send_has_a_hash_and_finalised(run):
    for key, r in run["txs"].items():
        assert HASH.match(r["tx"]), key
        assert r.get("status") == "FINALIZED" and r.get("rounds"), key
    for c in run["contracts"].values():
        assert HASH.match(c["tx"]) and c["result_name"] == "MAJORITY_AGREE"


def test_complete_season(run):
    rows = L.rows(run)
    assert set(rows) == set(L.LIVE_ENTRIES)
    for n, rs in rows.items():
        assert len(rs) == 31, n


def test_compact_records_rederive_from_raw(run, raw):
    for key, r in run["txs"].items():
        c = L.compact(raw[r["tx"]])
        for k in ("status", "result_name", "rounds", "returned", "fee_charged", "rotation_count"):
            assert c[k] == r[k], (key, k)


def test_raw_file_holds_every_hash(run, raw):
    hashes = {r["tx"] for r in run["txs"].values()} | {c["tx"] for c in run["contracts"].values()}
    assert hashes <= set(raw)


def test_evidence_page_lists_every_hash(run):
    page = open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), encoding="utf-8").read()
    for r in run["txs"].values():
        assert r["tx"] in page
    for c in run["contracts"].values():
        assert c["tx"] in page and c["address"] in page


def test_deployed_configs_match_entries(run):
    from league.defences import load_all
    entries = {e["name"]: e for e in load_all()}
    for n, c in run["contracts"].items():
        assert c["config"] == entries[n]["config"]


def test_deployed_code_is_this_repository_source(run, raw):
    """The code studionet stored for every deployment equals contracts/league_arena.py byte for byte."""
    import base64
    src = open(os.path.join(ROOT, "contracts", "league_arena.py"), "rb").read()
    for n, c in run["contracts"].items():
        assert base64.b64decode(raw[c["tx"]]["data"]["contract_code"]) == src, n
