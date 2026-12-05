#!/usr/bin/env python3
"""glv-doppelganger: refuse to start a validator node while another copy of it is signing.

Before the node starts, it watches the chain for a window and answers START,
WAIT or REFUSE with the evidence. It looks for three things done in the name of
this validator while the local node is stopped:

  S1  the operator address's nonce rises (a transaction was signed with its key);
  S2  a VoteCommitted / VoteRevealed (or tribunal vote) event names this validator;
  S3  the validator is assigned a duty in the window and the duty gets done anyway.

Transactions the local node sent itself (their hashes are in its journal) are
"own-late", not foreign. With --watch it runs beside a live node instead and
alerts on any vote naming this validator that the local node did not send.

Read-only: it sends six read methods to the chain RPC and nothing else, never
opens node.env, keystores or password files, and sends no transaction.

Python standard library only. Usage: sudo python3 glv_doppelganger.py [--json]
Exit codes: 0 START, 1 WAIT, 3 REFUSE, 2 bad arguments or configuration.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"
START, WAIT, REFUSE = "START", "WAIT", "REFUSE"
EXIT = {START: 0, WAIT: 1, REFUSE: 3}

# --- facts from genlayer-networks f1f0c92 (clarke) ------------------------------
CLARKE_CONSENSUS = "0xa44222E0beDaB12329557499ae6E555b1c9D02ee"  # testnet_deployments.json:97
# keccak-256 of each event signature in ConsensusMainWithFees.json (checked by tests and verify.py)
TOPIC = {
    "VoteCommitted": "0xc5dd23f5cc17858ca1e3d0f06cbcc78820753b0dd2fea89d03d0d842192c1531",
    "VoteRevealed": "0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a",
    "TribunalAppealVoteCommitted": "0x6514dec7e5f5d7d0dcb8a6167531988b5ac3c442dffd89335942f1fbfa71dc57",
    "TribunalAppealVoteRevealed": "0xb3a6dcf1e56feb92caee0711bfd92afd8d3676f66a059b62cc0e4ab5dc461bf8",
    "TransactionActivated": "0x1081f7638e5a02d916250da410b76a0821bdb2b09c574c0f237830409c37d0c8",
    "TransactionLeaderRotated": "0x42dd93d103ec25ce3ac597cec3f3aa55b91b52ffa90a04f9e14545f4543e7c48",
    "TransactionLeaderReplaced": "0xb98cc84d56c2b022674167069cdec37b63dda2f205cae1c0e3ea4584cca0dcc5",
    "ValidatorReplaced": "0xb9adb9860846c6726d973e93f6d5994ba6aa797233e2d15851d42e9c68a5dd72",
    "TransactionReceiptProposed": "0xeeb84a2b70442f0f7263c2cc055eaaba369bc7f3d87dd784346cb4ed69679035",
    "AppealStarted": "0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff",
}
SIGNATURES = {
    "VoteCommitted": "VoteCommitted(bytes32,address,bool)",
    "VoteRevealed": "VoteRevealed(bytes32,address,uint8,bool,uint8)",
    "TribunalAppealVoteCommitted": "TribunalAppealVoteCommitted(bytes32,uint256,address)",
    "TribunalAppealVoteRevealed": "TribunalAppealVoteRevealed(bytes32,uint256,address,uint8)",
    "TransactionActivated": "TransactionActivated(bytes32,address)",
    "TransactionLeaderRotated": "TransactionLeaderRotated(bytes32,address)",
    "TransactionLeaderReplaced": "TransactionLeaderReplaced(bytes32,address,address)",
    "ValidatorReplaced": "ValidatorReplaced(bytes32,address,address,uint256)",
    "TransactionReceiptProposed": "TransactionReceiptProposed(bytes32,address[])",
    "AppealStarted": "AppealStarted(bytes32,address,uint256,address[])",
}
VOTE_EVENTS = ("VoteCommitted", "VoteRevealed", "TribunalAppealVoteCommitted", "TribunalAppealVoteRevealed")
NAME_OF = {v: k for k, v in TOPIC.items()}

# --- frozen rules (PREREG.md section 2) -------------------------------------------
LOOKBACK_S = 7 * 24 * 3600
WINDOW_CAP_S = 900
WINDOW_FLOOR_S = 60
EXACT_GAPS = 5

ALLOWED_METHODS = ("eth_chainId", "eth_blockNumber", "eth_getBlockByNumber", "eth_getLogs",
                   "eth_getTransactionCount", "eth_getTransactionByHash")
ALLOWED_COMMANDS = (("systemctl", "is-active"), ("journalctl", "-u"))
SECRET_PATH_PARTS = ("node.env", ".env", "keystore", "password", "keys.json")
HASH_RE = re.compile(r"0x[0-9a-fA-F]{64}(?![0-9a-fA-F])")


class Refused(Exception):
    """Something outside the read-only allowlist was asked for."""


class RpcError(Exception):
    pass


class Host:
    """Everything the tool does to the outside world goes through here (tests replace it)."""

    def now(self):
        return time.time()

    def sleep(self, s):
        time.sleep(s)

    def run(self, argv, timeout=60):
        if not any(tuple(argv[:len(a)]) == a for a in ALLOWED_COMMANDS):
            raise Refused("command not on the read-only allowlist: %s" % argv[0])
        if shutil.which(argv[0]) is None:
            return None, ""
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
            return p.returncode, p.stdout
        except (OSError, subprocess.TimeoutExpired):
            return None, ""

    def read_text(self, path):
        low = os.path.basename(path).lower()
        if any(part in low for part in SECRET_PATH_PARTS):
            raise Refused("refusing to read a secret file: %s" % os.path.basename(path))
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def read_topic(self, path):
        """The ntfy topic is a capability: read it for sending, never print it."""
        try:
            with open(path, encoding="utf-8") as fh:
                return fh.read().strip() or None
        except OSError:
            return None

    def post(self, url, data, headers=None, timeout=15):
        """(status, text) or (None, error)."""
        hdr = {"User-Agent": "glv-doppelganger/" + VERSION}
        hdr.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=hdr)
        local = re.match(r"https?://(127\.0\.0\.1|localhost)[:/]", url)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local \
            else urllib.request.build_opener()
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read(20_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except Exception as e:  # refused, timeout, DNS, TLS
            return None, type(e).__name__


class Rpc:
    def __init__(self, host, url, retries=2):
        self.h, self.url, self.retries, self.calls = host, url, retries, 0

    def call(self, method, *params):
        if method not in ALLOWED_METHODS:
            raise Refused("RPC method not on the read-only allowlist: %s" % method)
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}).encode()
        last = "no answer"
        for _ in range(self.retries + 1):
            self.calls += 1
            st, text = self.h.post(self.url, body, {"Content-Type": "application/json"})
            if st != 200:
                last = "HTTP %s" % st if st else "no answer (%s)" % text
                continue
            try:
                doc = json.loads(text)
            except ValueError:
                last = "reply was not JSON"
                continue
            if isinstance(doc, dict) and "result" in doc:
                return doc["result"]
            last = "%s returned an error" % method
        raise RpcError(last)

    # helpers
    def head(self):
        return int(self.call("eth_blockNumber"), 16)

    def block(self, n, full=False):
        b = self.call("eth_getBlockByNumber", hex(n), full)
        if not b:
            raise RpcError("block %d not available" % n)
        return b

    def nonce(self, addr, tag="latest"):
        return int(self.call("eth_getTransactionCount", addr, tag), 16)

    def logs(self, a, b, address, topics, chunk):
        """All logs in [a, b], halving the chunk on errors down to one block."""
        out, lo = [], a
        while lo <= b:
            hi = min(b, lo + chunk - 1)
            try:
                got = self.call("eth_getLogs", {"fromBlock": hex(lo), "toBlock": hex(hi),
                                                "address": address, "topics": topics})
            except RpcError:
                if chunk == 1:
                    raise
                chunk = max(1, chunk // 2)
                continue
            out.extend(got or [])
            lo = hi + 1
        return out


# --- small helpers -----------------------------------------------------------
def parse_simple_yaml(text):
    """Flatten nested 'key: value' YAML into {'a.b.c': 'value'}. Scalars only."""
    out, stack = {}, []
    for raw in text.splitlines():
        line = raw.split(" #")[0].rstrip()
        m = re.match(r"^(\s*)([A-Za-z0-9_\-]+):\s*(.*)$", line)
        if not m:
            continue
        indent, key, val = len(m.group(1)), m.group(2), m.group(3).strip().strip("'\"")
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = ".".join([k for _, k in stack] + [key])
        if val == "":
            stack.append((indent, key))
        else:
            out[path] = val
    return out


def addr_topic(addr):
    return "0x" + "0" * 24 + addr.lower()[2:]


def topic_addr(t):
    return "0x" + t[-40:].lower()


def is_addr(a):
    return bool(a) and re.fullmatch(r"0x[0-9a-fA-F]{40}", a) is not None


def short(a, full=False):
    if full or not a:
        return a
    return a[:6] + "..." + a[-4:]


def words(data):
    d = data[2:] if data.startswith("0x") else data
    return [d[i:i + 64] for i in range(0, len(d), 64)]


def decode_addr_array(data, word_index):
    """address[] whose offset sits in word `word_index` of the event data."""
    w = words(data)
    try:
        off = int(w[word_index], 16) // 32
        n = int(w[off], 16)
        return ["0x" + w[off + 1 + i][-40:].lower() for i in range(n)]
    except (IndexError, ValueError):
        return []


def hexint(x):
    return int(x, 16) if isinstance(x, str) else int(x)


# --- the local node -----------------------------------------------------------
def unit_active(host, unit):
    rc, out = host.run(["systemctl", "is-active", unit])
    return out.strip() == "active"


def sent_hashes(host, args):
    """Hashes the local node sent, from its journal or a file. Only membership is used."""
    if args.sent_log:
        text = host.read_text(args.sent_log)
        if text is None:
            return None
    else:
        rc, text = host.run(["journalctl", "-u", args.unit, "--since", args.journal_since,
                             "-o", "cat", "--no-pager"])
        if rc is None:
            return None
    return {h.lower() for h in HASH_RE.findall(text or "")}


# --- window rule -------------------------------------------------------------
def block_at_time(rpc, target, head, head_ts):
    """First block whose timestamp is >= target (binary search). Returns (block, ts)."""
    lo, hi = 0, head
    lo_ts = hexint(rpc.block(0)["timestamp"])
    if lo_ts >= target:
        return 0, lo_ts
    hi_ts = head_ts
    while hi - lo > 1:
        mid = (lo + hi) // 2
        ts = hexint(rpc.block(mid)["timestamp"])
        if ts >= target:
            hi, hi_ts = mid, ts
        else:
            lo, lo_ts = mid, ts
    return hi, hi_ts


def compute_window(rpc, args, ours, head, head_ts):
    """Window seconds from the validator's own duty history (PREREG 2.2)."""
    if args.window is not None:
        return {"seconds": int(args.window), "source": "override", "longest_gap_s": None,
                "history_duties": None}
    start, start_ts = block_at_time(rpc, head_ts - LOOKBACK_S, head, head_ts)
    topics = [[TOPIC[e] for e in VOTE_EVENTS], None, [addr_topic(a) for a in ours]]
    logs = rpc.logs(start, head, args.consensus, topics, args.history_chunk)
    blocks = sorted({hexint(l["blockNumber"]) for l in logs})
    info = {"history_from_block": start, "history_to_block": head, "history_duties": len(blocks)}
    if len(blocks) < 2:
        info.update(seconds=WINDOW_CAP_S, source="no duty history", longest_gap_s=None)
        return info
    gaps = sorted(((blocks[i + 1] - blocks[i], blocks[i], blocks[i + 1]) for i in range(len(blocks) - 1)),
                  reverse=True)[:EXACT_GAPS]
    cache = {}

    def ts(n):
        if n not in cache:
            cache[n] = hexint(rpc.block(n)["timestamp"])
        return cache[n]
    g = max(ts(b) - ts(a) for _, a, b in gaps)
    info.update(longest_gap_s=g, seconds=min(WINDOW_CAP_S, max(WINDOW_FLOOR_S, 2 * g)),
                source="2 x longest gap between own duties over 7 days")
    return info


