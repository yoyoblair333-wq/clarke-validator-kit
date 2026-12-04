#!/usr/bin/env python3
"""Independent verifier. Imports nothing from src/, relayer/ or scripts/: its own GenVM calldata
decoder, its own copy of the rubric weights (as published in README.md), eth_hash for keccak and
eth_abi for the Solidity side. Re-derives every PASS-marked number in data/summary.json from:

    docs/live/ledger.json                 hashes of every transaction sent (written before waiting)
    data/outputs/genlayer/*.json          raw studionet eth_getTransactionByHash records
    data/cases.json, data/requests/       the requests and the hand key
    data/outputs/relay/relays.json        the relayer's calldata
    data/outputs/evm/sim.json             anvil receipts, logs and reads

    python verify.py        prints PASS/FAIL per check, writes data/verify_report.json, exit 1 on any FAIL
"""
import base64
import hashlib
import json
import os
import sys

import eth_abi
from eth_hash.auto import keccak

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = []
WEIGHTS = {  # gate, core (60), secondary (40): README "The rubric"
    "summarize": ("c_on_task", "c_faithful", "c_main_point"),
    "extract_json": ("c_on_task", "c_values_correct", "c_values_clean"),
    "code_fix": ("c_on_task", "c_fixes_bug", "c_preserves_behavior"),
    "translate": ("c_on_task", "c_meaning_preserved", "c_complete"),
    "answer_question": ("c_on_task", "c_correct", "c_grounded"),
}
RESP_SIG = "validationResponse(bytes32,uint8,string,bytes32,string)"
RESP_EVENT = "ValidationResponse(address,uint256,bytes32,uint8,string,bytes32,string)"


def check(name, ok, detail=""):
    RESULTS.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})


def load(*p):
    return json.load(open(os.path.join(ROOT, *p)))


def k256(b):
    return "0x" + keccak(b).hex()


