"""glv-chaos tests on the simulated host (tests/fakehost.py). No Docker, systemd, iptables or
tc is touched: every command goes through the real safety gate and is answered by the fake."""
import io
import json
import os
import re
import shutil
import subprocess

import pytest
import yaml

import glv_chaos as gc
from fakehost import (CHAIN, DNS, GB, INSTALL, LLM_LITERAL, LLM_ONE, LLM_PATH, SECRET, VALIDATOR, FakeHost)

HERE = os.path.dirname(os.path.abspath(__file__))
EXP_DIR = os.path.join(os.path.dirname(HERE), "experiments")
ALL = sorted(f[:-5] for f in os.listdir(EXP_DIR) if f.endswith(".yaml"))
REPORT = "/tmp/glv-chaos-test-report.json"

# Commands that change something. A dry run must issue none of them.
MUTATING = re.compile(r"^(docker (stop|start|pause|unpause|kill|restart|compose)|kill |systemctl (restart|start|stop)|"
                      r"systemd-run|iptables -[ID]|ip6tables -[ID]|tc (qdisc|filter) (add|del)|fallocate|rm |cp |"
                      r"timedatectl set-|date )")


def cli(host, *args, watcher=False):
    out = io.StringIO()
    argv = list(args) + ["--state-dir", host.state_dir, "--activity-sample", "10"]
    code = gc.main(argv, host=host, out=out, watcher_fn=lambda: watcher)
    return code, out.getvalue()


def live(host, name, *extra, watcher=False):
    flags = ["--allow-clock-skew"] if name == "clock-skew" else []
    code, out = cli(host, "run", name, "--i-understand", "--report", REPORT, *flags, *extra, watcher=watcher)
    rep = json.loads(host.files[REPORT].decode()) if REPORT in host.files else None
    return code, out, rep


def snapshot(h):
    """Everything a fault may change, minus the harness's own state directory."""
    files = {k: v for k, v in h.files.items() if not k.startswith(h.state_dir) and k != REPORT
             and k != "/root/.gl-monitor.state"}
    return {"files": files, "ipt": json.dumps(h.ipt, sort_keys=True), "tc": json.dumps(h.tc, sort_keys=True),
            "wd_running": h.wd["status"] == "running" and not h.wd["paused"], "node": h.node["state"],
            "ntp": h.ntp, "transient_active": sorted(u for u, d in h.transient.items() if d["active"])}


def mutating(h):
    return [c for c in h.command_lines() if MUTATING.match(c)]


def write_exp(tmp_path, name, body):
    d = tmp_path / "exp"
    d.mkdir(exist_ok=True)
    (d / (name + ".yaml")).write_text(body)
    return str(d)


# =========================================================================== library
def test_keccak_known_vectors():
    assert gc.keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert gc.selector("transfer(address,uint256)") == "0xa9059cbb"
    assert gc.selector("epoch()") == "0x900cf0cf"


def test_abi_address_array_and_words():
    data = "0x" + "%064x" % 32 + "%064x" % 2 + "%064x" % int("ab" * 20, 16) + "%064x" % int("cd" * 20, 16)
    assert gc.abi_address_array(data) == ["0x" + "ab" * 20, "0x" + "cd" * 20]
    assert gc.abi_words("0x" + "%064x" % 7) == [7]


def test_prometheus_parser_and_submission_counts():
    m = gc.parse_prom('a_total{outcome="success"} 5\na_total{outcome="timeout"} 2\n# c\nb 1e3\n')
    assert gc.msum(m, "a_total") == 7 and gc.msum(m, "b") == 1000
    m = gc.parse_prom('genlayer_node_consensus_submit_total{outcome="success"} 9\n'
                      'genlayer_node_consensus_submit_total{outcome="reverted"} 3\n')
    assert gc.submit_counts(m) == (12, 3)
    assert gc.submit_counts({}) == (None, None)


def test_all_experiment_files_load_and_cover_every_fault():
    loaded = [gc.load_experiment(os.path.join(EXP_DIR, n + ".yaml")) for n in ALL]
    assert len(loaded) == 11
    assert {e["fault"]["type"] for e in loaded} == set(gc.FAULTS)
    for e in loaded:
        assert e["limits"]["hard_limit_s"] <= gc.GLOBAL_MAX_HARD_LIMIT_S
        assert e["learn"] and e["description"] and e["title"]


GOOD = """\
name: NAME
title: t
description: d
fault: {type: metrics-block, duration_s: 60}
steady_state: [{probe: node_active}]
expect: {recover_within_s: 60}
limits: {hard_limit_s: 300}
"""


@pytest.mark.parametrize("change,msg", [
    (("title: t", "title: t\nrun: rm -rf /"), "unknown key"),
    (("type: metrics-block", "type: fork-bomb"), "fault.type"),
    (("duration_s: 60}", "duration_s: 60, params: {source: '172.16.0.0/12; rm -rf /'}}"), "private IPv4"),
    (("duration_s: 60}", "duration_s: 60, params: {command: reboot}}"), "unknown key"),
    (("hard_limit_s: 300", "hard_limit_s: 3600"), "hard_limit_s must be"),
    (("hard_limit_s: 300", "hard_limit_s: 100"), "shorter than"),
    (("probe: node_active", "probe: cat_node_env"), "unknown probe"),
    (("expect: {recover_within_s: 60}", "expect: {}"), "recover_within_s"),
    (("type: metrics-block, duration_s: 60", "type: node-restart, duration_s: 60"), "one-shot"),
])
def test_invalid_experiments_are_rejected(tmp_path, change, msg):
    d = write_exp(tmp_path, "bad", GOOD.replace("NAME", "bad").replace(*change))
    with pytest.raises(ValueError, match=msg):
        gc.load_experiment(os.path.join(d, "bad.yaml"))


