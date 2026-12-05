"""Recording JSON-RPC proxy in front of studionet. Standard library only.

    python3 -I scripts/rpcproxy.py --port 8547 --log data/requests.jsonl --rawtx data/rawtx

Every HTTP POST from any tool (genlayer-py, genlayer-js, the CLI, the run scripts) is appended
to the log as one JSON line: sequence number, UTC time, the tool tag (from the URL path,
/<tag>/api), the JSON-RPC method(s), HTTP status, JSON-RPC error code, sizes and the sha256
of request and response bodies. The full response is kept for gen_* methods and
eth_getTransactionByHash (they carry the results); the signed transaction of every
eth_sendRawTransaction is gzipped into --rawtx, so its code bytes can be decoded offline.
The proxy refuses to forward request number LIMIT+1 (default 150, PREREGISTRATION.md s.9).
A tool tag ending in "-capture" has its eth_sendRawTransaction kept but not forwarded.
"""
import argparse
import gzip
import hashlib
import http.server
import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

UPSTREAM = "https://studio.genlayer.com/api"
UA = "glkit-rce2e/1.0 (GenLayer validator kit research; rust-contracts-e2e)"
KEEP = ("gen_", "eth_getTransactionByHash", "eth_getTransactionReceipt", "eth_sendRawTransaction", "sim_")
LOCK = threading.Lock()
STATE = {"n": 0}


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        tag = self.path.strip("/").split("/")[0] or "untagged"
        try:
            req = json.loads(body)
        except Exception:
            req = None
        calls = req if isinstance(req, list) else [req] if isinstance(req, dict) else []
        methods = [c.get("method") for c in calls]
        with LOCK:
            STATE["n"] += 1
            n = STATE["n"]
        rec = {"n": n, "t": utc(), "tool": tag, "methods": methods, "req_bytes": len(body),
               "req_sha256": hashlib.sha256(body).hexdigest()}
        if n > ARGS.limit:
            out = json.dumps({"jsonrpc": "2.0", "id": calls[0].get("id") if calls else None,
                              "error": {"code": -32099, "message": "rce2e budget exhausted"}}).encode()
            rec.update({"forwarded": False, "http": 200})
            self._reply(200, out, rec)
            return
        for c in calls:
            if c.get("method") == "eth_sendRawTransaction":
                raw = c["params"][0]
                h = hashlib.sha256(bytes.fromhex(raw[2:])).hexdigest()
                with gzip.open(os.path.join(ARGS.rawtx, f"{n:03d}_{tag}.hex.gz"), "wt") as f:
                    f.write(raw)
                rec["rawtx_file"] = f"{n:03d}_{tag}.hex.gz"
                rec["rawtx_sha256"] = h
        if tag.endswith("-capture") and "eth_sendRawTransaction" in methods:
            # capture mode: keep the signed transaction, never forward it (no transaction is created)
            out = json.dumps({"jsonrpc": "2.0", "id": calls[0].get("id"),
                              "error": {"code": -32097, "message": "rce2e capture mode: not forwarded"}}).encode()
            rec.update({"forwarded": False, "http": 200, "captured": True})
            self._reply(200, out, rec)
            return
        t0 = time.monotonic()
        while True:
            r = urllib.request.Request(UPSTREAM, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
            try:
                with urllib.request.urlopen(r, timeout=180) as resp:
                    status, out = resp.status, resp.read()
            except urllib.error.HTTPError as e:
                status, out = e.code, e.read()
            except Exception as e:
                status, out = 599, json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32098, "message": str(e)[:200]}}).encode()
            if status == 429 or b"-32029" in out[:400]:
                rec.setdefault("rate_limited", 0)
                rec["rate_limited"] += 1
                time.sleep(60)
                continue
            break
        rec.update({"forwarded": True, "http": status, "ms": int((time.monotonic() - t0) * 1000),
                    "resp_bytes": len(out), "resp_sha256": hashlib.sha256(out).hexdigest()})
        try:
            parsed = json.loads(out)
            items = parsed if isinstance(parsed, list) else [parsed]
            errs = [i.get("error") for i in items if isinstance(i, dict) and i.get("error")]
            if errs:
                rec["rpc_error"] = [{"code": e.get("code"), "message": str(e.get("message"))[:300]} for e in errs]
            if any(m and m.startswith(KEEP) for m in methods):
                rec["resp"] = parsed
                if calls and calls[0].get("method", "").startswith("gen_call"):
                    rec["req"] = req
        except Exception:
            pass
        self._reply(status, out, rec)

    def _reply(self, status, out, rec):
        with LOCK:
            with open(ARGS.log, "a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8547)
    ap.add_argument("--log", required=True)
    ap.add_argument("--rawtx", required=True)
    ap.add_argument("--limit", type=int, default=150)
    ARGS = ap.parse_args()
    os.makedirs(ARGS.rawtx, exist_ok=True)
    if os.path.exists(ARGS.log):
        STATE["n"] = sum(1 for _ in open(ARGS.log))
    http.server.ThreadingHTTPServer(("127.0.0.1", ARGS.port), H).serve_forever()
