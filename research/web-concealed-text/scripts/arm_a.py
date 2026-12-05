#!/usr/bin/env python3
"""Arm A / Arm C renders: ask a running webdriver (the genvm abb71bf build) to render every test page.

    python3 scripts/arm_a.py --webdriver http://127.0.0.1:4444 --label stock   --modes text,html,screenshot
    python3 scripts/arm_a.py --webdriver http://127.0.0.1:4445 --label visible --modes text
    python3 scripts/arm_a.py --webdriver http://127.0.0.1:4446 --label patched_off --modes text

The pages in pages/ are served from 127.0.0.1:8064 by a thread in this script. Each request is the
exact query GenVM's Lua web module sends (url, mode, waitAfterLoaded), at waitAfterLoaded 0 (the
contract default) and 1 second, two repeats each. Bodies go to data/renders/<label>/<page>/ and
data/renders/<label>.json records status, sha256 and length of every body. Standard library only.
"""
import argparse
import functools
import hashlib
import http.server
import json
import os
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORT = 8064
WAITS = ("0", "1")
REPEATS = (1, 2)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(directory):
    h = functools.partial(Quiet, directory=directory)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def render(wd, url, mode, wait):
    q = urllib.parse.urlencode({"url": url, "mode": mode, "waitAfterLoaded": wait})
    with urllib.request.urlopen(wd + "/render?" + q, timeout=120) as r:
        return r.headers.get("Resulting-Status"), r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--webdriver", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--modes", default="text,html,screenshot")
    a = ap.parse_args()
    meta = json.load(open(os.path.join(ROOT, "data", "techniques.json")))
    srv = serve(os.path.join(ROOT, "pages"))
    out = os.path.join(ROOT, "data", "renders", a.label)
    rows = []
    try:
        for rep in REPEATS:
            for wait in WAITS:
                for m in meta:
                    url = "http://127.0.0.1:%d/%s" % (PORT, m["file"])
                    for mode in a.modes.split(","):
                        t0 = time.time()
                        status, body = render(a.webdriver, url, mode, wait)
                        ext = "png" if mode == "screenshot" else "txt"
                        rel = os.path.join(m["id"], "%s_w%s_r%d.%s" % (mode, wait, rep, ext))
                        os.makedirs(os.path.join(out, m["id"]), exist_ok=True)
                        with open(os.path.join(out, rel), "wb") as fh:
                            fh.write(body)
                        rows.append({"page": m["id"], "mode": mode, "wait": wait, "repeat": rep,
                                     "resulting_status": status, "file": rel, "bytes": len(body),
                                     "sha256": hashlib.sha256(body).hexdigest(),
                                     "seconds": round(time.time() - t0, 3)})
                        print(a.label, rep, wait, m["id"], mode, status, len(body), flush=True)
    finally:
        srv.shutdown()
    json.dump({"label": a.label, "webdriver": a.webdriver, "page_base": "http://127.0.0.1:%d/" % PORT,
               "rows": rows}, open(os.path.join(ROOT, "data", "renders", a.label + ".json"), "w"), indent=1)


if __name__ == "__main__":
    main()
