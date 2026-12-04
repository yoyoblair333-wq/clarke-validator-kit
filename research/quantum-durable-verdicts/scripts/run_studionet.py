#!/usr/bin/env python3
"""Deploy PQVerdictRegistry on studionet and run the study's 40 transactions.

    /tmp/glv/bin/python scripts/run_studionet.py            # run / resume every job
    /tmp/glv/bin/python scripts/run_studionet.py --dry-run  # list jobs and what is done

Resumable: every job is appended to data/tx_log.jsonl with its transaction hash as
soon as it is sent. A job with a logged hash is never sent again; if its outcome was
not recorded the runner polls that hash instead. Co-signature blobs are written to
data/cosigs/<job>.hex BEFORE sending, so a resumed run re-sends the same bytes and never
spends another LMS leaf. Budget: at most 100 transactions (BUDGET); this plan uses 40.
Rate: at most 25 requests per minute (one request every 2.5 s), User-Agent glkit-qdv/1.0.
Keys: qdv/keys.py (exclusive lock on keys.json.lock), never printed.
Needs genlayer-py 0.19.x (tested 0.19.2).
"""
import argparse, hashlib, json, os, sys, threading, time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import requests  # noqa: E402
from eth_account import Account  # noqa: E402
import genlayer_py.provider.provider as glprov  # noqa: E402
from genlayer_py import create_account, create_client  # noqa: E402
from genlayer_py.chains import studionet  # noqa: E402

from qdv import committee, keys, lms, receipt  # noqa: E402

DATA = os.path.join(ROOT, "data")
LOG = os.path.join(DATA, "tx_log.jsonl")
DEPLOY = os.path.join(DATA, "deployment.json")
COSIGS = os.path.join(DATA, "cosigs")
CONTRACT = os.path.join(ROOT, "contracts", "pq_verdict_registry.py")
BUDGET = 100
UA = "glkit-qdv/1.0 (GenLayer validator kit research; quantum-durable-verdicts)"
MIN_GAP = 2.5
_last = [0.0]
_lock = threading.Lock()
_real_post = requests.post


def _throttled_post(url, json=None, headers=None, **kw):
    with _lock:
        wait = _last[0] + MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
    h = dict(headers or {})
    h["User-Agent"] = UA
    return _real_post(url, json=json, headers=h, timeout=60, **kw)


glprov.requests.post = _throttled_post


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=6, wait=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:120], flush=True)
            time.sleep(wait * (2 ** i if ("32029" in str(e) or "rate" in str(e).lower()) else 1))


# ------------------------------------------------------------------ plan

LLM_CASES = [
    ("v-llm-1", "Did the courier deliver the parcel before the agreed deadline of 17:00 on 3 March?",
     "Delivery log: parcel #4471 scanned 'delivered' at 16:42 on 3 March, signed by recipient."),
    ("v-llm-2", "Did the seller ship the item that was described in the listing?",
     "Listing: blue ceramic mug, 350 ml. Buyer photo on arrival: green glass vase. Seller reply: 'sent the wrong box'."),
    ("v-llm-3", "Was the API uptime at or above the 99.9% promised in the service agreement for October?",
     "Monitoring export for October: 44,640 minutes in month, 31 minutes of downtime recorded."),
]
DET = [f"v-{i:02d}" for i in range(1, 15)]


