"""Outputs never name or point at a Bradbury operator: no validator name and no validator, owner
or operator address appears in any written file (anonymised ranks only)."""
import csv
import gzip
import re

from reveal.inputs import HERE, SRC

FILES = [p for p in list((HERE / "data").glob("*.csv")) + list((HERE / "data").glob("*.json"))
         + [HERE / "README.md"] + list((HERE / "charts").glob("*.png")) if p.exists()]


def _needles():
    names, addrs = set(), set()
    with open(SRC["validators_csv"]) as f:
        for r in csv.DictReader(f):
            if r["network"] == "bradbury":
                if len(r["name"]) > 3 and r["name"] != "test":
                    names.add(r["name"])
                for k in ("validator_wallet", "owner", "operator"):
                    addrs.add(r[k].lower())
    return names, addrs


def test_no_names_or_addresses_in_outputs():
    names, addrs = _needles()
    assert len(names) > 40 and len(addrs) > 100
    texts = [(p.name, p.read_bytes().decode("latin-1")) for p in FILES]
    gz = HERE / "data" / "studionet_rounds.jsonl.gz"
    if gz.exists():
        texts.append((gz.name, gzip.open(gz, "rt").read()))
    for name, text in texts:
        low = text.lower()
        for a in addrs:
            assert a not in low and a[2:] not in low, (name, "address")
        if name.endswith(".png"):
            continue
        for n in names:
            assert not re.search(rf"(?<![A-Za-z]){re.escape(n)}(?![A-Za-z])", text), (name, n)
