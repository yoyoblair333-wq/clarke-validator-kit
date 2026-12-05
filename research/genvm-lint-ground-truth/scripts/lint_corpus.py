"""Run the pinned genvm-linter (0.11.1-rc.2 @ 82ce635) over the corpus; write data/lint_verdicts.json.

Usage: GENVM_VERSION=v0.6.0-rc3 python3 -I scripts/lint_corpus.py /path/to/venv/bin/genvm-lint

`check --json` runs both layers (AST lint + SDK validate). Codes are collected from lint.warnings,
validate.errors and validate.warnings; I200 (runner-upgrade info) is not a rule and is dropped.
Severity follows the linter: E* and GL-S03 are errors (block), everything else is a warning.
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def codes_of(doc):
    out = []
    lint = doc.get("lint") or {}
    for w in lint.get("warnings", []):
        out.append(w.get("code"))
    val = doc.get("validate") or {}
    for e in val.get("errors", []):
        out.append(e.get("code"))
    for w in val.get("warnings", []):
        if w.get("code") != "I200":
            out.append(w.get("code"))
    return out


def main():
    exe = sys.argv[1]
    cases = json.load(open(os.path.join(ROOT, "corpus", "cases.json")))["cases"]
    ver = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip()
    env = dict(os.environ)
    env.setdefault("GENVM_VERSION", "v0.6.0-rc3")
    res = {"linter": ver, "genvm_bundle": env["GENVM_VERSION"], "cases": {}}
    for c in cases:
        path = os.path.join(ROOT, "corpus", c["file"])
        src = open(path, "rb").read()
        p = subprocess.run([exe, "check", path, "--json"], capture_output=True, text=True, env=env, cwd="/")
        try:
            doc = json.loads(p.stdout)
        except json.JSONDecodeError:
            doc = {"unparsed": p.stdout[-2000:]}
        codes = codes_of(doc)
        res["cases"][c["id"]] = {
            "file_sha256": hashlib.sha256(src).hexdigest(), "exit": p.returncode, "codes": sorted(set(codes)),
            "blocking": any(x and (x.startswith("E") or x == "GL-S03") for x in codes), "raw": doc}
        print(c["id"], sorted(set(codes)), flush=True)
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "lint_verdicts.json"), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()
