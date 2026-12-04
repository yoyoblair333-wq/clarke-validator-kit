"""glevm tests: pure parsers and the quorum/finality rules on real JSON-RPC answers (captured on
4 Dec 2026 through a studionet probe contract, see captured.json), and the CrossChainEscrow
example contract in genlayer-test direct mode (GenVM v0.2.16 SDK) against a fake JSON-RPC network
that replays those captured answers per endpoint."""
import copy, json, types
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "cross_chain_escrow.py")
NOW = "2026-12-04T03:30:00Z"
CAP = json.loads((Path(__file__).parent / "captured.json").read_text())

BASE = ("https://mainnet.base.org", "https://base-rpc.publicnode.com", "https://base.drpc.org")
N = 65811002                         # a Base block every endpoint above served state for
N_FIN = 65812908                     # the finalized height mainnet.base.org and base.drpc.org reported
TX = "0xde10f1896f13896070177e0293a1a1aeec61b7a2b87c912192334140838ee850"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
WETH = "0x4200000000000000000000000000000000000006"
PAY_TO = "0x6b0f53cbd9272d8117e9535fe25371dedf39a1be"   # received 93.397741 USDC in TX
PAYER = "0x29be31e7ef434a74d69da1cb6b51ad65c83e9a7b"
SLOT = "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3"
BUYER = "0x1111111111111111111111111111111111111111"


