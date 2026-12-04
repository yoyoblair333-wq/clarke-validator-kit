"""A stand-in for the Telegram Bot API, on 127.0.0.1 only.

It answers getUpdates and sendMessage the way the real API documents them:
updates have increasing update_id, `offset` confirms everything below it, and
offset -1 returns only the newest update. Tests push messages into it as if a
person had typed them, and read back what the bot sent."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "123456789:AAFakeTokenForTestsOnly_abcdefghijklmnopqrs"


class FakeTelegram:
    def __init__(self, token=TOKEN):
        self.token = token
        self.updates = []          # every update ever queued
        self.sent = []             # (chat_id, text) the bot sent
        self.requests = []         # (method, payload)
        self.next_id = 1000
        self.next_msg = 1
        self.redeliver = False     # misbehave: ignore offset and send everything again
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n) or b"{}")
                prefix = "/bot%s/" % fake.token
                if not self.path.startswith(prefix):
                    return self._reply(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})
                method = self.path[len(prefix):]
                fake.requests.append((method, body))
                if method == "sendMessage":
                    fake.sent.append((body["chat_id"], body["text"]))
                    return self._reply(200, {"ok": True, "result": {"message_id": len(fake.sent)}})
                if method == "getUpdates":
                    off = body.get("offset") or 0
                    if off == -1:
                        res = fake.updates[-1:]
                    elif fake.redeliver:
                        res = list(fake.updates)
                    else:
                        res = [u for u in fake.updates if u["update_id"] >= off]
                    return self._reply(200, {"ok": True, "result": res})
                return self._reply(404, {"ok": False, "description": "Not Found"})

            def _reply(self, code, doc):
                data = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        self.t = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.t.start()

    def push(self, chat_id, text, date, user_id=None, is_bot=False):
        self.next_id += 1
        self.next_msg += 1
        u = {"update_id": self.next_id,
             "message": {"message_id": self.next_msg, "date": int(date), "text": text,
                         "chat": {"id": chat_id, "type": "private"},
                         "from": {"id": user_id if user_id is not None else chat_id, "is_bot": is_bot,
                                  "first_name": "x"}}}
        self.updates.append(u)
        return u

    def to(self, chat_id):
        return [t for c, t in self.sent if c == chat_id]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
