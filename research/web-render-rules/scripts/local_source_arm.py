#!/usr/bin/env python3
"""Arm L (source build): the same specs through genvm abb71bf's webdriver, run locally.

    python3 scripts/local_source_arm.py <webdriver_url> <page_base_url> <out.json>

Start the webdriver from genvm abb71bf (modules/webdriver/src/prj, `npx tsc && node dist/index.js -p 4455`,
Chromium at /usr/bin/chromium) and serve the dashboard repo's docs/ folder over HTTP. This script then does
what the host side does for a render (modules/install/config/genvm-web-default.lua and lib-web.lua; the
wait clamp of modules/implementation/src/web/handler.rs:60-70): reject schemes other than http/https,
clamp wait_after_loaded to 60 s, call /render, and raise WEBPAGE_LOAD_FAILED for a resulting status
outside 2xx/304. Records use the contract's own summarise functions.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import contract_helpers, load_plan, parse_wait, specs_for  # noqa: E402

summarise_text, summarise_png = contract_helpers()
MAX_WAIT = 60.0


def render(wd, spec):
    url, mode, w = spec["u"], spec.get("m", "text"), spec.get("w")
    out = {"u": url, "m": mode, "w": w}
    t0 = time.time()
    scheme = urllib.parse.urlsplit(url).scheme
    if scheme not in ("http", "https"):
        out.update(ok=False, causes=["SCHEMA_FORBIDDEN"], status=None)
        out["seconds"] = round(time.time() - t0, 2)
        return out
    wait = min(parse_wait(w), MAX_WAIT)
    q = urllib.parse.urlencode({"url": url, "mode": mode, "waitAfterLoaded": repr(wait)})
    try:
        r = urllib.request.urlopen(wd + "/render?" + q, timeout=400)
        http_status, body, rs = r.status, r.read(), r.headers.get("Resulting-Status")
    except urllib.error.HTTPError as e:
        http_status, body, rs = e.code, e.read(), e.headers.get("Resulting-Status")
    out["seconds"] = round(time.time() - t0, 2)
    if http_status != 200:
        out.update(ok=False, causes=["STATUS_NOT_OK"], status=http_status, fatal=True,
                   err_body=body.decode("utf-8", "replace")[:1500])
        return out
    status = int(rs)
    if not ((200 <= status < 300) or status == 304):
        out.update(ok=False, causes=["WEBPAGE_LOAD_FAILED"], status=status,
                   err_body=body.decode("utf-8", "replace")[:1500])
        return out
    if mode == "screenshot":
        out.update(summarise_png(body))
    else:
        out.update(summarise_text(body.decode("utf-8")))
    out["ok"] = True
    return out


def main():
    wd, page_base, out_path = sys.argv[1], sys.argv[2].rstrip("/") + "/", sys.argv[3]
    plan = load_plan()
    http_base = page_base  # the local server is plain http already
    res = {"arm": "L", "webdriver": "genvm abb71bf modules/webdriver (local, /usr/bin/chromium)",
           "page_base": page_base, "runs": []}
    for rule in sorted(plan["rules"]):
        obs = [render(wd, s) for s in specs_for(rule, plan, page_base, http_base)]
        res["runs"].append({"rule": rule, "obs": obs})
        print(rule, [(o.get("ok"), o.get("status"), o.get("chars"), o.get("seconds")) for o in obs], flush=True)
    json.dump(res, open(out_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
