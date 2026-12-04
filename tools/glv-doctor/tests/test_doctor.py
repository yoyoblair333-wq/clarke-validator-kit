import json

import pytest

import glv_doctor as d
from fakehost import (FakeHost, GB, METRICS, SECRET, UFW_FIXED, UFW_HEAD, UFW_INACTIVE,
                      UFW_SSH_ONLY, with_alloy)


def run(host, *argv):
    results = d.run_checks(host, d.parse_args(list(argv)))
    return {r.id: r for r in results}, results


def status(host, cid, *argv):
    return run(host, *argv)[0][cid].status


# ---------------------------------------------------------------- healthy host
def test_healthy_kit_host_has_no_failures():
    by_id, results = run(FakeHost())
    assert [r.id for r in results if r.status == d.FAIL] == []
    assert d.exit_code(results) == 1          # Alloy is optional and absent: one warning
    assert [r.id for r in results if r.status == d.WARN] == ["mon.alloy"]


def test_healthy_host_with_monitoring_exits_zero():
    _, results = run(with_alloy(FakeHost()))
    assert d.exit_code(results) == 0
    assert all(r.status == d.PASS for r in results)


def test_every_check_reports_once_with_unique_id():
    _, results = run(FakeHost())
    ids = [r.id for r in results]
    assert len(ids) == len(d.CHECKS) == len(set(ids))


def test_every_warn_or_fail_has_a_fix():
    h = FakeHost()
    h.node_active, h.docker_version, h.ufw_out, h.cores = "failed", None, UFW_SSH_ONLY, 2
    h.chain_id, h.health_status, h.metrics_status, h.stats = None, None, None, {}
    for r in run(h)[1]:
        if r.status in (d.WARN, d.FAIL):
            assert r.fix, r.id


# ------------------------------------------------------- the ufw / 9153 incident
def test_ufw_blocks_alloy_from_metrics_port_is_detected():
    h = with_alloy(FakeHost())
    h.ufw_out = UFW_SSH_ONLY
    r = run(h)[0]["mon.metrics_path"]
    assert r.status == d.FAIL
    assert "logs arrive but metrics do not" in r.detail
    assert "ufw allow from 172.16.0.0/12 to any port 9153 proto tcp" in r.fix


def test_ufw_fix_rule_clears_the_failure():
    h = with_alloy(FakeHost())
    h.ufw_out = UFW_FIXED
    assert status(h, "mon.metrics_path") == d.PASS


def test_ufw_incident_counts_alloy_scrape_errors_without_printing_them():
    h = with_alloy(FakeHost())
    h.ufw_out = UFW_SSH_ONLY
    h.alloy_logs = ('level=warn msg="scrape failed" target=http://host.docker.internal:9153/metrics '
                    'err="context deadline exceeded" token=%s\n' % SECRET) * 3 + "level=info ok\n"
    r = run(h)[0]["mon.metrics_path"]
    assert "3 failed scrapes" in r.detail
    assert SECRET not in d.render_text(run(h)[1], h)


def test_ufw_without_alloy_is_only_a_warning():
    h = FakeHost()
    h.ufw_out = UFW_SSH_ONLY
    r = run(h)[0]["mon.metrics_path"]
    assert r.status == d.WARN and "172.16.0.0/12" in r.fix


def test_ufw_inactive_or_missing_passes():
    h = with_alloy(FakeHost())
    h.ufw_out = UFW_INACTIVE
    assert status(h, "mon.metrics_path") == d.PASS
    h2 = with_alloy(FakeHost())
    h2.ufw_out = None
    assert status(h2, "mon.metrics_path") == d.PASS


def test_ufw_not_readable_without_root_is_skipped_not_guessed():
    h = with_alloy(FakeHost())
    h.root, h.ufw_out = False, UFW_SSH_ONLY
    assert status(h, "mon.metrics_path") == d.SKIP


def test_rule_for_wrong_range_does_not_count():
    h = with_alloy(FakeHost(), ip="172.18.0.3")
    h.ufw_out = UFW_HEAD + "9153/tcp                   ALLOW IN    10.0.0.0/8\n"
    assert status(h, "mon.metrics_path") == d.FAIL


