"""Raw JSON-RPC (R*) and genlayer-py 0.20.0rc1 (T*) scenarios against one arm, through the recording proxy.

venv/bin/python -I harness/run_py.py --arm G|S|G2 --proxy http://127.0.0.1:PORT --out data/results/ARM_py.json [--raw-only]

Arm G/G2 use genlayer-py's `localnet` chain, arm S its `studionet` chain (as the docs tell users). The test key
comes from GLKIT_KEYS (default ~/.config/glkit/keys.json), role "glsim-conformance"; it is created there if missing
and never printed. Every exchange is logged by the proxy under the scenario label set here.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_py_lib import ROOT, UNKNOWN_HASH, Runner, load_key  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    p.add_argument("--proxy", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--raw-only", action="store_true")
    a = p.parse_args()
    R = Runner(a)

    from eth_utils import to_checksum_address
    from genlayer_py import create_account, create_client
    from genlayer_py.abi import calldata
    from genlayer_py.abi.transactions import serialize
    from genlayer_py.chains import localnet, studionet

    chain = studionet if a.arm == "S" else localnet
    flavour = "v02" if a.arm == "S" else "v03"
    box = open(os.path.join(ROOT, f"contracts/box_{flavour}.py")).read()
    bad = open(os.path.join(ROOT, f"contracts/badctor_{flavour}.py")).read()
    broken = open(os.path.join(ROOT, f"contracts/syntax_error_{flavour}.py")).read()
    fresh = to_checksum_address("0x" + "c0de36" + "00" * 17)
    nobody = to_checksum_address("0x" + "de" * 20)
    consensus = chain.consensus_main_contract["address"] if chain.consensus_main_contract else nobody
    R.out["chain"] = chain.name if hasattr(chain, "name") else str(chain.id)
    R.out["flavour"] = flavour

    def read_req(to, method, args=None):
        return {"type": "read", "to": to, "from": fresh,
                "data": serialize([calldata.encode({"method": method, "args": args or []}), b"\x00"]),
                "transaction_hash_variant": "latest-nonfinal"}

    def raw_pass(suffix):
        R.rpc("R01" + suffix, "eth_chainId", [])
        R.rpc("R02" + suffix, "eth_getBalance", [fresh, "latest"])
        R.rpc("R03" + suffix, "net_version", [])
        R.rpc("R04" + suffix, "eth_blockNumber", [])
        R.rpc("R05" + suffix, "eth_gasPrice", [])
        R.rpc("R06" + suffix, "eth_estimateGas", [{}])
        R.rpc("R07" + suffix, "eth_getTransactionCount", [fresh, "latest"])
        R.rpc("R08" + suffix, "eth_getBlockByNumber", ["latest", False])
        R.rpc("R09" + suffix, "sim_getFeeConfig", [])
        R.rpc("R10" + suffix, "glc_noSuchMethod", [])
        R.raw("R11" + suffix, "{")
        R.raw("R12" + suffix, {"id": 1, "method": "eth_chainId", "params": []})
        R.raw("R13" + suffix, [{"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []},
                               {"jsonrpc": "2.0", "id": 2, "method": "eth_blockNumber", "params": []}])
        R.raw("R14" + suffix, [])
        R.rpc("R15" + suffix, "eth_getTransactionByHash", [UNKNOWN_HASH])
        R.rpc("R16" + suffix, "eth_getTransactionReceipt", [UNKNOWN_HASH])
        R.rpc("R17" + suffix, "gen_getTransactionStatus", [UNKNOWN_HASH])
        R.rpc("R18" + suffix, "gen_getContractSchema", [nobody])
        R.rpc("R19" + suffix, "gen_getContractSchemaForCode", ["0x" + box.encode().hex()])
        R.rpc("R20" + suffix, "gen_getContractSchemaForCode", ["0x" + broken.encode().hex()])
        R.rpc("R21" + suffix, "gen_call", [read_req(nobody, "get")])
        R.rpc("R25" + suffix, "sim_getTransactionsForAddress", [fresh])
        R.rpc("R26" + suffix, "sim_getConsensusContract", ["ConsensusMain"])
        R.rpc("R27" + suffix, "eth_call", [{"to": consensus, "data": "0x"}, "latest"])
        R.rpc("R28" + suffix, "sim_cancelTransaction", [UNKNOWN_HASH, "0x" + "00" * 65])

    if a.raw_only:
        print("raw pass 1 (raw only)", flush=True)
        raw_pass("")
        R.out["raw_pass1_done"] = time.time()
        R.save()
        return

    acct = create_account(load_key())
    client = create_client(chain=chain, endpoint=a.proxy + "/", account=acct)
    R.out["sender"] = acct.address
    R.sdk("setup:fund", lambda: client.fund_account(acct.address, 10 ** 20))
    fees = R.sdk("setup:fee_estimate", lambda: client.estimate_transaction_fees())
    wu = "decided"
    interval = R.poll * 1000

    def tx_reads(sc, h):
        """Wait for h, then read tx (and receipt by EVM hash from the proxy log) under sc labels."""
        R.wait(sc + ":wait", h)
        R.rpc(sc + ":tx", "eth_getTransactionByHash", [h])
        evm = evm_hash_for(sc)
        if evm:
            R.rpc(sc + ":receipt", "eth_getTransactionReceipt", [evm])
        R.rpc(sc + ":status", "gen_getTransactionStatus", [h])

    logpath = os.path.join(ROOT, "data/logs", f"{a.arm}.jsonl")

    def evm_hash_for(sc):
        res = None
        for line in open(logpath):
            r = json.loads(line)
            if r["label"].startswith(sc + ":") and isinstance(r["request"], dict) and r["request"].get("method") == "eth_sendRawTransaction":
                res = (r["response"] or {}).get("result")
        return res

    def signed_raw_for(sc):
        res = None
        for line in open(logpath):
            r = json.loads(line)
            if r["label"].startswith(sc + ":") and isinstance(r["request"], dict) and r["request"].get("method") == "eth_sendRawTransaction":
                res = r["request"]["params"][0]
        return res

    # T01 deploy
    h = R.sdk("T01:sdk", lambda: client.deploy_contract(code=box, args=["hi"], fees=fees))
    tx = {}
    if h:
        tx = R.wait("T01:wait", h)
        R.sdk("T01:sdk_wait", lambda: client.wait_for_transaction_receipt(transaction_hash=h, wait_until=wu, interval=interval, retries=60))
        R.rpc("T01:tx", "eth_getTransactionByHash", [h])
        evm = evm_hash_for("T01")
        if evm:
            R.rpc("T01:receipt", "eth_getTransactionReceipt", [evm])
    zero = "0x" + "00" * 20
    addr = to_checksum_address(tx["to_address"]) if tx.get("to_address") and tx["to_address"].lower() != zero else None
    R.out["box"], R.out["box_deploy"] = addr, h
    R.save()
    # Amendment A1: raw pass 1 runs after the first deploy (a schema-for-code call before the first deploy
    # of the same code breaks that deploy on GLSim; see X02).
    print("raw pass 1", flush=True)
    raw_pass("")
    R.out["raw_pass1_done"] = time.time()
    R.save()
    if not addr:
        print("deploy failed; stopping", flush=True)
        return
    # raw scenarios that need the Box
    R.rpc("R22", "gen_getContractCode", [addr])
    R.rpc("R23", "gen_getTransactionLifecycle", [{"txId": h}])
    R.rpc("R24", "gen_estimateLatestAppealCharge", [{"txId": h}])
    R.rpc("R29", "gen_getTransactionStatus", [h])
    R.rpc("R30#1", "eth_getTransactionByHash", [h])
    time.sleep(3)
    R.rpc("R30#2", "eth_getTransactionByHash", [h])
    # T02 read (NC3)
    R.sdk("T02:sdk", lambda: client.read_contract(address=addr, function_name="get"))

    def write(sc, method, args=None, f=None, read_after=True):
        hh = R.sdk(sc + ":sdk", lambda: client.write_contract(address=addr, function_name=method, args=args or [], fees=f or fees))
        if hh:
            tx_reads(sc, hh)
            if read_after:
                R.sdk(sc + ":read", lambda: client.read_contract(address=addr, function_name="get"))
        return hh

    h3 = write("T03", "set", ["x"])
    write("T04", "fail_user")
    write("T05", "fail_py")
    hb = R.sdk("T06:sdk", lambda: client.deploy_contract(code=bad, args=["x"], fees=fees))
    if hb:
        tx_reads("T06", hb)
    write("T07", "nd")
    write("T08", "ping", [addr, "msg"])
    wf = R.sdk("T09:estimate", lambda: client.estimate_transaction_fees_for_write(address=addr, function_name="ping", args=[addr, "msg2"]))
    h9 = write("T09", "ping", [addr, "msg2"], f=wf) if wf else None
    if a.arm == "S" and (h9 or True):
        # messages are separate transactions; give them one more poll window before reading children
        time.sleep(R.poll)
        R.rpc("T08:tx_late", "eth_getTransactionByHash", [R.out["sdk"].get("T08:sdk", {}).get("value")])
        if h9:
            R.rpc("T09:tx_late", "eth_getTransactionByHash", [h9])
        R.sdk("T09:read_late", lambda: client.read_contract(address=addr, function_name="get"))
    elif h9:
        R.rpc("T09:tx_late", "eth_getTransactionByHash", [h9])
        R.rpc("T08:tx_late", "eth_getTransactionByHash", [R.out["sdk"].get("T08:sdk", {}).get("value")])
        R.sdk("T09:read_late", lambda: client.read_contract(address=addr, function_name="get"))
    R.sdk("T10:sdk", lambda: client.simulate_write_contract(address=addr, function_name="set", args=["y"]))
    R.sdk("T11:sdk", lambda: client.estimate_transaction_fees_for_write(address=addr, function_name="set", args=["y"]))
    raw3 = signed_raw_for("T03")
    if raw3:
        R.rpc("T13", "eth_sendRawTransaction", [raw3])
    if h3:
        R.sdk("T14:sdk", lambda: client.get_transaction(transaction_hash=h3))
    R.sdk("T15:sdk", lambda: client.read_contract(address=addr, function_name="nope"))
    write("T16", "set", [], read_after=True)
    R.rpc("T12", "eth_getTransactionCount", [acct.address, "latest"])
    # NC4 repeat for arm S (and the same second pass on G for symmetry)
    gap = 30 - (time.time() - R.out["raw_pass1_done"])
    if gap > 0:
        time.sleep(gap)
    print("raw pass 2", flush=True)
    raw_pass("#2")
    R.out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    R.save()


main()
