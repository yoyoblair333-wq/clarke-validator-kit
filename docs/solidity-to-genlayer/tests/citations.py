#!/usr/bin/env python3
"""Collect every source citation in README.md and store the cited lines.

    python3 tests/citations.py SRC_DIR GLTEST_DIR

SRC_DIR holds checkouts named genvm (387e1a66), genlayer-docs (a171ba9) and genlayer-studio
(41c7366); GLTEST_DIR is the installed `gltest` package of genlayer-test 0.29.2.
A citation in the README is inline code of the form `PREFIX/path:LINE` or `PREFIX/path:A-B`:

  std/      genvm 387e1a66, runners/genlayer-py-std/src/   (the std library studionet runs)
  docs/     genlayer-docs a171ba9, pages/developers/intelligent-contracts/
  studio/   genlayer-studio 41c7366 (v0.123.6), repository root
  gltest/   genlayer-test 0.29.2, the installed gltest package

Writes data/citations.json: each citation with its commit, full path, line range, the text of
those lines and their sha256, so verify.py can re-check them against fresh checkouts.
"""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CITE = re.compile(r"`((std|docs|studio|gltest)/[A-Za-z0-9_./-]+):(\d+)(?:-(\d+))?`")
BASES = {
    "std": ("genvm", "runners/genlayer-py-std/src/"),
    "docs": ("genlayer-docs", "pages/developers/intelligent-contracts/"),
    "studio": ("genlayer-studio", ""),
}


def main():
    src, gltest = sys.argv[1], sys.argv[2]
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    commits = {k: subprocess.run(["git", "-C", os.path.join(src, repo), "rev-parse", "HEAD"],
                                 capture_output=True, text=True).stdout.strip() for k, (repo, _) in BASES.items()}
    commits["gltest"] = "genlayer-test 0.29.2"
    out, missing = {}, []
    for m in CITE.finditer(readme):
        key = m.group(0).strip("`")
        if key in out:
            continue
        prefix, rel = m.group(2), m.group(1)[len(m.group(2)) + 1:]
        a = int(m.group(3))
        b = int(m.group(4) or a)
        if prefix == "gltest":
            path = os.path.join(gltest, rel)
            full = "gltest/" + rel
        else:
            repo, base = BASES[prefix]
            path = os.path.join(src, repo, base, rel)
            full = repo + "/" + base + rel
        if not os.path.exists(path):
            missing.append(key)
            continue
        lines = open(path, encoding="utf-8").read().splitlines()
        if b > len(lines) or a < 1 or b < a:
            missing.append(key)
            continue
        text = "\n".join(lines[a - 1:b])
        out[key] = {"source": prefix, "commit": commits[prefix], "path": full, "from": a, "to": b,
                    "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    with open(os.path.join(ROOT, "data", "citations.json"), "w") as fh:
        json.dump({"commits": commits, "citations": out}, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    print(len(out), "citations stored;", len(missing), "unresolved", missing)
    raise SystemExit(1 if missing else 0)


if __name__ == "__main__":
    main()
