"""Write data/prereg.json ONCE, before any transaction. Refuses to overwrite.

    python -m sfx.prereg

It fixes the hypotheses, thresholds, units, exclusions and analysis, and pins the SHA-256 of the
two contracts, the repair module and the item file. sfx/live.py refuses to send a transaction if
any of those hashes no longer match.
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prereg.json")
PINNED = ["schemafix.py", "contracts/schema_probe.py", "contracts/control_probe.py", "data/items.json"]


def sha(rel):
    return hashlib.sha256(open(os.path.join(ROOT, rel), "rb").read()).hexdigest()


def body() -> dict:
    from sfx.stats import power_fisher
    return {
        "schema": "schemafix.prereg.v1",
        "question": ("Under real GenLayer consensus on studionet, how often does each model family's leader output fail "
                     "the contract's own JSON schema as schema complexity rises, and does a JSON Schema in the prompt "
                     "plus a deterministic syntax-only repair step before the check cut rotations without letting "
                     "wrong verdicts through?"),
        "design": {
            "contracts": {"probe": "contracts/schema_probe.py (SchemaProbe.judge(tier, arm, item))",
                          "control": "contracts/control_probe.py (ControlProbe.run(raw), deterministic)"},
            "tiers": {"1": "{accept, reason}", "2": "{label, accept, score, reason, evidence_refs}",
                      "3": "{accept, novelty, significance, reusability, reason, evidence_refs}: modelled on the "
                           "ethpq.org adjudication check (exact key set, bands 0..3, bounded reason, refs from a "
                           "contract list incl. the submission id, accept requires bands >= 1)"},
            "arms": {"baseline": "field names in prompt; exec_prompt(response_format='json'); strict check",
                     "repair": "JSON Schema in prompt; exec_prompt as text; sf_repair; the same strict check"},
            "validators": "code-only re-check of the leader's object; no validator model call, so every rotation "
                          "is caused by the leader's output",
            "items": "10 gold-labelled submissions (5 accept, 5 reject), data/items.json",
            "allocation": "tier 3: 10 items x 2 runs x 2 arms = 40; tiers 1 and 2: 10 x 1 x 2 = 20 each; total 80 "
                          "probe transactions, order shuffled with seed 20261205 (arms interleaved)",
            "budget": {"max_tx": 90, "planned": "2 deploys + 6 control + 80 probe = 88; 2 spare, used only to "
                                                "re-send a job whose send returned no hash"}},
        "units": {
            "transaction": "one judge() call",
            "leader_attempt": "one consensus round's leader seat in a judge() transaction",
            "schema_failure_round": "a leader attempt whose execution is not SUCCESS and whose error message "
                                    "starts with 'SFX|' (stages host, check, repair_reject)",
            "other_leader_error": "a non-SUCCESS leader attempt without the SFX prefix (reported separately; a "
                                  "sensitivity analysis counts them as schema failures too)",
            "leader_family": "model from the leader seat's execution_stats.llm.tokens key, else "
                             "node_config.primary_model.model; prefixes 'policy:', 'prd-' and 'provider/' removed",
            "time_to_acceptance": "seconds from the first round's monitoring PENDING to the last round's ACCEPTED"},
        "claims": {
            "C1": {"what": "per-family and per-tier malformed-leader rate in the baseline arm "
                           "(schema_failure_round / leader_attempt), with 95% Wilson intervals",
                   "test": "descriptive; a rise with tier is claimed only if a Cochran-Armitage trend test over "
                           "tiers 1..3 (baseline, families pooled) gives p < 0.05",
                   "prediction": "tier 3 rate > tier 1 rate"},
            "C2": {"what": "share of transactions with >= 1 schema_failure_round, repair vs baseline, tiers pooled "
                           "(40 vs 40)",
                   "pass": "relative reduction >= 70% AND two-sided Fisher exact p < 0.05",
                   "secondary": "the same on tier 3 alone (20 vs 20); schema_failure_round counts per arm"},
            "C3": {"what": "false accepts: transactions on gold-reject items whose stored verdict has accept = true, "
                           "over gold-reject transactions with a stored verdict; repair minus baseline",
                   "pass": "point estimate <= +2 percentage points",
                   "non_inferiority_shown_only_if": "upper bound of the Newcombe 95% interval of the difference "
                                                    "<= +2 pp (not expected at this n; stated in advance)",
                   "also_reported": "false rejects on gold-accept items"},
            "C4": {"what": "median time_to_acceptance in transactions that had >= 1 rotation, repair vs baseline",
                   "pass": "drop >= 30%",
                   "testable_only_if": ">= 3 rotated transactions in each arm; otherwise reported as not testable",
                   "secondary": "median time_to_acceptance over all transactions, with a permutation p"}},
        "controls": {
            "deterministic_contract": "6 ControlProbe.run transactions: expect 0 rotations and 0 disagree votes, "
                                      "and the on-chain output equal to the offline sf_repair output on 6 of 6",
            "byte_identity": "repair arm: every leader output with pre_ok = true must have identical = true and "
                             "actions = [] (100%)",
            "stratification": "C2 and C1 are reported per leader family; no family-level test"},
        "cross_checks": {
            "ethpq_replay": {"what": "re-serialise every leader proposal that passed the ethpq.org check (decoded "
                                     "from the shipped receipts of research/ethpq-judge-audit) and run sf_repair",
                             "expected": "110 of 110 unchanged and passing the type check; 0 of the 44 logged "
                                         "rotation rounds replayable, because the receipts keep only the "
                                         "contract's error string, not the model's reply",
                             "disclosure": "this replay was dry-run while the module was written, before this "
                                           "file was frozen; it is a regression check, not a prediction"},
            "offline_corpus": {"expected": "valid variants 100% byte-identical; fixable 100% returned deep-equal; "
                                           "ambiguous 100% refused; typed 0% made to pass; 0 silent changes",
                               "disclosure": "the corpus and module were developed together; these are acceptance "
                                             "tests of the module, not hypotheses about models"},
            "independent_parser": "verify.py shares no code with sfx/ or schemafix.py: it decodes the raw "
                                  "receipts' calldata, re-classifies every round and recomputes the headline numbers"},
        "exclusions": "a job whose send fails with no hash, or that is not finalised within 40 minutes, is excluded "
                      "and listed; UNDETERMINED transactions count for C1/C2/C4 rotations but carry no verdict for C3",
        "power_note": {"fisher_power_n40_per_arm": {
            "baseline_10pct_repair_3pct": power_fisher(0.10, 0.03, 40),
            "baseline_20pct_repair_6pct": power_fisher(0.20, 0.06, 40),
            "baseline_30pct_repair_9pct": power_fisher(0.30, 0.09, 40),
            "baseline_20pct_repair_0pct": power_fisher(0.20, 0.0, 40)},
            "reading": "with ~90 transactions C2 is underpowered unless the baseline failure rate is >= ~30% or the "
                       "repair arm reaches ~0; a non-significant C2 will be reported as 'not shown', not as 'no "
                       "effect'"},
        "network": {"name": "studionet", "rpc": "https://studio.genlayer.com/api", "chain_id": 61999},
        "pinned_sha256": {p: sha(p) for p in PINNED},
    }


def main():
    if os.path.exists(OUT):
        print("data/prereg.json already exists; it is frozen. Not overwriting.")
        return 1
    sys.path.insert(0, ROOT)
    b = body()
    b["created_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(b, f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote data/prereg.json at", b["created_at_utc"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
