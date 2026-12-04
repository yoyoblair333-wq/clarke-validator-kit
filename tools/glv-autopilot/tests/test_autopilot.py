"""glv-autopilot tests. Fully offline: a simulated host (glv-doctor's, extended),
a fake Telegram Bot API on 127.0.0.1, and fake systemctl/docker programs. A socket
guard in conftest.py refuses any connection that is not loopback."""
import io
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys

import pytest

import aphost
import glv_autopilot as ap
from aphost import APHost, LLM, LLM_REL, NOW, SECRET
from fake_telegram import TOKEN, FakeTelegram

CHAT = 424242
OTHER = 999001
TOOL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Clock:
    def __init__(self, t=NOW):
        self.t = float(t)

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def make_cfg(tmp_path, **kw):
    ov = {("telegram", "chat_id"): CHAT, ("autopilot", "state_dir"): str(tmp_path / "state"),
          ("autopilot", "label"): "clarke-1", ("autopilot", "verify_after_s"): 0}
    for k, v in kw.items():
        sec = {"mode": "autopilot", "approval_ttl_s": "autopilot", "fix_cooldown_s": "autopilot",
               "max_fixes_per_day": "autopilot", "realert_after_s": "autopilot",
               "allowed_user_ids": "telegram", "enabled": "fixes", "ignore": "checks",
               "min_operator_balance_gen": "checks", "api_base": "telegram",
               "llm_config": "node", "llm_release_config": "node", "install_dir": "node",
               "env_file": "node"}[k]
        ov[(sec, k)] = v
    return ap.Config(None, ov)


@pytest.fixture
def tg():
    t = FakeTelegram()
    yield t
    t.close()


def make_pilot(tmp_path, tg=None, host=None, **kw):
    cfg = make_cfg(tmp_path, **({"api_base": tg.base} if tg else {}), **kw)
    host = host or APHost("incident")
    clock = Clock()
    client = ap.Telegram(cfg.api_base, TOKEN) if tg else None
    pilot = ap.Autopilot(cfg, host, client, clock=clock, sleep=clock.sleep, executor=host.apply,
                         out=io.StringIO())
    return pilot, host, clock


def keys(findings):
    return {f.key for f in findings}


def everything_written(tg, pilot):
    """All text that left the program or was stored: Telegram, log, state."""
    parts = [t for _, t in tg.sent] if tg else []
    for p in (pilot.state.log_path, pilot.state.path):
        if os.path.exists(p):
            parts.append(open(p).read())
    parts.append(pilot.out.getvalue())
    return "\n".join(parts)


def code_in(text):
    m = re.search(r"Reply YES ([A-Z0-9]{4})", text)
    return m.group(1) if m else None


# ---------------------------------------------------------------- parsing
def test_llm_parser_yaml_and_fallback_agree(monkeypatch):
    text = aphost.fixture("genvm-module-llm.active-incident.yaml")
    with_yaml = ap.parse_llm_backends(text)
    monkeypatch.setitem(sys.modules, "yaml", None)      # as on a host without python3-yaml
    fallback = ap.parse_llm_backends(text)
    assert with_yaml == fallback
    assert fallback["dev"] == {"enabled": True, "host": "https://openrouter.ai/api",
                               "key_env": "OPENAIKEY", "literal_key": False}
    assert fallback["openai"]["enabled"] is False and fallback["atoma"]["enabled"] is False
    assert sorted(b for b, c in fallback.items() if c["enabled"]) == \
        ["anthropic", "dev", "google", "heurist", "xai"]


def test_llm_parser_never_keeps_a_literal_key(monkeypatch):
    text = aphost.fixture("genvm-modules-llm-release.yaml").replace("${ENV[HEURISTKEY]}", SECRET)
    for yaml_mod in (True, False):
        if not yaml_mod:
            monkeypatch.setitem(sys.modules, "yaml", None)
        b = ap.parse_llm_backends(text)
        assert b["heurist"]["literal_key"] is True and b["heurist"]["key_env"] is None
        assert SECRET not in json.dumps(b)


def test_env_names_with_real_grep_never_return_values(tmp_path):
    env = tmp_path / "node.env"
    env.write_text("OPENROUTERKEY=%s\nexport ANTHROPICKEY='%s'\nOPENAIKEY=\nXAIKEY=\"\"\n"
                   "# GEMINIKEY=%s\nGENLAYERNODE_PASSWORD=%s\n" % (SECRET, SECRET, SECRET, SECRET))
    os.chmod(env, 0o600)
    host = ap.Host(str(env))
    if shutil.which("grep") is None:
        pytest.skip("no grep")
    rc, raw = host.run(["grep", "-o", "-E", ap.ENV_NAMES_ALL, str(env)])
    assert SECRET not in raw and "sk-or" not in raw
    names = ap.env_key_names(host, str(env))
    assert names == {"OPENROUTERKEY", "ANTHROPICKEY", "GENLAYERNODE_PASSWORD"}


