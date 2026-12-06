#!/usr/bin/env python3
"""Run the pre-registered fault x sidecar-count cells through the real GenVM web module.

    python3 scripts/run_cells.py --release <extracted genvm-amd64-linux.tar.xz> \
        --manager-src <genvm-manager checkout at 81ffbf0> --webdriver <built webdriver/src/prj> \
        --out data/cells [--arm release|patched] [--only CELL_ID ...]

Everything is local: the control page is served on 192.88.99.75:80 (an address put on the
loopback interface, because the webdriver's SSRF guard refuses loopback and private addresses),
the sidecars are the 81ffbf0 webdriver run as plain processes on 127.0.0.1:4444+, and the web
module is the release binary `genvm-modules web`. Faults (prereg/plan.json):
  F1 stopped    SIGTERM to the sidecar's process tree, SIGKILL after 10 s (what `docker stop` does)
  F2 killed     SIGKILL to the sidecar's process tree while renders are in flight, in rounds
  F3 http500    the sidecar's port answers every request with HTTP 500
  F4 frozen     SIGSTOP to every process of the sidecar (what `docker pause` does with the freezer)
  F5 slow       the sidecar's port holds each request 1.5 x the client timeout, then forwards it
  F6 all-down   every sidecar stopped
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import wire  # noqa: E402

PAGE_IP = "192.88.99.75"
PAGE_URL = "http://%s/control.html" % PAGE_IP
MARKER = "webdriver failover control page v1"
BASE_PORT = 4444
HIDDEN_PORT = 5444
MODULE_PORT = 3032
NOPROXY_ENV = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}


# ------------------------------------------------------------------ processes
def tree(pid):
    """pid and all its descendants, from /proc."""
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                st = open("/proc/%s/stat" % d).read()
                ppid = int(st[st.rindex(")") + 2:].split()[1])
                kids.setdefault(ppid, []).append(int(d))
            except (OSError, ValueError):
                pass
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        out.append(p)
        todo.extend(kids.get(p, []))
    return out


def signal_tree(pid, sig):
    for p in tree(pid):
        try:
            os.kill(p, sig)
        except ProcessLookupError:
            pass


def port_open(port):
    import socket
    s = socket.socket()
    s.settimeout(0.5)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


class Sidecar:
    def __init__(self, webdriver_dir, port, logdir):
        self.dir, self.port, self.logdir, self.proc = webdriver_dir, port, logdir, None

    def start(self):
        if port_open(self.port):
            raise RuntimeError("port %d is already taken; refusing to measure a sidecar this run did not start"
                               % self.port)
        env = dict(NOPROXY_ENV, PUPPETEER_EXECUTABLE_PATH="/usr/bin/chromium")
        log = open(os.path.join(self.logdir, "sidecar-%d.log" % self.port), "ab")
        self.proc = subprocess.Popen(["node", "dist/index.js", "--port", str(self.port)], cwd=self.dir, env=env,
                                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        self.wait_ready()

    def wait_ready(self, limit=60):
        t0 = time.time()
        q = "/render?url=%s&mode=text&waitAfterLoaded=0" % urllib.request.quote(PAGE_URL, safe="")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while time.time() - t0 < limit:
            try:
                if opener.open("http://127.0.0.1:%d%s" % (self.port, q), timeout=10).read().decode() == MARKER:
                    return
            except Exception:
                time.sleep(0.3)
        raise RuntimeError("sidecar on %d did not become ready" % self.port)

    def stop(self, graceful=True):
        if not self.proc or self.proc.poll() is not None:
            return
        pids = tree(self.proc.pid)
        signal_tree(self.proc.pid, signal.SIGCONT)
        if graceful:
            for p in pids:
                try:
                    os.kill(p, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
        for p in pids:
            try:
                os.kill(p, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.proc.wait()
        for _ in range(50):
            if not port_open(self.port):
                break
            time.sleep(0.1)

    def kill_now(self):
        """SIGKILL the whole tree at once (F2)."""
        pids = tree(self.proc.pid)
        for p in pids:
            try:
                os.kill(p, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.proc.wait()

    def freeze(self):
        signal_tree(self.proc.pid, signal.SIGSTOP)


class Fixture:
    def __init__(self, args, logdir, name):
        log = open(os.path.join(logdir, "fixture-%s.log" % name), "ab")
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "fixtures.py")] + [str(a) for a in args],
                                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        time.sleep(0.6)
        if self.proc.poll() is not None:
            raise RuntimeError("fixture %s exited at start (port taken?)" % name)

    def stop(self):
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()


class Module:
    def __init__(self, release, lua, hosts, logpath, meta=None):
        cfg = {
            "bind_address": "127.0.0.1:%d" % MODULE_PORT, "webdriver_host": hosts,
            "lua_script_path": lua, "vm_count": 6, "lua_path": os.path.join(release, "lib/genvm-lua/?.lua"),
            "data_dir": os.path.join(release, "data"), "signer_url": "http://127.0.0.1:9", "signer_headers": {},
            "threads": 4, "blocking_threads": 16, "log_disable": "", "extra_tld": [],
            "always_allow_hosts": [PAGE_IP],
        }
        if meta:
            cfg["meta"] = meta
        if port_open(MODULE_PORT):
            raise RuntimeError("module port %d is already taken" % MODULE_PORT)
        self.cfg_path = logpath + ".config.json"
        json.dump(cfg, open(self.cfg_path, "w"), indent=1)  # YAML is a superset of JSON
        self.logpath = logpath
        self.proc = subprocess.Popen([os.path.join(release, "bin/genvm-modules"), "web", "--config", self.cfg_path],
                                     stdout=open(logpath, "wb"), stderr=subprocess.STDOUT, env=NOPROXY_ENV,
                                     start_new_session=True)
        for _ in range(100):
            if port_open(MODULE_PORT):
                return
            time.sleep(0.1)
        raise RuntimeError("web module did not start")

    def stop(self):
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()
        for _ in range(50):
            if not port_open(MODULE_PORT):
                break
            time.sleep(0.1)


# ------------------------------------------------------------------ CPU sampling
class CpuSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.samples, self.stop_ev = [], threading.Event()

    @staticmethod
    def read():
        f = [int(x) for x in open("/proc/stat").readline().split()[1:]]
        idle = f[3] + f[4]
        return sum(f), idle

    def run(self):
        prev = self.read()
        while not self.stop_ev.wait(1.0):
            cur = self.read()
            dt, di = cur[0] - prev[0], cur[1] - prev[1]
            busy = 100.0 * (1 - di / dt) if dt else 0.0
            self.samples.append((time.monotonic(), round(busy, 1), float(open("/proc/loadavg").read().split()[0])))
            prev = cur

    def last(self):
        return self.samples[-1] if self.samples else (time.monotonic(), None, None)


# ------------------------------------------------------------------ one cell
CAUSE_RE = re.compile(r"\b(WEBDRIVER_UNAVAILABLE|SENDING_REQUEST|STATUS_NOT_OK|READING_BODY|WEBPAGE_LOAD_FAILED)\b")


def classify_detail(outcome, detail):
    if outcome == "ok":
        return {"text_ok": detail == MARKER}
    d = detail if isinstance(detail, str) else repr(detail)
    return {"causes": sorted(set(CAUSE_RE.findall(d))), "timed_out": "timed_out" in d or "operation timed out" in d,
            "status_500": bool(re.search(r"status\W+500\b", d))}


def retries_from_log(logpath, hosts):
    """genvm_id -> (first host index, next host index) from the module's own retry warnings."""
    out = {}
    for line in open(logpath, errors="replace"):
        if "retrying on the next one" not in line:
            continue
        try:
            j = json.loads(line)
        except ValueError:
            continue
        lg = j.get("log") or {}
        if "genvm_id" in j and lg.get("host") in hosts:
            out[int(j["genvm_id"])] = (hosts.index(lg["host"]), hosts.index(lg.get("next_host", lg["host"])))
    return out


