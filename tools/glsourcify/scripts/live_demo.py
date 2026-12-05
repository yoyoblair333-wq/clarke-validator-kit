"""S5: live demonstrations on GenLayer Studionet (PREREG.md L1-L4). Resumable: finished steps are kept.

Needs genlayer-py 0.19.2 (to sign and send transactions) and eth-account; all reads and every verdict use
glsourcify's own standard-library code. Test keys come from GLKIT_KEYS (default ~/.config/glkit/keys.json),
role "glsourcify-deployer"; a key is created there if missing. Keys are never printed or written elsewhere.

venv/bin/python -I scripts/live_demo.py [--out data/live/live_run.json]
"""
import base64
import json
import os
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from glsourcify import core  # noqa: E402
from glsourcify.canon import gs_canon  # noqa: E402

RPC = core.STUDIONET
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
OUT = os.path.join(ROOT, sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "data/live/live_run.json")
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
CLAIMS = {"C01": "contracts/demo_target.py", "C02": "cases/files/C02.claimed.bin", "C11": "cases/files/C11.claimed.bin",
          "C19": "cases/files/C19.claimed.bin", "C28": "cases/files/C28.claimed.bin"}
EXPECT = {"C01": ("EXACT", None), "C02": ("EQUIVALENT", None), "C11": ("NO_MATCH", "HEADER_DIFFERS"),
          "C19": ("NO_MATCH", "BODY_DIFFERS"), "C28": ("NO_MATCH", "BODY_DIFFERS")}
MISSING = "0x000000000000000000000000000000000000dEaD"  # EIP-55 form; no contract there


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read(rel):
    return open(os.path.join(ROOT, rel), "rb").read()


def load_key(role):
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        json.dump(keys, open(tmp, "w"))
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def tx_info(h):
    t = core.rpc(RPC, "eth_getTransactionByHash", [h]) or {}
    return {"status": t.get("status"), "result_name": t.get("result_name"), "exec": t.get("txExecutionResultName"),
            "to": t.get("to_address"), "type": t.get("type"), "leader_only": t.get("leader_only")}


def wait(h, limit=900):
    t0 = time.time()
    while True:
        time.sleep(5)
        s = tx_info(h)
        if s["status"] in DONE or time.time() - t0 > limit:
            s["waited_s"] = round(time.time() - t0)
            return s


