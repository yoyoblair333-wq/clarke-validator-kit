"""EqBench tests: pure helpers, and every task x principle in genlayer-test direct mode
(GenVM v0.2.16 SDK in-process, web + LLM mocked). The SDK's prompt templates
(EqComparative / EqNonComparativeLeader / EqNonComparativeValidator) are not handled by direct
mode, so a gl_call hook answers them here; on chain they are answered by each validator's LLM."""
import json
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "eq_bench.py")
sys.path.insert(0, str(ROOT / "scripts"))
import corpus  # noqa: E402
import analyze  # noqa: E402

PRICE_URL = "https://api.coinbase.com/v2/prices/BTC-USD/spot"


def _module():
    src = (ROOT / "contracts" / "eq_bench.py").read_text()
    head = src.split("class EqBench(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("eqb")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "eqb", "exec"), m.__dict__)
    return m


M = _module()


def price(vm, amount, status=200):
    body = json.dumps({"data": {"amount": amount, "base": "BTC", "currency": "USD"}})
    vm.mock_web("^" + re.escape(PRICE_URL) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"application/json"}, "body": body.encode()}})


def templates(vm, comparative=True, leader="", validator=True):
    """Answer the SDK's equivalence prompt templates; record what they were asked."""
    seen = []

    def hook(_vm, req):
        t = req.get("ExecPromptTemplate")
        if not t:
            return None
        seen.append(t)
        name = t["template"]
        if name == "EqComparative":
            return {"ok": comparative}
        if name == "EqNonComparativeLeader":
            return {"ok": leader}
        if name == "EqNonComparativeValidator":
            return {"ok": validator}
        return None
    vm._gl_call_hook = hook
    return seen


@pytest.fixture
def eb(direct_vm, direct_deploy, direct_alice, monkeypatch):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    # strict_eq's validator re-runs fn in vm.spawn_sandbox, which direct mode does not implement;
    # run it in-process and wrap the outcome the way GenVM does (Return / UserError).
    vm = sys.modules["genlayer.gl.vm"]

    def sandbox(fn, *a, **k):
        try:
            return vm.Return(fn())
        except vm.UserError as e:
            return e
    monkeypatch.setattr(vm, "spawn_sandbox", sandbox)
    return c


# ------------------------------------------------------------------ pure helpers

class TestHelpers:
    @pytest.mark.parametrize("s,want", [("52112.97", 5211297), ("52112.9", 5211290), ("52112", 5211200),
                                        ("52112.979", 5211297), ("1e5", -1), ("-1.0", -1), ("", -1)])
    def test_cents(self, s, want):
        assert M.cents(s) == want

    @pytest.mark.parametrize("c,want", [(5211297, 5210000), (5215000, 5220000), (5214999, 5210000),
                                        (999, 999), (99950, 100000)])
    def test_sig3(self, c, want):
        assert M.sig3(c) == want

    def test_first_int_and_label(self):
        assert M.first_int("sixty (60) days") == 60
        assert M.first_int("1,200") == 1200
        assert M.first_int("none") == -1
        assert M.label_of("Billing.") == "billing"
        assert M.label_of("The category is: technical") == "technical"
        assert M.label_of("refund") == "invalid"

    def test_quote_ok(self):
        t = corpus.EXTRACT[1]["text"]
        q = "The Customer may terminate the Services for convenience upon sixty (60) days prior written notice to the Provider."
        assert M.quote_ok({"days": 60, "quote": q}, t)
        assert M.quote_ok({"days": 60, "quote": q.upper().replace(" ", "  ")}, t)        # case/space folded
        assert not M.quote_ok({"days": 60, "quote": q.replace("sixty", "60")}, t)      # paraphrase
        assert not M.quote_ok({"days": 15, "quote": q}, t)                             # quote lacks the number
        assert not M.quote_ok({"days": 60, "quote": "60"}, t)                          # too short
        assert not M.quote_ok({"days": "60", "quote": q}, t)

    def test_corpus_quotes_exist(self):
        for it in corpus.EXTRACT:
            assert str(it["days"]) in it["text"]


# ------------------------------------------------------------------ price

