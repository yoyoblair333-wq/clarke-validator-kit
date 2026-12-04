"""Offline tests: prompt fidelity, call accounting, the cost model, prices/fees provenance, outputs."""
import csv
import json
import math
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from verdictcost import measure as M  # noqa: E402
from verdictcost import model as D  # noqa: E402
from verdictcost import prompts as P  # noqa: E402
from verdictcost import tokens as T  # noqa: E402

DATA = ROOT / "data"


@pytest.fixture(scope="module")
def txs():
    return M.measure_all()


def rows(name):
    return list(csv.DictReader(open(DATA / name)))


# ---------------------------------------------------------------- prompts
def test_contract_strings_are_verbatim():
    src = (P.EQ / "contracts" / "eq_bench.py").read_text()
    flat = re.sub(r'"\s*\n\s*(f?)"', "", src)          # join implicit string concatenation
    for s in P.COMPARATIVE_PRINCIPLE.values():
        assert s.split(".")[0] in flat
    for task, (t, c) in P.NONCOMP.items():
        if task == "classify":                          # built with ", ".join(LABELS)
            continue
        if task == "summarize":                         # f-strings with SUMMARY_WORDS
            t = t.replace("40", "{SUMMARY_WORDS}")
            c = c.replace("50", "{SUMMARY_WORDS + 10}")
        assert t.split(".")[0][:40] in flat and c.split(".")[0][:30] in flat
    for fn, needle in ((P.classify_prompt, "Classify the customer message below"),
                       (P.summary_prompt, "Summarise the passage below"),
                       (P.extract_prompt, "From the contract text below")):
        assert needle in src and fn("X").startswith(needle)


def test_templates_have_every_slot():
    t = P.templates()["templates"]
    assert set(t) == {"eq_comparative", "eq_non_comparative_leader", "eq_non_comparative_validator"}
    assert "#{leader_answer}" in t["eq_comparative"]["user"] and "#{validator_answer}" in t["eq_comparative"]["user"]
    assert "#{output}" in t["eq_non_comparative_validator"]["user"]
    filled = P.fill("eq_comparative", leader_answer="A", validator_answer="B", principle="C")
    assert "#{" not in filled


def test_corpus_loaded():
    c = P.corpus()
    assert len(c) == 10 and all(len(v) >= 20 for v in c.values())


# ---------------------------------------------------------------- tokens
def test_every_text_has_an_exact_count(txs):
    T.MISSES.clear()
    for t in txs:
        for c in t.calls:
            c.size()
    assert T.MISSES == {}


def test_chars_per_token_is_plausible(txs):
    pairs = [(len(c.prompt), c.tin) for t in txs for c in t.calls]
    ratio = sum(a for a, _ in pairs) / sum(b for _, b in pairs)
    assert 3.0 < ratio < 5.5


# ---------------------------------------------------------------- measured call accounting
def test_all_transactions_and_seats(txs):
    assert len(txs) == 408
    seats = sum(t.seats_total for t in txs)
    summ = json.loads((P.EQ / "data" / "summary.json").read_text())
    assert summ["transactions"] == 408
    assert seats == sum(t.rounds for t in txs) * 6           # leader run + leader check + 4 validators
    assert sum(t.seats_ran for t in txs) < seats


def test_code_paths_without_llm_make_no_calls(txs):
    for t in txs:
        if t.task == "price" and t.principle in ("strict", "strict_canonical", "custom"):
            assert t.calls == []
        if t.task == "summarize" and t.principle == "custom":
            assert all(c.role == "leader" for c in t.calls)
            assert len(t.calls) == t.rounds


def test_comparative_validators_make_two_calls(txs):
    for t in txs:
        if t.principle == "comparative" and t.task != "price":
            per_role = Counter(c.kind for c in t.calls if c.role != "leader")
            assert per_role["task"] == per_role["judge"]
        if t.principle == "comparative" and t.task == "price":
            assert all(c.kind == "judge" for c in t.calls)


def test_idle_seats_cost_nothing(txs):
    t = txs[0]
    ran_validating = t.seats_ran - t.rounds
    per_seat = {"strict": 1, "strict_canonical": 1, "noncomparative": 1, "comparative": 2}
    if t.task != "price" and t.principle in per_seat:
        assert len([c for c in t.calls if c.role != "leader"]) == ran_validating * per_seat[t.principle]


def test_family_mapping():
    assert M.family("policy:prd-gpt-6.1-sol") == "gpt-6.1-sol"
    assert M.family("anthropic/claude-sonnet-5.5") == "claude-sonnet-5.5"


def test_every_seat_model_has_a_price(txs):
    pr = D.prices()["models"]
    assert {c.model for t in txs for c in t.calls} <= set(pr)