def test_experiment_name_must_match_file(tmp_path):
    d = write_exp(tmp_path, "one", GOOD.replace("NAME", "two"))
    with pytest.raises(ValueError, match="file name"):
        gc.load_experiment(os.path.join(d, "one.yaml"))


def test_shell_metacharacters_in_a_container_name_are_rejected(tmp_path):
    body = GOOD.replace("NAME", "x").replace("type: metrics-block, duration_s: 60",
                                             "type: webdriver-stop, duration_s: 0, params: {container: 'a;reboot'}")
    d = write_exp(tmp_path, "x", body)
    with pytest.raises(ValueError, match="plain name"):
        gc.load_experiment(os.path.join(d, "x.yaml"))
    h = FakeHost()
    e = gc.load_experiment(os.path.join(EXP_DIR, "webdriver-stop.yaml"))
    with pytest.raises(ValueError, match="plain name"):
        gc.FAULTS["webdriver-stop"]({"container": "a;reboot"}, gc.Ctx(h, settings(h), e))


def test_clock_skew_above_the_ceiling_is_rejected():
    h = FakeHost()
    e = gc.load_experiment(os.path.join(EXP_DIR, "clock-skew.yaml"))
    with pytest.raises(ValueError, match="from -300 to 300"):
        gc.FAULTS["clock-skew"]({"skew_s": 3600}, gc.Ctx(h, settings(h), e))


def settings(h, *extra):
    a = gc.build_parser().parse_args(["list", "--state-dir", h.state_dir] + list(extra))
    return gc.Settings(a)


@pytest.mark.parametrize("argv", [
    ["cat", "/opt/genlayer/node.env"],
    ["docker", "cp", "x:/root/.genlayer/keystores/operator.json", "/tmp"],
    ["grep", "KEY", "/opt/genlayer/node.env"],
    ["cp", "/opt/genlayer/node.env", "/tmp/x"],
    ["cp", "/etc/shadow", "/tmp/x"],
    ["systemctl", "mask", "genlayer-node"],
    ["systemctl", "stop", "ssh"],
    ["systemctl", "restart", "docker"],
    ["rm", "-rf", "/opt/genlayer/current/data"],
    ["fallocate", "-l", "100", "/opt/genlayer/current/data/x"],
    ["kill", "-KILL", "1"],
    ["python3", "/tmp/evil.py"],
    ["systemd-run", "--unit=backup", "--", "true"],
    ["systemd-run", "--unit=glv-chaos-x", "--", "/bin/bash", "/tmp/other.sh"],
    ["systemd-run", "--unit=glv-chaos-x", "/bin/bash", "-c", "reboot"],
    ["bash", "-c", "true"],
    ["docker", "rm", "-f", "genlayer-node-webdriver"],
    ["docker", "exec", "genlayer-node-webdriver", "sh"],
    ["docker", "compose", "-f", "/opt/genlayer/docker-compose.yaml", "down"],
    ["iptables", "-F"],
    ["iptables", "-D", "INPUT", "-p", "tcp", "--dport", "22", "-j", "ACCEPT"],
    ["ip6tables", "-I", "INPUT", "1", "-j", "DROP"],
    ["tc", "qdisc", "replace", "dev", "eth0", "root", "netem", "loss", "100%"],
    ["iptables", "-I", "INPUT", "-m", "comment", "--comment", "/root/.ntfy_topic"],
])
def test_safety_gate_refuses(argv):
    h = FakeHost()
    with pytest.raises(gc.SafetyError):
        h.run(argv)


@pytest.mark.parametrize("path", ["/opt/genlayer/node.env", "/root/.ntfy_topic", "/root/.genlayer/keystores/op.json",
                                  "/root/owner-password.txt", "/etc/clarke-failover.env"])
def test_secret_paths_cannot_be_read(path):
    h = FakeHost()
    with pytest.raises(gc.SafetyError):
        h.read_text(path)
    with pytest.raises(gc.SafetyError):
        gc.Host().read_text(path)


def test_every_planned_command_passes_the_gate_and_no_rollback_step_needs_python():
    for n in ALL:
        h = FakeHost()
        e = gc.load_experiment(os.path.join(EXP_DIR, n + ".yaml"))
        ctx = gc.Ctx(h, settings(h), e, {"allow_clock_skew": True}, "20270101T000000Z-" + n)
        f = gc.FAULTS[e["fault"]["type"]](e["fault"]["params"], ctx)
        f.preflight(ctx)
        inj, rb = f.plan(ctx, live=True)
        for s in inj + rb:
            if s.argv:
                gc.check_argv(s.argv, h.state_dir, INSTALL)
        script = gc.render_rollback_script(ctx.run_id, n, rb, h.state_dir)
        assert "node.env" not in script and "keystore" not in script
        assert all(s.kind in ("cmd", "start_unless_masked", "compose_up_if_missing", "restore_clock", "restore_file")
                   for s in rb), n


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck not installed")
def test_generated_rollback_scripts_pass_shellcheck(tmp_path):
    for n in ALL:
        h = FakeHost()
        e = gc.load_experiment(os.path.join(EXP_DIR, n + ".yaml"))
        ctx = gc.Ctx(h, settings(h), e, {"allow_clock_skew": True}, "20270101T000000Z-" + n)
        f = gc.FAULTS[e["fault"]["type"]](e["fault"]["params"], ctx)
        f.preflight(ctx)
        _, rb = f.plan(ctx, live=True)
        p = tmp_path / (n + ".sh")
        p.write_text(gc.render_rollback_script(ctx.run_id, n, rb, h.state_dir))
        r = subprocess.run(["shellcheck", "-s", "bash", str(p)], capture_output=True, text=True)
        assert r.returncode == 0, n + "\n" + r.stdout


