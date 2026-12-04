"""Per-input statistics and the plain-English verdict.

A "case" is one method called with one set of arguments, run N times. For each case preflight
reports how often validators agreed in round 1, how runs ended, how many rounds and idle seats
they used, which leader outputs were proposed, how each validator model voted, time and fee,
and then a verdict with concrete fixes.

Verdict levels, worst first:

    STALLS       fewer than half the runs were accepted
    UNRELIABLE   some runs were not accepted
    UNUSABLE     runs were accepted, but an accepted output is empty or holds leaked reasoning
    ROTATES      every run was accepted, but some needed a new leader (extra rounds, extra fee)
    ROLLS BACK   validators agreed that the call fails (the contract raised); check it is intended
    PASSES       every run agreed in round 1

Output drift (different accepted outputs for the same input) is reported next to the verdict,
because for free text it is expected and for a stored value it may matter.
"""
import json
import math
import re
from collections import Counter

from . import evidence

STALLS, UNRELIABLE, UNUSABLE, ROTATES, ROLLS_BACK, PASSES = (
    "STALLS", "UNRELIABLE", "UNUSABLE", "ROTATES", "ROLLS BACK", "PASSES")
VERDICT_ORDER = [STALLS, UNRELIABLE, UNUSABLE, ROTATES, ROLLS_BACK, PASSES]
HEADLINES = {
    STALLS: "Likely to stall",
    UNRELIABLE: "Sometimes fails to reach agreement",
    UNUSABLE: "Agrees, but on output the contract cannot use",
    ROTATES: "Agrees, but sometimes needs a new leader",
    ROLLS_BACK: "Validators agree the call fails",
    PASSES: "Agrees in round 1",
}
ONE_ROUND_FEE = 78.7e12          # benchmark: the fee of one round on studionet (README section 3)


