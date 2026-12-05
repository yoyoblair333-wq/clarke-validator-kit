#!/usr/bin/env python3
"""Deploy PQCommitteeVRF on studionet and run the pre-registered 32 transactions (budget 40).

    /tmp/glv/bin/python scripts/run_studionet.py            run / resume every job
    /tmp/glv/bin/python scripts/run_studionet.py --dry-run  list jobs and what is done

Plan (data/prereg.json -> transaction_plan): deploy; register 48 validators (Bradbury epoch-9 stakes);
reveal epochs 1-10; six tamper transactions while epoch 11 is open (each must be rejected); reveal
epochs 11-20; keccak-only hash-onion baseline: register + 3 epochs.

Resumable: every job is appended to data/live/tx_log.jsonl with its hash as soon as it is sent; a job with
a logged hash is never sent again. Every blob is written to data/live/blobs/ BEFORE it is sent.
Rate: one request every 2.5 s (24 per minute), User-Agent glkit-pqvrf/1.0.
Keys: pqvrf/keys.py (role "pqvrf" in ~/.config/glkit/keys.json, exclusive lock on keys.json.lock), never printed.
Needs genlayer-py 0.19.x (tested 0.19.2).
"""
import argparse, hashlib, json, os, sys, threading, time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import requests  # noqa: E402
import genlayer_py.provider.provider as glprov  # noqa: E402
from genlayer_py import create_account, create_client  # noqa: E402
from genlayer_py.chains import studionet  # noqa: E402
from Crypto.Hash import keccak  # noqa: E402

from pqvrf import core, keys, snapshot  # noqa: E402

LIVE = os.path.join(ROOT, "data", "live")
LOG = os.path.join(LIVE, "tx_log.jsonl")
BLOBS = os.path.join(LIVE, "blobs")
DEPLOY = os.path.join(LIVE, "deployment.json")
CONTRACT = os.path.join(ROOT, "contracts", "pq_committee_vrf.py")
BUDGET = 40
DEPTH, K, EPOCHS, ONION_N = 16, 5, 20, 3
TAMPER_EPOCH, TV = 11, 5                      # tampers are sent while epoch 11 is open, against validator 5
UA = "glkit-pqvrf/1.0 (GenLayer validator kit research; pq-committee-vrf)"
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
    return _real_post(url, json=json, headers=h, timeout=90, **kw)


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


def kc(b):
    return keccak.new(digest_bits=256, data=b).digest()


TAMPERS = [("wrong_epoch", "E_EPOCH"), ("wrong_path", "E_PROOF"), ("reused_leaf", "E_PROOF"),
           ("key_not_in_set", "E_UNKNOWN"), ("flipped_bit", "E_PROOF"), ("substituted_root", "E_ROOT_COMMITTED")]


def plan():
    jobs = [{"job": "deploy", "kind": "deploy"}, {"job": "register", "kind": "register"}]
    for e in range(1, TAMPER_EPOCH):
        jobs.append({"job": "epoch:%d" % e, "kind": "epoch", "epoch": e})
    for case, code in TAMPERS:
        jobs.append({"job": "tamper:" + case, "kind": "tamper", "case": case, "expect": code, "epoch": TAMPER_EPOCH})
    for e in range(TAMPER_EPOCH, EPOCHS + 1):
        jobs.append({"job": "epoch:%d" % e, "kind": "epoch", "epoch": e})
    jobs.append({"job": "onion:register", "kind": "onion_register"})
    for e in range(1, ONION_N + 1):
        jobs.append({"job": "onion:%d" % e, "kind": "onion", "epoch": e})
    return jobs


class World:
    """Everything the prover side knows. Secrets come from pqvrf.keys and stay in memory."""

    def __init__(self):
        meta, self.stakes, self.w, _ = snapshot.load()
        self.ids = sorted(self.stakes)
        self.trees = {i: core.Tree(keys.live_sk(i), 1, DEPTH) for i in self.ids}
        self.outsider = core.Tree(keys.live_sk("outsider"), 1, DEPTH)
        self.onion = {}
        for i in self.ids:
            ch = [keys.onion_seed(i)]
            for _ in range(ONION_N):
                ch.append(kc(ch[-1]))
            self.onion[i] = ch                    # ch[ONION_N] = tip; epoch e reveals ch[ONION_N - e]

    def register_blob(self):
        return b"".join(core.pq_u16(i) + self.trees[i].root + self.stakes[i].to_bytes(16, "big") + bytes(16)
                        for i in self.ids)

    def epoch_blob(self, e):
        return core.encode_batch([(i, self.trees[i].proof(e)) for i in self.ids])

    def tamper(self, case, e):
        v = TV
        good = self.trees[v].proof(e)
        if case == "wrong_epoch":                 # a valid proof, but for the next epoch
            return "reveal_epoch", core.encode_batch([(v, self.trees[v].proof(e + 1))])
        if case == "wrong_path":                  # one sibling (level 2) replaced by validator 6's
            p = bytearray(good)
            p[36 + 64:68 + 64] = self.trees[6].proof(e)[36 + 64:68 + 64]
            return "reveal_epoch", core.encode_batch([(v, bytes(p))])
        if case == "reused_leaf":                 # epoch e-1's revealed y and path, relabelled as epoch e
            return "reveal_epoch", core.encode_batch([(v, core.pq_u32(e) + self.trees[v].proof(e - 1)[4:])])
        if case == "key_not_in_set":              # a valid proof against a root that was never registered
            return "reveal_epoch", core.encode_batch([(len(self.ids), self.outsider.proof(e))])
        if case == "flipped_bit":                 # lowest bit of y's first byte flipped
            p = bytearray(good)
            p[4] ^= 0x01
            return "reveal_epoch", core.encode_batch([(v, bytes(p))])
        if case == "substituted_root":            # validator 0 tries to replace its committed root
            return "register_batch", (core.pq_u16(0) + self.outsider.root + self.stakes[0].to_bytes(16, "big") + bytes(16))
        raise ValueError(case)

    def onion_register_blob(self):
        return b"".join(core.pq_u16(i) + self.onion[i][ONION_N] for i in self.ids)

    def onion_blob(self, e):
        return b"".join(core.pq_u16(i) + self.onion[i][ONION_N - e] for i in self.ids)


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