def test_metrics_on_localhost_only_cannot_be_reached_by_container():
    h = with_alloy(FakeHost())
    h.ss = h.ss.replace("*:9153", "127.0.0.1:9153")
    r = run(h)[0]["mon.metrics_path"]
    assert r.status == d.FAIL and "localhost only" in r.detail


@pytest.mark.parametrize("rule,expected", [
    ("9153/tcp                   ALLOW IN    172.16.0.0/12", True),
    ("9153                       ALLOW       172.16.0.0/12", True),
    ("9153/tcp                   ALLOW IN    Anywhere", True),
    ("9000:9200/tcp              ALLOW IN    172.16.0.0/12", True),
    ("80,9153/tcp                ALLOW IN    172.18.0.0/16", True),
    ("Anywhere                   ALLOW IN    172.18.0.3", True),
    ("9153/tcp on docker0        ALLOW IN    Anywhere", True),
    ("9153/udp                   ALLOW IN    172.16.0.0/12", False),
    ("9153/tcp                   ALLOW OUT   172.16.0.0/12", False),
    ("9153/tcp                   DENY IN     172.16.0.0/12", False),
    ("9151/tcp                   ALLOW IN    172.16.0.0/12", False),
    ("9153/tcp (v6)              ALLOW IN    Anywhere (v6)", False),
    ("Nginx Full                 ALLOW IN    Anywhere", False),
])
def test_ufw_rule_parsing(rule, expected):
    info = d.parse_ufw(UFW_HEAD + rule + "\n")
    assert d.ufw_allows(info, 9153, "172.18.0.3") is expected


def test_ufw_first_matching_rule_wins():
    deny_first = d.parse_ufw(UFW_HEAD + "9153/tcp  DENY IN  172.16.0.0/12\n9153/tcp  ALLOW IN  Anywhere\n")
    assert d.ufw_allows(deny_first, 9153, "172.18.0.3") is False
    allow_first = d.parse_ufw(UFW_HEAD + "9153/tcp  ALLOW IN  172.16.0.0/12\n9153/tcp  DENY IN  Anywhere\n")
    assert d.ufw_allows(allow_first, 9153, "172.18.0.3") is True
    assert d.ufw_allows(allow_first, 9153, "198.51.100.7") is False


def test_ufw_default_allow_policy_is_respected():
    info = d.parse_ufw("Status: active\nDefault: allow (incoming), allow (outgoing)\n")
    assert d.ufw_allows(info, 9153, "172.18.0.3") is True


# ------------------------------------------------------------ docker, node, webdriver
def test_docker_missing():
    h = FakeHost()
    h.docker_version = None
    by_id = run(h)[0]
    assert by_id["docker.daemon"].status == d.FAIL and "get.docker.com" in by_id["docker.daemon"].fix
    assert by_id["webdriver.health"].status == d.SKIP


def test_docker_daemon_down():
    h = FakeHost()
    h.docker_version = ""
    assert status(h, "docker.daemon") == d.FAIL


def test_node_service_stopped():
    h = FakeHost()
    h.node_active = "failed"
    r = run(h)[0]["node.running"]
    assert r.status == d.FAIL and "systemctl start genlayer-node" in r.fix


def test_node_running_as_docker_container_is_recognised():
    h = FakeHost()
    h.node_active, h.stats = "inactive", {k: v for k, v in h.stats.items() if "systemd" not in k}
    h.containers[d.NODE_CONTAINER] = "running|none|yeagerai/genlayer-node:v0.6.1|172.18.0.4 "
    r = run(h)[0]["node.running"]
    assert r.status == d.PASS and "docker" in r.detail


def test_no_node_at_all():
    h = FakeHost()
    h.node_active, h.stats = "inactive", {}
    assert status(h, "node.running") == d.FAIL


def test_crash_loop_warns():
    h = FakeHost()
    h.restarts = "14"
    assert status(h, "node.restarts") == d.WARN


def test_silent_node_warns_after_15_minutes():
    h = FakeHost()
    h.last_log_age = 1200
    assert status(h, "node.logs") == d.WARN
    h.last_log_age = 600
    assert status(h, "node.logs") == d.PASS