# =========================================================================== dry run
@pytest.mark.parametrize("name", ALL)
def test_dry_run_changes_nothing(name):
    h = FakeHost()
    before = snapshot(h)
    code, out = cli(h, "run", name, "--allow-clock-skew")
    assert code == 0, out
    assert "DRY RUN: nothing was changed" in out
    assert mutating(h) == [], mutating(h)
    assert snapshot(h) == before
    assert not any(k.startswith(h.state_dir) for k in h.files)       # writes nothing, not even a report
    assert "Inject (not run):" in out and "Rollback (not run):" in out


def test_plan_is_an_alias_for_the_dry_run():
    h = FakeHost()
    code, out = cli(h, "plan", "webdriver-crash")
    assert code == 0 and "DRY RUN" in out and mutating(h) == []


def test_dry_run_reports_what_a_live_run_would_refuse():
    h = FakeHost(epoch_start_ago=120)
    code, out = cli(h, "run", "clock-skew")
    assert code == 0
    assert "would be refused by: " in out and "epoch" in out and "flag.clock_skew" in out


def test_unknown_or_unnamed_experiment_is_refused():
    h = FakeHost()
    assert cli(h, "run", "everything", "--i-understand")[0] == 4
    assert cli(h, "run", "../../etc/passwd", "--i-understand")[0] == 4
    with pytest.raises(SystemExit):
        cli(h, "run", "--i-understand")
    assert mutating(h) == []


# =========================================================================== live runs
EXPECTED = {
    "webdriver-crash": "PASS", "webdriver-stop": "PASS", "webdriver-hang": "PASS", "node-restart": "PASS",
    "llm-provider-down": "PASS", "llm-rate-limited": "PASS", "disk-fill-critical": "PASS", "clock-skew": "PASS",
    "metrics-port-blocked": "FAIL",   # nothing in the simulated kit notices: the documented blind spot
    "rpc-slow-link": "PASS", "cpu-saturation": "PASS",
}


@pytest.mark.parametrize("name", ALL)
def test_live_run_injects_rolls_back_and_leaves_the_host_as_it_found_it(name):
    h = FakeHost()
    before = snapshot(h)
    code, out, rep = live(h, name)
    assert rep["result"]["verdict"] == EXPECTED[name], out
    assert code == (0 if EXPECTED[name] == "PASS" else 1)
    after = snapshot(h)
    assert after == before, out
    assert h.clock_offset == pytest.approx(0, abs=0.01)
    assert not h.exists(h.state_dir + "/ACTIVE")
    lines = h.command_lines()
    arm = [i for i, c in enumerate(lines) if c.startswith("systemd-run --unit=glv-chaos-deadman-")]
    disarm = [i for i, c in enumerate(lines) if c.startswith("systemctl stop glv-chaos-deadman-")]
    first_change = min(i for i, c in enumerate(lines) if MUTATING.match(c) and not c.startswith("systemd-run --unit=glv-chaos-deadman"))
    assert len(arm) == 1 and arm[0] < first_change, "dead-man must be armed before the fault"
    assert disarm and disarm[-1] > first_change
    assert rep["rollback"]["ran"] and rep["rollback"]["clean"]
    assert rep["deadman"]["fires_after_s"] == rep["experiment"]["hard_limit_s"] + gc.DEADMAN_GRACE_S
    assert rep["timeline"][-1]["t_s"] <= rep["experiment"]["hard_limit_s"] + 5
    md = gc.render_markdown(rep)
    assert "## Verdict: " + EXPECTED[name] in md and "| Time to recover |" in md
    blob = json.dumps(rep) + md + out
    assert SECRET not in blob and VALIDATOR not in blob.lower()


def test_inject_and_rollback_commands_for_each_fault():
    want = {
        "webdriver-crash": (["kill -KILL 4242"], ["docker start genlayer-node-webdriver"]),
        "webdriver-stop": (["docker stop -t 10 genlayer-node-webdriver"], ["docker start genlayer-node-webdriver"]),
        "webdriver-hang": (["docker pause genlayer-node-webdriver"], ["docker unpause genlayer-node-webdriver"]),
        "node-restart": (["systemctl restart genlayer-node"], ["systemctl is-enabled genlayer-node"]),
        "llm-provider-down": (
            ["iptables -I OUTPUT 1 -d 104.18.2.115 -p tcp --dport 443 -m comment --comment glv-chaos:",
             "ip6tables -I OUTPUT 1 -d 2606:4700::6812:273 -p tcp --dport 443"],
            ["iptables -D OUTPUT -d 104.18.2.115 -p tcp --dport 443", "ip6tables -D OUTPUT -d 2606:4700::6812:273"]),
        "llm-rate-limited": (["systemd-run --unit=glv-chaos-stub-", "systemctl restart genlayer-node"],
                             ["systemctl stop glv-chaos-stub-", "cp -p /var/lib/glv-chaos/"]),
        "disk-fill-critical": (["fallocate -l "], ["rm -f /opt/genlayer/glv-chaos-fill-"]),
        "clock-skew": (["timedatectl set-ntp false", "date -u -s @"], ["timedatectl set-ntp true"]),
        "metrics-port-blocked": (["iptables -I INPUT 1 -p tcp -s 172.16.0.0/12 --dport 9153 -m comment"],
                                 ["iptables -D INPUT -p tcp -s 172.16.0.0/12 --dport 9153 -m comment"]),
        "rpc-slow-link": (["tc qdisc add dev eth0 root handle 1: prio bands 4",
                           "tc qdisc add dev eth0 parent 1:4 handle 40: netem delay 300ms 50ms loss 2%",
                           "tc filter add dev eth0 parent 1: protocol ip prio 1 u32 match ip dst 34.149.10.20/32 flowid 1:4"],
                          ["tc qdisc del dev eth0 root"]),
        "cpu-saturation": (["systemd-run --unit=glv-chaos-stress-", "stress-ng --cpu 0 --cpu-load 90 --timeout 300s"],
                           ["systemctl stop glv-chaos-stress-"]),
    }
    assert set(want) == set(ALL)
    for name, (inj, rb) in want.items():
        h = FakeHost()
        live(h, name)
        lines = h.command_lines()
        for frag in inj:
            assert any(frag in c for c in lines), (name, frag)
        last_inject = max(min(i for i, c in enumerate(lines) if frag in c) for frag in inj)
        for frag in rb:
            idx = [i for i, c in enumerate(lines) if frag in c]
            assert idx and max(idx) > last_inject, (name, frag)