def test_env_file_is_never_opened_by_python(tmp_path, monkeypatch):
    import builtins
    env = tmp_path / "node.env"
    env.write_text("OPENROUTERKEY=%s\n" % SECRET)
    real_open = builtins.open

    def guarded(path, *a, **k):
        assert "node.env" not in str(path), "autopilot opened node.env"
        return real_open(path, *a, **k)
    monkeypatch.setattr(builtins, "open", guarded)
    assert ap.env_key_names(ap.Host(str(env)), str(env)) == {"OPENROUTERKEY"}


@pytest.mark.parametrize("argv", [
    ["grep", "-o", "-E", ".*", "/opt/genlayer/node.env"],
    ["grep", "-o", "-E", "=.*", "/opt/genlayer/node.env"],
    ["grep", "-o", "-E", ap.ENV_NAMES_ALL, "/root/.genlayer/keystores/operator.json"],
    ["grep", "-h", "KEY", "/opt/genlayer/node.env"],
    ["cat", "/opt/genlayer/node.env"],
    ["journalctl", "-u", "ssh", "--since", "-15 min"],
    ["journalctl", "-u", "genlayer-node", "--since", "yesterday; cat /etc/shadow"],
    ["sed", "-n", "p", "/opt/genlayer/node.env"],
])
def test_read_gate_refuses_anything_else(argv):
    with pytest.raises((ap.Refused, ap.doctor.Refused)):
        ap.Host("/opt/genlayer/node.env").run(argv)


# ---------------------------------------------------------------- detection
def test_healthy_host_has_no_findings(tmp_path):
    findings, ctx = ap.detect(make_cfg(tmp_path), APHost("healthy"))
    assert findings == [], [f.as_dict() for f in findings]
    assert ctx["operator_balance_gen"] == 50


def test_incident_is_detected_with_evidence_and_the_reviewed_fix(tmp_path):
    findings, _ = ap.detect(make_cfg(tmp_path), APHost("incident"))
    assert keys(findings) == {"llm-key-mismatch"}
    f = findings[0]
    assert f.severity == "fail" and f.fix == "llm-use-release-config"
    ev = "\n".join(f.evidence)
    assert "OPENAIKEY (dev)" in ev and "ANTHROPICKEY (anthropic)" in ev
    assert "node.env sets (names only): OPENROUTERKEY" in ev
    assert 'journal: 1 line(s) with "no valid backend detected"' in ev
    assert 'journal: 5 line(s) with "could not detect key for backend"' in ev
    assert "would use: OPENROUTERKEY (openrouter)" in ev
    assert "looks for" in f.plain and "Timeout" in f.plain
    assert SECRET not in json.dumps(f.as_dict())


def test_incident_without_release_config_gives_manual_steps_only(tmp_path):
    h = APHost("incident")
    del h.files[LLM_REL]
    f = ap.detect(make_cfg(tmp_path), h)[0][0]
    assert f.key == "llm-key-mismatch" and f.fix is None and "setllm.sh" in f.manual


def test_release_config_that_also_lacks_a_key_is_not_offered(tmp_path):
    h = APHost("incident")
    h.files[LLM_REL] = aphost.fixture("genvm-module-llm.active-incident.yaml")
    assert ap.detect(make_cfg(tmp_path), h)[0][0].fix is None


def test_literal_key_blocks_the_copy_and_is_never_shown(tmp_path):
    h = APHost("incident")
    h.files[LLM_REL] = h.files[LLM_REL].replace("${ENV[HEURISTKEY]}", SECRET)
    fs, _ = ap.detect(make_cfg(tmp_path), h)
    assert next(f for f in fs if f.key == "llm-key-mismatch").fix is None
    h2 = APHost("healthy")
    h2.files[LLM] = h2.files[LLM].replace("${ENV[HEURISTKEY]}", SECRET)
    fs2, _ = ap.detect(make_cfg(tmp_path), h2)
    assert "llm-literal-key" in keys(fs2)
    assert SECRET not in json.dumps([f.as_dict() for f in fs + fs2])


def test_openaikey_sent_to_openrouter_warning(tmp_path):
    h = APHost("incident")
    h.env_lines.append("OPENAIKEY=" + SECRET)
    fs, _ = ap.detect(make_cfg(tmp_path), h)
    assert "llm-openaikey-to-openrouter" in keys(fs) and "llm-key-mismatch" not in keys(fs)


