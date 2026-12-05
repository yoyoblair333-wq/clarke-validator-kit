#!/usr/bin/env python3
"""After the run: save every transaction and the contract's records; build data/live/run.json.

    /tmp/glv/bin/python scripts/fetch_results.py

Writes data/live/txs/<job>.json.gz (full gen_getTransaction object), data/live/tx_table.csv (one row per job),
data/live/onchain.json (info, epoch(1..20), onion_epoch(1..3)) and data/live/run.json (the input of
js/verify.mjs live and scripts/analyze.py). Read-only; throttled like the runner (2.5 s per request).
"""
import base64, csv, gzip, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import run_studionet as rs  # noqa: E402  (installs the throttled, User-Agent-tagged transport)
from genlayer_py import create_account, create_client  # noqa: E402
from genlayer_py.abi import calldata  # noqa: E402
from genlayer_py.chains import studionet  # noqa: E402
from pqvrf import keys  # noqa: E402

TXS = os.path.join(rs.LIVE, "txs")


def plain(o):
    return json.loads(json.dumps(o, default=lambda x: x.hex() if isinstance(x, (bytes, bytearray)) else
                                 (int(x) if hasattr(x, "__int__") else str(x))))


def leader_result(t):
    lr = (t.get("consensus_data") or {}).get("leader_receipt") or [{}]
    lr = lr[0] if lr else {}
    res = lr.get("result") or {}
    raw = res.get("raw") or ""
    status = res.get("status")
    value, err = None, ""
    readable = (res.get("payload") or {}).get("readable") if isinstance(res.get("payload"), dict) else None
    if raw:
        b = base64.b64decode(raw)
        if status == "return":
            try:
                value = plain(calldata.decode(b[1:]))
            except Exception:
                value = json.loads(readable) if readable else None
        else:
            err = b[1:].decode("utf-8", "replace")
    if not err and status != "return" and readable:
        err = str(readable)
    return lr, status, value, err


def extract(job, rec, t):
    lr, status, value, err = leader_result(t)
    fa = (t.get("data") or {}).get("fee_accounting") or {}
    rep = fa.get("execution_fee_report") or {}
    pr = rep.get("proposalReceipt") or {}
    cd = (t.get("data") or {}).get("calldata") or ""
    cd = cd.get("base64", "") if isinstance(cd, dict) else cd
    cdb = base64.b64decode(cd) if cd else b""
    votes = (t.get("consensus_data") or {}).get("votes") or {}
    blob_path = os.path.join(rs.BLOBS, job.replace(":", "_") + ".json")
    blob = bytes.fromhex(json.load(open(blob_path))["blob_hex"]) if os.path.exists(blob_path) else b""
    return {
        "job": job, "kind": rec.get("kind"), "tx": rec.get("tx"), "expect": rec.get("expect", "accept"),
        "consensus_result": t.get("resultName") or t.get("result_name"),
        "tx_execution_result": t.get("txExecutionResultName"),
        "leader_result_status": status, "leader_error": err[:200],
        "votes_agree": sum(1 for v in votes.values() if v == "agree"),
        "votes_total_non_idle": sum(1 for v in votes.values() if v != "idle"),
        "leader_processing_time_ms": lr.get("processing_time"),
        "calldata_bytes": len(cdb), "blob_bytes": len(blob), "blob_in_calldata": bool(blob) and blob in cdb,
        "receipt_bytes": pr.get("receiptBytes"), "storage_fee_wei": (rep.get("chargeableExecution") or {}).get("storage"),
        "charged_wei": int(fa.get("primary_fee_spent") or 0) + int(fa.get("message_fee_consumed") or 0),
        "decided_wall_s": rec.get("decided_wall_s"),
    }, value


def main():
    os.makedirs(TXS, exist_ok=True)
    log = rs.load_log()
    c = create_client(chain=studionet, account=create_account(keys.sender_key_hex()))
    rows, values = [], {}
    for job in rs.plan():
        rec = log.get(job["job"])
        if not rec or not rec.get("tx"):
            continue
        path = os.path.join(TXS, job["job"].replace(":", "_") + ".json.gz")
        if os.path.exists(path):
            t = json.load(gzip.open(path))
        else:
            t = json.loads(json.dumps(dict(rs.retry(lambda: c.get_transaction(transaction_hash=rec["tx"]))), default=str))
            with gzip.open(path, "wt") as f:
                json.dump(t, f, sort_keys=True)
        row, val = extract(job["job"], rec, t)
        rows.append(row)
        values[job["job"]] = val
    with open(os.path.join(rs.LIVE, "tx_table.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    addr = json.load(open(rs.DEPLOY))["address"]
    rd = lambda fn, *a: plain(rs.retry(lambda: c.read_contract(address=addr, function_name=fn, args=list(a))))
    onc = {"address": addr, "info": rd("info"), "epochs": {}, "onion_epochs": {}}
    for e in range(1, rs.EPOCHS + 1):
        onc["epochs"][str(e)] = rd("epoch", e)
    for e in range(1, rs.ONION_N + 1):
        onc["onion_epochs"][str(e)] = rd("onion_epoch", e)
    json.dump({"returns": values, **onc}, open(os.path.join(rs.LIVE, "onchain.json"), "w"), indent=1, sort_keys=True)

    blob = lambda j: json.load(open(os.path.join(rs.BLOBS, j.replace(":", "_") + ".json")))
    run = {"network": "studionet", "chain_id": 61999, "contract": addr, "depth": rs.DEPTH, "k": rs.K,
           "register_blob_hex": blob("register")["blob_hex"],
           "genesis_entropy": onc["info"]["genesis_entropy"], "genesis_beacon_onchain": onc["epochs"]["1"]["beacon"],
           "epochs": [], "tampers": [], "onion": None}
    for e in range(1, rs.EPOCHS + 1):
        ep = onc["epochs"][str(e)]
        run["epochs"].append({"epoch": e, "blob_hex": blob("epoch:%d" % e)["blob_hex"], "committee_onchain": ep["committee"],
                              "beacon_onchain": ep["beacon"], "next_beacon_onchain": ep["next_beacon"],
                              "returned_committee": (values.get("epoch:%d" % e) or {}).get("committee")})
    for case, code in rs.TAMPERS:
        b = blob("tamper:" + case)
        run["tampers"].append({"case": case, "expected": code, "method": b["method"], "blob_hex": b["blob_hex"],
                               "epoch": rs.TAMPER_EPOCH, "beacon": onc["epochs"][str(rs.TAMPER_EPOCH)]["beacon"]})
    oreg = values.get("onion:register") or {}
    run["onion"] = {"register_blob_hex": blob("onion:register")["blob_hex"], "genesis_entropy": oreg.get("entropy"),
                    "genesis_beacon_onchain": onc["onion_epochs"]["1"]["beacon"],
                    "epochs": [{"epoch": e, "blob_hex": blob("onion:%d" % e)["blob_hex"],
                                "committee_onchain": onc["onion_epochs"][str(e)]["committee"]}
                               for e in range(1, rs.ONION_N + 1)]}
    json.dump(run, open(os.path.join(rs.LIVE, "run.json"), "w"), indent=0)
    print(len(rows), "transactions saved; run.json written")


if __name__ == "__main__":
    main()