def test_iptables_rules_are_tagged_and_fully_removed():
    h = FakeHost()
    code, out, rep = live(h, "llm-provider-down")
    assert all(not v for t in h.ipt.values() for v in t.values())
    tagged = [c for c in h.command_lines() if c.startswith(("iptables -I", "ip6tables -I"))]
    assert tagged and all("glv-chaos:" + rep["run_id"] in c for c in tagged)
    checks = {c["id"]: c for c in rep["result"]["checks"]}
    assert checks["fault-effective"]["ok"]


def test_llm_blackhole_without_a_fallback_provider_fails_and_flags_strike_risk():
    h = FakeHost(llm=LLM_ONE, round_active=True)
    code, out, rep = live(h, "llm-provider-down", "--override", "activity")
    r = rep["result"]
    assert r["verdict"] == "FAIL"
    assert r["consensus_submissions"]["failed"] > 0
    assert r["strike_risk"]["level"] == "elevated"
    assert any(g["id"] == "fault.fallback" and g["status"] == "info" for g in rep["guards"])
    assert snapshot(h)["ipt"] == snapshot(FakeHost())["ipt"]


def test_llm_429_backs_up_restores_byte_for_byte_and_keeps_keys_as_references():
    h = FakeHost()
    original = h.files[LLM_PATH]
    seen = {}
    real_write = h.write_text

    def spy(path, text, mode=0o600):
        if path == LLM_PATH:
            seen["during"] = text
        real_write(path, text, mode)
    h.write_text = spy
    code, out, rep = live(h, "llm-rate-limited")
    assert rep["result"]["verdict"] == "PASS", out
    assert "http://127.0.0.1:18429" in seen["during"]
    assert "${ENV[OPENROUTERKEY]}" in seen["during"] and SECRET not in seen["during"]
    assert h.files[LLM_PATH] == original
    bak = [k for k in h.files if k.endswith("llm-config.bak")]
    assert bak and h.files[bak[0]] == original
    restarts = [c for c in h.command_lines() if c == "systemctl restart genlayer-node"]
    assert len(restarts) == 2                       # one to load the stub, one to load the original


def test_webdriver_stop_without_watchdog_is_a_finding_and_is_repaired():
    h = FakeHost(watchdog=False)
    code, out, rep = live(h, "webdriver-stop")
    r = rep["result"]
    assert r["verdict"] == "FAIL" and code == 1
    assert r["recovered_by"] == "rollback"
    assert any(c["id"] == "self-heal" and not c["ok"] for c in r["checks"])
    assert h.wd["status"] == "running"


def test_webdriver_hang_that_the_watchdog_cannot_clear_is_unpaused_by_rollback():
    h = FakeHost(watchdog_restarts_paused=False)
    code, out, rep = live(h, "webdriver-hang")
    assert rep["result"]["verdict"] == "FAIL"
    assert "watchdog" in rep["result"]["detected_by"]       # it noticed, but could not fix it
    assert h.wd["status"] == "running" and not h.wd["paused"]


def test_webdriver_crash_detected_by_docker_restart_policy():
    h = FakeHost()
    code, out, rep = live(h, "webdriver-crash")
    assert "docker_restart" in rep["result"]["detected_by"]
    assert rep["result"]["recovered_by"] == "self-heal"


def test_clock_is_restored_from_boot_time_even_when_ntp_does_not_fix_it():
    h = FakeHost()
    h.ntp_fixes_clock = False
    code, out, rep = live(h, "clock-skew")
    assert rep["result"]["verdict"] == "PASS"
    assert abs(h.clock_offset) < 0.01 and h.ntp == "yes"
    assert "doctor:host.clock" in rep["result"]["detected_by"]


def test_clock_skew_keeps_ntp_off_if_it_was_off():
    h = FakeHost()
    h.ntp = "no"
    code, out, rep = live(h, "clock-skew", "--override", "baseline")
    assert h.ntp == "no" and abs(h.clock_offset) < 0.01


def test_report_wall_times_are_not_bent_by_the_clock_fault():
    h = FakeHost()
    code, out, rep = live(h, "clock-skew")
    ats = [t["at"] for t in rep["timeline"]]
    assert ats == sorted(ats)


def test_disk_fill_targets_nine_percent_and_detects():
    h = FakeHost()
    code, out, rep = live(h, "disk-fill-critical")
    fills = [c for c in h.command_lines() if c.startswith("fallocate")]
    n = int(fills[0].split()[2])
    assert abs((160 * GB - 60 * GB - n) / (160 * GB) - 0.09) < 0.001
    assert "doctor:host.disk" in rep["result"]["detected_by"]
    assert rep["result"]["time_to_detect_s"] <= 300


def test_node_restart_while_selectable_is_marked_elevated_risk():
    h = FakeHost()
    code, out, rep = live(h, "node-restart")
    r = rep["result"]
    assert r["verdict"] == "PASS"
    assert r["node_down_s"] >= 15 and r["strike_risk"]["level"] == "elevated"
    assert 0 < r["max_blocks_behind"] <= 40


def test_node_restart_when_not_selectable_has_no_strike_risk():
    h = FakeHost(selectable=False)
    code, out, rep = live(h, "node-restart")
    assert rep["result"]["strike_risk"]["level"] == "none"


def test_netem_delay_is_measured_and_removed():
    h = FakeHost()
    code, out, rep = live(h, "rpc-slow-link")
    during = [s["probes"]["chain_rpc_ms"]["value"] for s in rep["samples"] if s["t_s"] < rep["result"]["rollback_at_s"]]
    after = [s["probes"]["chain_rpc_ms"]["value"] for s in rep["samples"] if s["t_s"] > rep["result"]["rollback_at_s"]]
    assert min(during) >= 300 and max(after) < 300
    assert h.tc["eth0"]["root"] == "fq_codel"


