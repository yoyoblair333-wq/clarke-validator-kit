"""The measured facts preflight's rules and verdicts rest on.

Every number here comes from the equivalence-principle benchmark in this repository:
408 studionet transactions, 24 per cell, GenVM v0.2.16 Python SDK, 4 Dec 2026
(research/equivalence-benchmark/README.md and data/summary.json). Each fact keeps the
README section it comes from, so a finding can be traced back to the transactions.

A rule that is NOT backed by a measurement says so in its own text (`measured=False`).
"""

BENCH = "research/equivalence-benchmark"
BENCH_URL = ("https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/"
             "research/equivalence-benchmark")

# key -> (plain-English fact, where in the benchmark it is shown)
FACTS = {
    "strict_free_text": (
        "strict_eq on free LLM text was accepted 0 of 24 times: every transaction used all "
        "4 rounds, ended UNDETERMINED, cost 4x the fee of an accepted summary and took a "
        "median 92 s to decide",
        "section 3, row summarize/strict"),
    "strict_raw_number": (
        "strict_eq on a raw live price (in cents) agreed in round 1 only 18 of 24 times; "
        "leader rotation rescued the rest, at one extra round's fee and a p90 decision time "
        "of 24 s instead of 5 s",
        "section 3, row price/strict; section 4, point 1"),
    "canonical_number": (
        "the same price rounded to 3 significant figures, or compared in code with a 0.5% "
        "tolerance, agreed in round 1 24 of 24 times (Fisher p = 0.022 against raw strict) "
        "and decided in a median 4.1-4.3 s",
        "section 3, rows price/strict_canonical and price/custom"),
    "llm_judge_numbers": (
        "judging the same number with an LLM (comparative / non-comparative) also agreed "
        "24 of 24 times but took a median 6.9 s and 10.0 s instead of 4.3 s",
        "section 3, price rows"),
    "label_strict_ok": (
        "a label from a fixed list under strict_eq agreed 24 of 24 times in round 1, with "
        "one label per input across all runs",
        "section 3, row classify/strict; section 4"),
    "noncomparative_drift": (
        "non-comparative judging with 'any reasonable category' criteria accepted a different "
        "label from a different leader on 2 of 12 runs of ambiguous input",
        "section 4, point 4"),
    "judge_passes_unparseable": (
        "LLM-judged validators accepted (3-0) an output that began with leaked model "
        "reasoning ('...</think> 90 | ...'); the contract's own parser then read days = -1",
        "section 4, point 3"),
    "code_validator_free_text": (
        "a code validator that checks the leader's text (length, numbers present in the "
        "source) decided in a median 8.6 s, against 18.7 s non-comparative and 27.5 s "
        "comparative, and rejected a 2,180-word reasoning dump and an empty output",
        "section 3, summarize rows; section 4, point 2"),
    "code_validator_too_strict": (
        "the same code validator also rejected 4 acceptable summaries that wrote "
        "'third-quarter' as 'Q3': write such rules with care",
        "section 4, point 2"),
    "strict_quote": (
        "strict_eq on a whole {days, quote} object passed 24 of 24 on short clauses only "
        "because every model copied the same sentence; longer sources give different but "
        "valid quotes",
        "section 5, point 6"),
    "comparative_rotations": (
        "the comparative judge needed a second round on 2 of 24 clear-cut classifications "
        "and left 1 of 24 summaries UNDETERMINED (the judge disagreeing with itself across "
        "models)",
        "section 4, point 5"),
    "fee_per_round": (
        "the fee is flat per round (78.7-79.7 x10^12 base units on studionet) whatever the "
        "principle; extra rounds are the only thing that raised the cost",
        "section 3"),
    "idle_seats": (
        "39% of round-0 validator seats were idle (634 of 1,632), so many rounds were "
        "decided by 2 or 3 votes",
        "key numbers; section 7"),
}


def fact(key):
    return FACTS[key][0]


def cite(key):
    return "%s/README.md, %s" % (BENCH, FACTS[key][1])
