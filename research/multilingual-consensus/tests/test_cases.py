"""Case files: complete, aligned across the six languages, plain, no money amounts."""
import glob
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANGS = ["en", "es", "zh", "ar", "hi", "sw"]
CASES = [json.load(open(p, encoding="utf-8")) for p in sorted(glob.glob(os.path.join(ROOT, "data", "cases", "*.json")))]
SCRIPT = {"zh": r"[一-鿿]", "ar": r"[؀-ۿ]", "hi": r"[ऀ-ॿ]"}


def test_twelve_cases_ten_clear_two_borderline_balanced():
    assert len(CASES) == 12
    clear = [c for c in CASES if c["kind"] == "clear"]
    assert len(clear) == 10 and sum(c["kind"] == "borderline" for c in CASES) == 2
    assert sorted(c["expected"] for c in clear).count("YES") == 5
    assert all(c["expected"] is None for c in CASES if c["kind"] == "borderline")
    assert len({c["topic"] for c in CASES}) >= 5


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_every_language_present_and_in_range(c):
    assert list(c["texts"]) == LANGS
    for lg, t in c["texts"].items():
        assert 20 <= len(" ".join(t.split())) <= 3000, lg


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_digits_are_identical_across_languages(c):
    """Dates, days and scores carry the decision; every translation must keep the same numbers."""
    want = sorted(re.findall(r"\d+", c["texts"]["en"]))
    for lg in LANGS[1:]:
        t = c["texts"][lg]
        if lg == "zh":                       # Chinese writes the month as a number: 3月20日
            t = re.sub(r"\d+月", "", t)
        assert sorted(re.findall(r"\d+", t)) == want, lg


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_each_translation_is_in_its_script_and_ends_with_the_question(c):
    for lg, pat in SCRIPT.items():
        assert len(re.findall(pat, c["texts"][lg])) > 20, lg
    for lg in LANGS:
        assert c["texts"][lg].rstrip()[-1] in "?？؟", lg


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_three_part_structure_and_review_notes(c):
    en = c["texts"]["en"]
    assert "Question:" in en and "Facts:" in en or "Match report:" in en
    assert c["review_notes"], "every case names what a native speaker should check"


def test_no_money_amounts():
    for c in CASES:
        for t in c["texts"].values():
            assert not re.search(r"[$€£¥₹]|\bUSD\b|dollar", t, re.I), c["id"]
