"""Second, offline derivation of the live results: re-execute every recorded studionet transaction, in
chain order, with its recorded sender and arguments, against the SAME contract file under the CPython
SDK shim (tests/gl_shim.py). Compare each outcome and the final registry state with what studionet
reported (data/live/reads.json). Writes data/crosscheck_offline.json. No network.

    python3 scripts/crosscheck_offline.py      exit 0 = studionet and the offline re-execution agree
"""
import base64
import gzip
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import gl_shim  # noqa: E402

D = os.path.join(ROOT, "data")


def live_code(tx):
    lr = (tx.get("consensus_data") or {}).get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else (lr or {})
    if lr.get("execution_result") == "SUCCESS":
        return "ok"
    res = lr.get("result")
    raw = base64.b64decode(res).decode("utf-8", "replace") if isinstance(res, str) else json.dumps(res)
    m = re.search(r"PQREG (E_[A-Z_]+)", raw)
    return m.group(1) if m else "?"


def main():
    run = json.load(open(os.path.join(D, "live", "run.json")))
    reads = json.load(open(os.path.join(D, "live", "reads.json")))
    txs = {}
    with gzip.open(os.path.join(D, "live", "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            r = json.loads(line)
            txs[r["step"]] = r["tx"]
    order = sorted(run["steps"], key=lambda n: txs[n]["created_at"])
    ns = gl_shim.load_contract(os.path.join(ROOT, "contracts", "pq_key_registry.py"))
    h = None
    rows = []
    for name in order:
        s, tx = run["steps"][name], txs[name]
        sender = (tx.get("from_address") or tx.get("sender")).lower()
        gl_shim.gl.message_raw["datetime"] = tx["created_at"][:19] + ".000Z"
        if name == "S00_deploy":
            h = gl_shim.Harness(ns, sender, s["args"][0], registry=run["contract"], chain_id=run["chain_id"])
            got = "ok"
        else:
            try:
                h.call(sender, s["method"], *s["args"])
                got = "ok"
            except gl_shim.UserError as e:
                got = re.search(r"PQREG (E_[A-Z_]+)", str(e)).group(1)
        rows.append({"step": name, "live": live_code(tx), "offline": got, "agree": got == live_code(tx)})
    off_status = h.view("status")
    off_store = h.view("storage_report")
    live_status, live_store = reads["status"], reads["storage_report"]
    cmp = {
        "outcomes_agree": sum(r["agree"] for r in rows), "outcomes_total": len(rows),
        "log_head": {"live": live_status["log_head"], "offline": off_status["log_head"]},
        "actions": {"live": live_status["actions"], "offline": off_status["actions"]},
        "by_status": {"live": live_status["by_status"], "offline": off_status["by_status"]},
        "storage_total_bytes": {"live": sum(live_store[m]["bytes"] for m in ("validators", "keys", "lms_used")),
                                "offline": sum(off_store[m]["bytes"] for m in ("validators", "keys", "lms_used"))},
        "storage_by_map": {m: {"live": live_store[m], "offline": off_store[m]} for m in ("validators", "keys", "lms_used")},
        "per_key_stored_bytes": {k[:16]: {"live": live_store["per_key"][k]["stored_bytes"],
                                          "offline": off_store["per_key"].get(k, {}).get("stored_bytes")}
                                 for k in live_store["per_key"]},
    }
    agree = (cmp["outcomes_agree"] == cmp["outcomes_total"] and cmp["log_head"]["live"] == cmp["log_head"]["offline"]
             and cmp["actions"]["live"] == cmp["actions"]["offline"] and cmp["by_status"]["live"] == cmp["by_status"]["offline"]
             and cmp["storage_total_bytes"]["live"] == cmp["storage_total_bytes"]["offline"]
             and all(v["live"] == v["offline"] for v in cmp["per_key_stored_bytes"].values()))
    cmp["all_agree"] = agree
    cmp["rows"] = rows
    json.dump(cmp, open(os.path.join(D, "crosscheck_offline.json"), "w"), indent=1, sort_keys=True)
    print("offline re-execution: outcomes %d/%d agree, storage live %d vs offline %d bytes, log_head %s -> %s" % (
        cmp["outcomes_agree"], cmp["outcomes_total"], cmp["storage_total_bytes"]["live"], cmp["storage_total_bytes"]["offline"],
        "same" if cmp["log_head"]["live"] == cmp["log_head"]["offline"] else "DIFFERENT", "AGREE" if agree else "DISAGREE"))
    return 0 if agree else 1


if __name__ == "__main__":
    sys.exit(main())
