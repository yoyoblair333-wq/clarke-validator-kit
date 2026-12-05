"""Recording JSON-RPC proxy (standard library only).

Forwards each POST body verbatim to UPSTREAM and appends one JSON line per exchange to LOG:
{seq, arm, label, at, ms, request (parsed JSON or {"_raw": text}), http_status, headers, response, attempts}.
The current scenario label is set by POST /_label {"label": "..."}.

For a remote upstream (studionet) it spaces requests MIN_GAP seconds apart, backs off on HTTP 429 or a
JSON-RPC error -32029 (honouring Retry-After, 60 s if absent), and refuses to send more than CAP requests.

python3 -I harness/rpcproxy.py --arm S --upstream https://studio.genlayer.com/api --port 4201 --log data/logs/S.jsonl
"""
import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UA = "glsim-conformance/1"
KEEP_HEADERS = ("content-type", "server", "retry-after", "x-ratelimit-limit", "x-ratelimit-remaining",
                "x-ratelimit-reset", "x-studio-version", "x-version", "x-request-id", "cf-cache-status")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


class State:
    def __init__(self, a):
        self.a = a
        self.lock = threading.Lock()
        self.seq = 0
        self.label = "unlabelled"
        self.last = 0.0
        self.sent = 0


def parse(b):
    try:
        return json.loads(b)
    except Exception:
        return {"_raw": b.decode("utf-8", "replace")}


def make_handler(st):
    a = st.a
    remote = a.upstream.startswith("https://")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, code, body, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n)
            if self.path == "/_label":
                st.label = json.loads(body)["label"]
                return self._reply(200, b'{"ok":true}')
            if self.path == "/_stats":
                return self._reply(200, json.dumps({"sent": st.sent}).encode())
            with st.lock:  # one upstream request at a time keeps the log order exact
                attempts = []
                t0 = time.time()
                status, hdrs, resp = None, {}, b""
                for attempt in range(7):
                    if remote:
                        if st.sent >= a.cap:
                            status, resp = 599, b'{"proxy_error":"request cap reached"}'
                            break
                        gap = a.min_gap - (time.time() - st.last)
                        if gap > 0:
                            time.sleep(gap)
                        st.last = time.time()
                        st.sent += 1
                    req = urllib.request.Request(a.upstream, data=body, method="POST", headers={
                        "Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json"})
                    try:
                        with urllib.request.urlopen(req, timeout=120) as r:
                            status, hdrs, resp = r.status, dict(r.headers), r.read()
                    except urllib.error.HTTPError as e:
                        status, hdrs, resp = e.code, dict(e.headers or {}), e.read()
                    except Exception as e:  # network failure
                        status, hdrs, resp = 598, {}, json.dumps({"proxy_error": repr(e)[:300]}).encode()
                    low = {k.lower(): v for k, v in hdrs.items()}
                    limited = status == 429
                    if not limited and remote:
                        pj = parse(resp)
                        items = pj if isinstance(pj, list) else [pj]
                        limited = any(isinstance(i, dict) and isinstance(i.get("error"), dict)
                                      and i["error"].get("code") == -32029 for i in items)
                    attempts.append({"status": status, "limited": limited, "retry_after": low.get("retry-after")})
                    if remote and (limited or status in (502, 503, 504, 598)) and attempt < 6:
                        wait = 60.0
                        try:
                            wait = max(5.0, float(low.get("retry-after")))
                        except (TypeError, ValueError):
                            wait = 60.0 if limited else 15.0 * (attempt + 1)
                        time.sleep(wait)
                        continue
                    break
                st.seq += 1
                low = {k.lower(): v for k, v in hdrs.items()}
                rec = {"seq": st.seq, "arm": a.arm, "label": st.label, "at": now(), "ms": int((time.time() - t0) * 1000),
                       "request": parse(body), "http_status": status,
                       "headers": {k: low[k] for k in KEEP_HEADERS if k in low},
                       "response": parse(resp), "attempts": attempts}
                with open(a.log, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True) + "\n")
            ctype = low.get("content-type", "application/json")
            self._reply(status if status < 590 else 502, resp, ctype)

    return H


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    p.add_argument("--upstream", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--min-gap", type=float, default=2.0)
    p.add_argument("--cap", type=int, default=400)
    a = p.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(State(a)))
    srv.serve_forever()


main()