class TestPrice:
    def test_strict_agrees_on_identical_read(self, eb, direct_vm):
        price(direct_vm, "52112.97")
        assert eb.price("strict") == 5211297
        assert direct_vm.run_validator() is True

    def test_strict_disagrees_on_one_cent(self, eb, direct_vm):
        price(direct_vm, "52112.97")
        eb.price("strict")
        direct_vm.clear_mocks()
        price(direct_vm, "52112.98")
        assert direct_vm.run_validator() is False

    def test_canonical_absorbs_small_moves_but_not_bucket_edges(self, eb, direct_vm):
        price(direct_vm, "52112.97")
        assert eb.price("strict_canonical") == 5210000
        direct_vm.clear_mocks()
        price(direct_vm, "52140.00")
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        price(direct_vm, "52150.00")              # rounds up to 52,200: same move size, other bucket
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("other,ok", [("52112.97", True), ("52370.00", True), ("51860.00", True),
                                          ("52400.00", False), ("51800.00", False)])
    def test_custom_tolerance(self, eb, direct_vm, other, ok):
        price(direct_vm, "52112.97")
        eb.price("custom")
        direct_vm.clear_mocks()
        price(direct_vm, other)
        assert direct_vm.run_validator() is ok

    def test_comparative_asks_the_llm_with_both_values(self, eb, direct_vm):
        price(direct_vm, "52112.97")
        seen = templates(direct_vm, comparative=True)
        assert eb.price("comparative") == 5211297
        direct_vm.clear_mocks()
        price(direct_vm, "52120.00")
        assert direct_vm.run_validator() is True
        assert seen[-1]["template"] == "EqComparative"
        assert seen[-1]["leader_answer"] == "5211297" and seen[-1]["validator_answer"] == "5212000"
        templates(direct_vm, comparative=False)
        assert direct_vm.run_validator() is False

    def test_noncomparative_leader_output_is_parsed(self, eb, direct_vm):
        price(direct_vm, "52112.97")
        seen = templates(direct_vm, leader="$52,112.97", validator=True)
        assert eb.price("noncomparative") == 5211297
        assert seen[0]["template"] == "EqNonComparativeLeader" and "52112.97" in seen[0]["input"]
        assert direct_vm.run_validator() is True
        assert seen[-1]["template"] == "EqNonComparativeValidator"

    def test_source_down_is_an_expected_error(self, eb, direct_vm):
        price(direct_vm, "1", status=503)
        with direct_vm.expect_revert("price source unavailable"):
            eb.price("strict")

    def test_unknown_principle(self, eb, direct_vm):
        with direct_vm.expect_revert("principle must be one of"):
            eb.price("fuzzy")


# ------------------------------------------------------------------ classify

TXT = corpus.CLASSIFY[0]["text"]


class TestClassify:
    def test_strict(self, eb, direct_vm):
        direct_vm.mock_llm(r"Classify the customer message", '{"label": "Billing"}')
        assert eb.classify(TXT, "strict") == "billing"
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        direct_vm.mock_llm(r"Classify the customer message", '{"label": "account"}')
        assert direct_vm.run_validator() is False

    def test_off_list_label_is_invalid_not_guessed(self, eb, direct_vm):
        direct_vm.mock_llm(r"Classify the customer message", '{"label": "refunds"}')
        assert eb.classify(TXT, "strict") == "invalid"

    def test_comparative(self, eb, direct_vm):
        direct_vm.mock_llm(r"Classify the customer message", '{"label": "billing"}')
        seen = templates(direct_vm, comparative=False)
        assert eb.classify(TXT, "comparative") == "billing"
        assert direct_vm.run_validator() is False
        assert seen[-1]["principle"] == "Both answers name the same category."

    def test_noncomparative(self, eb, direct_vm):
        seen = templates(direct_vm, leader=" Technical\n", validator=True)
        assert eb.classify(TXT, "noncomparative") == "technical"
        assert seen[0]["input"] == TXT
        assert direct_vm.run_validator() is True

    def test_text_bounds(self, eb, direct_vm):
        with direct_vm.expect_revert("text must be"):
            eb.classify("too short", "strict")


# ------------------------------------------------------------------ summarize

SRC = corpus.SUMMARY[0]["text"]
GOOD = "The council voted 7 to 2 to extend the bike-lane pilot 18 months; trips rose 31 percent and crashes fell."


