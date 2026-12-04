"""Dollar cost of LLM compute: measured transactions, and a parametric verdict model.

Everything in US dollars is third-party LLM compute (list prices, data/prices.json) or a GPU
rental price. Nothing here prices GEN or validator rewards.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

from . import prompts as P
from . import tokens as T

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT.parent


# ------------------------------------------------------------------ prices
def prices() -> dict:
    return json.loads((ROOT / "data" / "prices.json").read_text())


def price_of(model: str, table: dict | None = None) -> tuple[float, float]:
    table = table or prices()
    m = table["models"].get(model) or table["reference_models"].get(model)
    if m is None:
        mix = studionet_mix(table)
        return mix
    return m["in"], m["out"]


def seat_counts() -> dict:
    """Answering seats per model family in 906 studionet receipts (ai-monoculture, observed)."""
    s = json.loads((RESEARCH / "ai-monoculture" / "data" / "summary.json").read_text())
    return s["observed"]["answering_family_counts"]


def studionet_mix(table: dict | None = None) -> tuple[float, float]:
    """Seat-weighted average price over the 12 families studionet validators answered with."""
    table = table or prices()
    w = seat_counts()
    tot = sum(w.values())
    pin = sum(table["models"][k]["in"] * v for k, v in w.items()) / tot
    pout = sum(table["models"][k]["out"] * v for k, v in w.items()) / tot
    return pin, pout


def call_usd(tin: float, tout: float, pin: float, pout: float, reasoning: float = 0.0) -> float:
    return (tin * pin + (tout + reasoning) * pout) / 1e6


# ------------------------------------------------------------------ measured
def cost_tx(tx, pricing: str = "actual", reasoning: float = 0.0, table: dict | None = None) -> float:
    """pricing: 'actual' (each seat's own model), 'mix', or a model id applied to every seat."""
    table = table or prices()
    mix = studionet_mix(table)
    tot = 0.0
    for c in tx.calls:
        c.size()
        if pricing == "actual":
            pin, pout = price_of(c.model, table)
        elif pricing == "mix":
            pin, pout = mix
        else:
            pin, pout = price_of(pricing, table)
        tot += call_usd(c.tin, c.tout, pin, pout, reasoning)
    return tot


def single_call_usd(tx, pricing: str = "actual", table: dict | None = None) -> float | None:
    """One plain API call doing the same job: the bare task prompt once, answered with the final
    leader's answer, priced at the final leader's model ('actual') or another pricing.
    None for the price task, which needs no LLM at all."""
    table = table or prices()
    if tx.task == "price":
        return None
    leads = [c for c in tx.calls if c.role == "leader"]
    if not leads:
        return None
    last = leads[-1].size()
    tin = T.count(P.TASK_PROMPT[tx.task](P.corpus()[tx.item]))  # the bare task prompt, no template
    if pricing == "actual":
        pin, pout = price_of(last.model, table)
    elif pricing == "mix":
        pin, pout = studionet_mix(table)
    else:
        pin, pout = price_of(pricing, table)
    return call_usd(tin, last.tout, pin, pout)


# ------------------------------------------------------------------ parametric verdict model
@dataclass(frozen=True)
class Verdict:
    """One LLM-judged decision on a GenLayer-style network. Defaults = the reference dispute case."""
    principle: str = "comparative"   # strict | comparative | noncomparative | code
    evidence_tokens: int = 2000      # ASSUMED reference case: a 2,000-token evidence pack
    instruction_tokens: int = 120    # the contract's own prompt around the evidence
    answer_tokens: int = 60          # verdict + one-line reason
    judge_out_tokens: int = 30       # {"reason": ..., "result": ...}
    committee: int = 5               # leader + 4 validators (Bradbury: 5 in 235 of 238 rounds)
    leader_self_validates: bool = False   # Studio-only quirk
    idle_share: float = 0.0          # Studio cancels seats at quorum; Bradbury does not
    p_round_fail: float = 0.0        # probability a round is not accepted -> leader rotation
    max_rotations: int = 3
    appeal_rate: float = 0.0
    appeal_committee: int = 7        # N + 2 (docs; 617 of 681 appeals on chain 4221)
    overturn_share: float = 0.5      # ASSUMED share of appeals that succeed
    revote_committee: int = 11       # docs; the retired deployment used 44-47
    reasoning_tokens: float = 0.0    # hidden thinking tokens per call, billed as output
    pin: float = 0.0
    pout: float = 0.0


def template_overhead() -> dict:
    """Tokens a GenVM template adds around its slots (system + user text with empty slots)."""
    return {
        "comparative": T.count(P.fill("eq_comparative", leader_answer="", validator_answer="", principle="")),
        "nc_leader": T.count(P.fill("eq_non_comparative_leader", task="", criteria="", input="")),
        "nc_validator": T.count(P.fill("eq_non_comparative_validator", task="", input="", criteria="", output="")),
    }


def seat_usd(v: Verdict, role: str) -> float:
    """Dollar cost of one seat. role: 'leader' (executes) or 'validator' (checks)."""
    ov = template_overhead()
    task_in = v.evidence_tokens + v.instruction_tokens
    R = v.reasoning_tokens
    c = lambda tin, tout: call_usd(tin, tout, v.pin, v.pout, R)
    if role == "leader":
        if v.principle == "noncomparative":
            return c(task_in + ov["nc_leader"], v.answer_tokens)
        return c(task_in, v.answer_tokens)
    if v.principle == "strict":
        return c(task_in, v.answer_tokens)
    if v.principle == "code":
        return 0.0
    if v.principle == "comparative":
        principle_tokens = 25
        return c(task_in, v.answer_tokens) + c(ov["comparative"] + 2 * v.answer_tokens + principle_tokens, v.judge_out_tokens)
    if v.principle == "noncomparative":
        return c(ov["nc_validator"] + task_in + v.answer_tokens, v.judge_out_tokens)
    raise ValueError(v.principle)


def round_usd(v: Verdict, committee: int | None = None) -> float:
    n = committee or v.committee
    validators = (n - 1) + (1 if v.leader_self_validates else 0)
    return seat_usd(v, "leader") + validators * (1 - v.idle_share) * seat_usd(v, "validator")


def expected(v: Verdict) -> dict:
    """Expected LLM dollars per transaction and per finalized verdict."""
    q = v.p_round_fail
    exp_rounds = sum(q ** k for k in range(v.max_rotations + 1))
    p_verdict = 1 - q ** (v.max_rotations + 1)
    base = exp_rounds * round_usd(v)
    appeal = v.appeal_committee * seat_usd(v, "validator") + v.overturn_share * round_usd(v, v.revote_committee)
    per_tx = base + v.appeal_rate * p_verdict * appeal
    single = call_usd(v.evidence_tokens + v.instruction_tokens, v.answer_tokens, v.pin, v.pout, v.reasoning_tokens)
    return {
        "per_tx": per_tx,
        "per_verdict": per_tx / p_verdict if p_verdict > 0 else math.inf,
        "p_verdict": p_verdict,
        "expected_rounds": exp_rounds,
        "single_call": single,
        "multiple_of_single_call": (per_tx / p_verdict) / single if p_verdict > 0 and single > 0 else math.inf,
        "appeal_usd": appeal,
        "round_usd": round_usd(v),
    }


def llm_calls_per_round(v: Verdict) -> float:
    lead = 1
    per_val = {"strict": 1, "code": 0, "comparative": 2, "noncomparative": 1}[v.principle]
    validators = (v.committee - 1) + (1 if v.leader_self_validates else 0)
    return lead + validators * (1 - v.idle_share) * per_val


def with_prices(v: Verdict, model: str | tuple) -> Verdict:
    if isinstance(model, tuple):
        return replace(v, pin=model[0], pout=model[1])
    pin, pout = price_of(model)
    return replace(v, pin=pin, pout=pout)