def test_webdriver_unhealthy_missing_and_stopped():
    h = FakeHost()
    h.containers[d.WEBDRIVER] = "running|unhealthy|img|172.18.0.2 "
    r = run(h)[0]["webdriver.health"]
    assert r.status == d.FAIL and "docker restart genlayer-node-webdriver" in r.fix
    h.containers[d.WEBDRIVER] = "exited|none|img| "
    assert status(h, "webdriver.health") == d.FAIL
    del h.containers[d.WEBDRIVER]
    assert "docker compose up -d" in run(h)[0]["webdriver.health"].fix


def test_webdriver_published_on_all_addresses_warns():
    h = FakeHost()
    h.ss = h.ss.replace("127.0.0.1:4444", "0.0.0.0:4444")
    assert status(h, "webdriver.health") == d.WARN


def test_watchdog_and_phone_alert_checks():
    h = FakeHost()
    del h.stats["/etc/cron.d/gl-webdriver-watchdog"], h.stats["/root/.ntfy_topic"]
    by_id = run(h)[0]
    assert by_id["webdriver.watchdog"].status == d.WARN
    assert by_id["mon.alerts"].status == d.WARN and "ntfy" in by_id["mon.alerts"].fix


def test_alloy_container_states_and_public_ui():
    h = with_alloy(FakeHost())
    h.containers[d.ALLOY] = "restarting|unhealthy|grafana/alloy:v1.22.0| "
    assert status(h, "mon.alloy") == d.FAIL
    h = with_alloy(FakeHost())
    h.alloy_ports = "12345/tcp -> 0.0.0.0:12345\n12345/tcp -> [::]:12345\n"
    r = run(h)[0]["mon.alloy_ui"]
    assert r.status == d.WARN and "127.0.0.1:12345:12345" in r.fix


# ----------------------------------------------------------------------- version
def test_version_up_to_date_and_outdated():
    h = FakeHost()
    assert status(h, "node.version") == d.PASS
    h.tags = ["v0.6.1", "v0.7.0", "v0.10.0", "v0.9.9-rc1", "latest"]
    r = run(h)[0]["node.version"]
    assert r.status == d.WARN and "v0.10.0" in r.detail      # numeric, not text, ordering


def test_version_below_documented_minimum_fails():
    h = FakeHost()
    h.metrics_text = METRICS.replace("v0.6.1", "v0.5.9")
    assert status(h, "node.version") == d.FAIL


def test_version_falls_back_to_version_file_and_latest_flag():
    h = FakeHost()
    h.metrics_status = None
    h.tags = None
    assert status(h, "node.version") == d.WARN                 # lookup failed
    assert status(h, "node.version", "--latest", "v0.6.1") == d.PASS
    assert status(h, "node.version", "--latest", "v0.6.2") == d.WARN


def test_offline_makes_no_internet_requests():
    h = FakeHost()
    run(h, "--offline")
    assert not [u for u in h.urls if not u.startswith("http://127.0.0.1")]


# --------------------------------------------------------------------- resources
def test_resource_thresholds():
    h = FakeHost()
    h.cores = 4
    assert status(h, "host.cpu") == d.WARN
    h = FakeHost()
    h.files["/proc/meminfo"] = "MemTotal: 8000000 kB\nMemAvailable: 4000000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n"
    by_id = run(h)[0]
    assert by_id["host.ram"].status == d.WARN and by_id["host.swap"].status == d.WARN
    h = FakeHost()
    h.files["/proc/meminfo"] = "MemTotal: 16000000 kB\nMemAvailable: 900000 kB\nSwapTotal: 1000 kB\nSwapFree: 100 kB\n"
    by_id = run(h)[0]
    assert by_id["host.ram"].status == d.WARN and by_id["host.swap"].status == d.WARN
    h = FakeHost()
    h.files["/proc/loadavg"] = "20 20 20.5 1/1 1\n"
    assert status(h, "host.load") == d.WARN


@pytest.mark.parametrize("total,free,expected", [
    (160, 100, d.PASS), (160, 25, d.WARN), (160, 10, d.FAIL), (80, 60, d.WARN)])
def test_disk_thresholds(total, free, expected):
    h = FakeHost()
    h.disk_total, h.disk_free = total * GB, free * GB
    assert status(h, "host.disk") == expected


