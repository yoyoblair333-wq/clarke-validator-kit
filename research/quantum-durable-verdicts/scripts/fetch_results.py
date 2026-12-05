#!/usr/bin/env python3
"""After the run: save every transaction (gzip JSON) and the contract's stored records.

    /tmp/glv/bin/python scripts/fetch_results.py

Writes data/txs/<job>.json.gz (full gen_getTransaction object), data/tx_table.csv (one
row per job), data/onchain_records.json and data/reuse_test/onchain_records.json
(get(verdict_id) for every verdict, info(), for each of the two deployments).
Read-only; throttled to one request per 2.5 s with the study's User-Agent.
"""
import base64, csv, gzip, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import run_studionet as rs  # noqa: E402  (installs the throttled, User-Agent-tagged transport)
from genlayer_py import create_account, create_client  # noqa: E402
from qdv import keys  # noqa: E402
from genlayer_py.chains import studionet  # noqa: E402

TXS = os.path.join(rs.DATA, "txs")


def extract(job, rec, t):
    lr = (t.get("consensus_data") or {}).get("leader_receipt") or [{}]
    lr = lr[0] if lr else {}
    gv = lr.get("genvm_result") or {}
    fa = (t.get("data") or {}).get("fee_accounting") or {}
    rep = fa.get("execution_fee_report") or {}
    pr = rep.get("proposalReceipt") or {}
    cd = (t.get("data") or {}).get("calldata") or ""
    cd = cd if isinstance(cd, str) else (cd.get("base64") or "")   # the SDK leaves undecodable calldata as base64
    votes = (t.get("consensus_data") or {}).get("votes") or {}
    result = lr.get("result") or {}
    err = ""
    if result.get("status") != "return":
        raw = result.get("raw") or ""
        try:
            err = base64.b64decode(raw)[1:].decode("utf-8", "replace")
        except Exception:
            err = str(raw)
    return {
        "job": job, "contract": rec.get("contract"), "kind": rec.get("kind"), "vid": rec.get("vid"), "tx": rec.get("tx"),
        "expect": rec.get("expect", "accept"),
        "consensus_result": t.get("resultName") or t.get("result_name"),
        "tx_execution_result": t.get("txExecutionResultName"),
        "leader_execution_result": lr.get("execution_result"),
        "leader_result_status": result.get("status"),
        "leader_error": (err or gv.get("error_code") or "")[:200],
        "votes_agree": sum(1 for v in votes.values() if v == "agree"),
        "votes_total_non_idle": sum(1 for v in votes.values() if v != "idle"),
        "leader_processing_time_ms": lr.get("processing_time"),
        "calldata_bytes": len(base64.b64decode(cd)) if cd else 0,
        "cosig_blob_bytes": rec.get("blob_bytes", 0), "n_cosigs": rec.get("n_cosigs", 0),
        "receipt_bytes": pr.get("receiptBytes"), "proposal_receipt_fee_wei": pr.get("fee"),
        "primary_fee_spent_wei": fa.get("primary_fee_spent"),
        "storage_fee_wei": (rep.get("chargeableExecution") or {}).get("storage"),
        "charged_wei": (int(fa.get("primary_fee_spent") or 0) + int(fa.get("message_fee_consumed") or 0)),
        "decided_wall_s": rec.get("decided_wall_s"),
    }


def main():
    os.makedirs(TXS, exist_ok=True)
    log = rs.load_log()
    acct = create_account(keys.get_or_create("qdv-sender", lambda: None))   # reads need an account object
    c = create_client(chain=studionet, account=acct)
    rows = []
    for job in rs.plan():
        rec = log.get(job["job"])
        if not rec or not rec.get("tx"):
            continue
        path = os.path.join(TXS, job["job"].replace(":", "_") + ".json.gz")
        if os.path.exists(path):
            t = json.load(gzip.open(path))
        else:
            t = json.loads(json.dumps(dict(rs.retry(lambda: c.get_transaction(transaction_hash=rec["tx"]))),
                                      default=str))
            with gzip.open(path, "wt") as f:
                json.dump(t, f, sort_keys=True)
        rows.append(extract(job["job"], rec, t))
    with open(os.path.join(rs.DATA, "tx_table.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    for name, vids, out in (("production", [v for v, _, _ in rs.LLM_CASES] + rs.DET, "onchain_records.json"),
                            ("reusetest", rs.RT, os.path.join("reuse_test", "onchain_records.json"))):
        addr = json.load(open(rs.DEPLOYS[name]))["address"]
        recs = {"address": addr, "committee": name,
                "info": rs.plain(rs.retry(lambda: c.read_contract(address=addr, function_name="info"))),
                "verdicts": {}}
        for vid in vids:
            recs["verdicts"][vid] = rs.plain(rs.retry(lambda: c.read_contract(address=addr, function_name="get",
                                                                             args=[vid])))
        json.dump(recs, open(os.path.join(rs.DATA, out), "w"), indent=1, sort_keys=True)
    print(len(rows), "transactions saved; records read from both deployments")


if __name__ == "__main__":
    main()
