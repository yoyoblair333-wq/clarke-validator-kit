"""glv-migrate against a simulated pair of servers. No real ssh, systemctl or chain."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import glv_migrate as gm  # noqa: E402

OP = "0x" + "9d" * 20
VAL = "0x" + "0c" * 20


class Box:
    def __init__(self, name, active="active", enabled="enabled", release="v0.6.1", addrs=True, backup=True):
        self.name, self.active, self.enabled, self.release = name, active, enabled, release
        self.addrs = addrs
        self.backup = backup
        self.restarts = 0
        self.start_fails = False


class FakeHosts:
    def __init__(self, old=None, new=None, old_reachable=True):
        self.boxes = {"old": old or Box("old"), "new": new or Box("new", active="inactive", enabled="disabled", addrs=False)}
        self.old_reachable = old_reachable
        self.calls = []
        self.events = []  # ordered (host, verb) for systemctl changes

    def run(self, where, argv, check=False, timeout=120):
        if not gm.allowed(argv):
            raise gm.Refused(" ".join(argv))
        self.calls.append((where, tuple(argv)))
        b = self.boxes[where]
        if where == "old" and not self.old_reachable:
            return self._ret(255, "", "ssh: connect timed out", check, where, argv)
        prog, rest = os.path.basename(argv[0]), argv[1:]
        if prog == "hostname":
            return 0, b.name + "\n", ""
        if prog == "systemctl":
            verb = rest[0]
            if verb == "is-active":
                return (0 if b.active == "active" else 3), b.active + "\n", ""
            if verb == "is-enabled":
                return 0, b.enabled + "\n", ""
            if verb == "show":
                return 0, f"{b.restarts}\n", ""
            self.events.append((where, verb))
            if verb == "stop":
                b.active = "inactive"
            elif verb == "start":
                if b.enabled == "masked":
                    return self._ret(1, "", "Unit is masked.", check, where, argv)
                b.active = "failed" if b.start_fails else "active"
            elif verb == "disable":
                b.enabled = "disabled" if b.enabled != "masked" else "masked"
            elif verb == "enable":
                if b.enabled == "masked":
                    return self._ret(1, "", "masked", check, where, argv)
                b.enabled = "enabled"
            elif verb == "mask":
                b.enabled = "masked"
            elif verb == "unmask":
                b.enabled = "disabled"
            return 0, "", ""
        if prog == "readlink":
            return 0, f"/opt/genlayer/{b.release}\n", ""
        if prog == "grep":
            if not b.addrs:
                return 1, "", ""
            return 0, f"  validatorWalletAddress: '{VAL}'\n  operatorAddress: '{OP}'\n", ""
        if prog == "df":
            return 0, "Filesystem 1024-blocks Used Available Capacity Mounted\n/dev/sda1 300000000 10 200000000 1% /\n", ""
        if prog == "free":
            return 0, "              total\nMem:   16000000000 1 1\n", ""
        if prog == "nproc":
            return 0, "8\n", ""
        if prog == "timedatectl":
            return 0, "NTPSynchronized=yes\n", ""
        if prog == "test":
            return (0 if b.backup else 1), "", ""
        if prog in ("mkdir", "rm"):
            return 0, "", ""
        if prog == "age-keygen":
            with open(argv[2], "w") as f:
                f.write("# public key: age1testkey\nAGE-SECRET-KEY-1XXXX\n")
            return 0, "", ""
        if prog == "glv-backup":
            if rest[0] == "create":
                return 0, "wrote /var/tmp/glv-migrate/glv-backup-migrate-1.tar.gz.age (10 bytes, 9 files)\n", ""
            if rest[0] in ("verify", "restore"):
                return 0, "[PASS] ok\n", ""
        if prog == "glv-doppelganger":
            return 0, "Answer: START\n", ""
        return 0, "", ""

    def _ret(self, rc, out, err, check, where, argv):
        if check and rc:
            raise RuntimeError(f"{where}: {' '.join(argv)} failed")
        return rc, out, err

    def pull(self, r, l):
        self.calls.append(("pull", r, l))

    def push(self, l, r):
        self.calls.append(("push", l, r))


@pytest.fixture
def state(tmp_path):
    return str(tmp_path / "state.json")


def args(state, *extra):
    return ["--old", "root@old", "--state", state, "--settle", "0", "--nonce-gate", "--window", "30", *extra]


def still(seq):
    it = iter(seq)
    return lambda rpc, addr: next(it)


# ------------------------------------------------------------- allowlist
@pytest.mark.parametrize("argv", [
    ["rm", "-rf", "/"], ["rm", "-f", "/root/owner.json"], ["cat", "/opt/genlayer/node.env"],
    ["systemctl", "stop", "sshd"], ["systemctl", "start", "docker"], ["bash", "-c", "echo hi"],
    ["genlayer", "staking", "validator-exit"], ["curl", "http://x"], ["glv-backup", "prune", "/x"], [],
])
def test_allowlist_refuses(argv):
    assert not gm.allowed(argv)


@pytest.mark.parametrize("argv", [
    ["systemctl", "mask", "genlayer-node"], ["rm", "-f", "/dev/shm/glv-migrate-id.txt"],
    ["glv-backup", "create", "--out", "/var/tmp/glv-migrate"], ["hostname"],
])
def test_allowlist_permits(argv):
    assert gm.allowed(argv)


def test_scp_paths_limited():
    h = gm.Hosts("root@x")
    with pytest.raises(gm.Refused):
        h.pull("/root/.genlayer/keystores/owner.json", "/var/tmp/glv-migrate/x")


# ------------------------------------------------------------------ plan
def test_plan_ok(state, capsys):
    rc = gm.main(["plan", *args(state)], hosts=FakeHosts())
    out = capsys.readouterr().out
    assert rc == 0, out
    assert OP in out and "Nothing was changed" in out


def test_plan_changes_nothing(state):
    h = FakeHosts()
    gm.main(["plan", *args(state)], hosts=h)
    assert h.events == []


def test_plan_blocks_when_new_active(state, capsys):
    h = FakeHosts(new=Box("new", active="active"))
    assert gm.main(["plan", *args(state)], hosts=h) == 1
    assert "two copies must never run" in capsys.readouterr().out


def test_plan_blocks_release_mismatch(state, capsys):
    h = FakeHosts(new=Box("new", active="inactive", release="v0.5.0", addrs=False))
    assert gm.main(["plan", *args(state)], hosts=h) == 1


def test_plan_blocks_unreachable_old(state, capsys):
    assert gm.main(["plan", *args(state)], hosts=FakeHosts(old_reachable=False)) == 1


def test_plan_blocks_missing_glv_backup(state):
    h = FakeHosts(old=Box("old", backup=False))
    assert gm.main(["plan", *args(state)], hosts=h) == 1


# ------------------------------------------------------------------- run
def test_full_run_order(state, capsys):
    h = FakeHosts()
    rc = gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([5, 5, 5]), sleep=lambda s: None)
    assert rc == 0, capsys.readouterr().out
    # OLD must be masked before NEW is started, and NEW never starts while OLD active
    ev = h.events
    i_mask = ev.index(("old", "mask"))
    i_start = ev.index(("new", "start"))
    assert i_mask < i_start
    assert h.boxes["old"].enabled == "masked" and h.boxes["old"].active == "inactive"
    assert h.boxes["new"].active == "active"


def test_never_two_active(state):
    """At no point during a run are both nodes active."""
    h = FakeHosts()
    orig = h.run

    def watch(*a, **k):
        r = orig(*a, **k)
        assert not (h.boxes["old"].active == "active" and h.boxes["new"].active == "active")
        return r
    h.run = watch
    assert gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([1, 1, 1]), sleep=lambda s: None) == 0


def test_gate_refuses_when_nonce_moves(state, capsys):
    h = FakeHosts()
    rc = gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([5, 6]), sleep=lambda s: None)
    out = capsys.readouterr().out
    assert rc == 1 and "something else is signing" in out
    assert ("new", "start") not in h.events
    assert h.boxes["new"].active != "active"


def test_resume_after_stop(state, capsys, monkeypatch):
    h = FakeHosts()
    answers = iter(["YES", "YES", "no"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    assert gm.main(["run", *args(state)], hosts=h) == 1
    st = gm.load_state(state)
    assert st["done"] == ["backup", "restore"]
    assert ("old", "mask") not in h.events
    assert gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([2, 2, 2]), sleep=lambda s: None) == 0
    assert gm.load_state(state)["done"] == gm.STEPS


def test_freeze_failure_stops_run(state, capsys):
    h = FakeHosts()
    orig = h.run

    def no_mask(where, argv, **k):
        if where == "old" and argv[:2] == ["systemctl", "mask"]:
            return 1, "", "denied"
        return orig(where, argv, **k)
    h.run = no_mask
    rc = gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([1, 1, 1]), sleep=lambda s: None)
    assert rc == 1
    assert "OLD not frozen" in capsys.readouterr().out
    assert ("new", "start") not in h.events


def test_verify_detects_failed_start(state, capsys):
    h = FakeHosts(new=Box("new", active="inactive", enabled="disabled", addrs=False))
    h.boxes["new"].start_fails = True
    rc = gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([1, 1, 1]), sleep=lambda s: None)
    assert rc == 1 and "rollback" in capsys.readouterr().out


def test_run_refuses_when_preflight_fails(state):
    h = FakeHosts(new=Box("new", active="active"))
    assert gm.main(["run", *args(state, "--yes")], hosts=h) == 2
    assert h.events == []


# -------------------------------------------------------------- rollback
def test_rollback(state, capsys):
    h = FakeHosts()
    gm.main(["run", *args(state, "--yes")], hosts=h, nonce_fn=still([1, 1, 1]), sleep=lambda s: None)
    assert gm.main(["rollback", *args(state, "--yes")], hosts=h) == 0
    assert h.boxes["new"].active == "inactive" and h.boxes["old"].active == "active"
    ev = h.events
    assert ev.index(("new", "stop")) < ev.index(("old", "start"))


def test_rollback_refuses_unreachable_old(state, capsys):
    h = FakeHosts(old_reachable=False)
    assert gm.main(["rollback", *args(state, "--yes")], hosts=h) == 1
    assert h.events == []


def test_nonce_watch_fallback():
    ok, msg = gm.nonce_watch("x", OP, 45, interval=15, nonce_fn=still([3, 3, 3, 3]), sleep=lambda s: None)
    assert ok and "stayed at 3" in msg
    ok, msg = gm.nonce_watch("x", OP, 45, interval=15, nonce_fn=still([3, 3, 4]), sleep=lambda s: None)
    assert not ok and "3 -> 4" in msg
