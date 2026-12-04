import io
import json
import os
import re

import pytest

from conftest import ALL_CONFIRMS, Clock, assert_no_secrets, by_id, gd, launch

INSTALL = "/opt/genlayer"
LLM = INSTALL + "/current/opt/genvm/current/config/genvm-module-llm.yaml"
CFG = INSTALL + "/current/configs/node/config.yaml"
VW = "0x" + "cd" * 20

# The config that bit this kit's operators: GenVM's default LLM config as shipped,
# where the only enabled reader of OPENAIKEY is the `dev` backend (to openrouter.ai)
# and nothing reads OPENROUTERKEY (research/docs-vs-code F01/F02).
INCIDENT_LLM = """lua_script_path: ${exeDir}/../config/genvm-llm-default.lua
backends:
  dev:
    enabled: true
    provider: openai-compatible
    host: https://openrouter.ai/api
    key: ${ENV[OPENAIKEY]}
    meta: {priority: 100}
    models:
      openai/gpt-4o: {supports_json: true, supports_image: true}
  openai:
    enabled: false
    provider: openai-compatible
    host: https://api.openai.com
    key: ${ENV[OPENAIKEY]}
    models:
      gpt-4o: {supports_json: true, supports_image: true}
  anthropic:
    enabled: true
    provider: anthropic
    host: https://api.anthropic.com
    key: ${ENV[ANTHROPICKEY]}
    models:
      claude: {supports_json: true, supports_image: true}
"""


def drill_record(world):
    world["dirs"]["/var/lib/glv-gameday"] = ["drill-20270101T000000Z-tt-llm-429-storm.json"]
    world["modes"]["/var/lib/glv-gameday/drill-20270101T000000Z-tt-llm-429-storm.json"] = "600"


# ------------------------------------------------------------------ verdicts

def test_healthy_host_with_drill_is_go(world):
    drill_record(world)
    rec, code, out, host = launch(world)
    assert rec["verdict"] == "GO", [c for c in rec["checks"] if c["status"] not in ("pass", "confirmed", "info")]
    assert code == 0
    assert "Nothing on this server was changed." in out


def test_missing_drill_is_a_risk_not_a_blocker(world):
    rec, code, out, _ = launch(world)
    assert rec["verdict"] == "GO WITH RISKS" and code == 1
    assert rec["risks"] == ["golive.drill"]


def test_unconfirmed_blockers_mean_no_go(world):
    drill_record(world)
    rec, code, out, _ = launch(world, confirm="")
    assert rec["verdict"] == "NO-GO" and code == 2
    blockers = set(rec["blockers"])
    assert {"keys.owner_cold", "keys.backup", "golive.oncall", "monitoring.test_alert"} <= blockers
    # advisory confirmations are risks, not blockers
    assert "staking.identity" not in blockers and "staking.identity" in rec["risks"]
    assert "needs your confirmation" in by_id(rec)["keys.backup"]["detail"]


def test_interactive_confirmations(world):
    drill_record(world)
    ids = [c["id"] for c in gd.CHECKS if c["kind"] == "confirm"]
    answers = ["y"] * len(ids)
    answers[ids.index("keys.backup")] = "n"
    answers[ids.index("staking.identity")] = "s"
    rec, code, out, _ = launch(world, "--interactive", confirm="", inp=io.StringIO("\n".join(answers) + "\n"))
    c = by_id(rec)
    assert c["keys.backup"]["status"] == "declined"
    assert c["staking.identity"]["status"] == "pending"
    assert c["golive.oncall"]["status"] == "confirmed"
    assert rec["verdict"] == "NO-GO" and rec["blockers"] == ["keys.backup"]


def test_confirm_file(world, tmp_path):
    f = tmp_path / "c.json"
    f.write_text(json.dumps({k: True for k in ALL_CONFIRMS.split(",")}))
    drill_record(world)
    rec, code, out, _ = launch(world, "--confirm-file", str(f), confirm="")
    assert rec["verdict"] == "GO"


def test_unknown_confirm_id_is_reported(world):
    rec, code, out, _ = launch(world, confirm=ALL_CONFIRMS + ",keys.typo")
    assert "unknown confirmation id(s) ignored: keys.typo" in out


