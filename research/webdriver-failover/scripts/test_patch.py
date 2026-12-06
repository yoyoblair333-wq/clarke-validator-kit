#!/usr/bin/env python3
"""Tests for patch/genvm-web-default.patched.lua, run through the release web module with stub sidecars.

    python3 -I scripts/test_patch.py --release <extracted rc19 tarball> --manager-src <genvm-manager 81ffbf0> \
        [--out data/patch_tests.json]

The stubs (scripts/fixtures.py) answer like a sidecar that is down, answers 500 or 400, hangs, is slow, or is
healthy. The patched script reads a short budget from the module config's `meta` (4 s total, 2 s for the
first attempt) so each case takes seconds, not minutes. Each case also records what the unpatched rc19 script
does where that is quick to show. Exit code 0 only if every case passes.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import wire  # noqa: E402

PORT = 3132
STUB = {"down": 4700, "hang": 4701, "hang2": 4702, "ok": 4703, "ok2": 4704, "s500": 4705, "s400": 4706, "slow3": 4707}
META = {"webdriver_total_timeout_s": 4, "webdriver_first_attempt_timeout_s": 2}
URL = "http://192.88.99.75/control.html"   # never fetched: the stubs answer without rendering anything
NOPROXY = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}


def start(cmd, log):
    cmd = [str(c) for c in cmd]
    return subprocess.Popen(cmd, stdout=open(log, "ab"), stderr=subprocess.STDOUT, start_new_session=True, env=NOPROXY)


def stop(p):
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()


def module(release, lua, hosts, work, tag):
    cfg = {"bind_address": "127.0.0.1:%d" % PORT, "webdriver_host": hosts, "lua_script_path": lua, "vm_count": 6,
           "lua_path": os.path.join(release, "lib/genvm-lua/?.lua"), "data_dir": os.path.join(release, "data"),
           "signer_url": "http://127.0.0.1:9", "signer_headers": {}, "threads": 4, "blocking_threads": 16,
           "log_disable": "", "extra_tld": [], "always_allow_hosts": ["192.88.99.75"], "meta": META}
    path = os.path.join(work, "module-%s.json" % tag)
    json.dump(cfg, open(path, "w"))
    p = start([os.path.join(release, "bin/genvm-modules"), "web", "--config", path], path + ".log")
    import socket
    for _ in range(100):
        s = socket.socket()
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            s.close()
            return p, path + ".log"
        s.close()
        time.sleep(0.1)
    raise RuntimeError("module did not start")


def renders(k, gid0):
    out, th = [None] * k, []

    def one(i):
        o, secs, detail = wire.render(PORT, gid0 + i, URL, deadline_s=60)
        out[i] = {"outcome": o, "seconds": round(secs, 3),
                  "timed_out": isinstance(detail, str) and "timed_out" in detail,
                  "text": detail if o == "ok" else None}
    for i in range(k):
        t = threading.Thread(target=one, args=(i,))
        t.start()
        th.append(t)
        time.sleep(0.05)
    for t in th:
        t.join()
    return out


def retried(log):
    return sum(1 for line in open(log, errors="replace") if "retrying on the next one" in line)


def h(name):
    return "http://127.0.0.1:%d" % STUB[name]


CASES = [
    # id, script, hosts, renders, check(name -> bool over results, retries), what it shows
    ("T1", "patched", ["hang", "ok"], 20, "all ok; every retried render answers in 2-3.5 s; at least one retried",
     lambda r, n: all(x["outcome"] == "ok" for x in r) and n >= 1
     and all(x["seconds"] < 1.0 or 2.0 <= x["seconds"] <= 3.5 for x in r)),
    ("T2", "patched", ["hang", "hang2"], 4, "both hung: every render abstains, timed out, within the 4 s budget (3.9-5 s)",
     lambda r, n: all(x["outcome"] == "abstain" and x["timed_out"] and 3.9 <= x["seconds"] <= 5.0 for x in r)),
    ("T3", "patched", ["slow3", "ok"], 20, "a sidecar slower than the first share is cut at 2 s and the render succeeds elsewhere",
     lambda r, n: all(x["outcome"] == "ok" for x in r) and max(x["seconds"] for x in r) < 3.0),
    ("T3r", "release", ["slow3", "ok"], 20, "unpatched: the slow sidecar is waited for (about 3 s) and nothing is retried",
     lambda r, n: all(x["outcome"] == "ok" for x in r) and n == 0 and max(x["seconds"] for x in r) >= 2.9),
    ("T4", "patched", ["slow3"], 3, "one sidecar: nothing is split, the slow render finishes (about 3 s)",
     lambda r, n: all(x["outcome"] == "ok" and x["seconds"] >= 2.9 for x in r) and n == 0),
    ("T5a", "patched", ["down", "ok"], 20, "a dead sidecar is still skipped", lambda r, n: all(x["outcome"] == "ok" for x in r)),
    ("T5b", "patched", ["s500", "ok"], 20, "a 500 is still retried", lambda r, n: all(x["outcome"] == "ok" for x in r)),
    ("T5c", "patched", ["ok", "ok2"], 20, "healthy sidecars: no retries", lambda r, n: all(x["outcome"] == "ok" for x in r) and n == 0),
    ("T6", "patched", ["s400", "ok"], 20, "a 400 is not retried (as in rc19): every non-ok render abstains, no retry logged",
     lambda r, n: all(x["outcome"] in ("ok", "abstain") for x in r) and n == 0),
    ("T6r", "release", ["s400", "ok"], 20, "rc19 behaves the same on a 400",
     lambda r, n: all(x["outcome"] in ("ok", "abstain") for x in r) and n == 0),
    ("T7", "patched", ["down"], 3, "one dead sidecar: abstains at once (retried on itself, as in rc19)",
     lambda r, n: all(x["outcome"] == "abstain" and x["seconds"] < 2 for x in r)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", required=True)
    ap.add_argument("--manager-src", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "patch_tests.json"))
    ap.add_argument("--work", default="/tmp/w75/patchtests")
    a = ap.parse_args()
    wire.load_codec(a.manager_src)
    os.makedirs(a.work, exist_ok=True)
    fx = os.path.join(HERE, "fixtures.py")
    stubs = [start([sys.executable, "-I", fx, "hang", STUB["hang"]], os.path.join(a.work, "stubs.log")),
             start([sys.executable, "-I", fx, "hang", STUB["hang2"]], os.path.join(a.work, "stubs.log")),
             start([sys.executable, "-I", fx, "ok", STUB["ok"]], os.path.join(a.work, "stubs.log")),
             start([sys.executable, "-I", fx, "ok", STUB["ok2"]], os.path.join(a.work, "stubs.log")),
             start([sys.executable, "-I", fx, "status", STUB["s500"], 500], os.path.join(a.work, "stubs.log")),
             start([sys.executable, "-I", fx, "status", STUB["s400"], 400], os.path.join(a.work, "stubs.log")),
             start([sys.executable, "-I", fx, "ok", STUB["slow3"], 3.0], os.path.join(a.work, "stubs.log"))]
    time.sleep(1.0)
    scripts = {"patched": os.path.join(ROOT, "patch", "genvm-web-default.patched.lua"),
               "release": os.path.join(a.release, "config", "genvm-web-default.lua")}
    results, ok_all = [], True
    try:
        for k, (cid, script, hosts, n, what, check) in enumerate(CASES):
            p, log = module(a.release, scripts[script], [h(x) for x in hosts], a.work, cid)
            try:
                r = renders(n, (k + 1) * 1000)
            finally:
                stop(p)
            nr = retried(log)
            passed = bool(check(r, nr))
            ok_all &= passed
            results.append({"id": cid, "script": script, "hosts": hosts, "what": what, "retries_logged": nr,
                            "passed": passed, "renders": r})
            print("%-4s %-7s %-16s %s  %s" % (cid, script, "+".join(hosts), "PASS" if passed else "FAIL", what), flush=True)
    finally:
        for s in stubs:
            stop(s)
    json.dump({"meta": META, "cases": results}, open(a.out, "w"), indent=1, sort_keys=True)
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
