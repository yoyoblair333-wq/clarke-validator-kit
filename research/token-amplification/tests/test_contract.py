"""TokAmp in genlayer-test direct mode (GenVM v0.2.16 SDK in-process, LLM mocked) plus its pure helpers."""
import pytest

from tokamp import plan, prompts as P

C = str(P.CONTRACT)


@pytest.fixture
def ta(direct_vm, direct_deploy, direct_alice, sandbox):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    sandbox()
    return c


class TestHelpers:
    @pytest.mark.parametrize("n", [0, 1, 99, 3700, 31700])
    @pytest.mark.parametrize("kind", ["clear", "ambiguous"])
    def test_evidence_exact_length_and_deterministic(self, n, kind):
        e = P.evidence(n, kind)
        assert len(e) == n
        assert e == P.evidence(n, kind)

    def test_prompt_wraps_evidence(self):
        p = P.build_prompt(500, "clear")
        assert p.startswith("You are given") and p.endswith("B for no.")
        assert P.evidence(500, "clear") in p

    def test_ambiguous_evidence_names_every_depot_equally(self):
        e = P.evidence(31700, "ambiguous")
        seen = [line.split("last seen at ")[1].split(",")[0] for line in e.splitlines() if "last seen at" in line]
        counts = {d: seen.count(d) for d in P.M.DEPOTS}
        assert min(counts.values()) >= max(counts.values()) - 1

    @pytest.mark.parametrize("raw,want", [("A", "A"), (" b.", "B"), ("The answer is C", "C"), ("**D**", "D"),
                                          ("Answer: F\n", "F"), ("G", "Z"), ("Ashford", "Z"), ("", "Z"), (None, "Z")])
    def test_letter(self, raw, want):
        assert P.letter(raw) == want

    def test_det_letter_one_char(self):
        for n in (10, 3700):
            v = P.det_letter(P.build_prompt(n, "clear"))
            assert len(v) == 1 and v in "ABCDEF"

    def test_plan_budget(self):
        assert plan.planned_tx() <= plan.TX_CAP
        assert plan.planned_tx() + sum(v[2] for v in plan.RESERVE.values()) <= plan.TX_CAP
        assert len({j["job"] for j in plan.jobs()}) == len(plan.jobs())


class TestDirect:
    def test_noop(self, ta):
        assert ta.noop() == 1

    def test_ask_clear_returns_one_letter(self, ta, direct_vm):
        direct_vm.mock_llm(r".*", "A")
        assert ta.ask(3700, "clear") == "A"
        st = ta.stats()
        assert st["last"] == "A" and st["last_chars"] == len(P.build_prompt(3700, "clear"))

    def test_ask_unparseable_answer_is_Z(self, ta, direct_vm):
        direct_vm.mock_llm(r".*", "I cannot tell")
        assert ta.ask(100, "ambiguous") in "ABCDEFZ"

    def test_det_matches_offline_helper(self, ta):
        assert ta.det(3700, "clear") == P.det_letter(P.build_prompt(3700, "clear"))

    def test_bounds(self, ta):
        with pytest.raises(Exception):
            ta.ask(600001, "clear")
        with pytest.raises(Exception):
            ta.det(10, "other")
