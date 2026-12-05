"""Minimal JSON-RPC replay server (standard library only).

Serves recorded studionet answers so that each SDK's own read path can be run offline on the
exact records studionet returned. It answers only from the fixture; any other method gets
JSON-RPC -32601 and is logged, so an SDK cannot silently read something that was not recorded.

    python3 -I scripts/replay_server.py <fixture.json> <port> [<calls.log>]

fixture.json: {"eth_chainId": "0x...", "methods": {"<method>": <result>, ...},
               "transactions": {"<hash>": <eth_getTransactionByHash result>}}
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FIX = json.load(open(sys.argv[1]))
PORT = int(sys.argv[2])
LOG = open(sys.argv[3], "a") if len(sys.argv) > 3 else None
TXS = {k.lower(): v for k, v in FIX.get("transactions", {}).items()}


def answer(req):
    m, p = req.get("method"), req.get("params") or []
    if LOG:
        LOG.write(json.dumps({"method": m, "params": p}) + "\n")
        LOG.flush()
    if m == "eth_chainId":
        return {"result": FIX["eth_chainId"]}
    if m == "eth_getTransactionByHash":
        h = str(p[0]).lower() if p else ""
        if h in TXS:
            return {"result": TXS[h]}
        return {"result": None}
    if m in FIX.get("methods", {}):
        return {"result": FIX["methods"][m]}
    return {"error": {"code": -32601, "message": f"Method not found: {m} (not recorded)"}}


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        reqs = body if isinstance(body, list) else [body]
        outs = [{"jsonrpc": "2.0", "id": r.get("id"), **answer(r)} for r in reqs]
        data = json.dumps(outs if isinstance(body, list) else outs[0]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
