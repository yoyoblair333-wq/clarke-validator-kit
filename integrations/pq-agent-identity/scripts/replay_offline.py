#!/usr/bin/env python3
"""Cross-check B: replay the exact live transaction arguments (data/live/plan.json + the evidence
the runner sent) through the BUILT contract on the CPython gl shim, in the live anchor order, and
compare every anchor record and dispute record with what studionet's registry stored.

The model is the one thing the shim cannot reproduce: for each court case the shim's "model"
returns the labels the live validators agreed on, so this checks everything AROUND the model
(signature checks, leaf states, phase rules, code verdicts, glshield digests, cmpguard removals,
the verdict computed from the labels). Fields that depend on the real chain clock or sender
("at", "sender") are excluded. Output: data/replay_offline.json.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import gl_shim  # noqa: E402

SKIP = {"at", "sender"}


def main():
    led = json.load(open(os.path.join(ROOT, "data", "live", "ledger.json")))
    plan = json.load(open(os.path.join(ROOT, "data", "live", "plan.json")))
    reads = json.load(open(os.path.join(ROOT, "data", "outputs", "genlayer", "reads.json")))
    live_anchors = [json.loads(a) for a in reads["anchors"]]
    live_disputes = {json.loads(d)["anchor"]: json.loads(d) for d in reads["disputes"]}
    dep = next(s for s in led["steps"] if s["name"] == "deploy")
    calls = {}
    for s in led["steps"]:
        if s["name"] == "deploy" or not s.get("tx"):
            continue
        v = json.loads(s["decoded"]["value"])
        args = plan["steps"][s["name"]]["args"]
        if s["method"] == "file_dispute":
            args = s.get("sent_args") or args
        calls[v["anchor"]] = (s["name"], s["method"], args)
    for a in live_anchors:                       # an unledgered duplicate inclusion: identical signed args
        if a["anchor"] not in calls and a.get("op") == "register_binding":
            name = next(k for k, p in plan["steps"].items() if p["method"] == "register_binding"
                        and p["meta"].get("binding_id") == a["binding_id"] and not p["meta"].get("replay_of"))
            calls[a["anchor"]] = (name + "(duplicate)", "register_binding", plan["steps"][name]["args"])
    h = gl_shim.Harness(led["contract"].lower(), "studionet", plan["ctx"]["agent_registry"], dep["agents_json"],
                        led["sender"].lower())
    labels_by_anchor = {k: d.get("labels") for k, d in live_disputes.items()}
    cur = {"anchor": None}
    gl_shim.LLM["fn"] = lambda prompt: labels_by_anchor[cur["anchor"]]
    from pqagent import scenario as S
    sent = {}
    out = {"records": 0, "records_equal": 0, "diffs": []}
    for n in range(len(live_anchors)):
        name, method, args = calls[n]
        cur["anchor"] = n
        if method == "file_dispute" and isinstance(args[2], dict):
            args = S.resolve(args, lambda sid: sent[sid])
        res = json.loads(h.call(method, args))
        sent[name] = res["anchor"]
        mine = json.loads(h.c.anchors[n])
        live = live_anchors[n]
        if method == "file_dispute":
            mine = json.loads(h.c.disputes[res["dispute_id"]])
            live = live_disputes[n]
        a = {k: v for k, v in mine.items() if k not in SKIP}
        b = {k: v for k, v in live.items() if k not in SKIP}
        out["records"] += 1
        if a == b:
            out["records_equal"] += 1
        else:
            out["diffs"].append({"anchor": n, "step": name, "keys": sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))})
    ercs = {}
    for k, v in reads["erc8004"].items():
        gl_shim._Msg.contract_address = gl_shim._Addr(led["contract"].lower())
        ercs[k] = json.loads(h.c.erc8004_status(int(k)))["status"] == json.loads(v)["status"]
    out["erc8004_status_equal"] = sum(ercs.values())
    out["llm_calls_offline"] = gl_shim.LLM["calls"]
    with open(os.path.join(ROOT, "data", "replay_offline.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print("offline replay: %d of %d records equal; erc8004 status equal %d of %d"
          % (out["records_equal"], out["records"], out["erc8004_status_equal"], len(ercs)))
    return 0 if out["records_equal"] == out["records"] else 1


if __name__ == "__main__":
    sys.exit(main())
