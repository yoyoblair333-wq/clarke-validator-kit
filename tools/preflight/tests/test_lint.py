"""Offline lint: each rule fires on the pattern it describes and stays quiet on the fix.

The final test runs the lint over the benchmark's own contract and checks that it flags exactly
the cells the benchmark measured as problems (and none of the ones it measured as clean)."""
import textwrap
from pathlib import Path

import pytest

from preflight_core import evidence, lint

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT.parents[1] / "research" / "equivalence-benchmark" / "contracts" / "eq_bench.py"

HEAD = "from genlayer import *\nimport json, re\nLABELS = ('a', 'b')\n"


def rules(body, **kw):
    return [f.rule for f in lint.lint_source(HEAD + textwrap.dedent(body), **kw)]


def test_free_text_under_strict_eq_is_high():
    src = """
    def summ(t: str) -> str:
        def run() -> str:
            return gl.nondet.exec_prompt("Summarise: " + t)
        return gl.eq_principle.strict_eq(run)
    """
    found = lint.lint_source(HEAD + textwrap.dedent(src))
    assert [f.rule for f in found] == ["PF101"]
    assert found[0].severity == "high" and found[0].measured
    assert "0 of 24" in found[0].why and found[0].method == "summ"


def test_lambda_and_helper_chains_are_followed():
    src = """
    def ask(t):
        return gl.nondet.exec_prompt(t)
    def middle(t):
        return ask(t)
    def summ(t: str) -> str:
        return gl.eq_principle.strict_eq(lambda: middle(t))
    """
    assert rules(src) == ["PF101"]


def test_label_mapped_onto_fixed_list_is_clean():
    src = """
    def label(t: str) -> str:
        def run() -> str:
            out = gl.nondet.exec_prompt(t, response_format="json")
            w = str(out.get("label", "")).lower()
            return w if w in LABELS else "invalid"
        return gl.eq_principle.strict_eq(run)
    """
    assert rules(src) == []


def test_short_answer_prompt_is_its_own_rule():
    src = """
    def mood(t: str) -> str:
        def run() -> str:
            return gl.nondet.exec_prompt("Reply with one word: positive or negative. " + t)
        return gl.eq_principle.strict_eq(run)
    """
    assert rules(src) == ["PF110"]


def test_nested_names_resolve_to_the_nearest_scope():
    # Two methods each define `run`; only the free-text one may be flagged.
    src = """
    def a(t: str) -> str:
        def run() -> str:
            return "x" if gl.nondet.exec_prompt(t) in LABELS else "y"
        return gl.eq_principle.strict_eq(run)
    def b(t: str) -> str:
        def run() -> str:
            return gl.nondet.exec_prompt(t)
        return gl.eq_principle.strict_eq(run)
    """
    found = lint.lint_source(HEAD + textwrap.dedent(src))
    assert [(f.rule, f.method) for f in found] == [("PF101", "b")]


def test_raw_web_number_is_medium_and_coarsened_is_clean():
    raw = """
    def read() -> int:
        r = gl.nondet.web.get("https://x")
        return int(json.loads(r.body)["v"])
    def p() -> int:
        return gl.eq_principle.strict_eq(read)
    """
    coarse = """
    def read() -> int:
        r = gl.nondet.web.get("https://x")
        return round(int(json.loads(r.body)["v"]), -2)
    def p() -> int:
        return gl.eq_principle.strict_eq(read)
    """
    assert rules(raw) == ["PF102"]
    assert rules(coarse) == []


def test_whole_web_body_under_strict_eq_is_high_and_unmeasured():
    src = """
    def page() -> str:
        return gl.nondet.web.get("https://x").body.decode()
    def p() -> str:
        return gl.eq_principle.strict_eq(page)
    """
    found = lint.lint_source(HEAD + textwrap.dedent(src))
    assert [f.rule for f in found] == ["PF103"]
    assert not found[0].measured and "Not measured" in found[0].why


def test_structured_answer_with_free_text_field():
    src = """
    def ex(t: str) -> dict:
        def run() -> dict:
            out = gl.nondet.exec_prompt(t, response_format="json")
            return {"days": int(out["days"]), "quote": out["quote"]}
        return gl.eq_principle.strict_eq(run)
    """
    found = lint.lint_source(HEAD + textwrap.dedent(src))
    assert [f.rule for f in found] == ["PF107"]
    assert found[0].extra == {"fields": ["quote"]}


