#!/usr/bin/env python3
"""Compare the CLI reference pages in genlayer-docs with `--help` output of the shipped CLI.

Usage: python3 cli_docs_compare.py DOCS_REPO data/cli_help_<ver>.json > data/cli_compare.json
For every docs page under pages/api-references/genlayer-cli it reads the usage line and the
options table, maps it to a CLI command, and reports options that exist only on one side and
default values that differ. It also lists CLI commands that have no docs page.
"""
import html, json, os, re, sys

DOCS, HELP = sys.argv[1], sys.argv[2]
root = os.path.join(DOCS, "pages/api-references/genlayer-cli")
cli = json.load(open(HELP))


def longflag(s):
    m = re.search(r"(--[A-Za-z0-9-]+)", s)
    return m.group(1) if m else None


def default_of(desc):
    m = re.search(r'\(default: ([^)]*)\)', desc)
    return m.group(1).strip().strip('"') if m else None


pages = {}
for dp, _, fs in os.walk(root):
    for f in fs:
        if not f.endswith(".mdx"):
            continue
        p = os.path.join(dp, f)
        t = open(p).read()
        u = re.search(r"`\$ genlayer ([^`]*)`", t)
        if not u:
            continue
        words = [w for w in u.group(1).split() if not w.startswith(("[", "<"))]
        cmd = " ".join(words)
        opts = {}
        for row in re.findall(r"^\|(.*)\|\s*$", t, re.M):
            cells = [html.unescape(c.strip()) for c in row.split("|")]
            if len(cells) >= 5 and re.match(r"--[a-z]", cells[1]):
                opts[longflag(cells[1])] = {"desc": cells[2], "default": cells[4].strip("`") or None,
                                            "line": t[: t.find(row)].count("\n") + 1}
        pages[cmd] = {"file": os.path.relpath(p, DOCS), "options": opts}

report = {"pages": len(pages), "cli_commands": len(cli), "missing_pages": [], "per_command": {}}
for cmd, info in sorted(cli.items()):
    if not cmd or info["commands"]:
        continue
    if cmd not in pages:
        report["missing_pages"].append(cmd)
for cmd, pg in sorted(pages.items()):
    if cmd not in cli:
        report["per_command"][cmd] = {"file": pg["file"], "status": "documented command not in CLI"}
        continue
    copts = {longflag(o): {"desc": d, "default": default_of(d)} for o, d in cli[cmd]["options"] if longflag(o)}
    only_docs = sorted(set(pg["options"]) - set(copts))
    only_cli = sorted(set(copts) - set(pg["options"]))
    dflt = []
    for k in set(pg["options"]) & set(copts):
        a, b = pg["options"][k]["default"], copts[k]["default"]
        if (a or b) and (a or "").strip('"') != (b or ""):
            dflt.append({"option": k, "docs": a, "cli": b, "docs_line": pg["options"][k]["line"]})
    desc = []
    for k in set(pg["options"]) & set(copts):
        a, b = re.sub(r"\s+", " ", pg["options"][k]["desc"]), re.sub(r"\s+", " ", copts[k]["desc"])
        if a.split("(default")[0].strip() != b.split("(default")[0].strip():
            desc.append({"option": k, "docs": a, "cli": b, "docs_line": pg["options"][k]["line"]})
    if only_docs or only_cli or dflt or desc:
        report["per_command"][cmd] = {"file": pg["file"], "only_in_docs": only_docs,
                                      "only_in_cli": only_cli, "default_diff": dflt, "desc_diff": desc}
json.dump(report, sys.stdout, indent=1)
