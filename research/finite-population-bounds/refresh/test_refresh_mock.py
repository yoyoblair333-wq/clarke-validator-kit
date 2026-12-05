#!/usr/bin/env python3
"""Offline check of refresh_stake_snapshot.py against a local mock JSON-RPC server that
returns ABI-encoded answers. Tests the encoding/decoding only, not the real chain.
Standard library only:  python3 test_refresh_mock.py"""
import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

VALS = {"0x" + "11" * 20: (42000, 0, 0), "0x" + "22" * 20: (43000, 5, 0), "0x" + "33" * 20: (1, 0, 7)}
W = lambda x: format(x, "064x")


def arr(addrs):
    return W(32) + W(len(addrs)) + "".join("0" * 24 + a[2:] for a in addrs)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        m, p = req["method"], req["params"]
        if m == "eth_blockNumber":
            r = "0x10"
        elif m == "eth_getBlockByNumber":
            r = {"timestamp": "0x5"}
        else:
            d = p[0]["data"][2:]
            sel, arg = d[:8], d[8:]
            if sel == "900cf0cf":
                r = "0x" + W(3)
            elif sel == "6863c64f":
                r = "0x" + W(len(VALS))
            elif sel == "799e4e8b":
                r = "0x" + arr(list(VALS))
            elif sel == "2d2f135d":
                r = "0x" + arr(list(VALS)[:2])
            elif sel == "b83f5b39":
                s, dl, ban = VALS["0x" + arg[-40:]]
                r = "0x" + W(ban) + W(0) + W(s * 10 ** 18) + W(0) + W(dl * 10 ** 18) + W(0) * 3 + W(0)
            else:
                r = None
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": r}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
out = os.path.join(tempfile.mkdtemp(), "snap.csv")
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run([sys.executable, "-I", os.path.join(here, "refresh_stake_snapshot.py"), "--rpc",
                f"http://127.0.0.1:{srv.server_port}", "--networks", "clarke", "--out", out], check=True)
rows = list(csv.DictReader(open(out)))
got = {r["validator_wallet"]: (float(r["self_stake_gen"]), float(r["delegated_stake_gen"]), int(r["banned_until_epoch"]), r["selectable"]) for r in rows}
want = {a: (float(s), float(d), b, "1" if i < 2 else "0") for i, (a, (s, d, b)) in enumerate(VALS.items())}
srv.shutdown()
print("mock refresh:", "PASS" if got == want else f"FAIL {got} != {want}")
sys.exit(0 if got == want else 1)