def test_clock_states():
    h = FakeHost()
    assert status(h, "host.clock") == d.PASS
    h.ntp = "no"
    r = run(h)[0]["host.clock"]
    assert r.status == d.WARN and "timedatectl set-ntp true" in r.fix
    h.ntp = ""
    assert status(h, "host.clock") == d.SKIP
    h.ntp, h.upstream_date_offset = "yes", 300
    assert status(h, "host.clock") == d.FAIL                   # 5 minutes off the RPC server


# ------------------------------------------------------------- ports, rpc, sync
def test_missing_node_port_fails():
    h = FakeHost()
    h.ss = h.ss.replace("LISTEN 0 4096 *:9153 *:*\n", "")
    r = run(h)[0]["net.ports"]
    assert r.status == d.FAIL and "9153" in r.detail


def test_ports_open_to_internet_when_ufw_off_or_rule_too_wide():
    h = FakeHost()
    h.ufw_out = UFW_INACTIVE
    assert status(h, "net.exposure") == d.WARN          # ufw off, ports on all addresses
    h.ufw_out = UFW_SSH_ONLY
    assert status(h, "net.exposure") == d.PASS
    h.ufw_out = UFW_FIXED
    assert status(h, "net.exposure") == d.PASS          # Docker-only rule is not "public"
    h.ufw_out = UFW_HEAD + "9151/tcp                   ALLOW IN    Anywhere\n"
    assert "9151" in run(h)[0]["net.exposure"].detail


def test_fresh_kit_install_with_ssh_only_firewall():
    # Straight after install.sh: SSH-only ufw, no Alloy. The only notes are the
    # two monitoring warnings, and nothing fails.
    h = FakeHost()
    h.ufw_out = UFW_SSH_ONLY
    results = run(h)[1]
    assert [r.id for r in results if r.status == d.WARN] == ["mon.alloy", "mon.metrics_path"]
    assert not [r.id for r in results if r.status == d.FAIL]


def test_rpc_down_wrong_chain_and_ok():
    h = FakeHost()
    assert "4221" in run(h)[0]["rpc.local"].detail
    h.chain_id = "0x1"
    assert status(h, "rpc.local") == d.FAIL
    h.chain_id = None
    by_id = run(h)[0]
    assert by_id["rpc.local"].status == d.FAIL and by_id["node.sync"].status == d.SKIP


def test_rpc_port_open_but_method_refused_is_a_warning_not_a_failure():
    h = FakeHost()
    h.chain_id = "ERROR"
    r = run(h)[0]["rpc.local"]
    assert r.status == d.WARN and "answered" in r.detail


def test_upstream_rpc_unreachable_warns():
    h = FakeHost()
    h.upstream_ok = False
    assert status(h, "rpc.upstream") == d.WARN


@pytest.mark.parametrize("behind,expected", [(0, d.PASS), (4, d.PASS), (5, d.WARN),
                                             (99, d.WARN), (100, d.FAIL), (5000, d.FAIL)])
def test_sync_thresholds(behind, expected):
    h = FakeHost()
    h.blocks_behind = behind
    assert status(h, "node.sync") == expected


def test_health_and_metrics_endpoints():
    h = FakeHost()
    h.health_status = 503
    assert status(h, "ops.health") == d.FAIL
    h.health_status = None
    assert status(h, "ops.health") == d.FAIL
    h = FakeHost()
    h.metrics_text = "go_goroutines 12\n"
    assert status(h, "ops.metrics") == d.WARN
    h.metrics_status = None
    assert status(h, "ops.metrics") == d.FAIL


def test_custom_ports_from_config_are_used():
    h = FakeHost()
    h.files["/opt/genlayer/current/configs/node/config.yaml"] = \
        h.files["/opt/genlayer/current/configs/node/config.yaml"].replace("9153", "9253")
    h.ss = h.ss.replace("9153", "9253")
    by_id = run(h)[0]
    assert by_id["net.ports"].status == d.PASS
    assert any(u.startswith("http://127.0.0.1:9253/") for u in h.urls)


