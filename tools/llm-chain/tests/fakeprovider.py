"""A local fake LLM provider for tests. One server per backend, behaviour chosen by model name.

Model names (any provider type):
  ok-*          normal answer
  rl-*          429 with rate-limit headers
  err5-*        500
  over-*        503
  slow-*        sleeps longer than the test timeout
  missing-*     200 JSON without the answer field
  badjson-*     200 with a non-JSON body
  nocredit-*    402
  auth-*        401 whose error message echoes the key it was sent
OpenRouter-style GET /v1/key returns self.credit (a dict) under "data".
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeProvider:
    def __init__(self, slow_seconds=2.0):
        self.requests = []
        self.credit = None
        self.slow_seconds = slow_seconds
        fp = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, headers=None, raw=False):
                data = body if raw else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):
                fp.requests.append({"method": "GET", "path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": None})
                if self.path.endswith("/v1/key") and fp.credit is not None:
                    return self._send(200, {"data": fp.credit})
                if self.path.endswith("/v1/credits"):
                    return self._send(403, {"error": {"message": "Only management keys can perform this operation"}})
                return self._send(404, {"error": "not found"})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                fp.requests.append({"method": "POST", "path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                if "/v1beta/models/" in self.path:
                    model = self.path.split("/v1beta/models/", 1)[1].split(":", 1)[0]
                    kind = "google"
                elif self.path.endswith("/v1/messages"):
                    model, kind = body.get("model", ""), "anthropic"
                elif self.path.endswith("/api/generate"):
                    model, kind = body.get("model", ""), "ollama"
                else:
                    model, kind = body.get("model", ""), "openai"
                key = (self.headers.get("Authorization") or "").replace("Bearer ", "") or \
                    self.headers.get("x-api-key") or self.headers.get("x-goog-api-key") or ""

                if model.startswith("rl-"):
                    return self._send(429, {"error": {"message": "Rate limit exceeded"}},
                                      {"x-ratelimit-remaining-requests": "0", "x-ratelimit-remaining-tokens": "0",
                                       "retry-after": "20"})
                if model.startswith("err5-"):
                    return self._send(500, {"error": {"message": "internal error"}})
                if model.startswith("over-"):
                    return self._send(503, {"error": {"message": "overloaded"}})
                if model.startswith("slow-"):
                    time.sleep(fp.slow_seconds)
                if model.startswith("missing-"):
                    return self._send(200, {"choices": [], "candidates": [], "content": []})
                if model.startswith("badjson-"):
                    return self._send(200, b"<html>gateway</html>", raw=True)
                if model.startswith("nocredit-"):
                    return self._send(402, {"error": {"message": "Insufficient credits"}})
                if model.startswith("auth-"):
                    return self._send(401, {"error": {"message": "Incorrect API key provided: %s" % key}})
                hdr = {"x-ratelimit-remaining-requests": "499", "x-ratelimit-remaining-tokens": "99000"}
                if kind == "anthropic":
                    return self._send(200, {"content": [{"type": "text", "text": "OK"}], "stop_reason": "end_turn"},
                                      {"anthropic-ratelimit-requests-remaining": "49"})
                if kind == "google":
                    return self._send(200, {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})
                if kind == "ollama":
                    return self._send(200, {"response": "OK", "done": True})
                return self._send(200, {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}]}, hdr)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
