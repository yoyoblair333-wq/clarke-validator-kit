"""GLSim vs GenLayer Studio conformance tests, written for genlayer-testing-suite's tests/glsim/.

Each test states what GenLayer Studio (studionet, 5 Dec 2026) answered to the same request, recorded in
research/glsim-conformance/data/logs/S.jsonl, and asserts that GLSim answers the same way. On genlayer-testing-suite
aa8f27f every test marked GAP fails; with patches/glsim-engine.patch applied, the three ENGINE tests pass.

Unlike tests/glsim/test_rpc_compat.py, these tests drive GLSim with the real SDK (genlayer-py >= 0.19), so the
calldata, signing and receipt handling are the ones applications use.

Run from a genlayer-testing-suite checkout:  pytest tests/glsim/test_glsim_studio_conformance.py -v
"""

import json
import socket
import threading
import time
import urllib.request
from pathlib import Path

import pytest

BOX = '''# { "Depends": "py-genlayer:latest" }
import genlayer as gl
from genlayer import *


class Box(gl.contract.Contract):
    v: str

    def __init__(self, v: str):
        self.v = v

    @gl.public.view
    def get(self) -> str:
        return self.v

    @gl.public.write
    def set(self, v: str) -> None:
        self.v = v

    @gl.public.write
    def fail_user(self) -> None:
        self.v = "dirty"
        raise gl.vm.UserError("conformance-user-error")

    @gl.public.write
    def nd(self) -> None:
        self.v = gl.eq_principle.strict_eq(lambda: "nd-same")
'''
OTHER = BOX.replace("class Box(", "class Other(")
UNKNOWN = "0x" + "ab" * 32
ZERO = "0x" + "00" * 20


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def glsim_url():
    """A fresh GLSim server on a free port, with 5 validators as the docs recommend."""
    import uvicorn

    from glsim.server import create_app

    port = _free_port()
    app = create_app(num_validators=5, llm_provider=None, use_browser=False)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/api"
    server.should_exit = True
    t.join(timeout=10)


def _rpc(url, method, params, raw=None):
    data = raw if raw is not None else json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _client(url):
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import localnet

    return create_client(chain=localnet, endpoint=url, account=create_account())


def _require_writes(client, address):
    """These tests are only meaningful once SDK writes reach the contract (see test_sdk_write_changes_state)."""
    client.write_contract(address=address, function_name="set", args=["y"])
    assert client.read_contract(address=address, function_name="get") == "y", "SDK writes do not reach the contract"


def _deploy(client, url, code=BOX):
    tx_id = client.deploy_contract(code=code, args=["hi"])
    _, body = _rpc(url, "eth_getTransactionByHash", [tx_id])
    return body["result"]


# --------------------------------------------------------------------------------- ENGINE (fixed by the patch)


def test_sdk_write_changes_state(glsim_url):
    """ENGINE. Studio: set('x') then get() returns 'x' (tx 0xcaf33da7…aa62). GLSim aa8f27f: the write is FINALIZED
    with execution_result ERROR 'No method in calldata' and get() still returns 'hi', because the SDKs put the method
    name under the empty calldata key and glsim/engine.py:486 reads only "method"."""
    c = _client(glsim_url)
    tx = _deploy(c, glsim_url)
    c.write_contract(address=tx["to_address"], function_name="set", args=["x"])
    assert c.read_contract(address=tx["to_address"], function_name="get") == "x"


def test_schema_for_code_before_first_deploy_keeps_deploy_working(glsim_url):
    """ENGINE. Studio: gen_getContractSchemaForCode then deploying the same code works (X02, studionet arm).
    GLSim aa8f27f: the deploy is FINALIZED with to_address zero and stderr "'Box' object has no attribute '__type_desc__'"."""
    c = _client(glsim_url)
    _rpc(glsim_url, "gen_getContractSchemaForCode", ["0x" + BOX.encode().hex()])
    tx = _deploy(c, glsim_url)
    assert tx["to_address"] != ZERO


def test_schema_for_other_code_keeps_redeploy_working(glsim_url):
    """ENGINE. Deploy Box, ask for the schema of a different contract, deploy Box again. GLSim aa8f27f: the second
    deploy fails as above, because the schema helper leaves a throwaway VMContext that removes the SDK from sys.path."""
    c = _client(glsim_url)
    assert _deploy(c, glsim_url)["to_address"] != ZERO
    _rpc(glsim_url, "gen_getContractSchemaForCode", ["0x" + OTHER.encode().hex()])
    assert _deploy(c, glsim_url)["to_address"] != ZERO


# --------------------------------------------------------------------------------- GAP (behaviour differs from Studio)


def test_strict_eq_write_agrees_with_five_validators(glsim_url):
    """GAP. Studio: strict_eq on a constant is FINALIZED / MAJORITY_AGREE (tx 0xc745bb33…b6be). GLSim with 5
    validators: every validator raises "unknown result code 14", the write is UNDETERMINED and genlayer-py raises
    'Transaction reverted' (needs the ENGINE patch to reach the contract at all)."""
    c = _client(glsim_url)
    tx = _deploy(c, glsim_url)
    _require_writes(c, tx["to_address"])
    c.write_contract(address=tx["to_address"], function_name="nd", args=[])
    assert c.read_contract(address=tx["to_address"], function_name="get") == "nd-same"


