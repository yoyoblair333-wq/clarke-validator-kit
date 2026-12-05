#!/usr/bin/env python3
"""Render README.md from tests/README.template.md, so every code block is copied from a file that runs.

    python3 tests/build_readme.py

Placeholders:
  {{gl:FILE:REGION}}    lines between `# --8<-- [start:REGION]` and `[end:REGION]` in contracts/FILE
  {{sol:FILE:REGION}}   the same in solidity/FILE (`// --8<--` markers)
  {{tx:STEP}}           the transaction hash of a studionet step, linked to the explorer
  {{addr:NAME}}         the address of a deployed contract, linked to the explorer
  {{TXCOUNT}} {{TXOTHER}} {{REQCOUNT}} {{VERIFY}}   counts from data/ and results/verify_summary.json
Markers are dropped and the region is dedented; verify.py checks every region against its file.
"""
import json
import os
import re
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPLORER = "https://explorer-studio.genlayer.com"


def region(path, name):
    lines = open(path, encoding="utf-8").read().splitlines()
    start = [i for i, ln in enumerate(lines) if ln.strip().endswith(f"--8<-- [start:{name}]")]
    end = [i for i, ln in enumerate(lines) if ln.strip().endswith(f"--8<-- [end:{name}]")]
    if len(start) != 1 or len(end) != 1 or end[0] <= start[0]:
        raise SystemExit(f"region {name} not found exactly once in {path}")
    return textwrap.dedent("\n".join(lines[start[0] + 1:end[0]])).rstrip("\n")


def steps():
    out = {}
    for line in open(os.path.join(ROOT, "data", "studionet.jsonl")):
        e = json.loads(line)
        out.setdefault(e["step"], {})[e["event"]] = e
    return out


def main():
    st = steps()
    tpl = open(os.path.join(ROOT, "tests", "README.template.md"), encoding="utf-8").read()

    def sub(m):
        kind, arg = m.group(1), m.group(2)
        if kind in ("gl", "sol"):
            f, name = arg.split(":")
            return region(os.path.join(ROOT, "contracts" if kind == "gl" else "solidity", f), name)
        if kind == "tx":
            h = st[arg]["sent"]["tx"]
            return f"[`{h[:10]}…`]({EXPLORER}/tx/{h})"
        if kind == "addr":
            a = [e["deployed"]["address"] for e in st.values() if e.get("deployed", {}).get("name") == arg][0]
            return f"[`{a[:10]}…`]({EXPLORER}/address/{a})"
        raise SystemExit("unknown placeholder " + m.group(0))

    out = re.sub(r"\{\{(gl|sol|tx|addr):([^}]+)\}\}", sub, tpl)
    sent = [s for s in st.values() if "sent" in s]
    canceled = [s for s in sent if ((s.get("done", {}).get("receipt") or {}).get("lifecycle") or {}).get("state") == "canceled"]
    nreq = sum(1 for _ in open(os.path.join(ROOT, "data", "requests.log")))
    vs = os.path.join(ROOT, "results", "verify_summary.json")
    ver = json.load(open(vs)) if os.path.exists(vs) else None
    fills = {"TXCOUNT": str(len(sent)), "TXCANCELED": str(len(canceled)), "TXOTHER": str(len(sent) - len(canceled)),
             "REQCOUNT": str(nreq),
             "VERIFY": f"{ver['passed']}/{ver['total']} checks pass" if ver else "not yet run"}
    for k, v in fills.items():
        out = out.replace("{{" + k + "}}", v)
    if "{{" in out:
        raise SystemExit("unfilled placeholder: " + out[out.index("{{"):out.index("{{") + 40])
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as fh:
        fh.write(out)
    print("README.md written,", len(out.splitlines()), "lines")


if __name__ == "__main__":
    main()
