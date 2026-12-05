#!/usr/bin/env python3
"""Docs check for H1: does genlayer-docs a171ba9 state each claim's behaviour?

    python3 tests/docs_check.py /path/to/genlayer-docs     # a checkout of a171ba9

For every claim the frozen docs_terms (prereg.json) are searched in pages/ and the hit count is
recorded. The decision for each claim is written below by hand after reading the hits, with the
docs line that states the behaviour when there is one. The rule is conservative: a docs line that
states part of the claim's surprise counts as "stated", so the claim does not count for H1.
`same_as_solidity` marks claims whose GenVM behaviour matches Solidity; they never count for H1.
Writes data/docs_check.json, including the text of every cited line so verify.py can re-check it.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IC = "pages/developers/intelligent-contracts/"

# claim -> (stated, same_as_solidity, [(file, line)], note)
DECISIONS = {
    "C01": (True, False, [(IC + "features/storage.mdx", 104)], "says to use sized integers instead of int; nothing about getters"),
    "C02": (True, False, [(IC + "examples/user-storage.mdx", 74)], "an example notes the KeyError; types/address.mdx:121 says the opposite in a comment"),
    "C03": (True, False, [(IC + "types/collections.mdx", 107)], "TreeMap is called an ordered map; nothing on del of a missing key"),
    "C04": (False, False, [], "no nested TreeMap write and no get_or_insert_default in the docs"),
    "C05": (False, False, [], "pop() is used once (types/collections.mdx:54); negative indexes and pop's return are not described"),
    "C06": (True, False, [(IC + "storage.mdx", 198)], "copy_to_memory implies stored objects are references; append-copies is not stated"),
    "C07": (False, False, [], "no page says a tuple return arrives as a list"),
    "C08": (False, False, [], "no page covers constants or attributes that are not declared fields"),
    "C09": (True, False, [(IC + "first-contract.mdx", 34)], "__init__ must be private (not decorated)"),
    "C10": (False, False, [], "no page mentions gl.Event or contract events"),
    "C11": (False, False, [], "types/address.mdx advises storing Address, but never says Address == str is False"),
    "C12": (True, False, [(IC + "features/messages.mdx", 51), (IC + "features/messages.mdx", 52)], "sender and origin through internal messages"),
    "C13": (False, False, [], "no page covers custom decorators or functools.wraps"),
    "C14": (True, False, [(IC + "features/error-handling.mdx", 21)], "unhandled exceptions become exit(1)"),
    "C15": (False, True, [], "same as Solidity's revert; only the Direct Mode difference is new"),
    "C16": (False, False, [], "error-handling.mdx covers catching UserError from sub-VMs, not writes kept by a local except"),
    "C17": (False, False, [], "views are called read-only (first-contract.mdx:34); a write inside one is not described"),
    "C18": (True, False, [(IC + "first-contract.mdx", 34)], "public methods must be decorated"),
    "C19": (True, False, [(IC + "features/value-transfers.mdx", 37)], "value is only available in payable methods"),
    "C20": (True, False, [(IC + "features/value-transfers.mdx", 55)], "value is deducted from the sender immediately"),
    "C21": (True, False, [(IC + "types/primitive.mdx", 11)], "range checks only when assigning to storage"),
    "C22": (False, False, [], "no page mentions floor division, modulo sign or float returns"),
    "C23": (False, False, [], "Keccak256 appears only in node API pages; developer pages use hashlib.sha3_256 for slot ids"),
    "C24": (True, False, [(IC + "features/transaction-context.mdx", 118)], "no block number, no block hash"),
    "C25": (True, False, [(IC + "features/random.mdx", 7)], "says to seed randomness; does not say random repeats, counted as stated to stay conservative"),
    "C26": (True, True, [(IC + "features/interacting-with-intelligent-contracts.mdx", 67)], "view() is synchronous"),
    "C27": (True, False, [(IC + "features/interacting-with-intelligent-contracts.mdx", 68)], "emit() is asynchronous"),
    "C28": (True, False, [(IC + "features/upgradability.mdx", 72)], "native upgrades keep storage"),
    "C29": (True, False, [(IC + "features/web-access.mdx", 7)], "web access page"),
    "C30": (True, False, [(IC + "features/calling-llms.mdx", 8)], "calling LLMs page"),
}


def main():
    docs = sys.argv[1]
    head = subprocess.run(["git", "-C", docs, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    prereg = json.load(open(os.path.join(ROOT, "prereg.json")))
    out = {"docs_commit": head, "claims": {},
           "rule": "stated = a docs line states all or part of the claim's surprise (conservative); "
                   "a claim counts for H1 only if confirmed, not stated and not same_as_solidity"}
    for cl in prereg["claims"]:
        stated, same, cites, note = DECISIONS[cl["id"]]
        hits = {}
        for t in cl["docs_terms"]:
            r = subprocess.run(["grep", "-rnF", "--", t, "pages"], cwd=docs, capture_output=True, text=True)
            hits[t] = len([ln for ln in r.stdout.splitlines() if ln])
        lines = []
        for f, n in cites:
            text = open(os.path.join(docs, f), encoding="utf-8").read().splitlines()[n - 1]
            lines.append({"file": f, "line": n, "text": text})
        out["claims"][cl["id"]] = {"stated": stated, "same_as_solidity": same, "evidence": lines,
                                   "note": note, "term_hits": hits}
    with open(os.path.join(ROOT, "data", "docs_check.json"), "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    print(sum(not v["stated"] and not v["same_as_solidity"] for v in out["claims"].values()), "claims not stated in the docs")


if __name__ == "__main__":
    main()