# ------------------------------------------------------------------ the LLM incident

def test_openaikey_openrouterkey_incident_is_a_blocker(world):
    world["files"][LLM] = INCIDENT_LLM
    world["files"][INSTALL + "/node.env"] = "OPENROUTERKEY=sk-or-v1-PLANTEDSECRETVALUE0123456789abcdef\nANTHROPICKEY=\n"
    world["commands"]["journalctl -u genlayer-node --since -2h --no-pager -o cat"] = [
        0, "WARN could not detect key for backend dev\nWARN could not detect key for backend anthropic\n"
           "ERROR no valid backend detected\n"]
    rec, code, out, _ = launch(world)
    c = by_id(rec)
    assert c["llm.keys_match"]["status"] == "fail"
    assert "OPENROUTERKEY is set but no enabled backend reads it" in c["llm.keys_match"]["detail"]
    assert "F01/F02" in c["llm.keys_match"]["fix"]
    assert c["llm.journal"]["status"] == "fail"
    assert "1 x 'no valid backend detected'" in c["llm.journal"]["detail"]
    assert c["diversity.providers"]["status"] == "fail"
    assert rec["verdict"] == "NO-GO"
    assert_no_secrets(out)


def test_f02_openaikey_routed_to_openrouter_warns(world):
    world["files"][LLM] = INCIDENT_LLM
    world["files"][INSTALL + "/node.env"] = "OPENAIKEY=sk-PLANTEDSECRETVALUE99\nANTHROPICKEY=sk-ant-PLANTEDSECRET2x\n"
    rec, code, out, _ = launch(world)
    c = by_id(rec)
    assert c["llm.f02_route"]["status"] == "warn"
    assert "openrouter.ai" in c["llm.f02_route"]["detail"]
    assert c["llm.keys_match"]["status"] == "pass"
    assert_no_secrets(out)


def test_orphan_key_name_warns(world):
    world["files"][INSTALL + "/node.env"] += "GEMINIKEY=PLANTEDSECRET2gem\n"
    rec, code, out, _ = launch(world)
    d = by_id(rec)["llm.keys_match"]
    assert d["status"] == "warn" and "GEMINIKEY" in d["detail"]


def test_literal_key_in_llm_config_fails_without_showing_it(world):
    world["files"][LLM] = world["files"][LLM].replace("${ENV[ANTHROPICKEY]}", "sk-ant-PLANTEDSECRET2literal")
    rec, code, out, host = launch(world)
    c = by_id(rec)["llm.no_literal_keys"]
    assert c["status"] == "fail" and "anthropic" in c["detail"]
    assert_no_secrets(out)
    assert_no_secrets("".join(host.written.values()))


def test_single_provider_fails_diversity(world):
    world["files"][LLM] = world["files"][LLM].replace("enabled: true\n    provider: anthropic",
                                                      "enabled: false\n    provider: anthropic")
    rec, code, out, _ = launch(world)
    assert by_id(rec)["diversity.providers"]["status"] == "fail"
    assert rec["verdict"] == "NO-GO"


def test_two_backends_one_gateway_warns(world):
    world["files"][LLM] = world["files"][LLM].replace("https://api.anthropic.com", "https://openrouter.ai/api")
    rec, code, out, _ = launch(world)
    c = by_id(rec)
    assert c["diversity.providers"]["status"] == "warn"
    assert c["diversity.per_request"]["status"] == "warn"


def test_web_allow_list_warns(world):
    world["files"][INSTALL + "/current/opt/genvm/current/config/genvm-module-web.yaml"] = \
        "always_allow_hosts: [intranet.local]\n"
    rec, code, out, _ = launch(world)
    assert by_id(rec)["llm.web_policy"]["status"] == "warn"


# ------------------------------------------------------------------ hosts and keys

def test_owner_key_on_host_is_a_blocker(world):
    world["dirs"]["/root/.genlayer/keystores"] = ["operator.json", "owner.json"]
    world["dirs"]["/root"].append("owner-password.txt")
    rec, code, out, host = launch(world)
    c = by_id(rec)["keys.owner_off_host"]
    assert c["status"] == "fail"
    assert "owner keystore" in c["detail"] and "owner password file" in c["detail"]
    assert rec["verdict"] == "NO-GO"
    assert not any("keystores/" in p or "owner-password" in p for p in host.reads)


