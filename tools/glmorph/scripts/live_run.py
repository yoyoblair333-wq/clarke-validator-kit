#!/usr/bin/env python3
"""
The live glmorph run on GenLayer studionet.

    /tmp/glv/bin/python scripts/live_run.py plan       jobs per subject, what is skipped and why (no network)
    /tmp/glv/bin/python scripts/live_run.py run        deploy the three subjects and send every job; resumable
    /tmp/glv/bin/python scripts/live_run.py refetch    re-read every decided transaction (read-only)
    /tmp/glv/bin/python scripts/live_run.py status

Rules this file enforces (studionet is shared and congested):
  * at most 25 HTTP requests (glmorph/transport.py PER_MIN) in any 60 s, counted across all threads and genlayer-py's own calls;
  * every request carries a User-Agent naming this tool;
  * at most MAX_TX (100) transactions, deploys included; each is counted before it is sent;
  * a job that already has a hash in data/runs.jsonl is looked up by that hash, never re-sent;
  * one throw-away key per subject lane, roles "glmorph-<subject>" in ~/.config/glkit/keys.json
    (outside the repository), created under keys.json.lock and never printed.
"""
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from glmorph.relations import LIVE_RELATIONS  # noqa: E402
from glmorph.runner import plan, Store, Runner, Budget, state  # noqa: E402
from glmorph import subjects as SUBJ  # noqa: E402
from glmorph.transport import Studionet, patch_genlayer_py  # noqa: E402
from glmorph.runner import sha  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
TXDIR = os.path.join(DATA, "tx")
DEPLOY = os.path.join(DATA, "deployments.json")
SEEDS = os.path.join(ROOT, "seeds", "seeds.json")
MAX_TX = 100
CONTROLS = 2
LOCK = threading.Lock()


def all_jobs():
    seeds_doc = json.load(open(SEEDS))
    subs = SUBJ.build(seeds_doc)
    return {name: (subj, plan(subj, ss, LIVE_RELATIONS, controls=CONTROLS)) for name, (subj, ss) in subs.items()}


def show_plan():
    total = 0
    for name, (subj, jobs) in all_jobs().items():
        send = [j for j in jobs if j["send"]]
        skipped = [j for j in jobs if not j["send"]]
        total += len(send) + 1
        print("%-15s %2d jobs to send (+1 deploy); %d skipped:" % (name, len(send), len(skipped)))
        for j in skipped:
            why = "collapsed by the contract's canonicaliser" if any(i["collapsed"] for i in j["items"]) else "relation does not apply"
            print("    %-40s %s" % (j["job"], why))
    print("total transactions planned:", total, "of", MAX_TX)


def run():
    patch_genlayer_py()
    os.makedirs(DATA, exist_ok=True)
    store = Store(RUNS, TXDIR)
    recs = store.records()
    budget = Budget(MAX_TX, sum(1 for r in recs if r.get("kind") == "sent"))
    deployments = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
    jobs = all_jobs()

    # proposal_guard bench calls take minutes each and studionet runs one contract's transactions in
    # order, so its second batch gets its own deployment (same source, same constructor arguments)
    # and its own sender: lane "proposal_guard_b" (added after the first hour of the run).
    lanes = {n: (n, None) for n in jobs}
    lanes["proposal_guard"] = ("proposal_guard", 0)
    lanes["proposal_guard_b"] = ("proposal_guard", 1)

    def lane(name):
        import copy
        sname, group = lanes[name]
        subj, js = jobs[sname]
        if group is not None:
            js = [j for j in js if j["group"] == group]
        subj = copy.copy(subj)
        subj.name = name                                   # names the deployment; job ids are unchanged
        t = Studionet("glmorph-" + name)
        runner = Runner(t, store, budget, poll_s=15, max_wait_s=1800,
                        log=lambda m: print("[%s] %s" % (name[:6], m), flush=True))
        with LOCK:
            have = name in deployments
        if not have:
            st = state(store.records()).get(name + "|deploy")
            if st and st.get("hash"):                      # deployed before: look it up, never redeploy
                tx = runner.wait(st["hash"])
                code = open(subj.contract).read()
                with LOCK:
                    deployments[name] = {"address": (tx.get("data") or {}).get("contract_address") or tx.get("recipient")
                                         or tx.get("to_address"), "deploy_tx": st["hash"], "source_sha256": sha(code)}
            else:
                d = {}
                runner.deploy(subj, d)
                with LOCK:
                    deployments.update(d)
            with LOCK:
                json.dump(deployments, open(DEPLOY, "w"), indent=1, sort_keys=True)
        print("[%s] contract %s" % (name[:6], deployments[name]["address"]), flush=True)
        runner.run(subj, deployments[name]["address"], js)

    names = list(lanes)
    with ThreadPoolExecutor(max_workers=len(names)) as ex:
        for f in [ex.submit(lane, n) for n in names]:
            f.result()
    print("transactions sent:", budget.used, "of", MAX_TX)


def refetch():
    """Read-only: fetch every decided transaction again and rewrite its trimmed record (picks up
    later lifecycle states and fields added to receipts.slim). Sends nothing."""
    from glmorph.receipts import slim, is_decided
    from glmorph.transport import RPC
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    patch_genlayer_py()
    c = create_client(chain=studionet, endpoint=RPC)
    store = Store(RUNS, TXDIR)
    hashes = sorted({r["hash"] for r in store.records() if r.get("kind") == "decided" and "|deploy" not in r["job"]})
    for h in hashes:
        tx = dict(c.get_transaction(transaction_hash=h))
        if is_decided(tx):
            store.save_tx(h, slim(tx))
    print("refetched", len(hashes))


def status():
    store = Store(RUNS, TXDIR)
    st = state(store.records())
    for name, (subj, js) in all_jobs().items():
        send = [j for j in js if j["send"]]
        done = sum(1 for j in send if st.get(j["job"], {}).get("done"))
        pend = sum(1 for j in send if st.get(j["job"], {}).get("hash") and not st.get(j["job"], {}).get("done"))
        print("%-15s %d/%d decided, %d pending" % (name, done, len(send), pend))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"plan": show_plan, "run": run, "status": status, "refetch": refetch}[cmd]()
