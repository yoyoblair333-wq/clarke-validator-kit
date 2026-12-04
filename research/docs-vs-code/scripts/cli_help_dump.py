#!/usr/bin/env python3
"""Walk `genlayer <cmd> --help` recursively and dump every command's options as JSON.

Usage: python3 cli_help_dump.py /path/to/node_modules/.bin/genlayer > data/cli_help.json
Runs with HOME pointed at a throwaway directory so the CLI's config file is not touched.
"""
import json, os, re, subprocess, sys, tempfile

GL = sys.argv[1]
HOME = tempfile.mkdtemp(prefix="glhome-")
ENV = dict(os.environ, HOME=HOME, NO_COLOR="1", CI="1")


def help_of(path):
    out = subprocess.run([GL, *path, "--help"], capture_output=True, text=True, env=ENV, timeout=60)
    return out.stdout + out.stderr


def parse(text):
    usage = re.search(r"^Usage: (.*)$", text, re.M)
    sections = re.split(r"^(Options|Commands|Arguments):\s*$", text, flags=re.M)
    opts, cmds, args = [], [], []
    for i in range(1, len(sections), 2):
        kind, body = sections[i], sections[i + 1]
        entries = []
        for line in body.splitlines():
            m = re.match(r"^  (\S.*?)(?:\s{2,}(.*))?$", line)
            if m:
                entries.append([m.group(1).strip(), (m.group(2) or "").strip()])
            elif line.startswith("    ") and entries:
                entries[-1][1] = (entries[-1][1] + " " + line.strip()).strip()
        if kind == "Options":
            opts = entries
        elif kind == "Commands":
            cmds = entries
        else:
            args = entries
    return {"usage": usage.group(1) if usage else None, "options": opts, "commands": cmds, "arguments": args}


def walk(path, acc):
    info = parse(help_of(path))
    acc[" ".join(path)] = info
    for name, _ in info["commands"]:
        sub = name.split()[0].split("|")[0]
        if sub == "help":
            continue
        walk(path + [sub], acc)


acc = {}
walk([], acc)
json.dump(acc, sys.stdout, indent=1, sort_keys=True)
