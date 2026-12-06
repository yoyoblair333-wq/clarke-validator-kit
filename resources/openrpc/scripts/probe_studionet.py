#!/usr/bin/env python3
"""Read-only probe of studionet for the Studio OpenRPC document.

Sends a fixed list of read-only JSON-RPC calls (no transactions, no faucet,
no writes) to https://studio.genlayer.com/api and saves every request and
response to data/studionet-responses.json.

The call list is frozen in PREREG.md. Run with: python3 -I scripts/probe_studionet.py
"""
import datetime
import json
import os
import pathlib
import ssl
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent.parent
ENDPOINT = "https://studio.genlayer.com/api"

# Public objects created on studionet by contracts/translation-escrow in this kit
# (see contracts/translation-escrow/results/studionet/run.json).
CONTRACT = "0x88566E608c243C5EF0Fb56208A58670F8cb4486C"
TX = "0x68197c44973e4bdab14d53143ab2f7259ceb7a50428effabf3a491bdfa38f997"  # C1.create, finalized
ZERO = "0x0000000000000000000000000000000000000000"

# The storage contract used by the node reference's gen_getContractSchema example.
STORAGE_SRC = (
    '# { "Depends": "py-genlayer:test" }\n\nfrom genlayer import *\n\n\n'
    "class Storage(gl.Contract):\n    storage: str\n\n"
    "    def __init__(self, initial_storage: str):\n        self.storage = initial_storage\n\n"
    "    @gl.public.view\n    def get_storage(self) -> str:\n        return self.storage\n\n"
    "    @gl.public.write\n    def update_storage(self, new_storage: str) -> None:\n"
    "        self.storage = new_storage\n"
)

# gen_call read data: GenVM calldata {"method": name} and leader_only=false in an
# RLP list, the layout of the node reference's own read example
# (0xd8960e066d6574686f646c6765745f686176655f636f696e00).


def _uleb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _calldata_str(s):
    b = s.encode()
    return _uleb((len(b) << 3) | 4) + b  # TYPE_STR = 4


def _calldata_map(d):
    out = bytearray(_uleb((len(d) << 3) | 6))  # TYPE_MAP = 6
    for k in sorted(d):
        kb = k.encode()
        out += _uleb(len(kb)) + kb + d[k]
    return bytes(out)


def _rlp_bytes(b):
    if len(b) == 1 and b[0] < 0x80:
        return b
    if len(b) < 56:
        return bytes([0x80 + len(b)]) + b
    lb = len(b).to_bytes((len(b).bit_length() + 7) // 8, "big")
    return bytes([0xB7 + len(lb)]) + lb + b


def _rlp_list(items):
    body = b"".join(items)
    if len(body) < 56:
        return bytes([0xC0 + len(body)]) + body
    lb = len(body).to_bytes((len(body).bit_length() + 7) // 8, "big")
    return bytes([0xF7 + len(lb)]) + lb + body


def read_data(method):
    cd = _calldata_map({"method": _calldata_str(method)})
    return "0x" + _rlp_list([_rlp_bytes(cd), b"\x00"]).hex()  # leader_only=False -> 0x00


def calls():
    code_hex = "0x" + STORAGE_SRC.encode().hex()
    return [
        ("ping", []),
        ("eth_chainId", []),
        ("net_version", []),
        ("eth_blockNumber", []),
        ("eth_gasPrice", []),
        ("eth_maxPriorityFeePerGas", []),
        ("eth_syncing", []),
        ("eth_getBalance", [CONTRACT, "latest"]),
        ("eth_getTransactionCount", [CONTRACT, "latest"]),
        ("eth_getCode", [CONTRACT, "latest"]),
        ("eth_getBlockByNumber", ["latest", False]),
        ("sim_getFeeConfig", []),
        ("sim_getFinalityWindowTime", []),
        ("sim_countValidators", []),
        ("gen_getContractCode", [CONTRACT]),
        ("gen_getContractSchema", [CONTRACT]),
        ("gen_getContractNonce", [CONTRACT]),
        ("gen_getContractSchemaForCode", [code_hex]),
        ("gen_call", [{"type": "read", "from": ZERO, "to": CONTRACT,
                       "data": read_data("get_job_count"),
                       "transaction_hash_variant": "latest-nonfinal"}]),
        ("gen_getTransactionStatus", [TX]),
        ("gen_getTransactionStatus", [{"txId": TX}]),
        ("gen_getTransactionStatusDetails", [TX]),
        ("gen_getTransactionLifecycle", [{"txId": TX}]),
        ("gen_estimateLatestAppealCharge", [{"txId": TX}]),
        ("gen_getStudioTransactionByHash", [TX, False]),
        ("eth_getTransactionByHash", [TX]),
        ("sim_lintContract", [STORAGE_SRC, "storage.py"]),
        # Methods the node reference documents or an SDK calls, sent to Studio
        # to record how Studio answers a method it does not register.
        ("gen_dbg_traceTransaction", [{"txID": TX, "round": 0}]),
        ("gen_getTransactionReceipt", [{"txId": TX}]),
        ("gen_syncing", []),
    ]


def main():
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or None)
    out = []
    for i, (method, params) in enumerate(calls(), 1):
        req = {"jsonrpc": "2.0", "method": method, "params": params, "id": i}
        body = json.dumps(req).encode()
        r = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json"})
        t = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            with urllib.request.urlopen(r, timeout=60, context=ctx) as resp:
                status, text = resp.status, resp.read().decode()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode()
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = {"_unparsed": text[:2000]}
        out.append({"n": i, "at": t, "http_status": status, "request": req, "response": parsed})
        print(i, method, status, ("error" if "error" in parsed else "ok"))
        time.sleep(0.3)
    doc = {"endpoint": ENDPOINT, "calls": len(out), "transactions_sent": 0, "exchanges": out}
    (HERE / "data" / "studionet-responses.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