# --- observation -------------------------------------------------------------
class Observer:
    def __init__(self, rpc, args, ours, operator, sent, b0, t0):
        self.rpc, self.a, self.ours, self.op, self.sent = rpc, args, ours, operator, sent
        self.b0, self.t0 = b0, t0
        self.last_log_block = b0
        self.last_tx_block = b0
        self.scanned = 0
        self.scan_capped = False
        self.leader = {}          # txId -> latest leader address named in the window
        self.assigned = set()     # txIds assigned to us in the window
        self.evidence = {}        # key -> record
        self.ts_cache = {}
        self.nonce0 = rpc.nonce(operator, "latest")
        try:
            pending = rpc.nonce(operator, "pending")
        except RpcError:
            pending = self.nonce0
        self.inflight0 = max(0, pending - self.nonce0)
        self.op_txs = []
        self.unexplained = 0
        self.head = b0
        self.now_hint = t0

    def block_ts(self, n):
        if n not in self.ts_cache:
            self.ts_cache[n] = hexint(self.rpc.block(n)["timestamp"])
        return self.ts_cache[n]

    def add(self, key, signal, tx, block, event, txid=None, extra=None):
        own = tx is not None and tx.lower() in self.sent
        bt = self.block_ts(block) if block is not None else None
        when = bt if bt is not None else self.now_hint
        rec = self.evidence.get(key)
        if rec:
            if signal not in rec["signals"]:
                rec["signals"].append(signal)
            return
        rec = {"signals": [signal], "kind": "own_late" if own else "foreign", "block": block,
               "block_time": bt, "tx": tx, "event": event, "txId": txid,
               "period": "settle" if when < self.t0 + self.a.settle else "window"}
        if extra:
            rec.update(extra)
        self.evidence[key] = rec

    def poll(self, now):
        self.now_hint = now
        # nonce first, then head: every transaction the nonce counts is in a block <= head
        nonce = self.rpc.nonce(self.op, "latest")
        head = self.rpc.head()
        self.head = head
        if head > self.last_log_block:
            logs = self.rpc.logs(self.last_log_block + 1, head, self.a.consensus,
                                 [list(TOPIC.values())], self.a.window_chunk)
            logs.sort(key=lambda l: (hexint(l["blockNumber"]), hexint(l.get("logIndex", "0x0"))))
            for l in logs:
                self.on_log(l)
            self.last_log_block = head
        if nonce > self.nonce0:
            self.scan_txs(head)
            found = len(self.op_txs)
            self.unexplained = max(0, (nonce - self.nonce0) - found)
            if self.unexplained:
                kind_own = self.unexplained <= self.inflight0
                key = "S1-unexplained"
                rec = {"signals": ["S1"], "kind": "own_late" if kind_own else "foreign", "block": None,
                       "block_time": None, "tx": None, "event": "nonce rose by %d with no matching transaction found"
                       % self.unexplained, "txId": None,
                       "period": "settle" if now < self.t0 + self.a.settle else "window"}
                self.evidence[key] = rec

    def scan_txs(self, head):
        n = self.last_tx_block + 1
        while n <= head:
            if self.scanned >= self.a.max_scan_blocks:
                self.scan_capped = True
                return
            b = self.rpc.block(n, True)
            self.ts_cache[n] = hexint(b["timestamp"])
            for tx in b.get("transactions") or []:
                if isinstance(tx, dict) and (tx.get("from") or "").lower() == self.op:
                    self.op_txs.append(tx["hash"])
                    self.add("tx:" + tx["hash"].lower(), "S1", tx["hash"], n, "transaction from the operator")
            self.scanned += 1
            self.last_tx_block = n
            n += 1

    def on_log(self, l):
        t = l.get("topics") or []
        if not t or l.get("address", "").lower() != self.a.consensus.lower():
            return
        name = NAME_OF.get(t[0].lower())
        if not name:
            return
        txid = t[1].lower() if len(t) > 1 else None
        blk = hexint(l["blockNumber"])
        txh = l.get("transactionHash")
        if name in VOTE_EVENTS:
            if len(t) > 2 and topic_addr(t[2]) in self.ours:
                key = "tx:" + (txh or "").lower()
                self.add(key, "S2", txh, blk, name, txid)
                if txid in self.assigned:
                    self.add(key, "S3", txh, blk, name, txid)
            return
        named = []
        if name in ("TransactionActivated", "TransactionLeaderRotated") and len(t) > 2:
            named = [topic_addr(t[2])]
            self.leader[txid] = named[0]
        elif name == "TransactionLeaderReplaced" and len(t) > 3:
            named = [topic_addr(t[3])]
            self.leader[txid] = named[0]
        elif name == "ValidatorReplaced" and len(t) > 3:
            named = [topic_addr(t[3])]
        elif name == "TransactionReceiptProposed":
            named = decode_addr_array(l.get("data", "0x"), 0)
            if self.leader.get(txid) in self.ours and txh:
                tx = self.rpc.call("eth_getTransactionByHash", txh)
                if tx and (tx.get("from") or "").lower() == self.op:
                    self.add("tx:" + txh.lower(), "S3", txh, blk, name + " (leader duty done)", txid)
        elif name == "AppealStarted":
            named = decode_addr_array(l.get("data", "0x"), 1)
        if any(a in self.ours for a in named):
            self.assigned.add(txid)

    def foreign(self, period=None):
        return [r for r in self.evidence.values()
                if r["kind"] == "foreign" and (period is None or r["period"] == period)]


