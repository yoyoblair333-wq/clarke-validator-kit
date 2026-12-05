"""glv-protocol-watch against a fake JSON-RPC server (no network).

The cases follow the dashboard's Protocol Change Explorer pre-registration
(clarke-network-dashboard docs/PROTOCOL_CHANGES.md): an upgrade, a facet swap, a
two-step ownership move, a role grant, an address-book update, a pause, the reserve
upgrade and the governance handoff are each alerted with book names; an Upgraded from an
address in neither book is never joined to a book key; colliding topics are not decoded;
a slot equal to the book reads as no drift. Plus the timer behaviour: baseline on the
first run, no repeats, nothing marked as read when the RPC fails, read-only methods only.
"""
import configparser
import json
import os

import pytest

import glv_protocol_watch as W
from fakerpc import Chain, Server, ZERO

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WL = W.Watchlist(json.load(open(os.path.join(HERE, "watchlist.json"))))
C = WL.doc["deployments"]["clarke"]
B = WL.doc["deployments"]["bradbury"]
DEP0 = C["deployer"]
NEW = "0x" + "ab" * 20
NEW2 = "0x" + "cd" * 20


def proxy(d, k):
    return next(p for p in d["proxies"] if k in p["keys"])


def admin(d, k):
    return next(a for a in d["admins"] if k + "ProxyAdmin" in a["keys"])


def bradbury_admin(p):
    return "0x" + W.khex("admin:" + p["key"])[-40:]


@pytest.fixture
def env(tmp_path):
    chain = Chain(WL)
    chain.baseline("clarke")
    chain.baseline("bradbury", bradbury_admin)
    srv = Server(chain)
    topic = tmp_path / "ntfy_topic"
    topic.write_text("secret-topic-123\n")
    state = tmp_path / "state" / "state.json"

    def run(*extra, deployments="clarke,bradbury"):
        args = W.parse_args(["--rpc", srv.rpc, "--ntfy-url", srv.ntfy, "--ntfy-topic-file", str(topic), "--state-file", str(state),
                             "--pace", "0", "--confirmations", "0", "--deployments", deployments] + list(extra))
        return W.run(args)

    yield chain, srv, run, state
    srv.close()


def first_run(chain, run):
    rep, code = run()
    assert code == 0, rep
    assert all(r["first_run"] for r in rep["deployments"].values())
    return rep


# ---------------------------------------------------------------- provenance
def test_watchlist_counts_and_topics_rederive():
    assert WL.doc["source"]["commit"] == "f1f0c92ab7503eb127c1b55d8e300359a08a9242"
    assert len(C["proxies"]) == 49 and len(B["proxies"]) == 40
    assert len(C["admins"]) == 49 and sum(len(a["keys"]) for a in C["admins"]) == 50 and B["admins"] == []
    assert [p["key"] for p in C["plain"]] == ["GovernancePause"] and len(C["beacons"]) == 2
    assert len(WL.doc["watched"]) == 15
    for n, e in WL.events.items():
        assert W.khex(W.signature(n, e["inputs"])) == e["topic0"] == WL.topic[n]
    assert WL.topic["Upgraded"] == W.khex("Upgraded(address)")
    assert W.SLOTS["implementation"] == "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
    assert W.SLOTS["admin"] == "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"
    for fn, sel in W.VIEW.items():
        assert W.khex(fn + "()")[:10] == sel
    assert C["roles"]["0x155e7f76c52e49fe8308e62eabe3ce449c978443b7d8beb86992427229ec386f"] == "QUARANTINE_MANAGER_ROLE"
    for h, k in C["keyHashes"].items():
        assert W.khex(k) == h


def test_watchlist_matches_a_networks_checkout_when_one_is_given(tmp_path):
    root = os.environ.get("GENLAYER_NETWORKS")
    if not root:
        pytest.skip("set GENLAYER_NETWORKS to a genlayer-networks checkout at f1f0c92 to rebuild and compare")
    import make_watchlist
    out = tmp_path / "w.json"
    make_watchlist.main(["make_watchlist.py", root, str(out)])
    assert json.load(open(out)) == WL.doc


