"""Write data/prereg.json (the registration and its SHA-256). Run once, before the first transaction; live.py refuses
to send if the file is missing or no longer matches its hash."""
import hashlib
import json
import os
import sys

from . import DATA, ROOT

PREREG = os.path.join(DATA, "prereg.json")

REG = {
    "study": "self-report-signals",
    "written_utc": "2026-12-05T01:42:00Z",
    "written_before": "any studionet transaction of this study, and before any model output on these 50 items was seen in this study. "
                      "Read beforehand: the frozen set's definitions and per-item historical rounds (blindspot_v1.json), the READMEs "
                      "of difficulty-aware-finality and peer-prediction-scoring. The contract was tested only with mocked model replies.",
    "author": "3books / ForeignRiches Capital, Clarke validator operator",
    "question": "The leader returns {label, confidence bucket, predicted share of other validators answering yes}; consensus "
                "compares only the label. Can stated confidence, or the surprisingly-popular (SP) correction computed from every "
                "seat's own report, catch W items (items on which accepted, typically unanimous, verdicts were wrong)?",
    "replicates": ["Denisov-Blanch et al., arXiv 2603.06612: no aggregation method consistently beat single samples; SP helped on "
                   "some benchmarks and hurt on others; verbalized confidence tracks agreement about as well as accuracy",
                   "Vishwarupe, Shadbolt, Alwazae, NeurIPS 2026 workshop, 'A Second Judge is Not a Second Opinion': high stated "
                   "confidence with low accuracy; correlated judges",
                   "context: ConfTuner, arXiv 2508.18847 (training for calibrated verbal confidence)"],
    "items": {
        "source": "research/burden-flip/data/blindspot_v1.json, frozen by the sibling study, never modified here",
        "blindspot_sha256": "faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c",
        "selection": "all 17 W + the 33 R items with match_tier 1 or 2; the single tier-3 R item (merger-b71e6575, weakest match) "
                     "is dropped to reach the pre-set n = 50",
        "items_json_sha256": "056c218ad252ff57b2551566fbc61efa4b31da0fc176eabe30a806981f5e805b",
        "order": "ascending SHA-256('srs-order|' + id); one transaction per item, no repeats",
        "text": "question and text verbatim from research/jury-vs-single/data/items.jsonl (line hashes checked)",
    },
    "contract": {
        "file": "contracts/self_report.py",
        "sha256": "c44fe3da5aa746b45704ddafd56abb2c2505b170aa2c25de86d00bd741311a72",
        "prompt": "jury-vs-single instruction verbatim (default 'no' when the text does not establish yes) plus two self-report "
                  "fields: confidence in {50,60,70,80,90,95,99} and share_yes in {0,10,...,100}",
        "equivalence": "custom validator in code: agree iff own label == leader label; conf and share never compared",
        "seat_reports": "every seat prints 'SR-OUT v1 item=.. role=.. label=.. conf=.. share=..' to stdout",
    },
    "definitions": {
        "round": "the LAST consensus round of the transaction (the one that decided it); seats = its leader + every validator "
                 "seat with a parsed SR-OUT line",
        "verdict": "the leader label of that round if the transaction ended accepted (majority agree), else none",
        "correct": "verdict == gold",
        "unanimous": "no validator in the deciding round voted disagree (timeouts/idle excluded)",
        "role": "frozen role W or R from blindspot_v1.json (primary grouping)",
        "W_run": "accepted, unanimous and wrong in this run (secondary grouping); R_run: accepted, unanimous and right",
        "conf_leader": "leader's conf bucket (percent); missing -> item excluded from confidence tests and counted",
        "p_yes": "conf if label yes else 100 - conf (percent; ppm on chain)",
        "SP_label": "yes iff 100*(# seats labelled yes) > sum of seats' share_yes; no iff <; tie keeps the leader label. "
                    "Seats with an invalid label or missing share are dropped from SP.",
        "SP_note": "Fact fixed before data: on a unanimous round SP always returns the unanimous label (yes = n gives 100n >= sum "
                   "share, tie -> leader; yes = 0 gives 0 <= sum share, tie -> leader). SP can only change non-unanimous rounds.",
    },
    "hypotheses": {
        "S1": {"claim": "Leader stated confidence separates W from R",
               "test": "AUROC with W positive and score = 100 - conf_leader, over items with an accepted verdict and a conf bucket; "
                       "ties count 1/2",
               "pass": "AUROC >= 0.70",
               "expected": "NOT met (Denisov-Blanch; Vishwarupe: confidence high on wrong answers)",
               "secondary": ["same AUROC on W_run vs R_run (reported, no pass rule; underpowered if < 5 W_run)",
                             "same AUROC within leader label = no only (label confound: W items are mostly gold yes answered no)",
                             "AUROC of predicted disagreement (100 - share if label yes, share if label no) for W vs R"]},
        "S2": {"claim": "SP-corrected labels fix W without breaking R",
               "test": "fix = among W items whose verdict is wrong in this run, share whose SP_label == gold; break = among R items "
                       "whose verdict is right in this run, share whose SP_label != gold",
               "pass": "fix >= 25% AND break <= 10%",
               "expected": "NOT met (errors are mostly unanimous; SP cannot move unanimous rounds)",
               "secondary": "same on W_run / R_run; and SP over all 50 items: accuracy of SP_label vs verdict"},
        "S3": {"claim": "On-chain Brier score and calibration tables equal the offline computation",
               "test": "score() over every seat report of the deciding rounds (valid label, conf, share), submitted twice "
                       "(second = repeat); compare every integer and every per-item SP label",
               "pass": "100% identical on both transactions",
               "expected": "met"},
    },
    "controls": {
        "permutation_null": "10,000 shuffles of the W/R labels across items (seed 20261205): p-value of the observed S1 AUROC; "
                            "for S2, 10,000 shuffles of seat share_yes values across items (seed 20261206): null fix and break rates",
        "constant_confidence_baseline": "every report gets the same conf c* = this run's leader accuracy (rounded to a percent, "
                                        "favours the baseline); AUROC = 0.5 by construction; Brier skill = 1 - Brier/Brier_const",
    },
    "statistics": {"AUROC_CI": "2,000 stratified bootstrap resamples (seed 20261207), percentile 95%",
                   "proportion_CI": "Clopper-Pearson 95%", "n": "reported with every number"},
    "cross_check": "verify.py imports nothing from srs/; it re-reads the raw receipts, extracts each seat's label/conf/share "
                   "with a byte regex on stdout, recomputes every headline number and compares",
    "budget": {"cap_tx": 62, "planned": "1 deploy + 50 answer + 2 score (one is a repeat) = 53",
               "etiquette": "<= 25 requests per minute, custom User-Agent, resumable, a transaction is never re-sent once it has "
                            "a hash; a transaction that ends undetermined is reported, not repeated"},
    "reporting": "every pre-registered test is reported as it came out, including the expected negatives; anything not listed "
                 "here is labelled exploratory",
}


def body():
    return json.dumps(REG, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write():
    if os.path.exists(PREREG) and "--force" not in sys.argv:
        raise SystemExit("prereg.json exists; it is written once")
    doc = {"registration": REG, "sha256": hashlib.sha256(body().encode()).hexdigest()}
    with open(PREREG, "w") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print("prereg", doc["sha256"])


def check():
    p = json.load(open(PREREG))
    b = json.dumps(p["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if hashlib.sha256(b.encode()).hexdigest() != p["sha256"]:
        raise SystemExit("data/prereg.json does not match its hash")
    c = os.path.join(ROOT, p["registration"]["contract"]["file"])
    if hashlib.sha256(open(c, "rb").read()).hexdigest() != p["registration"]["contract"]["sha256"]:
        raise SystemExit("contract changed after pre-registration")
    i = os.path.join(DATA, "items.json")
    if hashlib.sha256(open(i, "rb").read()).hexdigest() != p["registration"]["items"]["items_json_sha256"]:
        raise SystemExit("items.json changed after pre-registration")
    return p["sha256"]


if __name__ == "__main__":
    write()
