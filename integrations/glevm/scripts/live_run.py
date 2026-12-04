#!/usr/bin/env python3
"""
Live run of the CrossChainEscrow example contract on GenLayer studionet.

Deploys contracts/cross_chain_escrow.py, sends real transactions (the validators POST JSON-RPC to
the real key-free public endpoints of Ethereum, Base, Arbitrum One and OP Mainnet) and records
every transaction hash, consensus result and read in docs/live/run.json. Resumable: finished
steps are skipped.

    python scripts/live_run.py

Needs genlayer-py >= 0.19. The throw-away signing key is created on first run and kept OUTSIDE
the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json). It is never printed.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = "cross_chain_escrow.py"
ROLE = "glevm"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                      # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(10)


class Run:
    def __init__(self):
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": []}
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[ROLE] = Account.create().key.hex()
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        acct = create_account(keys[ROLE])
        self.c = create_client(chain=studionet, account=acct)
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        json.dump(self.d, open(RUN, "w"), indent=1)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, send, extra):
        s = self.done(name)
        if s:
            return s
        h = retry(send)
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=5000, retries=120)))
        step = {"name": name, "tx": h, "at": now(), "result": str(r.get("result_name") or r.get("result"))}
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            step["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if step["execution"] != "SUCCESS" and res is not None:
                step["error"] = json.dumps(res, default=str)[:300]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                step["returned"] = str(res["payload"].get("readable"))[:500]      # the method's return value
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
        print(name, step["result"], step.get("execution"), step.get("votes"), step.get("error", ""), flush=True)
        return step

    def deploy(self, name):
        src = open(os.path.join(ROOT, "contracts", CONTRACT)).read()
        return self._send(name, lambda: self.c.deploy_contract(
            code=src, args=[], fees=self.c.estimate_transaction_fees()),
            {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})["address"]

    def write(self, name, address, fn, args, value=0):
        extra = {"method": fn, "args": args}
        if value:
            extra["value"] = value
        return self._send(name, lambda: self.c.write_contract(
            address=address, function_name=fn, args=args, value=value, fees=self.c.estimate_transaction_fees()),
            extra)

    def read(self, name, address, fn, args):
        try:
            v = retry(lambda: self.c.read_contract(address=address, function_name=fn, args=args), tries=3)
            v = json.loads(json.dumps(v, default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": fn, "args": args, "value": v}]
        self.save()
        print("read", name, json.dumps(v)[:300], flush=True)
        return v


def main():
    run = Run()
    a = run.deploy("deploy_cross_chain_escrow")
    FIN = -1                                   # "the chain's finalized block now"
    WETH_BASE = "0x4200000000000000000000000000000000000006"
    USDC_BASE = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
    USDC_ETH = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
    USDC_OP = "0x0b2c639c533813f4aa9d7837caf62653d097ff85"
    WETH_ARB = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
    SLOT = "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3"   # USDC proxy implementation slot
    # A real USDC transfer on Base picked from a finalized block on 4 Dec 2026 (not our payment):
    # 93.397741 USDC from 0x29be31e7... to 0x6b0f53cb... in block 65811002.
    TX = "0xde10f1896f13896070177e0293a1a1aeec61b7a2b87c912192334140838ee850"
    PAY_TO = "0x6b0f53cbd9272d8117e9535fe25371dedf39a1be"
    N = 65811002
    buyer = Account.from_key(json.load(open(KEYS))[ROLE]).address        # funds go back to the sender
    # readings at the finalized block of each chain
    run.write("balance_base_weth_finalized", a, "record_balance", ["base", WETH_BASE, FIN])
    run.write("total_supply_ethereum_usdc_finalized", a, "record_total_supply", ["ethereum", USDC_ETH, FIN])
    run.write("balance_arbitrum_weth_finalized", a, "record_balance", ["arbitrum", WETH_ARB, FIN])
    run.write("call_optimism_usdc_symbol_finalized", a, "record_call", ["optimism", USDC_OP, "0x95d89b41", FIN])
    run.write("storage_base_usdc_impl_finalized", a, "record_storage", ["base", USDC_BASE, SLOT, FIN])
    # an explicit, older finalized block
    run.write("erc20_balance_base_at_65811002", a, "record_erc20_balance", ["base", USDC_BASE, PAY_TO, N])
    run.read("reading_erc20_balance", a, "reading", ["erc20_balance|base|%s,%s|%d" % (USDC_BASE, PAY_TO, N)])
    run.write("check_block_base_65811002", a, "check_block", ["base", N])
    run.read("reading_block", a, "reading", ["block|base|%d" % N])
    run.write("check_block_base_far_future", a, "check_block", ["base", 10 ** 12])
    run.read("reading_block_future_not_stored", a, "reading", ["block|base|%d" % 10 ** 12])
    # escrow: lock 1 GEN, release it when the Base receipt shows the payment
    REFUND_LATER = "2026-12-31T00:00:00Z"
    run.write("open_order_1_locks_1_gen", a, "open_order", [buyer, "base", USDC_BASE, PAY_TO, 90_000_000, "", N - 1000,
                                                            REFUND_LATER], value=10 ** 18)
    run.read("order_1_open", a, "order", [1])
    run.write("settle_order_1_with_real_base_payment", a, "settle", [1, TX])
    run.read("order_1_after_settle", a, "order", [1])
    # the same Base transaction cannot settle a second order
    run.write("open_order_2", a, "open_order", [buyer, "base", USDC_BASE, PAY_TO, 90_000_000, "", N - 1000, REFUND_LATER])
    run.write("settle_order_2_replay_same_tx", a, "settle", [2, TX])
    # a real transfer that pays less than the order asks (350.431161 USDC against 400)
    run.write("open_order_3_needs_400_usdc", a, "open_order", [buyer, "base", USDC_BASE, "0x72ab388e2e2f6facef59e3c3fa2c4e29011c2d38",
                                                               400_000_000, "", N - 1000, REFUND_LATER])
    run.write("settle_order_3_amount_too_low", a, "settle", [3, "0xf1d2f249032e88a30a3f7b0565cc9faee3612b58f38721da074ca4b6fb4c332f"])
    run.write("settle_order_3_unknown_tx", a, "settle", [3, "0x" + "ab" * 32])
    run.read("order_3_still_open", a, "order", [3])
    # refund: an order whose refund time has passed gives the locked GEN back to the seller
    run.write("open_order_4_locks_1_gen_refundable", a, "open_order", [buyer, "base", USDC_BASE, PAY_TO, 90_000_000, "", N - 1000,
                                                                       "2026-12-04T00:00:00Z"], value=10 ** 18)
    run.write("refund_order_4", a, "refund", [4])
    run.read("order_4_after_refund", a, "order", [4])
    run.read("order_2_still_open", a, "order", [2])
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