def test_loose_keystore_permissions_fail(world):
    world["modes"][INSTALL + "/current/data/node/keystore/operator.json"] = "644"
    rec, code, out, _ = launch(world)
    assert by_id(rec)["keys.operator_present"]["status"] == "fail"


def test_password_ssh_fails_and_root_login_warns(world):
    world["commands"]["sshd -T"] = [0, "passwordauthentication yes\npermitrootlogin yes\n"]
    rec, *_ = launch(world)
    assert by_id(rec)["host.ssh"]["status"] == "fail"
    world["commands"]["sshd -T"] = [0, "passwordauthentication no\npermitrootlogin yes\n"]
    rec, *_ = launch(world)
    assert by_id(rec)["host.ssh"]["status"] == "warn"


def test_inactive_firewall_fails(world):
    world["commands"]["ufw status verbose"] = [0, "Status: inactive\n"]
    rec, *_ = launch(world)
    assert by_id(rec)["host.firewall"]["status"] == "fail"


def test_key_in_rpc_url_fails_and_is_not_printed(world):
    world["files"][CFG] = world["files"][CFG].replace(
        "https://rpc.example-chain.invalid", "https://rpc.example-chain.invalid/PLANTEDRPCKEY1234567890abcdef1234")
    rec, code, out, host = launch(world)
    assert by_id(rec)["keys.rpc_url_clean"]["status"] == "fail"
    assert_no_secrets(out)
    assert_no_secrets("".join(host.written.values()))


# ------------------------------------------------------------------ node

def test_pin_mismatch_fails(world):
    rec, code, out, _ = launch(world, "--pin", "v0.6.2")
    c = by_id(rec)["node.pin"]
    assert c["status"] == "fail" and "running v0.6.1, pinned v0.6.2" in c["detail"]


def test_no_pin_warns(world):
    import copy
    host = gd.SimHost(copy.deepcopy(world), clock=Clock())
    args = gd.parse_args(["launch", "--gate", "node", "--confirm", ALL_CONFIRMS])
    args.no_record = True
    rec, _ = gd.run_launch(host, args, out=io.StringIO())
    assert by_id(rec)["node.pin"]["status"] == "warn"


def test_tampered_tarball_fails_checksum(world):
    world["files"][INSTALL + "/genlayer-node-linux-amd64-v0.6.1.tar.gz"] = "something else\n"
    rec, *_ = launch(world)
    c = by_id(rec)["node.checksum"]
    assert c["status"] == "fail" and "does NOT match" in c["detail"]


def test_missing_sums_warns(world):
    del world["files"][INSTALL + "/genlayer-node_v0.6.1_SHA256SUMS"]
    rec, *_ = launch(world)
    assert by_id(rec)["node.checksum"]["status"] == "warn"


def test_full_node_mode_fails(world):
    world["files"][CFG] = world["files"][CFG].replace("mode: validator", "mode: full")
    rec, *_ = launch(world)
    assert by_id(rec)["node.mode"]["status"] == "fail"


def test_webdriver_without_cap_warns(world):
    world["commands"]["docker inspect -f {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}} "
                      "genlayer-node-webdriver"] = [0, "0 no\n"]
    rec, *_ = launch(world)
    c = by_id(rec)["node.webdriver"]
    assert c["status"] == "warn" and "no memory cap" in c["detail"]


def test_doctor_failures_flow_through_with_their_fix(world):
    for c in world["doctor"]["checks"]:
        if c["id"] == "mon.metrics_path":
            c.update(status="fail", detail="ufw blocks the Alloy container from port 9153",
                     fix="sudo ufw allow from 172.16.0.0/12 to any port 9153 proto tcp")
        if c["id"] == "node.sync":
            c.update(status="warn", detail="40 blocks behind")
    rec, *_ = launch(world)
    c = by_id(rec)
    assert c["monitoring.metrics_path"]["status"] == "fail"
    assert "172.16.0.0/12" in c["monitoring.metrics_path"]["fix"]
    assert c["node.sync"]["status"] == "warn"


