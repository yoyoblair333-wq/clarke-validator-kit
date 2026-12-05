#!/usr/bin/env python3
"""Build the side-by-side source table (data/conflicts.json) under the frozen conflict rule.

Each row is one quantity. Each cell names its evidence: a source id from data/sources.json, a
bytecode getter from data/clarke_constants.json ("bytecode:NAME"), or a model fact from
data/results.json ("facts:KEY"). verify.py checks that every cited value occurs in its quote
or equals the cited constant. Status is one of consistent / conflict / gap / wording.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")

ROWS = [
    dict(topic="Genesis supply / issuance base", status="gap",
         guide=[("G1", "4.2B")], whitepaper=[("W1", "specified in")], docs=[], contract=[("bytecode:INFLATION_BASE", "4200000000000000000000000000")],
         note="Only the guide states a supply. The whitepaper defers supply to the forthcoming paper; the docs give no figure. "
              "The contract's 4.2B is the base issuance is multiplied by, not a supply cap."),
    dict(topic="Issuance at launch", status="conflict",
         guide=[("G4", "9% a year at launch"), ("G2", "9%")], whitepaper=[], docs=[("D15", "configured bootstrap rate")],
         contract=[("bytecode:INFLATION_INITIAL", "90000000000000000"), ("facts:rate_at_epoch1", None), ("facts:year1_issuance_pct_genesis_E365", None)],
         note="The guide says 9% a year at launch (as a ceiling). In the bytecode 9% is the logistic's upper asymptote: "
              "the annual rate at the first epoch is 8.934%, and 365 one-day epochs mint 8.63% of 4.2B in year one (8.51% for 360 epochs)."),
    dict(topic="Issuance floor", status="wording",
         guide=[("G2", "4%"), ("G4", "4%")], whitepaper=[], docs=[("D15", "configured floor")],
         contract=[("bytecode:INFLATION_FINAL", "40000000000000000"), ("facts:annualised_floor_E365", None)],
         note="Both say 4%. In the contract it is a 4% annual rate on the fixed 4.2B base, converted per epoch as (1.04)^(1/360) - 1: 167.0M GEN per 365 one-day epochs (3.98% of 4.2B). "
              "As a share of supply it is lower: 2.67% of supply in year 10 of the baseline."),
    dict(topic="Curve shape between 9% and 4%", status="gap",
         guide=[("G3", "on a fixed curve")], whitepaper=[("W5", "inflation schedule")], docs=[("D15", "declines toward")],
         contract=[("bytecode:INFLATION_MID", "1440000000000000000000"), ("bytecode:INFLATION_STEEPNESS", "-3000000000000000")],
         note="No text source gives the shape. The bytecode is a logistic in epochs, midpoint 1,440 epochs, steepness 0.003/epoch; "
              "the rate is within 0.1 point of the floor from epoch 2,737."),
    dict(topic="Epochs per year", status="gap",
         guide=[], whitepaper=[], docs=[("D25", "at least 1 day")], contract=[("C4", "1 day"), ("facts:year1_issuance_pct_genesis_E360", None)],
         note="epochInflation converts the annual rate with ln(1+r)/360 (constant 2777777777777777 in the bytecode), "
              "while Clarke epochs last 1 day (365 a year), and the docs allow longer epochs. Calendar-year issuance therefore depends "
              "on epoch length, which no source ties to the rate."),
    dict(topic="Inflation split (stake / owners / developers / DAO)", status="wording",
         guide=[("G5", "fees alone")], whitepaper=[("W5", "staker/validator/developer/DAO")],
         docs=[("D11", "75%"), ("D12", "15%"), ("D13", "10%"), ("D14", "0%"), ("D29", "the DAO")],
         contract=[("bytecode:INFLATION_STAKER_BPS", "7500"), ("bytecode:INFLATION_VALIDATOR_BPS", "1500"),
                   ("bytecode:INFLATION_DEVELOPER_BPS", "1000"), ("bytecode:INFLATION_DEEPTHOUGHT_BPS", "0"), ("K1", "15/90")],
         note="The numbers agree: 75/15/10/0 in the docs and the bytecode, and 0% to the DAO matches the guide. The whitepaper lists a DAO split in "
              "the epoch-level distribution and the keeper page says the epoch's fees and inflation go to validators, developers and the DAO; "
              "both read as if the DAO receives inflation, which the numbers say it does not."),
    dict(topic="Fee split (stake / developer / DAO)", status="gap",
         guide=[("G5", "fees alone")], whitepaper=[], docs=[("D7", "85%"), ("D8", "10%"), ("D9", "5%"), ("D10", "10%/5%")],
         contract=[("abi:daoFeeBps", None), ("abi:developerFeeBps", None)],
         note="Only the docs give 85/10/5. The contract getters (daoFeeBps, developerFeeBps) read storage, so their values are not in any public source "
              "this study used. The docs say storage, receipt and message buckets sit outside the split."),
    dict(topic="Same rate for every staked GEN", status="wording",
         guide=[("G8", "the same rate")], whitepaper=[], docs=[("D12", "15%"), ("D4", "0.6")], contract=[("bytecode:INFLATION_VALIDATOR_BPS", "1500")],
         note="True of the 75% stake-pool share. Validator owners also receive the 15% operations allocation, so per GEN they earn more "
              "(baseline year 1: 19.1% owner vs 11.1% delegator, nominal)."),
    dict(topic="Validator and delegator minimums", status="consistent",
         guide=[("G7", "42,000"), ("G7", "42 GEN"), ("G8", "42 GEN")], whitepaper=[("W3", "42,000"), ("W9", "42,000"), ("W10", "42 GEN")],
         docs=[("D1", "42,000"), ("D2", "42 GEN")],
         contract=[("bytecode:DEFAULT_VALIDATOR_MIN_STAKE", "42000000000000000000000"), ("bytecode:DEFAULT_DELEGATOR_MIN_STAKE", "42000000000000000000"),
                   ("C1", "42,000"), ("C2", "42 GEN")],
         note="All four families agree. The live minimums (validatorMinStake, delegatorMinStake) read storage."),
    dict(topic="Unbonding", status="consistent",
         guide=[("G7", "7-epoch")], whitepaper=[("W11", "7 epochs")], docs=[("D6", "7 epochs"), ("D24", "seven epochs")],
         contract=[("abi:VALIDATOR_UNBONDING_PERIOD", None)],
         note="Text sources agree; the contract getter reads storage. In calendar time, 7 epochs is at least 7 days after epoch 0."),
    dict(topic="Idleness slash", status="gap",
         guide=[("G6", "1%")], whitepaper=[("W4", "1%"), ("W6", "1%")], docs=[("D16", "1%"), ("D20", "80%")], contract=[("K3", "0.8%"), ("K3", "0.2%")],
         note="All say 1%. Only the docs add that 80% comes from self-stake and 20% from delegated stake (on chain: 0.8% of self-stake and 0.2% of "
              "delegated stake, stake-economics README:34)."),
    dict(topic="Deterministic-violation (fraud) slash", status="gap",
         guide=[("G6", "5%"), ("G7", "5%")], whitepaper=[("W2", "1% validator / 5%"), ("W7", "1% validator / 5% leader"), ("W8", "10%")],
         docs=[("D17", "5%"), ("D18", "1%"), ("D19", "10%")], contract=[("abi:slashPercentages", None), ("abi:maxSlashPercentagePerEpoch", None)],
         note="The guide gives the leader's 5% only. The whitepaper and docs add 1% for other responsible validators and a 10% per-epoch cap. "
              "Contract values read storage."),
    dict(topic="Validator capacity", status="wording",
         guide=[], whitepaper=[("W12", "1543")], docs=[("D3", "1,000")], contract=[("bytecode:MAX_SAFE_VALIDATORS", "1543")],
         note="The docs give 1,000 maximum active validators; the bytecode constant MAX_SAFE_VALIDATORS and the whitepaper's capacity example use 1,543. "
              "No source says whether these bound the same set."),
    dict(topic="Developer share of inflation", status="consistent",
         guide=[("G3", "burns can only lower it")], whitepaper=[], docs=[("D26", "10%"), ("D27", "1×"), ("D28", "burned"), ("D30", "unclaimed inflation")],
         contract=[("bytecode:INFLATION_DEVELOPER_BPS", "1000")],
         note="Consistent. Implication: with no fees, a tenth of the curve is burned, so net issuance is 90% of the curve."),
    dict(topic="Slash caller incentive", status="consistent",
         guide=[], whitepaper=[], docs=[("D22", "1%")], contract=[("bytecode:SLASH_CALLER_INCENTIVE_BPS", "100")], note="Consistent."),
    dict(topic="Bradbury delivery check", status="consistent",
         guide=[], whitepaper=[], docs=[], contract=[("K2", "99.7M"), ("facts:bradbury_100_epochs_GEN", None)],
         note="The first 100 epochs of the bytecode curve sum to 99.73M GEN; stake-economics recorded 99.7M received up front for 100 inflation epochs."),
    dict(topic="Status of the tokenomics paper", status="gap",
         guide=[("G9", "COMING SOON"), ("G1", "4.2B")], whitepaper=[("W1", "specified in")], docs=[], contract=[],
         note="The guide lists 4.2B and 9% to 4% under 'What the paper specifies', but the published whitepaper contains neither; "
              "both point to a companion paper that is not yet out."),
]


def main():
    res = json.load(open(os.path.join(D, "results.json")))
    f = dict(res["facts"])
    f["bradbury_100_epochs_GEN"] = res["controls"]["NC6_bradbury_100_epochs"]["sum_GEN"]
    out = []
    for r in ROWS:
        r = dict(r)
        for fam in ("guide", "whitepaper", "docs", "contract"):
            cells = []
            for ref, val in r[fam]:
                if ref.startswith("facts:"):
                    val = f[ref[6:]]
                cells.append({"ref": ref, "value": val})
            r[fam] = cells
        out.append(r)
    counts = {}
    for r in out:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    json.dump({"rows": out, "counts": counts}, open(os.path.join(D, "conflicts.json"), "w"), indent=1, ensure_ascii=False)
    print(len(out), "topics", counts)


if __name__ == "__main__":
    main()
