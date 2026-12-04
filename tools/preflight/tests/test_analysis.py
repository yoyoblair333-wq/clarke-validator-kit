"""Receipt metrics, verdicts and fixes, on four real studionet transactions copied from the
benchmark (tests/fixtures/, trimmed exactly as research/equivalence-benchmark/data/tx/)."""
import json
from pathlib import Path

import pytest

from preflight_core import analyze, receipts

FIX = Path(__file__).resolve().parent / "fixtures"


def tx(name):
    return receipts.tx_metrics(json.loads((FIX / (name + ".json")).read_text()))


class TestTxMetrics:
    def test_stalled_free_text(self):
        m = tx("stalled_free_text")
        assert m["outcome"] == "undetermined" and m["rounds"] == 4
        assert not m["round1_agreed"]
        assert m["seats"]["agree"] == 0 and m["seats"]["disagree"] > 0
        assert m["fee"] > 3 * 78e12
        assert m["t_decided_s"] > 30
        assert len(m["leader_outputs"]) == 4

    def test_rotated_raw_price(self):
        m = tx("rotated_raw_price")
        assert m["outcome"] == "accepted" and m["rounds"] == 2 and not m["round1_agreed"]
        assert all(isinstance(v, int) for v in m["disagreeing_validator_outputs"])

    def test_leaked_reasoning_is_marked_malformed(self):
        m = tx("accepted_leaked_reasoning")
        assert m["outcome"] == "accepted" and m["round1_agreed"] and m["malformed"]

    def test_clean_label(self):
        m = tx("agreed_label")
        assert m["round1_agreed"] and m["rounds"] == 1 and not m["malformed"]
        assert m["final_output"]["value"] in ("billing", "technical", "account", "shipping", "other")
        assert sum(sum(v.values()) for v in m["models"].values()) == sum(m["seats"].values())

    def test_model_names_are_merged(self):
        assert receipts.short_model("policy:prd-gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"
        assert receipts.short_model("google/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"
        assert receipts.short_model(None) == "unknown"

    @pytest.mark.parametrize("value,bad", [("", True), ("  ", True), ("<think>x</think> 90", True),
                                           ("A fine summary.", False), (42, False),
                                           ({"days": 90, "quote": "</think> x"}, True),
                                           ({"days": 90, "quote": ""}, False)])
    def test_malformed(self, value, bad):
        assert receipts._malformed(value) is bad

    def test_decode_result_statuses(self):
        import base64
        b = lambda raw: base64.b64encode(raw).decode()       # noqa: E731
        assert receipts.decode_result(b(b"\x01[EXPECTED] no")) == {"status": "user_error",
                                                                     "text": "[EXPECTED] no"}
        assert receipts.decode_result(b(b"idle"))["status"] == "other"
        assert receipts.decode_result("")["status"] == "none"


def case(names, **kw):
    return analyze.summarise_case("c", "m", [], [tx(n) for n in names], **kw)


class TestVerdicts:
    def test_stall_names_the_cause_and_the_fix(self):
        s = case(["stalled_free_text"] * 3, principles=["strict_eq"])
        assert s["verdict"] == "STALLS"
        assert s["explanation"].startswith("Likely to stall: 0 of 3 runs agreed in round 1")
        assert "strict_eq on free text" in s["explanation"]
        assert "canonicalised value or a code validator" in s["explanation"]
        assert s["fixes"][0]["rule"] == "PF101"
        assert any("rounds' worth of fee" in f["fix"] for f in s["fixes"])

    def test_rotation_on_a_moving_number_suggests_a_tolerance(self):
        s = case(["rotated_raw_price", "agreed_label"], principles=["strict_eq"])
        assert s["verdict"] == "ROTATES"
        assert "raw number" in s["explanation"]
        tol = [f for f in s["fixes"] if "basis points" in f["fix"]]
        assert tol and s["disagreement"]["max_relative_gap"] > 0

    def test_accepted_but_unusable(self):
        s = case(["accepted_leaked_reasoning", "agreed_label"])
        assert s["verdict"] == "UNUSABLE"
        assert any(f["rule"] == "PF105" for f in s["fixes"])

    def test_clean_pass(self):
        s = case(["agreed_label"] * 2)
        assert s["verdict"] == "PASSES" and s["fixes"] == []
        assert s["distinct_accepted_outputs"] == 1
        assert s["round1_ci"][0] > 0.3

    def test_unreliable_when_some_runs_fail(self):
        s = case(["agreed_label", "agreed_label", "stalled_free_text"])
        assert s["verdict"] == "UNRELIABLE"

    def test_rolls_back_when_every_run_raised(self):
        m = tx("agreed_label")
        m["final_output"] = {"status": "user_error", "text": "[EXPECTED] nope"}
        m["rolled_back"] = True
        s = analyze.summarise_case("c", "m", [], [m, m])
        assert s["verdict"] == "ROLLS BACK" and "raised in the contract" in s["explanation"]

    def test_lint_findings_feed_the_cause(self):
        f = {"rule": "PF103", "severity": "high", "line": 1, "method": "m", "principle": "strict_eq",
             "title": "", "why": "", "evidence": "", "fix": "", "measured": False}
        s = case(["stalled_free_text"], findings=[f])
        assert "whole web response" in s["explanation"]

    def test_custom_validator_cause(self):
        s = case(["rotated_raw_price"], principles=["run_nondet"])
        assert "validator code" in s["explanation"]
        assert any("too strict" in f["fix"] for f in s["fixes"])

    def test_text_that_differs_only_in_formatting(self):
        m = tx("rotated_raw_price")
        m["leader_outputs"][0]["output"] = {"status": "return", "value": "Positive"}
        m["disagreeing_validator_outputs"] = ["positive."]
        s = analyze.summarise_case("c", "m", [], [m], principles=["strict_eq"])
        assert s["disagreement"]["same_after_normalising"] == 1
        assert "case, spacing or punctuation" in s["explanation"]
        assert any("lowercasing" in f["fix"] for f in s["fixes"])


class TestStats:
    def test_wilson_matches_the_benchmark(self):
        lo, hi = analyze.wilson(18, 24)            # benchmark README: 75% [55-88]
        assert round(lo * 100) == 55 and round(hi * 100) == 88
        assert analyze.wilson(0, 0) == (None, None)

    def test_quantile(self):
        assert analyze.quantile([4, 1, 3, 2], 0.5) == 2.5
        assert analyze.quantile([None], 0.5) is None

    @pytest.mark.parametrize("vals,kind", [([1, 2], "number"), (["billing", "other"], "label"),
                                           (["a long free text answer here"], "text"),
                                           ([{"a": 1}], "object"), ([], "none"),
                                           ([True], "label"), ([1, "x"], "mixed")])
    def test_kind_of(self, vals, kind):
        assert analyze.kind_of(vals) == kind


def test_harness_values_are_decoded_for_display():
    m = tx("agreed_label")
    for o in m["leader_outputs"]:
        o["output"] = {"status": "return", "value": '"Positive"'}
    m["final_output"] = m["leader_outputs"][-1]["output"]
    m["disagreeing_validator_outputs"] = ['"positive"', "not json"]
    receipts.unwrap_harness(m)
    assert m["final_output"]["value"] == "Positive"
    assert m["disagreeing_validator_outputs"] == ["positive", "not json"]