@pytest.mark.parametrize("change,key,fix", [
    (lambda h: setattr(h, "node_active", "failed"), "node-down", "start-node"),
    (lambda h: setattr(h, "last_log_age", 3600), "node-stalled", "restart-node"),
    (lambda h: setattr(h, "blocks_behind", 150), "falling-behind", "restart-node"),
    (lambda h: setattr(h, "blocks_behind", 20), "falling-behind", None),
    (lambda h: setattr(h, "disk_free", 10 * aphost.dfake.GB), "disk-low", "prune-docker-images"),
    (lambda h: setattr(h, "ntp", "no"), "clock-drift", "enable-ntp"),
    (lambda h: h.containers.update({ap.WEBDRIVER: "running|unhealthy|img|172.18.0.2 "}),
     "webdriver", "restart-webdriver"),
    (lambda h: h.containers.pop(ap.WEBDRIVER), "webdriver", None),
    (lambda h: h.stats.update({"/opt/genlayer/node.env": (0o644, 300)}), "env-file-perms",
     "env-file-owner-only"),
    (lambda h: (aphost.dfake.with_alloy(h), setattr(h, "ufw_out", aphost.dfake.UFW_SSH_ONLY)),
     "metrics-blocked", "ufw-allow-docker-metrics"),
    (lambda h: setattr(h, "restarts", "9"), "node-crashloop", None),
    (lambda h: setattr(h, "balance_wei", 2 * 10 ** 17), "operator-balance-low", None),
])
def test_doctor_faults_map_to_findings_and_fixes(tmp_path, change, key, fix):
    h = APHost("healthy")
    change(h)
    fs = {f.key: f for f in ap.detect(make_cfg(tmp_path), h)[0]}
    assert key in fs, list(fs)
    assert fs[key].fix == fix
    assert fs[key].evidence and fs[key].plain


def test_node_down_gives_one_alert_not_six(tmp_path):
    h = APHost("healthy")
    h.node_active = "failed"
    h.chain_id = None
    h.health_status, h.metrics_status = None, None
    h.ss = aphost.dfake.SS.replace("*:9151", "*:1").replace("*:9153", "*:2").replace("*:9155", "*:3")
    fs = ap.detect(make_cfg(tmp_path), h)[0]
    assert keys(fs) == {"node-down"}
    assert "also failing because the node is down: Node ports listening, Node RPC answers" in fs[0].evidence[-1]


def test_missing_env_file_is_not_called_a_permissions_problem(tmp_path):
    h = APHost("healthy")
    del h.stats["/opt/genlayer/node.env"]
    fs = {f.key: f for f in ap.detect(make_cfg(tmp_path), h)[0]}
    assert "env-file-perms" not in fs and fs["doctor:secrets.file"].fix is None
    assert "does not exist" in fs["doctor:secrets.file"].plain


def test_balance_levels_and_no_full_address(tmp_path):
    h = APHost("healthy")
    h.balance_wei = 0
    f = next(x for x in ap.detect(make_cfg(tmp_path), h)[0] if x.key == "operator-balance-low")
    assert f.severity == "fail" and "0.0000 GEN" in f.evidence[0]
    assert aphost.OPERATOR not in f.evidence[0] and "0xcdcd...cdcd" in f.evidence[0]
    assert "$" not in f.evidence[0] + f.plain + f.manual
    h.balance_wei = 2 * 10 ** 18
    assert "operator-balance-low" not in keys(ap.detect(make_cfg(tmp_path), h)[0])
    assert "operator-balance-low" not in keys(ap.detect(make_cfg(tmp_path, min_operator_balance_gen=0), h)[0])


@pytest.mark.parametrize("fixture_name,key,sev", [
    ("journal-stale-interpreter.txt", "journal:genvm", "fail"),
    ("journal-401.txt", "journal:rpc", "fail"),
    ("journal-webdriver.txt", "journal:webdriver", "fail"),
])
def test_journal_signatures(tmp_path, fixture_name, key, sev):
    h = APHost("healthy")
    h.journal_text = aphost.fixture(fixture_name)
    fs = {f.key: f for f in ap.detect(make_cfg(tmp_path), h)[0]}
    assert fs[key].severity == sev
    assert "line(s) with" in fs[key].evidence[0]
    # raw journal text is never passed on, only counts and times
    assert "PT_INTERP" not in json.dumps(fs[key].as_dict())


def test_precompile_puts_restarts_on_hold(tmp_path, tg):
    pilot, h, _ = make_pilot(tmp_path, tg)
    h.journal_text += aphost.fixture("journal-precompile.txt")
    pilot.tick()
    msg = tg.to(CHAT)[-1]
    assert "On hold: GenVM is precompiling" in msg and "Reply YES" not in msg
    assert pilot.state.d["pending"] == {}


def test_ignore_list_is_respected(tmp_path):
    h = APHost("healthy")
    h.ntp = "no"
    assert "clock-drift" not in keys(ap.detect(make_cfg(tmp_path, ignore="host.clock"), h)[0])


# ---------------------------------------------------------------- the fix gate
def test_every_library_command_and_undo_passes_the_gate(tmp_path):
    cfg = make_cfg(tmp_path)
    for f in ap.FIXES.values():
        bk = f._backup(cfg) if f._backup else None
        for s in f.steps(cfg, bk) + (f.undo(cfg, bk, {"old_mode": "644"}) or []):
            assert ap.check_argv(cfg, s)
    assert ap.check_argv(cfg, ["cp", "-p", LLM, LLM + ".orig-backup-20261203T101500Z"])


