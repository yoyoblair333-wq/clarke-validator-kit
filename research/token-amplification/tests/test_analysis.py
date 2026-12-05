"""Offline checks of the fee arithmetic, the cross-subsidy measure and the saved results."""
import hashlib
import json
import os

import pytest

from tokamp import feeterm, lineage, tokens
from tokamp.receipts import formula_gas, model_family

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")


def load(name):
    return json.load(open(os.path.join(DATA, name)))


class TestArithmetic:
    def test_formula_matches_execution_benchmark_points(self):
        assert formula_gas(1032) == 314_512          # noop
        assert formula_gas(1036) == 314_576          # one-letter agreed output (this study)
        assert formula_gas(1046) * 250_000_000 == 78_684 * 10 ** 9   # execution-benchmark both_1

    @pytest.mark.parametrize("k,want", [("policy:prd-gpt-6.1-sol", "gpt-6.1-sol"), ("openai/gpt-6.1-sol", "gpt-6.1-sol"),
                                        ("policy:prd-gemma-4-31b-it", "gemma-4-31b-it")])
    def test_model_family(self, k, want):
        assert model_family(k) == want

    def test_cross_subsidy_zero_when_proportional(self):
        assert feeterm.cross_subsidy([1, 2, 3], [10, 20, 30]) == pytest.approx(0)

    def test_cross_subsidy_flat_fee(self):
        # two verdicts, equal fees, all cost in one: half the fees would have to move
        assert feeterm.cross_subsidy([1, 1], [0, 1]) == pytest.approx(0.5)

    def test_revenue_neutral_keeps_total(self):
        v = [{"rounds": 1, "tokens": 100}, {"rounds": 4, "tokens": 9000}, {"rounds": 1, "tokens": 5}]
        fees, pr, pt = feeterm.revenue_neutral(v, 0.5)
        assert sum(fees) == pytest.approx(sum(feeterm.current_fees(v)))
        assert pr > 0 and pt > 0


class TestSavedResults:
    def test_prereg_unchanged(self):
        assert lineage.sha256_file(os.path.join(DATA, "prereg.json")) == lineage.PREREG_SHA256

    def test_prereg_before_first_transaction(self):
        pre = load("prereg.json")
        runs = [json.loads(l) for l in open(os.path.join(DATA, "runs.jsonl")) if l.strip()]
        assert pre["registered_utc"] < min(r["sent_at"] for r in runs if r.get("tx"))
        assert load("prereg_amendments.json")[0]["utc"] < min(r["sent_at"] for r in runs if r.get("tx"))

    def test_budget(self):
        s = load("summary.json")
        assert s["transactions_sent"] <= 40

    def test_token_counts_match_registration(self):
        pre = load("prereg.json")["prompt_tokens_offline"]
        now = tokens.counts()
        for c, v in pre.items():
            assert now[c]["o200k"] == v["o200k"] and now[c]["sha256"] == v["sha256"]

    def test_contract_matches_amendment(self):
        a = load("prereg_amendments.json")[-1]
        src = open(os.path.join(HERE, "contracts", "tok_amp.py"), "rb").read()
        assert hashlib.sha256(src).hexdigest() == a["contract_sha256_new"]

    def test_deployed_source_is_this_contract(self):
        d = load("deployment.json")
        src = open(os.path.join(HERE, "contracts", "tok_amp.py"), "rb").read()
        assert d["source_sha256"] == hashlib.sha256(src).hexdigest()

    def test_claim_verdicts_follow_thresholds(self):
        c = load("summary.json")["claims"]
        assert c["C1"]["pass"] == (c["C1"]["observed"] >= 0.95)
        assert c["C2"]["pass"] == (c["C2"]["observed"] >= 20)
        assert c["C3"]["pass"] == (c["C3"]["observed"] >= 100)
        assert c["C4"]["pass"] == (c["C4"]["observed"] >= 3)

    def test_controls(self):
        k = load("summary.json")["controls"]
        assert k["det_token_bill_total"] == 0
        assert k["det_fees_distinct_x1e9"] == k["noop_fees_distinct_x1e9"]
        assert len(k["llm_size_cells_fees_distinct_x1e9"]) == 1

    def test_verify_report_all_pass(self):
        r = load("verify_report.json")
        assert r["passed"] == r["total"] and r["total"] >= 30

    def test_leak_scan_clean(self):
        r = lineage.leak_scan()
        assert not r["key_hits"] and not r["pattern_hits"] and not r["process_word_hits"]
