"""Offline tests: a fake JSON-RPC chain on 127.0.0.1 with a virtual clock.

Control IDs (NC*, P*, W*) are the ones frozen in PREREG.md section 4.
"""
import contextlib
import io
import json
import os

import pytest

import glv_doppelganger as gd
from fakechain import Chain, FakeHost, Server, encode_addr_array, h32

VAL = "0x5a1d000000000000000000000000000000000a11"
OP = "0x0be4000000000000000000000000000000000b22"
NEAR = "0x5a1d000000000000000000000000000000000a12"   # differs from VAL in the last hex digit
OTHER = "0x07e1000000000000000000000000000000000001"
OTHER_OP = "0x0f01000000000000000000000000000000000001"
STRANGER = "0x5772000000000000000000000000000000000c33"
T = 1_760_000_000
SECRET = "keystore-SECRET-must-never-appear-5d1e"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def chain(seconds=4000, bt=2, start=1000):
    ch = Chain([T + i * bt for i in range(seconds // bt)])
    ch.clock.t = T + start
    return ch


def assign(ch, t, n):
    tid = h32("assign", n)
    ch.event(t, OTHER_OP, "TransactionReceiptProposed", tid, (), encode_addr_array([VAL, OTHER]))
    return tid


@pytest.fixture
def servers():
    made = []

    def make(ch):
        s = Server(ch)
        made.append(s)
        return s
    yield make
    for s in made:
        s.close()


def run(servers, ch, extra=(), journal="", unit="inactive", journal_fn=None, window="300"):
    ch.finish()
    srv = servers(ch)
    host = FakeHost(ch, unit_state=unit, journal=journal, journal_fn=journal_fn)
    argv = ["--json", "--rpc", srv.url, "--validator", VAL, "--operator", OP, "--config", "/nonexistent",
            "--ntfy-url", srv.ntfy, "--ntfy-topic-file", "/nonexistent"]
    if window is not None:
        argv += ["--window", window]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gd.main(argv + list(extra), host)
    out = buf.getvalue()
    rep = json.loads(out) if out.strip().startswith("{") else None
    return rc, rep, host, out


# --- PREREG section 4: negative controls ---------------------------------------------
def test_nc1_other_validators_only_is_start(servers):
    ch = chain()
    for i in range(4):
        t = T + 1030 + 60 * i
        tid = assign(ch, t, i)
        ch.event(t + 4, OTHER_OP, "VoteCommitted", tid, [OTHER])
        ch.event(t + 6, OTHER_OP, "VoteCommitted", tid, [NEAR])     # look-alike address
        ch.event(t + 9, OTHER_OP, "VoteRevealed", tid, [OTHER])
    rc, rep, _, _ = run(servers, ch)
    assert (rc, rep["answer"], rep["reason"]) == (0, "START", "clean")
    assert rep["observed"]["duties_covered"] == 4
    assert rep["evidence"] == []


def test_nc2_own_vote_landing_late_is_wait_not_refuse(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    tid = h32("late", 1)
    _, txh = ch.event(T + 1020, OP, "VoteCommitted", tid, [VAL])   # mined 20 s after T0
    rc, rep, _, _ = run(servers, ch, journal="submitted vote tx %s\n" % txh)
    assert (rc, rep["answer"], rep["reason"]) == (1, "WAIT", "own_late")
    assert all(r["kind"] == "own_late" for r in rep["evidence"])
    assert {"S1", "S2"} <= set(rep["evidence"][0]["signals"])


def test_nc2b_in_flight_nonce_rise_is_own_late(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.pending_extra[OP] = 1                               # one of ours was in flight at T0
    ch.extra_nonce[OP] = [(ch.block_at(T + 1050), 1)]      # it lands; no tx visible to the scan
    rc, rep, _, _ = run(servers, ch)
    assert (rep["answer"], rep["reason"]) == ("WAIT", "own_late")


def test_nc3a_rpc_errors_everywhere_is_wait_never_start(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.fail = lambda m, p, t: True
    rc, rep, _, _ = run(servers, ch)
    assert (rc, rep["answer"], rep["reason"]) == (1, "WAIT", "rpc_error")


def test_nc3b_rpc_fails_half_way_is_wait(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.fail = lambda m, p, t: t > T + 1150
    rc, rep, _, _ = run(servers, ch)
    assert (rc, rep["answer"], rep["reason"]) == (1, "WAIT", "rpc_error")


def test_nc3c_history_unreadable_is_wait(servers):
    ch = chain()
    ch.fail = lambda m, p, t: m == "eth_getLogs"
    rc, rep, _, _ = run(servers, ch, window=None)
    assert (rep["answer"], rep["reason"]) == ("WAIT", "rpc_error")


def test_nc4_quiet_window_is_wait_and_allow_quiet_starts(servers):
    rc, rep, _, _ = run(servers, chain())
    assert (rc, rep["answer"], rep["reason"]) == (1, "WAIT", "quiet_window")
    rc, rep, _, _ = run(servers, chain(), ["--allow-quiet"])
    assert (rc, rep["answer"]) == (0, "START")


def test_nc5_local_node_running_is_wait_without_chain_reads(servers):
    ch = chain()
    rc, rep, _, _ = run(servers, ch, unit="active")
    assert (rc, rep["answer"], rep["reason"]) == (1, "WAIT", "local_running")
    assert ch.calls == []


def test_nc6_foreign_vote_in_settle_period_is_wait(servers):
    ch = chain()
    assign(ch, T + 1100, 1)
    ch.event(T + 1010, OP, "VoteRevealed", h32("prev", 1), [VAL])   # fenced primary's last vote
    rc, rep, _, _ = run(servers, ch, ["--settle", "60"])
    assert (rc, rep["answer"], rep["reason"]) == (1, "WAIT", "settle_activity")
    ch.clock.t = T + 1000                                              # same window, no settle
    rc, rep, _, _ = run(servers, ch)
    assert rep["answer"] == "REFUSE"


# --- positive controls ---------------------------------------------------------------
def test_p1_operator_transaction_alone_refuses(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.add_tx(ch.block_at(T + 1100), OP, "stray")
    rc, rep, _, _ = run(servers, ch)
    assert (rc, rep["answer"]) == (3, "REFUSE")
    assert rep["evidence"][0]["signals"] == ["S1"]


def test_p2_vote_naming_operator_address_refuses(servers):
    ch = chain()
    tid = assign(ch, T + 1040, 1)
    ch.event(T + 1045, STRANGER, "VoteCommitted", tid, [OP])
    rc, rep, _, _ = run(servers, ch)
    assert rep["answer"] == "REFUSE"
    assert set(rep["evidence"][0]["signals"]) == {"S2", "S3"}


def test_p2b_tribunal_vote_naming_validator_refuses(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    b = ch.block_at(T + 1080)
    txh = ch.add_tx(b, STRANGER, "tribunal")
    ch.add_log(b, txh, [gd.TOPIC["TribunalAppealVoteCommitted"], h32("tr", 1), gd.addr_topic(VAL)],
               "0x" + "0" * 63 + "1")
    rc, rep, _, _ = run(servers, ch)
    assert rep["answer"] == "REFUSE"
    assert rep["evidence"][0]["event"] == "TribunalAppealVoteCommitted"


def test_p3_leader_duty_done_by_operator_refuses(servers):
    ch = chain()
    tid = h32("lead", 1)
    ch.event(T + 1030, STRANGER, "TransactionActivated", tid, [VAL])
    ch.event(T + 1040, OP, "TransactionReceiptProposed", tid, (), encode_addr_array([OTHER]))
    rc, rep, _, _ = run(servers, ch)
    assert rep["answer"] == "REFUSE"
    assert "S3" in rep["evidence"][0]["signals"]
    assert "leader duty done" in rep["evidence"][0]["event"]


def test_p3b_receipt_after_rotation_away_is_not_ours(servers):
    ch = chain()
    tid = h32("lead", 2)
    ch.event(T + 1030, STRANGER, "TransactionActivated", tid, [VAL])
    ch.event(T + 1050, STRANGER, "TransactionLeaderRotated", tid, [OTHER])
    ch.event(T + 1060, OTHER_OP, "TransactionReceiptProposed", tid, (), encode_addr_array([OTHER]))
    rc, rep, _, _ = run(servers, ch)
    assert (rep["answer"], rep["reason"]) == ("START", "clean")   # assigned once, duty not done by us


def test_p4_foreign_vote_then_rpc_failure_still_refuses(servers):
    ch = chain()
    tid = assign(ch, T + 1020, 1)
    ch.event(T + 1025, OP, "VoteCommitted", tid, [VAL])
    ch.fail = lambda m, p, t: t > T + 1035
    rc, rep, _, _ = run(servers, ch)
    assert (rc, rep["answer"]) == (3, "REFUSE")


def test_p5_unexplained_nonce_rise_refuses(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.extra_nonce[OP] = [(ch.block_at(T + 1050), 1)]
    rc, rep, _, _ = run(servers, ch)
    assert rep["answer"] == "REFUSE"
    assert rep["evidence"][0]["event"].startswith("nonce rose by 1")


def test_scan_cap_still_refuses_on_unexplained_rise(servers):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.add_tx(ch.block_at(T + 1200), OP, "far")
    rc, rep, _, _ = run(servers, ch, ["--max-scan-blocks", "5"])
    assert rep["answer"] == "REFUSE"
    assert rep["observed"]["scan_capped"] is True


def test_refuse_stops_early_and_alerts(servers, tmp_path):
    topic = tmp_path / "topic"
    topic.write_text("test-topic\n")
    ch = chain()
    tid = assign(ch, T + 1020, 1)
    ch.event(T + 1030, OP, "VoteCommitted", tid, [VAL])
    rc, rep, _, out = run(servers, ch, ["--ntfy-topic-file", str(topic)])
    assert rep["answer"] == "REFUSE"
    assert rep["detected_at"] - rep["first_foreign_block_time"] <= 12
    assert rep["alert_sent"] is True
    assert ch.alerts[0]["priority"] == "urgent" and ch.alerts[0]["topic"] == "test-topic"
    assert "test-topic" not in out


def test_refuse_hold_waits_before_exit(servers):
    ch = chain()
    tid = assign(ch, T + 1020, 1)
    ch.event(T + 1030, OP, "VoteCommitted", tid, [VAL])
    rc, rep, host, _ = run(servers, ch, ["--refuse-hold", "600"])
    assert rc == 3 and host.now() - rep["detected_at"] >= 600


def test_start_sends_no_alert(servers, tmp_path):
    topic = tmp_path / "topic"
    topic.write_text("test-topic\n")
    ch = chain()
    assign(ch, T + 1040, 1)
    run(servers, ch, ["--ntfy-topic-file", str(topic)])
    assert ch.alerts == []


# --- window rule (PREREG 2.2) -------------------------------------------------------
def history_chain(gaps, after=2000):
    """7 days and a bit of 2 s blocks; our votes separated by `gaps` (seconds), ending 100 s before T0."""
    days = 7 * 24 * 3600 + 1200
    ch = Chain([T + i * 2 for i in range((days + after) // 2)])
    t0 = T + days
    t = t0 - 100 - sum(gaps)
    for i, g in enumerate([0] + list(gaps)):
        t += g
        ch.event(t, OP, "VoteCommitted", h32("h", i), [VAL])
    ch.clock.t = t0
    assign(ch, t0 + 20, 99)
    return ch


@pytest.mark.parametrize("gaps,want", [((100, 200, 150), 400), ((400, 100), 800), ((600, 30), 900),
                                       ((10, 20, 10), 60)])
def test_window_is_twice_longest_gap_capped_and_floored(servers, gaps, want):
    rc, rep, _, _ = run(servers, history_chain(gaps), window=None)
    w = rep["window"]
    assert w["seconds"] == want
    assert w["longest_gap_s"] == max(gaps)
    assert w["history_duties"] == len(gaps) + 1


def test_window_without_history_is_the_cap(servers):
    ch = history_chain(())
    rc, rep, _, _ = run(servers, ch, window=None)
    assert (rep["window"]["seconds"], rep["window"]["source"]) == (900, "no duty history")


def test_window_override_is_reported(servers):
    rc, rep, _, _ = run(servers, chain(), window="45")
    assert rep["window"] == {"seconds": 45, "source": "override", "longest_gap_s": None, "history_duties": None}


def test_old_votes_outside_seven_days_are_ignored(servers):
    ch = history_chain((100,))
    ch.event(T + 50, OP, "VoteCommitted", h32("old", 1), [VAL])   # more than 7 days before T0
    rc, rep, _, _ = run(servers, ch, window=None)
    assert rep["window"]["history_duties"] == 2


# --- watch mode (PREREG 2.4) -----------------------------------------------------------
def watch(servers, ch, journal_fn, duration="400", tmp_path=None):
    extra = ["--watch", "--duration", duration]
    if tmp_path is not None:
        p = tmp_path / "topic"
        p.write_text("w\n")
        extra += ["--ntfy-topic-file", str(p)]
    return run(servers, ch, extra, journal_fn=journal_fn, window=None)


def test_w1_own_vote_no_alert(servers, tmp_path):
    ch = chain()
    _, txh = ch.event(T + 1100, OP, "VoteCommitted", h32("w", 1), [VAL])
    rc, rep, _, _ = watch(servers, ch, lambda now: txh, tmp_path=tmp_path)
    assert (rc, rep["own"], rep["foreign"], ch.alerts) == (0, 1, [], [])


def test_w2_foreign_vote_alerts_once_after_grace(servers, tmp_path):
    ch = chain()
    _, txh = ch.event(T + 1100, OP, "VoteCommitted", h32("w", 2), [VAL])
    rc, rep, _, _ = watch(servers, ch, lambda now: "", tmp_path=tmp_path)
    assert rc == 3 and len(rep["foreign"]) == 1 and rep["foreign"][0]["tx"] == txh
    f = rep["foreign"][0]
    assert 120 <= f["flagged_at"] - f["seen_at"] <= 130
    assert len(ch.alerts) == 1 and ch.alerts[0]["priority"] == "urgent"


def test_w3_hash_logged_within_grace_no_alert(servers, tmp_path):
    ch = chain()
    _, txh = ch.event(T + 1100, OP, "VoteCommitted", h32("w", 3), [VAL])
    rc, rep, _, _ = watch(servers, ch, lambda now: txh if now >= T + 1160 else "", tmp_path=tmp_path)
    assert (rc, rep["own"], rep["foreign"], ch.alerts) == (0, 1, [], [])


def test_watch_ignores_other_validators(servers):
    ch = chain()
    ch.event(T + 1100, OTHER_OP, "VoteCommitted", h32("w", 4), [NEAR])
    rc, rep, _, _ = watch(servers, ch, lambda now: "")
    assert (rc, rep["foreign"]) == (0, [])


# --- read-only and secrets ----------------------------------------------------------
def test_only_read_methods_are_ever_called(servers):
    ch = chain()
    tid = assign(ch, T + 1020, 1)
    ch.event(T + 1030, STRANGER, "TransactionActivated", h32("x", 1), [VAL])
    ch.event(T + 1040, OP, "TransactionReceiptProposed", h32("x", 1), (), encode_addr_array([OTHER]))
    ch.event(T + 1045, OP, "VoteCommitted", tid, [VAL])
    run(servers, ch, window=None)
    assert set(ch.calls) <= set(gd.ALLOWED_METHODS)
    assert "eth_getTransactionByHash" in ch.calls


def test_write_methods_are_refused_before_sending(servers):
    ch = chain()
    ch.finish()
    srv = servers(ch)
    rpc = gd.Rpc(FakeHost(ch), srv.url)
    for m in ("eth_sendRawTransaction", "eth_sendTransaction", "eth_sign", "personal_unlockAccount"):
        with pytest.raises(gd.Refused):
            rpc.call(m)
    assert ch.calls == []


def test_commands_are_allowlisted():
    with pytest.raises(gd.Refused):
        gd.Host().run(["rm", "-rf", "/"])
    with pytest.raises(gd.Refused):
        gd.Host().run(["systemctl", "start", "genlayer-node"])


@pytest.mark.parametrize("name", ["node.env", ".env", "operator-keystore.json", "password.txt", "keys.json"])
def test_secret_files_are_refused_as_sent_log(servers, tmp_path, name):
    p = tmp_path / name
    p.write_text(SECRET)
    rc, rep, _, out = run(servers, chain(), ["--sent-log", str(p)])
    assert rc == 2 and SECRET not in out


def test_config_is_read_but_never_the_secrets_beside_it(servers, tmp_path):
    ch = chain()
    assign(ch, T + 1040, 1)
    ch.finish()
    srv = servers(ch)
    (tmp_path / "node.env").write_text("GENLAYERNODE_PASSWORD=" + SECRET)
    (tmp_path / "keystore").mkdir()
    (tmp_path / "keystore" / "op.json").write_text(SECRET)
    cfg = tmp_path / "config.yaml"
    cfg.write_text("rollup:\n  genlayerchainrpcurl: %s\nnode:\n  validatorWalletAddress: '%s'\n"
                   "  operatorAddress: '%s'\n" % (srv.url, VAL, OP))
    opened = []
    real_open = open

    def spy(path, *a, **k):
        opened.append(str(path))
        return real_open(path, *a, **k)
    host = FakeHost(ch)
    buf = io.StringIO()
    import builtins
    builtins.open, saved = spy, builtins.open
    try:
        with contextlib.redirect_stdout(buf):
            rc = gd.main(["--config", str(cfg), "--window", "200", "--no-alert"], host)
    finally:
        builtins.open = saved
    assert rc == 0
    assert opened == [str(cfg)]
    assert SECRET not in buf.getvalue()
    assert "Answer: START" in buf.getvalue()


def test_addresses_are_shortened_unless_asked(servers):
    rc, rep, _, out = run(servers, chain())
    assert VAL not in out and OP not in out
    rc, rep, _, out = run(servers, chain(), ["--full-addresses"])
    assert rep["validator"] == VAL


def test_missing_config_is_exit_2(capsys):
    assert gd.main(["--config", "/nonexistent"], FakeHost(chain())) == 2
    assert "no chain RPC URL" in capsys.readouterr().err


def test_text_output_explains_the_answer(servers):
    ch = chain()
    tid = assign(ch, T + 1020, 1)
    ch.event(T + 1030, OP, "VoteCommitted", tid, [VAL])
    ch.finish()
    srv = servers(ch)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gd.main(["--rpc", srv.url, "--validator", VAL, "--operator", OP, "--config", "/x",
                      "--window", "300", "--no-alert"], FakeHost(ch))
    text = buf.getvalue()
    assert rc == 3
    assert "Answer: REFUSE (foreign_activity)" in text
    assert "Find and stop the other copy" in text
    assert "Nothing was sent to the chain" in text


# --- constants and integration files ---------------------------------------------------
def test_topics_are_keccak_of_the_signatures():
    import importlib.util
    spec = importlib.util.spec_from_file_location("verify", os.path.join(HERE, "verify.py"))
    v = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v)
    for name, sig in gd.SIGNATURES.items():
        assert "0x" + v.keccak256(sig.encode()).hex() == gd.TOPIC[name], name


def test_systemd_dropins():
    for name in ("genlayer-node.service.d", "genlayer-node-standby.service.d"):
        text = open(os.path.join(HERE, "systemd", name, "doppelganger.conf")).read()
        assert "ExecStartPre=/usr/bin/python3 /usr/local/lib/glv-doppelganger/glv_doppelganger.py" in text
        assert "--refuse-hold 600" in text
        secs = int(text.split("TimeoutStartSec=")[1].split()[0])
        assert secs >= 900 + 600 + 120
    standby = open(os.path.join(HERE, "systemd", "genlayer-node-standby.service.d", "doppelganger.conf")).read()
    assert "--unit genlayer-node-standby" in standby and "--settle" in standby