HOSTILE = [
    ["rm", "-rf", "/opt/genlayer"],
    ["bash", "-c", "systemctl restart genlayer-node"],
    ["sh", "-c", "cat /opt/genlayer/node.env"],
    ["cat", "/opt/genlayer/node.env"],
    ["cp", "-p", "/opt/genlayer/node.env", "/tmp/x"],
    ["cp", "-p", LLM_REL, "/etc/passwd"],
    ["cp", "-p", "/tmp/evil.yaml", LLM],
    ["cp", "-p", LLM, LLM + ".orig-backup/../../../../etc/cron.d/x"],
    ["cp", "-p", LLM, "/tmp/stolen.yaml"],
    ["systemctl", "mask", "genlayer-node"],
    ["systemctl", "stop", "genlayer-node"],
    ["chmod", "666", "/opt/genlayer/node.env"],
    ["systemctl", "restart", "ssh"],
    ["systemctl", "disable", "genlayer-node"],
    ["docker", "rm", "-f", ap.WEBDRIVER],
    ["docker", "restart", "genlayer-node-alloy"],
    ["docker", "system", "prune", "-af", "--volumes"],
    ["docker", "image", "prune", "-af"],
    ["chmod", "777", "/opt/genlayer/node.env"],
    ["chmod", "644", LLM],
    ["ufw", "disable"],
    ["ufw", "allow", "9153"],
    ["ufw", "allow", "from", "0.0.0.0/0", "to", "any", "port", "9153", "proto", "tcp"],
    ["timedatectl", "set-time", "2020-01-01"],
    ["systemctl", "restart", "genlayer-node", "--no-block;reboot"],
    ["curl", "https://example.com"],
]


@pytest.mark.parametrize("argv", HOSTILE)
def test_gate_refuses_hostile_commands(tmp_path, argv):
    with pytest.raises(ap.Refused):
        ap.check_argv(make_cfg(tmp_path), argv)


def test_fixes_listing_shows_every_command_and_undo(tmp_path):
    out = io.StringIO()
    ap.print_fixes(make_cfg(tmp_path), out)
    text = out.getvalue()
    for fid in ap.FIXES:
        assert fid in text
    assert "cp -p %s %s.orig-backup" % (LLM, LLM) in text
    assert "undo: cp -p %s.orig-backup %s && systemctl restart genlayer-node" % (LLM, LLM) in text
    assert "undo: none possible" in text           # docker image prune


# ---------------------------------------------------------------- Telegram flow
def test_incident_end_to_end_yes_runs_the_exact_fix(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)                                   # first start: skip backlog
    pilot.tick()
    alert = tg.to(CHAT)[-1]
    code = code_in(alert)
    assert alert.startswith("PROBLEM clarke-1: LLM backend is switched off")
    assert "Evidence:" in alert and "Undo: sudo glv-autopilot undo %s" % code in alert
    assert h.executed == []                         # nothing runs without YES
    clock.t += 60
    tg.push(CHAT, "yes %s" % code.lower(), clock.t)
    pilot.poll(0)
    assert h.executed == [["cp", "-p", LLM, LLM + ".orig-backup"],
                          ["cp", "-p", LLM_REL, LLM],
                          ["systemctl", "restart", "genlayer-node"]]
    assert h.files[LLM + ".orig-backup"] == aphost.fixture("genvm-module-llm.active-incident.yaml")
    assert "done and verified" in tg.to(CHAT)[-1] and "Undo: sudo glv-autopilot undo %s" % code in tg.to(CHAT)[-1]
    rec = pilot.state.d["actions"][code]
    assert rec["ok"] and rec["verified"] and rec["undo"][0] == ["cp", "-p", LLM + ".orig-backup", LLM]
    events = [json.loads(l)["event"] for l in open(pilot.state.log_path)]
    for e in ("proposed", "approved", "step", "verified"):
        assert e in events
    assert SECRET not in everything_written(tg, pilot)
    assert TOKEN not in everything_written(tg, pilot)


def test_strangers_are_ignored_and_get_no_reply(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    n = len(tg.sent)
    tg.push(OTHER, "YES %s" % code, clock.t + 5)                     # other chat
    tg.push(-100123456, "YES %s" % code, clock.t + 5, user_id=CHAT)   # group the operator is in
    tg.push(CHAT, "YES %s" % code, clock.t + 5, user_id=OTHER + 1, is_bot=True)  # a bot
    tg.push(OTHER, "status", clock.t + 5)
    tg.push(OTHER, "/pending", clock.t + 5)
    pilot.poll(0)
    assert h.executed == [] and len(tg.sent) == n
    assert tg.to(OTHER) == [] and code in pilot.state.d["pending"]
    ignored = [json.loads(l) for l in open(pilot.state.log_path) if '"ignored"' in l]
    assert len(ignored) == 5 and all("text" not in r for r in ignored)


def test_allowed_user_ids_restricts_a_group_chat(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg, allowed_user_ids="7001")
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t + 1, user_id=7002)
    pilot.poll(0)
    assert h.executed == []
    tg.push(CHAT, "YES %s" % code, clock.t + 2, user_id=7001)
    pilot.poll(0)
    assert len(h.executed) == 3


