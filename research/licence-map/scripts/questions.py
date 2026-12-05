#!/usr/bin/env python3
"""Write data/questions.json: the questions for GenLayer Labs, each with its sources.
The quoted text of every cited line is read from the pinned clone, so it is verbatim.

Usage: python3 -I questions.py <clones_dir> <out.json>
"""
import json
import sys

C = {"genvm": "abb71bf", "genlayer-project-boilerplate": "e685f1f", "genlayer-testing-suite": "aa8f27f",
     "genlayer-cli": "3396474", "genlayer-consensus-governance": "7267ca9", "research": "9ffae92"}

Q = [
 ("Q1", "The GenVM licence sets the Change Date as \"four years from the date the Licensed Work is published\" and says the licence applies separately to each version. For a given GenVM release (for example the runner version v0.6.0-rc16 that gltest falls back to), which date does Labs regard as that version's publication date?",
  [("genvm", "LICENSE", [15, 49, 50, 51]), ("genlayer-testing-suite", "gltest/direct/sdk_loader.py", [29])]),
 ("Q2", "The GenVM licence names a Change Date and a Change License and says the work \"will eventually be made available under an Open Source License, as stated in this License\", but no sentence in the file states what happens on the Change Date (the SPDX BUSL-1.1 paragraph beginning \"Effective on the Change Date\" is not present; see data/busl_compare.json). How does Labs intend the Change Date to operate?",
  [("genvm", "LICENSE", [15, 16, 33, 34, 35])]),
 ("Q3", "runners/genlayer-py-std/ (the `genlayer` module that Python contracts import) carries its own LICENSE whose parameters differ from the root GenVM LICENSE: Licensor YeagerAI Corp. instead of GenLayer Labs Corp., and Change Date \"the earlier of: 2028-11-25 or ... the date in the 'change-date' record on genlayer.com/license\" instead of four years from publication. Which of the two files does Labs intend to govern that directory, and where is the 'change-date' record published? (genlayer.com was not reachable from the environment used for this study.)",
  [("genvm", "runners/genlayer-py-std/LICENSE", [6, 7, 15]), ("genvm", "LICENSE", [6, 7, 15])]),
 ("Q4", "The MIT-licensed boilerplate ships a contract whose first line is the py-genlayer dependency header and which does `from genlayer import *`. The GenVM licence speaks of \"forks or derivative works of the Software\" and says \"derivative works of the Licensed Work, are subject to this License\". How does Labs intend those lines to apply to contract source that imports the `genlayer` module but copies none of its files?",
  [("genlayer-project-boilerplate", "contracts/football_bets.py", [1, 5]), ("genlayer-project-boilerplate", "LICENSE", [1]), ("genvm", "LICENSE", [38, 39, 48, 49])]),
 ("Q5", "The Rust contract SDK crate (described as \"Genlayer SDK for building smart contracts in rust\") points its licence at a BUSL-1.1-titled file. How does Labs intend that licence to apply to a compiled Rust contract that depends on the genlayer_sdk crate, as distinct from the crate's source?",
  [("genvm", "executor/crates/sdk-rs/Cargo.toml", [6, 8]), ("genvm", "executor/crates/sdk-rs/LICENSE.txt", [1, 6, 7])]),
 ("Q6", "The GenVM licence is titled \"Business Source License 1.1\" but its terms differ from the SPDX BUSL-1.1 reference text (ecosystem-only use conditions, no Additional Use Grant parameter, an MIT-style permission paragraph inside the parameter block). crates.io displays the two published crates as \"non-standard\" because Cargo.toml uses license-file. Which identifier would Labs like tools and package metadata to record for it: BUSL-1.1, or a LicenseRef- identifier?",
  [("genvm", "LICENSE", [1, 9, 10, 11, 22, 23, 24]), ("genvm", "executor/crates/sdk-rs/Cargo.toml", [8]), ("genvm", "executor/crates/calldata/Cargo.toml", [8])]),
 ("Q7", "The MIT-licensed testing suite downloads GenVM runner bundles (which contain genlayer-py-std) from genvm-manager releases at test time. Do those release bundles carry the GenVM licence file and the third-party notices of what they contain? (The bundles were not downloaded or inspected for this study.)",
  [("genlayer-testing-suite", "gltest/direct/sdk_loader.py", [4, 21, 27])]),
 ("Q8", "runners/genlayer-py-std/src/genlayer/types/keccak.py carries an Apache Software Foundation header that refers to \"the NOTICE file distributed with this work\". No NOTICE file exists anywhere in genvm at this commit. Is there a NOTICE file that should accompany it?",
  [("genvm", "runners/genlayer-py-std/src/genlayer/types/keccak.py", [1, 2, 5])]),
 ("Q9", "Two third-party components reach the runners without a separate licence file in the tree: cloudpickle (its BSD-3-Clause notice is inline in the source file) and CPython (fetched from github.com/python/cpython at build time, so no PSF licence text is in the repo). Are these notices collected anywhere for the distributed runner artefacts?",
  [("genvm", "runners/py-libs/pure-py/cloudpickle/cloudpickle.py", [22, 27]), ("genvm", "runners/cpython/default.nix", [23, 24])]),
 ("Q10", "genlayer-consensus-governance (a private-flagged npm package with no \"license\" field) and genlayerlabs/research (the built site of the research series) have no licence file and no SPDX tags at the pinned commits (data/scan/genlayer-consensus-governance.json, data/scan/research.json). What terms, if any, does Labs intend for them?",
  [("genlayer-consensus-governance", "package.json", [2, 3, 4]), ("research", "README.md", [1, 3])]),
 ("Q11", "`genlayer new` copies templates/default, including its LICENSE that reads \"Copyright (c) 2024 YeagerAI\", into the builder's new project directory; the boilerplate's LICENSE has the same line. Is that LICENSE meant to remain in builders' projects as copied?",
  [("genlayer-cli", "src/commands/scaffold/new.ts", [13, 28]), ("genlayer-cli", "templates/default/LICENSE", [3]), ("genlayer-project-boilerplate", "LICENSE", [3])]),
 ("Q12", "The boilerplate's frontend/package.json declares \"license\": \"ISC\" while the repository's root LICENSE is MIT. Is the ISC field intended?",
  [("genlayer-project-boilerplate", "frontend/package.json", [14]), ("genlayer-project-boilerplate", "LICENSE", [1])]),
]

clones, out = sys.argv[1:3]
res = []
for qid, text, srcs in Q:
    sources = []
    for repo, path, lines in srcs:
        content = open(f"{clones}/{repo}/{path}", encoding="utf-8", errors="replace").read().split("\n")
        sources.append({"repo": repo, "commit": C[repo], "path": path, "lines": lines,
                        "text": {str(n): content[n - 1] for n in lines}})
    res.append({"id": qid, "question": text, "sources": sources})
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(len(res), "questions")
