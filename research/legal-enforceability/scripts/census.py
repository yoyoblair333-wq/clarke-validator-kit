#!/usr/bin/env python3
"""Enforceability census: how many of studionet's dispute-deciding Intelligent Contracts carry the
features a court or arbitral institution would look for (section 4 of the README).

Input (private, outside the repository; built by ../web-dependencies/scripts/build_corpus.py from the
determinism-replay crawl of studionet):
    $WEBDEPS_RAW/corpus.json.gz         {code_sha: source}   distinct contract sources
    $WEBDEPS_RAW/contracts_full.json    {address: {code, codes, deployer, ...}}

Output (aggregates only; no address, deployer or source text leaves this machine):
    data/census_summary.json            cohort sizes and feature counts
    data/census_features.csv            one row per feature: sources and deployers that have it

Every feature is a static text match on code with comments removed. That over- and under-counts; the
README reports a hand check of a random sample (data/census_handcheck.json) next to each number.

Usage: python scripts/census.py [--sample N]   (--sample prints N random matches per feature for review)
"""
import csv
import gzip
import io
import json
import os
import random
import re
import sys
import tokenize

RAW = os.environ.get("WEBDEPS_RAW", "/tmp/webdeps-raw")
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")

LLM = re.compile(r"\b(exec_prompt|prompt_comparative|prompt_non_comparative)\b")
DISPUTE = re.compile(r"dispute|arbitrat|adjudicat", re.I)
PUBLIC_WRITE = re.compile(r"@gl\.public\.write(?:\.payable)?(?:\([^)]*\))?\s*\n\s*def\s+(\w+)")

# Each feature: (id, label, checklist item, kind, pattern). kind "code" = anywhere in comment-free
# code; kind "method" = the name of a public write method.
FEATURES = [
    ("consent", "Fixes the agreed terms on chain (terms hash) or records acceptance", "C1", "code",
     r"\b\w*(consent|terms_hash|terms_version|terms_digest|accept_terms|agree_to_terms|accepted_terms|"
     r"submission_agreement|arbitration_agreement|agreement_hash|sign_agreement)\w*"),
    ("respond", "Has a method for a party to file evidence or a response", "C2", "method",
     r"respond|rebut|counter|defen[cs]e|answer_|submit_evidence|add_evidence|submit_response|reply"),
    ("reasons", "The verdict stores reasons, not just a label", "C3", "code",
     r"[\"'](reason|reasons|reasoning|rationale|explanation|justification|findings)[\"']"),
    ("evidence_hash", "Evidence is fixed by a hash or snapshot", "C4", "code",
     r"\b(evidence|snapshot|content|document|page|body|source)\w*_(hash|digest|sha256|sha)\b"),
    ("appeal", "The contract itself offers an appeal or review step", "C5", "method",
     r"appeal|reconsider|(challenge|contest|review|dispute)_(verdict|ruling|decision|resolution|outcome|judgment|judgement)"),
    ("human", "A human can decide, review or take over", "C6", "method",
     r"escalat|override|manual|human|arbiter|moderat|admin_resolve|force_resolve|veto"),
    ("deadline", "Has a deadline or time window", "C7", "code",
     r"\b\w*(deadline|response_window|response_period|notice_period|dispute_window|grace_period|"
     r"challenge_window|appeal_window)\w*"),
    ("forum", "Names a governing law, seat, court or opt-out", "C8", "code",
     r"\b\w*(governing_law|choice_of_law|applicable_law|arbitral_seat|seat_of_arbitration|forum_selection|"
     r"opt_out|optout)\w*"),
]


def strip_comments(src: str) -> str:
    """Source with # comments and bare-string statements (docstrings) removed; every other string,
    including prompts, is kept. Falls back to dropping # comments only when the source does not
    tokenize."""
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return re.sub(r"(?m)#.*$", "", src)
    skip = (tokenize.NL, tokenize.COMMENT)
    out = []
    for i, tok in enumerate(toks):
        if tok.type == tokenize.COMMENT:
            continue
        if tok.type == tokenize.STRING:
            j = i - 1
            while j >= 0 and toks[j].type in skip:
                j -= 1
            k = i + 1
            while k < len(toks) and toks[k].type in skip:
                k += 1
            starts = j < 0 or toks[j].type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
            ends = k >= len(toks) or toks[k].type in (tokenize.NEWLINE, tokenize.ENDMARKER)
            if starts and ends:
                out.append(tok._replace(string='""'))
                continue
        out.append(tok)
    try:
        return tokenize.untokenize(out)
    except ValueError:
        return re.sub(r"(?m)#.*$", "", src)


