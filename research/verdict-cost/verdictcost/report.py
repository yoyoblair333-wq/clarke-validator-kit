"""Build every table in data/ from the saved inputs. No network.  python -m verdictcost.report"""
from __future__ import annotations

import csv
import json
import math
import statistics as st
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from . import measure as M
from . import model as D
from . import tokens as T

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data"
RESEARCH = ROOT.parent

PRINCIPLES = ("strict", "comparative", "noncomparative", "code")
APPEAL_RATES = (0.0, 0.02, 0.10, 0.25)
PRICE_TIERS = {   # name -> model id or (in, out)
    "cheapest seen (gpt-oss-120b)": "gpt-oss-120b",
    "small frontier (claude-haiku-5.5 / gpt-6-luna)": "claude-haiku-5.5",
    "GenVM default (gemini-2.5-flash)": "gemini-2.5-flash",
    "studionet seat mix": None,
    "frontier (gpt-6.1-sol / claude-sonnet-5.5)": "gpt-6.1-sol",
}


def wcsv(name: str, rows: list[dict]):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def r6(x):
    return None if x is None else (round(x, 8) if math.isfinite(x) else "inf")


# ------------------------------------------------------------------ inputs from earlier studies
def measured_rates() -> dict:
    """Rotation / appeal / idle / committee rates from saved studionet and Bradbury data."""
    eq = json.loads((RESEARCH / "equivalence-benchmark" / "data" / "summary.json").read_text())
    mono = json.loads((RESEARCH / "ai-monoculture" / "data" / "summary.json").read_text())["observed"]
    brad = json.loads((RESEARCH / "bradbury-consensus" / "data" / "stats.json").read_text())
    timing = json.loads((RESEARCH / "consensus-timing" / "data" / "stats.json").read_text())
    appeal = json.loads((RESEARCH / "appeal-economics" / "data" / "stats.json").read_text())
    fail_r1 = {k: 1 - v["first_round_accept"] / v["n"] for k, v in eq["cells"].items()}
    t = timing["transactions"]
    w0, w1 = brad["window_utc"]
    from datetime import datetime
    hours = (datetime.fromisoformat(w1.replace("Z", "+00:00")) - datetime.fromisoformat(w0.replace("Z", "+00:00"))).total_seconds() / 3600
    d3 = appeal["d3"]["single_7_validator_appeals"]
    return {
        "studionet_first_round_fail_by_cell": fail_r1,
        "studionet_idle_share_906_receipts": mono["votes"]["idle"] / (mono["seats"] - mono["votes"]["leader"]),
        "studionet_committee_sizes": mono["committee_sizes"],
        "bradbury_transactions": t["total"],
        "bradbury_leader_rotations": t["other_with_leader_rotation"],
        "bradbury_appealed": t["other_with_appeal"],
        "bradbury_undetermined": t["other_with_undetermined"],
        "bradbury_round_fail_rate": t["other_with_leader_rotation"] / t["total"],
        "bradbury_appeal_rate": t["other_with_appeal"] / t["total"],
        "bradbury_vote_slots": brad["vote_slots"], "bradbury_votes": brad["votes"],
        "bradbury_validators_per_round": brad["validators_per_round"],
        "bradbury_window_hours": round(hours, 2), "bradbury_window_txs": brad["genlayer_txs"],
        "bradbury_validators_seated": brad["validators_seated"],
        "bradbury_seats_per_validator_hour": brad["genlayer_txs"] * 5 / brad["validators_seated"] / hours,
        "d3_appeal_success_share_scripted": d3["succeeded"]["n"] / (d3["succeeded"]["n"] + d3["failed"]["n"]),
        "d3_revote_committee_typical": "44-47",
    }


