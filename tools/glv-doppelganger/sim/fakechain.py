"""A pretend GenLayer chain for the glv-doppelganger tests and bench.

A Chain holds block timestamps, transactions and consensus logs. A small HTTP
server answers the six read-only JSON-RPC methods the tool uses (and records
every call), plus ntfy-style POSTs so alerts can be counted. Time is virtual:
the head block is the last block whose timestamp is <= clock.t, and the fake
host's sleep() moves the clock forward, so a 15-minute window runs in
milliseconds.
"""
import bisect
import http.server
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import glv_doppelganger as gd  # noqa: E402

CONSENSUS = gd.CLARKE_CONSENSUS


class Clock:
    def __init__(self, t):
        self.t = float(t)


def h32(tag, i):
    """Deterministic 32-byte hex id."""
    import hashlib
    return "0x" + hashlib.sha256(("%s:%d" % (tag, i)).encode()).hexdigest()


def word(n):
    return "%064x" % n


def addr_word(a):
    return "0" * 24 + a.lower()[2:]


def encode_addr_array(addrs, lead_words=()):
    """ABI data: lead words, then an offset word pointing at the address[] tail."""
    head = [word(x) for x in lead_words]
    off = (len(head) + 1) * 32
    return "0x" + "".join(head) + word(off) + word(len(addrs)) + "".join(addr_word(a) for a in addrs)


class Chain:
    def __init__(self, block_ts):
        self.block_ts = list(block_ts)            # index = block number
        self.txs = {}                              # block -> [tx]
        self.tx_by_hash = {}
        self.sender_blocks = {}                    # addr -> sorted blocks (one entry per tx)
        self.logs = []                             # (block, idx, log)
        self.extra_nonce = {}                      # addr -> sorted [(block, +n)]
        self.pending_extra = {}                    # addr -> pending - latest
        self.clock = Clock(block_ts[0])
        self.calls = []
        self.alerts = []
        self.fail = None                           # fn(method, params, t) -> bool
        self._sorted = True
        self._n = 0

    # -- building -----------------------------------------------------------
    def block_at(self, t):
        """First block with timestamp >= t."""
        return bisect.bisect_left(self.block_ts, t)

    def add_tx(self, block, sender, tag):
        self._n += 1
        tx = {"hash": h32(tag, self._n), "from": sender.lower(), "to": CONSENSUS.lower(),
              "blockNumber": hex(block)}
        self.txs.setdefault(block, []).append(tx)
        self.tx_by_hash[tx["hash"]] = tx
        bisect.insort(self.sender_blocks.setdefault(sender.lower(), []), block)
        return tx["hash"]

    def add_log(self, block, txhash, topics, data="0x"):
        self._n += 1
        self.logs.append((block, self._n, {"address": CONSENSUS, "topics": topics, "data": data,
                                            "blockNumber": hex(block), "transactionHash": txhash,
                                            "logIndex": hex(self._n)}))
        self._sorted = False

    def event(self, t, sender, name, txid, addr_topics=(), data="0x", tag="tx"):
        """One transaction from `sender` at time t emitting one consensus event."""
        b = self.block_at(t)
        txh = self.add_tx(b, sender, tag)
        self.add_log(b, txh, [gd.TOPIC[name], txid] + [gd.addr_topic(a) for a in addr_topics], data)
        return b, txh

    def finish(self):
        self.logs.sort(key=lambda x: (x[0], x[1]))
        self._log_blocks = [x[0] for x in self.logs]
        self._sorted = True

    # -- answering ------------------------------------------------------------
    def head(self):
        return bisect.bisect_right(self.block_ts, self.clock.t) - 1

    def nonce(self, addr, tag):
        addr = addr.lower()
        h = self.head()
        n = bisect.bisect_right(self.sender_blocks.get(addr, []), h)
        n += sum(k for b, k in self.extra_nonce.get(addr, []) if b <= h)
        if tag == "pending":
            n += self.pending_extra.get(addr, 0)
        return n

    def block(self, n, full):
        if n < 0 or n > self.head():
            return None
        txs = self.txs.get(n, [])
        return {"number": hex(n), "timestamp": hex(self.block_ts[n]),
                "transactions": [dict(t) for t in txs] if full else [t["hash"] for t in txs]}

    def get_logs(self, f):
        if not self._sorted:
            self.finish()
        a, b = int(f["fromBlock"], 16), int(f["toBlock"], 16)
        b = min(b, self.head())
        topics = f.get("topics") or []
        out = []
        i = bisect.bisect_left(self._log_blocks, a)
        j = bisect.bisect_right(self._log_blocks, b)
        for _, _, l in self.logs[i:j]:
            if f.get("address") and l["address"].lower() != f["address"].lower():
                continue
            ok = True
            for k, want in enumerate(topics):
                if want is None:
                    continue
                want = [w.lower() for w in (want if isinstance(want, list) else [want])]
                if len(l["topics"]) <= k or l["topics"][k].lower() not in want:
                    ok = False
                    break
            if ok:
                out.append(l)
        return out

    def answer(self, method, params):
        self.calls.append(method)
        if self.fail and self.fail(method, params, self.clock.t):
            raise ValueError("planted failure")
        if method == "eth_chainId":
            return hex(4221)
        if method == "eth_blockNumber":
            return hex(self.head())
        if method == "eth_getBlockByNumber":
            return self.block(int(params[0], 16), bool(params[1]))
        if method == "eth_getLogs":
            return self.get_logs(params[0])
        if method == "eth_getTransactionCount":
            return hex(self.nonce(params[0], params[1]))
        if method == "eth_getTransactionByHash":
            return self.tx_by_hash.get(params[0])
        raise KeyError(method)


class Server:
    """Serves one Chain over HTTP on 127.0.0.1."""

    def __init__(self, chain):
        self.chain = chain
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                if self.path.startswith("/ntfy/"):
                    outer.chain.alerts.append({"topic": self.path[6:], "title": self.headers.get("Title"),
                                               "priority": self.headers.get("Priority"),
                                               "body": body.decode()})
                    return self._send(200, "{}")
                try:
                    req = json.loads(body)
                    res = outer.chain.answer(req["method"], req.get("params") or [])
                    doc = {"jsonrpc": "2.0", "id": req.get("id"), "result": res}
                except KeyError:
                    doc = {"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "method not found"}}
                except ValueError:
                    return self._send(503, "unavailable")
                return self._send(200, json.dumps(doc))

            def _send(self, code, text):
                data = text.encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/" % self.httpd.server_address[1]
        self.ntfy = "http://127.0.0.1:%d/ntfy" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class FakeHost(gd.Host):
    """The tool's Host with a virtual clock and a scripted systemd/journal."""

    def __init__(self, chain, unit_state="inactive", journal="", journal_fn=None):
        self.chain = chain
        self.unit_state = unit_state
        self.journal = journal
        self.journal_fn = journal_fn
        self.commands = []

    def now(self):
        return self.chain.clock.t

    def sleep(self, s):
        self.chain.clock.t += s

    def run(self, argv, timeout=60):
        if not any(tuple(argv[:len(a)]) == a for a in gd.ALLOWED_COMMANDS):
            raise gd.Refused("command not on the read-only allowlist: %s" % argv[0])
        self.commands.append(list(argv))
        if argv[0] == "systemctl":
            return (0 if self.unit_state == "active" else 3), self.unit_state + "\n"
        text = self.journal_fn(self.now()) if self.journal_fn else self.journal
        return 0, text