def test_without_doctor_checks_skip_cleanly(world):
    world["doctor"] = None
    rec, code, out, _ = launch(world)
    c = by_id(rec)
    assert c["host.baseline"]["status"] == "skip"
    assert "glv-doctor did not run" in c["host.baseline"]["detail"]
    assert rec["verdict"] == "GO WITH RISKS"


# ------------------------------------------------------------------ staking

def _vi(world, **kw):
    key = "genlayer staking validator-info %s --json --network testnet-clarke" % VW
    info = json.loads(world["commands"][key][1])
    info.update(kw)
    world["commands"][key] = [0, json.dumps(info)]


def test_banned_validator_fails(world):
    _vi(world, banned="Banned until epoch 7")
    rec, *_ = launch(world)
    assert by_id(rec)["staking.standing"]["status"] == "fail"


def test_operator_mismatch_fails(world):
    _vi(world, operator="0x" + "99" * 20)
    rec, *_ = launch(world)
    c = by_id(rec)["staking.registered"]
    assert c["status"] == "fail" and "0x9999...9999" in c["detail"]


def test_stake_below_minimum(world):
    _vi(world, vStake="20,000 GEN")
    rec, *_ = launch(world)
    assert by_id(rec)["staking.stake"]["status"] == "fail"
    world["commands"]["genlayer staking epoch-info --network testnet-clarke"][1] = \
        "Current Epoch: 0 (started 1h 0m ago)\nValidator Min Stake: 42,000 GEN\n"
    rec, *_ = launch(world)
    c = by_id(rec)["staking.stake"]
    assert c["status"] == "warn" and "epoch 0" in c["detail"]


def test_minimum_not_shown_asks_for_it(world):
    world["commands"]["genlayer staking epoch-info --network testnet-clarke"][1] = "Current Epoch: 3\n"
    rec, *_ = launch(world)
    assert by_id(rec)["staking.stake"]["status"] == "warn"
    rec, *_ = launch(world, "--min-stake", "42000")
    assert by_id(rec)["staking.stake"]["status"] == "pass"


def test_offline_skips_chain_reads(world):
    rec, code, out, host = launch(world, "--offline")
    c = by_id(rec)
    assert c["staking.registered"]["status"] == "skip"
    assert not any(a[:2] == ["genlayer", "staking"] for a in host.log)
    assert any("--offline" in a for a in host.log if len(a) > 1 and a[1] == gd.DOCTOR)


# ------------------------------------------------------------------ records and secrets

def test_record_written_with_timestamps(world):
    rec, code, out, host = launch(world)
    paths = sorted(host.written)
    assert any(p.endswith("-launch.json") for p in paths) and any(p.endswith("-launch.md") for p in paths)
    saved = json.loads([v for k, v in host.written.items() if k.endswith(".json")][0])
    assert saved["_note"].startswith("SIMULATED")
    for c in saved["checks"]:
        assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", c["started_at"])
        assert c["finished_at"] >= c["started_at"]
    md = [v for k, v in host.written.items() if k.endswith(".md")][0]
    assert "# Launch runbook record: GO WITH RISKS" in md


def test_no_secret_ever_read_printed_or_recorded(world):
    rec, code, out, host = launch(world)
    assert_no_secrets(out)
    assert_no_secrets("".join(host.written.values()))
    assert INSTALL + "/node.env" not in host.reads
    assert not any(gd.is_secret_path(p) for p in host.reads)
    assert "refused" not in out.lower()
    # only the two names-only greps touched the env file
    env_cmds = [a for a in host.log if INSTALL + "/node.env" in a]
    assert all(a[:3] == ["grep", "-o", "-E"] and a[3] in (gd.ENV_NAMES_ALL, gd.ENV_NAMES_EMPTY) for a in env_cmds)


def test_full_addresses_never_in_output(world):
    rec, code, out, host = launch(world)
    for full in ("0x" + "ab" * 20, "0x" + "cd" * 20):
        assert full not in out
        assert full not in "".join(host.written.values())


