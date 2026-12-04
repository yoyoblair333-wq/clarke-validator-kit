#!/usr/bin/env python3
"""Render genlayer-docs CLI reference pages from `--help` output, in the format the existing
pages use (title, description, Usage, Arguments, Options table).

Usage:
  python3 render_cli_pages.py DOCS_REPO data/cli_help_<ver>.json --update    # rewrite existing pages
  python3 render_cli_pages.py DOCS_REPO data/cli_help_<ver>.json --add       # add pages for undocumented commands

Required options come from `.requiredOption(...)` in genlayer-cli src at the same version
(REQUIRED below), because commander's help does not mark them. Run inside a scratch checkout of
genlayer-docs and turn the result into a patch with `git diff`.
"""
import json, os, re, sys

DOCS, HELP, MODE = sys.argv[1], sys.argv[2], sys.argv[3]
cli = json.load(open(HELP))
root = os.path.join(DOCS, "pages/api-references/genlayer-cli")

REQUIRED = {  # genlayer-cli v0.40.3 src/commands/*/index.ts, .requiredOption(...)
    "network add": {"--base"}, "account create": {"--name"}, "account import": {"--name"},
    "account export": {"--output"}, "staking validator-join": {"--amount"},
    "staking validator-deposit": {"--amount"}, "staking validator-exit": {"--shares"},
    "staking set-identity": {"--moniker"}, "staking delegator-join": {"--amount"},
    "staking delegator-exit": {"--shares"}, "vesting delegate": {"--amount"}, "vesting withdraw": {"--amount"},
    "vesting validator create": {"--amount"}, "vesting validator join": {"--amount"},
    "vesting validator deposit": {"--amount"}, "vesting validator exit": {"--shares"},
}
# Where new pages go (directory relative to genlayer-cli/), following the existing layout.
NEW_DIRS = [("vesting", "vesting/vesting"), ("wallet", "configuration/wallet"), ("network", "configuration/network"),
            ("staking", "staking/staking"), ("balances", "accounts"), ("estimate-fees", "transactions"),
            ("lifecycle", "transactions")]


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|").replace("{", "\\{").replace("}", "\\}")


def render(cmd, info, desc):
    out = ["---", f"title: {cmd}", "---", "", desc, "", "### Usage", "", f"`$ {info['usage']}`", ""]
    args = re.findall(r"(<[^>]+>|\[[^\]]+\])", info["usage"].split("[options]")[-1])
    if args:
        out += ["### Arguments", ""] + [f"- `{a}`" for a in args] + [""]
    out += ["### Options", "", "| Short | Long | Description | Required | Default |", "| --- | --- | --- | :---: | --- |"]
    req = REQUIRED.get(cmd, set())
    opts = []
    for flag, d in info["options"]:
        if flag.startswith("-") or not opts:
            opts.append([flag, d])
        else:  # continuation line of a multi-line description
            opts[-1][1] = (opts[-1][1] + " " + " ".join(x for x in (flag, d) if x)).strip()
    for flag, d in opts:
        short, long_ = ("", flag)
        if flag.startswith("-") and not flag.startswith("--") and "," in flag:
            short, long_ = [x.strip() for x in flag.split(",", 1)]
        m = re.search(r'\s*\(default: (.*)\)\s*$', d)
        dflt = m.group(1).strip('"') if m else ""
        d = d[: m.start()] if m else d
        name = re.match(r"--[A-Za-z0-9-]+", long_).group(0)
        out.append(f"| {short} | {esc(long_)} | {esc(d.strip())} | {'Yes' if name in req else 'No'} | {('`' + dflt + '`') if dflt else ''} |")
    return "\n".join(out) + "\n"


def description(cmd):
    parent, leaf = (cmd.rsplit(" ", 1) + [""])[:2] if " " in cmd else ("", cmd)
    for name, d in cli[parent]["commands"]:
        if name.split()[0] == leaf:
            return d
    return ""


existing = {}
for dp, _, fs in os.walk(root):
    for f in fs:
        if f.endswith(".mdx"):
            t = open(os.path.join(dp, f)).read()
            u = re.search(r"`\$ genlayer ([^`]*)`", t)
            if u:
                words = [w for w in u.group(1).split() if not w.startswith(("[", "<"))]
                existing[" ".join(words)] = os.path.join(dp, f)

changed = []
if MODE == "--update":
    for cmd, path in existing.items():
        if cmd in cli and not cli[cmd]["commands"]:
            new = render(cmd, cli[cmd], description(cmd))
            if open(path).read() != new:
                open(path, "w").write(new)
                changed.append(os.path.relpath(path, DOCS))
elif MODE == "--add":
    for cmd, info in sorted(cli.items()):
        if not cmd or info["commands"] or cmd in existing:
            continue
        top = cmd.split()[0]
        sub = dict(NEW_DIRS).get(top)
        if sub is None:
            continue
        d = os.path.join(root, sub, *cmd.split()[1:-1]) if top == "vesting" else os.path.join(root, sub)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, cmd.split()[-1] + ".mdx")
        open(path, "w").write(render(cmd, info, description(cmd)))
        changed.append(os.path.relpath(path, DOCS))
print("\n".join(changed))