def test_failed_write_rolls_back_storage(glsim_url):
    """GAP. Studio: fail_user writes 'dirty' then raises UserError; get() afterwards still returns the old value
    (T04, tx 0x… in data/logs/S.jsonl). GLSim keeps 'dirty' (the Direct Mode rollback gap, research/direct-mode-fidelity R01)."""
    c = _client(glsim_url)
    tx = _deploy(c, glsim_url)
    _require_writes(c, tx["to_address"])
    c.write_contract(address=tx["to_address"], function_name="fail_user", args=[])
    assert c.read_contract(address=tx["to_address"], function_name="get") == "y"


def test_failed_deploy_has_no_contract_address_and_is_not_finalized_success(glsim_url):
    """GAP. A deploy whose constructor raises: Studio reports txExecutionResultName FINISHED_WITH_ERROR and
    result_name MAJORITY_AGREE (tx 0x4eff2a82…0613). GLSim returns neither field, so an SDK reading them gets None."""
    c = _client(glsim_url)
    bad = BOX.replace("self.v = v\n", "raise gl.vm.UserError('ctor')\n", 1)
    tx = _deploy(c, glsim_url, code=bad)
    assert tx.get("txExecutionResultName") == "FINISHED_WITH_ERROR"


def test_fund_account_returns_transaction_hash(glsim_url):
    """GAP. Studio: sim_fundAccount returns a transaction hash and genlayer-py's fund_account returns it.
    GLSim returns {'balance': …} and genlayer-py raises 'Cannot convert … to bytes'."""
    c = _client(glsim_url)
    c.fund_account(c.local_account.address, 10**18)


def test_unknown_transaction_is_not_found_error(glsim_url):
    """GAP. Studio: eth_getTransactionByHash of an unknown hash is error -32001 'Transaction … not found'. GLSim: null."""
    _, body = _rpc(glsim_url, "eth_getTransactionByHash", [UNKNOWN])
    assert body.get("error", {}).get("code") == -32001


@pytest.mark.parametrize("method,params", [
    ("gen_getTransactionStatus", [UNKNOWN]),
    ("gen_getContractSchema", ["0x" + "de" * 20]),
])
def test_not_found_uses_studio_error_code(glsim_url, method, params):
    """GAP. Studio answers 'not found' with -32001 (NotFoundError). GLSim uses -32000."""
    _, body = _rpc(glsim_url, method, params)
    assert body["error"]["code"] == -32001


@pytest.mark.parametrize("method,params", [
    ("gen_getContractCode", ["0x" + "de" * 20]),
    ("gen_getTransactionLifecycle", [{"txId": UNKNOWN}]),
    ("gen_estimateLatestAppealCharge", [{"txId": UNKNOWN}]),
    ("sim_getTransactionsForAddress", ["0x" + "de" * 20]),
    ("sim_getConsensusContract", ["ConsensusMain"]),
    ("sim_cancelTransaction", [UNKNOWN, "0x" + "00" * 65]),
    ("eth_call", [{"to": "0x" + "de" * 20, "data": "0x"}, "latest"]),
])
def test_sdk_called_methods_are_registered(glsim_url, method, params):
    """GAP. Each method is called by genlayer-js 2.2.0 or genlayer-py 0.20 (data/method_inventory.json) and served by
    Studio. GLSim answers -32601 Method not found."""
    _, body = _rpc(glsim_url, method, params)
    assert body.get("error", {}).get("code") != -32601


def test_empty_batch_is_invalid_request(glsim_url):
    """GAP. Studio: HTTP 400 with error -32600 'Invalid Request' (JSON-RPC 2.0 section 6). GLSim: HTTP 200 and []."""
    status, body = _rpc(glsim_url, None, None, raw=b"[]")
    assert status == 400 and body["error"]["code"] == -32600


def test_transaction_created_at_is_stable(glsim_url):
    """GAP. Studio: created_at is the time the transaction was created. GLSim builds it at read time
    (glsim/server.py:780-782), so two reads of the same transaction disagree."""
    c = _client(glsim_url)
    tx = _deploy(c, glsim_url)
    time.sleep(1.1)
    _, again = _rpc(glsim_url, "eth_getTransactionByHash", [tx["hash"]])
    assert again["result"]["created_at"] == tx["created_at"]


def test_message_emitting_write_lists_triggered_transaction(glsim_url):
    """GAP. Studio: a write that emits a message lists the child in triggered_transactions (tx 0x… T09).
    GLSim only materialises deploy children (glsim/server.py:1213-1218)."""
    c = _client(glsim_url)
    code = BOX + '''
    @gl.public.write
    def ping(self, target: str, v: str) -> None:
        gl.contract.get_at(Address(target)).emit(on="decided").set(v)
'''
    tx = _deploy(c, glsim_url, code=code)
    tx_id = c.write_contract(address=tx["to_address"], function_name="ping", args=[tx["to_address"], "m"])
    _, body = _rpc(glsim_url, "eth_getTransactionByHash", [tx_id])
    assert body["result"]["triggered_transactions"]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([str(Path(__file__)), "-v"]))