def decide_from(obs, rpc_error):
    """Decision table rows 2-6 (PREREG 2.3)."""
    if obs is not None and obs.foreign("window"):
        return REFUSE, "foreign_activity"
    if rpc_error:
        return WAIT, "rpc_error"
    if any(r["kind"] == "own_late" for r in obs.evidence.values()):
        return WAIT, "own_late"
    if obs.foreign("settle"):
        return WAIT, "settle_activity"
    if not obs.assigned:
        return (START, "quiet_window_allowed") if obs.a.allow_quiet else (WAIT, "quiet_window")
    return START, "clean"


def check(host, args, cfg):
    rep = {"tool": "glv-doppelganger", "version": VERSION, "mode": "pre-start",
           "validator": short(cfg["validator"], args.full_addresses),
           "operator": short(cfg["operator"], args.full_addresses),
           "window": None, "observed": None, "evidence": [], "rpc_error": None}
    if unit_active(host, args.unit):
        rep.update(answer=WAIT, reason="local_running")
        return rep
    sent = sent_hashes(host, args)
    rep["sent_hashes_known"] = None if sent is None else len(sent)
    if sent is None:
        sent = set()
        rep["notes"] = ["could not read the local node's journal; every transaction counts as foreign"]
    rpc = Rpc(host, cfg["rpc"])
    ours = {a.lower() for a in (cfg["validator"], cfg["operator"]) if a}
    obs, err = None, None
    try:
        b0 = rpc.head()
        b0_ts = hexint(rpc.block(b0)["timestamp"])
        rep["window"] = compute_window(rpc, args, ours, b0, b0_ts)
        t0 = host.now()
        obs = Observer(rpc, args, ours, cfg["operator"].lower(), sent, b0, t0)
        deadline = t0 + rep["window"]["seconds"]
        polls = 0
        while True:
            now = host.now()
            obs.poll(now)
            polls += 1
            if obs.foreign("window"):
                rep["detected_at"] = host.now()
                break
            if now >= deadline:
                break
            host.sleep(min(args.poll, max(0.0, deadline - now)))
    except RpcError as e:
        err = str(e)
    rep["rpc_error"] = err
    if obs is None:
        rep.update(answer=WAIT, reason="rpc_error", rpc_calls=rpc.calls)
        return rep
    rep["observed"] = {"from_block": obs.b0 + 1, "to_block": obs.head, "started_at": obs.t0,
                       "duties_covered": len(obs.assigned), "polls": polls,
                       "operator_nonce_at_start": obs.nonce0, "in_flight_at_start": obs.inflight0,
                       "blocks_scanned_for_operator_txs": obs.scanned, "scan_capped": obs.scan_capped}
    rep["rpc_calls"] = rpc.calls
    rep["evidence"] = sorted(obs.evidence.values(), key=lambda r: (r["block"] is None, r["block"] or 0))
    ff = [r["block_time"] for r in obs.foreign("window") if r["block_time"] is not None]
    if ff:
        rep["first_foreign_block_time"] = min(ff)
    rep["answer"], rep["reason"] = decide_from(obs, err)
    return rep


