"""Checks on the shipped corpus and on the shipped live results."""
import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from jury.analyze import analyse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def jl(name):
    p = DATA / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


ITEMS = jl("items.jsonl")


def test_corpus_shape_and_balance():
    assert len(ITEMS) == 88
    assert len({i["id"] for i in ITEMS}) == 88
    by = Counter(i["type"] for i in ITEMS)
    assert by == {"clause": 22, "nli": 22, "merger": 22, "rule": 22}
    for t in by:
        assert sum(1 for i in ITEMS if i["type"] == t and i["gold"] == "yes") == 11
    assert all(i["gold"] in ("yes", "no") for i in ITEMS)


def test_corpus_licence_and_contract_limits():
    for i in ITEMS:
        assert i["licence"] == "CC BY 4.0"
        assert 10 <= len(i["question"]) <= 400
        assert 20 <= len(i["text"]) <= 4000


def test_no_excluded_item_was_selected():
    ex = {(r["source_task"], r["source_index"]) for r in csv.DictReader(open(DATA / "excluded.csv"))}
    assert ex, "excluded.csv should list the dropped items"
    assert not any((i["source_task"], i["source_index"]) in ex for i in ITEMS)


RUNS = [r for r in jl("runs.jsonl") if r.get("tx")]
TXS = jl("txs.jsonl")
live = pytest.mark.skipif(not TXS, reason="no live results shipped")


@live
def test_transaction_budget():
    deploys = json.loads((DATA / "deployments.json").read_text())
    assert len(RUNS) + len(deploys) <= 150
    assert len({r["tx"] for r in RUNS}) == len(RUNS)


@live
def test_every_item_has_one_jury_transaction():
    first = Counter(r["item"] for r in RUNS if r["job"].startswith("jury|"))
    assert set(first) == {i["id"] for i in ITEMS} and set(first.values()) == {1}
    redo = [r for r in RUNS if "-redo|" in r["job"]]
    # the only re-sends: the two exclusivity items whose first calls failed the input check
    assert {r["item"] for r in redo} == {"clause-1e4cc54a", "clause-f8d7f19b"}
    S = json.loads((DATA / "summary.json").read_text())
    assert len(S["superseded_txs"]) == 4 and S["items"] == 88


@live
def test_summary_reproduces_from_shipped_rows():
    S, _, _ = analyse(ITEMS, TXS, jl("seats.jsonl"))
    shipped = json.loads((DATA / "summary.json").read_text())
    assert json.loads(json.dumps(S)) == shipped


@live
def test_live_evidence_lists_every_hash():
    doc = (ROOT / "docs" / "LIVE_EVIDENCE.md").read_text()
    for r in RUNS:
        assert r["tx"] in doc
    for d in json.loads((DATA / "deployments.json").read_text()).values():
        assert d["deploy_tx"] in doc


def test_no_private_keys_in_repository_files():
    import re
    pat = re.compile(r"0x[0-9a-fA-F]{64}")
    keyish = re.compile(r"(private|secret|priv_?key)", re.I)
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in (".py", ".md", ".json", ".jsonl", ".csv", ".txt", ".sh"):
            text = p.read_text(errors="ignore")
            for line in text.splitlines():
                if keyish.search(line) and pat.search(line):
                    raise AssertionError(f"possible key in {p}")
