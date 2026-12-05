#!/usr/bin/env python3
"""Local servers for the failover harness. Nothing here talks to the internet.

    fixtures.py page   <bind_ip> <port> <pages_dir> <delay_s>   control page, answered after delay_s
    fixtures.py status <port> <code>                             a sidecar stand-in that answers every request with <code>
    fixtures.py slow   <port> <upstream_port> <delay_s>          a live but slow sidecar: holds each request delay_s,
                                                                 then forwards it to the real sidecar on upstream_port
    fixtures.py hang   <port>                                    accepts and reads requests, never answers
    fixtures.py ok     <port> [delay_s]                          answers like a healthy sidecar (200, Resulting-Status 200)
"""
import http.server
import os
import socketserver
import sys
import time
import urllib.request


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 512


def quiet(cls):
    cls.log_message = lambda *a, **k: None
    cls.protocol_version = "HTTP/1.1"
    return cls


def page(bind_ip, port, pages_dir, delay_s):
    @quiet
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = os.path.basename(self.path.split("?")[0]) or "control.html"
            path = os.path.join(pages_dir, name)
            if not os.path.isfile(path):
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            time.sleep(delay_s)
            body = open(path, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
    Server((bind_ip, int(port)), H).serve_forever()


def status(port, code):
    @quiet
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"error":"injected sidecar failure"}'
            self.send_response(int(code))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    Server(("127.0.0.1", int(port)), H).serve_forever()


def slow(port, upstream_port, delay_s):
    @quiet
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(float(delay_s))
            try:
                r = urllib.request.urlopen("http://127.0.0.1:%s%s" % (upstream_port, self.path), timeout=600)
                code, rs, body = r.status, r.headers.get("Resulting-Status"), r.read()
            except urllib.error.HTTPError as e:
                code, rs, body = e.code, e.headers.get("Resulting-Status"), e.read()
            try:
                self.send_response(code)
                if rs:
                    self.send_header("Resulting-Status", rs)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass  # the caller gave up long ago
    Server(("127.0.0.1", int(port)), H).serve_forever()


def hang(port):
    @quiet
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(10 ** 6)
    Server(("127.0.0.1", int(port)), H).serve_forever()


def ok(port, delay_s=0.0):
    @quiet
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(float(delay_s))
            body = b"stub sidecar ok"
            self.send_response(200)
            self.send_header("Resulting-Status", "200")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    Server(("127.0.0.1", int(port)), H).serve_forever()


if __name__ == "__main__":
    kind, args = sys.argv[1], sys.argv[2:]
    {"page": lambda: page(args[0], args[1], args[2], float(args[3])),
     "status": lambda: status(*args),
     "slow": lambda: slow(*args),
     "hang": lambda: hang(*args),
     "ok": lambda: ok(*args)}[kind]()
