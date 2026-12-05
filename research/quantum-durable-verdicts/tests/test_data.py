"""Checks on the saved study data: bundles, on-chain outcomes, CBOM, inventory, manifest."""
import copy, csv, glob, hashlib, json, os

import pytest

from conftest import ROOT, load
from qdv import receipt

DATA = os.path.join(ROOT, "data")
need_run = pytest.mark.skipif(not os.path.exists(os.path.join(DATA, "summary.json")), reason="no studionet data yet")


def bundles(sub="bundles"):
    return [json.load(open(p)) for p in glob.glob(os.path.join(DATA, sub, "*.json"))]


def pinned(path="data/committee.json"):
    c = load(path)
    return {k: c[k] for k in ("root", "threshold", "size", "pin")}


@need_run
def test_all_bundles_check_offline_and_chain_matches_contract():
    onc = load("data/onchain_records.json")
    r = receipt.check_chain(bundles(), pinned())
    assert r["ok"], r["problems"] + [x["reasons"] for x in r["bundles"] if not x["ok"]]
    assert r["head"] == onc["info"]["head"] and onc["info"]["committee_pin"] == pinned()["pin"]
    assert onc["info"]["seq"] == len(r["bundles"])


@need_run
def test_tampered_bundle_fails_offline():
    pin = pinned()
    b = sorted(bundles(), key=lambda x: x["body"]["seq"])
    edited = copy.deepcopy(b)
    edited[0]["verdict"]["outcome"] = "SOMETHING ELSE"
    assert not receipt.check_chain(edited, pin)["ok"]
    swapped = copy.deepcopy(b)
    swapped[1]["cosigs"] = swapped[2]["cosigs"]
    assert not receipt.check_chain(swapped, pin)["ok"]
    assert not receipt.check_chain(b, pinned("data/reuse_test/committee.json"))["ok"]
    lowered = copy.deepcopy(b)                       # a body that states threshold 1 is refused
    lowered[3]["body"]["threshold"] = 1
    assert not receipt.check_chain(lowered, pin)["ok"]


EXPECTED_REASON = {"neg-below-threshold": "below threshold", "neg-tampered-sig": "invalid LMS signature",
                   "neg-wrong-body": "invalid LMS signature", "neg-outsider-key": "key not in committee",
                   "neg-duplicate-key": "duplicate signer", "neg-leaf-reuse": "LMS leaf already used"}


@need_run
def test_negative_cases_rejected_for_the_right_reason():
    rows = list(csv.DictReader(open(os.path.join(DATA, "negative_cases.csv"))))
    assert len(rows) == 6
    for r in rows:
        assert r["rejected_on_chain"] == "True" and r["offline_detected"] == "True", r
        assert EXPECTED_REASON[r["job"].split(":")[0]] in r["message"], r
    rt = [r for r in rows if r["job"].startswith("neg-leaf-reuse")]
    assert len(rt) == 1 and rt[0]["contract"] == "reusetest"      # the leaf burn is confined to the test key


@need_run
def test_leaf_audit_no_production_leaf_burned():
    a = load("data/leaf_audit.json")
    assert a["production"]["published_signatures"] > 0 and a["production"]["burned_leaves"] == []
    assert len(a["reusetest"]["burned_leaves"]) == 1
    com, rt, old = load("data/committee.json"), load("data/reuse_test/committee.json"), load("data/superseded-v1/committee.json")
    assert not set(com["public_keys"]) & (set(rt["public_keys"]) | set(old["public_keys"]))


def test_superseded_v1_is_labelled_and_refused():
    sup = load("data/superseded-v1/SUPERSEDED.json")
    assert "do not trust" in sup["status"].lower() and sup["burned"] == {"key_index": 0, "q": 3}
    old = [json.load(open(p)) for p in glob.glob(os.path.join(DATA, "superseded-v1", "bundles", "*.json"))]
    assert old and not receipt.check_chain(old, pinned())["ok"]
    with pytest.raises(TypeError):                   # the v1 calling convention (a bare root) is refused
        receipt.check_bundle(old[0], sup["root"])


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