def plan():
    jobs = [{"job": "deploy", "kind": "deploy"}]
    for vid, q, ev in LLM_CASES:
        jobs.append({"job": f"decide:{vid}", "kind": "decide", "vid": vid, "q": q, "ev": ev})
    for i, vid in enumerate(DET):
        jobs.append({"job": f"record:{vid}", "kind": "record", "vid": vid,
                     "outcome": ["UPHELD", "REJECTED", "REFUND", "PAY"][i % 4],
                     "q": f"Escrow dispute {vid}: should the escrow release to the payee?",
                     "detail": f"deterministic test verdict {i + 1} of {len(DET)}"})
    for vid, _, _ in LLM_CASES:
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "vid": vid, "signers": [0, 1, 2]})
    for vid in DET[0:4]:
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "vid": vid, "signers": [0, 1]})
    for vid in DET[4:8]:
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "vid": vid, "signers": [0, 1, 2]})
    # negative cases: each must be rejected by the contract
    jobs.append({"job": "neg-below-threshold:v-09", "kind": "attach", "vid": "v-09", "signers": [0],
                 "expect": "reject"})
    jobs.append({"job": "neg-tampered-sig:v-10", "kind": "attach", "vid": "v-10", "signers": [0, 1],
                 "tamper": "flip-sig", "expect": "reject"})
    jobs.append({"job": "neg-wrong-body:v-10", "kind": "attach", "vid": "v-10", "signers": [0, 2],
                 "tamper": "sign-other-body:v-11", "expect": "reject"})
    jobs.append({"job": "neg-outsider-key:v-10", "kind": "attach", "vid": "v-10", "signers": [0, 2],
                 "tamper": "outsider-as-2", "expect": "reject"})
    jobs.append({"job": "neg-leaf-reuse:v-11", "kind": "attach", "vid": "v-11", "signers": [0, 1],
                 "tamper": "reuse-leaf-of:v-01", "expect": "reject"})
    for vid in ("v-09", "v-10", "v-11"):
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "vid": vid, "signers": [1, 2]})
    for vid in DET[11:14]:
        jobs.append({"job": f"anchor:{vid}", "kind": "anchor", "vid": vid, "signers": [0, 1, 2]})
    return jobs


# ------------------------------------------------------------------ helpers

def load_log():
    out = {}
    if os.path.exists(LOG):
        for line in open(LOG):
            r = json.loads(line)
            out.setdefault(r["job"], {}).update(r)
    return out


def append_log(rec):
    with open(LOG, "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def receipt_status(c, h):
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=6000, retries=100)))
    return r


def summarize(r):
    out = {"status": str(r.get("status_name") or r.get("status")),
           "result_name": str(r.get("result_name")),
           "tx_execution_result_name": str(r.get("tx_execution_result_name"))}
    return out


def body_of(c, addr, vid):
    return dict(retry(lambda: c.read_contract(address=addr, function_name="body", args=[vid])))


def plain(o):
    """Calldata dicts come back with int-like values; normalise to plain JSON types."""
    return json.loads(json.dumps(o, default=lambda x: int(x) if hasattr(x, "__int__") else str(x)))