def run_cell(cell, plan, a, cpu, outdir, gid0):
    fault, n, arm = cell["fault"], cell["n"], cell["arm"]
    logdir = os.path.join(a.work, cell["id"])
    os.makedirs(logdir, exist_ok=True)
    lua = os.path.join(a.release, "config/genvm-web-default.lua") if arm == "release" else a.patched_lua
    hosts = ["http://127.0.0.1:%d" % (BASE_PORT + i) for i in range(n)]
    sidecars, fixtures = [], []
    client_timeout = plan["client_timeout_s"]
    renders = plan["renders_per_cell"]
    try:
        # bring up the healthy sidecars; the faulted one is sidecar 0 (A) unless F6
        for i in range(n):
            if fault in ("F3", "F5") and i == 0:
                continue
            s = Sidecar(a.webdriver, BASE_PORT + i, logdir)
            s.start()
            sidecars.append(s)
        if fault == "F1":
            sidecars[0].stop(graceful=True)
        elif fault == "F6":
            for s in sidecars:
                s.stop(graceful=True)
        elif fault == "F3":
            fixtures.append(Fixture(["status", BASE_PORT, 500], logdir, "status500"))
        elif fault == "F5":
            hidden = Sidecar(a.webdriver, HIDDEN_PORT, logdir)
            hidden.start()
            sidecars.append(hidden)
            fixtures.append(Fixture(["slow", BASE_PORT, HIDDEN_PORT, plan["faults"]["F5"]["delay_factor"] * client_timeout],
                                    logdir, "slow"))
        elif fault == "F4":
            sidecars[0].freeze()
        mod = Module(a.release, lua, hosts, os.path.join(logdir, "module.log"))
        records, lock = [], threading.Lock()
        t_cell = time.monotonic()

        def one(i, gid):
            _, busy, load1 = cpu.last()
            t_issue = time.monotonic() - t_cell
            try:
                outcome, secs, detail = wire.render(MODULE_PORT, gid, PAGE_URL, deadline_s=client_timeout * 3)
            except Exception as e:  # harness-side failure, kept and reported, never dropped
                outcome, secs, detail = "harness_error", None, repr(e)
            rec = {"cell": cell["id"], "arm": arm, "fault": fault, "n": n, "i": i, "genvm_id": gid,
                   "t_issue_s": round(t_issue, 3), "seconds": None if secs is None else round(secs, 3),
                   "outcome": outcome, "cpu_busy_pct": busy, "load1": load1}
            rec.update(classify_detail(outcome, detail))
            with lock:
                records.append(rec)

        threads = []
        if fault == "F2":
            per = plan["faults"]["F2"]["renders_per_round"]
            restarts_retried = 0
            for r in range(renders // per):
                if sidecars[0].proc.poll() is not None:
                    for attempt in range(3):   # A3: a restart that does not come up is retried
                        try:
                            sidecars[0].start()
                            break
                        except RuntimeError:
                            sidecars[0].stop(graceful=False)
                            if attempt == 2:
                                raise
                    restarts_retried = restarts_retried + attempt
                round_threads = []
                t_round = time.monotonic()
                for k in range(per):
                    i = r * per + k
                    th = threading.Thread(target=one, args=(i, gid0 + i), daemon=True)
                    th.start()
                    round_threads.append(th)
                    time.sleep(plan["faults"]["F2"]["issue_spacing_s"])
                time.sleep(max(0.0, plan["faults"]["F2"]["kill_after_s"] - (time.monotonic() - t_round)))
                sidecars[0].kill_now()
                for th in round_threads:
                    th.join()
                threads.extend(round_threads)
        else:
            for i in range(renders):
                th = threading.Thread(target=one, args=(i, gid0 + i), daemon=True)
                th.start()
                threads.append(th)
                time.sleep(plan["issue_interval_s"])
            for th in threads:
                th.join()
        mod.stop()
        retried = retries_from_log(mod.logpath, hosts)
        for rec in records:
            if rec["genvm_id"] in retried:
                rec["retry_from"], rec["retry_to"] = retried[rec["genvm_id"]]
        records.sort(key=lambda r: r["i"])
        busy = [s[1] for s in cpu.samples if s[0] >= t_cell and s[1] is not None]
        load = [s[2] for s in cpu.samples if s[0] >= t_cell]
        meta = {"cell": cell["id"], "arm": arm, "fault": fault, "n": n, "renders": len(records),
                "wall_s": round(time.monotonic() - t_cell, 1), "cpus": os.cpu_count(),
                "cpu_busy_pct_mean": round(sum(busy) / len(busy), 1) if busy else None,
                "cpu_busy_pct_max": max(busy) if busy else None,
                "load1_max": max(load) if load else None,
                "retry_warnings_in_log": len(retried)}
        if fault == "F2":
            meta["sidecar_restarts_retried"] = restarts_retried
        with open(os.path.join(outdir, cell["id"] + ".jsonl"), "w") as fh:
            fh.write(json.dumps({"meta": meta}, sort_keys=True) + "\n")
            for rec in records:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
        return meta
    finally:
        for f in fixtures:
            f.stop()
        for s in sidecars:
            s.stop(graceful=False)
        try:
            mod.stop()
        except NameError:
            pass


def effective_plan(path):
    """prereg/plan.json with the dated overrides of prereg/amendments.json applied, in order."""
    plan = json.load(open(path))
    am = os.path.join(os.path.dirname(path), "amendments.json")
    if os.path.exists(am):
        for _, entry in sorted(json.load(open(am)).items()):
            for key, value in entry["set"].items():
                node, parts = plan, key.split(".")
                for k in parts[:-1]:
                    node = node[k]
                node[parts[-1]] = value
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", required=True)
    ap.add_argument("--manager-src", required=True)
    ap.add_argument("--webdriver", required=True)
    ap.add_argument("--patched-lua", default=os.path.join(ROOT, "patch", "genvm-web-default.patched.lua"))
    ap.add_argument("--plan", default=os.path.join(ROOT, "prereg", "plan.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "cells"))
    ap.add_argument("--work", default="/tmp/w75/work")
    ap.add_argument("--arm", choices=["release", "patched"])
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    wire.load_codec(a.manager_src)
    plan = effective_plan(a.plan)
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.work, exist_ok=True)
    page = Fixture(["page", PAGE_IP, 80, os.path.join(ROOT, "pages"), plan["page_delay_s"]], a.work, "page")
    cpu = CpuSampler()
    cpu.start()
    try:
        for k, cell in enumerate(plan["cells"]):
            if a.arm and cell["arm"] != a.arm:
                continue
            if a.only and cell["id"] not in a.only:
                continue
            if os.path.exists(os.path.join(a.out, cell["id"] + ".jsonl")):
                print("skip (exists)", cell["id"], flush=True)
                continue
            meta = run_cell(cell, plan, a, cpu, a.out, gid0=(k + 1) * 100000)
            print(json.dumps(meta, sort_keys=True), flush=True)
    finally:
        cpu.stop_ev.set()
        page.stop()


if __name__ == "__main__":
    main()