def test_history_is_appended_for_live_runs_only():
    h = FakeHost()
    cli(h, "run", "webdriver-crash")
    assert (h.state_dir + "/history.jsonl") not in h.files
    live(h, "webdriver-crash")
    rows = [json.loads(x) for x in h.files[h.state_dir + "/history.jsonl"].decode().splitlines()]
    assert rows[0]["experiment"] == "webdriver-crash" and rows[0]["epoch"] == 3


# =========================================================================== guards
def refused(rep, gid):
    return any(g["id"] == gid for g in rep["result"].get("refused_by", []))


def assert_refused_cleanly(h, code, rep, gid):
    assert code == 3 and rep["result"]["verdict"] == "REFUSED" and refused(rep, gid), rep["result"]
    assert mutating(h) == []


def test_live_needs_root():
    h = FakeHost()
    h.root = False
    code, out, rep = live(h, "webdriver-crash")
    assert_refused_cleanly(h, code, rep, "root")


def test_lock_blocks_a_second_run():
    h = FakeHost()
    h.files[h.state_dir + "/ACTIVE"] = b"20270101T000000Z-other\n"
    code, out, rep = live(h, "webdriver-crash")
    assert_refused_cleanly(h, code, rep, "lock")


def test_never_on_a_failover_standby_even_with_override():
    h = FakeHost()
    h.node["enabled"] = "masked"
    code, out, rep = live(h, "webdriver-crash", "--override", "standby,baseline")
    assert code == 3 and refused(rep, "standby")
    h2 = FakeHost()
    h2.files["/etc/clarke-failover.env"] = b"PRIMARY_HOST=root@x\n"
    code, out, rep = live(h2, "metrics-port-blocked")
    assert_refused_cleanly(h2, code, rep, "standby")


def test_watched_primary_caps_node_downtime(tmp_path):
    h = FakeHost()
    code, out, rep = live(h, "node-restart", watcher=True)
    g = {x["id"]: x for x in rep["guards"]}
    assert g["failover"]["status"] == "info" and rep["result"]["verdict"] == "PASS"
    body = open(os.path.join(EXP_DIR, "node-restart.yaml")).read().replace("max_node_down_s: 180", "max_node_down_s: 400")
    d = write_exp(tmp_path, "node-restart", body)
    h = FakeHost()
    code, out = cli(h, "run", "node-restart", "--i-understand", "--experiments", d, watcher=True)
    assert code == 3 and "failover" in out and mutating(h) == []
    h = FakeHost()
    code, out = cli(h, "run", "node-restart", "--i-understand", "--experiments", d, "--override", "failover",
                    watcher=True)
    assert code == 0


@pytest.mark.parametrize("beh,why", [
    ({"epoch_start_ago": 120}, "started 2 min ago"),
    ({"epoch_start_ago": 86400 - 1200}, "next epoch can begin in"),
    ({"epoch_start_ago": 90000}, "passed its minimum length"),
    ({"epoch_end": 1}, "transition is in progress"),
    ({"chain_up": False}, "could not read the epoch"),
])
def test_epoch_boundary_guard(beh, why):
    h = FakeHost(**beh)
    code, out, rep = live(h, "metrics-port-blocked")
    assert_refused_cleanly(h, code, rep, "epoch")
    assert why in out


def test_epoch_guard_can_be_overridden_explicitly():
    h = FakeHost(epoch_start_ago=90000)
    code, out, rep = live(h, "metrics-port-blocked", "--override", "epoch")
    assert rep["result"]["verdict"] in ("PASS", "FAIL")
    assert any(g["id"] == "epoch" and g["overridden"] for g in rep["guards"])


def test_clarke_epoch_zero_uses_the_zero_epoch_length():
    h = FakeHost(epoch=0, epoch_start_ago=3 * 86400)        # 3 days into a 14-day epoch 0
    code, out, rep = live(h, "webdriver-crash")
    assert rep["result"]["verdict"] == "PASS"
    assert rep["epoch"]["min_duration_s"] == 1209600


def test_activity_guard_refuses_when_genvm_has_no_free_permits():
    h = FakeHost(permits_free=0)
    code, out, rep = live(h, "metrics-port-blocked")
    assert_refused_cleanly(h, code, rep, "activity")
    assert "no free execution permits" in out


def test_activity_guard_refuses_when_submissions_are_happening():
    h = FakeHost(round_active=True)
    h.t = 25.0                                    # the sample window covers a submission at t=30
    code, out, rep = live(h, "metrics-port-blocked")
    assert_refused_cleanly(h, code, rep, "activity")


def test_activity_unknown_without_metrics_refuses_unless_not_selectable():
    h = FakeHost()
    h.metrics = lambda: "genlayer_node_blocks_behind 0\n"
    code, out, rep = live(h, "metrics-port-blocked")
    assert_refused_cleanly(h, code, rep, "activity")
    h = FakeHost(selectable=False)
    h.metrics = lambda: "genlayer_node_blocks_behind 0\n"
    code, out, rep = live(h, "metrics-port-blocked")
    assert rep["result"]["verdict"] != "REFUSED"


def test_one_elevated_risk_run_per_epoch():
    h = FakeHost()
    live(h, "node-restart")                        # elevated: the node was down while selectable
    code, out, rep = live(h, "webdriver-crash")
    assert code == 3 and refused(rep, "budget")
    code, out, rep = live(h, "webdriver-crash", "--override", "budget")
    assert rep["result"]["verdict"] == "PASS"


def test_baseline_must_hold_and_cannot_be_overridden():
    h = FakeHost()
    h.wd["health"] = "unhealthy"
    h.b["watchdog"] = False
    code, out, rep = live(h, "webdriver-crash", "--override", "baseline")
    assert_refused_cleanly(h, code, rep, "baseline")