def test_gate_filter(world):
    rec, *_ = launch(world, "--gate", "keys")
    assert {c["gate"] for c in rec["checks"]} == {"keys"}


# ------------------------------------------------------------------ the read-only gate

@pytest.mark.parametrize("argv", [
    ["cat", "/opt/genlayer/node.env"],
    ["rm", "-rf", "/opt/genlayer"],
    ["bash", "-c", "id"],
    ["systemctl", "restart", "genlayer-node"],
    ["systemctl", "stop", "genlayer-node"],
    ["docker", "rm", "-f", "genlayer-node-webdriver"],
    ["docker", "restart", "genlayer-node-webdriver"],
    ["ufw", "disable"],
    ["grep", "-r", "KEY", "/opt/genlayer/node.env"],
    ["grep", "-o", "-E", ".*", "/opt/genlayer/node.env"],
    ["python3", "/tmp/evil.py"],
    ["python3", "-c", "print(1)"],
    ["genlayer", "staking", "validator-exit", "0x1"],
    ["genlayer", "account", "export"],
    ["sha256sum", "/root/.genlayer/keystores/owner.json"],
    ["journalctl", "--rotate"],
    ["sshd"],
    [],
])
def test_check_argv_refuses(argv):
    with pytest.raises(gd.Refused):
        gd.LiveHost().check_argv(argv)


@pytest.mark.parametrize("argv", [
    ["systemctl", "is-active", "genlayer-node"],
    ["sshd", "-T"],
    ["ufw", "status", "verbose"],
    ["grep", "-o", "-E", gd.ENV_NAMES_ALL, "/opt/genlayer/node.env"],
    ["python3", gd.DOCTOR, "--json"],
    ["genlayer", "staking", "epoch-info", "--network", "testnet-clarke"],
])
def test_check_argv_allows_read_only(argv):
    assert gd.LiveHost().check_argv(argv) == argv


@pytest.mark.parametrize("path", ["/opt/genlayer/node.env", "/root/.genlayer/keystores/owner.json",
                                  "/root/owner-password.txt", "/root/.ntfy_topic", "/root/.ssh/id_ed25519",
                                  "/opt/genlayer/current/data/node/keystore/operator.json",
                                  "/etc/clarke-failover.env"])
def test_read_text_refuses_secret_paths(path):
    with pytest.raises(gd.Refused):
        gd.LiveHost().read_text(path)


def test_http_only_to_localhost():
    with pytest.raises(gd.Refused):
        gd.LiveHost().http_get("http://example.com/")
    with pytest.raises(gd.Refused):
        gd.LiveHost().http_get("https://127.0.0.1.example.com/")


def test_redact():
    s = gd.redact("op 0x" + "ab" * 20 + " at 203.0.113.9 key sk-or-v1-abcdef12345678 tok "
                  "AbCdEf0123456789AbCdEf0123456789xyz local 127.0.0.1")
    assert "0xabab...abab" in s and "203.0.113.9" not in s and "[IP]" in s
    assert "sk-or-v1" not in s and "AbCdEf0123456789" not in s and "127.0.0.1" in s


# ------------------------------------------------------------------ registry hygiene

def test_every_check_has_refs_that_resolve():
    for c in gd.CHECKS:
        assert c["refs"], c["id"]
        for r in c["refs"]:
            if r.startswith("http"):
                assert r.startswith("https://docs.genlayer.com/"), r
                continue
            p = os.path.normpath(os.path.join(gd.HERE, r.split("#")[0]))
            assert os.path.exists(p), (c["id"], r)


def test_ids_unique_and_gates_known():
    ids = [c["id"] for c in gd.CHECKS]
    assert len(ids) == len(set(ids))
    gates = {g for g, _ in gd.GATES}
    assert all(c["gate"] in gates and c["id"].split(".")[0] == c["gate"] for c in gd.CHECKS)
    assert all(any(c["gate"] == g for c in gd.CHECKS) for g in gates)


def test_gates_command_lists_everything():
    out = io.StringIO()
    gd.main(["gates"], out=out)
    text = out.getvalue()
    assert all(c["id"] in text for c in gd.CHECKS)