def test_judge_output_returned_unchecked_vs_parsed():
    unchecked = """
    def s(t: str) -> str:
        out = gl.eq_principle.prompt_non_comparative(lambda: t, task="summarise",
                                                    criteria="accurate")
        return out
    """
    parsed = """
    def s(t: str) -> str:
        out = gl.eq_principle.prompt_non_comparative(lambda: t, task="summarise",
                                                    criteria="accurate")
        return out.strip()[:200] if "<think" not in out else ""
    """
    assert rules(unchecked) == ["PF105"]
    assert rules(parsed) == []


def test_judge_on_number_and_loose_criteria():
    src = """
    def read() -> int:
        return int(gl.nondet.web.get("https://x").body)
    def p() -> int:
        return gl.eq_principle.prompt_comparative(read, principle="within 0.5% of each other")
    def c(t: str) -> str:
        out = gl.eq_principle.prompt_non_comparative(lambda: t, task="label it",
                                                    criteria="any reasonable category")
        return "x" if out in LABELS else "y"
    """
    found = lint.lint_source(HEAD + textwrap.dedent(src))
    assert {(f.rule, f.method) for f in found} == {("PF104", "p"), ("PF106", "c")}


def test_comparative_on_free_text_is_slow_and_unchecked():
    src = """
    def s(t: str) -> str:
        def run() -> str:
            return gl.nondet.exec_prompt(t)
        return gl.eq_principle.prompt_comparative(run, principle="same facts")
    """
    assert sorted(rules(src)) == ["PF105", "PF108"]


def test_custom_validator_without_type_check():
    bad = """
    def p() -> int:
        def lead() -> int:
            return int(gl.nondet.web.get("https://x").body)
        def val(res) -> bool:
            return res.calldata > 0
        return gl.vm.run_nondet(lead, val)
    """
    good = bad.replace("return res.calldata > 0",
                       "return isinstance(res, gl.vm.Return) and res.calldata > 0")
    assert rules(bad) == ["PF109"]
    assert rules(good) == []


def test_function_filter_and_sorting():
    src = """
    def x(t: str) -> str:
        return gl.eq_principle.strict_eq(lambda: gl.nondet.exec_prompt(t))
    def y() -> int:
        return gl.eq_principle.strict_eq(lambda: int(gl.nondet.web.get("u").body))
    """
    assert rules(src, function="y") == ["PF102"]
    assert rules(src) == ["PF101", "PF102"]           # high before medium


def test_principle_sites_lists_every_call():
    src = HEAD + textwrap.dedent("""
    def x(t: str) -> str:
        return gl.eq_principle.strict_eq(lambda: gl.nondet.exec_prompt(t))
    def y():
        return gl.vm.run_nondet(lambda: 1, lambda r: True)
    """)
    assert [(m, p) for _, m, p in lint.principle_sites(src)] == [("x", "strict_eq"),
                                                                 ("y", "run_nondet")]


def test_every_measured_rule_quotes_a_benchmark_fact():
    for rule, spec in lint.RULES.items():
        assert spec["measured"] == bool(spec["fact"]), rule
        if spec["fact"]:
            assert spec["fact"] in evidence.FACTS
            assert evidence.cite(spec["fact"]).startswith(evidence.BENCH + "/README.md, section") \
                or "key numbers" in evidence.cite(spec["fact"])


@pytest.mark.skipif(not BENCH.exists(), reason="benchmark contract not in this checkout")
def test_benchmark_contract_flags_match_the_measured_cells():
    """eq_bench.py runs every principle; lint should flag the branches the benchmark measured as
    problems: strict free text (0/24), raw strict price (18/24 in round 1), the strict quote
    object, judge-on-number slowness and non-comparative label drift."""
    found = lint.lint_source(BENCH.read_text())
    got = {(f.method, f.principle, f.rule) for f in found}
    assert ("summarize", "strict_eq", "PF101") in got
    assert ("price", "strict_eq", "PF102") in got
    assert ("extract", "strict_eq", "PF107") in got
    assert ("price", "prompt_comparative", "PF104") in got
    assert ("classify", "prompt_non_comparative", "PF106") in got
    # Cells the benchmark measured as clean in round 1 are not flagged as high or medium:
    # classify/strict, price & extract strict_canonical, every run_nondet validator.
    serious = {(f.method, f.principle) for f in found if f.severity in ("high", "medium")}
    assert ("classify", "strict_eq") not in serious
    assert not any(p == "run_nondet" for _, p in serious)
    assert sum(1 for f in found if f.severity == "high") == 1
