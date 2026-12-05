"""Offline check of the cap and the admin block in scripts/txproxy.py, against a local stub upstream (no network).

python3 -I scripts/txproxy_selftest.py data/integration/proxy_selftest.json
Sends 42 sim_fundAccount, 1 sim_createRandomValidators and 1 eth_chainId. Expected: 40 transactions forwarded,
2 refused with -32099, the admin call refused with -32098 and never forwarded, the read forwarded.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

seen = []


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(b["method"])
        out = json.dumps({"jsonrpc": "2.0", "id": b.get("id"), "result": "0x1"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


stub = ThreadingHTTPServer(("127.0.0.1", 4272), Stub)
threading.Thread(target=stub.serve_forever, daemon=True).start()
log = os.path.join(tempfile.mkdtemp(), "p.jsonl")
here = os.path.dirname(os.path.abspath(__file__))
p = subprocess.Popen([sys.executable, "-I", os.path.join(here, "txproxy.py"), "--upstream", "http://127.0.0.1:4272/",
                      "--port", "4273", "--log", log, "--min-gap", "0"])
time.sleep(1)


def call(m):
    r = urllib.request.Request("http://127.0.0.1:4273/api", data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": []}).encode(),
                               headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(r).read())


answers = [call("sim_fundAccount") for _ in range(42)] + [call("sim_createRandomValidators"), call("eth_chainId")]
p.terminate()
res = {
    "forwarded_fund": seen.count("sim_fundAccount"),
    "refused_cap": sum(1 for a in answers if a.get("error", {}).get("code") == -32099),
    "admin_forwarded": seen.count("sim_createRandomValidators"),
    "admin_refused": answers[42].get("error", {}).get("code") == -32098,
    "read_forwarded": seen.count("eth_chainId"),
}
res["pass"] = res == {**res, "forwarded_fund": 40, "refused_cap": 2, "admin_forwarded": 0, "admin_refused": True, "read_forwarded": 1}
json.dump(res, open(sys.argv[1], "w"), indent=1)
print(res)
