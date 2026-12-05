#!/usr/bin/env python3
"""Write citations.json: the exact text of every line the lab cites, read from the pinned sources.

    python3 tools/pin_citations.py --docs PATH --genvm PATH --studio PATH --gltest PATH

--docs, --genvm, --studio are git clones of genlayer-docs, genvm and genlayer-studio that contain
the pinned commits; --gltest is the installed `gltest` package folder of genlayer-test 0.29.2.
verify.py re-reads the same lines and compares.
"""
import argparse
import hashlib
import json
import os
import subprocess

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(HERE))

PINS = {
    "genlayer-docs": "a171ba9e26f3210f72cc38c4e4e29db06c4fd519",
    "genvm": "387e1a66e920cb2dfadcdce40ab2d28da02efd1e",
    "genlayer-studio": None,  # filled from the clone (41c7366)
}
D = "pages/developers/intelligent-contracts/"
G = "runners/genlayer-py-std/src/"

CITES = [
    # id, used by, repo, path, from, to
    ("docs-storage-list", "01", "genlayer-docs", D + "storage.mdx", 34, 35),
    ("docs-storage-list-example", "01", "genlayer-docs", D + "storage.mdx", 48, 49),
    ("docs-storage-generic", "02", "genlayer-docs", D + "storage.mdx", 39, 39),
    ("docs-storage-generic-example", "02", "genlayer-docs", D + "storage.mdx", 51, 52),
    ("docs-primitive-range", "03", "genlayer-docs", D + "types/primitive.mdx", 11, 11),
    ("docs-nondet-inside", "04", "genlayer-docs", D + "features/non-determinism.mdx", 25, 25),
    ("docs-web-access", "04", "genlayer-docs", D + "features/web-access.mdx", 7, 7),
    ("docs-strict-eq-when", "05", "genlayer-docs", D + "equivalence-principle.mdx", 16, 19),
    ("genvm-strict-eq-validator", "05", "genvm", G + "genlayer/gl/eq_principle.py", 33, 37),
    ("docs-json-format", "06", "genlayer-docs", D + "crafting-prompts.mdx", 36, 36),
    ("genvm-exec-prompt-format", "06", "genvm", G + "genlayer/gl/nondet/__init__.py", 101, 101),
    ("docs-decorators", "07,08", "genlayer-docs", D + "first-contract.mdx", 34, 34),
    ("studio-readonly-discard", "07", "genlayer-studio", "backend/node/genvm/base.py", 636, 637),
    ("genvm-runner-public", "08", "genvm", G + "_genlayer_runner.py", 88, 89),
    ("docs-calldata-types", "09", "genlayer-docs", D + "examples/snippets.mdx", 201, 201),
    ("docs-payable", "10", "genlayer-docs", D + "features/value-transfers.mdx", 16, 16),
    ("docs-payable-example", "10", "genlayer-docs", D + "features/value-transfers.mdx", 25, 25),
    ("genvm-runner-payable", "10", "genvm", G + "_genlayer_runner.py", 92, 93),
    ("docs-write-estimate", "11", "genlayer-docs", "pages/developers/decentralized-applications/writing-data.mdx", 28, 28),
    ("kit-no-message-budget", "11", "kit", "docs/docs-contracts-deployed/README.md", 52, 53),
    ("docs-clock", "12", "genlayer-docs", D + "features/transaction-context.mdx", 57, 57),
    ("gltest-datetime-default", "12", "gltest", "direct/vm.py", 164, 164),
    ("gltest-warp", "12", "gltest", "direct/vm.py", 240, 242),
    ("kit-warp-only-datetime", "12", "kit", "research/direct-mode-fidelity/README.md", 58, 58),
    ("gltest-sandbox-noop", "A1", "gltest", "direct/wasi_mock.py", 165, 171),
    ("genvm-one-contract", "A2", "genvm", G + "genlayer/gl/genvm_contracts.py", 460, 464),
]


def git_show(repo, commit, path):
    return subprocess.run(["git", "-C", repo, "show", f"{commit}:{path}"], check=True,
                          capture_output=True, text=True).stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", required=True)
    ap.add_argument("--genvm", required=True)
    ap.add_argument("--studio", required=True)
    ap.add_argument("--gltest", required=True)
    a = ap.parse_args()
    studio = subprocess.run(["git", "-C", a.studio, "rev-parse", "41c7366"], check=True,
                            capture_output=True, text=True).stdout.strip()
    pins = dict(PINS, **{"genlayer-studio": studio, "kit": "this repository", "gltest": "genlayer-test 0.29.2"})
    repos = {"genlayer-docs": a.docs, "genvm": a.genvm, "genlayer-studio": a.studio}
    out = []
    for cid, used, repo, path, lo, hi in CITES:
        if repo in repos:
            text = git_show(repos[repo], pins[repo], path)
        elif repo == "kit":
            text = open(os.path.join(KIT, path)).read()
        else:
            text = open(os.path.join(a.gltest, path)).read()
        lines = text.split("\n")[lo - 1:hi]
        joined = "\n".join(lines)
        rec = {"id": cid, "used_by": used, "repo": repo, "commit": pins[repo], "path": path,
               "from": lo, "to": hi, "text": joined,
               "sha256": hashlib.sha256(joined.encode()).hexdigest()}
        if repo == "gltest":
            rec["file_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        out.append(rec)
    msgs = git_show(a.docs, pins["genlayer-docs"], D + "features/messages.mdx")
    absent = {"id": "docs-messages-no-fee", "used_by": "11", "repo": "genlayer-docs",
              "commit": pins["genlayer-docs"], "path": D + "features/messages.mdx",
              "lines": msgs.count("\n"),
              "matches_fee_or_budget": sum(1 for ln in msgs.split("\n") if "fee" in ln.lower() or "budget" in ln.lower())}
    with open(os.path.join(HERE, "citations.json"), "w") as f:
        json.dump({"citations": out, "absent": [absent]}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(len(out), "citations;", absent)


if __name__ == "__main__":
    main()