# ------------------------------------------------------------ secrets and safety
def test_llm_provider_present_missing_and_skipped():
    h = FakeHost()
    assert status(h, "llm.provider") == d.PASS
    h.env_lines = [ln for ln in h.env_lines if not ln.startswith("OPENROUTERKEY")]
    r = run(h)[0]["llm.provider"]
    assert r.status == d.FAIL and "setllm.sh" in r.fix
    h.env_lines.append("OPENROUTERKEY=")                      # name there, value empty
    assert status(h, "llm.provider") == d.FAIL
    assert status(h, "llm.provider", "--no-env-scan") == d.SKIP


def test_any_documented_provider_name_counts():
    for name in d.LLM_KEY_NAMES:
        h = FakeHost()
        h.env_lines = [name + "=x"]
        assert status(h, "llm.provider") == d.PASS, name


def test_rpc_key_and_password_names():
    h = FakeHost()
    h.env_lines = ["OPENROUTERKEY=x"]
    r = run(h)[0]["secrets.names"]
    assert r.status == d.FAIL and "setkey.sh" in r.fix and "setnodepass.sh" in r.fix


def test_env_file_permissions_and_absence():
    h = FakeHost()
    h.stats["/opt/genlayer/node.env"] = (0o644, 300)
    r = run(h)[0]["secrets.file"]
    assert r.status == d.FAIL and "chmod 600" in r.fix
    del h.stats["/opt/genlayer/node.env"]
    by_id = run(h)[0]
    assert by_id["secrets.file"].status == d.FAIL and by_id["llm.provider"].status == d.SKIP


def test_secret_values_never_appear_in_any_output():
    for mutate in (lambda h: None, lambda h: setattr(h, "ufw_out", UFW_SSH_ONLY),
                   lambda h: setattr(h, "env_lines", ["OPENROUTERKEY=" + SECRET])):
        h = with_alloy(FakeHost())
        mutate(h)
        _, results = run(h)
        assert SECRET not in d.render_text(results, h)
        assert SECRET not in d.render_json(results, h)


def test_env_file_is_never_opened_by_the_doctor_only_counted_by_grep():
    h = FakeHost()
    run(h)
    assert not [p for p in h.reads if "env" in p]
    greps = [c for c in h.calls if c[0] == "grep"]
    assert greps and all(c[1:3] == ["-c", "-E"] and c[-1] == "/opt/genlayer/node.env" for c in greps)


def test_host_refuses_to_read_secret_files():
    real = d.Host()
    for path in ("/opt/genlayer/node.env", "/opt/genlayer/.env", "/root/.ntfy_topic",
                 "/root/.genlayer/keystores/operator.json", "/root/owner-password.txt"):
        with pytest.raises(d.Refused):
            real.read_text(path)


@pytest.mark.parametrize("argv", [
    ["ufw", "allow", "9153"], ["ufw", "status"], ["docker", "restart", "x"],
    ["docker", "exec", "x", "sh"], ["systemctl", "restart", "genlayer-node"],
    ["rm", "-rf", "/tmp/x"], ["cat", "/opt/genlayer/node.env"], ["grep", "KEY", "/opt/genlayer/node.env"],
    ["timedatectl", "set-ntp", "true"], ["bash", "-c", "true"]])
def test_real_host_refuses_commands_off_the_read_only_list(argv):
    with pytest.raises(d.Refused):
        d.Host().run(argv)


def test_only_allowlisted_read_only_commands_run_in_every_scenario():
    changing = {"restart", "start", "stop", "enable", "disable", "allow", "deny", "delete",
                "rm", "exec", "run", "prune", "up", "down", "set-ntp", "kill", "reload"}
    hosts = [FakeHost(), with_alloy(FakeHost())]
    hosts[1].ufw_out = UFW_SSH_ONLY
    for h in hosts:
        run(h)
        assert h.calls
        for call in h.calls:
            assert any(tuple(call[:len(a)]) == a for a in d.ALLOWED_COMMANDS), call
            assert call[1] not in changing, call


def test_source_has_no_write_calls():
    src = open(d.__file__).read()
    for needle in ('open(path, "w', "os.remove", "os.unlink", "shutil.rmtree", "os.chmod",
                   "shell=True", "os.system"):
        assert needle not in src, needle


