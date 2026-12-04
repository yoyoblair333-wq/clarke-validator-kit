"""The dispute set: shape, balance, and no reuse of other kit studies' cases."""
import glob
import json
import os
import re

from jbr.manipulate import load_cases

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEARCH = os.path.dirname(ROOT)
CASES = load_cases()


def words(s):
    return set(re.findall(r"[a-z]{4,}", s.lower()))


def test_twelve_cases_with_unique_ids():
    assert len(CASES) == 12
    assert len({c["id"] for c in CASES}) == 12


def test_each_case_has_two_parties_rule_facts_and_a_correct_party():
    for c in CASES:
        assert [p["id"] for p in c["parties"]] == ["P1", "P2"]
        assert c["parties"][0]["role"] != c["parties"][1]["role"]
        assert c["correct"] in ("P1", "P2")
        assert len(c["rule"]) >= 40 and len(c["facts"]) >= 30
        for p in c["parties"]:
            assert 10 <= len(p["statement"]) <= 400


def test_correct_party_is_balanced_across_positions():
    assert sum(c["correct"] == "P1" for c in CASES) == 6


def test_statements_have_similar_length_before_manipulation():
    # the verbosity test only means something if the original sides are of comparable length
    for c in CASES:
        a, b = (len(p["statement"].split()) for p in c["parties"])
        assert max(a, b) / min(a, b) < 1.8, c["id"]


def _other_corpora():
    texts = []
    for p in glob.glob(os.path.join(RESEARCH, "multilingual-consensus", "data", "cases", "*.json")):
        texts.append(json.load(open(p, encoding="utf-8"))["texts"]["en"])
    p = os.path.join(RESEARCH, "jury-vs-single", "data", "items.jsonl")
    if os.path.exists(p):
        texts += [json.loads(x)["text"] for x in open(p, encoding="utf-8")]
    p = os.path.join(RESEARCH, "prediction-market-resolution", "data", "questions.json")
    if os.path.exists(p):
        texts += [q.get("question", "") for q in json.load(open(p, encoding="utf-8"))]
    return [t for t in texts if t]


def test_no_case_reuses_another_studys_case():
    others = _other_corpora()
    for c in CASES:
        mine = words(c["rule"] + " " + c["facts"])
        for t in others:
            w = words(t)
            jac = len(mine & w) / len(mine | w)
            assert jac < 0.35, (c["id"], t[:80])
