#!/usr/bin/env python3
"""Offline: run the relayer over every saved FINALIZED studionet record, then the local EVM
simulation over its calldata.

    python scripts/relay_all.py      -> data/outputs/relay/relays.json, data/outputs/evm/sim.json

For each case the latest validate transaction (a retry if there was one) is used. A refused case is
recorded with the relayer's reason and is not sent to the simulated registry.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "relayer"))
import evm_sim  # noqa: E402
import relay  # noqa: E402


def main():
    led = json.load(open(os.path.join(ROOT, "docs", "live", "ledger.json")))
    cases = json.load(open(os.path.join(ROOT, "data", "cases.json")))["cases"]
    out = {"contract": led["contract"], "network": led["network"], "cases": [], "refused": []}
    for c in cases:
        steps = [s for s in led["steps"] if s.get("case") == c["id"] and s.get("final_file")]
        if not steps:
            out["refused"].append({"id": c["id"], "reason": "no final transaction"})
            continue
        s = steps[-1]
        rec = json.load(open(os.path.join(ROOT, s["final_file"])))
        req = open(os.path.join(ROOT, c["request_file"]), "rb").read()
        try:
            r = relay.build(rec, req, led["contract"])
        except relay.Refused as e:
            out["refused"].append({"id": c["id"], "tx": s["tx"], "reason": str(e)})
            continue
        out["cases"].append({"id": c["id"], "agent_id": c["agent_id"], "request_file": c["request_file"],
                             "request_hash": c["request_hash"], "gl_step": s["name"], "relay": r})
    os.makedirs(os.path.join(ROOT, "data", "outputs", "relay"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "outputs", "relay", "relays.json"), "w") as f:
        json.dump(out, f, indent=1)
    sim = evm_sim.run(out)
    os.makedirs(os.path.join(ROOT, "data", "outputs", "evm"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "outputs", "evm", "sim.json"), "w") as f:
        json.dump(sim, f, indent=1)
    ok = sum(p["ok"] for p in sim["probes"])
    print("relayed %d, refused %d; anvil: %d responses, %d/%d probes as expected" %
          (len(out["cases"]), len(out["refused"]), len(sim["cases"]), ok, len(sim["probes"])))


if __name__ == "__main__":
    main()
