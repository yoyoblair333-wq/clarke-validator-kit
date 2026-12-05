#!/usr/bin/env python3
"""Exploratory (not pre-registered): compare a BUSL-style licence file with the SPDX BUSL-1.1
reference text, paragraph by paragraph, stdlib only.

A paragraph is a run of non-blank lines. Text is normalised (curly quotes to straight,
whitespace collapsed) before comparison. For each reference paragraph it records whether it
appears verbatim in the candidate, and the best difflib ratio against any candidate paragraph.

Usage: python3 -I busl_compare.py <reference.txt> <candidate> [<candidate> ...] > out.json
"""
import difflib
import json
import re
import sys


def paras(text):
    t = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("©", "(c)")
    out = []
    for block in re.split(r"\n\s*\n", t):
        b = " ".join(block.split())
        if b:
            out.append(b)
    return out


ref = paras(open(sys.argv[1], encoding="utf-8").read())
res = {"reference": sys.argv[1], "reference_paragraphs": len(ref), "candidates": []}
for cand in sys.argv[2:]:
    cp = paras(open(cand, encoding="utf-8").read())
    joined = " ".join(cp)
    rows = []
    for p in ref:
        best = max((difflib.SequenceMatcher(None, p, c).ratio() for c in cp), default=0.0)
        rows.append({"ref_paragraph": p[:90], "verbatim": p in joined, "best_ratio": round(best, 3)})
    has_aug = any(p.startswith("Additional Use Grant:") for p in cp) or "Additional Use Grant:" in joined
    res["candidates"].append({
        "file": cand, "paragraphs": len(cp),
        "ref_paragraphs_verbatim": sum(r["verbatim"] for r in rows),
        "ref_paragraphs_ratio_ge_0_9": sum(r["best_ratio"] >= 0.9 for r in rows),
        "has_additional_use_grant_parameter": has_aug,
        "whole_text_ratio": round(difflib.SequenceMatcher(None, " ".join(ref), joined).ratio(), 3),
        "rows": rows})
json.dump(res, sys.stdout, indent=1)
