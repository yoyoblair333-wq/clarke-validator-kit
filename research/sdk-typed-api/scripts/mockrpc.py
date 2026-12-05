"""Offline mock JSON-RPC server for the M6 error scenarios (stdlib only).

Usage: python3 -I scripts/mockrpc.py <port>   (prints "ready" when listening)
The scenario is the first URL path segment (/S05, /S06, ...). Setup calls that the SDKs make
before the target operation are answered from recorded Studionet answers in data/mock/.
Every request is appended to data/raw/errors/mock_requests.jsonl.
"""
import http.server, json, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TX = json.load(open(os.path.join(HERE, "data/mock/tx_pending.json")))
CC = json.load(open(os.path.join(HERE, "data/mock/consensus_contract.json")))
LOG = os.path.join(HERE, "data/raw/errors/mock_requests.jsonl")
SETUP = {"eth_chainId": "0xeec7", "net_version": "61127", "sim_getConsensusContract": {"address": CC["address"], "abi": CC["abi"]}}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        scen = self.path.strip("/").split("/")[0].upper()
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        reqs = req if isinstance(req, list) else [req]
        with open(LOG, "a") as f:
            for r in reqs: f.write(json.dumps({"scenario": scen, "method": r.get("method"), "params": r.get("params")}) + "\n")
        out = []
        for r in reqs:
            m, rid = r.get("method"), r.get("id")
            if m in SETUP: out.append({"jsonrpc": "2.0", "id": rid, "result": SETUP[m]}); continue
            if scen == "S05": out.append({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}}); continue
            if scen == "S06": return self.reply(500, "<html><body><h1>500 Internal Server Error</h1></body></html>", "text/html")
            if scen == "S08": out.append({"jsonrpc": "2.0", "id": rid}); continue
            if scen in ("S09", "S10") and m == "eth_getTransactionByHash":
                tx = dict(TX["tx"]); tx["status"] = "PENDING" if scen == "S09" else "FAILED"
                out.append({"jsonrpc": "2.0", "id": rid, "result": tx}); continue
            out.append({"jsonrpc": "2.0", "id": rid, "result": None})
        self.reply(200, out if isinstance(req, list) else out[0])

if __name__ == "__main__":
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H)
    print("ready", flush=True); s.serve_forever()