def main():
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    from eth_account import Account
    from eth_account.messages import encode_defunct
    from web3 import Web3

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    run = json.load(open(OUT)) if os.path.exists(OUT) else {"network": "studionet", "rpc": RPC, "steps": {}}
    S = run["steps"]

    def save():
        with open(OUT, "w") as f:
            json.dump(run, f, indent=1, sort_keys=True)
            f.write("\n")

    key = load_key("glsourcify-deployer")
    acct = create_account(key)
    client = create_client(chain=studionet, account=acct)
    run["deployer"] = acct.address
    run["chain_id"] = int(core.rpc(RPC, "eth_chainId", []), 16)

    def send(step, fn):
        if step in S and S[step].get("receipt", {}).get("status") in DONE:
            return S[step]
        h = None
        for i in range(5):
            try:
                h = fn()
                break
            except Exception as e:
                print(f"  retry {step}: {str(e)[:160]}", flush=True)
                time.sleep(15 * (i + 1))
        if h is None:
            raise RuntimeError(step)
        h = h if isinstance(h, str) else "0x" + bytes(h).hex()
        S[step] = {"tx": h, "sent_at": now()}
        save()
        S[step]["receipt"] = wait(h)
        S[step]["done_at"] = now()
        save()
        print(f"{step}: {h} {S[step]['receipt']['status']} {S[step]['receipt']['result_name']} {S[step]['receipt']['exec']}", flush=True)
        return S[step]

    fees = lambda: client.estimate_transaction_fees()  # noqa: E731

    if "fund" not in S:
        try:
            client.fund_account(acct.address, 10 ** 20)
            S["fund"] = {"ok": True, "at": now()}
        except Exception as e:
            S["fund"] = {"ok": False, "error": str(e)[:160], "at": now()}
        save()

    # L1 -------------------------------------------------------------------------------------------
    ctor = [acct.address, "glsourcify demo", 1000]
    run["constructor_deployed"] = ctor
    d = send("L1_deploy_target", lambda: client.deploy_contract(code=read("contracts/demo_target.py").decode("utf-8"), args=ctor, fees=fees()))
    target = d["receipt"]["to"]
    run["target"] = target
    save()

    # L2 -------------------------------------------------------------------------------------------
    owner = acct.address
    kclaims = {"K1": [owner, "glsourcify demo", 1000], "K2": ["glsourcify demo", owner, 1000],
               "K3": [owner, "glsourcify demo", "1000"], "K4": [{"$address": owner}, "glsourcify demo", 1000],
               "K5": [owner, "glsourcify demo", 1000, 0],
               "K6": {"kwargs": {"owner": owner, "label": "glsourcify demo", "limit": 1000}},
               "K7": [owner.lower(), "glsourcify demo", 1000], "K8": [owner, "glsourcify demo", 1001]}
    if "L2" not in S:
        L2 = {"source": {}, "constructor": {}, "schema": {}}
        for cid, rel in CLAIMS.items():
            v, ev = core.verify(RPC, target, read(rel), d["tx"], None)
            L2["source"][cid] = {"claim": rel, "verdict": v, "evidence": ev, "at": now()}
            print("L2", cid, v["source_match"], v["reasons"], v["deploy_code"], flush=True)
            try:
                onchain_schema = core.rpc(RPC, "gen_getContractSchema", [target])
                claimed_schema = core.rpc(RPC, "gen_getContractSchemaForCode", ["0x" + read(rel).hex()])
                L2["schema"][cid] = {"equal": onchain_schema == claimed_schema, "onchain": onchain_schema, "claimed": claimed_schema}
            except Exception as e:
                L2["schema"][cid] = {"error": str(e)[:200]}
        for kid, kc in kclaims.items():
            v, _ = core.verify(RPC, target, read(CLAIMS["C01"]), d["tx"], kc)
            L2["constructor"][kid] = {"claim": kc, "constructor": v["constructor"], "constructor_onchain": v["constructor_onchain"],
                                      "verdict_sha256": v["verdict_sha256"]}
            print("L2", kid, v["constructor"], flush=True)
        S["L2"] = L2
        save()

    # L3 -------------------------------------------------------------------------------------------
    reg = send("L3_deploy_registry", lambda: client.deploy_contract(code=read("contracts/source_registry.py").decode("utf-8"), args=[RPC], fees=fees()))
    registry = reg["receipt"]["to"]
    run["registry"] = registry
    save()
    for rnd in (1, 2):
        for cid, rel in CLAIMS.items():
            send(f"L3_attest_{cid}_run{rnd}", lambda rel=rel: client.write_contract(
                address=registry, function_name="attest", args=[target, read(rel).decode("utf-8")], fees=fees()))
    send("L3_attest_missing", lambda: client.write_contract(address=registry, function_name="attest",
                                                            args=[MISSING, read(CLAIMS["C01"]).decode("utf-8")], fees=fees()))
    if "L3_records" not in S:
        n = client.read_contract(address=registry, function_name="count", args=[])
        S["L3_records"] = [json.loads(client.read_contract(address=registry, function_name="get", args=[i])) for i in range(int(n))]
        save()

    # L4 -------------------------------------------------------------------------------------------
    v2 = read("contracts/demo_target_v2.py")
    v2_canon = gs_canon(v2)[0]["canon_sha256"]
    run["v2_canon_sha256"] = v2_canon
    b = send("L4_deploy_bounty", lambda: client.deploy_contract(code=read("contracts/patch_bounty.py").decode("utf-8"),
                                                              args=[RPC, target, v2_canon], fees=fees()))
    bounty = b["receipt"]["to"]
    run["bounty"] = bounty
    save()
    send("L4_claim_before_upgrade", lambda: client.write_contract(address=bounty, function_name="claim", args=[], fees=fees()))
    if "L4_status_before" not in S:
        S["L4_status_before"] = json.loads(client.read_contract(address=bounty, function_name="status", args=[]))
        save()

    if "L4_upgrade" not in S:
        new_code = v2.decode("utf-8")
        nonce = int(core.rpc(RPC, "gen_getContractNonce", [target]))
        msg = Web3.keccak(Web3.to_bytes(hexstr=target) + nonce.to_bytes(32, "big") + Web3.keccak(text=new_code))
        sig = Account.sign_message(encode_defunct(primitive=msg), private_key=key).signature.hex()
        sig = sig if sig.startswith("0x") else "0x" + sig
        try:
            res = core.rpc(RPC, "sim_upgradeContractCode", [target, new_code, sig])
            h = res.get("transaction_hash") if isinstance(res, dict) else res
            S["L4_upgrade"] = {"tx": h, "response": res, "nonce_signed": nonce, "sent_at": now()}
            save()
            S["L4_upgrade"]["receipt"] = wait(h)
        except Exception as e:
            S["L4_upgrade"] = {"error": str(e)[:300], "at": now()}
        save()
        print("L4 upgrade", S["L4_upgrade"].get("tx"), S["L4_upgrade"].get("receipt", S["L4_upgrade"].get("error")), flush=True)

    if "L4_after" not in S and "tx" in S["L4_upgrade"]:
        after = {}
        for name, rel in (("v1", "contracts/demo_target.py"), ("v2", "contracts/demo_target_v2.py")):
            v, ev = core.verify(RPC, target, read(rel), d["tx"], None)
            after[name] = {"claim": rel, "verdict": v, "evidence": ev, "at": now()}
            print("L4 after upgrade", name, v["source_match"], v["deploy_code"], flush=True)
        S["L4_after"] = after
        save()
    if "tx" in S["L4_upgrade"]:
        send("L4_claim_after_upgrade", lambda: client.write_contract(address=bounty, function_name="claim", args=[], fees=fees()))
        if "L4_status_after" not in S:
            S["L4_status_after"] = json.loads(client.read_contract(address=bounty, function_name="status", args=[]))
            save()
        # extra (not pre-registered): the registry's verdict for the original source after the upgrade
        send("X_attest_C01_after_upgrade", lambda: client.write_contract(
            address=registry, function_name="attest", args=[target, read(CLAIMS["C01"]).decode("utf-8")], fees=fees()))
        if "X_record_after_upgrade" not in S:
            n = int(client.read_contract(address=registry, function_name="count", args=[]))
            S["X_record_after_upgrade"] = json.loads(client.read_contract(address=registry, function_name="get", args=[n - 1]))
            save()
    run["finished_at"] = now()
    save()
    print("done", OUT)


if __name__ == "__main__":
    main()