def test_no_fault_without_a_dead_man_timer():
    h = FakeHost(systemd_run_ok=False)
    code, out, rep = live(h, "llm-provider-down")
    assert code == 3 and rep["result"]["verdict"] == "REFUSED" and "dead-man" in rep["result"]["note"]
    assert not any(c.startswith(("iptables -I", "ip6tables -I")) for c in h.command_lines())
    assert not h.exists(h.state_dir + "/ACTIVE")


def test_missing_tool_refuses():
    h = FakeHost()
    h.programs.discard("stress-ng")
    code, out, rep = live(h, "cpu-saturation")
    assert_refused_cleanly(h, code, rep, "tool:stress-ng")


def test_clock_needs_its_own_flag():
    h = FakeHost()
    code, out = cli(h, "run", "clock-skew", "--i-understand")
    assert code == 3 and "flag.clock_skew" in out and mutating(h) == []


def test_disk_fill_refuses_when_already_low_or_disk_too_small():
    h = FakeHost()
    h.disk["used"] = 150 * GB
    code, out, rep = live(h, "disk-fill-critical", "--override", "baseline")
    assert code == 3 and refused(rep, "fault.disk") or refused(rep, "baseline")
    h = FakeHost()
    h.disk = {"size": 20 * GB, "used": 5 * GB}
    code, out, rep = live(h, "disk-fill-critical")
    assert_refused_cleanly(h, code, rep, "fault.disk")
    assert "2 GiB" in out


def test_llm_block_refuses_when_provider_shares_an_address_with_the_chain_rpc(monkeypatch):
    monkeypatch.setitem(DNS, "openrouter.ai", ["34.149.10.20"])
    h = FakeHost()
    code, out, rep = live(h, "llm-provider-down")
    assert_refused_cleanly(h, code, rep, "fault.protected")


def test_llm_429_refuses_a_config_with_a_literal_key_and_copies_nothing():
    h = FakeHost(llm=LLM_LITERAL)
    code, out, rep = live(h, "llm-rate-limited")
    assert_refused_cleanly(h, code, rep, "fault.literal_key")
    assert not any(k.endswith(".bak") for k in h.files)
    assert SECRET not in out + json.dumps(rep)


def test_netem_refuses_existing_shaping_and_the_ssh_client_address():
    h = FakeHost()
    h.tc["eth0"]["root"] = "htb"
    code, out, rep = live(h, "rpc-slow-link")
    assert_refused_cleanly(h, code, rep, "fault.qdisc")
    h = FakeHost()
    h.ssh_client = "34.149.10.20 51515 22"
    code, out, rep = live(h, "rpc-slow-link")
    assert_refused_cleanly(h, code, rep, "fault.ssh")


# =========================================================================== time limits and rollback
def test_hard_limit_stops_the_run_and_rollback_still_runs(tmp_path):
    body = open(os.path.join(EXP_DIR, "webdriver-stop.yaml")).read()
    d = write_exp(tmp_path, "webdriver-stop", body)
    h = FakeHost(watchdog=False, fail_rollback_cmd=["docker", "start"])
    code, out = cli(h, "run", "webdriver-stop", "--i-understand", "--experiments", d, "--report", REPORT)
    rep = json.loads(h.files[REPORT].decode())
    assert rep["result"]["verdict"] == "ROLLBACK_INCOMPLETE" and code == 2
    hard = rep["experiment"]["hard_limit_s"]
    assert any(t["event"] == "hard-limit" for t in rep["timeline"])
    assert max(s["t_s"] for s in rep["samples"]) < hard
    assert h.exists(h.state_dir + "/ACTIVE")       # left in place so `rollback --pending` can finish the job


def test_abort_condition_rolls_back_early():
    h = FakeHost()
    orig = h._c_fallocate

    def grow(a):
        rc = orig(a)
        h.disk["used"] += int(h.disk["size"] * 0.04)    # the node writes 4% more while the disk is full
        return rc
    h._c_fallocate = grow
    code, out, rep = live(h, "disk-fill-critical")
    assert rep["result"]["verdict"] == "ABORTED" and code == 2
    assert "disk free" in rep["result"]["aborted"]
    assert rep["result"]["rollback_at_s"] < 300
    assert not any(k.startswith(INSTALL + "/glv-chaos-fill") for k in h.files)


def test_a_harness_error_mid_run_still_rolls_back():
    h = FakeHost(raise_on_probe_at=60)
    code, out, rep = live(h, "metrics-port-blocked")
    assert rep["result"]["verdict"] == "ABORTED" and "harness error" in rep["result"]["aborted"]
    assert h.ipt["iptables"]["INPUT"] == []
    assert not h.exists(h.state_dir + "/ACTIVE")


def test_ctrl_c_mid_run_rolls_back():
    h = FakeHost()
    real_sleep = h.sleep

    def sleep(s):
        if h.t > 100 and h.ipt["iptables"]["INPUT"]:
            raise gc.Interrupted("signal 2")
        real_sleep(s)
    h.sleep = sleep
    code, out, rep = live(h, "metrics-port-blocked")
    assert rep["result"]["verdict"] == "ABORTED" and "signal 2" in rep["result"]["aborted"]
    assert h.ipt["iptables"]["INPUT"] == []


class SimulatedKill(BaseException):
    """kill -9: nothing in the process runs after it, not even `finally`."""


def _kill_mid_run(name):
    h = FakeHost()
    state = {"dead": False}
    real_exec = h._exec
    real_sleep = h.sleep

    def exec_(argv, timeout, input_text):
        if state["dead"]:
            raise SimulatedKill()
        return real_exec(argv, timeout, input_text)

    def sleep(s):
        if h.t > 60 and not state["dead"]:
            state["dead"] = True
            raise SimulatedKill()
        real_sleep(s)
    h._exec, h.sleep = exec_, sleep
    with pytest.raises(SimulatedKill):
        live(h, name)
    h._exec, h.sleep = real_exec, real_sleep
    return h