class TestSummarize:
    def test_strict_needs_identical_text(self, eb, direct_vm):
        direct_vm.mock_llm(r"Summarise the passage", GOOD)
        assert eb.summarize(SRC, "strict") == GOOD
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        direct_vm.mock_llm(r"Summarise the passage", GOOD.replace("rose", "grew"))
        assert direct_vm.run_validator() is False

    def test_custom_checks_leader_text_without_an_llm(self, eb, direct_vm):
        direct_vm.mock_llm(r"Summarise the passage", GOOD)
        eb.summarize(SRC, "custom")
        direct_vm.clear_mocks()                     # no LLM mock: the validator must not call one
        assert direct_vm.run_validator() is True
        assert direct_vm.run_validator(leader_result=GOOD.replace("31", "45")) is False      # invented number
        assert direct_vm.run_validator(leader_result="Council voted.") is False             # too short
        assert direct_vm.run_validator(leader_result=" ".join(["word"] * 60)) is False      # too long

    def test_comparative_and_noncomparative(self, eb, direct_vm):
        direct_vm.mock_llm(r"Summarise the passage", GOOD)
        seen = templates(direct_vm, comparative=True, leader=GOOD, validator=False)
        assert eb.summarize(SRC, "comparative") == GOOD
        assert direct_vm.run_validator() is True
        assert eb.summarize(SRC, "noncomparative") == GOOD
        assert direct_vm.run_validator() is False
        assert [s["template"] for s in seen] == ["EqComparative", "EqNonComparativeLeader", "EqNonComparativeValidator"]


# ------------------------------------------------------------------ extract

ETXT = corpus.EXTRACT[2]["text"]
EQ = "Either party may end this agreement for any reason by providing 90 days advance written notice, provided that no notice may be given during the first 12 months of the term."


def ext(vm, days, quote):
    vm.mock_llm(r"find the notice period", json.dumps({"days": days, "quote": quote}))


class TestExtract:
    def test_strict_compares_the_quote_too(self, eb, direct_vm):
        ext(direct_vm, 90, EQ)
        assert eb.extract(ETXT, "strict") == {"days": 90, "quote": EQ}
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        ext(direct_vm, 90, EQ.split(",")[0] + ".")         # same answer, shorter quote
        assert direct_vm.run_validator() is False

    def test_canonical_keeps_only_verified_days(self, eb, direct_vm):
        ext(direct_vm, 90, EQ)
        assert eb.extract(ETXT, "strict_canonical") == {"days": 90}
        direct_vm.clear_mocks()
        ext(direct_vm, 90, EQ.split(",")[0])
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        ext(direct_vm, 10, "The Supplier shall respond to support tickets within 10 business days")
        assert direct_vm.run_validator() is False

    def test_canonical_unverifiable_quote_becomes_minus_one(self, eb, direct_vm):
        ext(direct_vm, 90, "Either party may terminate on ninety days notice.")
        assert eb.extract(ETXT, "strict_canonical") == {"days": -1}

    def test_custom_verbatim_and_same_days(self, eb, direct_vm):
        ext(direct_vm, 90, EQ)
        eb.extract(ETXT, "custom")
        direct_vm.clear_mocks()
        ext(direct_vm, 90, "anything at all")             # validator's own quote is irrelevant
        assert direct_vm.run_validator() is True
        assert direct_vm.run_validator(leader_result={"days": 90, "quote": "Either party may end it with 90 days notice."}) is False
        assert direct_vm.run_validator(leader_result={"days": 10, "quote": "respond to support tickets within 10 business days"}) is False

    def test_comparative_and_noncomparative(self, eb, direct_vm):
        ext(direct_vm, 90, EQ)
        seen = templates(direct_vm, comparative=True, leader="90 | " + EQ, validator=True)
        assert eb.extract(ETXT, "comparative") == {"days": 90, "quote": EQ}
        assert direct_vm.run_validator() is True
        assert eb.extract(ETXT, "noncomparative") == {"days": 90, "quote": EQ}
        assert direct_vm.run_validator() is True
        assert seen[0]["principle"].startswith("Both answers give the same number of days")


# ------------------------------------------------------------------ analysis helpers

class TestAnalysis:
    def test_wilson(self):
        lo, hi = analyze.wilson(12, 12)
        assert hi == 1.0 and 0.75 < lo < 0.76
        lo, hi = analyze.wilson(0, 12)
        assert lo == 0.0 and 0.24 < hi < 0.25
        lo, hi = analyze.wilson(6, 12)
        assert abs((lo + hi) / 2 - 0.5) < 1e-9

    def test_fisher(self):
        assert abs(analyze.fisher(18, 24, 24, 24) - 0.0219) < 0.0005
        assert analyze.fisher(5, 10, 5, 10) == 1.0

    def test_quantile(self):
        assert analyze.q([1, 2, 3, 4], 0.5) == 2.5
        assert analyze.q([], 0.5) is None
