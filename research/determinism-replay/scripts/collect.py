"""Crawl GenLayer studionet over its public JSON-RPC and cache what a replay needs.

Studionet has no "list all transactions" method, so this is a snowball crawl over the address graph:
  sim_getTransactionsForAddress(addr)  -> every transaction sent from or to addr (full records,
                                          including the pre-execution contract snapshot)
  gen_getContractCode(addr)            -> deployed source (base64), or an error for wallets
  gen_getContractNonce(addr)           -> number of transactions to a contract (cheap size check)
Seeds are the studionet addresses already named in this repository. Contracts with more than
MAX_CONTRACT_TXS transactions are not expanded (their histories run to hundreds of MB), but their
source is still fetched. Everything raw stays OUTSIDE the repository (RAW_DIR, default
/tmp/determinism-raw); only derived, anonymised data goes into ../data.

Usage: python collect.py [--minutes 30] [--workers 6]
"""
import argparse
import base64
import gzip
import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from eth_utils import to_checksum_address

RPC = "https://studio.genlayer.com/api"
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
RAW_DIR = os.environ.get("RAW_DIR", "/tmp/determinism-raw")
MAX_CONTRACT_TXS = 150
MAX_WALLET_TXS = 200
ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}\b")
S = requests.Session()


MAX_BYTES = 60 * 1024 * 1024   # responses above this are dropped (memory guard; a 300-tx history can exceed 500 MB)


class TooLarge(Exception):
    pass


def rpc(method, params, tries=4, timeout=180):
    last = None
    for i in range(tries):
        try:
            r = S.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout,
                       stream=True)
            buf = bytearray()
            for chunk in r.iter_content(1 << 20):
                buf += chunk
                if len(buf) > MAX_BYTES:
                    r.close()
                    return None, {"message": "too_large"}
            j = json.loads(bytes(buf))
            del buf
            if "error" in j:
                return None, j["error"]
            return j["result"], None
        except Exception as e:  # network / decode: retry
            last = str(e)
            time.sleep(3 * (i + 1))
    return None, {"message": "transport: " + (last or "")[:200]}


def seeds():
    found = set()
    for d in ("research", "integrations", "contracts"):
        for root, _, files in os.walk(os.path.join(REPO, d)):
            if "determinism-replay" in root or "node_modules" in root:
                continue
            for f in files:
                if not f.endswith((".md", ".json", ".py", ".js", ".csv")):
                    continue
                try:
                    txt = open(os.path.join(root, f), errors="ignore").read()
                except OSError:
                    continue
                if "studio" not in txt:
                    continue
                found.update(a.lower() for a in ADDR_RE.findall(txt))
    return sorted(found)


def trim(tx):
    """Keep only what replay and the on-chain audit need."""
    cd = tx.get("consensus_data") or {}
    lr = cd.get("leader_receipt") or {}
    if isinstance(lr, list):   # newer records: [leader receipt, ...]; older ones store a single dict
        lr = lr[0] if lr else {}
    data = tx.get("data") or {}
    snap = tx.get("contract_snapshot") or {}
    fa = data.get("fee_accounting") or {}
    return {
        "hash": tx["hash"], "type": tx.get("type"), "status": tx.get("status"),
        "from": (tx.get("from_address") or "").lower(), "to": (tx.get("to_address") or "").lower(),
        "created_at": tx.get("created_at"), "value": tx.get("value"), "leader_only": tx.get("leader_only"),
        "appealed": tx.get("appealed"), "triggered_by": tx.get("triggered_by"),
        "exec_result": tx.get("txExecutionResultName"), "calldata": data.get("calldata"),
        "has_code": bool(data.get("contract_code")),
        "code_b64": data.get("contract_code") if tx.get("type") == 1 else None,
        "leader": {k: lr.get(k) for k in ("result", "eq_outputs", "contract_state_hash", "execution_result",
                                          "pending_transactions", "nondet_disagree", "calldata")},
        "leader_error": ((lr.get("genvm_result") or {}).get("error_code"), (lr.get("genvm_result") or {}).get("stderr", "")[-400:]),
        "validators": [{k: v.get(k) for k in ("vote", "result", "contract_state_hash", "execution_result", "nondet_disagree")}
                       for v in (cd.get("validators") or [])],
        "votes": cd.get("votes"),
        "det_violation_flags": [bool(a.get("deterministicViolation")) for a in (fa.get("historical_execution_attempts") or [])],
        "pre_state": (snap.get("states") or {}).get("accepted"),
        "pre_balance": snap.get("balance"),
        "rounds": len((tx.get("consensus_history") or {}).get("consensus_results") or []),
    }