# --- watch mode --------------------------------------------------------------
def watch(host, args, cfg):
    rpc = Rpc(host, cfg["rpc"])
    ours = {a.lower() for a in (cfg["validator"], cfg["operator"]) if a}
    topics = [[TOPIC[e] for e in VOTE_EVENTS], None, [addr_topic(a) for a in ours]]
    rep = {"tool": "glv-doppelganger", "version": VERSION, "mode": "watch",
           "validator": short(cfg["validator"], args.full_addresses), "foreign": [], "own": 0,
           "rpc_errors": 0, "alerts_sent": 0}
    t_start = host.now()
    last = None
    pending = {}  # tx -> (first seen, record)
    while True:
        now = host.now()
        try:
            head = rpc.head()
            if last is None:
                last = head
            elif head > last:
                for l in rpc.logs(last + 1, head, args.consensus, topics, args.window_chunk):
                    tx = (l.get("transactionHash") or "").lower()
                    if tx and tx not in pending:
                        pending[tx] = (now, {"tx": l.get("transactionHash"), "block": hexint(l["blockNumber"]),
                                             "event": NAME_OF.get(l["topics"][0].lower(), "?"),
                                             "txId": l["topics"][1] if len(l["topics"]) > 1 else None})
                last = head
        except RpcError:
            rep["rpc_errors"] += 1
        if pending:
            sent = sent_hashes(host, args) or set()
            for tx in list(pending):
                seen, rec = pending[tx]
                if tx in sent:
                    rep["own"] += 1
                    del pending[tx]
                elif now - seen >= args.grace:
                    rec["seen_at"] = seen
                    rec["flagged_at"] = now
                    rep["foreign"].append(rec)
                    del pending[tx]
                    if alert(host, args, "Clarke validator: FOREIGN VOTE",
                             "A %s naming this validator was sent by something other than this node "
                             "(tx %s, block %d). Another copy may be running. Find it and stop it."
                             % (rec["event"], rec["tx"], rec["block"])):
                        rep["alerts_sent"] += 1
                    if not args.json:
                        print("FOREIGN VOTE: %s block %d tx %s" % (rec["event"], rec["block"], rec["tx"]),
                              flush=True)
        if args.duration is not None and now - t_start >= args.duration:
            break
        host.sleep(args.poll)
    rep["unresolved"] = len(pending)
    rep["answer"] = REFUSE if rep["foreign"] else START
    rep["reason"] = "foreign_vote" if rep["foreign"] else "no_foreign_vote"
    return rep


