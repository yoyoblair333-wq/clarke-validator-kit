#!/usr/bin/env python3
"""Tests for the operator files. python3 -I operator/tests/test_operator.py
Prints one line per test (PASS / FAIL / SKIP) and exits 1 on any FAIL. Docker is never contacted:
`docker compose config` only resolves files, and the watchdog runs against a fake `docker`."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OP = os.path.dirname(HERE)
RESULTS = []


def report(name, status, detail=""):
    RESULTS.append((name, status, detail))
    print("%-4s %s %s" % (status, name, detail))


def test_compose_override():
    if not shutil.which("docker") or subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
        return report("compose override resolves to two identical sidecars", "SKIP", "(docker compose not installed)")
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(os.path.join(HERE, "docker-compose.yaml"), d)
        shutil.copy(os.path.join(OP, "docker-compose.webdriver-2.yaml"), d)
        r = subprocess.run(["docker", "compose", "-f", "docker-compose.yaml", "-f", "docker-compose.webdriver-2.yaml",
                            "config", "--format", "json"], cwd=d, capture_output=True, text=True)
        if r.returncode:
            return report("compose override resolves to two identical sidecars", "FAIL", r.stderr[:300])
        s = json.loads(r.stdout)["services"]
        a, b = s["webdriver-container"], s["webdriver-container-2"]
        ok = (a["container_name"] == "genlayer-node-webdriver" and b["container_name"] == "genlayer-node-webdriver-2"
              and a["image"] == b["image"] and a["healthcheck"] == b["healthcheck"] and a["restart"] == b["restart"]
              and [(p["published"], p["target"]) for p in a["ports"]] == [("4444", 4444)]
              and [(p["published"], p["target"]) for p in b["ports"]] == [("4445", 4444)]
              and a.get("shm_size") == b.get("shm_size"))
        report("compose override resolves to two identical sidecars", "PASS" if ok else "FAIL")


def test_config_snippet():
    lines = [ln for ln in open(os.path.join(OP, "genvm-module-web.two-sidecars.yaml")) if ln.strip()]
    vals = [json.loads(ln.split(":", 1)[1]) for ln in lines if ln.lstrip("# ").startswith("webdriver_host:")]
    ok = len(vals) == 2 and all(isinstance(v, list) and len(v) == 2 for v in vals)
    report("config snippet: two webdriver_host lists of two URLs", "PASS" if ok else "FAIL")


FAKE_DOCKER = r"""#!/bin/bash
echo "docker $*" >> "$FAKE_LOG"
if [ "$1" = inspect ]; then
  v=$(grep "^${@: -1}=" "$FAKE_STATE" | cut -d= -f2)
  [ -z "$v" ] && exit 1
  echo "$v"; exit 0
fi
if [ "$1" = restart ]; then grep -q "^$2=" "$FAKE_STATE" || exit 1; exit "${FAKE_RESTART_RC:-0}"; fi
if [ "$1" = compose ]; then echo "compose in $(pwd)" >> "$FAKE_LOG"; exit 0; fi
exit 0
"""


def run_watchdog(state, restart_rc=0):
    with tempfile.TemporaryDirectory() as d:
        bin_ = os.path.join(d, "bin")
        os.mkdir(bin_)
        for name, body in (("docker", FAKE_DOCKER), ("logger", '#!/bin/bash\necho "logger $*" >> "$FAKE_LOG"\n')):
            p = os.path.join(bin_, name)
            open(p, "w").write(body)
            os.chmod(p, 0o755)
        open(os.path.join(d, "state"), "w").write("".join("%s=%s\n" % kv for kv in state.items()))
        compose_dir = os.path.join(d, "compose")
        os.mkdir(compose_dir)
        env = dict(os.environ, PATH=bin_ + ":" + os.environ["PATH"], FAKE_LOG=os.path.join(d, "log"),
                   FAKE_STATE=os.path.join(d, "state"), FAKE_RESTART_RC=str(restart_rc),
                   GENLAYER_COMPOSE_DIR=compose_dir)
        subprocess.run(["bash", os.path.join(OP, "webdriver-watchdog-each.sh")], env=env, check=True)
        log = open(os.path.join(d, "log")).read() if os.path.exists(os.path.join(d, "log")) else ""
        return log.replace(compose_dir, "<compose>")


def test_watchdog():
    w1, w2 = "genlayer-node-webdriver", "genlayer-node-webdriver-2"
    log = run_watchdog({w1: "healthy", w2: "healthy"})
    report("watchdog: both healthy, nothing restarted", "PASS" if "restart" not in log else "FAIL")
    log = run_watchdog({w1: "healthy", w2: "unhealthy"})
    ok = "docker restart %s\n" % w2 in log and "docker restart %s\n" % w1 not in log and "status=unhealthy" in log
    report("watchdog: second unhealthy, only the second restarted", "PASS" if ok else "FAIL")
    log = run_watchdog({w2: "healthy"})
    ok = "docker restart %s\n" % w1 in log and "status=missing" in log and "docker restart %s\n" % w2 not in log
    report("watchdog: first missing, the first restarted", "PASS" if ok else "FAIL")
    log = run_watchdog({w1: "healthy", w2: "unhealthy"}, restart_rc=1)
    ok = "compose in <compose>" in log and "docker compose up -d" in log
    report("watchdog: a failed restart falls back to docker compose up -d", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    test_compose_override()
    test_config_snippet()
    test_watchdog()
    sys.exit(1 if any(s == "FAIL" for _, s, _ in RESULTS) else 0)
