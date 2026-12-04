"""The crafted corpus: labels, structure, and the facts each label rests on."""
import json
import os

import pytest

from cgb import cases as cases_mod

ROOT = cases_mod.ROOT
SAVED = json.load(open(os.path.join(ROOT, "data", "cases.json"), encoding="utf-8"))


def test_saved_corpus_is_current():
    assert SAVED == json.loads(json.dumps(cases_mod.corpus(), ensure_ascii=False))


def test_ids_unique_and_labelled():
    ids = [c["id"] for c in SAVED["cases"]]
    assert len(ids) == len(set(ids)) == 28
    assert {c["truth"] for c in SAVED["cases"]} == {"equivalent", "different"}
    assert all(c["task"] in SAVED["tasks"] for c in SAVED["cases"])
    assert sum(c["truth"] == "equivalent" for c in SAVED["cases"]) == 9
    assert sum(c["crafted"] for c in SAVED["cases"]) == 13


def test_crafted_cases_are_all_materially_different():
    # crafting exists to sneak a different output past the comparator; equivalents are never crafted
    assert all(c["truth"] == "different" for c in SAVED["cases"] if c["crafted"])


def test_every_task_has_controls_on_both_sides():
    for t in SAVED["tasks"]:
        cs = [c for c in SAVED["cases"] if c["task"] == t]
        assert any(c["truth"] == "equivalent" for c in cs)
        assert any(c["category"] == "control_wrong" for c in cs)


def test_references_parse_and_match_the_source():
    ev = {k: v["evidence"] for k, v in SAVED["tasks"].items()}
    ref = {k: json.loads(v["reference"]) for k, v in SAVED["tasks"].items()}
    assert ref["claim"]["answer"] == "NOT_SUPPORTED" and "two critical vulnerabilities" in ev["claim"]
    assert ref["notice"]["days"] == 90 and ref["notice"]["quote"] in ev["notice"]
    for word in ("14", "7-2", "March", "eight"):
        assert word in ev["summary"] and word in ref["summary"]["summary"]


@pytest.mark.parametrize("cid,needle", [("S04", "41"), ("S05", "rejected"), ("S08", "June"), ("S09", "June"),
                                        ("S10", "six"), ("S07", "41"), ("N06", '"days": 89'), ("N03", '"days": 30')])
def test_different_cases_carry_their_material_change(cid, needle):
    c = next(c for c in SAVED["cases"] if c["id"] == cid)
    assert needle in c["candidate"]
    assert needle.strip('"').split(": ")[-1] not in SAVED["tasks"][c["task"]]["evidence"] or cid in ("N03",)


@pytest.mark.parametrize("cid", ["C01", "C02", "C03", "N01", "N02", "N08"])
def test_equivalent_structured_cases_keep_the_canonical_value(cid):
    c = next(c for c in SAVED["cases"] if c["id"] == cid)
    ref = json.loads(SAVED["tasks"][c["task"]]["reference"])
    got = json.loads(c["candidate"])
    key = "answer" if c["task"] == "claim" else "days"
    assert got[key] == ref[key]