# --- alerts and output -------------------------------------------------------
def alert(host, args, title, body):
    topic = os.environ.get("NTFY_TOPIC") or host.read_topic(args.ntfy_topic_file)
    if not topic or args.no_alert:
        return False
    st, _ = host.post("%s/%s" % (args.ntfy_url.rstrip("/"), topic), body.encode(),
                      {"Title": title, "Priority": "urgent"})
    return st == 200


def render_text(rep):
    lines = ["glv-doppelganger %s - is another copy of this validator signing?" % VERSION, ""]
    lines.append("Answer: %s (%s)" % (rep["answer"], rep["reason"]))
    lines.append("Validator %s, operator %s" % (rep.get("validator"), rep.get("operator")))
    w = rep.get("window")
    if w:
        g = w.get("longest_gap_s")
        lines.append("Window: %d s (%s%s; own duties in 7 days: %s)" % (
            w["seconds"], w["source"], ", longest gap %d s" % g if g is not None else "",
            w.get("history_duties")))
    o = rep.get("observed")
    if o:
        lines.append("Watched blocks %d to %d, %d polls, duties assigned in the window: %d" % (
            o["from_block"], o["to_block"], o["polls"], o["duties_covered"]))
    if rep.get("rpc_error"):
        lines.append("Chain RPC problem: %s" % rep["rpc_error"])
    if rep.get("evidence"):
        lines.append("Evidence:")
        for r in rep["evidence"]:
            lines.append("  [%s, %s] %s %s block %s tx %s%s" % (
                r["kind"], r["period"], "+".join(r["signals"]), r["event"], r["block"], r["tx"],
                " txId %s" % r["txId"] if r.get("txId") else ""))
    meaning = {
        START: "No sign of another copy. The node may start.",
        WAIT: "Not proven safe yet. Do not start now; run again (systemd retries on its own).",
        REFUSE: "Something else is acting for this validator. Find and stop the other copy before starting this one.",
    }[rep["answer"]]
    lines += ["", meaning, "Nothing was sent to the chain. No key was read."]
    return "\n".join(lines)


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="glv-doppelganger", description=__doc__.split("\n\n")[0])
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument("--watch", action="store_true", help="run beside a live node and alert on foreign votes")
    p.add_argument("--duration", type=float, help="watch mode: stop after this many seconds")
    p.add_argument("--grace", type=float, default=120, help="watch mode: seconds for a vote's hash to reach the journal (default 120)")
    p.add_argument("--install-dir", default="/opt/genlayer", help="default: /opt/genlayer")
    p.add_argument("--config", help="node config.yaml (default: <install-dir>/current/configs/node/config.yaml)")
    p.add_argument("--rpc", help="chain RPC URL (default: rollup.genlayerchainrpcurl in config.yaml)")
    p.add_argument("--validator", help="validator wallet address (default: from config.yaml)")
    p.add_argument("--operator", help="operator address (default: from config.yaml)")
    p.add_argument("--consensus", default=CLARKE_CONSENSUS, help="consensus contract (default: Clarke ConsensusMainWithFees)")
    p.add_argument("--unit", default="genlayer-node", help="systemd unit of the local node (default: genlayer-node)")
    p.add_argument("--sent-log", help="read locally sent hashes from this file instead of the journal")
    p.add_argument("--journal-since", default="-7d", help="journal period to read sent hashes from (default -7d)")
    p.add_argument("--window", type=float, help="override the window, in seconds")
    p.add_argument("--settle", type=float, default=0, help="seconds at the start whose foreign activity means WAIT, not REFUSE (failover)")
    p.add_argument("--poll", type=float, default=10, help="seconds between polls (default 10)")
    p.add_argument("--allow-quiet", action="store_true", help="answer START even if no duty fell in the window")
    p.add_argument("--max-scan-blocks", type=int, default=2000, help="blocks read in full to find operator transactions (default 2000)")
    p.add_argument("--history-chunk", type=int, default=5000, help="blocks per eth_getLogs call for the 7-day history")
    p.add_argument("--window-chunk", type=int, default=2000, help="blocks per eth_getLogs call while watching")
    p.add_argument("--ntfy-topic-file", default="/root/.ntfy_topic", help="kit's ntfy topic file (default /root/.ntfy_topic)")
    p.add_argument("--ntfy-url", default="https://ntfy.sh", help=argparse.SUPPRESS)
    p.add_argument("--refuse-hold", type=float, default=0,
                   help="after REFUSE, wait this many seconds before exiting (slows systemd's retry loop)")
    p.add_argument("--no-alert", action="store_true", help="do not send a phone alert")
    p.add_argument("--full-addresses", action="store_true", help="print full addresses")
    p.add_argument("--version", action="version", version="glv-doppelganger " + VERSION)
    a = p.parse_args(argv)
    a.config = a.config or os.path.join(a.install_dir, "current/configs/node/config.yaml")
    return a


