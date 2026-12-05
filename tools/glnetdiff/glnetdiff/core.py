"""Build a normalized snapshot from pinned sources, then diff and check it."""
from .book import load_deployment
from .checks import run_checks
from .diff import diff_deployments, summarize
from .extract import PRESETS, all_address_literals, extract_docs, extract_governance, extract_preset

SNAPSHOT_VERSION = 1


def build_snapshot(srcs, deployments=("bradbury-phase-3", "clarke")):
    net = srcs["genlayer-networks"]
    deps = {d: load_deployment(net, d) for d in deployments}
    other_books = {}
    for e in net.json("index.json").get("deployments", []):
        if e["name"] in deps:
            continue
        try:
            raw = net.json(e["book"])
            grp = raw[e["network"]][e["set"]]
            other_books[e["name"]] = {k: v for k, v in grp.items() if isinstance(v, str) and v.startswith("0x") and len(v) == 42}
        except (KeyError, OSError, ValueError):
            continue
    presets = [p for p in (extract_preset(srcs, s) for s in PRESETS if s[1] in srcs and srcs[s[1]].exists(s[3])) if p]
    docs = extract_docs(srcs) if "genlayer-docs" in srcs and srcs["genlayer-docs"].exists("pages") else {"networks": {}, "setup": {}, "manifests": {}, "claims": []}
    gov = extract_governance(srcs) if "genlayer-consensus-governance" in srcs and srcs["genlayer-consensus-governance"].exists("src") else None
    rels = {}
    for s in PRESETS:
        rels.setdefault(s[1], set()).update({s[3], "src/chains/testnetBradbury.ts" if s[2] == "ts" else "genlayer_py/chains/testnet_bradbury.py"})
    rels["genlayer-docs"] = {"pages/developers/networks.mdx", "pages/validators/setup-guide.mdx",
                             "content/validators/clarke.protocol-manifest.json", "content/validators/bradbury.protocol-manifest.json"}
    rels["genlayer-consensus-governance"] = {"src/config/chain.ts"}
    rels["genlayer-networks"] = {"index.json"} | {"%s/testnet_deployments.json" % d for d in deployments} | {"%s/README.md" % d for d in deployments}
    literals = all_address_literals(srcs, {k: sorted(v) for k, v in rels.items() if k in srcs})
    files = {name: dict(sorted(s.files.items())) for name, s in sorted(srcs.items()) if s.files}
    return {"version": SNAPSHOT_VERSION, "sources": {n: s.commit for n, s in sorted(srcs.items())},
            "deployments": deps, "other_books": other_books, "presets": presets, "docs": docs, "governance": gov,
            "address_literals": [[a, l] for a, l in literals], "files_sha256": files}


def analyze(snap, a="bradbury-phase-3", b="clarke"):
    deps = snap["deployments"]
    items = diff_deployments(deps[a], deps[b])
    findings = run_checks(deps, snap["presets"], snap["docs"], snap["governance"], [tuple(x) for x in snap["address_literals"]], snap.get("other_books"))
    return {"pair": [a, b], "summary": summarize(items), "changes": items,
            "findings": findings,
            "finding_summary": _fsum(findings),
            "drift": sum(1 for f in findings if f["level"] == "DRIFT")}


def _fsum(findings):
    out = {}
    for f in findings:
        k = "%s %s" % (f["code"], f["level"])
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))
