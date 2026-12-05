"""Exercise live mode against a local mock JSON-RPC server built from the committed snapshot.

This checks the request encoding and comparison logic only. It is NOT a test against the
real chain (unreachable from the build sandbox)."""
import gzip
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from glnetdiff.keccak import selector  # noqa: E402
from glnetdiff.live import live_check  # noqa: E402


def run(tamper=None):
    snap = json.load(gzip.open(os.path.join(os.path.dirname(HERE), "results", "snapshot.json.gz"), "rt"))
    dep = snap["deployments"]["clarke"]
    book = {k: v["address"] for k, v in dep["book"].items()}
    if tamper:
        book[tamper] = "0x" + "11" * 20
    commit = dep["readme"]["commitment"]["value"]
    sel_get, sel_mc = selector("getAddress(string)")[2:], selector("manifestCommitment()")[2:]

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["content-length"])))
            m, p = req["method"], req["params"]
            if m == "eth_chainId":
                res = hex(4221)
            elif m == "eth_getCode":
                res = "0x6001"
            elif m == "eth_call":
                data = p[0]["data"][2:]
                if data.startswith(sel_mc):
                    res = commit
                elif data.startswith(sel_get):
                    raw = bytes.fromhex(data[8:])
                    n = int.from_bytes(raw[32:64], "big")
                    key = raw[64:64 + n].decode()
                    res = "0x" + "00" * 12 + book.get(key, "0x" + "00" * 20)[2:].lower()
                else:
                    res = "0x"
            body = json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": res}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        rows = live_check("http://127.0.0.1:%d" % srv.server_port, dep, snap["docs"]["manifests"]["clarke"])
    finally:
        srv.shutdown()
    return [r for r in rows if not r.get("ok")], len(rows)


if __name__ == "__main__":
    os.environ["NO_PROXY"] = "127.0.0.1"
    bad, n = run()
    bad2, _ = run(tamper="Staking")
    ok = not bad and len(bad2) == 1 and bad2[0]["check"] == "getAddress(Staking)"
    print(json.dumps({"checks": n, "clean_failures": len(bad), "tampered_failures": [b["check"] for b in bad2], "pass": ok}, indent=1))
    sys.exit(0 if ok else 1)
