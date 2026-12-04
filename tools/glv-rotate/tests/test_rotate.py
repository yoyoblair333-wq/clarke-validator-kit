"""glv-rotate against a fake host: happy paths, every preflight refusal, every
failure point with its rollback, and the secret-handling rules."""
import builtins
import io
import os
import shutil
import subprocess

import pytest

import glv_rotate as r
from fakehost import (ALL_SECRETS, CREATED_OP, NEW_OP, OLD_OP, OWNER, VALIDATOR, mode)

INTERACTIVE_OK = "yes\nSEND\nyes\nyes\nyes\nSEND\nyes\n"   # backup .. start


def run(host, monkeypatch, capsys, *argv, answers="", passwords=True):
    monkeypatch.setattr("sys.stdin", io.StringIO(answers))
    code = r.main(host.argv(*argv, passwords=passwords))
    out = capsys.readouterr().out
    return code, out


def no_secrets(host, out):
    for s in ALL_SECRETS:
        assert s not in out, "secret leaked to the screen"
        assert s not in host.everything_written(), "secret leaked to the log or state file"


# --- plan -------------------------------------------------------------------
def test_plan_is_a_dry_run_with_exact_commands(host, monkeypatch, capsys):
    before = open(host.config).read()
    code, out = run(host, monkeypatch, capsys, "plan")
    assert code == 0
    assert host.world.verbs() == []                       # nothing state-changing ran
    assert open(host.config).read() == before
    assert ("genlayer staking initiate-operator-transfer %s %s --operator-account operator-new "
            "--operator-password \"$(cat %s)\" --account owner --password \"$(cat %s)\""
            % (VALIDATOR, NEW_OP, host.new_pw, host.owner_pw)) in out
    assert "genlayer staking complete-operator-transfer %s --account owner" % VALIDATOR in out
    assert "systemctl stop genlayer-node" in out and "systemctl start genlayer-node" in out
    assert "genlayernode account import --password \"$(cat %s)\"" % host.node_pw in out
    assert "POINT OF NO RETURN" in out
    assert out.count("If it fails:") == 8
    assert "Seated in an active round" in out              # stated honestly as not detectable
    no_secrets(host, out)


def test_plan_without_password_files_does_not_prompt(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "plan", passwords=False)
    assert code == 0
    assert "<typed at the hidden prompt>" in out


