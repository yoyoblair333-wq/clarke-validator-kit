#!/usr/bin/env python3
"""Write MANIFEST.json: SHA-256 of every file in tools/glv-llmcost (except caches and the
manifest itself), plus the external inputs the demo and the price table depend on.
tests/test_manifest.py recomputes every hash."""
import hashlib
import json
import os

TOOL = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {"__pycache__", ".pytest_cache"}


def files():
    for root, dirs, names in os.walk(TOOL):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(root, n), TOOL)
            if rel != "MANIFEST.json" and not n.endswith(".pyc"):
                yield rel


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def build():
    prices = json.load(open(os.path.join(TOOL, "data", "prices.json")))
    return {
        "note": "SHA-256 of every file in this folder; recomputed by tests/test_manifest.py. Price excerpts were read "
                "with WebFetch on the fetch date below; their hashes are of the saved excerpt, not of the provider page.",
        "price_table": {"version": prices["version"], "fetched_utc": prices["fetched_utc"]},
        "external_inputs": {
            "demo_receipts": "research/prediction-market-resolution/data/tx (66 files, hashes in data/demo_inputs.json)",
            "genvm_stats_schema": "genlayerlabs/genvm commit abb71bf891695b737e6a4f5211f4740a3b25543d, "
                                  "modules/install/config/genvm-llm-default.lua (Teardown, provider_stats)",
            "try_order": "tools/llm-chain/glv_llm_chain.py try_order() (imported, not copied)",
        },
        "files": {f: sha(os.path.join(TOOL, f)) for f in files()},
    }


if __name__ == "__main__":
    with open(os.path.join(TOOL, "MANIFEST.json"), "w") as fh:
        json.dump(build(), fh, indent=1)
        fh.write("\n")
    print("MANIFEST.json written")
