#!/usr/bin/env python3
"""Collect every published GEN tokenomics number into data/sources.json.

Usage: python3 scripts/collect_sources.py /tmp/tok52

The root holds shallow clones of genlayerlabs/research, genlayerlabs/genlayer-docs and
genlayerlabs/genlayer-networks at the commits pinned below. The whitepaper text is the
`pdftotext -layout` output of research/papers/genlayer-whitepaper-v2.pdf; that text is already
committed in this repository at research/claims-ledger/papers/genlayer-whitepaper-v2.txt
(same sha256), so whitepaper lines are cited against it, with the PDF page.

Extraction rule (frozen in PREREGISTRATION.md): an entry is a verbatim quote plus its location.
Each quote must occur on exactly one line of the pinned file (first occurrence if a page repeats
it, which is recorded). Each stated value must appear inside the quote as written. No value is
inferred or rounded.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "data", "sources.json")
KIT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
ACCESSED = "2026-12-05"

PINS = {
    "research": "9ffae92cf4d102a8527a074eafbbd830af2ea721",
    "genlayer-docs": "a171ba9e26f3210f72cc38c4e4e29db06c4fd519",
    "genlayer-networks": "f1f0c92ab7503eb127c1b55d8e300359a08a9242",
}
GUIDE = ("research", "index.html")
WP_TXT = "research/claims-ledger/papers/genlayer-whitepaper-v2.txt"  # inside this kit
EM = ("genlayer-docs", "pages/understand-genlayer-protocol/core-concepts/economic-model.mdx")
SL = ("genlayer-docs", "pages/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing.mdx")
SK = ("genlayer-docs", "pages/understand-genlayer-protocol/core-concepts/optimistic-democracy/staking.mdx")
US = ("genlayer-docs", "pages/understand-genlayer-protocol/core-concepts/optimistic-democracy/unstaking.mdx")
SG = ("genlayer-docs", "pages/developers/staking-guide.mdx")
NFT = ("genlayer-docs", "pages/developers/decentralized-applications/developer-nft-rewards.mdx")
KR = ("genlayer-docs", "pages/validators/network-keeper-roles.mdx")
CR = ("genlayer-networks", "clarke/README.md")
SE = ("kit", "research/stake-economics/README.md")

# (id, source family, topic, file, verbatim quote, values as written in the quote)
SOURCES = [
    ("G1", "guide", "genesis supply", GUIDE, "a fixed 4.2B GEN genesis supply", ["4.2B"]),
    ("G2", "guide", "issuance schedule", GUIDE, "issuance declining from 9% toward 4% (a ceiling, not a promise)", ["9%", "4%"]),
    ("G3", "guide", "issuance schedule", GUIDE, "issuance declining from 9% toward 4% on a fixed curve (a ceiling; burns can only lower it)", ["9%", "4%"]),
    ("G4", "guide", "issuance schedule", GUIDE, "New GEN created by the protocol on a fixed declining schedule to help pay validators: 9% a year at launch, falling toward 4%. The schedule is a ceiling, not a promise.", ["9% a year at launch", "4%"]),
    ("G5", "guide", "DAO funding", GUIDE, "The DAO is funded from fees alone, so its income tracks real usage.", ["fees alone"]),
    ("G6", "guide", "slashing", GUIDE, "Idleness slashes 1%, provable fraud slashes the leader 5%, and a failed appeal forfeits its bond.", ["1%", "5%"]),
    ("G7", "guide", "minimums, unbonding, fraud slash", GUIDE, "From the paper&rsquo;s pinned tables: 42,000 GEN validator minimum, 42 GEN delegation minimum, 7-epoch unbonding, up to 5% fraud slash.", ["42,000", "42 GEN", "7-epoch", "5%"]),
    ("G8", "guide", "delegation", GUIDE, "Delegate 42 GEN or more and rewards auto-compound. No commissions to shop for: the protocol fixes the split, and every GEN in a validator&rsquo;s position earns the same rate.", ["42 GEN", "the same rate"]),
    ("G9", "guide", "tokenomics paper status", GUIDE, "GEN TOKENOMICS &middot; PAPER COMING SOON", ["COMING SOON"]),
    ("W1", "whitepaper", "tokenomics paper status", WP_TXT, "Token supply, distribution, and epoch-level economics are specified in", ["specified in"]),
    ("W2", "whitepaper", "slashing", WP_TXT, "minority dishonest. Stake slashing is reserved for idleness (1%) and deterministic violations (1% validator / 5%", ["1%", "1% validator / 5%"]),
    ("W3", "whitepaper", "minimums, unbonding", WP_TXT, "Delegated proof-of-stake: 42,000 GEN validator minimum, 42 GEN delegation minimum, 7-", ["42,000", "42 GEN", "7-"]),
    ("W4", "whitepaper", "slashing", WP_TXT, "epoch unbonding, stake-weighted VRF selection. Idleness is slashed (1%) and repeat offenders", ["1%"]),
    ("W5", "whitepaper", "inflation split", WP_TXT, "inflation schedule and the staker/validator/developer/DAO splits", ["staker/validator/developer/DAO"]),
    ("W6", "whitepaper", "slashing", WP_TXT, "Slashing: idleness            1% of stake", ["1%"]),
    ("W7", "whitepaper", "slashing", WP_TXT, "Slashing: det. violation      1% validator / 5% leader", ["1% validator / 5% leader"]),
    ("W8", "whitepaper", "slashing", WP_TXT, "Slashing cap per epoch        10%", ["10%"]),
    ("W9", "whitepaper", "minimums, unbonding", WP_TXT, "Validator minimum stake       42,000 GEN", ["42,000"]),
    ("W10", "whitepaper", "minimums, unbonding", WP_TXT, "Delegation minimum            42 GEN", ["42 GEN"]),
    ("W11", "whitepaper", "minimums, unbonding", WP_TXT, "Unbonding period              7 epochs", ["7 epochs"]),
    ("W12", "whitepaper", "validator capacity", WP_TXT, "Capacity example              N = 1543 gives a 1535-member successor after", ["1543"]),
    ("D1", "docs", "minimums, unbonding", EM, "| Minimum validator self-stake | 42,000 GEN |", ["42,000"]),
    ("D2", "docs", "minimums, unbonding", EM, "| Minimum delegation | 42 GEN |", ["42 GEN"]),
    ("D3", "docs", "validator capacity", EM, "| Maximum active validators | 1,000 |", ["1,000"]),
    ("D4", "docs", "selection weight", EM, "| Self-stake weight (`alpha`) | 0.6 |", ["0.6"]),
    ("D5", "docs", "selection weight", EM, "| Weight exponent (`beta`) | 0.5 |", ["0.5"]),
    ("D6", "docs", "minimums, unbonding", EM, "| Unbonding period | 7 epochs |", ["7 epochs"]),
    ("D7", "docs", "fee split", EM, "| Validator/staking distribution | 85% |", ["85%"]),
    ("D8", "docs", "fee split", EM, "| Intelligent Contract developer | 10% |", ["10%"]),
    ("D9", "docs", "fee split", EM, "| DeepThought DAO treasury | 5% |", ["5%"]),
    ("D10", "docs", "fee split", EM, "Storage, receipt, and message-fee buckets are not included in that 10%/5% split.", ["10%/5%"]),
    ("D11", "docs", "inflation split", EM, "| Stake pools, including self-stake and delegation | 75% |", ["75%"]),
    ("D12", "docs", "inflation split", EM, "| Validator owners for operations | 15% |", ["15%"]),
    ("D13", "docs", "inflation split", EM, "| Intelligent Contract developers | 10% |", ["10%"]),
    ("D14", "docs", "inflation split", EM, "| DeepThought DAO treasury | 0% |", ["0%"]),
    ("D15", "docs", "issuance schedule", EM, "Protocol inflation starts from a configured bootstrap rate and declines toward a configured floor.", ["configured bootstrap rate", "configured floor"]),
    ("D16", "docs", "slashing", SL, "- 1% of stake for validator idleness or failure to reveal;", ["1%"]),
    ("D17", "docs", "slashing", SL, "- 5% for a leader found responsible for a deterministic violation;", ["5%"]),
    ("D18", "docs", "slashing", SL, "- 1% for other minority validators found responsible in that tribunal; and", ["1%"]),
    ("D19", "docs", "slashing", SL, "- a 10% per-epoch cap on deterministic-violation slashes.", ["10%"]),
    ("D20", "docs", "slashing", SL, "Percentage-based slashes currently draw 80% of the penalty from validator self-stake and 20% from delegated stake.", ["80%", "20%"]),
    ("D21", "docs", "slashing", SL, "Current defaults use three strikes in an epoch and exclude the validator for the current and following epoch.", ["three strikes"]),
    ("D22", "docs", "slashing", SL, "The caller currently receives 1% of an applied slash as an execution incentive; the remainder enters the protocol's slashed-token accounting.", ["1%"]),
    ("D23", "docs", "selection weight", SK, "Current defaults are `alpha = 0.6` and `beta = 0.5`.", ["0.6", "0.5"]),
    ("D24", "docs", "minimums, unbonding", US, "the unbonding period is seven epochs measured from the exit request", ["seven epochs"]),
    ("D25", "docs", "epoch length", SG, "The epoch lasts at least its configured minimum duration (14 days by default; later epochs last at least 1 day)", ["14 days", "at least 1 day"]),
    ("D26", "docs", "developer inflation", NFT, "Each epoch, GenLayer sets aside **10% of that epoch's inflation** into a pool for developers.", ["10%"]),
    ("D27", "docs", "developer inflation", NFT, "Your inflation reward for an epoch is **capped at 1× the fees your contracts earned that epoch**.", ["1×"]),
    ("D28", "docs", "developer inflation", NFT, "the unclaimed portion of the pool is burned", ["burned"]),
    ("D29", "docs", "inflation split", KR, "it distributes the finalized epoch's fees and inflation to validators, developers, and the DAO", ["the DAO"]),
    ("D30", "docs", "burns", KR, "Removes accumulated burnable GEN (unclaimed inflation, the post-incentive slashed pool, and unclaimable developer-inflation surplus) from supply", ["unclaimed inflation"]),
    ("C1", "clarke-readme", "minimums, unbonding", CR, "| Validator minimum stake | 42,000 GEN |", ["42,000"]),
    ("C2", "clarke-readme", "minimums, unbonding", CR, "| Delegator minimum stake | 42 GEN |", ["42 GEN"]),
    ("C3", "clarke-readme", "selection weight", CR, "| Validator weight alpha / beta | 0.6 / 0.5 |", ["0.6 / 0.5"]),
    ("C4", "clarke-readme", "epoch length", CR, "| Epochs after 0 | 1 day |", ["1 day"]),
    ("C5", "clarke-readme", "epoch length", CR, "| Epoch 0 | started 2026-11-26 13:05:24 UTC; cannot end before 2026-12-10 13:05:24 UTC (14 days) |", ["14 days"]),
    ("C6", "clarke-readme", "issuance delivery", CR, "| Inflation | Sepolia GEN (`0x424242424b68330CcFb022881d25a6acC29852ea`) over the real bridge, escrow above; epochs 0 to 14 delivered |", ["epochs 0 to 14"]),
    ("K1", "kit", "inflation split", SE, "Flat part = 16.5–16.9% of the validator pool (15/90 = 16.7%)", ["16.5–16.9%", "15/90"]),
    ("K3", "kit", "slashing", SE, "Validator pays 0.8% of self-stake, delegators 0.2% of delegated stake, to the cent", ["0.8%", "0.2%"]),
    ("K2", "kit", "issuance delivery", SE, "The staking contract received 99.7M GEN up front for 100 \"inflation epochs\".", ["99.7M", "100"]),
]

URL = {
    "research": "https://github.com/genlayerlabs/research/blob/%s/%s#L%d",
    "genlayer-docs": "https://github.com/genlayerlabs/genlayer-docs/blob/%s/%s#L%d",
    "genlayer-networks": "https://github.com/genlayerlabs/genlayer-networks/blob/%s/%s#L%d",
}


def main(root):
    out, files = [], {}
    for sid, fam, topic, loc, quote, values in SOURCES:
        if loc == WP_TXT:
            repo, rel, path = "kit", WP_TXT, os.path.join(KIT, WP_TXT)
        elif loc[0] == "kit":
            repo, rel, path = "kit", loc[1], os.path.join(KIT, loc[1])
        else:
            repo, rel = loc
            path = os.path.join(root, repo, rel)
        raw = open(path, "rb").read()
        files[repo + ":" + rel] = hashlib.sha256(raw).hexdigest()
        text = raw.decode("utf-8")
        lines = text.split("\n")
        hits = [i + 1 for i, l in enumerate(lines) if quote in l]
        assert hits, (sid, quote)
        ln = hits[0]
        for v in values:
            assert v in quote, (sid, v)
        rec = {"id": sid, "family": fam, "topic": topic, "file": repo + ":" + rel, "line": ln,
               "occurrences": len(hits), "quote": quote, "values": values, "accessed": ACCESSED}
        if loc == WP_TXT:
            rec["page"] = "\n".join(lines[:ln - 1]).count("\f") + 1
            rec["url"] = "https://github.com/genlayerlabs/research/blob/%s/papers/genlayer-whitepaper-v2.pdf (p. %d)" % (PINS["research"], rec["page"])
        elif repo == "kit":
            rec["url"] = "research/%s:%d (this repository)" % (rel.split("research/", 1)[1], ln)
        else:
            rec["url"] = URL[repo] % (PINS[repo], rel, ln)
            rec["commit"] = PINS[repo]
        if fam == "guide":
            rec["live_url"] = "https://genlayerlabs.github.io/research/#tokenomics"
        out.append(rec)
    json.dump({"accessed": ACCESSED, "pins": PINS, "file_sha256": files, "entries": out},
              open(OUT, "w"), indent=1, ensure_ascii=False)
    print(len(out), "entries from", len(files), "files")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tok52")
