#!/usr/bin/env python3
"""Deploy PQVerdictRegistry (receipt format v2) on studionet and run the study's 43 transactions.

    /tmp/glv/bin/python scripts/run_studionet.py            # run / resume every job
    /tmp/glv/bin/python scripts/run_studionet.py --dry-run  # list jobs and what is done

Two deployments of the same contract source:
  production  committee qdv-v2-lms-0..2 (2 of 3): 38 transactions. Its negative cases use
              the outsider key, a tampered or misdirected signature, or one key claimed
              twice; none of them publishes two signatures from one leaf of a production key.
  reusetest   a one-key TEST committee (qdv-v2-reusetest-lms-0): 5 transactions. The
              leaf-reuse negative burns one leaf of this test key on purpose.

Resumable: every job is appended to data/tx_log.jsonl with its transaction hash as
soon as it is sent. A job with a logged hash is never sent again; if its outcome was
not recorded the runner polls that hash instead. Co-signature blobs are written to
data/cosigs/<job>.hex BEFORE sending, so a resumed run re-sends the same bytes and never
spends another LMS leaf. Budget: at most 45 transactions (BUDGET); this plan uses 43.
Rate: at most 24 requests per minute (one request every 2.5 s), User-Agent glkit-qdv/2.0.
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
DEPLOYS = {"production": os.path.join(DATA, "deployment.json"),
           "reusetest": os.path.join(DATA, "reuse_test", "deployment.json")}
DEPLOY = DEPLOYS["production"]
COSIGS = os.path.join(DATA, "cosigs")
CONTRACT = os.path.join(ROOT, "contracts", "pq_verdict_registry.py")
BUDGET = 45
UA = "glkit-qdv/2.0 (GenLayer validator kit research; quantum-durable-verdicts)"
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
DET = [f"v-{i:02d}" for i in range(1, 14)]
RT = ["r-01", "r-02"]


def plan():
    P = "production"
    jobs = [{"job": "deploy", "kind": "deploy", "contract": P}]
    for vid, q, ev in LLM_CASES:
        jobs.append({"job": f"decide:{vid}", "kind": "decide", "contract": P, "vid": vid, "q": q, "ev": ev})
    for i, vid in enumerate(DET):
        jobs.append({"job": f"record:{vid}", "kind": "record", "contract": P, "vid": vid,
                     "outcome": ["UPHELD", "REJECTED", "REFUND", "PAY"][i % 4],
                     "q": f"Escrow dispute {vid}: should the escrow release to the payee?",
                     "detail": f"deterministic test verdict {i + 1} of {len(DET)}"})
    for vid, _, _ in LLM_CASES:
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "contract": P, "vid": vid, "signers": [0, 1, 2]})
    for vid in DET[0:4]:
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "contract": P, "vid": vid, "signers": [0, 1]})
    for vid in DET[4:8]:
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "contract": P, "vid": vid, "signers": [0, 1, 2]})
    # negative cases on the production committee: each must be rejected by the contract, and
    # none may publish a second signature from a leaf that already signed something else
    neg = {"kind": "attach", "contract": P, "expect": "reject"}
    jobs.append({**neg, "job": "neg-below-threshold:v-09", "vid": "v-09", "signers": [0]})
    jobs.append({**neg, "job": "neg-tampered-sig:v-10", "vid": "v-10", "signers": [0, 1], "tamper": "flip-sig"})
    jobs.append({**neg, "job": "neg-wrong-body:v-10", "vid": "v-10", "signers": [0, 2],
                 "tamper": "sign-other-body:v-11"})
    jobs.append({**neg, "job": "neg-outsider-key:v-10", "vid": "v-10", "signers": [0, 2], "tamper": "outsider-as-2"})
    jobs.append({**neg, "job": "neg-duplicate-key:v-10", "vid": "v-10", "signers": [2],
                 "tamper": "same-key-as-padded-index-3"})
    for vid in ("v-09", "v-10"):
        jobs.append({"job": f"attach:{vid}", "kind": "attach", "contract": P, "vid": vid, "signers": [1, 2]})
    for vid in DET[10:13]:
        jobs.append({"job": f"anchor:{vid}", "kind": "anchor", "contract": P, "vid": vid, "signers": [0, 1, 2]})
    # separate deployment, one-key TEST committee: the leaf-reuse negative burns a test leaf
    R = "reusetest"
    jobs.append({"job": "rt-deploy", "kind": "deploy", "contract": R})
    for vid in RT:
        jobs.append({"job": f"rt-record:{vid}", "kind": "record", "contract": R, "vid": vid, "outcome": "UPHELD",
                     "q": f"Leaf-reuse test {vid} (test committee, not a real verdict)",
                     "detail": "reuse-test deployment"})
        if vid == RT[0]:
            jobs.append({"job": f"rt-attach:{vid}", "kind": "attach", "contract": R, "vid": vid, "signers": [0]})
    jobs.append({"job": f"neg-leaf-reuse:{RT[1]}", "kind": "attach", "contract": R, "vid": RT[1], "signers": [0],
                 "tamper": f"reuse-leaf-of:rt-attach_{RT[0]}", "expect": "reject"})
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
    """signers/pubs are the committee of job["contract"]."""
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
            # simulate a state rollback on the TEST key: sign with a leaf it already used
            assert job["contract"] == "reusetest", "leaf reuse may only ever be staged on the test committee"
            prior = json.load(open(os.path.join(COSIGS, tamper.split(":", 1)[1] + ".hex.json")))
            q_old = [s["q"] for s in prior["signers"] if s["index"] == 0][0]
            clone = lms.LmsPrivateKey(key.lp.typecode, key.op.typecode, key.I, key.seed, q=q_old)
            sig = clone.sign(receipt.signed_message(sign_body))
            cos.append({"index": 0, "pub": pubs[0].hex(), "proof": receipt.merkle_proof(pubs, 0), "sig": sig.hex()})
            continue
        cos.append(receipt.cosign(key, idx, pubs, sign_body))
    if tamper == "same-key-as-padded-index-3":
        # red-team attack B: count one key twice by claiming the (non-existent) padded slot 3
        lv0 = receipt.leaf_hash(pubs[2]).hex()
        lv1 = receipt.sha256(receipt.NODE_TAG + receipt.leaf_hash(pubs[0]) + receipt.leaf_hash(pubs[1])).hex()
        cos.append(dict(cos[0], index=3, proof=[lv0, lv1]))
    if tamper == "flip-sig":
        s = bytearray(bytes.fromhex(cos[1]["sig"]))
        s[200] ^= 0x01                              # inside the LM-OTS chain values
        cos[1]["sig"] = s.hex()
    blob = receipt.encode_cosigs(cos)
    os.makedirs(COSIGS, exist_ok=True)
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
    if len(jobs) > BUDGET:
        raise SystemExit("plan exceeds budget")
    print(f"{len(jobs)} jobs, {sent} already sent, budget {BUDGET}", flush=True)
    if a.dry_run:
        for j in jobs:
            print(j["job"], (log.get(j["job"]) or {}).get("result_name", "-"))
        return
    if len(jobs) > BUDGET:
        raise SystemExit("plan exceeds budget")
    com = {"production": committee.load("production", with_outsider=True),
           "reusetest": committee.load("reusetest")}
    outsider = com["production"][3]
    acct = create_account(keys.get_or_create("qdv-sender", lambda: Account.create().key.hex()))
    c = create_client(chain=studionet, account=acct)
    if not os.path.exists(DEPLOY):
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80], flush=True)
    addrs = {k: (json.load(open(p))["address"] if os.path.exists(p) else None) for k, p in DEPLOYS.items()}
    for job in jobs:
        rec = log.get(job["job"], {})
        if rec.get("result_name"):
            continue
        t0 = time.time()
        signers, pubs, pinned, _ = com[job["contract"]]
        addr = addrs[job["contract"]]
        if not rec.get("tx"):
            fees = c.estimate_transaction_fees()
            if job["kind"] == "deploy":
                src = open(CONTRACT).read()
                h = retry(lambda: c.deploy_contract(code=src, args=[pinned["root"], pinned["threshold"], pinned["size"]],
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
            rec = {"job": job["job"], "kind": job["kind"], "contract": job["contract"], "vid": job.get("vid"),
                   "tx": h, "sent_at": now(),
                   "expect": job.get("expect", "accept"), **extra}
            append_log(rec)
        r = receipt_status(c, rec["tx"])
        out = {"job": job["job"], **summarize(r), "decided_wall_s": round(time.time() - t0, 1)}
        if job["kind"] == "deploy":
            addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
            addrs[job["contract"]] = addr
            os.makedirs(os.path.dirname(DEPLOYS[job["contract"]]), exist_ok=True)
            json.dump({"address": addr, "deploy_tx": rec["tx"], "at": now(), "committee": job["contract"],
                       "committee_root": pinned["root"], "committee_pin": pinned["pin"],
                       "threshold": pinned["threshold"], "committee_size": pinned["size"],
                       "source_sha256": rec.get("source_sha256")}, open(DEPLOYS[job["contract"]], "w"), indent=1)
        append_log(out)
        print(f"{job['job']}: {out['result_name']} / {out['tx_execution_result_name']} "
              f"({out['decided_wall_s']}s)", flush=True)


if __name__ == "__main__":
    main()