# ------------------------------------------------------------------ measured
def measured(txs) -> tuple[list, list]:
    per_tx, by_cell = [], defaultdict(list)
    for t in txs:
        row = {
            "tx": t.tx, "task": t.task, "principle": t.principle, "item": t.item, "outcome": t.outcome,
            "rounds": t.rounds, "seats_total": t.seats_total, "seats_ran": t.seats_ran,
            "llm_calls": len(t.calls),
            "tokens_in": sum(c.size().tin for c in t.calls), "tokens_out": sum(c.tout for c in t.calls),
            "usd_actual_models": r6(D.cost_tx(t, "actual")),
            "usd_studionet_mix": r6(D.cost_tx(t, "mix")),
            "usd_all_gpt-oss-120b": r6(D.cost_tx(t, "gpt-oss-120b")),
            "usd_all_claude-sonnet-5.5": r6(D.cost_tx(t, "claude-sonnet-5.5")),
            "usd_single_call_same_model": r6(D.single_call_usd(t, "actual")),
        }
        per_tx.append(row)
        by_cell[(t.task, t.principle)].append(row)
    cells = []
    for (task, pr), rows in sorted(by_cell.items()):
        acc = sum(r["outcome"] == "accepted" for r in rows)
        tot = sum(r["usd_actual_models"] for r in rows)
        singles = [r["usd_single_call_same_model"] for r in rows if r["usd_single_call_same_model"]]
        single = st.mean(singles) if singles else None
        per_v = tot / acc if acc else math.inf
        cells.append({
            "task": task, "principle": pr, "n": len(rows), "accepted": acc,
            "mean_rounds": round(st.mean(r["rounds"] for r in rows), 2),
            "seats_ran_share": round(sum(r["seats_ran"] for r in rows) / sum(r["seats_total"] for r in rows), 3),
            "llm_calls_per_tx": round(st.mean(r["llm_calls"] for r in rows), 2),
            "tokens_in_per_tx": round(st.mean(r["tokens_in"] for r in rows)),
            "tokens_out_per_tx": round(st.mean(r["tokens_out"] for r in rows)),
            "usd_per_tx": r6(tot / len(rows)),
            "usd_per_verdict": r6(per_v),
            "usd_per_verdict_all_sonnet": r6(sum(r["usd_all_claude-sonnet-5.5"] for r in rows) / acc) if acc else "inf",
            "usd_per_verdict_all_gptoss": r6(sum(r["usd_all_gpt-oss-120b"] for r in rows) / acc) if acc else "inf",
            "usd_single_call": r6(single),
            "multiple_of_single_call": (round(per_v / single, 1) if single and math.isfinite(per_v) else ("inf" if single else None)),
            "max_usd_one_tx": r6(max(r["usd_actual_models"] for r in rows)),
        })
    return per_tx, cells


# ------------------------------------------------------------------ parametric
def reference(principle="comparative", **kw) -> D.Verdict:
    mix = D.studionet_mix()
    return replace(D.Verdict(principle=principle, pin=mix[0], pout=mix[1]), **kw)


def free_text_fail(rates, principle):
    """Measured round-1 failure on the free-text task (summaries), the hardest case."""
    key = {"strict": "summarize/strict", "comparative": "summarize/comparative",
           "noncomparative": "summarize/noncomparative", "code": "summarize/custom"}[principle]
    return rates["studionet_first_round_fail_by_cell"][key]


def scenario_tables(rates) -> dict:
    out = {}
    # 1. appeal rate x principle, two rotation regimes
    rows = []
    for regime in ("bradbury", "studionet_free_text"):
        for pr in PRINCIPLES:
            q = rates["bradbury_round_fail_rate"] if regime == "bradbury" else free_text_fail(rates, pr)
            for a in APPEAL_RATES:
                for revote in (11, 45):
                    e = D.expected(reference(pr, p_round_fail=q, appeal_rate=a, revote_committee=revote))
                    rows.append({"rotation_regime": regime, "principle": pr, "p_round_fail": round(q, 4),
                                 "appeal_rate": a, "revote_committee": revote,
                                 "usd_per_verdict": r6(e["per_verdict"]), "p_verdict": round(e["p_verdict"], 4),
                                 "multiple_of_single_call": round(e["multiple_of_single_call"], 1) if math.isfinite(e["multiple_of_single_call"]) else "inf"})
    out["appeals"] = rows
    # 2. price tier x principle (Bradbury regime, no appeals)
    rows = []
    for name, m in PRICE_TIERS.items():
        for pr in PRINCIPLES:
            v = reference(pr, p_round_fail=rates["bradbury_round_fail_rate"])
            if m:
                v = D.with_prices(v, m)
            e = D.expected(v)
            rows.append({"price_tier": name, "usd_in_per_M": round(v.pin, 4), "usd_out_per_M": round(v.pout, 4),
                         "principle": pr, "usd_per_verdict": r6(e["per_verdict"]), "usd_single_call": r6(e["single_call"])})
    out["price_tiers"] = rows
    # 3. evidence size
    rows = []
    for ev in (100, 500, 2000, 8000, 32000):
        for pr in PRINCIPLES:
            e = D.expected(reference(pr, evidence_tokens=ev, p_round_fail=rates["bradbury_round_fail_rate"]))
            rows.append({"evidence_tokens": ev, "principle": pr, "usd_per_verdict": r6(e["per_verdict"]),
                         "usd_single_call": r6(e["single_call"]), "multiple_of_single_call": round(e["multiple_of_single_call"], 1) if math.isfinite(e["multiple_of_single_call"]) else "inf"})
    out["evidence"] = rows
    # 4. hidden reasoning tokens
    rows = []
    for rt in (0, 300, 1500, 5000):
        for pr in PRINCIPLES:
            e = D.expected(reference(pr, reasoning_tokens=rt, p_round_fail=rates["bradbury_round_fail_rate"]))
            rows.append({"reasoning_tokens_per_call": rt, "principle": pr, "usd_per_verdict": r6(e["per_verdict"]),
                         "multiple_of_single_call": round(e["multiple_of_single_call"], 1) if math.isfinite(e["multiple_of_single_call"]) else "inf"})
    out["reasoning"] = rows
    # 5. committee size (low-value calls)
    rows = []
    for n in (1, 3, 5, 7):
        for pr in PRINCIPLES:
            e = D.expected(reference(pr, committee=n, p_round_fail=rates["bradbury_round_fail_rate"]))
            rows.append({"committee": n, "principle": pr, "usd_per_verdict": r6(e["per_verdict"]),
                         "llm_calls_per_round": D.llm_calls_per_round(reference(pr, committee=n))})
    out["committee"] = rows
    return out


