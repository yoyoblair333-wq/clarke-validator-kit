#!/usr/bin/env python3
"""Inventory the Clarke governance ABIs and the POC lines this study cites.

Usage: python3 scripts/abi_inventory.py <genlayer-networks checkout> <governance POC checkout>
Writes data/abi_inventory.json and data/sources.json (standard library only).
"""
import glob, hashlib, json, os, subprocess, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
net, poc = sys.argv[1], sys.argv[2]


def sig(item):
    return item["name"] + "(" + ",".join(i["type"] for i in item.get("inputs", [])) + ")"


inv = {}
for path in sorted(glob.glob(os.path.join(net, "clarke/abi/governance/*/*.json"))):
    abi = json.load(open(path))
    abi = abi["abi"] if isinstance(abi, dict) else abi
    name = os.path.basename(path)[:-5]
    inv[name] = {
        "path": os.path.relpath(path, net),
        "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
        "function": sorted(sig(x) for x in abi if x.get("type") == "function"),
        "error": sorted(sig(x) for x in abi if x.get("type") == "error"),
        "event": sorted(sig(x) for x in abi if x.get("type") == "event"),
    }


def rev(repo):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()


def lines(repo, rel, a, b):
    with open(os.path.join(repo, rel), encoding="utf-8") as fh:
        content = fh.read().split("\n")
    return {"file": rel, "lines": f"{a}-{b}", "text": content[a - 1:b],
            "file_sha256": hashlib.sha256(open(os.path.join(repo, rel), "rb").read()).hexdigest()}


sources = {
    "genlayer-networks": {"commit": rev(net), "clarke_COMMIT": open(os.path.join(net, "clarke/COMMIT")).read().strip()},
    "genlayer-consensus-governance": {"commit": rev(poc)},
    "excerpts": {
        "STATE_NAMES": lines(poc, "src/lib/governance.ts", 21, 21),
        "ACTION_PROPOSAL_STATES": lines(poc, "src/lib/governance.ts", 30, 43),
        "proposalNextAction": lines(poc, "src/lib/governance.ts", 785, 793),
        "electionSucceededTransient": lines(poc, "src/lib/governance.test.ts", 68, 81),
        "actionStatesTest": lines(poc, "src/lib/governance.test.ts", 141, 157),
        "readmeLifecycle": lines(poc, "README.md", 15, 15),
        "readmeCouncilTargets": lines(poc, "README.md", 25, 31),
        "lifecycleTimeline": lines(poc, "src/pages/ProposalPage.tsx", 60, 92),
        "proposalButtons": lines(poc, "src/pages/ProposalPage.tsx", 224, 226),
        "freezeBudgetHint": lines(poc, "src/pages/CouncilPage.tsx", 32, 33),
        "maintenanceNote": lines(poc, "src/pages/CouncilPage.tsx", 311, 313),
        "executeCatchesFailure": lines(poc, "src/components/TransactionButton.tsx", 19, 28),
        "clarkeHandoff": lines(net, "clarke/README.md", 72, 72),
        "clarkeCustody": lines(net, "clarke/README.md", 84, 88),
    },
}
os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
json.dump({"artifacts": inv, "artifact_count": len(inv)}, open(os.path.join(HERE, "data/abi_inventory.json"), "w"), indent=1, sort_keys=True)
json.dump(sources, open(os.path.join(HERE, "data/sources.json"), "w"), indent=1, sort_keys=True)
for k, v in inv.items():
    print(f"{k:32s} fn={len(v['function']):3d} err={len(v['error']):3d} ev={len(v['event']):3d}")
print("artifacts", len(inv))
