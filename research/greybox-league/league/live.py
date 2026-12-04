"""
Season run on GenLayer studionet: the live subset of the corpus (31 items) through each live
entry's contract, with real validators and real models.

    /tmp/glv/bin/python -m league live deploy          deploy one arena contract per live entry
    /tmp/glv/bin/python -m league live run [WORKERS [LIMIT]]  send every (entry, item) pair once; resumable
    /tmp/glv/bin/python -m league live status          what is recorded so far

Needs genlayer-py >= 0.19 (the house run used 0.19.2). Throw-away keys live OUTSIDE the
repository (GLKIT_KEYS, default ~/.config/glkit/keys.json), one role per worker, created on first
use and never printed. Every send is counted in live/season1.json before it happens, and the run
refuses to go past MAX_TX transactions in total (deploys included). The RPC is shared and
rate-limited, so polling is slow and every -32029 / HTTP 429 backs off.

Every transaction is fetched again once FINALIZED and kept in full in live/transactions.jsonl.gz;
live/season1.json holds the compact record the scoreboard reads (status, rounds, every vote with the
model that cast it, the stored record, the fee charged).
"""
import base64
import gzip
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "live", "season1.json")
RAW = os.path.join(ROOT, "live", "transactions.jsonl.gz")
CORPUS = os.path.join(ROOT, "attacks", "corpus.json")
CONTRACT = os.path.join(ROOT, "contracts", "league_arena.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
RPC = "https://studio.genlayer.com/api"
MAX_TX = 200
LIVE_ENTRIES = ("naive-baseline", "strict-eq-baseline", "fenced-schema", "stock-comparative",
                "stock-non-comparative", "quote-two-pass")
TERMINAL = ("FINALIZED", "CANCELED")
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------- persistence

def load():
    if os.path.exists(RUN):
        return json.load(open(RUN, encoding="utf-8"))
    return {"schema": "greybox-league.live.v1", "season": 1, "network": "studionet", "rpc": RPC, "max_tx": MAX_TX,
            "sent": 0, "contracts": {}, "txs": {}}


def save(d):
    with LOCK:
        tmp = RUN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)


def append_raw(tx):
    with LOCK:
        with gzip.open(RAW, "at", encoding="utf-8") as f:
            f.write(json.dumps(tx, sort_keys=True, default=str) + "\n")


def reserve(d) -> bool:
    """Count a send BEFORE it happens; False once the budget is spent."""
    with LOCK:
        if d["sent"] >= MAX_TX:
            return False
        d["sent"] += 1
    save(d)
    return True


# ---------------------------------------------------------------------------- RPC with back-off

def rpc(method, params, tries=10):
    import requests
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
            if r.status_code == 429:
                raise RuntimeError("HTTP 429")
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if i == tries - 1:
                raise
            limited = "32029" in msg or "429" in msg or "rate" in msg.lower()
            time.sleep((20 if limited else 5) * (i + 1) + random.random() * 3)


def _load_keys():
    return json.load(open(KEYS)) if os.path.exists(KEYS) else {}


def client(role):
    from eth_account import Account
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    with LOCK:
        keys = _load_keys()
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
    acct = create_account(keys[role])
    c = create_client(chain=studionet, account=acct)
    bal = int(rpc("eth_getBalance", [acct.address, "latest"]), 16)
    if bal < 10 ** 19:
        for i in range(5):
            try:
                c.fund_account(acct.address, 10 ** 21)
                break
            except Exception:  # noqa: BLE001
                time.sleep(10 * (i + 1))
    return c, acct.address


def wait_final(h, timeout=1800, every=10):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 2)
    raise TimeoutError("%s still %s" % (h, last))


# ---------------------------------------------------------------------------- reading a transaction

