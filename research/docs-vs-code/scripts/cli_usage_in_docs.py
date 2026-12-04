#!/usr/bin/env python3
"""Find every `genlayer ...` command line written anywhere in genlayer-docs and check that the
command exists in the shipped CLI and that every --flag it uses is accepted by that command.

Usage: python3 cli_usage_in_docs.py DOCS_REPO data/cli_help_<ver>.json > data/cli_usage_check.json
Only lines that start with `genlayer ` (after an optional `$ ` or `npx `) inside code are checked.
The longest command prefix known to the CLI is used, so `genlayer staking validator-join --amount`
is matched to `staking validator-join`.
"""
import json, os, re, sys

DOCS, HELP = sys.argv[1], sys.argv[2]
cli = json.load(open(HELP))
flags = {c: {re.search(r"--[A-Za-z0-9-]+", o).group(0) for o, _ in v["options"] if "--" in o} for c, v in cli.items()}
for c in flags:
    flags[c].add("--help")

out = []
for dp, _, fs in os.walk(os.path.join(DOCS, "pages")):
    for f in fs:
        if not f.endswith((".mdx", ".md")):
            continue
        p = os.path.join(dp, f)
        if "/api-references/genlayer-cli/" in p:
            continue  # reference tables are compared by cli_docs_compare.py
        for n, line in enumerate(open(p, encoding="utf-8"), 1):
            m = re.match(r"^\s*(?:\$ |npx )?genlayer\s+([a-z][^#`]*)", line)
            if not m:
                continue
            words = m.group(1).split()
            cmd_words = []
            for w in words:
                if w.startswith("-") or w.startswith("<") or w.startswith("0x") or w.startswith('"'):
                    break
                cand = " ".join(cmd_words + [w])
                if cand in cli:
                    cmd_words.append(w)
                else:
                    break
            cmd = " ".join(cmd_words)
            used = re.findall(r"(?<![\w-])(--[A-Za-z][A-Za-z0-9-]*)", m.group(1))
            rec = {"file": os.path.relpath(p, DOCS), "line": n, "text": line.strip()[:200], "command": cmd}
            if not cmd:
                rec["problem"] = "unknown command"
            else:
                bad = [u for u in used if u not in flags.get(cmd, set())]
                if bad:
                    rec["problem"] = "unknown flags: " + ", ".join(bad)
            if "problem" in rec:
                out.append(rec)
json.dump(out, sys.stdout, indent=1)