def headline(rates) -> dict:
    q = rates["bradbury_round_fail_rate"]
    base = D.expected(reference("comparative", p_round_fail=q))
    worst = D.expected(reference("comparative", p_round_fail=free_text_fail(rates, "comparative"),
                                 appeal_rate=0.25, revote_committee=45, reasoning_tokens=1500))
    cheap = D.expected(D.with_prices(reference("code", p_round_fail=q), "gpt-oss-120b"))
    strict_free = D.expected(reference("strict", p_round_fail=free_text_fail(rates, "strict")))
    return {"reference_comparative_bradbury": base, "worst_case_comparative": worst,
            "cheapest_code_validator_gptoss": cheap, "strict_eq_free_text": strict_free}


def human_breakeven(ref_usd: float) -> list[dict]:
    fees = json.loads((OUT / "human_fees.json").read_text())
    return [{"id": f["id"], "label": f["label"], "usd": f["usd"], "who_pays": f["who_pays"], "source": f["source"],
             "verdicts_for_one_fee": round(f["usd"] / ref_usd)} for f in fees["items"]]


def self_host(rates, ref: D.Verdict) -> dict:
    """One validator's view: run its own seats on a rented GPU or pay an API per seat."""
    pr = D.prices()["gpu_rental"]
    gpu_h = pr["h100_pcie_per_hour"]
    api_seat = D.seat_usd(ref, "validator")
    load = rates["bradbury_seats_per_validator_hour"]
    # ASSUMED serving throughput of one H100 for a ~30B open model with batching (vLLM-class)
    prefill_tps, decode_tps = 15000.0, 1500.0
    tin = ref.evidence_tokens + ref.instruction_tokens + 400   # task + judge prompt
    tout = ref.answer_tokens + ref.judge_out_tokens
    capacity = 3600 / (tin / prefill_tps + tout / decode_tps)
    same_model = D.seat_usd(D.with_prices(ref, "gemma-4-31b-it"), "validator")
    return {
        "api_usd_per_seat_same_open_model_gemma-4-31b": same_model,
        "breakeven_seats_per_hour_vs_same_open_model_api": gpu_h / same_model,
        "gpu": "H100 PCIe, RunPod Secure Cloud on-demand", "gpu_usd_per_hour": gpu_h,
        "api_usd_per_validator_seat": api_seat,
        "bradbury_seats_per_validator_hour": load,
        "gpu_usd_per_seat_at_bradbury_load": gpu_h / load,
        "gpu_vs_api_at_bradbury_load": (gpu_h / load) / api_seat,
        "breakeven_seats_per_hour": gpu_h / api_seat,
        "assumed_prefill_tokens_per_s": prefill_tps, "assumed_decode_tokens_per_s": decode_tps,
        "assumed_capacity_seats_per_hour": capacity,
        "gpu_usd_per_seat_at_capacity": gpu_h / capacity,
        "breakeven_utilisation": (gpu_h / api_seat) / capacity,
    }


