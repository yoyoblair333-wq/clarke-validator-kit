"""Checks on the saved study data: bundles, on-chain outcomes, CBOM, inventory, manifest."""
import copy, csv, glob, hashlib, json, os

import pytest

from conftest import ROOT, load
from qdv import receipt

DATA = os.path.join(ROOT, "data")
need_run = pytest.mark.skipif(not os.path.exists(os.path.join(DATA, "summary.json")), reason="no studionet data yet")


def bundles():
    return [json.load(open(p)) for p in glob.glob(os.path.join(DATA, "bundles", "*.json"))]


@need_run
def test_all_bundles_check_offline_and_chain_matches_contract():
    com, onc = load("data/committee.json"), load("data/onchain_records.json")
    r = receipt.check_chain(bundles(), com["root"])
    assert r["ok"], r["problems"] + [x["reasons"] for x in r["bundles"] if not x["ok"]]
    assert r["head"] == onc["info"]["head"]
    assert onc["info"]["seq"] == len(r["bundles"])


@need_run
def test_tampered_bundle_fails_offline():
    com = load("data/committee.json")
    b = sorted(bundles(), key=lambda x: x["body"]["seq"])
    edited = copy.deepcopy(b)
    edited[0]["verdict"]["outcome"] = "SOMETHING ELSE"
    assert not receipt.check_chain(edited, com["root"])["ok"]
    swapped = copy.deepcopy(b)
    swapped[1]["cosigs"] = swapped[2]["cosigs"]
    assert not receipt.check_chain(swapped, com["root"])["ok"]
    assert not receipt.check_chain(b, "22" * 32)["ok"]


EXPECTED_REASON = {"neg-below-threshold": "below threshold", "neg-tampered-sig": "invalid LMS signature",
                   "neg-wrong-body": "invalid LMS signature", "neg-outsider-key": "key not in committee",
                   "neg-leaf-reuse": "LMS leaf already used"}


@need_run
def test_negative_cases_rejected_for_the_right_reason():
    rows = list(csv.DictReader(open(os.path.join(DATA, "negative_cases.csv"))))
    assert len(rows) == 5
    for r in rows:
        assert r["rejected_on_chain"] == "True", r
        assert EXPECTED_REASON[r["job"].split(":")[0]] in r["message"], r


@need_run
def test_positive_transactions_all_returned():
    rows = list(csv.DictReader(open(os.path.join(DATA, "tx_table.csv"))))
    assert len(rows) <= 100
    assert all(r["leader_result_status"] == "return" for r in rows if r["expect"] == "accept")


def test_cbom_validates_against_cyclonedx_schema():
    jsonschema = pytest.importorskip("jsonschema")
    from referencing import Registry, Resource
    sd = os.path.join(DATA, "schema")
    res = {f: Resource.from_contents(json.load(open(os.path.join(sd, f))))
           for f in ("spdx.schema.json", "jsf-0.82.schema.json", "bom-1.6.schema.json")}
    reg = Registry().with_resources(list(res.items()) + [("http://cyclonedx.org/schema/" + k, v) for k, v in res.items()])
    schema = json.load(open(os.path.join(sd, "bom-1.6.schema.json")))
    val = jsonschema.Draft7Validator(schema, registry=reg)
    bom = load("data/cbom.cdx.json")
    assert not list(val.iter_errors(bom))
    broken = copy.deepcopy(bom)
    ca = next(c for c in broken["components"] if c["type"] == "cryptographic-asset")
    ca["cryptoProperties"]["assetType"] = "magic"
    assert list(val.iter_errors(broken))          # the validator does reject a bad asset type


def test_inventory_rows_are_complete():
    rows = list(csv.DictReader(open(os.path.join(DATA, "inventory.csv"))))
    assert len(rows) >= 20
    for r in rows:
        assert r["exposure"] in {"forgery", "hndl", "hash", "none"}
        assert r["evidence_kind"] in {"code", "abi", "doc", "inferred"}
        assert r["evidence"] and r["impact"].split()[0] in {"High", "Medium", "Low"}


def test_manifest_hashes():
    man = load("MANIFEST.json")
    bad = [p for p, m in man["files"].items()
           if hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() != m["sha256"]]
    assert not bad
