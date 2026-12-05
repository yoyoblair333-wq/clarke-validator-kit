"""A fake chain-4221 JSON-RPC server and a fake ntfy server for the glv-protocol-watch tests.

The chain holds logs encoded here from watchlist.json (topics recomputed with the tool's
own Keccak) and a head state (slots, views). eth_getLogs honours the address, topic and
block filter like a real node. Every request is recorded, so the tests can check that
only read methods were used.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from glv_protocol_watch import SLOTS, VIEW, khex

ZERO = "0x" + "0" * 40


def word_addr(a):
    return "0x" + "0" * 24 + a[2:].lower()


def word_uint(n):
    return "0x%064x" % n


class Chain:
    def __init__(self, wl):
        self.wl = wl
        self.logs = []
        self.head = 800000
        self.slots = {}  # (address, slot) -> word
        self.calls = {}  # (address, selector) -> word
        self.requests = []
        self.down = False
        self.n = 0

    # ---- logs
    def log(self, address, name, args, block, tx=None, field_names=None):
        ev = self.wl.events[name]
        ins = [dict(i) for i in ev["inputs"]]
        if field_names:
            for k, n in enumerate(field_names):
                ins[k]["name"] = n
        topics = [ev["topic0"]]
        data = ""
        for i in ins:
            v = args[i["name"]]
            if i["indexed"]:
                if i["type"] == "address":
                    topics.append(word_addr(v))
                elif i["type"] == "string":
                    topics.append(khex(v))
                elif i["type"] == "bytes4":
                    topics.append(v + "0" * 56)
                elif i["type"] in ("bytes32",):
                    topics.append(v)
                else:
                    topics.append(word_uint(int(v)))
            else:
                if i["type"] == "address":
                    data += word_addr(v)[2:]
                elif i["type"] == "bytes32":
                    data += v[2:]
                else:
                    data += word_uint(int(v))[2:]
        self.n += 1
        entry = {"address": address, "topics": topics, "data": "0x" + data, "blockNumber": hex(block), "logIndex": hex(self.n % 7),
                 "transactionHash": tx or "0x%064x" % (block * 1000 + self.n), "removed": False}
        self.logs.append(entry)
        return entry

    # ---- state
    def set_proxy(self, address, impl, admin):
        self.slots[(address, SLOTS["implementation"])] = word_addr(impl)
        self.slots[(address, SLOTS["admin"])] = word_addr(admin or ZERO)

    def set_call(self, address, fn, word):
        self.calls[(address, VIEW[fn])] = word

    def baseline(self, dep, admin_of=None):
        d = self.wl.doc["deployments"][dep]
        for p in d["proxies"]:
            e = p["entries"][0]
            self.set_proxy(p["address"], e["implementation"], e["admin"] or (admin_of(p) if admin_of else ZERO))
        self.set_call(d["addressManager"], "isSealed", word_uint(1))
        self.set_call(d["addressManager"], "manifestCommitment", d["manifestCommitment"])
        for k in ("governancePause", "feeManager"):
            if d.get(k):
                self.set_call(d[k], "paused", word_uint(0))

    # ---- JSON-RPC
    def answer(self, method, params):
        self.requests.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            addrs = {a.lower() for a in f["address"]}
            t0 = set(f["topics"][0])
            return [l for l in self.logs if lo <= int(l["blockNumber"], 16) <= hi and l["address"].lower() in addrs and l["topics"][0] in t0]
        if method == "eth_getStorageAt":
            return self.slots.get((params[0].lower(), params[1]), "0x" + "0" * 64)
        if method == "eth_call":
            return self.calls.get((params[0]["to"].lower(), params[0]["data"]), "0x" + "0" * 64)
        if method == "eth_getBlockByNumber":
            return {"number": params[0], "timestamp": hex(1796000000)}
        return None


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        srv = self.server
        if self.path.startswith("/ntfy/"):
            srv.alerts.append({"topic": self.path[len("/ntfy/"):], "title": self.headers.get("Title"), "priority": self.headers.get("Priority"), "body": body.decode()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")
            return
        if srv.chain.down:
            self.send_response(502)
            self.end_headers()
            return
        req = json.loads(body)
        res = srv.chain.answer(req["method"], req.get("params") or [])
        out = json.dumps({"jsonrpc": "2.0", "id": req.get("id"), "result": res} if res is not None else {"jsonrpc": "2.0", "id": req.get("id"), "error": {"code": -32601, "message": "method not found"}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class Server:
    def __init__(self, chain):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.chain = chain
        self.httpd.alerts = []
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.t.start()
        port = self.httpd.server_address[1]
        self.rpc = "http://127.0.0.1:%d/rpc" % port
        self.ntfy = "http://127.0.0.1:%d/ntfy" % port

    @property
    def alerts(self):
        return self.httpd.alerts

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