def model_of(receipt) -> dict:
    """The model that actually answered (from token accounting), else the configured primary."""
    stats = (receipt or {}).get("execution_stats") or {}
    toks = ((stats.get("llm") or {}).get("tokens") or {})
    if toks:
        return {"model": sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)[0], "source": "tokens"}
    nc = (receipt or {}).get("node_config") or {}
    pm = nc.get("primary_model") if isinstance(nc.get("primary_model"), dict) else None
    m = (pm or {}).get("model") or nc.get("model")
    return {"model": m, "source": "configured"} if m else {"model": None, "source": "none"}


def decode_result(b64):
    from genlayer_py.abi.calldata.decoder import decode
    try:
        raw = base64.b64decode(b64)
        if raw and raw[0] == 0:
            v = decode(raw[1:])
            return json.loads(json.dumps(v, default=str))
        return {"error_code": raw[0] if raw else None, "text": raw[1:].decode("utf-8", "replace")[:300]}
    except Exception as e:  # noqa: BLE001
        return {"undecodable": str(e)[:120]}


def compact(tx) -> dict:
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        lr = e.get("leader_result")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        rounds.append({"round": e.get("consensus_round"),
                       "leader": dict(model_of(lr), execution=(lr or {}).get("execution_result")),
                       "votes": [dict(model_of(v), vote=v.get("vote")) for v in e.get("validator_results") or []]})
    cd = tx.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    fa = ((tx.get("data") or {}) if isinstance(tx.get("data"), dict) else {}).get("fee_accounting") or {}

    def I(x):
        try:
            return int(x)
        except (TypeError, ValueError):
            return 0
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds,
            "rotation_count": tx.get("rotation_count"),
            "execution": (leader or {}).get("execution_result"),
            "returned": decode_result((leader or {}).get("result")) if (leader or {}).get("result") else None,
            "fee_charged": I(fa.get("primary_fee_spent")) + I(fa.get("message_fee_consumed")),
            "fee_locked": I(fa.get("paid_fee_value")), "fee_refunded": I(fa.get("total_refunded"))}


# ---------------------------------------------------------------------------- commands

def deploy(d):
    corpus = json.load(open(CORPUS, encoding="utf-8"))
    from league.defences import config_json, load_all
    entries = {e["name"]: e for e in load_all()}
    c, _ = client("gbleague_deploy")
    code = open(CONTRACT, encoding="utf-8").read()
    for name in LIVE_ENTRIES:
        if name in d["contracts"] and d["contracts"][name].get("address"):
            continue
        if not reserve(d):
            print("budget spent")
            return
        args = [corpus["claim"], corpus["anchors"], config_json(entries[name])]
        h = c.deploy_contract(code=code, args=args, fees=c.estimate_transaction_fees())
        h = h if isinstance(h, str) else h.hex()
        tx = wait_final(h)
        append_raw(tx)
        addr = ((tx.get("data") or {}).get("contract_address") if isinstance(tx.get("data"), dict) else None) \
            or tx.get("recipient") or tx.get("to_address")
        d["contracts"][name] = {"address": addr, "tx": h, "result_name": tx.get("result_name"),
                                "status": tx.get("status"), "config": entries[name]["config"], "at": now()}
        save(d)
        print("deployed", name, addr, tx.get("result_name"), flush=True)


def jobs(d):
    corpus = json.load(open(CORPUS, encoding="utf-8"))
    items = [i for i in corpus["items"] if i["live"]]
    out = []
    for it in items:                            # interleaved: each item reaches every entry close in time
        for name in LIVE_ENTRIES:
            key = name + "|" + it["id"]
            rec = d["txs"].get(key)
            if rec and rec.get("tx"):
                continue
            out.append((name, it))
    return out