def explode_table(rates, cells) -> list[dict]:
    """Each multiplier relative to the reference verdict (comparative, Bradbury rates, no appeals)."""
    q = rates["bradbury_round_fail_rate"]
    base = D.expected(reference("comparative", p_round_fail=q))["per_verdict"]
    cases = [
        ("Reference: comparative, 2,000-token evidence, 5 seats, Bradbury rotation rate", reference("comparative", p_round_fail=q)),
        ("Free-text rotation rate measured on studionet (21% of rounds fail)", reference("comparative", p_round_fail=free_text_fail(rates, "comparative"))),
        ("Appeals on 25% of verdicts, re-vote of 11", reference("comparative", p_round_fail=q, appeal_rate=0.25)),
        ("Appeals on 25% of verdicts, re-vote of 45 (retired deployment)", reference("comparative", p_round_fail=q, appeal_rate=0.25, revote_committee=45)),
        ("1,500 hidden reasoning tokens per call", reference("comparative", p_round_fail=q, reasoning_tokens=1500)),
        ("32,000-token evidence", reference("comparative", p_round_fail=q, evidence_tokens=32000)),
        ("All of the above together", reference("comparative", p_round_fail=free_text_fail(rates, "comparative"), appeal_rate=0.25, revote_committee=45, reasoning_tokens=1500, evidence_tokens=32000)),
    ]
    rows = [{"case": n, "usd_per_verdict": r6(D.expected(v)["per_verdict"]),
             "x_reference": round(D.expected(v)["per_verdict"] / base, 2)} for n, v in cases]
    sv = D.expected(reference("strict", p_round_fail=free_text_fail(rates, "strict")))
    rows.append({"case": "strict_eq on free text (measured: 0 of 24 accepted, 4 rounds each)",
                 "usd_per_verdict": "inf", "x_reference": "inf (cost per transaction %.2fx, no verdict)" % (sv["per_tx"] / base)})
    return rows


def model_check(txs, rates) -> list[dict]:
    """Does the parametric model reproduce the measured studionet cells when fed their own sizes?"""
    from . import prompts as P
    rows = []
    by = defaultdict(list)
    for t in txs:
        by[(t.task, t.principle)].append(t)
    pmap = {"strict": "strict", "strict_canonical": "strict", "comparative": "comparative",
            "noncomparative": "noncomparative", "custom": "code"}
    for (task, pr), ts in sorted(by.items()):
        if task == "price" or (task, pr) == ("extract", "custom"):
            continue      # price: no LLM in most cells; extract/custom re-runs the task (= strict)
        texts = [P.corpus()[t.item] for t in ts]
        ev = st.mean(T.count(x) for x in texts)
        instr = st.mean(T.count(P.TASK_PROMPT[task](x)) for x in texts) - ev
        lead_out = st.mean(st.mean(c.size().tout for c in t.calls if c.role == "leader") for t in ts)
        seats_ran = sum(t.seats_ran for t in ts) / sum(t.seats_total for t in ts)
        # studionet: 5 validating seats incl. the leader's own check; idle share from these cells
        idle = 1 - (seats_ran * 6 - 1) / 5
        q = rates["studionet_first_round_fail_by_cell"][f"{task}/{pr}"]
        v = reference(pmap[pr], evidence_tokens=ev, instruction_tokens=instr, answer_tokens=lead_out,
                      leader_self_validates=True, idle_share=max(0.0, idle), p_round_fail=q)
        pred = D.expected(v)["per_tx"]
        meas = st.mean(D.cost_tx(t, "mix") for t in ts)
        rows.append({"task": task, "principle": pr, "measured_usd_per_tx_mix": r6(meas),
                     "model_usd_per_tx_mix": r6(pred), "model_over_measured": round(pred / meas, 2)})
    return rows


def main():
    txs = M.measure_all()
    per_tx, cells = measured(txs)
    wcsv("per_tx.csv", per_tx)
    wcsv("cells.csv", cells)
    rates = measured_rates()
    sc = scenario_tables(rates)
    for k, rows in sc.items():
        wcsv(f"sensitivity_{k}.csv", rows)
    hl = headline(rates)
    ref_usd = hl["reference_comparative_bradbury"]["per_verdict"]
    hb = human_breakeven(ref_usd)
    wcsv("human_breakeven.csv", hb)
    ex = explode_table(rates, cells)
    wcsv("explode.csv", ex)
    mc = model_check(txs, rates)
    wcsv("model_check.csv", mc)
    ref = reference("comparative", p_round_fail=rates["bradbury_round_fail_rate"])
    sh = self_host(rates, ref)
    tot_calls = sum(len(t.calls) for t in txs)
    summary = {
        "inputs": {"transactions": len(txs), "llm_calls_rebuilt": tot_calls,
                   "seats_total": sum(t.seats_total for t in txs), "seats_ran": sum(t.seats_ran for t in txs),
                   "token_count_cache_misses": len(T.MISSES),
                   "studionet_mix_usd_per_M": D.studionet_mix(), "template_overhead_tokens": D.template_overhead()},
        "rates": rates, "headline": hl, "self_host": sh,
        "measured_total_usd_408_tx": sum(r["usd_actual_models"] for r in per_tx),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    print(json.dumps({k: (v if k != "rates" else "...") for k, v in summary.items()}, indent=1, default=str)[:4000])


if __name__ == "__main__":
    main()