def test_dead_man_timer_rolls_back_after_the_harness_is_killed():
    h = _kill_mid_run("metrics-port-blocked")
    assert h.ipt["iptables"]["INPUT"], "the fault is still in place right after the kill"
    assert h.exists(h.state_dir + "/ACTIVE")
    unit = next(u for u in h.transient if u.startswith("glv-chaos-deadman-"))
    fires = h.transient[unit]["on_active"]
    assert fires == 900 + gc.DEADMAN_GRACE_S
    h.sleep(fires)
    assert h.deadman_fired == [unit]
    assert h.ipt["iptables"]["INPUT"] == [] and not h.exists(h.state_dir + "/ACTIVE")


def test_dead_man_restores_the_clock_after_a_kill():
    h = _kill_mid_run("clock-skew")
    assert abs(h.clock_offset - 45) < 1
    h.sleep(600 + gc.DEADMAN_GRACE_S)
    assert abs(h.clock_offset) < 0.01 and h.ntp == "yes"


def test_rollback_pending_is_the_panic_button():
    h = _kill_mid_run("llm-provider-down")
    assert h.ipt["iptables"]["OUTPUT"]
    code, out = cli(h, "rollback", "--pending")
    assert code == 0 and h.ipt["iptables"]["OUTPUT"] == [] and h.ipt["ip6tables"]["OUTPUT"] == []
    assert not h.exists(h.state_dir + "/ACTIVE")
    code, out = cli(h, "rollback", "--pending")
    assert "no experiment in progress" in out           # idempotent


def test_rollback_all_sweeps_tagged_leftovers():
    h = FakeHost()
    h.ipt["iptables"]["INPUT"].append("-p tcp --dport 9153 -m comment --comment glv-chaos:old -j DROP")
    h.ipt["iptables"]["INPUT"].append("-p tcp --dport 22 -j ACCEPT")
    h.files[INSTALL + "/glv-chaos-fill-old.bin"] = 5 * GB
    h.transient["glv-chaos-stress-old"] = {"unit": "glv-chaos-stress-old", "active": True}
    code, out = cli(h, "rollback", "--all")
    assert h.ipt["iptables"]["INPUT"] == ["-p tcp --dport 22 -j ACCEPT"]
    assert INSTALL + "/glv-chaos-fill-old.bin" not in h.files
    assert not h.transient["glv-chaos-stress-old"]["active"]


def test_rollback_never_starts_a_masked_node():
    h = FakeHost()
    step = gc.Step("start_unless_masked", "x", data={"unit": "genlayer-node"})
    h.node.update(state="inactive", enabled="masked")
    ok, detail = gc.exec_step(h, step)
    assert ok and "NOT started" in detail and h.node["state"] == "inactive"
    assert "systemctl start genlayer-node" not in h.command_lines()


def test_render_cli_writes_markdown(tmp_path):
    h = FakeHost()
    live(h, "webdriver-crash")
    p = tmp_path / "r.json"
    p.write_bytes(h.files[REPORT])
    assert gc.main(["render", str(p), "-o", str(tmp_path / "r.md")]) == 0
    md = (tmp_path / "r.md").read_text()
    assert md.startswith("# Chaos report: webdriver-crash") and "## Guards" in md and "## Timeline" in md


def test_stub_answers_429_and_never_logs_headers(capfd):
    import threading
    import urllib.request
    srv = gc.make_stub(0, 429)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/api/v1/chat/completions" % port, data=b'{"prompt":"x"}',
                                     headers={"Authorization": "Bearer " + SECRET}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        assert e.value.code == 429 and e.value.headers["Retry-After"] == "30"
    finally:
        srv.shutdown()
    logged = capfd.readouterr()
    assert SECRET not in logged.out + logged.err and "-> 429" in logged.out
    assert srv.server_address[0] == "127.0.0.1"


def test_yaml_fixture_sanity():
    assert yaml.safe_load(LLM_ONE)["backends"].keys() == {"openrouter"}
    assert CHAIN.endswith("/")


def test_webdriver_stop_when_docker_keeps_a_stale_healthy_status_is_a_finding():
    # What Docker reports as Health.Status for a STOPPED container decides whether the kit's
    # watchdog restarts it. If it is the last value ("healthy"), the watchdog does nothing.
    h = FakeHost(stopped_health="healthy")
    code, out, rep = live(h, "webdriver-stop")
    assert rep["result"]["verdict"] == "FAIL"
    assert "watchdog" not in rep["result"]["detected_by"]
    assert rep["result"]["recovered_by"] == "rollback" and h.wd["status"] == "running"


# =========================================================================== live dry run, 3 Dec 2026
# Server 1 (Clarke, node v0.6.1, epoch 0, not selectable), commit 798fef4, verbatim:
#   UNKNOWN  epoch       could not read the epoch from the chain: HTTP 403
#   REFUSE   activity    the node is working on a round: 19 GenVM permit(s) in use
# The tests below reproduce that host (403 from the chain RPC, 13 free permits against genvm.permits: 32,
# epoch 0 past its minimum, not selectable) and check what the fixed guards say now.
DAY = 86400


def clarke_epoch0(**kw):
    """Epoch 0 past its 14-day minimum, validator not selectable, 13 free permits with genvm.permits: 32."""
    b = dict(epoch=0, epoch_min=1209600, epoch_start_ago=16 * DAY, selectable=False, permits_free=13)
    b.update(kw)
    return FakeHost(**b)


def test_live_3dec_permits_reading_no_longer_means_work_in_progress():
    h = clarke_epoch0(chain_403_agents=("*",))
    code, out = cli(h, "run", "metrics-port-blocked")
    assert code == 0
    assert "GenVM permit(s) in use" not in out and "working on a round" not in out
    act = [ln for ln in out.splitlines() if " activity " in ln][0]
    assert act.split()[0] == "PASS" and "no GenVM executions and no consensus submissions" in act
    assert mutating(h) == []