def build_cosigs(job, c, addr, signers, pubs, outsider):
    path = os.path.join(COSIGS, job["job"].replace(":", "_") + ".hex")
    if os.path.exists(path):
        return open(path).read().strip(), json.load(open(path + ".json"))
    vid = job["vid"]
    body = plain(body_of(c, addr, vid))
    tamper = job.get("tamper", "")
    sign_body = body
    if tamper.startswith("sign-other-body:"):
        sign_body = plain(body_of(c, addr, tamper.split(":", 1)[1]))
    cos = []
    for idx in job["signers"]:
        key = signers[idx]
        if tamper == "outsider-as-2" and idx == 2:
            opub = outsider.public_key()
            sig = outsider.sign(receipt.signed_message(sign_body))
            cos.append({"index": 2, "pub": opub.hex(), "proof": receipt.merkle_proof(pubs, 2), "sig": sig.hex()})
            continue
        if tamper.startswith("reuse-leaf-of:") and idx == 0:
            # simulate a state rollback: sign with the leaf this key already used elsewhere
            prior = json.load(open(os.path.join(COSIGS, "attach_" + tamper.split(":", 1)[1] + ".hex.json")))
            q_old = [s["q"] for s in prior["signers"] if s["index"] == 0][0]
            clone = lms.LmsPrivateKey(key.lp.typecode, key.op.typecode, key.I, key.seed, q=q_old)
            sig = clone.sign(receipt.signed_message(sign_body))
            cos.append({"index": 0, "pub": pubs[0].hex(), "proof": receipt.merkle_proof(pubs, 0), "sig": sig.hex()})
            continue
        cos.append(receipt.cosign(key, idx, pubs, sign_body))
    if tamper == "flip-sig":
        s = bytearray(bytes.fromhex(cos[1]["sig"]))
        s[200] ^= 0x01                              # inside the LM-OTS chain values
        cos[1]["sig"] = s.hex()
    blob = receipt.encode_cosigs(cos)
    meta = {"vid": vid, "body": body, "signed_body": sign_body, "tamper": tamper,
            "cosigs": cos, "signers": [{"index": x["index"], "q": lms.lms_sig_q(bytes.fromhex(x["sig"]))}
                                       for x in cos],
            "blob_bytes": len(blob) // 2, "blob_sha256": hashlib.sha256(bytes.fromhex(blob)).hexdigest()}
    with open(path + ".json", "w") as f:
        json.dump(meta, f, indent=1)
    with open(path, "w") as f:
        f.write(blob)
    return blob, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    os.makedirs(COSIGS, exist_ok=True)
    jobs = plan()
    log = load_log()
    sent = sum(1 for r in log.values() if r.get("tx"))
    print(f"{len(jobs)} jobs, {sent} already sent, budget {BUDGET}", flush=True)
    if a.dry_run:
        for j in jobs:
            print(j["job"], (log.get(j["job"]) or {}).get("result_name", "-"))
        return
    if len(jobs) > BUDGET:
        raise SystemExit("plan exceeds budget")
    signers, pubs, root, outsider = committee.load(with_outsider=True)
    acct = create_account(keys.get_or_create("qdv-sender", lambda: Account.create().key.hex()))
    c = create_client(chain=studionet, account=acct)
    if not os.path.exists(DEPLOY):
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80], flush=True)
    addr = json.load(open(DEPLOY))["address"] if os.path.exists(DEPLOY) else None
    for job in jobs:
        rec = log.get(job["job"], {})
        if rec.get("result_name"):
            continue
        t0 = time.time()
        if not rec.get("tx"):
            fees = c.estimate_transaction_fees()
            if job["kind"] == "deploy":
                src = open(CONTRACT).read()
                h = retry(lambda: c.deploy_contract(code=src, args=[root, committee.THRESHOLD, committee.SIZE],
                                                    fees=fees), tries=2)
                extra = {"source_sha256": hashlib.sha256(src.encode()).hexdigest()}
            elif job["kind"] == "decide":
                h = retry(lambda: c.write_contract(address=addr, function_name="decide",
                                                   args=[job["vid"], job["q"], job["ev"]], fees=fees), tries=2)
                extra = {}
            elif job["kind"] == "record":
                h = retry(lambda: c.write_contract(address=addr, function_name="record",
                                                   args=[job["vid"], job["outcome"], job["q"], job["detail"]],
                                                   fees=fees), tries=2)
                extra = {}
            elif job["kind"] == "attach":
                blob, meta = build_cosigs(job, c, addr, signers, pubs, outsider)
                h = retry(lambda: c.write_contract(address=addr, function_name="attach",
                                                   args=[job["vid"], blob], fees=fees), tries=2)
                extra = {"blob_bytes": meta["blob_bytes"], "blob_sha256": meta["blob_sha256"],
                         "n_cosigs": len(meta["cosigs"]), "tamper": meta["tamper"]}
            elif job["kind"] == "anchor":
                blob, meta = build_cosigs(job, c, addr, signers, pubs, outsider)
                h = retry(lambda: c.write_contract(address=addr, function_name="anchor",
                                                   args=[job["vid"], meta["blob_sha256"], meta["blob_bytes"]],
                                                   fees=fees), tries=2)
                extra = {"blob_bytes": meta["blob_bytes"], "blob_sha256": meta["blob_sha256"],
                         "n_cosigs": len(meta["cosigs"])}
            h = h if isinstance(h, str) else h.hex()
            rec = {"job": job["job"], "kind": job["kind"], "vid": job.get("vid"), "tx": h, "sent_at": now(),
                   "expect": job.get("expect", "accept"), **extra}
            append_log(rec)
        r = receipt_status(c, rec["tx"])
        out = {"job": job["job"], **summarize(r), "decided_wall_s": round(time.time() - t0, 1)}
        if job["kind"] == "deploy":
            addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
            json.dump({"address": addr, "deploy_tx": rec["tx"], "at": now(), "committee_root": root,
                       "source_sha256": rec.get("source_sha256")}, open(DEPLOY, "w"), indent=1)
        append_log(out)
        print(f"{job['job']}: {out['result_name']} / {out['tx_execution_result_name']} "
              f"({out['decided_wall_s']}s)", flush=True)


if __name__ == "__main__":
    main()