def test_replayed_approval_runs_once(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    assert len(h.executed) == 3
    tg.push(CHAT, "YES %s" % code, clock.t + 2)          # the operator, or someone, sends it again
    tg.redeliver = True                                    # and the server re-sends old updates
    pilot.poll(0)
    pilot.poll(0)
    assert len(h.executed) == 3
    assert "already used or has expired" in tg.to(CHAT)[-1]
    assert any('"replay_refused"' in l for l in open(pilot.state.log_path))


def test_backlog_before_start_never_approves(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    tg.push(CHAT, "YES ACDE", clock.t - 600)
    tg.push(CHAT, "YES", clock.t - 300)
    pilot.poll(0)
    assert pilot.state.d["offset"] == tg.updates[-1]["update_id"] + 1
    pilot.tick()
    pilot.poll(0)
    assert h.executed == []


def test_reply_written_before_the_proposal_is_refused(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t - 120)       # e.g. clock games or a delayed message
    pilot.poll(0)
    assert h.executed == [] and "older than approval" in tg.to(CHAT)[-1]


def test_approval_expires(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg, approval_ttl_s=300)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    assert "in 5 min" in tg.to(CHAT)[-1]
    clock.t += 301
    pilot.expire()
    assert "approval %s expired. Nothing was changed." % code in tg.to(CHAT)[-1]
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    assert h.executed == [] and "already used or has expired" in tg.to(CHAT)[-1]
    # not re-asked every minute after expiry ...
    n = len(tg.sent)
    clock.t += 60
    pilot.tick()
    assert len(tg.sent) == n
    # ... but 'status' gives a fresh code on request
    tg.push(CHAT, "status", clock.t + 1)
    pilot.poll(0)
    new = code_in(tg.to(CHAT)[-1])
    assert new and new != code


def test_yes_sent_after_expiry_but_processed_late_is_refused(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg, approval_ttl_s=300)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t + 400)
    pilot.poll(0)
    assert h.executed == [] and "expired" in tg.to(CHAT)[-1]


def test_no_declines_and_does_not_nag(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "NO %s" % code, clock.t + 1)
    pilot.poll(0)
    assert h.executed == [] and "skipped" in tg.to(CHAT)[-1]
    n = len(tg.sent)
    clock.t += 3600
    pilot.tick()
    assert len(tg.sent) == n
    clock.t += pilot.cfg.realert_after_s
    pilot.tick()
    assert code_in(tg.to(CHAT)[-1])


def test_wrong_code_and_garbage(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    for t in ("YES ZZZZ", "YES ; rm -rf /", "yes please", "$(reboot)", "YES " + "A" * 5000, "hello"):
        tg.push(CHAT, t, clock.t + 1)
    pilot.poll(0)
    assert h.executed == []
    replies = tg.to(CHAT)
    assert any("No open approval with code ZZZZ" in r for r in replies)
    assert any("commands:" in r for r in replies)
    assert all(len(r) < 4001 for r in replies)


def test_plain_yes_needs_a_code_when_two_are_open(tmp_path, tg):
    h = APHost("incident")
    h.ntp = "no"
    pilot, h, clock = make_pilot(tmp_path, tg, host=h)
    pilot.poll(0)
    pilot.tick()
    assert len(pilot.state.d["pending"]) == 2
    tg.push(CHAT, "YES", clock.t + 1)
    pilot.poll(0)
    assert h.executed == [] and "Please include the code" in tg.to(CHAT)[-1]


def test_plain_yes_works_when_exactly_one_is_open(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    tg.push(CHAT, "Yes", clock.t + 1)
    pilot.poll(0)
    assert len(h.executed) == 3


def test_dry_run_mode_never_executes(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg, mode="dry-run")
    pilot.poll(0)
    pilot.tick()
    assert "Dry-run mode" in tg.to(CHAT)[-1]
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    assert h.executed == []
    assert tg.to(CHAT)[-1].startswith("DRY RUN %s: would run\n  cp -p %s %s.orig-backup" % (code, LLM, LLM))


def test_notify_only_mode_offers_no_code(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg, mode="notify")
    pilot.poll(0)
    pilot.tick()
    msg = tg.to(CHAT)[-1]
    assert code_in(msg) is None and "notify-only mode" in msg
    assert "\n  cp -p %s %s.orig-backup\n  cp -p %s %s\n  systemctl restart genlayer-node\n" % (
        LLM, LLM, LLM_REL, LLM) in msg
    assert "To undo, as root:\n  cp -p %s.orig-backup %s" % (LLM, LLM) in msg
    assert pilot.state.d["pending"] == {}
    tg.push(CHAT, "YES", clock.t + 1)
    pilot.poll(0)
    assert h.executed == []


def test_fix_disabled_in_config_is_not_offered(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg, enabled="restart-node, start-node")
    pilot.poll(0)
    pilot.tick()
    assert code_in(tg.to(CHAT)[-1]) is None and "What to do:" in tg.to(CHAT)[-1]


def test_problem_gone_before_yes_means_nothing_runs(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    h.files[LLM] = h.files[LLM_REL]          # the operator fixed it by hand
    h.journal_text = ""
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    assert h.executed == [] and "gone already" in tg.to(CHAT)[-1]


def test_cooldown_and_daily_limit(tmp_path, tg):
    h = APHost("healthy")
    h.last_log_age = 3600
    pilot, h, clock = make_pilot(tmp_path, tg, host=h, max_fixes_per_day=1)
    h.apply = lambda argv: (h.executed.append(argv), 0)[1]     # restart does not help here
    pilot.executor = pilot.exec = h.apply
    pilot.poll(0)
    pilot.tick()
    tg.push(CHAT, "YES %s" % code_in(tg.to(CHAT)[-1]), clock.t + 1)
    pilot.poll(0)
    assert h.executed == [["systemctl", "restart", "genlayer-node"]]
    assert "check still fails" in tg.to(CHAT)[-1]
    clock.t += 30
    tg.push(CHAT, "status", clock.t)
    pilot.poll(0)
    tg.push(CHAT, "YES %s" % code_in(tg.to(CHAT)[-1]), clock.t + 1)
    pilot.poll(0)
    assert len(h.executed) == 1 and "daily limit" in tg.to(CHAT)[-1]


def test_failed_step_stops_and_points_to_undo(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    calls = []

    def flaky(argv):
        calls.append(argv)
        return 1 if argv[1] == "-p" and argv[2] == LLM_REL else h.apply(argv)
    pilot.exec = flaky
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    assert len(calls) == 2                      # never reached the restart
    assert "step failed (exit 1)" in tg.to(CHAT)[-1] and "undo %s" % code in tg.to(CHAT)[-1]


def test_existing_backup_is_never_overwritten(tmp_path, tg):
    h = APHost("incident")
    h.files[LLM + ".orig-backup"] = "the operator's earlier backup"
    pilot, h, clock = make_pilot(tmp_path, tg, host=h)
    pilot.poll(0)
    pilot.tick()
    tg.push(CHAT, "YES %s" % code_in(tg.to(CHAT)[-1]), clock.t + 1)
    pilot.poll(0)
    assert h.files[LLM + ".orig-backup"] == "the operator's earlier backup"
    assert re.match(r"^.*\.orig-backup-\d{8}T\d{6}Z$", h.executed[0][3])


def test_resolved_message(tmp_path, tg):
    h = APHost("healthy")
    h.ntp = "no"
    pilot, h, clock = make_pilot(tmp_path, tg, host=h, mode="notify")
    pilot.tick()
    h.ntp = "yes"
    clock.t += 60
    pilot.tick()
    assert tg.to(CHAT)[-1] == "clarke-1: resolved: Clock sync"


def test_telegram_errors_never_show_the_token(tmp_path, tg):
    bad = ap.Telegram(tg.base, TOKEN[:-1] + "X")
    with pytest.raises(ap.TelegramError) as e:
        bad.send(CHAT, "hi")
    assert TOKEN[:-1] not in str(e.value) and "401" in str(e.value)
    down = ap.Telegram("http://127.0.0.1:9", TOKEN)
    with pytest.raises(ap.TelegramError) as e:
        down.updates(0, 0)
    assert TOKEN not in str(e.value)


def test_plain_http_to_a_remote_api_is_refused():
    with pytest.raises(ap.Refused):
        ap.Telegram("http://api.telegram.org", TOKEN).send(CHAT, "x")


def test_sockets_to_real_servers_are_blocked_in_tests():
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection(("149.154.167.220", 443), timeout=1)


# ---------------------------------------------------------------- real files, real subprocess
def test_real_cp_backup_fix_and_undo_round_trip(tmp_path, tg, monkeypatch):
    """The LLM fix and its undo with the real `cp`, a real temporary install folder
    and stand-in systemctl, run through Autopilot._exec (the production runner)."""
    root = tmp_path / "opt"
    cfgdir = root / "current/opt/genvm/current/config"
    cfgdir.mkdir(parents=True)
    active, release = cfgdir / "genvm-module-llm.yaml", cfgdir / "genvm-modules-llm-release.yaml"
    active.write_text(aphost.fixture("genvm-module-llm.active-incident.yaml"))
    release.write_text(aphost.fixture("genvm-modules-llm-release.yaml"))
    original = active.read_bytes()
    log = tmp_path / "fake.log"
    monkeypatch.setenv("PATH", os.path.join(TOOL, "tests", "fakebin") + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("FAKE_LOG", str(log))
    cfg = make_cfg(tmp_path, api_base=tg.base, install_dir=str(root))
    h = APHost("incident")
    h.files = {k.replace("/opt/genlayer", str(root)): v for k, v in h.files.items()}
    h.files[str(active)] = active.read_text()
    h.files[str(release)] = release.read_text()
    h.stats = {k.replace("/opt/genlayer", str(root)): v for k, v in h.stats.items()}
    h.env_file = str(root / "node.env")
    fake_stat = h.stat
    h.stat = lambda p: ap.doctor.Host.stat(h, p) if p.startswith(str(cfgdir)) else fake_stat(p)
    h.sha256 = lambda p: ap.Host.sha256(h, p)      # real hashing of the real files
    clock = Clock()
    pilot = ap.Autopilot(cfg, h, ap.Telegram(tg.base, TOKEN), clock=clock, sleep=clock.sleep,
                         out=io.StringIO())

    real_exec = pilot.exec

    def exec_and_sync(argv):
        rc = real_exec(argv)                      # real subprocess, through the gate
        h.files[str(active)] = active.read_text()
        if argv[0] == "systemctl" and "${ENV[OPENROUTERKEY]}" in h.files[str(active)]:
            h.journal_text = ""
        return rc
    pilot.exec = exec_and_sync
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    backup = cfgdir / "genvm-module-llm.yaml.orig-backup"
    assert backup.read_bytes() == original
    assert active.read_bytes() == release.read_bytes()
    assert log.read_text().splitlines() == ["systemctl restart genlayer-node"]
    assert "done and verified" in tg.to(CHAT)[-1]
    # the one-line undo
    assert pilot.undo(code) == 0
    assert active.read_bytes() == original
    assert log.read_text().splitlines()[-1] == "systemctl restart genlayer-node"
    with pytest.raises(SystemExit):
        pilot.undo(code)                          # only once


def test_undo_refuses_when_the_backup_is_gone(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.state.d["actions"]["ACDE"] = {"fix": "llm-use-release-config", "backup": str(tmp_path / "nope"),
                                        "undo": [["cp", "-p", LLM + ".orig-backup", LLM]]}
    with pytest.raises(SystemExit) as e:
        pilot.undo("ACDE")
    assert "missing" in str(e.value)


def test_tampered_undo_record_is_refused_by_the_gate(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.state.d["actions"]["ACDE"] = {"fix": "x", "undo": [["rm", "-rf", "/"]]}
    with pytest.raises(ap.Refused):
        pilot.undo("ACDE")


# ---------------------------------------------------------------- config and token
def test_token_file_must_be_private_and_well_formed(tmp_path):
    p = tmp_path / "telegram.token"
    p.write_text(TOKEN + "\n")
    os.chmod(p, 0o644)
    cfg = ap.Config(None, {("telegram", "token_file"): str(p), ("autopilot", "state_dir"): str(tmp_path)})
    with pytest.raises(SystemExit, match="owner only"):
        cfg.read_token()
    os.chmod(p, 0o600)
    assert cfg.read_token() == TOKEN
    p.write_text("not-a-token")
    with pytest.raises(SystemExit, match="does not hold"):
        cfg.read_token()


@pytest.mark.parametrize("ov,msg", [
    ({("autopilot", "mode"): "yolo"}, "mode must be"),
    ({("node", "install_dir"): "opt/genlayer"}, "plain absolute path"),
    ({("node", "llm_config"): "/opt/x.yaml; rm -rf /"}, "plain absolute path"),
    ({("node", "llm_config"): "/opt/../etc/passwd"}, "plain absolute path"),
    ({("fixes", "enabled"): "restart-node, run-anything"}, "unknown fix"),
    ({("autopilot", "approval_ttl_s"): "999999"}, "between"),
    ({("checks", "operator_address"): "not-an-address"}, "0x address"),
])
def test_bad_config_is_refused(ov, msg):
    with pytest.raises(SystemExit, match=msg):
        ap.Config(None, ov)


def test_example_config_loads(tmp_path):
    cfg = ap.Config(os.path.join(TOOL, "glv-autopilot.ini.example"))
    assert cfg.mode == "approve" and cfg.chat_id is None and cfg.fixes_enabled == set(ap.FIXES)


def test_state_and_log_files_are_private(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.tick()
    for p in (pilot.state.path, pilot.state.log_path):
        assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(pilot.state.dir).st_mode) == 0o700


def test_check_output_shows_what_would_run(tmp_path):
    out = io.StringIO()
    cfg = make_cfg(tmp_path)
    ap.print_check(cfg, ap.detect(cfg, APHost("incident"))[0], out)
    text = out.getvalue()
    assert "With your YES on Telegram, autopilot would run, as root:\n  cp -p %s %s.orig-backup\n" \
        "  cp -p %s %s\n  systemctl restart genlayer-node" % (LLM, LLM, LLM_REL, LLM) in text
    assert text.rstrip().endswith("Nothing on this server was changed.")


def test_only_read_commands_during_detection(tmp_path):
    h = APHost("incident")
    ap.detect(make_cfg(tmp_path), h)
    allowed_first = {"uname", "docker", "systemctl", "journalctl", "timedatectl", "ss", "ufw", "grep"}
    for c in h.calls:
        assert c[0] in allowed_first
        if c[0] == "systemctl":
            assert c[1] in ("is-active", "show")
        if c[0] == "docker":
            assert c[1] in ("version", "inspect", "port", "logs")
        if c[0] == "grep":
            assert c[1] in ("-c", "-o")
    assert h.executed == []


def test_systemd_unit_runs_the_loop_with_hardening():
    unit = open(os.path.join(TOOL, "glv-autopilot.service")).read()
    assert "ExecStart=/usr/bin/python3 /opt/glv-autopilot/glv_autopilot.py --config " \
           "/etc/glv-autopilot/glv-autopilot.ini run" in unit
    for line in ("NoNewPrivileges=yes", "PrivateTmp=yes", "UMask=0077", "Restart=always"):
        assert line in unit


def test_cli_fixes_runs_as_a_separate_process(tmp_path):
    p = subprocess.run([sys.executable, os.path.join(TOOL, "glv_autopilot.py"), "--config",
                        str(tmp_path / "none.ini"), "fixes"], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0 and "llm-use-release-config" in p.stdout


def test_a_crash_while_handling_is_reported_and_not_replayed(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.poll(0)
    pilot.tick()
    code = code_in(tg.to(CHAT)[-1])

    def boom(argv):
        raise subprocess.TimeoutExpired(argv, 180)
    pilot.exec = boom
    tg.push(CHAT, "YES %s" % code, clock.t + 1)
    pilot.poll(0)
    assert "something went wrong" in tg.to(CHAT)[-1]
    n = len(tg.sent)
    pilot.poll(0)                                   # the same update is not handled again
    assert len(tg.sent) == n


def test_telegram_outage_does_not_stop_the_loop(tmp_path, tg):
    pilot, h, clock = make_pilot(tmp_path, tg)
    pilot.tg = ap.Telegram("http://127.0.0.1:9", TOKEN)     # nothing listens there
    pilot.run(max_ticks=2)
    events = [json.loads(l)["event"] for l in open(pilot.state.log_path)]
    assert "poll_failed" in events and "send_failed" in events
    assert "alert" not in events and pilot.state.d["alerted"] == {} and pilot.state.d["pending"] == {}
    pilot.tg = ap.Telegram(tg.base, TOKEN)                  # back online: the alert goes out
    pilot.tick()
    assert code_in(tg.to(CHAT)[-1])


def test_find_chat_lists_chats_without_consuming_them(tg):
    tg.push(CHAT, "hello", NOW)
    out = io.StringIO()
    assert ap.find_chat(ap.Telegram(tg.base, TOKEN), out) == 0
    assert "chat_id = %d" % CHAT in out.getvalue()
    assert all("offset" not in body for m, body in tg.requests if m == "getUpdates")


def test_install_script_into_a_temporary_root(tmp_path):
    root = tmp_path / "root"
    (root / "usr/local/bin").mkdir(parents=True)
    env = dict(os.environ, GLV_ROOT=str(root), GLV_TOKEN_STDIN="1")
    p = subprocess.run(["bash", os.path.join(TOOL, "install.sh")], input=TOKEN + "\n", env=env,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    assert TOKEN not in p.stdout + p.stderr
    tok = root / "etc/glv-autopilot/telegram.token"
    assert tok.read_text().strip() == TOKEN and stat.S_IMODE(tok.stat().st_mode) == 0o600
    ini = root / "etc/glv-autopilot/glv-autopilot.ini"
    assert stat.S_IMODE(ini.stat().st_mode) == 0o600
    assert (root / "opt/glv-autopilot/glv_doctor.py").exists()
    assert (root / "etc/systemd/system/glv-autopilot.service").exists()
    # the installed copy runs on its own and finds glv-doctor next to it
    q = subprocess.run([sys.executable, str(root / "opt/glv-autopilot/glv_autopilot.py"),
                        "--config", str(ini), "fixes"], capture_output=True, text=True, timeout=30,
                       env=dict(os.environ, GLV_DOCTOR_DIR=""), cwd=str(tmp_path))
    assert q.returncode == 0 and "ufw-allow-docker-metrics" in q.stdout
    # re-running keeps config and token
    ini.write_text(ini.read_text().replace("chat_id =", "chat_id = 5"))
    p2 = subprocess.run(["bash", os.path.join(TOOL, "install.sh")], input="", env=env,
                        capture_output=True, text=True, timeout=60)
    assert p2.returncode == 0 and "Kept your existing" in p2.stdout
    assert "chat_id = 5" in ini.read_text()
