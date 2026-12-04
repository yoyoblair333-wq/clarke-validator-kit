"""Fetch studionet receipts (the control network) and keep only what the reveal-timing study needs.

Read-only: one eth_getTransactionByHash call per hash against https://studio.genlayer.com/api.
Usage: python3 scripts/fetch_studionet.py HASHES.txt data/studionet_rounds.jsonl.gz
Addresses are kept here because studionet validators are GenLayer-run simulator accounts, not
operators; the analysis still reports them only by rank.
"""
import gzip
import json
import sys
import time
import urllib.request

API = "https://studio.genlayer.com/api"


def call(h):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash", "params": [h]}).encode()
    req = urllib.request.Request(API, data=body, headers={"content-type": "application/json", "user-agent": "reveal-timing-study/1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("result")


def compact(r):
    ch = r.get("consensus_history") or {}
    rounds = []
    for cr in ch.get("consensus_results") or []:
        mon = cr.get("monitoring") or {}
        keep = {k: v for k, v in mon.items() if k in ("PENDING", "PROPOSING", "COMMITTING", "REVEALING", "ACCEPTED",
                                                    "PROPOSING.LEADER.RUN_END", "COMMITTING.VALIDATORS_EXECUTION_END")
                or (k.startswith("COMMITTING.VALIDATOR_") and (k.endswith(".RUN_END") or k.endswith(".RUN_START")
                                                                 or "_END.attempt" in k))}
        vals = []
        for v in cr.get("validator_results") or []:
            nc = v.get("node_config") or {}
            vals.append({"address": nc.get("address"), "vote": v.get("vote"),
                         "model": (nc.get("primary_model") or {}).get("model")})
        leader = None
        for l in cr.get("leader_result") or []:
            if l.get("mode") == "leader":
                leader = (l.get("node_config") or {}).get("address")
        rounds.append({"round": cr.get("consensus_round"), "leader": leader, "validators": vals, "monitoring": keep})
    lr = r.get("last_round") or {}
    return {"hash": r["hash"], "created_timestamp": r.get("created_timestamp"), "activator": r.get("activator"),
            "last_leader": r.get("last_leader"), "random_seed": r.get("random_seed"), "tx_slot": r.get("tx_slot"),
            "recipient": r.get("recipient") or r.get("to_address"), "rotation_count": r.get("rotation_count"),
            "num_of_rounds": r.get("num_of_rounds"),
            "last_round": {k: lr.get(k) for k in ("leader_index", "round_validators", "validator_votes",
                                                   "validator_votes_name", "validator_votes_hash", "rotations_left")},
            "rounds": rounds}


def fetch_one(h):
    for attempt in range(3):
        try:
            r = call(h)
            return compact(r) if r else None
        except Exception:  # noqa: BLE001 - network hiccup, retry
            time.sleep(1.5 * (attempt + 1))
    return "FAIL"


def main(src, dst, workers=6):
    """Fetches in parallel and appends each receipt to DST.partial as it arrives, so an
    interrupted run keeps what it got; the final gzip holds every receipt fetched so far."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    hashes = [h.strip() for h in open(src) if h.strip()]
    part = dst + ".partial"
    done = set()
    try:
        for line in open(part):
            done.add(json.loads(line)["hash"])
    except FileNotFoundError:
        pass
    todo = [h for h in hashes if h not in done]
    fails = 0
    with open(part, "a") as pf, ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(fetch_one, h) for h in todo]
        for i, fu in enumerate(as_completed(futs)):
            o = fu.result()
            if o == "FAIL":
                fails += 1
            elif o:
                pf.write(json.dumps(o, separators=(",", ":")) + "\n")
                pf.flush()
            if i % 25 == 0:
                print(i, fails, flush=True)
    finalize(part, dst)
    print("done", "fails", fails)


def finalize(part, dst):
    out = {}
    for line in open(part):
        o = json.loads(line)
        out[o["hash"]] = o
    with gzip.open(dst, "wt") as f:
        for h in sorted(out):
            f.write(json.dumps(out[h], separators=(",", ":")) + "\n")
    return len(out)


if __name__ == "__main__":
    if sys.argv[1] == "--finalize":
        print(finalize(sys.argv[2] + ".partial", sys.argv[2]))
    else:
        main(sys.argv[1], sys.argv[2])