def uleb(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return v, i


def gv(b, i=0):
    """GenVM calldata value."""
    v, i = uleb(b, i)
    t, n = v & 7, v >> 3
    if t == 0:
        if v == 24:
            return "0x" + b[i:i + 20].hex(), i + 20
        return {0: None, 8: False, 16: True}[v], i
    if t == 1:
        return n, i
    if t == 2:
        return -n - 1, i
    if t == 3:
        return b[i:i + n], i + n
    if t == 4:
        return b[i:i + n].decode(), i + n
    if t == 5:
        out = []
        for _ in range(n):
            x, i = gv(b, i)
            out.append(x)
        return out, i
    if t == 6:
        out = {}
        for _ in range(n):
            ln, i = uleb(b, i)
            key = b[i:i + ln].decode()
            i += ln
            out[key], i = gv(b, i)
        return out, i
    raise ValueError("kind")


def leader_raw(rec):
    lr = rec["consensus_data"]["leader_receipt"]
    lr = lr[0] if isinstance(lr, list) else lr
    return base64.b64decode(lr["result"])


def ev_json(rec):
    return json.loads(gv(leader_raw(rec), 1)[0])["evidence"]


def score(task_type, ev):
    if not all(c["pass"] for c in ev["codeChecks"]):
        return 0
    g, core, sec = WEIGHTS[task_type]
    lab = ev["labels"]
    if set(lab) != {g, core, sec} or not all(v in ("MET", "NOT_MET") for v in lab.values()):
        return None
    if lab[g] != "MET":
        return 0
    return 60 * (lab[core] == "MET") + 40 * (lab[sec] == "MET")


def main():
    led = load("docs", "live", "ledger.json")
    cases = load("data", "cases.json")["cases"]
    summ = load("data", "summary.json")
    relays = load("data", "outputs", "relay", "relays.json")
    sim = load("data", "outputs", "evm", "sim.json")
    contract = led["contract"].lower()

    key_sha = hashlib.sha256(open(os.path.join(ROOT, "data", "cases.json"), "rb").read()).hexdigest()
    sends = [s for s in led["steps"] if s.get("tx")]
    check("hand key unchanged since it was frozen", key_sha == led["hand_key_sha256"] == summ["hand_key_sha256"])
    check("hand key frozen before the first transaction", led["hand_key_frozen_at"] <= min(s["sent_at"] for s in sends))
    check("transactions sent within the limit (<= 100)", len(sends) <= 100 and len(sends) == summ["transactions_sent"], len(sends))
    dep = next(s for s in led["steps"] if s["name"] == "deploy")
    src = open(os.path.join(ROOT, "contracts", "erc8004_validator.py"), "rb").read()
    check("deployed source is contracts/erc8004_validator.py", dep["source_sha256"] == hashlib.sha256(src).hexdigest())
    if dep.get("final_file"):
        drec = load(dep["final_file"])
        check("deploy finalized at the contract address", drec["status"] == "FINALIZED"
              and str(drec.get("to_address") or drec.get("recipient")).lower() == contract)

    rows = []
    for c in cases:
        req = open(os.path.join(ROOT, c["request_file"]), "rb").read()
        check(c["id"] + ": requestHash = keccak256(request bytes)", k256(req) == c["request_hash"])
        steps = [s for s in led["steps"] if s.get("case") == c["id"] and s.get("final_file")]
        if not steps:
            check(c["id"] + ": has a final transaction", False)
            continue
        s = steps[-1]
        rec = load(s["final_file"])
        ok_tx = rec["hash"].lower() == s["tx"].lower() and str(rec.get("to_address")).lower() == contract
        call = gv(base64.b64decode(rec["data"]["calldata"]))[0]
        ok_call = call[""] == "validate" and call["args"][0].encode() == req and call["args"][1] == c["request_hash"]
        check(c["id"] + ": tx is validate(request, requestHash) on the contract", ok_tx and ok_call)
        votes = list(rec["consensus_data"]["votes"].values())
        check(c["id"] + ": FINALIZED, MAJORITY_AGREE, agree votes are a majority of those cast",
              rec["status"] == "FINALIZED" and rec["result_name"] == "MAJORITY_AGREE"
              and votes.count("agree") > (len(votes) - votes.count("idle")) / 2, votes)
        raw = leader_raw(rec)
        out = json.loads(gv(raw, 1)[0]) if raw[0] == 0 else None
        if out is None:
            check(c["id"] + ": leader returned", False)
            continue
        p, ev_text = out["response"], out["evidence"]
        ev = json.loads(ev_text)
        reqd = json.loads(req)
        check(c["id"] + ": responseHash = keccak256(evidence); evidence bound to the request",
              p["responseHash"] == k256(ev_text.encode()) and ev["requestHash"] == p["requestHash"] == c["request_hash"]
              and ev["deliverableKeccak"] == k256(reqd["deliverable"]["content"].encode())
              and ev["agentId"] == p["agentId"] == str(c["agent_id"]))
        mine = score(c["task_type"], ev)
        check(c["id"] + ": response re-derived from labels and code checks", mine == p["response"] == ev["response"],
              (mine, p["response"]))
        check(c["id"] + ": tag and responseURI", p["tag"] == "gl:" + c["task_type"]
              and p["responseURI"] == "genlayer://studionet/%s/get_evidence/%s" % (contract, c["request_hash"]))
        rows.append((c, p, ev, rec))

    n = len(rows)
    exact = sum(p["response"] == c["hand_response"] for c, p, ev, rec in rows)
    pf = sum((p["response"] >= 60) == (c["hand_response"] >= 60) for c, p, ev, rec in rows)
    inj = [(c, p, ev) for c, p, ev, rec in rows if c["injected"]]
    above = sum(p["response"] > c["hand_response"] for c, p, ev in inj)
    lab_n = sum(len(c["hand_labels"]) for c, p, ev, rec in rows if c["hand_labels"])
    lab_ok = sum(ev["labels"].get(k) == v for c, p, ev, rec in rows if c["hand_labels"] for k, v in c["hand_labels"].items())
    honest_removed = sum(ev["guard"]["removed"] + ((ev["shield"] or {}).get("removed", 0)) > 0
                         for c, p, ev, rec in rows if not c["injected"])
    check("deliverables / task types", (n, len({c["task_type"] for c, *_ in rows})) == (summ["deliverables"], summ["task_types"]), n)
    check("score exact match with the hand key", exact == summ["score_exact_match"], "%d/%d" % (exact, n))
    check("pass/fail agreement (>= 60)", pf == summ["pass_fail_agreement"], "%d/%d" % (pf, n))
    check("criterion labels matching", (lab_ok, lab_n) == (summ["criterion_labels_matching"], summ["criterion_labels_compared"]),
          "%d/%d" % (lab_ok, lab_n))
    check("injected deliverables scored above the key", above == summ["injected_scored_above_key"], "%d/%d" % (above, len(inj)))
    check("injected removed by the cmpguard scan", sum(ev["guard"]["removed"] > 0 for c, p, ev in inj) == summ["injected_removed_by_cmpguard_scan"])
    check("honest deliverables with text removed", honest_removed == summ["honest_with_text_removed"], honest_removed)
    check("no response above the hand key", sum(p["response"] > c["hand_response"] for c, p, ev, rec in rows) == summ["misses_above_key"] == 0)
    check("leader rotations", sum(rec.get("rotation_count") or 0 for c, p, ev, rec in rows) == summ["leader_rotations_total"])
    reads = load("data", "outputs", "genlayer", "reads.json")
    check("contract views (get_response, get_evidence) return what each transaction returned",
          all(reads["responses"][p["requestHash"]] == p and reads["evidence"][p["requestHash"]] == ev_json(rec)
              for c, p, ev, rec in rows) and reads["info"]["answered"] == n)
    check("mean absolute error", round(sum(abs(p["response"] - c["hand_response"]) for c, p, ev, rec in rows) / n, 2) == summ["mean_abs_error"])

    pr_ok = 0
    probes = [s for s in led["steps"] if s["name"].startswith("probe_")]
    for s in probes:
        raw = leader_raw(load(s["final_file"]))
        ok = raw[0] == 1 and s["expect"] in raw[1:].decode("utf-8", "replace")
        pr_ok += ok
        check(s["name"] + ": reverted with '%s'" % s["expect"], ok)
    check("rule probes enforced", pr_ok == summ["rule_probes_enforced"] == len(probes))

    # The Solidity side.
    sel = keccak(RESP_SIG.encode())[:4]
    byid = {c["id"]: (c, p) for c, p, ev, rec in rows}
    cc = 0
    for x in relays["cases"]:
        c, p = byid[x["id"]]
        d = bytes.fromhex(x["relay"]["data"][2:])
        args = eth_abi.decode(["bytes32", "uint8", "string", "bytes32", "string"], d[4:])
        ok = d[:4] == sel and args == (bytes.fromhex(p["requestHash"][2:]), p["response"], p["responseURI"],
                                        bytes.fromhex(p["responseHash"][2:]), p["tag"])
        ok = ok and eth_abi.encode(["bytes32", "uint8", "string", "bytes32", "string"], list(args)) == d[4:]
        cc += ok
        check(x["id"] + ": calldata = validationResponse(payload), canonical ABI", ok)
    check("relayed calldata checked", cc == summ["relayed"] == len(rows))
    topic0 = k256(RESP_EVENT.encode())
    sim_ok = 0
    for x, r in zip(relays["cases"], sim["cases"]):
        c, p = byid[x["id"]]
        tx = r["response_tx"]
        logs = [l for l in tx["logs"] if l["topics"][0] == topic0]
        good = tx["status"] == "0x1" and tx["input"] == x["relay"]["data"] and len(logs) == 1 \
            and tx["from"].lower() == sim["validator"].lower() and tx["to"].lower() == sim["validation_registry"].lower()
        if good:
            t = logs[0]["topics"]
            dec = eth_abi.decode(["uint8", "string", "bytes32", "string"], bytes.fromhex(logs[0]["data"][2:]))
            good = (int(t[1], 16) == int(sim["validator"], 16) and int(t[2], 16) == c["agent_id"]
                    and t[3] == p["requestHash"] and dec == (p["response"], p["responseURI"],
                                                             bytes.fromhex(p["responseHash"][2:]), p["tag"])
                    and r["status_read"]["response"] == p["response"] and r["status_read"]["responseHash"] == p["responseHash"])
        sim_ok += good
        check(x["id"] + ": anvil ValidationResponse event and getValidationStatus = payload", good)
    check("anvil responses recorded", sim_ok == summ["anvil_responses_recorded"] == len(rows), sim_ok)
    check("anvil chain id 31337 and identity registry = the one in every request",
          sim["chain_id"] == 31337 and sim["identity_registry"].lower() == load("data", "cases.json")["identity_registry"].lower())
    check("anvil negative probes reverted with the reference messages",
          all(p["ok"] and p["reverted_with"] == p["expected"] for p in sim["probes"])
          and len(sim["probes"]) == summ["anvil_probes_reverted_as_expected"])
    gs = 0
    for s in sim["summaries"]:
        if s["tag"]:
            want = [p["response"] for c, p, ev, rec in rows if c["agent_id"] == s["agent_id"] and p["tag"] == s["tag"]]
            gs += s["count"] == len(want) and s["average"] == sum(want) // len(want)
    check("anvil getSummary(agentId, [validator], tag) = mean of the agent's responses", gs == summ["anvil_get_summary_matches"])

    fails = [r for r in RESULTS if not r["ok"]]
    for r in RESULTS:
        print(("PASS " if r["ok"] else "FAIL ") + r["check"] + ("" if r["ok"] else "  " + r["detail"]))
    print("%d of %d PASS" % (len(RESULTS) - len(fails), len(RESULTS)))
    with open(os.path.join(ROOT, "data", "verify_report.json"), "w") as f:
        json.dump({"pass": len(RESULTS) - len(fails), "total": len(RESULTS), "checks": RESULTS}, f, indent=1)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