def _module():
    src = (ROOT / "contracts" / "cross_chain_escrow.py").read_text()
    head = src.split("class CrossChainEscrow(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("ge")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                   evm=types.SimpleNamespace(contract_interface=lambda cls: cls))})
    exec(compile(head, "glevm", "exec"), m.__dict__)
    return m


M = _module()


def body(name):
    return CAP[name]["body"].encode()


def result(name):
    return json.loads(CAP[name]["body"])["result"]


def host(url):
    return url.split("//")[1].split("/")[0]


# ------------------------------------------------------------------ fake JSON-RPC network

class Net:
    """Serves one (status, body) per (endpoint, JSON-RPC request). Unknown requests get a 404,
    which the library treats as 'this endpoint gave no usable answer'."""

    def __init__(self):
        self.routes, self.calls = {}, []

    def on(self, url, method, params, status=200, raw=b""):
        self.routes[(url, M.ge_rpc_body(method, params))] = (status, raw)

    def rpc(self, url, method, params, name):
        """Route a captured answer: `name` is the captured entry, served from this url."""
        self.on(url, method, params, CAP[name]["status"], body(name))

    def handler(self, data):
        req = data.get("body") or b""
        req = req.decode() if isinstance(req, (bytes, bytearray)) else str(req)
        self.calls.append((data.get("url"), req))
        status, raw = self.routes.get((data.get("url"), req), (404, b""))
        return {"ok": {"response": {"status": status, "headers": {}, "body": raw}}}


def fin(net, url, name):
    net.rpc(url, "eth_getBlockByNumber", ["finalized", False], name)


def base_net(fin_names=None):
    """The real Base answers: finalized heads as reported (65812908, 65811002, 65812908),
    block 65811002, the receipt of TX, and state at 65811002."""
    net = Net()
    for url in BASE:
        h = host(url)
        fin(net, url, (fin_names or {}).get(url, f"base.{h}.fin"))
        net.rpc(url, "eth_getBlockByNumber", [hex(N), False], f"base.{h}.block")
        net.rpc(url, "eth_getTransactionReceipt", [TX], f"base.{h}.receipt")
        net.rpc(url, "eth_getBalance", [WETH, hex(N)], f"base.{h}.balance")
        net.rpc(url, "eth_call", [{"to": USDC, "data": "0x18160ddd"}, hex(N)], f"base.{h}.total_supply")
        net.rpc(url, "eth_call", [{"to": USDC, "data": "0x70a08231" + PAY_TO[2:].rjust(64, "0")}, hex(N)], f"base.{h}.balance_of")
        net.rpc(url, "eth_getStorageAt", [USDC, SLOT, hex(N)], f"base.{h}.storage")
        net.rpc(url, "eth_call", [{"to": USDC, "data": "0x95d89b41"}, hex(N)], f"base.{h}.symbol")
    return net


def base_net_finalized_at_n():
    """Same answers, but two endpoints call block N itself finalized (the real header of N is served
    as their 'finalized' answer), so the leader's finalized height is N."""
    return base_net({BASE[0]: "base.mainnet.base.org.block", BASE[2]: "base.base.drpc.org.block"})


def down(net, url, err="err.drpc_429"):
    """Every request to url answers with a captured error."""
    for (u, req) in list(net.routes):
        if u == url:
            net.routes[(u, req)] = (CAP[err]["status"], body(err))


def edit(net, url, method_params, fn):
    """Replace one endpoint's answer with fn(result) (a disagreeing or malformed endpoint)."""
    key = (url, M.ge_rpc_body(*method_params))
    status, raw = net.routes[key]
    doc = json.loads(raw)
    doc["result"] = fn(copy.deepcopy(doc["result"]))
    net.routes[key] = (status, json.dumps(doc).encode())


def set_fin(net, number):
    """Every endpoint calls `number` finalized (publicnode's real finalized header, renumbered)."""
    doc = json.loads(body("base.base-rpc.publicnode.com.fin"))
    doc["result"]["number"] = hex(number)
    for u in BASE:
        net.on(u, "eth_getBlockByNumber", ["finalized", False], 200, json.dumps(doc).encode())


def use(vm, net):
    vm.clear_mocks()
    vm._live_web_handler = net.handler


@pytest.fixture
def esc(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


WEI = int(result("base.mainnet.base.org.balance"), 16)


# ------------------------------------------------------------------ pure helpers

class TestHex:
    @pytest.mark.parametrize("x,want", [("0x0", 0), ("0x1a", 26), ("0xFF", 255), ("0x" + "f" * 64, 2 ** 256 - 1),
                                        ("0x3e86315c1e1b7f38a790", 0x3e86315c1e1b7f38a790)])
    def test_qty(self, x, want):
        assert M.ge_qty(x) == want

    @pytest.mark.parametrize("x", ["0x", "", "1a", "0x1g", "0x" + "1" * 65, 26, 26.0, None, True, " 0x1"])
    def test_qty_rejects(self, x):
        assert M.ge_qty(x) is None

    def test_data_and_word(self):
        assert M.ge_data("0xABcd") == "0xabcd" and M.ge_data("0x") == "0x"
        assert M.ge_data("0xabc") is None and M.ge_data("abcd") is None and M.ge_data(None) is None
        assert M.ge_word("0x1") == "0x" + "0" * 63 + "1"
        assert M.ge_word("0x") == "0x" + "0" * 64
        assert M.ge_word("0x" + "1" * 65) is None
        assert M.ge_word(result("base.mainnet.base.org.storage")) == result("base.mainnet.base.org.storage")

    def test_uint256_needs_exactly_32_bytes(self):
        assert M.ge_uint256(result("base.mainnet.base.org.total_supply")) == 0xf02a236ef8d78
        assert M.ge_uint256("0x") is None                                    # a call to an account without code
        assert M.ge_uint256(result("base.mainnet.base.org.symbol")) is None  # a string, 96 bytes
        assert M.ge_uint256("0x" + "00" * 31) is None

    def test_input_canonicalisation(self):
        assert M.ge_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913") == USDC
        assert M.ge_txhash(TX.upper().replace("0X", "0x")) == TX
        assert M.ge_slot(0) == "0x" + "0" * 64 and M.ge_slot("0x5") == "0x" + "0" * 63 + "5"
        assert M.ge_slot(SLOT.upper().replace("0X", "0x")) == SLOT
        assert M.ge_block("finalized") == M.ge_block(None) == M.ge_block(" Finalized ") == "finalized"
        assert M.ge_block(N) == N
        assert M.ge_chain(" Base ") == "base"

    @pytest.mark.parametrize("fn,arg", [(M.ge_chain, "polygon"), (M.ge_chain, ""), (M.ge_address, "0x1234"),
                                        (M.ge_address, USDC[2:]), (M.ge_txhash, TX[:-1]), (M.ge_block, -1),
                                        (M.ge_block, "latest"), (M.ge_block, True), (M.ge_block, "123"),
                                        (M.ge_slot, -1), (M.ge_slot, 2 ** 256), (M.ge_slot, "0x" + "1" * 65), (M.ge_slot, True),
                                        (M.ge_calldata, "0x1234"), (M.ge_calldata, "0x18160dd"), (M.ge_calldata, "18160ddd")])
    def test_bad_inputs(self, fn, arg):
        with pytest.raises(ValueError, match=r"^\[EXPECTED\]"):
            fn(arg)


class TestRpcEnvelope:
    @pytest.mark.parametrize("name", ["base.mainnet.base.org.balance", "base.base-rpc.publicnode.com.balance",
                                      "base.base.drpc.org.balance", "ethereum.eth-mainnet.public.blastapi.io.balance",
                                      "optimism.mainnet.optimism.io.balance"])
    def test_real_answers_from_different_servers(self, name):
        ok, res = M.ge_parse_rpc(200, body(name))
        assert ok and res == result(name)

    def test_null_result_is_an_answer(self):
        assert M.ge_parse_rpc(200, body("base.mainnet.base.org.receipt_unknown")) == (True, None)

    @pytest.mark.parametrize("name", [k for k in CAP if k.startswith("err.")])
    def test_every_captured_error_is_no_answer(self, name):
        assert M.ge_parse_rpc(CAP[name]["status"], body(name)) == (False, None)

    @pytest.mark.parametrize("raw", [b'{"jsonrpc":"2.0","id":2,"result":"0x1"}', b'{"id":1,"result":"0x1"}',
                                     b'{"jsonrpc":"2.0","id":1}', b"[]", b"<html>ok</html>", b"",
                                     b'{"jsonrpc":"2.0","id":"1","result":"0x1"}'])
    def test_odd_envelopes(self, raw):
        assert M.ge_parse_rpc(200, raw)[0] is False

    def test_oversized_body(self):
        assert M.ge_parse_rpc(200, b'{"jsonrpc":"2.0","id":1,"result":"0x' + b"0" * M.GE_MAX_BODY + b'"}')[0] is False


class TestQuorum:
    def test_agree(self):
        assert M.ge_agree([5, 5, 5]) == 5
        assert M.ge_agree([5, None, 5]) == 5           # one endpoint down is tolerated
        assert M.ge_agree([5, None, None]) is None     # one answer is not enough
        assert M.ge_agree([5, 6, 5]) is None           # any disagreement is unknown
        assert M.ge_agree([None, None, None]) is None

    def test_real_finalized_heads(self):
        heads = [M.ge_parse_header(result(f"base.{host(u)}.fin")) for u in BASE]
        assert [h[0] for h in heads] == [N_FIN, N, N_FIN]      # publicnode was ~30 min behind
        assert M.ge_pick_finalized(heads) == N_FIN
        assert M.ge_pick_finalized([heads[0], heads[1], None]) == N    # highest that two endpoints call final
        assert M.ge_pick_finalized([heads[0], None, None]) is None

    @pytest.mark.parametrize("chain,hosts,want", [
        ("ethereum", ["mainnet.gateway.tenderly.co", "eth.api.pocket.network", "eth-mainnet.public.blastapi.io"], 26553947),
        ("arbitrum", ["arb1.arbitrum.io", "arbitrum-one.public.blastapi.io", "arb-one.api.pocket.network"], 529971383),
        ("optimism", ["mainnet.optimism.io", "optimism.drpc.org", "op.api.pocket.network"], 160377037)])
    def test_real_finalized_heads_other_chains(self, chain, hosts, want):
        assert [host(u) for u in M.GE_CHAINS[chain][1]] == hosts
        heads = [M.ge_parse_header(result(f"{chain}.{h}.fin")) for h in hosts]
        assert M.ge_pick_finalized(heads) == want

    def test_same_height_two_hashes_is_unknown(self):
        h = M.ge_parse_header(result("base.mainnet.base.org.fin"))
        assert M.ge_pick_finalized([h, (h[0], "0x" + "0" * 64), h]) is None

    @pytest.mark.parametrize("res", [None, [], {}, {"number": "0x1"}, {"number": 1, "hash": "0x" + "a" * 64},
                                     {"number": "0x1", "hash": "0x1234"}])
    def test_bad_headers(self, res):
        assert M.ge_parse_header(res) is None


class TestReceipt:
    def test_real_receipt_is_the_same_from_all_three_servers(self):
        recs = [M.ge_parse_receipt(result(f"base.{host(u)}.receipt"), TX) for u in BASE]
        assert recs[0] == recs[1] == recs[2]          # extra fields (l1Fee, blockTimestamp, ...) are dropped
        r = recs[0]
        assert (r["status"], r["block"], r["from"], r["to"]) == (1, N, "0x027f181dede22f6415d4a9e1b29cfa8e9aeca835", PAYER)
        assert r["block_hash"] == "0xa87f6d7d81f91b38f98a080e066cbacc49e028f23aebfd28b475fef04f0f35fb"
        assert r["contract_address"] == "" and len(r["logs"]) == 3
        assert r["logs"][1] == [USDC, [M.TRANSFER_TOPIC, M._topic_addr(PAYER), M._topic_addr(PAY_TO)],
                                "0x" + "0" * 56 + "059122ed"]

    def test_paid_amount_on_real_receipt(self):
        r = M.ge_parse_receipt(result("base.mainnet.base.org.receipt"), TX)
        assert M.paid_amount(r, USDC, PAY_TO, "") == 93397741
        assert M.paid_amount(r, USDC, PAY_TO, PAYER) == 93397741
        assert M.paid_amount(r, USDC, PAY_TO, BUYER) == 0
        assert M.paid_amount(r, USDC, PAYER, "") == 0                 # PAYER sent USDC, it did not receive any
        assert M.paid_amount(r, WETH, PAY_TO, "") == 0

    def test_null_is_not_found(self):
        assert M.ge_parse_receipt(None, TX) == {"found": False}

    @pytest.mark.parametrize("change", [
        lambda r: r.update(transactionHash="0x" + "ab" * 32), lambda r: r.update(status="0x2"), lambda r: r.pop("status"),
        lambda r: r.update(blockNumber=None), lambda r: r.update(blockHash="0x12"), lambda r: r.update(**{"from": None}),
        lambda r: r.update(logs=None), lambda r: r["logs"][0].update(removed=True), lambda r: r["logs"][0].update(data="0x1"),
        lambda r: r["logs"][0].update(topics=["0x12"]), lambda r: r["logs"][0].update(address="0x12"),
        lambda r: r.update(logs=r["logs"] * 100), lambda r: r.update(to="nope")])
    def test_bad_receipts(self, change):
        r = result("base.mainnet.base.org.receipt")
        change(r)
        assert M.ge_parse_receipt(r, TX) is None

    def test_contract_creation_and_failed_tx_shapes(self):
        r = result("base.mainnet.base.org.receipt")
        r.update(to=None, contractAddress="0x" + "c" * 40, status="0x0")
        p = M.ge_parse_receipt(r, TX)
        assert (p["to"], p["contract_address"], p["status"]) == ("", "0x" + "c" * 40, 0)

    def test_garbage(self):
        for junk in ([], "x", 1, {}):
            assert M.ge_parse_receipt(junk, TX) is None


# ------------------------------------------------------------------ contract: state reads

class TestBalance:
    def test_explicit_block(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.record_balance("base", WETH, N)
        assert r == {"chain": "base", "block": N, "address": WETH, "wei": WEI}
        assert direct_vm.run_validator() is True
        assert esc.reading(f"balance|base|{WETH}|{N}") == r

    def test_finalized_picks_the_agreed_height_and_reads_there(self, esc, direct_vm):
        net = base_net_finalized_at_n()
        use(direct_vm, net)
        r = esc.record_balance("base", WETH.upper().replace("0X", "0x"), -1)
        assert (r["block"], r["wei"]) == (N, WEI)
        assert (BASE[0], M.ge_rpc_body("eth_getBalance", [WETH, hex(N)])) in net.calls        # never "latest"
        assert not any('"latest"' in req for _, req in net.calls)
        assert direct_vm.run_validator() is True
        assert esc.reading(f"balance|base|{WETH}|{N}") == r

    def test_validator_further_ahead_still_agrees(self, esc, direct_vm):
        use(direct_vm, base_net_finalized_at_n())
        esc.record_balance("base", WETH, -1)
        use(direct_vm, base_net())                     # validator's finalized height is 65812908 > N
        assert direct_vm.run_validator() is True

    def test_validator_rejects_a_block_that_is_not_final_for_it(self, esc, direct_vm):
        use(direct_vm, base_net())
        esc.record_balance("base", WETH, N)
        net = base_net()
        set_fin(net, N - 1)                            # this validator only sees an older finalized block
        use(direct_vm, net)
        assert direct_vm.run_validator() is False

    def test_validator_rejects_a_stale_block_in_finalized_mode(self, esc, direct_vm):
        use(direct_vm, base_net_finalized_at_n())
        esc.record_balance("base", WETH, -1)
        net = base_net()
        set_fin(net, N + M.GE_CHAINS["base"][2] + 1)   # validator's finalized is far ahead: N is older than the lag
        use(direct_vm, net)
        assert direct_vm.run_validator() is False

    def test_validator_seeing_another_value_rejects(self, esc, direct_vm):
        use(direct_vm, base_net())
        esc.record_balance("base", WETH, N)
        net = base_net()
        for u in BASE:
            edit(net, u, ("eth_getBalance", [WETH, hex(N)]), lambda r: hex(int(r, 16) + 1))
        use(direct_vm, net)
        assert direct_vm.run_validator() is False

    def test_leader_block_must_be_the_one_asked_for(self, esc, direct_vm):
        use(direct_vm, base_net())
        esc.record_balance("base", WETH, N)
        lead = {"chain": "base", "block": N - 1, "address": WETH, "wei": WEI}
        assert direct_vm.run_validator(leader_result=lead) is False

    def test_leader_chain_must_match(self, esc, direct_vm):
        use(direct_vm, base_net())
        esc.record_balance("base", WETH, N)
        lead = {"chain": "optimism", "block": N, "address": WETH, "wei": WEI}
        assert direct_vm.run_validator(leader_result=lead) is False

    @pytest.mark.parametrize("err", ["err.base_official_429", "err.publicnode_archive_403", "err.drpc_429",
                                     "err.llamarpc_525", "err.cloudflare_eth", "err.drpc_unknown_state"])
    def test_one_endpoint_down_is_tolerated(self, esc, direct_vm, err):
        net = base_net()
        down(net, BASE[1], err)
        use(direct_vm, net)
        assert esc.record_balance("base", WETH, N)["wei"] == WEI

    def test_two_endpoints_down_is_unknown_and_nothing_stored(self, esc, direct_vm):
        net = base_net()
        down(net, BASE[0], "err.base_official_429")
        down(net, BASE[2], "err.drpc_429")
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N)
        assert esc.reading(f"balance|base|{WETH}|{N}") == {}

    def test_endpoints_disagree_is_unknown(self, esc, direct_vm):
        net = base_net()
        edit(net, BASE[2], ("eth_getBalance", [WETH, hex(N)]), lambda r: hex(int(r, 16) - 10 ** 18))
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N)

    def test_state_missing_on_one_endpoint_and_disagreeing_on_another(self, esc, direct_vm):
        net = base_net()
        down(net, BASE[0], "err.arb_official_historical_state")
        edit(net, BASE[1], ("eth_getBalance", [WETH, hex(N)]), lambda r: "0x0")
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N)

    def test_finality_unknown_is_unknown(self, esc, direct_vm):
        net = base_net()
        for u in BASE[:2]:
            net.routes.pop((u, M.ge_rpc_body("eth_getBlockByNumber", ["finalized", False])))
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N)

    def test_block_not_final_yet_is_unknown(self, esc, direct_vm):
        use(direct_vm, base_net())
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N_FIN + 1)

    def test_leader_unknown_validator_that_can_read_rejects(self, esc, direct_vm):
        net = base_net()
        down(net, BASE[0]); down(net, BASE[2])
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N)
        use(direct_vm, base_net())
        assert direct_vm.run_validator(leader_result={}) is False

    def test_leader_unknown_validator_also_unknown_agrees(self, esc, direct_vm):
        net = base_net()
        down(net, BASE[0]); down(net, BASE[2])
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_balance("base", WETH, N)
        assert direct_vm.run_validator(leader_result={}) is True

    def test_stored_reading_needs_no_network(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.record_balance("base", WETH, N)
        use(direct_vm, Net())
        assert esc.record_balance("BASE", WETH, N) == r

    @pytest.mark.parametrize("chain,addr,block,msg", [("polygon", WETH, N, "chain must be"), ("base", "0x42", N, "address must be"),
                                                      ("base", WETH, -2, "block must be"), ("base", WETH, 2 ** 63, "block must be")])
    def test_bad_arguments(self, esc, direct_vm, chain, addr, block, msg):
        use(direct_vm, base_net())
        with direct_vm.expect_revert(msg):
            esc.record_balance(chain, addr, block)


class TestOtherReads:
    def test_erc20_balance(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.record_erc20_balance("base", USDC, PAY_TO, N)
        assert r == {"chain": "base", "block": N, "token": USDC, "holder": PAY_TO,
                     "amount": int(result("base.mainnet.base.org.balance_of"), 16)}
        assert direct_vm.run_validator() is True

    def test_total_supply(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.record_total_supply("base", USDC, N)
        assert r["total_supply"] == 0xf02a236ef8d78 == 4225020380286328     # USDC on Base, 6 decimals
        assert direct_vm.run_validator() is True

    def test_not_a_uint256_is_unknown(self, esc, direct_vm):
        net = base_net()
        for u in BASE:
            edit(net, u, ("eth_call", [{"to": USDC, "data": "0x18160ddd"}, hex(N)]), lambda r: "0x")
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_total_supply("base", USDC, N)

    def test_storage_word(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.record_storage("base", USDC, SLOT, N)
        assert r["value"] == "0x0000000000000000000000002ce6311ddae708829bc0784c967b7d77d19fd779"   # the proxy's implementation
        assert r["slot"] == SLOT
        assert direct_vm.run_validator() is True

    def test_call_returns_raw_data(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.record_call("base", USDC, "0x95d89b41", N)
        raw = bytes.fromhex(r["result"][2:])
        assert raw[64:64 + int.from_bytes(raw[32:64], "big")] == b"USDC"
        assert direct_vm.run_validator() is True

    def test_reverting_call_is_unknown(self, esc, direct_vm):
        net = base_net()
        for u in BASE:
            net.on(u, "eth_call", [{"to": USDC, "data": "0x95d89b41"}, hex(N)], 200,
                   b'{"jsonrpc":"2.0","id":1,"error":{"code":3,"message":"execution reverted"}}')
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.record_call("base", USDC, "0x95d89b41", N)

    @pytest.mark.parametrize("chain,hosts,block,addr,token", [
        ("ethereum", ["mainnet.gateway.tenderly.co", "eth.api.pocket.network", "eth-mainnet.public.blastapi.io"], 26553915,
         "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"),
        ("arbitrum", ["arb1.arbitrum.io", "arbitrum-one.public.blastapi.io", "arb-one.api.pocket.network"], 529969648,
         "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "0xaf88d065e77c8cc2239327c5edb3a432268e5831"),
        ("optimism", ["mainnet.optimism.io", "optimism.drpc.org", "op.api.pocket.network"], 160376822,
         "0x4200000000000000000000000000000000000006", "0x0b2c639c533813f4aa9d7837caf62653d097ff85")])
    def test_other_chains_real_answers(self, esc, direct_vm, chain, hosts, block, addr, token):
        net = Net()
        for url in M.GE_CHAINS[chain][1]:
            h = host(url)
            fin(net, url, f"{chain}.{h}.fin")
            net.rpc(url, "eth_getBalance", [addr, hex(block)], f"{chain}.{h}.balance")
            net.rpc(url, "eth_call", [{"to": token, "data": "0x18160ddd"}, hex(block)], f"{chain}.{h}.total_supply")
            net.rpc(url, "eth_getBlockByNumber", [hex(block), False], f"{chain}.{h}.block")
        use(direct_vm, net)
        b = esc.record_balance(chain, addr, block)
        assert b["wei"] == int(result(f"{chain}.{hosts[0]}.balance"), 16) and b["block"] == block
        t = esc.record_total_supply(chain, token, block)
        assert t["total_supply"] == int(result(f"{chain}.{hosts[0]}.total_supply"), 16)
        k = esc.check_block(chain, block)
        assert k == {"chain": chain, "number": block, "final": True, "hash": result(f"{chain}.{hosts[0]}.block")["hash"]}

    def test_ethereum_with_one_rate_limited_endpoint(self, esc, direct_vm):
        net = Net()
        for url in M.GE_CHAINS["ethereum"][1]:
            fin(net, url, f"ethereum.{host(url)}.fin")
            net.rpc(url, "eth_getBalance", ["0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", hex(26553915)], f"ethereum.{host(url)}.balance")
        down(net, M.GE_CHAINS["ethereum"][1][1], "err.drpc_429")
        use(direct_vm, net)
        assert esc.record_balance("ethereum", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", 26553915)["wei"] == 0x1eb28eb1908e3ddb700d3


class TestBlock:
    def test_final_block_hash(self, esc, direct_vm):
        use(direct_vm, base_net())
        r = esc.check_block("base", N)
        assert r == {"chain": "base", "number": N, "final": True,
                     "hash": "0xa87f6d7d81f91b38f98a080e066cbacc49e028f23aebfd28b475fef04f0f35fb"}
        assert direct_vm.run_validator() is True
        assert esc.reading(f"block|base|{N}") == r

    def test_not_final_is_returned_not_stored(self, esc, direct_vm):
        use(direct_vm, base_net())
        assert esc.check_block("base", N_FIN + 5) == {"chain": "base", "number": N_FIN + 5, "final": False}
        assert esc.reading(f"block|base|{N_FIN + 5}") == {}

    def test_hash_disagreement_is_unknown(self, esc, direct_vm):
        net = base_net()
        edit(net, BASE[1], ("eth_getBlockByNumber", [hex(N), False]), lambda r: dict(r, hash="0x" + "1" * 64))
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.check_block("base", N)

    def test_a_validator_that_sees_it_final_rejects_not_final(self, esc, direct_vm):
        net = base_net()
        set_fin(net, N - 1)
        use(direct_vm, net)
        assert esc.check_block("base", N)["final"] is False
        use(direct_vm, base_net())
        assert direct_vm.run_validator() is False


# ------------------------------------------------------------------ contract: receipts and the escrow

def open_order(esc, **kw):
    a = dict(buyer=BUYER, chain="base", token=USDC, pay_to=PAY_TO, min_amount=90_000_000, payer="",
             min_block=N - 1000, refund_after="2026-12-05T00:00:00Z")
    a.update(kw)
    return esc.open_order(**a)


class TestEscrow:
    def test_settle_with_a_real_finalized_payment(self, esc, direct_vm):
        oid = open_order(esc)
        use(direct_vm, base_net())
        o = esc.settle(oid, TX)
        assert o["state"] == "released"
        assert o["payment"] == {"tx_hash": TX, "block": N, "amount": 93397741,
                                "block_hash": "0xa87f6d7d81f91b38f98a080e066cbacc49e028f23aebfd28b475fef04f0f35fb",
                                "logs_sha256": M.ge_parse_receipt(result("base.mainnet.base.org.receipt"), TX)["logs_sha256"]}
        assert direct_vm.run_validator() is True
        assert esc.order(oid)["state"] == "released"

    def test_payer_filter(self, esc, direct_vm):
        use(direct_vm, base_net())
        with direct_vm.expect_revert("pays 0, the order needs"):
            esc.settle(open_order(esc, payer=BUYER), TX)
        assert esc.settle(open_order(esc, payer=PAYER), TX)["payment"]["amount"] == 93397741

    def test_a_transaction_settles_one_order_only(self, esc, direct_vm):
        use(direct_vm, base_net())
        esc.settle(open_order(esc), TX)
        with direct_vm.expect_revert("already settled an order"):
            esc.settle(open_order(esc), TX)

    def test_amount_too_low(self, esc, direct_vm):
        use(direct_vm, base_net())
        oid = open_order(esc, min_amount=93397742)
        with direct_vm.expect_revert("pays 93397741, the order needs 93397742"):
            esc.settle(oid, TX)
        assert esc.order(oid)["state"] == "open"

    def test_older_than_min_block(self, esc, direct_vm):
        use(direct_vm, base_net())
        with direct_vm.expect_revert("older than the order's min_block"):
            esc.settle(open_order(esc, min_block=N + 1), TX)

    def test_wrong_token_or_recipient(self, esc, direct_vm):
        use(direct_vm, base_net())
        with direct_vm.expect_revert("pays 0"):
            esc.settle(open_order(esc, token=WETH), TX)
        with direct_vm.expect_revert("pays 0"):
            esc.settle(open_order(esc, pay_to=BUYER), TX)

    def test_not_final_yet_reverts_and_order_stays_open(self, esc, direct_vm):
        oid = open_order(esc)
        net = base_net()
        set_fin(net, N - 1)
        use(direct_vm, net)
        with direct_vm.expect_revert("not in a finalized block yet"):
            esc.settle(oid, TX)
        assert esc.order(oid)["state"] == "open"
        use(direct_vm, base_net())
        assert esc.settle(oid, TX)["state"] == "released"          # later, once final

    def test_unknown_transaction(self, esc, direct_vm):
        oid = open_order(esc)
        net = base_net()
        h = "0x" + "ab" * 32
        for u in BASE:
            net.rpc(u, "eth_getTransactionReceipt", [h], f"base.{host(u)}.receipt_unknown")   # publicnode answered 403 here
        use(direct_vm, net)
        with direct_vm.expect_revert("do not know that transaction"):
            esc.settle(oid, h)

    def test_failed_transaction(self, esc, direct_vm):
        oid = open_order(esc)
        net = base_net()
        for u in BASE:
            edit(net, u, ("eth_getTransactionReceipt", [TX]), lambda r: dict(r, status="0x0"))
        use(direct_vm, net)
        with direct_vm.expect_revert("failed on chain"):
            esc.settle(oid, TX)

    def test_receipt_from_a_non_canonical_block_is_unknown(self, esc, direct_vm):
        oid = open_order(esc)
        net = base_net()
        for u in BASE:
            edit(net, u, ("eth_getTransactionReceipt", [TX]), lambda r: dict(r, blockHash="0x" + "e" * 64))
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.settle(oid, TX)

    def test_receipt_disagreement_is_unknown(self, esc, direct_vm):
        oid = open_order(esc)
        net = base_net()
        edit(net, BASE[0], ("eth_getTransactionReceipt", [TX]), lambda r: dict(r, logs=r["logs"][:1]))
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.settle(oid, TX)

    def test_receipt_with_two_endpoints_rate_limited_is_unknown(self, esc, direct_vm):
        oid = open_order(esc)
        net = base_net()
        down(net, BASE[0], "err.base_official_429")
        down(net, BASE[2], "err.drpc_429")
        use(direct_vm, net)
        with direct_vm.expect_revert("did not give validators an agreed"):
            esc.settle(oid, TX)
        assert esc.order(oid)["state"] == "open"

    def test_validator_that_sees_no_receipt_rejects(self, esc, direct_vm):
        use(direct_vm, base_net())
        esc.settle(open_order(esc), TX)
        net = base_net()
        for u in BASE:
            net.rpc(u, "eth_getTransactionReceipt", [TX], "base.mainnet.base.org.receipt_unknown")
        use(direct_vm, net)
        assert direct_vm.run_validator() is False

    def test_refund_rules(self, esc, direct_vm, direct_bob):
        oid = open_order(esc)
        with direct_vm.expect_revert("refund is possible after 2026-12-05T00:00:00Z"):
            esc.refund(oid)
        set_tx_time(direct_vm, "2026-12-05T00:00:01Z")
        direct_vm.sender = direct_bob
        with direct_vm.expect_revert("only the seller"):
            esc.refund(oid)

    def test_refund_after_deadline_then_no_settle(self, esc, direct_vm, direct_alice):
        oid = open_order(esc)
        set_tx_time(direct_vm, "2026-12-05T00:00:01Z")
        direct_vm.sender = direct_alice
        assert esc.refund(oid)["state"] == "refunded"
        use(direct_vm, base_net())
        with direct_vm.expect_revert("order is refunded"):
            esc.settle(oid, TX)

    def test_locked_value_is_sent_to_the_buyer(self, esc, direct_vm):
        sent = []

        def hook(vm, request):
            if "EthSend" in request:
                sent.append(request["EthSend"])
                return {"ok": None}
            return None
        direct_vm._gl_call_hook = hook
        direct_vm.value = 5 * 10 ** 18
        oid = open_order(esc)
        direct_vm.value = 0
        assert esc.order(oid)["locked"] == 5 * 10 ** 18
        use(direct_vm, base_net())
        esc.settle(oid, TX)
        assert len(sent) == 1 and sent[0]["value"] == 5 * 10 ** 18
        assert sent[0]["address"].as_hex.lower() == BUYER and sent[0]["calldata"] == b""

    @pytest.mark.parametrize("kw,msg", [({"chain": "polygon"}, "chain must be"), ({"buyer": "0x12"}, "buyer must be"),
                                        ({"min_amount": 0}, "min_amount must be"), ({"min_block": -1}, "min_block must be"),
                                        ({"refund_after": "tomorrow"}, "refund_after must be"), ({"payer": "0x1"}, "payer must be")])
    def test_bad_orders(self, esc, direct_vm, kw, msg):
        with direct_vm.expect_revert(msg):
            open_order(esc, **kw)

    def test_bad_settle_calls(self, esc, direct_vm):
        with direct_vm.expect_revert("no such order"):
            esc.settle(99, TX)
        with direct_vm.expect_revert("tx_hash must be"):
            esc.settle(open_order(esc), TX[:-2])