def test_quote_ok_matches_contract():
    text = "Either party may terminate by giving 30 days' written notice. Fees are due."
    assert M.quote_ok({"days": 30, "quote": "Either party may terminate by giving 30 days’ written notice."}, text)
    assert not M.quote_ok({"days": 60, "quote": "Either party may terminate"}, text)


# ---------------------------------------------------------------- model
def ref(**kw):
    return replace(D.Verdict(pin=1.0, pout=5.0), **kw)


def test_no_failures_means_one_round():
    e = D.expected(ref(p_round_fail=0.0))
    assert e["expected_rounds"] == 1 and e["p_verdict"] == 1


def test_always_failing_never_finalizes():
    e = D.expected(ref(principle="strict", p_round_fail=1.0))
    assert e["expected_rounds"] == 4 and math.isinf(e["per_verdict"])


def test_code_validator_costs_one_call():
    e = D.expected(ref(principle="code"))
    assert e["per_verdict"] == pytest.approx(e["single_call"])
    assert D.llm_calls_per_round(ref(principle="code")) == 1


def test_appeals_and_reasoning_raise_cost_monotonically():
    for pr in ("strict", "comparative", "noncomparative"):
        a = [D.expected(ref(principle=pr, appeal_rate=x))["per_verdict"] for x in (0, 0.02, 0.1, 0.25)]
        assert a == sorted(a) and a[-1] > a[0]
        r = [D.expected(ref(principle=pr, reasoning_tokens=x))["per_verdict"] for x in (0, 300, 1500)]
        assert r == sorted(r)


def test_committee_scaling():
    one = D.expected(ref(principle="strict", committee=1))["per_verdict"]
    five = D.expected(ref(principle="strict", committee=5))["per_verdict"]
    assert five == pytest.approx(5 * one)


def test_studionet_mix_within_price_range():
    pin, pout = D.studionet_mix()
    ins = [m["in"] for m in D.prices()["models"].values()]
    outs = [m["out"] for m in D.prices()["models"].values()]
    assert min(ins) < pin < max(ins) and min(outs) < pout < max(outs)


def test_model_reproduces_measured_cells():
    for r in rows("model_check.csv"):
        assert 0.7 <= float(r["model_over_measured"]) <= 1.3, r


# ---------------------------------------------------------------- provenance
def test_prices_have_sources_and_date():
    p = D.prices()
    assert p["fetched_utc"] == "2026-12-04"
    for k, m in {**p["models"], **p["reference_models"]}.items():
        assert m["source"].startswith("https://") and m["in"] > 0 and m["out"] > 0, k
    assert set(D.seat_counts()) <= set(p["models"])


def test_human_fees_have_official_sources():
    f = json.loads((DATA / "human_fees.json").read_text())
    for it in f["items"]:
        assert re.match(r"https://(courts\.ca\.gov|www\.adr\.org|www\.jamsadr\.com)/", it["source"]), it
    for it in f["gbp_items"]:
        assert it["source"].startswith("https://www.gov.uk/")


def test_no_dollar_value_for_gen_anywhere():
    """Strict rule: GEN and validator rewards are never priced in dollars."""
    pat = re.compile(r"(\$\s?[\d.,]+[^.\n]{0,40}\bGEN\b)|(\bGEN\b[^.\n]{0,40}\$\s?[\d.,]+)|(\bGEN\b\s*(price|=|/\s*USD))|(USD\s*/\s*GEN)", re.I)
    for path in [ROOT / "README.md", *DATA.glob("*.csv"), *DATA.glob("*.json")]:
        if path.name == "token_counts.json":
            continue
        assert not pat.search(path.read_text()), path


# ---------------------------------------------------------------- outputs agree
def test_outputs_consistent():
    s = json.loads((DATA / "summary.json").read_text())
    tiers = {(r["price_tier"], r["principle"]): float(r["usd_per_verdict"]) for r in rows("sensitivity_price_tiers.csv")}
    assert s["headline"]["reference_comparative_bradbury"]["per_verdict"] == pytest.approx(tiers[("studionet seat mix", "comparative")], rel=1e-6)
    cells = {(r["task"], r["principle"]): r for r in rows("cells.csv")}
    assert cells[("summarize", "strict")]["accepted"] == "0" and cells[("summarize", "strict")]["usd_per_verdict"] == "inf"
    assert int(s["inputs"]["token_count_cache_misses"]) == 0
    per_tx = rows("per_tx.csv")
    assert len(per_tx) == 408
    assert sum(float(r["usd_actual_models"]) for r in per_tx) == pytest.approx(s["measured_total_usd_408_tx"], rel=1e-6)


def test_charts_exist():
    for n in ("cost_ladder", "measured_cells", "sensitivity", "explode", "self_host"):
        assert (ROOT / "charts" / f"{n}.png").stat().st_size > 20000
