"""Write data/prereg.json ONCE, before any studionet call. Refuses to overwrite."""
import hashlib
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prereg.json")
SEED = "blindspot-v1"


def h(s):
    return int(hashlib.sha256(s.encode()).hexdigest(), 16)


def sha_file(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


def main():
    if os.path.exists(OUT):
        raise SystemExit("prereg.json already written; never overwritten")
    B = json.load(open(os.path.join(ROOT, "data", "blindspot_v1.json")))
    W = [e["id"] for e in B["W"]]
    R = [e["id"] for e in B["R"]]
    neutral_R = sorted(sorted(R, key=lambda i: h("%s|neutral|%s" % (SEED, i)))[:13])
    noise_R = sorted(sorted(R, key=lambda i: h("%s|noise|%s" % (SEED, i)))[:10])
    ref = {e["id"]: e["reference_label"] for e in B["W"] + B["R"]}
    jobs = ([{"arm": "flip", "mode": "yes", "item": i, "prior": ref[i]} for i in W + R]
            + [{"arm": "neutral", "mode": "neutral", "item": i, "prior": ref[i]} for i in W + neutral_R]
            + [{"arm": "noise", "mode": "no", "item": i, "prior": ref[i]} for i in noise_R])
    jobs.sort(key=lambda j: h("%s|order|%s|%s" % (SEED, j["arm"], j["item"])))
    p = {
        "study": "burden-flip",
        "written_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "written_before_any_live_call": True,
        "pinned": {"data/blindspot_v1.json": sha_file("data/blindspot_v1.json"),
                   "contracts/burden_flip.py": sha_file("contracts/burden_flip.py"),
                   "data/inputs/daf_rounds.csv": sha_file("data/inputs/daf_rounds.csv"),
                   "data/inputs/jvs_items.jsonl": sha_file("data/inputs/jvs_items.jsonl")},
        "question": ("Does flipping the contract's default ('if the text does not establish NO, answer YES') expose "
                     "unanimous-but-wrong items as unstable where votes and re-runs are blind?"),
        "sets": {"W": W, "R": R, "neutral_R": neutral_R, "noise_R": noise_R,
                 "rule_neutral_R": "13 R items with the lowest SHA-256('blindspot-v1|neutral|' + id)",
                 "rule_noise_R": "10 R items with the lowest SHA-256('blindspot-v1|noise|' + id)"},
        "arms": {
            "baseline": "default-no verdicts already in the saved receipts (DAF rounds.csv); no new transactions",
            "flip": "mode 'yes' (if the text does not establish that the answer is no, answer yes), all W + R items, once",
            "neutral": "mode 'neutral' (yes / no / undetermined, no default), all W + neutral_R, once",
            "noise": "mode 'no' (byte-identical JuryJudge prompt), noise_R, once"},
        "definitions": {
            "verdict": "the decided transaction's agreed label (returned '<label>|<decision>'); a transaction that is "
                       "not decided MAJORITY_AGREE has verdict 'no_consensus'",
            "flip": "verdict != the item's reference_label in blindspot_v1.json (W: its wrong accepted label; R: gold)",
            "flip_primary_no_consensus": "counts as flip (not stable)",
            "flipgate": "finalize a default-no verdict v0 iff v0 in {yes, no} and the item's flip-arm verdict == v0",
            "legal_rounds_C4": "every accepted (a > d) jvs/odsec round in daf_rounds.csv (118 rounds = DAF study-split test set)",
            "C4_estimator": ("post-stratified by stratum: W items (all observed, weight 1); right gold-yes items "
                             "(weight N_right_yes / n_R_yes); right gold-no items (weight N_right_no / n_R_no); each "
                             "accepted round of an observed item gets its item's weight. coverage = sum w*finalized / "
                             "sum w; finalized error = sum w*finalized*err / sum w*finalized. 95% CI: 4000-sample "
                             "stratified item bootstrap, seed 20261205")},
        "claims": {
            "C1": "flip rate W minus flip rate R >= 0.30 AND one-sided Fisher exact p < 0.01 (W greater)",
            "C2": "flip rate on R <= 0.20",
            "C3": ">= 9 of DAF's 14 safe-looking-but-wrong rounds (X1) flip (flip-arm verdict != the round's label)",
            "C4": "FlipGate on legal rounds: finalized error <= 0.05 AND coverage >= 0.60 (DAF M1 comparable: 20.2% at 71.2%)",
            "C5": "flip rate among gold-yes W items >= 0.80",
            "C6": "on-chain FlipGate decisions identical to offline: 100% (per-transaction decisions of the flip arm, and "
                  "gate_batch bits, including a repeat)"},
        "controls": {
            "noise_floor": "noise arm: share of noise_R whose default-no re-run verdict != gold; reported next to C2",
            "permutation_null": ("on accepted legal rounds of W+R items: AUROC(M1 + 10^6 * unstable) - AUROC(M1), M1 as in DAF "
                                 "(re-runs = other transactions on the same item); null = 2000 item-level permutations "
                                 "of the unstable flag (seed 20261205); one-sided p = (1 + #null >= observed) / 2001"),
            "neutral_3way": ("neutral arm: for W, share whose verdict != reference split into 'undetermined' and "
                             "'opposite answer'; exact McNemar flip vs neutral on the 17 W items; same for neutral_R")},
        "sensitivities": ["C1 without the 2 W items whose reference label is 'invalid' (any yes/no verdict flips them)",
                          "C1/C2 with no_consensus verdicts excluded instead of counted as flips",
                          "C3 counted per distinct item (10 items) as well as per round (14)"],
        "held_out_offline": ("prediction-market UNKNOWN-vs-forced-choice is not run live; the motivating-fact audit of "
                             "the 68 wrong accepted verdicts (including pmr UNKNOWN after failed fetches) is offline only"),
        "budget": {"planned_transactions": 1 + len(jobs) + 2, "hard_cap": 98,
                   "re_sends": "only for transport failures (no receipt); never to re-roll a decided verdict",
                   "etiquette": "<= 25 requests/min (>= 2.6 s spacing), custom User-Agent, resumable, tx hash recorded before waiting"},
        "jobs": jobs,
        "seed": 20261205}
    json.dump(p, open(OUT, "w"), indent=1)
    os.chmod(OUT, 0o444)
    print(p["written_at_utc"], "jobs", len(jobs), "planned tx", p["budget"]["planned_transactions"])


if __name__ == "__main__":
    main()
