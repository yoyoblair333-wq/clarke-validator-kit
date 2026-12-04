"""scripts/throttle_fetch.mjs: spacing, User-Agent, logging, and the tx budget, against a local HTTP server."""
import http.server
import json
import shutil
import subprocess
import threading

import pytest
from conftest import ROOT

NODE = shutil.which("node")


class H(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        H.seen.append(self.headers.get("User-Agent"))
        out = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": "0x" + "00" * 32}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_spacing_ua_log_and_budget(tmp_path):
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/"
    log = tmp_path / "req.jsonl"
    js = tmp_path / "t.mjs"
    js.write_text(f"""
import {{install}} from {json.dumps(str(ROOT / "scripts/throttle_fetch.mjs"))};
install({{log: {json.dumps(str(log))}, minGapMs: 300, txBudget: 1, hostMatch: "127.0.0.1"}});
const call = (m) => fetch({json.dumps(url)}, {{method: "POST", headers: {{"content-type": "application/json"}},
  body: JSON.stringify({{jsonrpc: "2.0", id: 1, method: m, params: []}})}});
const t0 = Date.now();
await Promise.all([call("eth_chainId"), call("eth_blockNumber"), call("eth_sendRawTransaction")]);
const spent = Date.now() - t0;
let refused = false;
try {{ await call("eth_sendRawTransaction"); }} catch (e) {{ refused = /tx budget/.test(e.message); }}
console.log(JSON.stringify({{spent, refused, tx: globalThis.__rjsThrottle.tx}}));
""")
    out = json.loads(subprocess.run([NODE, str(js)], capture_output=True, text=True, check=True).stdout)
    srv.shutdown()
    assert out["spent"] >= 600  # three requests, two gaps of >= 300 ms
    assert out["refused"] is True and out["tx"] == 1
    recs = [json.loads(x) for x in log.read_text().splitlines()]
    assert [r["method"] for r in recs] == ["eth_chainId", "eth_blockNumber", "eth_sendRawTransaction"]
    assert recs[2]["result"].startswith("0x") and "params" not in json.dumps(recs)
    assert all(ua and ua.startswith("glkit-replicate-genlayer-js/") for ua in H.seen)
