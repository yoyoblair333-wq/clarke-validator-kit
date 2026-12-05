"""Minimal reproducers for every HIGH divergence, one function each, against a running GLSim.

python3 repro.py --url http://127.0.0.1:4000/api [NAME ...]      (needs genlayer-py >= 0.19; GLSim started with
                                                                  `glsim --validators 5`, a fresh instance per run)
Each prints GLSIM: what GLSim did, and STUDIO: what studionet did with the same call on 5 Dec 2026 (the transaction
or log line is in ../data/logs/S.jsonl under the scenario label). Exit status 1 if any reproducer shows the divergence.
Names: write_noop schema_first schema_other strict_eq rollback plain_fee_message triggered fund_account not_found
       missing_methods empty_batch parse_error created_at failed_deploy_fields
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

ZERO = "0x" + "00" * 20
UNKNOWN = "0x" + "ab" * 32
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

    @gl.public.write
    def ping(self, target: str, v: str) -> None:
        gl.contract.get_at(Address(target)).emit(on="decided").set(v)
'''


class Ctx:
    def __init__(self, url):
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import localnet
        self.url = url
        self.c = create_client(chain=localnet, endpoint=url, account=create_account())

    def rpc(self, method, params, raw=None):
        data = raw if raw is not None else json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        req = urllib.request.Request(self.url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def tx(self, tx_id):
        return self.rpc("eth_getTransactionByHash", [tx_id])[1]["result"]

    def deploy(self, code=BOX, v="hi"):
        t = self.tx(self.c.deploy_contract(code=code, args=[v]))
        lr = t["consensus_data"]["leader_receipt"][0]
        return t["to_address"], t, lr["genvm_result"]["stderr"]


def show(glsim, studio, diverges):
    print("  GLSIM: " + glsim)
    print("  STUDIO: " + studio)
    print("  -> " + ("DIVERGES" if diverges else "same"))
    return diverges


def write_noop(x):
    a, _, _ = x.deploy()
    h = x.c.write_contract(address=a, function_name="set", args=["x"])
    t = x.tx(h)
    lr = t["consensus_data"]["leader_receipt"][0]
    v = x.c.read_contract(address=a, function_name="get")
    return show(f"set('x') -> {t['status']}, execution_result {lr['execution_result']}, stderr {lr['genvm_result']['stderr']!r}; get() = {v!r}",
                "T03: set('x') ACCEPTED, FINISHED_WITH_RETURN; get() = 'x' (tx 0xcaf33da7...aa62)", v != "x")


def schema_first(x):
    x.rpc("gen_getContractSchemaForCode", ["0x" + BOX.encode().hex()])
    a, t, err = x.deploy()
    return show(f"schema then deploy -> {t['status']}, to_address {a}, stderr {err!r}",
                "X02: schema then deploy -> contract deployed", a == ZERO)


def schema_other(x):
    a1, _, _ = x.deploy()
    x.rpc("gen_getContractSchemaForCode", ["0x" + BOX.replace("class Box(", "class Other(").encode().hex()])
    a2, t, err = x.deploy()
    return show(f"deploy ok ({a1 != ZERO}); schema of other code; deploy again -> to_address {a2}, stderr {err!r}",
                "studionet: schema calls do not affect deploys (X02)", a1 != ZERO and a2 == ZERO)


def strict_eq(x):
    a, _, _ = x.deploy()
    try:
        x.c.write_contract(address=a, function_name="nd", args=[])
        out = "write returned"
    except Exception as e:
        out = f"genlayer-py raised {type(e).__name__}: {str(e)[:70]}"
    v = x.c.read_contract(address=a, function_name="get")
    return show(f"strict_eq(lambda: 'nd-same') with 5 validators: {out}; get() = {v!r} (needs writes to work: see write_noop)",
                "T07: FINALIZED, MAJORITY_AGREE, get() = 'nd-same' (tx 0xc745bb33...b6be)",
                out != "write returned" or v != "nd-same")


def rollback(x):
    a, _, _ = x.deploy()
    x.c.write_contract(address=a, function_name="set", args=["y"])
    x.c.write_contract(address=a, function_name="fail_user", args=[])
    v = x.c.read_contract(address=a, function_name="get")
    return show(f"set('y'); fail_user (writes 'dirty', raises UserError); get() = {v!r}",
                "T04: FINISHED_WITH_ERROR, storage rolled back, get() = 'y'", v != "y")


def plain_fee_message(x):
    a, _, _ = x.deploy()
    fees = x.c.estimate_transaction_fees()
    h = x.c.write_contract(address=a, function_name="ping", args=[a, "msg"], fees=fees)
    t = x.tx(h)
    v = x.c.read_contract(address=a, function_name="get")
    return show(f"message-emitting write with a plain fee estimate -> {t['status']}; get() = {v!r}",
                "T08: CANCELED / NO_MAJORITY, message never delivered, value unchanged", t["status"] != "CANCELED")


def triggered(x):
    a, _, _ = x.deploy()
    h = x.c.write_contract(address=a, function_name="ping", args=[a, "m"])
    t = x.tx(h)
    return show(f"message-emitting write: triggered_transactions = {t['triggered_transactions']}",
                "T09: triggered_transactions lists the child transaction (0x8e162eca...6b09)", not t["triggered_transactions"])


def fund_account(x):
    try:
        r = x.c.fund_account(x.c.local_account.address, 10 ** 18)
        out = f"returned {r!r}"
        bad = False
    except Exception as e:
        out = f"genlayer-py raised {type(e).__name__}: {str(e)[:80]}"
        bad = True
    return show(out, "T00: sim_fundAccount returns a transaction hash; genlayer-py returns it", bad)


def not_found(x):
    bad = False
    for m, p, studio in (("eth_getTransactionByHash", [UNKNOWN], "error -32001"),
                         ("eth_getTransactionReceipt", [UNKNOWN], "no 'result' member at all"),
                         ("gen_getTransactionStatus", [UNKNOWN], "error -32001"),
                         ("gen_getContractSchema", ["0x" + "de" * 20], "error -32001")):
        _, b = x.rpc(m, p)
        got = f"error {b['error']['code']}" if "error" in b else f"result {b.get('result')!r}"
        bad |= show(f"{m}(unknown) -> {got}", f"{m}(unknown) -> {studio}", True)
    return bad


def missing_methods(x):
    bad = False
    for m, p in (("gen_getContractCode", ["0x" + "de" * 20]), ("gen_getTransactionLifecycle", [{"txId": UNKNOWN}]),
                 ("gen_estimateLatestAppealCharge", [{"txId": UNKNOWN}]), ("sim_getTransactionsForAddress", ["0x" + "de" * 20]),
                 ("sim_getConsensusContract", ["ConsensusMain"]), ("sim_cancelTransaction", [UNKNOWN, "0x" + "00" * 65]),
                 ("eth_call", [{"to": "0x" + "de" * 20, "data": "0x"}, "latest"])):
        _, b = x.rpc(m, p)
        code = (b.get("error") or {}).get("code")
        bad |= show(f"{m} -> {('error ' + str(code)) if code else 'result'}", f"{m} -> served (R22-R28)", code == -32601)
    return bad


def empty_batch(x):
    s, b = x.rpc(None, None, raw=b"[]")
    return show(f"[] -> HTTP {s} {b!r}", "R14: HTTP 400 {'error': {'code': -32600, 'message': 'Invalid Request'}}", s != 400)


def parse_error(x):
    s, b = x.rpc(None, None, raw=b"{")
    return show(f"'{{' -> HTTP {s} code {b['error']['code']}", "R11: HTTP 400 code -32700", s != 400)


def created_at(x):
    a, t, _ = x.deploy()
    time.sleep(1.2)
    t2 = x.tx(t["hash"])
    return show(f"created_at read twice: {t['created_at']} / {t2['created_at']}", "R30: created_at stable", t["created_at"] != t2["created_at"])


def failed_deploy_fields(x):
    bad_code = BOX.replace("self.v = v\n", "raise gl.vm.UserError('ctor')\n", 1)
    a, t, err = x.deploy(code=bad_code)
    return show(f"constructor raises -> {t['status']}, to_address {a}, txExecutionResultName {t.get('txExecutionResultName')!r}, "
                f"result_name {t.get('result_name')!r}",
                "T06: FINALIZED, txExecutionResultName FINISHED_WITH_ERROR, result_name MAJORITY_AGREE (tx 0x4eff2a82...0613)",
                t.get("txExecutionResultName") is None)


ALL = [write_noop, schema_first, schema_other, strict_eq, rollback, plain_fee_message, triggered, fund_account, not_found,
       missing_methods, empty_batch, parse_error, created_at, failed_deploy_fields]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("names", nargs="*")
    a = p.parse_args()
    x = Ctx(a.url)
    fns = [f for f in ALL if not a.names or f.__name__ in a.names]
    n = 0
    for f in fns:
        print(f"[{f.__name__}]")
        try:
            n += bool(f(x))
        except Exception as e:
            print(f"  ERROR running reproducer: {type(e).__name__}: {str(e)[:120]}")
    print(f"{n}/{len(fns)} reproducers show the divergence")
    sys.exit(1 if n else 0)


if __name__ == "__main__":
    main()