# ---------------------------------------------------------------- the cases
def test_first_run_is_a_baseline_with_a_clean_state_check(env):
    chain, srv, run, state = env
    chain.log(proxy(C, "Slash")["address"], "Upgraded", {"implementation": NEW}, chain.head - 10)  # history: not alerted
    rep = first_run(chain, run)
    assert rep["changes"] == [] and rep["findings"] == [] and srv.alerts == []
    assert rep["deployments"]["clarke"]["state_check"] and rep["deployments"]["clarke"]["state_reads"] == 2 * 49 + 2 + 2
    assert rep["deployments"]["bradbury"]["slot_admins"] == 40
    s = json.load(open(state))
    assert s["deployments"]["clarke"]["last_block"] == chain.head


def test_an_upgrade_is_alerted_with_the_book_value(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    p = proxy(C, "Idleness")
    chain.head += 10
    chain.log(p["address"], "Upgraded", {"implementation": NEW}, chain.head - 3)
    rep, code = run()
    assert code == 1
    (ch,) = rep["changes"]
    assert ch["title"] == "GenLayer Clarke: implementation upgraded: Idleness" and ch["priority"] == "high"
    assert any("book implementation %s" % p["entries"][0]["implementation"] in x for x in ch["lines"])
    assert srv.alerts[0]["title"] == ch["title"] and srv.alerts[0]["topic"] == "secret-topic-123" and srv.alerts[0]["priority"] == "high"


def test_a_facet_swap_names_the_function_and_the_facet(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    sel = next(s for s, f in C["selectors"].items() if len(f) == 1)
    chain.head += 5
    chain.log(C["staking"], "FacetSet", {"selector": sel, "facet": C["book"]["StakingBan"]}, chain.head)
    rep, _ = run()
    (ch,) = rep["changes"]
    assert ch["title"] == "GenLayer Clarke: staking facet changed for %s" % C["selectors"][sel][0]
    assert "(StakingBan)" in ch["lines"][0]


def test_a_two_step_ownership_move_and_the_governance_handoff(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 20
    m = proxy(C, "Messages")["address"]
    chain.log(m, "OwnershipTransferStarted", {"previousOwner": DEP0, "newOwner": NEW}, chain.head - 10)
    chain.log(m, "OwnershipTransferred", {"previousOwner": DEP0, "newOwner": NEW}, chain.head - 5)
    chain.log(admin(C, "Slash")["address"], "OwnershipTransferred", {"previousOwner": DEP0, "newOwner": C["book"]["Governance"]}, chain.head)
    rep, _ = run()
    t = [c["title"] for c in rep["changes"]]
    assert t == ["GenLayer Clarke: Messages ownership started (owner change)", "GenLayer Clarke: Messages ownership moved (owner change)",
                 "GenLayer Clarke: SlashProxyAdmin ownership moved (governance handoff step)"]
    assert rep["changes"][2]["priority"] == "high" and "(Governance)" in rep["changes"][2]["lines"][0] and "deployer" in rep["changes"][2]["lines"][0]


def test_a_role_grant_is_named_from_its_hash(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 1
    role = "0x155e7f76c52e49fe8308e62eabe3ce449c978443b7d8beb86992427229ec386f"
    chain.log(C["staking"], "RoleGranted", {"role": role, "account": NEW, "sender": DEP0}, chain.head)
    rep, _ = run()
    assert rep["changes"][0]["title"] == "GenLayer Clarke: role granted QUARANTINE_MANAGER_ROLE on Staking"
    assert rep["changes"][0]["priority"] == "default"


def test_an_address_book_update_names_its_key(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 1
    chain.log(C["addressManager"], "AddressUpdated", {"key": "Staking", "oldAddr": C["book"]["Staking"], "newAddr": NEW}, chain.head)
    rep, _ = run()
    assert rep["changes"][0]["title"] == "GenLayer Clarke: address book entry changed: Staking"
    assert rep["changes"][0]["lines"][0].startswith(C["book"]["Staking"] + " (Staking) -> " + NEW)


def test_a_pause_and_the_paused_state(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 2
    chain.log(C["governancePause"], "Paused", {"account": DEP0}, chain.head)
    chain.set_call(C["governancePause"], "paused", "0x" + "0" * 63 + "1")
    rep, _ = run("--state")
    assert [c["title"] for c in rep["changes"]] == ["GenLayer Clarke: GovernancePause paused"]
    assert [f["title"] for f in rep["findings"]] == ["GenLayer Clarke: GovernancePause is paused"]


def test_the_reserve_upgrade_has_its_own_title(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 2
    chain.log(C["reserve"]["proxy"], "Upgraded", {"implementation": NEW}, chain.head)
    rep, _ = run()
    assert rep["changes"][0]["title"] == "GenLayer Clarke: reserve upgraded from the placeholder (DeepthoughtReserve)"


def test_a_factory_beacon_upgrade_uses_the_artifact_field_name(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    p = proxy(C, "ValidatorWalletFactory")
    chain.head += 2
    chain.log(p["address"], "BeaconUpgraded", {"newImplementation": NEW}, chain.head, field_names=p["fieldNames"]["BeaconUpgraded"])
    rep, _ = run()
    assert rep["changes"][0]["lines"][0] == "newImplementation " + NEW


def test_bradbury_admin_found_in_a_slot_is_watched(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    a = bradbury_admin(proxy(B, "Staking"))
    chain.head += 3
    chain.log(a, "OwnershipTransferred", {"previousOwner": DEP0, "newOwner": NEW}, chain.head)
    rep, _ = run()
    assert [c["title"] for c in rep["changes"]] == ["GenLayer Bradbury: Staking admin (from slot) ownership moved (governance handoff step)"]


# ---------------------------------------------------------------- negative controls
def test_unknown_address_upgraded_is_never_joined_to_a_book_key():
    log = Chain(WL).log("0x" + "77" * 20, "Upgraded", {"implementation": NEW}, 5)
    kind, x = W.decode(WL, log)
    assert kind == "unknown" and x["event"] == "Upgraded" and "key" not in x and "dep" not in x


def test_colliding_and_malformed_topics_are_not_decoded():
    ch = Chain(WL)
    sel = next(iter(C["selectors"]))
    cases = [
        (ch.log(C["addressManager"], "FacetSet", {"selector": sel, "facet": NEW}, 5), "FacetSet is not declared by clarke AddressManager"),
        (ch.log("0x" + "66" * 20, "AddressUpdated", {"key": "Staking", "oldAddr": ZERO, "newAddr": NEW}, 5), "AddressUpdated from an address in neither book"),
        (ch.log(proxy(C, "FeeManager")["address"], "RoleGranted", {"role": "0x" + "0" * 64, "account": NEW, "sender": DEP0}, 5), "RoleGranted is not declared by clarke FeeManager"),
    ]
    short = ch.log(proxy(C, "Slash")["address"], "Upgraded", {"implementation": NEW}, 5)
    short["topics"] = short["topics"][:1]
    cases.append((short, "expected 2 topics, got 1"))
    high = ch.log(proxy(C, "Slash")["address"], "Upgraded", {"implementation": NEW}, 5)
    high["topics"][1] = "0x" + "f" * 24 + high["topics"][1][26:]
    cases.append((high, "address word has high bits"))
    tail = ch.log(C["staking"], "FacetSet", {"selector": sel, "facet": NEW}, 5)
    tail["topics"][1] = tail["topics"][1][:12] + "1" + tail["topics"][1][13:]
    cases.append((tail, "bytes4 has a non-zero tail"))
    for log, why in cases:
        kind, x = W.decode(WL, log)
        assert kind == "skip" and why in x, (kind, x)


def test_slot_equal_to_the_book_is_not_drift_and_a_changed_slot_is(env):
    chain, srv, run, _ = env
    rep = first_run(chain, run)
    assert rep["findings"] == []  # every slot equals the book: no drift
    chain.set_proxy(proxy(C, "Appeals")["address"], NEW2, proxy(C, "Appeals")["entries"][0]["admin"])
    rep, code = run("--state", deployments="clarke")
    assert code == 1 and [f["title"] for f in rep["findings"]] == ["GenLayer Clarke: implementation differs from the book: Appeals"]


def test_seal_and_commitment_drift(env):
    chain, srv, run, _ = env
    chain.set_call(C["addressManager"], "isSealed", "0x" + "0" * 64)
    chain.set_call(C["addressManager"], "manifestCommitment", "0x" + "1" * 64)
    rep, code = run(deployments="clarke")
    assert code == 1 and [f["title"] for f in rep["findings"]] == ["GenLayer Clarke: address book is not sealed", "GenLayer Clarke: manifest commitment differs from the README"]


# ---------------------------------------------------------------- timer behaviour
def test_no_repeat_alerts_and_state_advances(env):
    chain, srv, run, state = env
    first_run(chain, run)
    chain.head += 2
    chain.log(C["governancePause"], "Unpaused", {"account": DEP0}, chain.head)
    run()
    n = len(srv.alerts)
    rep, code = run()
    assert code == 0 and rep["changes"] == [] and len(srv.alerts) == n
    assert json.load(open(state))["deployments"]["clarke"]["last_block"] == chain.head


def test_rpc_down_marks_nothing_read(env):
    chain, srv, run, state = env
    first_run(chain, run)
    before = json.load(open(state))
    chain.head += 5
    chain.log(proxy(C, "Slash")["address"], "Upgraded", {"implementation": NEW}, chain.head)
    chain.down = True
    rep, code = run()
    assert code == 3 and rep.get("rpc_error") and json.load(open(state)) == before
    chain.down = False
    rep, code = run()
    assert code == 1 and rep["changes"][0]["title"].endswith("implementation upgraded: Slash")


def test_many_changes_give_five_alerts_and_one_summary(env):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 20
    for k in range(8):
        chain.log(C["governancePause"], "Paused" if k % 2 == 0 else "Unpaused", {"account": DEP0}, chain.head - k)
    rep, _ = run()
    assert len(rep["changes"]) == 8 and len(srv.alerts) == 6 and srv.alerts[-1]["title"] == "GenLayer: 3 more protocol changes"


def test_read_only_methods_and_the_topic_is_never_printed(env, capsys):
    chain, srv, run, state = env
    first_run(chain, run)
    chain.head += 1
    chain.log(proxy(C, "Slash")["address"], "Upgraded", {"implementation": NEW}, chain.head)
    rep, _ = run()
    assert set(chain.requests) <= W.ALLOWED_METHODS
    rpc = W.Rpc(W.Host(), srv.rpc, pace=0)
    with pytest.raises(W.Refused):
        rpc.call("eth_sendRawTransaction", "0x00")
    text = W.render_text(rep)
    assert "secret-topic-123" not in text and "secret-topic-123" not in json.dumps(rep)
    code = W.main(["--rpc", srv.rpc, "--state-file", str(state), "--no-alert", "--pace", "0", "--json"])
    out = capsys.readouterr().out
    assert code == 0 and "secret-topic-123" not in out and json.loads(out)["tool"] == "glv-protocol-watch"


def test_no_alert_flag_and_missing_topic_send_nothing(env, tmp_path):
    chain, srv, run, _ = env
    first_run(chain, run)
    chain.head += 1
    chain.log(proxy(C, "Slash")["address"], "Upgraded", {"implementation": NEW}, chain.head)
    rep, code = run("--no-alert")
    assert code == 1 and srv.alerts == [] and rep["alerts_sent"] == 0


def test_bad_arguments_exit_2():
    assert W.main(["--deployments", "mainnet"]) == 2
    assert W.main(["--rpc", "ftp://x"]) == 2
    assert W.main(["--watchlist", "/nonexistent.json"]) == 2


def test_systemd_units():
    svc = configparser.ConfigParser(strict=False)
    svc.read(os.path.join(HERE, "systemd", "glv-protocol-watch.service"))
    assert svc["Service"]["Type"] == "oneshot"
    assert svc["Service"]["ExecStart"] == "/usr/bin/python3 /usr/local/lib/glv-protocol-watch/glv_protocol_watch.py"
    assert svc["Service"]["SuccessExitStatus"] == "1" and svc["Service"]["StateDirectory"] == "glv-protocol-watch"
    tim = configparser.ConfigParser(strict=False)
    tim.read(os.path.join(HERE, "systemd", "glv-protocol-watch.timer"))
    assert tim["Timer"]["OnUnitActiveSec"] == "10min" and tim["Install"]["WantedBy"] == "timers.target"