# --- happy paths --------------------------------------------------------------
def test_happy_path_with_yes(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0, out
    w = host.world.get()
    assert w["chain"]["operator"] == NEW_OP
    assert host.config_operator() == NEW_OP
    assert w["service"] == "active" and w["running_operator"] == NEW_OP
    assert host.world.verbs() == ["initiate", "stop", "import", "complete", "start"]
    assert any(NEW_OP[2:].lower() in f for f in host.keystore_files())
    assert any(OLD_OP[2:].lower() in f for f in host.keystore_files())   # old key kept
    st = host.state_json()
    backup = st["backup_dir"]
    assert os.path.isfile(os.path.join(backup, "config.yaml"))
    assert os.path.isdir(os.path.join(backup, "node-keystore"))
    assert os.path.isdir(os.path.join(backup, "cli-keystores"))
    assert mode(backup) == 0o700 and mode(os.path.join(backup, "config.yaml")) == 0o600
    assert mode(os.path.join(host.state, "state.json")) == 0o600
    assert "[PASS] New operator is signing: 2 transaction(s)" in out
    assert "[PASS] Old operator is silent" in out
    assert "Rotation complete" in out
    no_secrets(host, out)


def test_happy_path_interactive(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", answers=INTERACTIVE_OK)
    assert code == 0, out
    assert host.world.get()["chain"]["operator"] == NEW_OP
    # each step is printed before its confirmation question
    assert out.index("$ systemctl stop genlayer-node") < out.index("Node stopped")
    assert out.index("complete-operator-transfer") < out.index("validator-info shows operator")


def test_manual_mode_operator_runs_the_chain_calls(host, monkeypatch, capsys):
    """MANUAL prints a paste-ready line; we run that exact line through bash."""
    printed = []
    real = r.Cmd.for_operator

    def capture(self):
        line = real(self)
        printed.append(line)
        return line
    monkeypatch.setattr(r.Cmd, "for_operator", capture)
    answers = iter(["yes", "MANUAL", "", "yes", "yes", "yes", "MANUAL", "", "yes"])

    def fake_ask(prompt):
        a = next(answers)
        if prompt.strip().startswith("Press Enter"):
            subprocess.run(["bash", "-c", printed[-1]], check=True, stdout=subprocess.DEVNULL)
        return a
    monkeypatch.setattr(r, "ask", fake_ask)
    code = r.main(host.argv("run"))
    out = capsys.readouterr().out
    assert code == 0, out
    assert host.world.get()["chain"]["operator"] == NEW_OP
    assert len(printed) == 2 and all('"$(cat ' in p for p in printed)
    no_secrets(host, out)


def test_create_and_fund_new_operator(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", "--yes", "--create-operator",
                    "--new-operator-account", "op2", "--fund", "5gen")
    assert code == 0, out
    w = host.world.get()
    assert w["accounts"]["op2"] == CREATED_OP
    assert w["chain"]["operator"] == CREATED_OP
    assert w["balances"][CREATED_OP.lower()] == 5.0
    assert host.world.verbs()[:3] == ["create", "send", "initiate"]
    assert host.config_operator() == CREATED_OP


def test_identity_update_merges_current_fields(host, monkeypatch, capsys):
    host.world.update(chain={"identity": {"moniker": "ForeignRiches Capital | I",
                                          "website": "https://example.org"}})
    code, out = run(host, monkeypatch, capsys, "run", "--yes", "--github", "yoyo")
    assert code == 0, out
    ident = host.world.get()["chain"]["identity"]
    assert ident == {"moniker": "ForeignRiches Capital | I", "website": "https://example.org",
                     "github": "yoyo"}
    assert host.state_json()["identity_before"]["website"] == "https://example.org"
    assert "extraCid is cleared" in out


# --- preflight refusals --------------------------------------------------------
PREFLIGHT_CASES = {
    "node down": dict(service="inactive", procs=0),
    "health failing": dict(health=500),
    "two node processes": dict(procs=2),
    "docker node running": dict(docker_ps="abc123"),
    "chain operator differs": dict(chain={"operator": "0x" + "3" * 40}),
    "validator banned": dict(chain={"banned": "7"}),
    "owner has no gas": dict(balances={OWNER.lower(): 0.2}),
    "near epoch boundary": dict(next_epoch_min=10),
    "new key used elsewhere": dict(other_operators=[NEW_OP]),
    "owner account mismatch": dict(accounts={"owner": "0x" + "4" * 40, "operator": OLD_OP,
                                             "operator-new": NEW_OP}),
    "cli down": dict(fail={"validator_info": True}),
    "cli too old": dict(cli_version="0.39.0"),
}


@pytest.mark.parametrize("case", sorted(PREFLIGHT_CASES))
def test_preflight_refuses_and_changes_nothing(host, monkeypatch, capsys, case):
    host.world.update(**PREFLIGHT_CASES[case])
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_PREFLIGHT, out
    assert host.world.verbs() == []
    assert host.config_operator() == OLD_OP
    assert "Nothing was changed" in out


def test_preflight_env_override_is_counted_not_read(host, monkeypatch, capsys):
    with open(host.env, "a") as fh:
        fh.write("GENLAYERNODE_NODE_OPERATORADDRESS=%s\n" % OLD_OP)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_PREFLIGHT
    assert "node.env does not override the operator" in out and "remove that line" in out
    no_secrets(host, out)


def test_preflight_new_key_equal_to_old(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", "--yes", "--new-operator-account", "operator")
    assert code == r.EXIT_PREFLIGHT and "it is the current operator" in out


def test_preflight_missing_new_account(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", "--yes", "--new-operator-account", "nope")
    assert code == r.EXIT_PREFLIGHT and "pass --create-operator" in out


def test_ignore_epoch_overrides_boundary_check(host, monkeypatch, capsys):
    host.world.update(next_epoch_min=10)
    code, out = run(host, monkeypatch, capsys, "run", "--yes", "--ignore-epoch")
    assert code == 0, out


def test_loose_password_file_is_refused(host, monkeypatch, capsys):
    os.chmod(host.owner_pw, 0o644)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_PREFLIGHT and "chmod 600" in out
    assert host.world.verbs() == []


def test_no_terminal_and_no_file_means_no_prompt(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", "--yes", passwords=False)
    assert code == r.EXIT_PREFLIGHT and "no terminal for a hidden prompt" in out
    assert host.world.verbs() == []


# --- stopping and failures, each with its rollback ------------------------------
def test_operator_says_no_at_first_step(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", answers="no\n")
    assert code == r.EXIT_ABORT
    assert host.world.verbs() == []


def test_operator_stops_before_initiate(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", answers="yes\nstop\n")
    assert code == r.EXIT_ABORT
    assert host.world.verbs() == []
    assert "\nRollback" not in out  # nothing to undo, so no rollback runs


def test_initiate_reverts(host, monkeypatch, capsys):
    host.world.update(fail={"initiate": True})
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    assert "OperatorAlreadyUsed" in out
    assert host.world.verbs() == ["initiate"]               # node never touched
    assert host.world.get()["service"] == "active"


def test_stop_fails_node_keeps_running(host, monkeypatch, capsys):
    host.world.update(fail={"stop": True})
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    w = host.world.get()
    assert w["service"] == "active" and w["chain"]["operator"] == OLD_OP
    assert "still PENDING" in out and "cancelOperatorTransfer()" in out


def test_import_fails_rolls_back_to_old_operator(host, monkeypatch, capsys):
    host.world.update(node_password="something-else")
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    w = host.world.get()
    assert w["service"] == "active" and w["running_operator"] == OLD_OP
    assert host.config_operator() == OLD_OP
    assert w["chain"]["operator"] == OLD_OP and w["chain"]["pending"] == NEW_OP
    assert host.world.verbs() == ["initiate", "stop", "import", "start"]
    no_secrets(host, out)


def test_complete_fails_rolls_back_config_key_and_node(host, monkeypatch, capsys):
    host.world.update(fail={"complete": True})
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    w = host.world.get()
    assert "OperatorTransferDelayNotElapsed" in out
    assert host.config_operator() == OLD_OP
    assert not any(NEW_OP[2:].lower() in f for f in host.keystore_files())
    moved = os.path.join(host.state_json()["backup_dir"], "removed-from-node-keystore")
    assert any(NEW_OP[2:].lower() in f for f in os.listdir(moved))
    assert w["service"] == "active" and w["running_operator"] == OLD_OP
    assert host.world.verbs() == ["initiate", "stop", "import", "complete", "start"]


def test_resume_after_complete_failed(host, monkeypatch, capsys):
    host.world.update(fail={"complete": True})
    run(host, monkeypatch, capsys, "run", "--yes")
    host.world.update(fail={"complete": False}, calls=[])
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0, out
    assert host.world.verbs() == ["stop", "import", "complete", "start"]   # initiate not repeated
    assert host.world.get()["chain"]["operator"] == NEW_OP


def test_operator_declines_complete_then_rollback_confirmed(host, monkeypatch, capsys):
    answers = "yes\nSEND\nyes\nyes\nyes\nno\nyes\n"   # no at complete, yes to rollback
    code, out = run(host, monkeypatch, capsys, "run", answers=answers)
    assert code == r.EXIT_ABORT
    w = host.world.get()
    assert host.config_operator() == OLD_OP
    assert w["service"] == "active" and w["chain"]["operator"] == OLD_OP


def test_rollback_declined_leaves_instructions(host, monkeypatch, capsys):
    answers = "yes\nSEND\nyes\nyes\nyes\nno\nno\n"
    code, out = run(host, monkeypatch, capsys, "run", answers=answers)
    assert code == r.EXIT_ABORT
    assert "Do the steps above by hand" in out
    assert "restore config.yaml" in out and "systemctl start genlayer-node" in out
    # and the standalone rollback command finishes the job later
    code, out = run(host, monkeypatch, capsys, "rollback", answers="yes\n")
    assert code == 0
    assert host.config_operator() == OLD_OP and host.world.get()["service"] == "active"


def test_start_fails_after_complete_rolls_forward(host, monkeypatch, capsys):
    host.world.update(fail={"start": True})
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    assert host.world.get()["chain"]["operator"] == NEW_OP
    assert host.config_operator() == NEW_OP                 # not reverted: chain moved on
    assert "Roll forward" in out
    code, out = run(host, monkeypatch, capsys, "rollback", answers="yes\n")
    assert code == r.EXIT_FAIL and "COMPLETE" in out


def test_rerun_after_start_failure_finishes_the_job(host, monkeypatch, capsys):
    host.world.update(fail={"start": True})
    run(host, monkeypatch, capsys, "run", "--yes")
    host.world.update(fail={"start": False}, calls=[])
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0, out
    assert "already complete; resuming" in out
    assert host.world.verbs() == ["start"]


def test_second_rotation_after_a_finished_one(host, monkeypatch, capsys):
    run(host, monkeypatch, capsys, "run", "--yes")
    host.world.update(calls=[])
    code, out = run(host, monkeypatch, capsys, "run", "--yes", "--create-operator",
                    "--new-operator-account", "op3")
    assert code == 0, out
    assert "archived" in out
    assert host.world.get()["chain"]["operator"] == CREATED_OP
    assert host.world.verbs() == ["create", "initiate", "stop", "import", "complete", "start"]
    assert host.state_json()["old_operator"] == NEW_OP


def test_crash_loop_after_start_fails_verification(host, monkeypatch, capsys):
    host.world.update(crash_loop=True)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    assert "[FAIL] Node not restarting: NRestarts went from 0 to 3" in out


def test_fatal_log_line_fails_verification(host, monkeypatch, capsys):
    host.world.update(journal=["INFO ok", "FATAL could not load operator key"])
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL and "No fatal errors in the log" in out


def test_old_key_still_signing_somewhere_else(host, monkeypatch, capsys):
    host.world.update(rogue_old=OLD_OP)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == r.EXIT_FAIL
    assert "[FAIL] Old operator is silent" in out and "another machine" in out


def test_no_new_transactions_is_inconclusive_not_failure(host, monkeypatch, capsys):
    host.world.update(signs=False)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0
    assert "[WARN] New operator is signing: no transaction" in out


def test_rpc_unreachable_degrades_to_warnings(host, monkeypatch, capsys):
    host.world.update(rpc_down=True)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0, out
    assert "relying on the CLI exit code" in out
    assert "[WARN] New operator is signing: could not read the nonce" in out


def test_wrong_pending_operator_stops_before_downtime(host, monkeypatch, capsys):
    """If the wallet shows a different pending operator, the node is never stopped."""
    original = r.Ctx.pending_operator
    monkeypatch.setattr(r.Ctx, "pending_operator", lambda self: "0x" + "5" * 40)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    monkeypatch.setattr(r.Ctx, "pending_operator", original)
    assert code == r.EXIT_FAIL
    assert "stop" not in host.world.verbs()


# --- verify, status, rollback commands -------------------------------------------
def test_verify_and_status_after_success(host, monkeypatch, capsys):
    run(host, monkeypatch, capsys, "run", "--yes")
    code, out = run(host, monkeypatch, capsys, "verify")
    assert code == 0 and "[PASS] Chain operator is the new key" in out
    code, out = run(host, monkeypatch, capsys, "status")
    assert code == 0 and NEW_OP in out and "finished" in out
    no_secrets(host, out)


def test_verify_without_rotation(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "verify")
    assert code == r.EXIT_PREFLIGHT


def test_rollback_with_nothing_to_do(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "rollback")
    assert code == 0 and "No rotation in progress" in out


# --- secrets --------------------------------------------------------------------
def test_node_env_is_never_opened(host, monkeypatch, capsys):
    real_open, real_os_open = builtins.open, os.open
    env = os.path.realpath(host.env)

    def guard(path, *a, **k):
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.realpath(path) == env:
            raise AssertionError("glv-rotate opened node.env")
        return real_open(path, *a, **k)

    def guard_os(path, *a, **k):
        if os.path.realpath(path) == env:
            raise AssertionError("glv-rotate opened node.env")
        return real_os_open(path, *a, **k)
    monkeypatch.setattr(builtins, "open", guard)
    monkeypatch.setattr(os, "open", guard_os)
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0, out
    grep = [c for c in host.world.calls() if c[0] == "grep"]
    assert grep == []  # grep is a real program, not a fake: it never shows in the world log


def test_secrets_reach_the_cli_but_never_the_screen(host, monkeypatch, capsys):
    code, out = run(host, monkeypatch, capsys, "run", "--yes")
    assert code == 0
    initiate = next(c for c in host.world.calls("genlayer") if "initiate-operator-transfer" in c)
    assert initiate[initiate.index("--password") + 1] == open(host.owner_pw).read().strip()
    no_secrets(host, out)
    log = open(os.path.join(host.state, "rotate.log")).read()
    assert '--password "$(cat %s)"' % host.owner_pw in log
    assert mode(os.path.join(host.state, "rotate.log")) == 0o600


def test_scrub_hides_a_secret_echoed_by_a_program():
    s = r.Secret("echo-me-1234", "/root/x")
    assert r.scrub("error: bad password echo-me-1234") == "error: bad password ******"
    assert str(s) == "******" and "echo-me" not in repr(s)


def test_printed_commands_pass_shellcheck(host, monkeypatch, capsys, tmp_path):
    """Every line glv-rotate prints for a human to read or paste is valid shell."""
    if not shutil.which("shellcheck"):
        pytest.skip("shellcheck not installed")
    run(host, monkeypatch, capsys, "plan")
    ctx = r.Ctx(r.build_parser().parse_args(host.argv("plan")))
    lines = []
    for s in r.build_plan(ctx, with_secrets=False):
        for c in s.cmds:
            lines += [c.shown(), c.for_operator()]
    script = tmp_path / "printed.sh"
    script.write_text("#!/bin/bash\n" + "\n".join(l.replace("<typed at the hidden prompt>", "x")
                                                  for l in lines) + "\n")
    res = subprocess.run(["shellcheck", "-s", "bash", str(script)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout


# --- units ----------------------------------------------------------------------
def test_runner_refuses_unlisted_programs(tmp_path):
    run_ = r.Runner({"genlayer"}, None)
    with pytest.raises(r.Abort):
        run_.run(r.Cmd(["rm", "-rf", "/"]))


def test_for_operator_drops_prompted_passwords():
    c = r.Cmd(["genlayer", "staking", "complete-operator-transfer", VALIDATOR,
               "--account", "owner", "--password", r.Secret("p", "prompt")])
    assert c.for_operator() == "genlayer staking complete-operator-transfer %s --account owner" % VALIDATOR
    assert "<typed at the hidden prompt>" in c.shown()


def test_replace_operator_needs_exactly_one_line():
    one = "node:\n  operatorAddress: '%s'\n" % OLD_OP
    assert NEW_OP in r.replace_operator(one, NEW_OP)
    assert r.replace_operator("  operatorAddress: %s\n" % OLD_OP, NEW_OP) == "  operatorAddress: '%s'\n" % NEW_OP
    with pytest.raises(r.Abort):
        r.replace_operator(one + one, NEW_OP)
    with pytest.raises(r.Abort):
        r.replace_operator("node:\n  mode: validator\n", NEW_OP)


@pytest.mark.parametrize("text,minutes", [
    ("  Next Epoch:    in 2h 5m", 125), ("  Next Epoch:    in 1d 0h 30m", 1470),
    ("  Next Epoch:    Next epoch started", None), ("  Next Epoch:    N/A", None)])
def test_parse_next_epoch(text, minutes):
    assert r.parse_next_epoch_minutes(text) == minutes


def test_parsers_match_cli_shapes():
    assert r.parse_accounts("\n* owner            %s (active)\noperator         %s\n" % (OWNER, OLD_OP)) \
        == {"owner": OWNER, "operator": OLD_OP}
    assert r.parse_balance("Result:\n{\n  name: 'owner',\n  balance: '42109.99 GEN',\n}") == 42109.99
    assert r.parse_json_blob("- Fetching...\n{\"operator\": \"x\"}\n") == {"operator": "x"}
    assert r.parse_tx_hash("transactionHash: '0x%s'" % ("ab" * 32)) == "0x" + "ab" * 32