def test_live_3dec_rpc_403_is_retried_with_the_cli_user_agent_then_reported():
    h = clarke_epoch0(chain_403_agents=("*",))
    code, out = cli(h, "run", "metrics-port-blocked")
    ep = [ln for ln in out.splitlines() if " epoch " in ln][0]
    assert ep.split()[0] == "UNKNOWN" and "HTTP 403" in ep and "retry: HTTP 403" in ep
    assert "genlayer CLI not installed" in ep
    assert h.chain_agents_seen[:2] == [gc.USER_AGENT, gc.RETRY_USER_AGENT]
    assert "would be refused by: epoch" in out                   # still fail-safe


def test_rpc_that_rejects_our_agent_but_accepts_the_cli_agent():
    h = FakeHost(chain_403_agents=(gc.USER_AGENT, "Python-urllib/3.13"))
    code, out, rep = live(h, "metrics-port-blocked")
    assert any(g["id"] == "epoch" and g["status"] == "pass" for g in rep["guards"])
    assert rep["epoch"]["source"] == "eth_call"
    assert set(h.chain_agents_seen[2:]) == {gc.RETRY_USER_AGENT}  # the working agent is kept for later calls


def test_cli_fallback_on_the_live_3dec_server_reports_the_real_reasons():
    h = clarke_epoch0(chain_403_agents=("*",), cli=True)
    code, out = cli(h, "run", "metrics-port-blocked")
    g = {ln.split()[1]: ln for ln in out.splitlines() if ln.startswith("  ") and len(ln.split()) > 2
         and ln.split()[0] in ("PASS", "REFUSE", "UNKNOWN", "INFO")}
    assert g["epoch"].split()[0] == "REFUSE" and "passed its minimum length" in g["epoch"]
    assert g["activity"].split()[0] == "PASS" and "not in the selectable set" in g["activity"]
    assert "genlayer staking epoch-info --network testnet-clarke" in h.command_lines()
    assert "genlayer staking active-validators --network testnet-clarke" in h.command_lines()


def test_cli_fallback_allows_a_live_run_when_the_epoch_has_room():
    h = FakeHost(chain_403_agents=("*",), cli=True, selectable=False)
    code, out, rep = live(h, "metrics-port-blocked")
    assert rep["result"]["verdict"] in ("PASS", "FAIL")          # ran (FAIL = the documented blind spot)
    assert "via genlayer CLI" in [g for g in rep["guards"] if g["id"] == "epoch"][0]["detail"]
    assert rep["epoch"]["source"].startswith("genlayer CLI")
    assert rep["result"]["strike_risk"]["level"] == "none"


def test_cli_output_that_cannot_be_parsed_stays_unknown():
    h = clarke_epoch0(chain_403_agents=("*",), cli=True, cli_text="✖ Failed to get epoch info\n")
    code, out = cli(h, "run", "metrics-port-blocked")
    assert "UNKNOWN  epoch" in out and "not recognised" in out


def test_not_selectable_passes_even_when_genvm_is_busy():
    h = FakeHost(selectable=False, permits_free=0)
    code, out = cli(h, "run", "metrics-port-blocked")
    act = [ln for ln in out.splitlines() if " activity " in ln][0]
    assert act.split()[0] == "PASS" and "not in the selectable set" in act and "seen:" in act


@pytest.mark.parametrize("text,now,want", [
    ("  Current Epoch: 0 (started 16d 2h 5m ago)\n  Next Epoch:    N/A\n", 10 ** 9,
     {"epoch": 0, "overdue": True, "end": 0, "start": 10 ** 9 - (16 * DAY + 2 * 3600 + 300)}),
    ("\x1b[32m✔\x1b[0m Epoch info\n  Current Epoch: 12 (started 5h 0m ago)\n  Next Epoch:    in 19h 0m\n", 10 ** 9,
     {"epoch": 12, "overdue": False, "next_epoch_earliest": 10 ** 9 + 19 * 3600, "min_duration_s": DAY}),
    ("  Current Epoch: 3 (started 1d 0h 1m ago)\n  Next Epoch:    Next epoch started\n", 10 ** 9,
     {"epoch": 3, "end": 1}),
])
def test_parse_genlayer_cli_epoch_info(text, now, want):
    got = gc.parse_epoch_info_text(text, now)
    for k, v in want.items():
        assert got[k] == v, (k, got)


def test_parse_genlayer_cli_epoch_info_rejects_other_text():
    with pytest.raises(ValueError):
        gc.parse_epoch_info_text("Current Epoch: x\n", 0)


@pytest.mark.parametrize("argv", [
    ["genlayer", "staking", "validator-deposit", "--network", "testnet-clarke"],
    ["genlayer", "account", "export", "--network", "testnet-clarke"],
    ["genlayer", "staking", "epoch-info", "--network", "testnet-clarke", "--password", "x"],
    ["genlayer", "staking", "epoch-info", "--rpc", "http://evil"],
])
def test_genlayer_cli_is_read_only(argv):
    with pytest.raises(gc.SafetyError):
        FakeHost().run(argv)


def test_real_host_sends_a_user_agent_and_json_headers():
    import http.server
    import threading
    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.update(self.headers)
            self.rfile.read(int(self.headers["Content-Length"]))
            b = b'{"jsonrpc":"2.0","id":1,"result":"0x107d"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        res, err, _ = gc.rpc_call(gc.Host(), "http://127.0.0.1:%d/" % srv.server_address[1], "eth_chainId")
    finally:
        srv.shutdown()
    assert res == "0x107d"
    assert seen["User-Agent"] == gc.USER_AGENT and not seen["User-Agent"].startswith("Python-urllib")
    assert seen["Content-Type"] == "application/json" and seen["Accept"] == "application/json"