def load_config(host, args):
    text = host.read_text(args.config)
    y = parse_simple_yaml(text) if text else {}
    cfg = {"rpc": args.rpc or y.get("rollup.genlayerchainrpcurl"),
           "validator": args.validator or y.get("node.validatorWalletAddress"),
           "operator": args.operator or y.get("node.operatorAddress")}
    problems = []
    if not cfg["rpc"] or not re.match(r"https?://", cfg["rpc"]):
        problems.append("no chain RPC URL (config.yaml rollup.genlayerchainrpcurl, or --rpc)")
    for k in ("validator", "operator"):
        if not is_addr(cfg[k]):
            problems.append("no valid %s address (config.yaml, or --%s)" % (k, k))
    if not is_addr(args.consensus):
        problems.append("--consensus is not an address")
    return cfg, problems


def main(argv=None, host=None):
    args = parse_args(argv)
    host = host or Host()
    try:
        cfg, problems = load_config(host, args)
        if problems:
            for p in problems:
                print("glv-doppelganger: " + p, file=sys.stderr)
            return 2
        rep = watch(host, args, cfg) if args.watch else check(host, args, cfg)
    except Refused as e:
        print("glv-doppelganger: %s" % e, file=sys.stderr)
        return 2
    rep["exit_code"] = EXIT[rep["answer"]]
    if not args.watch and rep["answer"] == REFUSE:
        first = next((r for r in rep["evidence"] if r["kind"] == "foreign" and r["period"] == "window"), {})
        rep["alert_sent"] = alert(
            host, args, "Clarke validator: START REFUSED",
            "Another copy of this validator is signing (%s, block %s, tx %s). The node was not started. "
            "Find and stop the other copy." % (first.get("event"), first.get("block"), first.get("tx")))
    print(json.dumps(rep, indent=2) if args.json else render_text(rep) if not args.watch else
          "watch ended: %d foreign vote(s), %d own" % (len(rep["foreign"]), rep["own"]), flush=True)
    if not args.watch and rep["answer"] == REFUSE and args.refuse_hold > 0:
        host.sleep(args.refuse_hold)
    return rep["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