def wilson(k, n, z=1.96):
    """95% Wilson score interval (same formula as the benchmark's analyze.py)."""
    if n == 0:
        return (None, None)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def quantile(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def _key(out):
    """Readable identity of a leader output: the value as JSON, or [status] + error text."""
    if not isinstance(out, dict):
        return "[%s]" % out
    if out.get("status") == "return":
        return json.dumps(out.get("value"), ensure_ascii=False, sort_keys=True)
    return "[%s] %s" % (out.get("status"), out.get("text", ""))


def _canon_text(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def kind_of(values):
    """What the method returns, judged from the outputs: number, label, text, object or none."""
    vals = [v for v in values if v is not None]
    if not vals:
        return "none"
    if all(isinstance(v, bool) for v in vals):
        return "label"
    if all(isinstance(v, (int, float)) for v in vals):
        return "number"
    if all(isinstance(v, str) for v in vals):
        return "text" if max(len(v.split()) for v in vals) > 3 else "label"
    if all(isinstance(v, (dict, list)) for v in vals):
        return "object"
    return "mixed"


def summarise_case(case_id, method, args, runs, findings=(), one_round_fee=None, principles=(),
                   pooled=False):
    """runs: list of receipts.tx_metrics dicts. findings: lint findings for this method.
    one_round_fee: the fee of a one-round transaction on this network (default: the
    benchmark's studionet figure). principles: the SDK principle calls in the method, from
    lint.principle_sites(); used to name the likely cause. pooled: the runs mix several inputs
    (benchmark replay), so different accepted outputs are not drift."""
    one_round_fee = one_round_fee or ONE_ROUND_FEE
    n = len(runs)
    k1 = sum(1 for r in runs if r["round1_agreed"])
    outcomes = Counter(r["outcome"] or "unknown" for r in runs)
    accepted = [r for r in runs if r["outcome"] == "accepted"]
    seats = Counter()
    seats1 = Counter()
    models = {}
    for r in runs:
        seats.update(r["seats"])
        seats1.update(r["seats_round1"])
        for m, votes in r["models"].items():
            models.setdefault(m, Counter()).update(votes)
    finals = [r["final_output"] for r in accepted]
    distinct_final = Counter(_key(f) for f in finals)
    proposed = Counter()
    for r in runs:
        for o in r["leader_outputs"]:
            proposed[_key(o["output"])] += 1
    all_values = [o["output"].get("value") for r in runs for o in r["leader_outputs"]
                  if isinstance(o["output"], dict) and o["output"].get("status") == "return"]
    fees = [r["fee"] for r in runs if r["fee"]]
    total_seats = sum(seats.values())
    s = {
        "case": case_id, "method": method, "args": args, "n": n,
        "round1_agreed": k1, "round1_rate": k1 / n if n else None,
        "round1_ci": wilson(k1, n),
        "outcomes": dict(outcomes),
        "accepted": len(accepted),
        "rolled_back": sum(1 for r in accepted if r["rolled_back"]),
        "malformed": sum(1 for r in runs if r["malformed"]),
        "rounds_mean": sum(r["rounds"] for r in runs) / n if n else None,
        "rounds_max": max((r["rounds"] for r in runs), default=None),
        "seats": dict(seats), "seats_round1": dict(seats1),
        "idle_share": seats["idle"] / total_seats if total_seats else None,
        "models": {m: dict(v) for m, v in sorted(models.items())},
        "kind": kind_of(all_values),
        "distinct_accepted_outputs": len(distinct_final),
        "distinct_proposed_outputs": len(proposed),
        "accepted_outputs": [{"output": _short(k), "runs": c} for k, c in distinct_final.most_common()],
        "proposed_outputs": [{"output": _short(k), "runs": c} for k, c in proposed.most_common(6)],
        "t_decided_median": quantile([r["t_decided_s"] for r in runs], 0.5),
        "t_decided_p90": quantile([r["t_decided_s"] for r in runs], 0.9),
        "t_finalized_median": quantile([r["t_finalized_s"] for r in runs], 0.5),
        "fee_mean": sum(fees) / len(fees) if fees else None,
        "fee_rounds_equiv": (sum(fees) / len(fees)) / one_round_fee if fees else None,
        "txs": [r["tx"] for r in runs],
        "findings": [f.as_dict() if hasattr(f, "as_dict") else f for f in findings],
        "principles": sorted(set(principles)),
        "pooled": pooled,
    }
    s["disagreement"] = diagnose_disagreement(runs)
    s["verdict"] = verdict(s)
    s["headline"] = HEADLINES[s["verdict"]]
    s["explanation"] = explain(s)
    s["fixes"] = fixes(s)
    return s


def _short(key, limit=160):
    return key if len(key) <= limit else key[:limit - 1] + "…"


def diagnose_disagreement(runs):
    """Pairs of outputs that honest nodes produced for the same transaction and that differ.

    Two sources: (1) the leaders of consecutive rounds of one transaction, which each ran the
    function themselves, and (2) a disagreeing validator whose receipt carries a value other than
    the leader's. A validator receipt often repeats the leader's value (for judge principles it
    is not the validator's own computation), so identical values are skipped."""
    pairs = []
    seen = 0
    for r in runs:
        lead = [o["output"].get("value") for o in r["leader_outputs"]
                if isinstance(o["output"], dict) and o["output"].get("status") == "return"]
        for a, b in zip(lead, lead[1:], strict=False):
            seen += 1
            if a != b:
                pairs.append((a, b))
        for v in r["disagreeing_validator_outputs"]:
            seen += 1
            if lead and v != lead[0]:
                pairs.append((lead[0], v))
    out = {"compared": seen, "differing": len(pairs)}
    if not pairs:
        return out
    nums = [(a, b) for a, b in pairs if isinstance(a, (int, float)) and isinstance(b, (int, float))
            and not isinstance(a, bool) and not isinstance(b, bool)]
    texts = [(a, b) for a, b in pairs if isinstance(a, str) and isinstance(b, str)]
    if nums:
        rel = [abs(a - b) / max(abs(a), abs(b)) for a, b in nums if max(abs(a), abs(b)) > 0]
        out["numeric_pairs"] = len(nums)
        out["max_relative_gap"] = max(rel) if rel else 0.0
    if texts:
        out["text_pairs"] = len(texts)
        out["same_after_normalising"] = sum(1 for a, b in texts if _canon_text(a) == _canon_text(b))
    return out


def verdict(s):
    n = s["n"]
    if not n:
        return STALLS
    if s["accepted"] * 2 < n:
        return STALLS
    if s["accepted"] < n:
        return UNRELIABLE
    if s["malformed"]:
        return UNUSABLE
    if s["round1_agreed"] < n:
        return ROTATES
    if s["rolled_back"] == n:
        return ROLLS_BACK
    return PASSES


def _cause(s):
    """One short phrase naming the most likely cause, from lint findings, the principles the
    method uses and what disagreeing validators reported."""
    rules = {f["rule"] for f in s["findings"]}
    ps = set(s.get("principles") or ())
    strict = "strict_eq" in ps
    d = s["disagreement"]
    if "PF101" in rules or (strict and s["kind"] == "text" and d.get("text_pairs")
                            and not d.get("same_after_normalising")):
        return "strict_eq on free text"
    if "PF103" in rules:
        return "strict_eq on a whole web response"
    if "PF102" in rules or (strict and d.get("numeric_pairs")):
        return "strict_eq on a raw number that moves between reads"
    if "PF107" in rules:
        return "strict_eq on an object that carries free text"
    if d.get("text_pairs") and d.get("same_after_normalising"):
        return "outputs that differ only in case, spacing or punctuation"
    if strict and s["kind"] == "label" and s["seats"].get("disagree") \
            and not d.get("same_after_normalising"):
        return "an input that more than one label fits (some validators' models chose another)"
    if ps & {"run_nondet", "run_nondet_unsafe"}:
        return "the validator code rejecting the leader's output"
    if ps & {"prompt_comparative", "prompt_non_comparative"}:
        return "an LLM judge disagreeing with itself across models"
    if d.get("numeric_pairs"):
        return "a number that moves between reads"
    if s["kind"] == "text" and d.get("text_pairs"):
        return "leader and validators producing different text"
    return ""


def explain(s):
    n, v = s["n"], s["verdict"]
    parts = []
    und = s["outcomes"].get("undetermined", 0)
    parts.append("%d of %d runs agreed in round 1" % (s["round1_agreed"], n))
    if s["accepted"] < n:
        parts.append("%d ended %s" % (n - s["accepted"], "UNDETERMINED" if und == n - s["accepted"]
                                       else "without acceptance"))
        if s["rounds_max"]:
            parts[-1] += " after %d rounds" % s["rounds_max"]
    elif s["round1_agreed"] < n:
        parts.append("the rest needed a new leader (mean %.2f rounds)" % s["rounds_mean"])
    if s["malformed"]:
        parts.append("%d accepted output(s) were empty or held leaked model reasoning" % s["malformed"])
    text = HEADLINES[v] + ": " + ", ".join(parts) + "."
    cause = _cause(s)
    if cause and v in (STALLS, UNRELIABLE, ROTATES):
        text += " Likely cause: %s." % cause
    if v == STALLS and cause == "strict_eq on free text":
        text += " Switch to a canonicalised value or a code validator."
    elif v == ROLLS_BACK:
        text += " Every run raised in the contract; if that is not the intended answer for this" \
                " input, fix the input or the code before deploying."
    if s["distinct_accepted_outputs"] > 1 and s["kind"] in ("label", "number", "object") \
            and not s["pooled"]:
        text += " Accepted output changed between runs (%d different values)." % \
            s["distinct_accepted_outputs"]
    return text


FIX_BY_CAUSE = {
    "strict_eq on free text": "PF101",
    "strict_eq on a whole web response": "PF103",
    "strict_eq on a raw number that moves between reads": "PF102",
    "strict_eq on an object that carries free text": "PF107",
    "an LLM judge disagreeing with itself across models": "PF108",
    "leader and validators producing different text": "PF101",
    "a number that moves between reads": "PF102",
}


def fixes(s):
    """Concrete suggestions: lint fixes for this method first, then data-driven ones."""
    from .lint import RULES
    out = []
    seen = set()

    def add(rule=None, text=None, cite=None):
        if rule and rule not in seen:
            seen.add(rule)
            spec = RULES[rule]
            out.append({"rule": rule, "fix": spec["fix"],
                        "evidence": evidence.cite(spec["fact"]) if spec["fact"] else ""})
        elif text:
            out.append({"rule": "", "fix": text, "evidence": cite or ""})

    for f in s["findings"]:
        add(rule=f["rule"])
    cause = _cause(s)
    if s["verdict"] in (STALLS, UNRELIABLE, ROTATES) and cause in FIX_BY_CAUSE:
        add(rule=FIX_BY_CAUSE[cause])
    if cause == "the validator code rejecting the leader's output" and s["round1_agreed"] < s["n"]:
        add(text="Look at the rejected leader outputs listed above: some may be acceptable answers "
                 "your validator is too strict about, others real failures it rightly caught.",
            cite=evidence.cite("code_validator_too_strict"))
    if cause.startswith("an input that more than one label fits"):
        add(text="The labels are already canonical, so the split is about meaning: different "
                 "models read this input differently. Settle ties in the prompt (an order of "
                 "preference between labels, or a rule for mixed cases) so every model lands on "
                 "one answer, or accept that such inputs cost extra rounds.")
    d = s["disagreement"]
    if d.get("numeric_pairs") and d.get("max_relative_gap"):
        gap = d["max_relative_gap"]
        bps = max(1, math.ceil(gap * 10000 * 2))
        add(text="The largest gap between two numbers honest nodes produced for the same "
                 "transaction was %.4f%%. A tolerance of %d basis points (twice that gap) would have "
                 "accepted every pair seen here; leave more room for a faster-moving source (the "
                 "benchmark's 50 basis points agreed 24 of 24)." % (gap * 100, bps),
            cite=evidence.cite("canonical_number"))
    if d.get("text_pairs") and d.get("same_after_normalising"):
        add(text="%d of %d differing outputs were identical after lowercasing and removing "
                 "punctuation: normalise the value inside the function before strict_eq compares "
                 "it." % (d["same_after_normalising"], d["text_pairs"]))
    if s["malformed"]:
        add(rule="PF105")
    if s["fee_rounds_equiv"] and s["fee_rounds_equiv"] > 1.5:
        add(text="These runs cost on average %.1f rounds' worth of fee; every extra round is paid "
                 "again." % s["fee_rounds_equiv"], cite=evidence.cite("fee_per_round"))
    return out