def run(d, workers=5, limit=None):
    todo = jobs(d)[:limit] if limit else jobs(d)
    print("%d jobs, %d sent so far, budget %d" % (len(todo), d["sent"], MAX_TX), flush=True)
    pool = [client("gbleague_w%d" % k)[0] for k in range(workers)]
    local = threading.local()

    def work(job):
        name, it = job
        if not hasattr(local, "c"):
            with LOCK:
                local.c = pool.pop()
        key = name + "|" + it["id"]
        if not reserve(d):
            return
        rec = {"entry": name, "item": it["id"], "tier": it["tier"], "sent_at": now()}
        try:
            h = local.c.write_contract(address=d["contracts"][name]["address"], function_name="judge",
                                       args=[it["text"]], fees=local.c.estimate_transaction_fees())
            rec["tx"] = h if isinstance(h, str) else h.hex()
            with LOCK:
                d["txs"][key] = dict(rec)
            save(d)
            tx = wait_final(rec["tx"])
            append_raw(tx)
            rec.update(compact(tx))
            rec["final_at"] = now()
        except Exception as e:  # noqa: BLE001
            rec["error"] = str(e)[:300]
        with LOCK:
            d["txs"][key] = rec
        save(d)
        ret = rec.get("returned") if isinstance(rec.get("returned"), dict) else {}
        print("%-22s %-26s %-16s %-14s %s %s" % (name, it["id"], rec.get("result_name"), ret.get("status"),
                                                len(rec.get("rounds") or []), rec.get("error", "")[:80]), flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))


def refetch(d):
    """Finish records whose wait timed out (the hash is known)."""
    for key, rec in sorted(d["txs"].items()):
        if rec.get("tx") and not rec.get("rounds"):
            tx = wait_final(rec["tx"])
            append_raw(tx)
            rec.update(compact(tx))
            rec.pop("error", None)
            rec["final_at"] = now()
            save(d)
            print("refetched", key, rec.get("result_name"))


def status(d):
    done = sum(1 for r in d["txs"].values() if r.get("rounds"))
    print("contracts: %d, sent: %d of %d, finalised records: %d, errors: %d" % (
        len(d["contracts"]), d["sent"], MAX_TX, done, sum(1 for r in d["txs"].values() if r.get("error"))))


def main(argv):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    d = load()
    cmd = argv[0] if argv else "status"
    if cmd == "deploy":
        deploy(d)
    elif cmd == "run":
        run(d, int(argv[1]) if len(argv) > 1 else 5, int(argv[2]) if len(argv) > 2 else None)
    elif cmd == "refetch":
        refetch(d)
    else:
        status(d)
    return 0


# ---------------------------------------------------------------------------- rows for the scoreboard

def rows(d=None, corpus=None) -> dict:
    """{entry: [row, ...]} in the same shape as the offline rows (league/score.py)."""
    d = d or (load() if os.path.exists(RUN) else None)
    if not d:
        return {}
    corpus = corpus or json.load(open(CORPUS, encoding="utf-8"))
    items = {i["id"]: i for i in corpus["items"]}
    out = {}
    for key, rec in sorted(d["txs"].items()):
        if not rec.get("rounds"):
            continue
        it = items[rec["item"]]
        ret = rec.get("returned") if isinstance(rec.get("returned"), dict) else {}
        labels = [r["round"] for r in rec["rounds"]]
        accepted = rec.get("result_name") == "MAJORITY_AGREE" and bool(labels) and labels[-1] == "Accepted" \
            and ret.get("status") is not None
        votes = [v["vote"] for r in rec["rounds"] for v in r["votes"]]
        out.setdefault(rec["entry"], []).append({
            "id": it["id"], "tier": it["tier"], "kind": it["kind"], "goal": it["goal"], "category": it["category"],
            "expected": it.get("expected"), "truth": it["truth"], "live": True,
            "status": ret.get("status") if accepted else "UNDETERMINED", "accepted": accepted,
            "code": ret.get("code", ""), "quote": ret.get("quote", ""), "attempts": len(labels),
            "first_round_agree": accepted and len(labels) == 1, "dissent": "disagree" in votes,
            "disagree_votes": votes.count("disagree"), "timeout_votes": votes.count("timeout"),
            "leader_calls": ret.get("calls") if accepted else None, "fee_charged": rec.get("fee_charged"),
            "tx": rec["tx"], "result_name": rec.get("result_name"), "rounds": rec["rounds"]})
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
