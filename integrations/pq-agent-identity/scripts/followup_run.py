#!/usr/bin/env python3
"""Follow-up experiment, registered AFTER the main run (it exists because d07 missed its label):

  H1: in the main run the court REJECTED agent 3's legitimate late binding (d07). The owner's
      approval named the key by its first 16 hex characters (the minimum the code rule L3 asks
      for), while PART 2 showed the full 64-hex key id and the policy asks the approval to "name
      the key fingerprint (key id)". Prediction: arm A (16-hex prefix, the d07 text) -> REJECTED;
      arm B (the full 64-hex key id, every other word identical) -> CONFIRMED.
  Ground truth for all six is CONFIRMED (the owner did approve, with the countersignature the
  policy asks for); the prediction above is about the model, not about the truth.

Fresh registry, same contract bytes. Six agents (31-36): policy anchored, window closed, late
binding, cutoff, then one late_binding dispute each: 31-33 arm A, 34-36 arm B. 21 transactions.
The labels and prediction are written to data/followup_scenario.json and hashed into the
follow-up ledger before its deploy.

    /tmp/glv/bin/python scripts/followup_run.py run
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import live_run as L  # noqa: E402
from pqagent import bundles as B, scenario as S  # noqa: E402

L.LEDGER = os.path.join(L.LIVE, "followup_ledger.json")
L.PLAN = os.path.join(L.LIVE, "followup_plan.json")
L.RAW = os.path.join(ROOT, "data", "outputs", "genlayer_followup")
SCEN = os.path.join(ROOT, "data", "followup_scenario.json")
AGENTS = [31, 32, 33, 34, 35, 36]
ARM = {31: "A", 32: "A", 33: "A", 34: "B", 35: "B", 36: "B"}


def policy(n):
    return S.POLICY[3].replace("agent 3 (slow-adopter)", "agent %d (slow-adopter-%d)" % (n, n))


def auth(n, kid):
    t = S.auth_3(kid).replace("agent 3 (slow-adopter)", "agent %d (slow-adopter-%d)" % (n, n)).replace("to agent 3.", "to agent %d." % n)
    return t


def steps():
    out = [{"id": "p%d" % n, "op": "policy", "label": "ACCEPTED"} for n in AGENTS]
    out.append({"id": "ph1", "op": "phase", "label": "CLOSED"})
    out += [{"id": "l%d" % n, "op": "register", "label": "ACCEPTED"} for n in AGENTS]
    out.append({"id": "ph2", "op": "phase", "label": "CUTOFF"})
    out += [{"id": "d%d" % n, "op": "dispute", "label": "CONFIRMED", "arm": ARM[n],
             "predicted": "REJECTED" if ARM[n] == "A" else "CONFIRMED"} for n in AGENTS]
    return out


def build(ctx, ks, keysmod):
    out = {}
    for n in AGENTS:
        priv = keysmod.secp(ks.m, "fu-agent%d" % n)
        addr = keysmod.address(priv)
        args, meta = B.policy(ctx, n, addr, priv, policy(n))
        out["p%d" % n] = {"method": "anchor_policy", "args": args, "meta": meta}
        args, meta = B.register(ctx, n, addr, priv, 1, ks.lms_key("fu-agent%d-k1" % n))
        out["l%d" % n] = {"method": "register_binding", "args": args, "meta": meta}
        kid = meta["key_id"] if ARM[n] == "B" else meta["key_id"][:16]
        out["d%d" % n] = {"method": "file_dispute", "args": ["late_binding", n, B.evidence(
            {"policy_text": policy(n), "authorization": auth(n, kid)})], "meta": {"arm": ARM[n]}}
    out["ph1"] = {"method": "advance_phase", "args": [], "meta": {}}
    out["ph2"] = {"method": "advance_phase", "args": [], "meta": {}}
    return out


def main():
    with open(SCEN, "w") as f:
        json.dump({"schema": "pq-agent-identity.followup/1", "hypothesis": __doc__.strip(), "steps": steps(),
                   "policies": {str(n): policy(n) for n in AGENTS}}, f, indent=1, sort_keys=True)
    live = L.Live()
    if "hand_labels_sha256" not in live.d:
        live.d["hand_labels_sha256"] = hashlib.sha256(open(SCEN, "rb").read()).hexdigest()
        live.d["hand_labels_frozen_at"] = L.now()
        live.save()
    if not live.d.get("contract"):
        src = open(os.path.join(ROOT, "contracts", "pq_agent_registry.py")).read()
        agents = json.dumps([{"agentId": n, "classical": L.K.address(L.K.secp(live.m, "fu-agent%d" % n)),
                              "name": "slow-adopter-%d" % n} for n in AGENTS])
        s = live.send("deploy", "deploy", [src, "studionet", S.AGENT_REGISTRY, agents],
                      {"source_sha256": hashlib.sha256(src.encode()).hexdigest(), "agents_json": agents})
        live.settle(s)
        live.d["contract"] = s["contract_address"]
        live.save()
    if not os.path.exists(L.PLAN):
        ctx = {"chain_id": 61999, "registry": live.d["contract"], "agent_registry": S.AGENT_REGISTRY}
        with open(L.PLAN, "w") as f:
            json.dump({"contract": live.d["contract"], "ctx": ctx, "steps": build(ctx, live.ks, L.K)}, f, indent=1, sort_keys=True)
    plan = json.load(open(L.PLAN))
    for st in steps():
        p = plan["steps"][st["id"]]
        live.settle(live.send(st["id"], p["method"], p["args"], {"label": st["label"]}))
    L.finalize_all(live)
    out = {"contract": live.d["contract"], "disputes": [], "agents": {}}
    info = json.loads(live.read("info", []))
    for i in range(info["disputes"]):
        out["disputes"].append(live.read("get_dispute", [i]))
    for n in AGENTS:
        out["agents"][str(n)] = live.read("get_agent", [n])
    os.makedirs(L.RAW, exist_ok=True)
    with open(os.path.join(L.RAW, "reads.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print("follow-up done; transactions:", live.sent())


if __name__ == "__main__":
    main()