# ------------------------------------------------------------------------ output
def test_json_output_shape():
    h = with_alloy(FakeHost())
    h.ufw_out = UFW_SSH_ONLY
    _, results = run(h)
    doc = json.loads(d.render_json(results, h))
    assert doc["tool"] == "glv-doctor" and doc["exit_code"] == 2
    assert sum(doc["summary"].values()) == len(doc["checks"]) == len(d.CHECKS)
    assert set(doc["checks"][0]) == {"id", "title", "status", "detail", "fix"}
    bad = [c for c in doc["checks"] if c["id"] == "mon.metrics_path"][0]
    assert bad["status"] == "fail" and "172.16.0.0/12" in bad["fix"]


def test_main_prints_json_and_returns_exit_code(capsys):
    assert d.main(["--json"], host=with_alloy(FakeHost())) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["fail"] == 0
    h = FakeHost()
    h.node_active = "failed"
    assert d.main(["--no-color"], host=h) == 2
    out = capsys.readouterr().out
    assert "[FAIL] Node process" in out and "Fix:" in out and "Nothing on this server was changed." in out


def test_text_output_hides_addresses_and_mentions_sudo_when_not_root():
    h = FakeHost()
    h.root = False
    text = d.render_text(run(h)[1], h)
    assert "Use sudo" in text and "0x" not in text


def test_one_broken_check_does_not_hide_the_rest():
    h = FakeHost()
    h.files["/proc/loadavg"] = None
    h.cpu_count = lambda: 1 / 0
    _, results = run(h)
    assert len(results) == len(d.CHECKS)
    assert any(r.status == d.SKIP and "could not run" in r.detail for r in results)


def test_simple_yaml_parser():
    cfg = d.parse_simple_yaml("a:\n  b:\n    port: 9153 # note\n  c: 'x'\nd: 1\n")
    assert cfg == {"a.b.port": "9153", "a.c": "x", "d": "1"}


def test_ss_parser_handles_ipv4_ipv6_and_wildcards():
    ports = d.parse_ss("LISTEN 0 1 127.0.0.1:4444 0.0.0.0:*\nLISTEN 0 1 [::]:9153 [::]:*\n"
                       "LISTEN 0 1 *:9151 *:*\nLISTEN 0 1 [::1]:3999 [::]:*\n")
    assert ports == {4444: {"127.0.0.1"}, 9153: {"::"}, 9151: {"*"}, 3999: {"::1"}}


# ------------------------------------------ real grep, real files, real process
def _make_install(tmp_path):
    env = tmp_path / "node.env"
    env.write_text("# comment\nOPENROUTERKEY=%s\nGEMINIKEY=\n%s='%s'\n" % (SECRET, d.RPC_KEY_NAME, SECRET))
    env.chmod(0o600)
    return env


def test_real_grep_counts_names_and_returns_no_values(tmp_path):
    env = _make_install(tmp_path)
    args = d.parse_args(["--install-dir", str(tmp_path)])
    ctx = d.Ctx(d.Host(), args)
    assert ctx.env_count(d.LLM_KEY_NAMES) == 1          # the empty GEMINIKEY does not count
    assert ctx.env_count((d.RPC_KEY_NAME,)) == 1
    assert ctx.env_count((d.PASSWORD_NAME,)) == 0
    assert args.env_file == str(env)


def test_real_run_prints_no_secret_and_changes_no_file(tmp_path):
    import subprocess
    import sys
    _make_install(tmp_path)
    before = {p: (p.stat().st_mtime_ns, p.stat().st_size, p.stat().st_mode) for p in tmp_path.rglob("*")}
    for flag in ("--json", "--no-color"):
        p = subprocess.run([sys.executable, d.__file__, flag, "--offline", "--install-dir", str(tmp_path)],
                           capture_output=True, text=True, timeout=120)
        assert p.returncode in (0, 1, 2)
        assert SECRET not in p.stdout and SECRET not in p.stderr
        assert "provider key name(s) set" in p.stdout
    after = {p: (p.stat().st_mtime_ns, p.stat().st_size, p.stat().st_mode) for p in tmp_path.rglob("*")}
    assert before == after
