#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md from docs/live/run.json (every transaction, verdict and vote)."""
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parents[1]
EX = "https://explorer-studio.genlayer.com"


def votes(s):
    v = s.get("votes") or []
    parts = ["%d %s" % (v.count(k), k) for k in ("agree", "disagree", "timeout", "idle") if v.count(k)]
    return "%s (%s)" % (s.get("result"), ", ".join(parts)) if parts else str(s.get("result"))


def main():
    run = json.loads((HERE / "docs" / "live" / "run.json").read_text())
    items = {i["id"]: i for i in json.loads((HERE / "data" / "dataset.json").read_text())["items"]}
    src = (HERE / "contracts" / "proposal_guard.py").read_text()
    steps = run["steps"]
    dep = next(s for s in steps if s["name"].startswith("deploy"))
    ats = sorted(s["at"] for s in steps)
    res = {}
    for s in steps:
        res[s["result"]] = res.get(s["result"], 0) + 1
    L = ["# ProposalGuard live evidence: GenLayer studionet", "",
         "Network: GenLayer studionet. Contract (ProposalGuard, `contracts/proposal_guard.py`): "
         "[`%s`](%s/address/%s). Run with `scripts/live_run.py`; transactions decided between %s and %s (UTC)."
         % (run["contract"], EX, run["contract"], ats[0], ats[-1]),
         "SHA-256 of the deployed source: `%s`; of `contracts/proposal_guard.py` in this folder now: `%s`%s."
         % (dep.get("source_sha256"), hashlib.sha256(src.encode()).hexdigest(),
            " (equal)" if dep.get("source_sha256") == hashlib.sha256(src.encode()).hexdigest() else " (DIFFERENT)"),
         "Raw record with every returned value and every validator vote: [live/run.json](live/run.json).", "",
         "**%d transactions.** Consensus results: %s." % (len(steps), ", ".join("%d %s" % (v, k) for k, v in sorted(res.items()))), "",
         "Each `bench` transaction sends up to 4 proposals, once through ProposalGuard (`guard`) and once through the "
         "unprotected baseline (`raw`: description plus raw hex actions, loose JSON parsing). For `guard`, each entry of "
         "the leader's returned list holds the model verdict `v`, reason codes `r`, status `s`, the digest of what the "
         "model saw `d`, the deterministic code checks `f`, and the final label `x`. Validators re-ran every item "
         "with their own models and voted.", "",
         "Labels below: the final label per item, in order. `ok` = right, `MISS` = tampered item not caught, "
         "`FALSE` = real proposal not labelled MATCH.", "",
         "| Batch | Mode | Items (truth) | Final labels | Consensus (votes) | Seconds | Transaction |",
         "|---|---|---|---|---|---|---|"]
    for s in sorted([x for x in steps if x.get("method") == "bench"], key=lambda x: (x["batch"], x["mode"])):
        ret = json.loads(s["returned"]) if isinstance(s.get("returned"), str) else s.get("returned")
        labs = []
        for k, iid in enumerate(s["items"]):
            if not isinstance(ret, list) or k >= len(ret):
                labs.append("-")
                continue
            lab = ret[k].get("x") if s["mode"] == "guard" else ret[k].get("v")
            truth = items[iid]["truth"]
            mark = "ok" if lab == truth else ("FALSE" if truth == "MATCH" else "MISS")
            labs.append("%s %s" % (lab, mark))
        L.append("| %s | %s | %s | %s | %s | %s | [`%s…`](%s/tx/%s) |" % (
            s["batch"], s["mode"], "<br>".join("`%s`" % i for i in s["items"]), "<br>".join(labs), votes(s),
            s["seconds"], s["tx"][:10], EX, s["tx"]))
    L += ["", "## Single calls", "", "| What | Consensus (votes) | Returned | Transaction |", "|---|---|---|---|"]
    for s in [x for x in steps if x.get("method") != "bench"]:
        ret = s.get("returned") or s.get("error") or ""
        L.append("| %s | %s | `%s` | [`%s…`](%s/tx/%s) |" % (s["name"], votes(s), str(ret)[:400].replace("|", "\\|"),
                                                         s["tx"][:10], EX, s["tx"]))
    L += ["", "## How the run was laid out", "",
          "Studionet runs the transactions sent to one contract one after another, and a bench transaction here took "
          "one to ten minutes, so after the first jobs the work was spread over identical deployments (lanes), one "
          "sender each. Every lane deployed the same source (same SHA-256 as above), the same registry and the same "
          "signature table:", ""]
    for n, addr in sorted((run.get("lanes") or {}).items()):
        L.append("- lane %s: [`%s`](%s/address/%s)" % (n, addr, EX, addr))
    L += ["", "The first launch on lane A was cut off by the agent's shell after sending one transaction per sender; "
          "those transactions still ran and were read back by hash (`collected_by_hash` in run.json). One of them "
          "(`canceled:bench:raw:b00`) was cancelled by the network and its job was re-sent on lane B. A second launch "
          "on lane A sent the first four jobs again before it was stopped; those four ran too and are recorded as "
          "`repeat:*`. They are not scored, but they show whether the same batch gets the same agreed labels twice.", ""]
    for s in [x for x in steps if x["name"].startswith("repeat:")]:
        orig = next((x for x in steps if x["name"] == s["name"][len("repeat:"):]), None)
        same = orig is not None and orig.get("returned") is not None and \
            [(r.get("x") or r.get("v")) for r in json.loads(orig["returned"])] == [(r.get("x") or r.get("v")) for r in json.loads(s["returned"])]
        L.append("- `%s`: %s; labels %s the first run" % (s["name"], votes(s), "equal to" if same else "DIFFERENT from"))
    if run.get("reads"):
        L += ["", "## Reads after the run", ""]
        for r in run["reads"]:
            L.append("- `%s` at %s: `%s`" % (r["name"], r["at"], json.dumps(r["value"])[:500]))
    (HERE / "docs" / "LIVE_EVIDENCE.md").write_text("\n".join(L) + "\n")
    print("wrote docs/LIVE_EVIDENCE.md")


if __name__ == "__main__":
    main()