def features_of(code: str) -> dict:
    methods = PUBLIC_WRITE.findall(code)
    hit = {}
    for fid, _label, _item, kind, pat in FEATURES:
        rx = re.compile(pat, re.I)
        if kind == "method":
            m = [n for n in methods if rx.search(n)]
            hit[fid] = m[0] if m else None
        else:
            m = rx.search(code)
            hit[fid] = m.group(0) if m else None
    return hit


def in_cohort(code: str) -> bool:
    return bool(LLM.search(code)) and bool(DISPUTE.search(code))


def main(argv):
    sample = int(argv[argv.index("--sample") + 1]) if "--sample" in argv else 0
    corpus = json.load(gzip.open(os.path.join(RAW, "corpus.json.gz")))
    contracts = json.load(open(os.path.join(RAW, "contracts_full.json")))
    deployers_of = {}
    for rec in contracts.values():
        for c in rec.get("codes") or [rec.get("code")]:
            deployers_of.setdefault(c, set()).add(rec.get("deployer"))

    clean = {k: strip_comments(s) for k, s in corpus.items()}
    llm = [k for k, s in clean.items() if LLM.search(s)]
    cohort = [k for k in llm if DISPUTE.search(clean[k])]
    feats = {k: features_of(clean[k]) for k in cohort}
    deployed = [k for k in cohort if k in deployers_of]
    cohort_deployers = set().union(*(deployers_of[k] for k in deployed)) if deployed else set()

    rows = []
    for fid, label, item, _kind, _pat in FEATURES:
        have = [k for k in cohort if feats[k][fid]]
        dep = set().union(*(deployers_of.get(k, set()) for k in have)) if have else set()
        rows.append({"feature": fid, "checklist_item": item, "label": label, "sources": len(have),
                     "share_of_cohort": round(len(have) / len(cohort), 4) if cohort else 0,
                     "deployers": len(dep)})
    score = {k: sum(1 for f in feats[k].values() if f) for k in cohort}
    dist = {str(n): sum(1 for v in score.values() if v == n) for n in range(len(FEATURES) + 1)}
    core = ("consent", "respond", "reasons", "evidence_hash")
    all_core = [k for k in cohort if all(feats[k][f] for f in core)]
    summary = {
        "corpus_sources": len(corpus),
        "llm_sources": len(llm),
        "cohort_sources": len(cohort),
        "cohort_sources_deployed": len(deployed),
        "cohort_deployers": len(cohort_deployers),
        "features_per_source_distribution": dist,
        "median_features": sorted(score.values())[len(score) // 2] if score else 0,
        "all_four_core_features": len(all_core),
        "all_four_core_features_deployers": len(set().union(*(deployers_of.get(k, set()) for k in all_core)))
        if all_core else 0,
        "all_eight_features": sum(1 for v in score.values() if v == len(FEATURES)),
        "definition": "cohort = distinct studionet contract sources whose comment-free code calls an LLM "
                      "(exec_prompt / prompt_comparative / prompt_non_comparative) and mentions dispute, "
                      "arbitration or adjudication",
    }
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "census_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    with open(os.path.join(DATA, "census_features.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(summary, indent=2))
    for r in rows:
        print(f"{r['feature']:14s} {r['sources']:5d} {100*r['share_of_cohort']:5.1f}%  deployers {r['deployers']}")
    if sample:
        rnd = random.Random(20261204)
        for fid, *_ in FEATURES:
            have = [k for k in cohort if feats[k][fid]]
            print(f"\n== {fid}: sample matches")
            for k in rnd.sample(have, min(sample, len(have))):
                print(f"  {k}  {feats[k][fid]!r}")


if __name__ == "__main__":
    main(sys.argv)