def save_blob(job, method, blob, extra=None):
    path = os.path.join(BLOBS, job.replace(":", "_") + ".json")
    if os.path.exists(path):
        d = json.load(open(path))
        if d["blob_hex"] != blob.hex():
            raise SystemExit("blob for %s differs from the saved one; refusing" % job)
        return
    d = {"job": job, "method": method, "blob_hex": blob.hex(), "bytes": len(blob),
         "sha256": hashlib.sha256(blob).hexdigest(), **(extra or {})}
    json.dump(d, open(path, "w"), indent=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    os.makedirs(BLOBS, exist_ok=True)
    jobs = plan()
    log = load_log()
    print(f"{len(jobs)} jobs, {sum(1 for r in log.values() if r.get('tx'))} already sent, budget {BUDGET}", flush=True)
    if a.dry_run:
        for j in jobs:
            print(j["job"], (log.get(j["job"]) or {}).get("result_name", "-"))
        return
    if len(jobs) > BUDGET:
        raise SystemExit("plan exceeds budget")
    W = World()
    acct = create_account(keys.sender_key_hex())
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
            extra = {}
            k = job["kind"]
            if k == "deploy":
                src = open(CONTRACT).read()
                h = retry(lambda: c.deploy_contract(code=src, args=[DEPTH, K], fees=fees), tries=2)
                extra = {"source_sha256": hashlib.sha256(src.encode()).hexdigest()}
            else:
                if k == "register":
                    fn, blob, args_pre = "register_batch", W.register_blob(), []
                elif k == "epoch":
                    fn, blob, args_pre = "reveal_epoch", W.epoch_blob(job["epoch"]), [job["epoch"]]
                elif k == "tamper":
                    fn, blob = W.tamper(job["case"], job["epoch"])
                    args_pre = [job["epoch"]] if fn == "reveal_epoch" else []
                elif k == "onion_register":
                    fn, blob, args_pre = "register_onion", W.onion_register_blob(), []
                elif k == "onion":
                    fn, blob, args_pre = "reveal_onion", W.onion_blob(job["epoch"]), [job["epoch"]]
                save_blob(job["job"], fn, blob, {"args_pre": args_pre, "expect": job.get("expect", "accept"),
                                                 "case": job.get("case")})
                h = retry(lambda: c.write_contract(address=addr, function_name=fn, args=args_pre + [blob], fees=fees),
                          tries=2)
                extra = {"method": fn, "blob_bytes": len(blob), "blob_sha256": hashlib.sha256(blob).hexdigest()}
            h = h if isinstance(h, str) else h.hex()
            rec = {"job": job["job"], "kind": job["kind"], "tx": h, "sent_at": now(),
                   "expect": job.get("expect", "accept"), **extra}
            append_log(rec)
        r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=rec["tx"], wait_until="decided",
                                                              interval=6000, retries=100)))
        out = {"job": job["job"], "status": str(r.get("status_name") or r.get("status")),
               "result_name": str(r.get("result_name")), "tx_execution_result_name": str(r.get("tx_execution_result_name")),
               "decided_wall_s": round(time.time() - t0, 1)}
        if job["kind"] == "deploy":
            addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
            json.dump({"address": addr, "deploy_tx": rec["tx"], "at": now(),
                       "source_sha256": rec.get("source_sha256")}, open(DEPLOY, "w"), indent=1)
        if job["kind"] in ("epoch", "tamper", "register"):
            cur = int(dict(retry(lambda: c.read_contract(address=addr, function_name="info")))["cur"])
            want = {"epoch": job.get("epoch", 0) + 1, "tamper": TAMPER_EPOCH, "register": 1}[job["kind"]]
            out["cur_after"] = cur
            if cur != want:
                append_log(out)
                raise SystemExit("%s: open epoch is %d, expected %d; stopping before spending more budget"
                                 % (job["job"], cur, want))
        append_log(out)
        print(f"{job['job']}: {out['result_name']} / {out['tx_execution_result_name']} ({out['decided_wall_s']}s)",
              flush=True)


if __name__ == "__main__":
    main()
