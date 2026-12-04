"""The example contract and a generated harness, run in genlayer-test direct mode (GenVM v0.2.16
SDK in-process, web and LLM mocked). These check that what `preflight run` deploys behaves as
its lint findings predict: strict_eq on free text fails as soon as the wording changes, the code
validator accepts a rewording and rejects bad output, and a raw price fails on a one-cent move
that the tolerance absorbs."""
import json
import re
from pathlib import Path

import pytest

from preflight_core import harness

ROOT = Path(__file__).resolve().parents[1]
DESK = str(ROOT / "examples" / "support_desk.py")
MOOD = ROOT / "examples" / "headline_mood.py"
PRICE_URL = "https://api.coinbase.com/v2/prices/BTC-USD/spot"
TICKET = ("I ordered a standing desk (order 55871) on 18 November and was promised delivery "
          "within 5 working days. Tracking has shown 'label created' for 12 days.")


def price(vm, amount, status=200):
    body = json.dumps({"data": {"amount": amount, "base": "BTC", "currency": "USD"}})
    vm.mock_web("^" + re.escape(PRICE_URL) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"application/json"}, "body": body.encode()}})


@pytest.fixture
def desk(direct_vm, direct_deploy, direct_alice, sandbox):
    direct_vm.sender = direct_alice
    c = direct_deploy(DESK)
    sandbox()
    return c


class TestSupportDesk:
    def test_triage_label_is_canonical(self, desk, direct_vm):
        direct_vm.mock_llm(r"Classify the support ticket", '{"label": "Billing."}')
        assert desk.triage(TICKET) == "billing"
        assert direct_vm.run_validator() is True

    def test_triage_disagrees_on_a_different_label(self, desk, direct_vm):
        direct_vm.mock_llm(r"Classify the support ticket", '{"label": "shipping"}')
        desk.triage(TICKET)
        direct_vm.clear_mocks()
        direct_vm.mock_llm(r"Classify the support ticket", '{"label": "other"}')
        assert direct_vm.run_validator() is False

    def test_summary_exact_fails_on_any_rewording(self, desk, direct_vm):
        direct_vm.mock_llm(r"Summarise the support ticket",
                           "Desk order 55871 from 18 November has not shipped after 12 days.")
        desk.summary_exact(TICKET)
        direct_vm.clear_mocks()
        direct_vm.mock_llm(r"Summarise the support ticket",
                           "Order 55871 (desk, 18 November) still not shipped after 12 days.")
        assert direct_vm.run_validator() is False

    def test_summary_checked_accepts_a_rewording(self, desk, direct_vm):
        direct_vm.mock_llm(r"Summarise the support ticket",
                           "Order 55871 (desk, 18 November) still not shipped after 12 days.")
        out = desk.summary_checked(TICKET)
        assert out.startswith("Order 55871")
        assert direct_vm.run_validator() is True
        assert desk.state()["summary"] == out

    @pytest.mark.parametrize("bad", [
        "<think>The user wants a summary.</think> Desk order late.",       # leaked reasoning
        "Late.",                                                          # too short
        "Order 99999 for a desk is 12 days late and support is silent.",  # invented number
        " ".join(["word"] * 60),                                         # too long
    ])
    def test_summary_checked_rejects_bad_leader_output(self, desk, direct_vm, bad):
        direct_vm.mock_llm(r"Summarise the support ticket", bad)
        with direct_vm.expect_revert("accepted summary failed the checks"):
            desk.summary_checked(TICKET)

    def test_btc_exact_fails_on_a_one_cent_move(self, desk, direct_vm):
        price(direct_vm, "91234.56")
        assert desk.btc_exact() == 9123456
        direct_vm.clear_mocks()
        price(direct_vm, "91234.57")
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("other,ok", [("91234.57", True), ("91690.00", True),
                                          ("90800.00", True), ("91700.00", False)])
    def test_btc_tolerant_absorbs_half_a_percent(self, desk, direct_vm, other, ok):
        price(direct_vm, "91234.56")
        desk.btc_tolerant()
        direct_vm.clear_mocks()
        price(direct_vm, other)
        assert direct_vm.run_validator() is ok

    def test_price_source_down_is_an_expected_error(self, desk, direct_vm):
        price(direct_vm, "1", status=503)
        with direct_vm.expect_revert("price source unavailable"):
            desk.btc_exact()

    def test_short_text_is_refused(self, desk, direct_vm):
        with direct_vm.expect_revert("text must be"):
            desk.triage("too short")


@pytest.fixture
def mood_harness(tmp_path, direct_vm, direct_deploy, direct_alice, sandbox):
    def make(fn):
        path = tmp_path / ("harness_%s.py" % fn)
        path.write_text(harness.build(MOOD.read_text(), fn))
        direct_vm.sender = direct_alice
        c = direct_deploy(str(path))
        sandbox()
        return c
    return make


class TestHarness:
    def test_probe_returns_the_agreed_value_as_json(self, mood_harness, direct_vm):
        h = mood_harness("mood")
        direct_vm.mock_llm(r"mood of this news headline", "Positive")
        assert h.probe(json.dumps(["Record harvest"])) == '"Positive"'
        assert direct_vm.run_validator() is True

    def test_raw_mood_splits_on_case_and_punctuation(self, mood_harness, direct_vm):
        h = mood_harness("mood")
        direct_vm.mock_llm(r"mood of this news headline", "Positive")
        h.probe(json.dumps(["Record harvest"]))
        direct_vm.clear_mocks()
        direct_vm.mock_llm(r"mood of this news headline", "positive.")
        assert direct_vm.run_validator() is False

    def test_canonical_mood_agrees_on_the_same_answers(self, mood_harness, direct_vm):
        h = mood_harness("mood_canonical")
        direct_vm.mock_llm(r"mood of this news headline", "Positive")
        assert h.probe(json.dumps(["Record harvest"])) == '"positive"'
        direct_vm.clear_mocks()
        direct_vm.mock_llm(r"mood of this news headline", "positive.")
        assert direct_vm.run_validator() is True

    def test_probe_refuses_non_list_arguments(self, mood_harness, direct_vm):
        h = mood_harness("mood")
        with direct_vm.expect_revert("args_json must be a JSON list"):
            h.probe(json.dumps({"headline": "x"}))