class Crawl:
    def __init__(self, deadline):
        self.deadline = deadline
        self.lock = threading.Lock()
        self.seen = set()
        self.queue = []
        self.kind = {}
        self.txs = {}
        self.code = {}       # sha -> source
        self.contract_code = {}  # addr -> sha
        self.contract_ntx = {}
        os.makedirs(os.path.join(RAW_DIR, "sources"), exist_ok=True)
        self.too_large = []
        self._resume()
        self.txf = gzip.open(os.path.join(RAW_DIR, "txs.jsonl.gz"), "at")

    def _resume(self):
        """Continue an interrupted crawl: keep every complete record, re-queue what was not visited."""
        p = os.path.join(RAW_DIR, "txs.jsonl.gz")
        if not os.path.exists(p):
            return
        keep, addrs = [], set()
        try:
            with gzip.open(p, "rt") as f:
                for line in f:
                    try:
                        t = json.loads(line)
                    except ValueError:
                        break
                    keep.append(line)
                    self.txs[t["hash"]] = True
                    addrs.update(x for x in (t["from"], t["to"]) if x)
        except (EOFError, OSError):
            pass
        with gzip.open(p + ".tmp", "wt") as f:
            f.writelines(keep)
        os.replace(p + ".tmp", p)
        gp = os.path.join(RAW_DIR, "graph.json")
        if os.path.exists(gp):
            g = json.load(open(gp))
            self.kind.update(g["kind"]); self.contract_code.update(g["contract_code"]); self.contract_ntx.update(g["contract_ntx"])
            self.too_large = g.get("too_large", [])
            self.seen.update(g["kind"])
            for a in g.get("unvisited", []):
                self.push(a)
        for f in os.listdir(os.path.join(RAW_DIR, "sources")):
            self.code[f[:-3]] = open(os.path.join(RAW_DIR, "sources", f)).read()
        for a in sorted(addrs):
            self.push(a)
        print(f"resumed: {len(self.txs)} txs, {len(self.kind)} visited, {len(self.queue)} queued", flush=True)

    def push(self, a):
        a = a.lower()
        with self.lock:
            if a not in self.seen and not a.startswith("0x000000000000000000000000000000000000"):
                self.seen.add(a)
                self.queue.append(a)

    def visit(self, a):
        if time.time() > self.deadline:
            return
        a = to_checksum_address(a)  # Studio's lookups are case-sensitive
        src, err = rpc("gen_getContractCode", [a])
        expand = True
        if src:
            code = base64.b64decode(src).decode("utf-8", "replace")
            h = hashlib.sha256(code.encode()).hexdigest()[:16]
            n, _ = rpc("gen_getContractNonce", [a])
            with self.lock:
                self.kind[a.lower()] = "contract"
                if h not in self.code:
                    self.code[h] = code
                    open(os.path.join(RAW_DIR, "sources", h + ".py"), "w").write(code)
                self.contract_code[a.lower()] = h
                self.contract_ntx[a.lower()] = n
            expand = isinstance(n, int) and n <= MAX_CONTRACT_TXS
        else:
            n, _ = rpc("eth_getTransactionCount", [a, "latest"])
            nn = int(n, 16) if isinstance(n, str) else (n or 0)
            with self.lock:
                self.kind[a.lower()] = "wallet"
            expand = nn <= MAX_WALLET_TXS
        if not expand:
            return
        res, err = rpc("sim_getTransactionsForAddress", [a], timeout=300)
        if err and err.get("message") == "too_large":
            with self.lock:
                self.too_large.append(a.lower())
        if not res:
            return
        new = []
        with self.lock:
            for tx in res:
                if tx["hash"] in self.txs:
                    continue
                t = trim(tx)
                self.txs[tx["hash"]] = True
                new.append(t)
                self.txf.write(json.dumps(t) + "\n")
        for t in new:
            for x in (t["from"], t["to"]):
                if x:
                    self.push(x)

    def run(self, workers, extra=()):
        for s in list(seeds()) + list(extra):
            self.push(s)
        with ThreadPoolExecutor(workers) as ex:
            while time.time() < self.deadline:
                with self.lock:
                    batch, self.queue = self.queue[:workers * 4], self.queue[workers * 4:]
                if not batch:
                    break
                list(ex.map(self.visit, batch))
                self.save()
                print(f"[{time.strftime('%H:%M:%S')}] addrs {len(self.seen)} queued {len(self.queue)} "
                      f"contracts {len(self.contract_code)} sources {len(self.code)} txs {len(self.txs)}", flush=True)
        self.txf.close()
        self.save()

    def save(self):
        with self.lock:
            g = {"kind": dict(self.kind), "contract_code": dict(self.contract_code),
                 "contract_ntx": dict(self.contract_ntx), "unvisited": list(self.queue), "too_large": list(self.too_large)}
        json.dump(g, open(os.path.join(RAW_DIR, "graph.json"), "w"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seeds-file", help="JSON list of extra addresses (e.g. from sample_blocks.py hits)")
    a = ap.parse_args()
    extra = json.load(open(a.seeds_file)) if a.seeds_file else []
    Crawl(time.time() + a.minutes * 60).run(a.workers, extra)
