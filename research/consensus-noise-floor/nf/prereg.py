"""Write data/prereg.json: the claims, definitions and analysis plan, fixed BEFORE any live transaction.

    python -m nf.prereg            write it (refuses to overwrite once the live run has started)

The file stores the registration, a UTC timestamp, the SHA-256 of the canonical JSON of the
registration, and the git blob id of the contract. nf/live.py refuses to send anything unless the
hash checks out, and copies the hash into data/live/run.json at the first live step, so the order
"claims first, data second" can be checked from the files.
"""
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prereg.json")
RUN = os.path.join(ROOT, "data", "live", "run.json")

DEFINITIONS = {
    "seat_output": "The text in the 'NF-OUT ' line that a seat printed to stdout (genvm_result.stdout). Every "
                   "executed seat of every round counts: the leader (leader mode), the leader re-checking its own "
                   "proposal (validator mode), and each validator. Seats cancelled at quorum (idle), timed out or "
                   "without the line have no output and are excluded.",
    "seat_model": "The model in the seat's LLM token bill key 'node-<address>/<model>' (execution_stats.llm.tokens). "
                  "If the seat has no bill, the model configured for that address in the same record "
                  "(node_config.model or node_config.primary_model.model). 'policy:prd-' prefixes are dropped. "
                  "'Family' in the claims means this model label (one label per family on studionet).",
    "match": "Primary: byte-identical output strings. Secondary (reported beside it, never in place of it): "
             "identical after stripping leading/trailing whitespace and collapsing internal whitespace runs.",
    "within_model_match_rate": "For one prompt class: over every prompt id in the class, all unordered pairs of seat "
                               "outputs to that prompt id from the same model (across all transactions of that "
                               "prompt), pooled by pair count; the share of pairs that match.",
    "between_model_match_rate": "Same, over pairs from different models.",
    "ci": "95% percentile interval from a cluster bootstrap over transactions (transactions resampled with "
          "replacement within each prompt id, 4000 replicates, seed 20261204). Wilson intervals for simple "
          "proportions of independent units.",
    "consensus_same_model_disagree": "Validator-mode seats other than the leader's own re-check, whose model equals "
                                     "the model of that round's leader: share whose output differs from the "
                                     "leader's output (that is, a strict-equality disagree caused by a same-model "
                                     "difference).",
    "first_divergence": "For a mismatched pair: index (0-based) of the first differing whitespace-delimited word, "
                        "and of the first differing character. No tokenizer is available for every model, so words "
                        "stand in for tokens and this is said wherever the number is used.",
    "main_sample": "Main-arm transactions, plus the two unsalted pre-check L1 transactions if the pre-check finds "
                   "no cache. The salted pre-check transaction is reported in the pre-check section only.",
}

PRECHECK_RULE = (
    "Send L1 twice unsalted, back to back, then once with a nonce line. A response cache is judged PRESENT if any "
    "model has a seat in the second unsalted transaction whose output is byte-identical to an output of the same "
    "model in the first AND (that seat's processing time is under 25% of the median processing time of the same "
    "model's seats in the first transaction OR its token bill shows 0 output tokens). Present -> every main "
    "transaction carries its own nonce line (salt_main=true), and the README says so. Absent -> main runs unsalted "
    "(salt_main=false). Identical long outputs without the speed/bill signal are reported as determinism, not cache.")

CLAIMS = [
    {"id": "C1", "claim": "Copy controls (K1, K2): within-model exact match rate >= 0.99 (null: no noise on copying)",
     "command": "python -m nf.analyze  -> summary.json claims.C1.observed (within_model.copy.exact.rate)",
     "threshold": ">= 0.99 (point estimate); CI reported", "direction": "ge", "value": 0.99},
    {"id": "C2", "claim": "One-token factual (T1, T2): within-model exact match rate >= 0.95",
     "command": "python -m nf.analyze  -> summary.json claims.C2.observed (within_model.short.exact.rate)",
     "threshold": ">= 0.95 (point estimate); CI reported", "direction": "ge", "value": 0.95},
    {"id": "C3", "claim": "Long text (L1, L2): at least one model with >= 10 within-model pairs in the class has "
                          "exact self-match < 0.50; first-divergent word and character index reported",
     "command": "python -m nf.analyze  -> summary.json claims.C3.observed (min per-model long self-match), "
                "first_divergence.long",
     "threshold": "min over eligible models < 0.50", "direction": "lt", "value": 0.50},
    {"id": "C4", "claim": "Long text: within-model mismatch rate >= 0.5 x between-model mismatch rate",
     "command": "python -m nf.analyze  -> summary.json claims.C4.observed (ratio within/between mismatch, long)",
     "threshold": "ratio >= 0.5 (point estimate); bootstrap CI of the ratio reported", "direction": "ge",
     "value": 0.5},
    {"id": "C5", "claim": "Cross-check: the same-model disagree rate mined from research/receipts-atlas (validator "
                          "seats whose configured model equals the round leader's, votes agree/disagree only) and "
                          "this study's consensus_same_model_disagree on the short prompts (K1, K2, T1, T2) have "
                          "overlapping 95% intervals",
     "command": "python -m nf.analyze  -> summary.json claims.C5 (atlas Wilson CI vs this study's bootstrap CI)",
     "threshold": "intervals overlap", "direction": "overlap", "value": None},
]

PLAN = {
    "prompts": "K1, K2 (copy), T1, T2 (one token), L1, L2 (about 250 words); text fixed in contracts/noise_floor.py",
    "repeats": "12 transactions per prompt id (L1: 10 main + the 2 unsalted pre-check if no cache)",
    "budget": "<= 80 studionet transactions in total, deploy included (planned 74)",
    "equivalence": "strict equality of the raw output string; leader's raw output is the return value",
    "rotations": "studionet default (no override): a disagreement rotates the leader, and every round's seats count",
    "reporting": "All five claims are reported with their observed values whatever they are. No claim, threshold or "
                 "definition is changed after data is seen; anything added later is labelled exploratory.",
    "exploratory_allowed": "per-model tables, processing time, token counts, leader self-recheck match rate, share "
                           "of all disagree votes that are same-model, sensitivity without router-gpt seats",
}


def registration() -> dict:
    return {"study": "consensus-noise-floor", "network": "GenLayer studionet (chain 61999)",
            "author": "3books / ForeignRiches Capital, Clarke validator operator",
            "question": "When validators running the same model get the same prompt, how often do their outputs "
                        "differ, and how much of GenLayer dissent is that noise rather than real disagreement?",
            "definitions": DEFINITIONS, "precheck_rule": PRECHECK_RULE, "claims": CLAIMS, "plan": PLAN}


def git_blob(path):
    try:
        return subprocess.run(["git", "hash-object", path], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def main():
    if os.path.exists(OUT) and os.path.exists(RUN):
        raise SystemExit("live run already started: prereg.json is frozen")
    reg = registration()
    body = json.dumps(reg, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    contract = os.path.join(ROOT, "contracts", "noise_floor.py")
    out = {"registration": reg, "sha256": hashlib.sha256(body.encode()).hexdigest(),
           "registered_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "contract_sha256": hashlib.sha256(open(contract, "rb").read()).hexdigest(),
           "contract_git_blob": git_blob(contract),
           "note": "sha256 is over json.dumps(registration, sort_keys=True, separators=(',',':'), "
                   "ensure_ascii=False). Written before any live transaction; nf/live.py checks it."}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print("prereg sha256", out["sha256"], out["registered_at_utc"])


if __name__ == "__main__":
    main()
