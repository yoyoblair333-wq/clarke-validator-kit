"""Recording JSON-RPC proxy with a hard transaction cap (standard library only).

Every POST body is forwarded verbatim to UPSTREAM and one JSON line per exchange is appended to LOG:
{seq, label, at, ms, methods, tx_count_after, request, http_status, response, blocked}.

Rules (frozen in PREREG.md):
- a "transaction" is any call to eth_sendRawTransaction, sim_fundAccount or sim_upgradeContractCode
  (batches counted per item). When sending a body would take the count past --tx-cap, the body is NOT sent;
  the proxy answers a JSON-RPC error -32099 "study transaction cap reached".
- admin methods (require_admin_access at Studio v0.123.6) are never forwarded; the proxy answers
  JSON-RPC error -32098 "blocked by study proxy: admin method".
- requests are spaced at least --min-gap seconds apart; HTTP 429 / -32029 back off (Retry-After, else 60 s).
- validator `node_config`, `config`, `plugin_config` and `llm` blocks and the `provider`, `model` and `plugin`
  strings in responses are replaced by "<scrubbed>" before logging (they name model providers).

GET /_stats returns {"tx": n, "requests": m}. POST /_label {"label": "..."} sets the current test id.

python3 -I scripts/txproxy.py --upstream https://studio.genlayer.com/api --port 4271 --log data/integration/studionet/proxy.jsonl
"""
import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UA = "studio-tests-replicated/1"
TX_METHODS = {"eth_sendRawTransaction", "sim_fundAccount", "sim_upgradeContractCode"}
ADMIN = {
    "sim_clearDbTables", "sim_resetDefaultsLlmProviders", "sim_addProvider", "sim_updateProvider",
    "sim_deleteProvider", "sim_createValidator", "sim_replaceValidators", "sim_createRandomValidator",
    "sim_createRandomValidators", "sim_updateValidator", "sim_deleteValidator", "sim_deleteAllValidators",
    "sim_setFinalityWindowTime", "sim_createSnapshot", "sim_restoreSnapshot", "sim_deleteAllSnapshots",
    "sim_updateTransactionStatus", "admin_createTier", "admin_listTiers", "admin_createApiKey",
    "admin_deactivateApiKey", "admin_getApiKeyUsage", "admin_getApiKeyTransactions",
}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def parse(b):
    try:
        return json.loads(b)
    except Exception:
        return {"_raw": b.decode("utf-8", "replace")[:4000]}


SCRUB_BLOCKS = ("node_config", "config", "plugin_config", "llm")  # validator setup and per-model token use
SCRUB_VALUES = ("provider", "model", "plugin")                     # validator model/provider names


def scrub(x):
    if isinstance(x, dict):
        return {k: ("<scrubbed>" if (k in SCRUB_BLOCKS and isinstance(v, (dict, list)))
                    or (k in SCRUB_VALUES and isinstance(v, str)) else scrub(v))
                for k, v in x.items()}
    if isinstance(x, list):
        return [scrub(v) for v in x]
    return x


def methods_of(req):
    items = req if isinstance(req, list) else [req]
    return [i.get("method") for i in items if isinstance(i, dict)]


class State:
    def __init__(self, a):
        self.a, self.lock, self.seq, self.tx, self.req, self.last, self.label = a, threading.Lock(), 0, 0, 0, 0.0, ""


def make_handler(st):
    a = st.a

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, code, body):
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/_stats":
                return self._reply(200, json.dumps({"tx": st.tx, "requests": st.req}).encode())
            self._reply(404, b"{}")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/_label":
                st.label = json.loads(body)["label"]
                return self._reply(200, b'{"ok":true}')
            req = parse(body)
            ms = methods_of(req)
            rid = req.get("id") if isinstance(req, dict) else None
            with st.lock:
                t0, blocked, status = time.time(), None, None
                ntx = sum(1 for m in ms if m in TX_METHODS)
                if any(m in ADMIN for m in ms):
                    blocked = "admin"
                    resp = json.dumps({"jsonrpc": "2.0", "id": rid, "error": {
                        "code": -32098, "message": "blocked by study proxy: admin method"}}).encode()
                    status = 200
                elif st.tx + ntx > a.tx_cap:
                    blocked = "tx_cap"
                    resp = json.dumps({"jsonrpc": "2.0", "id": rid, "error": {
                        "code": -32099, "message": "study transaction cap reached"}}).encode()
                    status = 200
                else:
                    st.tx += ntx
                    for attempt in range(6):
                        gap = a.min_gap - (time.time() - st.last)
                        if gap > 0:
                            time.sleep(gap)
                        st.last = time.time()
                        st.req += 1
                        r = urllib.request.Request(a.upstream, data=body, method="POST", headers={
                            "Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json"})
                        hdrs = {}
                        try:
                            with urllib.request.urlopen(r, timeout=120) as rr:
                                status, hdrs, resp = rr.status, dict(rr.headers), rr.read()
                        except urllib.error.HTTPError as e:
                            status, hdrs, resp = e.code, dict(e.headers or {}), e.read()
                        except Exception as e:
                            status, resp = 598, json.dumps({"proxy_error": repr(e)[:300]}).encode()
                        pj = parse(resp)
                        limited = status == 429 or (isinstance(pj, dict) and isinstance(pj.get("error"), dict)
                                                    and pj["error"].get("code") == -32029)
                        if (limited or status in (502, 503, 504, 598)) and attempt < 5 and ntx == 0:
                            ra = {k.lower(): v for k, v in hdrs.items()}.get("retry-after")
                            try:
                                time.sleep(max(5.0, float(ra)))
                            except (TypeError, ValueError):
                                time.sleep(60.0 if limited else 15.0 * (attempt + 1))
                            continue
                        break
                st.seq += 1
                rec = {"seq": st.seq, "label": st.label, "at": now(), "ms": int((time.time() - t0) * 1000),
                       "methods": ms, "tx_count_after": st.tx, "blocked": blocked,
                       "request": scrub(req), "http_status": status, "response": scrub(parse(resp))}
                with open(a.log, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True) + "\n")
            self._reply(status if status < 590 else 502, resp)

    return H


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--upstream", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--min-gap", type=float, default=0.5)
    p.add_argument("--tx-cap", type=int, default=40)
    a = p.parse_args()
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(State(a))).serve_forever()


if __name__ == "__main__":
    main()
