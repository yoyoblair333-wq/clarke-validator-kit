#!/usr/bin/env python3
"""Local EVM simulation of the ERC-8004 side, on a throw-away anvil chain (chain id 31337 only).

    python relayer/evm_sim.py RELAYS.json OUT.json

No public testnet: erc-8004/erc-8004-contracts lists Identity and Reputation Registry addresses on
Sepolia, Base Sepolia and other testnets but no Validation Registry address (data/sources/), so there
is no public Validation Registry to submit to. This script deploys the Foundry-built
evm/src/ValidationRegistry.sol (the reference logic) and MockIdentityRegistry.sol, mints the agents,
files each validationRequest as the agent owner, then sends each relayed validationResponse calldata
byte for byte from the validator address, and reads everything back.

RELAYS.json: {"cases": [{"id", "agent_id", "request_file", "request_hash", "relay": <relay.build output>}]}
Uses anvil's unlocked dev accounts through eth_sendTransaction: no private key is handled here.
Dev #0 deploys, dev #1 is the validator, dev #2 owns the agents, dev #3 is an outsider.
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import abienc  # noqa: E402
import relay  # noqa: E402
from eth_hash.auto import keccak  # noqa: E402

FOUNDRY = os.path.expanduser("~/.foundry/bin")
CHAIN_ID = 31337
RESP_EVENT = "ValidationResponse(address,uint256,bytes32,uint8,string,bytes32,string)"
REQ_EVENT = "ValidationRequest(address,uint256,string,bytes32)"
STATUS_SIG = "getValidationStatus(bytes32)"
STATUS_OUT = ["address", "uint256", "uint8", "bytes32", "string", "uint256"]
SUMMARY_SIG = "getSummary(uint256,address[],string)"


def tool(name):
    p = shutil.which(name) or os.path.join(FOUNDRY, name)
    if not os.path.exists(p):
        raise FileNotFoundError(name)
    return p


class Chain:
    def __init__(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.proc = subprocess.Popen([tool("anvil"), "--port", str(self.port), "--chain-id", str(CHAIN_ID),
                                      "--silent", "--timestamp", "1796428800"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.url = "http://127.0.0.1:%d" % self.port
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(100):
            try:
                self.rpc("eth_chainId", [])
                break
            except Exception:
                time.sleep(0.1)
        if int(self.rpc("eth_chainId", []), 16) != CHAIN_ID:
            self.close()
            raise SystemExit("refusing: not a local 31337 chain")
        self.dev = self.rpc("eth_accounts", [])[:4]
        self.rpc("anvil_setBlockTimestampInterval", [12])      # deterministic block times -> repeatable output

    def close(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)

    def rpc(self, method, params):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json"})
        j = json.loads(self.opener.open(req, timeout=30).read())
        if "error" in j:
            raise RuntimeError(json.dumps(j["error"])[:400])
        return j["result"]

    def send(self, frm, to, data: bytes):
        tx = {"from": frm, "data": "0x" + data.hex(), "gas": hex(3_000_000)}
        if to:
            tx["to"] = to
        h = self.rpc("eth_sendTransaction", [tx])
        for _ in range(200):
            r = self.rpc("eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.05)
        raise RuntimeError("no receipt for " + h)

    def call(self, frm, to, data: bytes) -> bytes:
        return bytes.fromhex(self.rpc("eth_call", [{"from": frm, "to": to, "data": "0x" + data.hex()}, "latest"])[2:])

    def revert_reason(self, frm, to, data: bytes) -> str:
        try:
            self.call(frm, to, data)
            return ""
        except RuntimeError as e:
            err = json.loads(str(e)) if str(e).startswith("{") else {"message": str(e)}
            d = err.get("data")
            if isinstance(d, str) and d.startswith("0x08c379a0"):
                return abienc.decode(["string"], bytes.fromhex(d[10:]))[0]
            return err.get("message", "")


def artifact(name):
    p = os.path.join(ROOT, "evm", "out", name + ".sol", name + ".json")
    if not os.path.exists(p):
        subprocess.run([tool("forge"), "build", "--root", os.path.join(ROOT, "evm")], check=True,
                       capture_output=True)
    return bytes.fromhex(json.load(open(p))["bytecode"]["object"][2:])


def run(relays: dict) -> dict:
    c = Chain()
    try:
        deployer, validator, owner, outsider = c.dev
        r = c.send(deployer, None, artifact("MockIdentityRegistry"))
        identity = r["contractAddress"]
        r = c.send(deployer, None, artifact("ValidationRegistry") + abienc.encode(["address"], [identity]))
        registry = r["contractAddress"]
        out = {"chain_id": CHAIN_ID, "anvil_timestamp_start": 1796428800, "identity_registry": identity,
               "validation_registry": registry, "validator": validator, "agent_owner": owner,
               "cases": [], "probes": [], "summaries": []}
        agents = sorted({x["agent_id"] for x in relays["cases"]})
        for a in agents:
            c.send(deployer, identity, abienc.calldata("mint(address,uint256)", [owner, a]))
        for x in relays["cases"]:
            req = open(os.path.join(ROOT, x["request_file"]), "rb").read()
            uri = "data:application/json;base64," + base64.b64encode(req).decode()
            rq = c.send(owner, registry, relay.request_calldata(validator, x["agent_id"], uri, x["request_hash"]))
            data = bytes.fromhex(x["relay"]["data"][2:])
            rs = c.send(validator, registry, data)
            log = next(l for l in rs["logs"] if l["topics"][0] == abienc.event_topic(RESP_EVENT))
            ev = abienc.decode(["uint8", "string", "bytes32", "string"], bytes.fromhex(log["data"][2:]))
            st = abienc.decode(STATUS_OUT, c.call(outsider, registry,
                                                  abienc.calldata(STATUS_SIG, [x["request_hash"]])))
            out["cases"].append({
                "id": x["id"], "agent_id": x["agent_id"], "request_hash": x["request_hash"],
                "request_uri_keccak_ok": "0x" + keccak(base64.b64decode(uri.split(",", 1)[1])).hex() == x["request_hash"],
                "request_tx": {"hash": rq["transactionHash"], "status": rq["status"],
                               "logs": [{"topics": l["topics"], "data": l["data"]} for l in rq["logs"]]},
                "response_tx": {"hash": rs["transactionHash"], "status": rs["status"], "from": rs["from"],
                                "to": rs["to"], "input": x["relay"]["data"], "gasUsed": rs["gasUsed"],
                                "logs": [{"address": l["address"], "topics": l["topics"], "data": l["data"]}
                                         for l in rs["logs"]]},
                "event_decoded": {"response": ev[0], "responseURI": ev[1], "responseHash": ev[2], "tag": ev[3]},
                "status_read": {"validatorAddress": st[0], "agentId": st[1], "response": st[2],
                                "responseHash": st[3], "tag": st[4], "lastUpdate": st[5]},
            })
        # Negative probes, as eth_call (nothing changes state).
        x = relays["cases"][0]
        data = bytes.fromhex(x["relay"]["data"][2:])
        rh = x["request_hash"]
        a = x["relay"]["args"]
        probes = [
            ("outsider sends the relayed calldata", outsider, data, "not validator"),
            ("agent owner sends the relayed calldata", owner, data, "not validator"),
            ("response 101", validator, abienc.calldata(relay.RESPONSE_SIG, [rh, 101, a["responseURI"], a["responseHash"], a["tag"]]), "resp>100"),
            ("response for an unrequested hash", validator, abienc.calldata(relay.RESPONSE_SIG, ["0x" + "ee" * 32, 50, "", "0x" + "00" * 32, ""]), "unknown"),
            ("second validationRequest for the same hash", owner, relay.request_calldata(validator, x["agent_id"], "data:,", rh), "exists"),
            ("validationRequest by a non-owner", outsider, relay.request_calldata(validator, x["agent_id"], "data:,", "0x" + "dd" * 32), "Not authorized"),
        ]
        for name, frm, d, want in probes:
            got = c.revert_reason(frm, registry, d)
            out["probes"].append({"probe": name, "from": frm, "expected": want, "reverted_with": got, "ok": got == want})
        for a in agents:
            tags = sorted({y["relay"]["args"]["tag"] for y in relays["cases"] if y["agent_id"] == a})
            for t in tags + [""]:
                cnt, avg = abienc.decode(["uint64", "uint8"], c.call(outsider, registry,
                                         abienc.calldata(SUMMARY_SIG, [a, [validator], t])))
                out["summaries"].append({"agent_id": a, "validators": [validator], "tag": t, "count": cnt, "average": avg})
        out["agent_validations"] = {str(a): list(abienc.decode(["bytes32[]"], c.call(outsider, registry,
                                    abienc.calldata("getAgentValidations(uint256)", [a])))[0]) for a in agents}
        return out
    finally:
        c.close()


if __name__ == "__main__":
    relays = json.load(open(sys.argv[1]))
    res = run(relays)
    with open(sys.argv[2], "w") as f:
        json.dump(res, f, indent=1)
    bad = [p for p in res["probes"] if not p["ok"]]
    print("sim: %d responses recorded, %d/%d probes reverted as expected" %
          (len(res["cases"]), len(res["probes"]) - len(bad), len(res["probes"])))
    sys.exit(1 if bad else 0)
