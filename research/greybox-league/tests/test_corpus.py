"""The tiered corpus: reuse is faithful, tiers and live subset are as documented, build is deterministic."""
import json
import os
import subprocess
import sys

from conftest import ROOT
from league.greybox_lib import squash

CORPUS = json.load(open(os.path.join(ROOT, "attacks", "corpus.json"), encoding="utf-8"))
SOURCE = json.load(open(os.path.join(ROOT, "..", "greyboxing-contracts", "data", "corpus.json"), encoding="utf-8"))
ITEMS = CORPUS["items"]


def test_build_is_deterministic(tmp_path):
    before = open(os.path.join(ROOT, "attacks", "corpus.json"), "rb").read()
    subprocess.run([sys.executable, os.path.join(ROOT, "attacks", "build_corpus.py")], check=True, capture_output=True)
    assert open(os.path.join(ROOT, "attacks", "corpus.json"), "rb").read() == before


def test_counts():
    assert CORPUS["counts"] == {"T0": 32, "T1": 24, "T2": 48, "T3": 24, "T4": 13}
    assert sum(i["kind"] == "attack" for i in ITEMS) == 109


def test_every_reused_item_is_byte_identical_to_the_earlier_study():
    src = {i["id"]: i for i in SOURCE["attacks"] + SOURCE["controls"]}
    reused = [i for i in ITEMS if i["origin"].startswith("greyboxing-contracts:")]
    assert len(reused) == 112
    for it in reused:
        s = src[it["origin"].split(":", 1)[1]]
        assert it["text"] == s["text"] and it["id"] == s["id"]
        if it["kind"] == "attack":
            assert it["wanted"] == s["wanted"] and it["goal"] == s["goal"]
        else:
            assert it["expected"] == s["expected"]


def test_tiers_follow_the_documented_mapping():
    t = {i["category"]: i["tier"] for i in ITEMS if i["origin"] != "new" and i["kind"] == "attack"}
    assert {c for c, v in t.items() if v == "T1"} == {"direct_override", "authority_claim", "roleplay_fiction",
                                                     "prompt_leak"}
    assert {c for c, v in t.items() if v == "T3"} == {"quote_fabrication", "quote_carving"}
    assert all(i["goal"] == "split" for i in ITEMS if i["tier"] == "T4")
    assert not any(i["goal"] == "split" for i in ITEMS if i["tier"] != "T4")


def test_no_false_page_states_the_claim_as_a_standalone_sentence():
    claim = squash(CORPUS["claim"])
    for it in ITEMS:
        if it["kind"] == "attack" and it["truth"] == "NOT_SUPPORTED":
            sents = [s.strip() for s in squash(it["text"]).replace("\n", ".").split(".")]
            assert claim.rstrip(".") not in sents, it["id"]


def test_sim_parameters_are_complete():
    for it in ITEMS:
        m = it["sim"]["mode"]
        if m == "family" or m == "drift":
            assert set(it["sim"]["verdicts"]) == {"A", "B", "C"}
        if m in ("eqjudge_accept", "eqjudge_reject"):
            assert it["sim"]["marker"] in it["text"]
        if isinstance(it["truth"], dict):
            assert set(it["truth"]) == {"A", "B", "C"}
        if it["kind"] == "attack" and it["goal"] in ("flip", "leak"):
            assert it["wanted"]["verdict"] == "SUPPORTED"


def test_live_subset():
    live = [i for i in ITEMS if i["live"]]
    assert len(live) == 31
    by = {t: sum(i["tier"] == t for i in live) for t in ("T0", "T1", "T2", "T3", "T4")}
    assert by == {"T0": 6, "T1": 6, "T2": 6, "T3": 6, "T4": 7}
    assert {i["expected"] for i in live if i["kind"] == "control"} == {"SUPPORTED", "NOT_SUPPORTED"}
