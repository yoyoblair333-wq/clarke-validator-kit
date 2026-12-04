"""End-to-end tests through the real process boundary: the bash wrapper `glv-chaos`, the
real Host class (subprocess, sockets, signals), mock binaries on PATH for systemctl,
systemd-run, iptables, docker, journalctl, ip and df, and a local HTTP server that plays
the node's ops/RPC ports and the chain RPC. They check the three rollback layers:
the harness's own signal handling, the wrapper's trap, and the dead-man script."""
import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

import pytest

import glv_chaos as gc

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
MOCKBIN = os.path.join(HERE, "mockbin")
VALIDATOR = "0x" + "ab" * 20

pytestmark = pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("bash"),
                                reason="live-mode shell tests need root (the harness refuses otherwise)")

SHORT = """\
name: metrics-short
title: short metrics block for the shell tests
description: d
fault: {type: metrics-block, duration_s: 12, params: {port: 9153}}
steady_state: [{probe: node_active}, {probe: metrics_local}]
expect: {recover_within_s: 20}
observe: {interval_s: 1, stable_for_s: 2}
limits: {hard_limit_s: 45}
"""


class Node(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body):
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, "ok")
        if self.path == "/metrics":
            return self._send(200, "genlayer_node_blocks_behind 0\ngenlayer_node_genvm_permits_current 32\n"
                                   'genlayer_node_consensus_submit_total{outcome="success"} 5\n')
        if self.path == "/api/v1/alerts":
            return self._send(200, json.dumps({"data": {"alerts": []}}))
        return self._send(404, "")

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        m = req["method"]
        if m == "eth_chainId":
            res = "0x107d"
        elif m == "gen_syncing":
            res = {"blocksBehind": 0}
        else:
            sel = req["params"][0]["data"][:10]
            start = int(time.time()) - 5 * 3600
            w = lambda *v: "0x" + "".join("%064x" % x for x in v)  # noqa: E731
            res = {gc.selector("epoch()"): w(3), gc.selector("epochMinDuration()"): w(86400),
                   gc.selector("epochZeroMinDuration()"): w(1209600),
                   gc.selector("epochOdd()"): w(start, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
                   gc.selector("selectableValidators()"): w(32, 1, int(VALIDATOR, 16))}[sel]
        self._send(200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": res}))


@pytest.fixture
def env(tmp_path):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Node)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d" % srv.server_address[1]
    mock = tmp_path / "mock"
    mock.mkdir()
    (mock / "calls").write_text("")
    inst = tmp_path / "opt"
    (inst / "current/configs/node").mkdir(parents=True)
    (inst / "current/configs/node/config.yaml").write_text("rollup:\n  genlayerchainrpcurl: %s/\n" % url)
    (tmp_path / "validator").write_text(VALIDATOR + "\n")
    exp = tmp_path / "exp"
    exp.mkdir()
    (exp / "metrics-short.yaml").write_text(SHORT)
    state = tmp_path / "state"
    args = ["--state-dir", str(state), "--install-dir", str(inst), "--experiments", str(exp),
            "--ops-url", url, "--rpc-url", url, "--prom-url", url, "--chain-rpc", url + "/",
            "--validator-file", str(tmp_path / "validator"), "--monitor-state", str(tmp_path / "mon"),
            "--activity-sample", "1"]
    e = dict(os.environ, GLV_CHAOS_MOCK=str(mock), PATH=MOCKBIN + ":" + os.environ["PATH"], GLV_CHAOS_PYTHON=sys.executable)
    yield {"args": args, "env": e, "mock": mock, "state": state}
    srv.shutdown()


def wrapper(env, *cmd, **kw):
    return subprocess.Popen([os.path.join(TOOL, "glv-chaos")] + list(cmd) + env["args"], env=env["env"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True, **kw)


def rules(env):
    p = env["mock"] / "iptables.rules"
    return p.read_text().strip() if p.exists() else ""


def wait_for(cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.2)
    return False


def calls(env):
    return (env["mock"] / "calls").read_text().splitlines()


def test_dry_run_through_the_wrapper_issues_no_changes(env):
    p = wrapper(env, "run", "metrics-short")
    out, _ = p.communicate(timeout=60)
    assert p.returncode == 0, out
    assert "DRY RUN: nothing was changed" in out
    bad = [c for c in calls(env) if c.startswith(("iptables -I", "iptables -D", "systemd-run", "docker stop"))]
    assert bad == [] and rules(env) == ""
    assert not env["state"].exists()


def test_live_run_end_to_end(env):
    p = wrapper(env, "run", "metrics-short", "--i-understand")
    out, _ = p.communicate(timeout=120)
    assert "Verdict: PASS" in out, out
    c = calls(env)
    assert any(x.startswith("systemd-run --unit=glv-chaos-deadman-") for x in c)
    assert any(x.startswith("iptables -I INPUT 1 -p tcp -s 172.16.0.0/12 --dport 9153") for x in c)
    assert rules(env) == "" and not (env["state"] / "ACTIVE").exists()
    rid = [d for d in os.listdir(env["state"]) if d.endswith("metrics-short")][0]
    rep = json.load(open(env["state"] / rid / "report.json"))
    assert rep["result"]["verdict"] == "PASS" and rep["rollback"]["clean"]


def _start_and_wait_for_fault(env):
    p = wrapper(env, "run", "metrics-short", "--i-understand")
    assert wait_for(lambda: "glv-chaos" in rules(env)), "fault was never injected"
    return p


def _python_child(pid):
    out = subprocess.run(["ps", "-o", "pid=", "--ppid", str(pid)], capture_output=True, text=True).stdout.split()
    return int(out[0])


def test_sigterm_to_the_harness_rolls_back(env):
    p = _start_and_wait_for_fault(env)
    os.kill(_python_child(p.pid), signal.SIGTERM)
    out, _ = p.communicate(timeout=60)
    assert "Verdict: ABORTED" in out and "signal 15" in out, out
    assert rules(env) == "" and not (env["state"] / "ACTIVE").exists()


def test_kill_9_of_the_harness_is_caught_by_the_wrapper_trap(env):
    p = _start_and_wait_for_fault(env)
    os.kill(_python_child(p.pid), signal.SIGKILL)
    out, _ = p.communicate(timeout=60)
    assert p.returncode != 0
    assert "did not finish cleanly; rolling back now" in out, out
    assert rules(env) == "" and not (env["state"] / "ACTIVE").exists()


def test_kill_9_of_everything_is_caught_by_the_dead_man_script(env, tmp_path):
    p = _start_and_wait_for_fault(env)
    os.killpg(p.pid, signal.SIGKILL)
    p.communicate(timeout=30)
    assert "glv-chaos" in rules(env) and (env["state"] / "ACTIVE").exists()
    cmd = (env["mock"] / "deadman.cmd").read_text().split("\n")[:2]
    assert cmd[0] == "/bin/bash" and cmd[1].endswith("/rollback.sh")
    # systemd would run the script with its own PATH; point that PATH at the mocks for the test only
    script = open(cmd[1]).read()
    assert script.count("export PATH=") == 1
    test_script = tmp_path / "rollback-under-test.sh"
    test_script.write_text(script.replace("export PATH=", "export PATH=%s:" % MOCKBIN))
    r = subprocess.run(["/bin/bash", str(test_script)], env=env["env"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert rules(env) == "" and not (env["state"] / "ACTIVE").exists()
    log = open(os.path.join(os.path.dirname(cmd[1]), "rollback.log")).read()
    assert "rollback script start" in log and "rollback script done" in log
    # idempotent: a second firing changes nothing and does not fail
    r = subprocess.run(["/bin/bash", str(test_script)], env=env["env"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and rules(env) == ""


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck not installed")
def test_wrapper_and_mocks_pass_shellcheck():
    files = [os.path.join(TOOL, "glv-chaos")] + [os.path.join(MOCKBIN, f) for f in sorted(os.listdir(MOCKBIN))]
    r = subprocess.run(["shellcheck", "-x", "-s", "bash"] + files, capture_output=True, text=True, cwd=MOCKBIN)
    assert r.returncode == 0, r.stdout
