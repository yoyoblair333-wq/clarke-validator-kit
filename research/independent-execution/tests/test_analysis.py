"""data/summary.json is consistent with data/seats.csv and data/transactions.csv."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(os.path.join(ROOT, "data", "summary.json")))
SEATS = list(csv.DictReader(open(os.path.join(ROOT, "data", "seats.csv"))))
TXS = list(csv.DictReader(open(os.path.join(ROOT, "data", "transactions.csv"))))
VOTING = [s for s in SEATS if s["role"] == "validator" and s["vote"] in ("agree", "disagree")]


def test_counts():
    assert len(TXS) == S["transactions"]["probes"]
    assert len(VOTING) == S["seats"]["voting"]
    can = [s for s in VOTING if s["label"] == "canary"]
    assert sum(s["vote"] == "disagree" for s in can) == S["honest"]["canary_caught"]["k"]
    assert len(can) == S["honest"]["canary_caught"]["n"]


def test_family_and_validator_tables_add_up():
    for name in ("by_family.csv", "by_validator.csv"):
        rows = list(csv.DictReader(open(os.path.join(ROOT, "data", name))))
        assert sum(int(r["seats"]) for r in rows) == len(VOTING)
        assert sum(int(r["canary_caught"]) for r in rows) == S["honest"]["canary_caught"]["k"]


def test_leaders_never_print_the_witness():
    assert S["leaders"]["printed_witness"] == 0


def test_no_validator_name_or_address_in_tables():
    for name in ("by_validator.csv", "by_family.csv"):
        assert "0x" not in open(os.path.join(ROOT, "data", name)).read()


def test_budget():
    assert S["transactions"]["sent_total"] <= 100
