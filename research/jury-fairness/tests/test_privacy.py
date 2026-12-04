"""Outputs never name or point at an operator: no validator name and no validator, owner
or operator address appears in any written file (anonymised IDs only)."""
import csv
import json
import re

from jury.inputs import HERE, SRC

FILES = [p for p in list((HERE / "data").glob("*.csv")) + list((HERE / "data").glob("*.json"))
         + [HERE / "README.md"] if p.exists()]


def _needles():
    names, addrs = set(), set()
    with open(SRC["validators_csv"]) as f:
        for r in csv.DictReader(f):
            if r["network"] == "bradbury":
                if len(r["name"]) > 3 and r["name"] != "test":   # "test" is a placeholder name
                    names.add(r["name"])
                for k in ("validator_wallet", "owner", "operator"):
                    addrs.add(r[k].lower())
    for row in json.load(open(SRC["epochs"]))["rows"]:
        if len(row[0]) > 3 and not row[0].startswith("("):
            names.add(row[0])
    return names, addrs


def test_no_names_or_addresses_in_outputs():
    names, addrs = _needles()
    assert len(names) > 40 and len(addrs) > 100
    for p in FILES:
        text = p.read_text()
        low = text.lower()
        for a in addrs:
            assert a not in low and a[2:] not in low, (p.name, "address")
        for n in names:
            assert not re.search(rf"(?<![A-Za-z]){re.escape(n)}(?![A-Za-z])", text), (p.name, n)
