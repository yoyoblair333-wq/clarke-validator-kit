"""glv-fleet: parsing and fleet-level problem detection on synthetic snapshots."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import glv_fleet as gf  # noqa: E402

NOW = 1_800_000_000


def snap(host, op="0x" + "a1" * 20, val=None, active="active", **kw):
    s = {"host": host, "taken_ts": NOW - 60, "node_active": active, "node_enabled": "enabled",
         "release": "v0.6.1", "operatorAddress": op, "validatorWalletAddress": val or ("0x" + host[-1] * 40),
         "last_log_age_s": 5, "webdriver": "running healthy", "alloy": "running healthy",
         "disk_used_pct": 30, "ntp_synced": True, "journal_err_1h": 0,
         "validator_info": {"self_stake_gen": 42050.0, "banned": False}, "validator_info_rc": 0}
    s.update(kw)
    return s


def probs(snaps):
    return gf.problems(snaps, now=lambda: NOW)


def test_healthy_fleet_is_quiet():
    s = [snap("h1", op="0x" + "1" * 40), snap("h2", op="0x" + "2" * 40), snap("h3", op="0x" + "3" * 40)]
    assert probs(s) == []


def test_two_running_signers_is_critical():
    s = [snap("h1"), snap("h2")]  # same operator on both, both active
    p = probs(s)
    assert p[0][0] == "CRIT" and "TWO SIGNERS" in p[0][2]


def test_spare_with_same_operator_is_warn_only():
    s = [snap("h1"), snap("h2", active="inactive", node_enabled="masked")]
    p = [x for x in probs(s) if "configured on 2" in x[2]]
    assert p[0][0] == "WARN" and "keep the spare masked" in p[0][2]


def test_same_validator_different_operators():
    v = "0x" + "c" * 40
    s = [snap("h1", op="0x" + "1" * 40, val=v), snap("h2", op="0x" + "2" * 40, val=v, active="inactive")]
    assert any(x[0] == "CRIT" and "different operators" in x[2] for x in probs(s))


def test_release_drift_and_stale_and_stall():
    s = [snap("h1", op="0x" + "1" * 40), snap("h2", op="0x" + "2" * 40, release="v0.6.0", taken_ts=NOW - 7200, last_log_age_s=1200)]
    text = " | ".join(x[2] for x in probs(s))
    assert "release drift" in text and "min old" in text and "no node log line" in text


def test_below_min_stake_and_banned():
    s = [snap("h1", validator_info={"self_stake_gen": 50.0, "banned": True})]
    text = " | ".join(x[2] for x in probs(s))
    assert "below the 42,000" in text and "BANNED" in text


def test_running_but_not_enabled():
    s = [snap("h1", node_enabled="disabled")]
    assert any("will not start after a reboot" in x[2] for x in probs(s))


@pytest.mark.parametrize("text,stake,banned", [
    ("Self Stake: 42,050 GEN\nBanned: No\n", 42050.0, False),
    ("selfStake: 50 GEN\nbanned: false\n", 50.0, False),
    ("Self stake: 1,000.5 GEN\nBanned: until epoch 7\n", 1000.5, True),
    ('{"vStake": "42050", "banned": false}', None, None),
])
def test_parse_validator_info(text, stake, banned):
    i = gf.parse_validator_info(text)
    if stake is not None:
        assert i["self_stake_gen"] == stake
    if banned is not None:
        assert i["banned"] is banned


@pytest.mark.parametrize("argv", [["docker", "restart", "x"], ["systemctl", "restart", "genlayer-node"],
                                  ["genlayer", "staking", "validator-exit"], ["cat", "/opt/genlayer/node.env"], []])
def test_read_only_refuses(argv):
    assert not gf.allowed(argv)


def test_view_exit_codes(tmp_path, capsys):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(snap("h1", taken_ts=10**12)))
    b.write_text(json.dumps(snap("h2", taken_ts=10**12)))
    assert gf.main(["view", str(a), str(b)]) == 2
    assert "TWO SIGNERS" in capsys.readouterr().out


def test_snapshot_never_opens_secrets(monkeypatch):
    opened = []
    real = open

    def spy(path, *a, **k):
        opened.append(str(path))
        return real(path, *a, **k)
    monkeypatch.setattr("builtins.open", spy)
    gf.snapshot()
    assert not any(("node.env" in p or "keystore" in p or "password" in p) for p in opened)
