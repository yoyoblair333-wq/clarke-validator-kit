# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
CrossChainEscrow - example contract built on glevm
==================================================

A seller locks GEN on GenLayer for a buyer. The buyer pays in an ERC-20 token (for example USDC)
on Base, Ethereum, Arbitrum One or OP Mainnet. Anyone then submits the payment's transaction hash;
the contract reads the receipt by consensus and releases the GEN to the buyer once the receipt is
in a FINALIZED block, succeeded, and contains a Transfer of at least the agreed amount to the
seller's address on that chain.

    open_order(buyer, "base", usdc, pay_to, min_amount, payer, min_block, refund_after)  (payable)
    settle(order_id, tx_hash)          -> releases the locked GEN to the buyer
    refund(order_id)                   -> seller takes the GEN back after refund_after, if unpaid
    order(order_id)                    -> the stored order

It also records other EVM readings for contracts that need them (each stored once per block):

    record_balance(chain, address, block)            native balance
    record_erc20_balance(chain, token, holder, block) ERC-20 balanceOf
    record_total_supply(chain, token, block)         ERC-20 totalSupply
    record_storage(chain, address, slot, block)      raw storage word
    record_call(chain, to, data, block)              any read-only call
    check_block(chain, number)                       is the block final, and its hash
    reading(key)                                     a stored reading, {} if none

`block` is a block number, or -1 for "the chain's finalized block now".

Safety rules of the escrow
  * Only a finalized receipt with status 1 counts. "Not final yet", "not found" and "unknown"
    revert the call; nothing changes, try again later.
  * A transaction hash can settle one order only (replay protection across orders).
  * The payment must be in a block at or after the order's `min_block`, so an older transfer to
    the same address cannot be reused. If `payer` is set, the Transfer must come from it.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib
import json
import re
from datetime import datetime, timezone

# @@GLEVM@@

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
UNKNOWN = "the chain's public endpoints did not give validators an agreed, finalized answer; nothing changed, try again later"


def _time(raw) -> datetime:
    s = str(raw)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _topic_addr(a: str) -> str:
    return "0x" + a[2:].rjust(64, "0")


@gl.evm.contract_interface
class _Account:
    """An address on the GenLayer chain layer (here: the buyer's or seller's account). Sending GEN
    to it is an external message, per the GenLayer value-transfer docs."""
    class View:
        pass

    class Write:
        pass


def paid_amount(receipt: dict, token: str, pay_to: str, payer: str) -> int:
    """Sum of ERC-20 Transfer(from, to=pay_to, value) logs emitted by `token` in the receipt.
    If payer is non-empty, only transfers from payer count."""
    total = 0
    for addr, topics, data in receipt["logs"]:
        if addr != token or len(topics) != 3 or topics[0] != TRANSFER_TOPIC or topics[2] != _topic_addr(pay_to):
            continue
        if payer and topics[1] != _topic_addr(payer):
            continue
        if len(data) != 66:
            continue
        total += int(data, 16)
    return total


class CrossChainEscrow(gl.Contract):
    orders: TreeMap[str, str]          # order id -> json order
    used: TreeMap[str, str]            # "<chain>:<tx hash>" -> order id that consumed it
    readings: TreeMap[str, str]        # "<kind>|<chain>|<args>|<block>" -> json reading
    next_id: u256

    def __init__(self):
        self.next_id = u256(1)

    # ------------------------------------------------------------ escrow

    @gl.public.write.payable
    def open_order(self, buyer: str, chain: str, token: str, pay_to: str, min_amount: int,
                   payer: str, min_block: int, refund_after: str) -> int:
        c = ge_chain(chain)
        b = Address(ge_address(buyer, "buyer"))
        if isinstance(min_amount, bool) or not isinstance(min_amount, int) or not (0 < min_amount < 2 ** 256):
            ge_fail("min_amount must be a positive integer in the token's smallest unit")
        if isinstance(min_block, bool) or not isinstance(min_block, int) or min_block < 0:
            ge_fail("min_block must be a block number (0 for no limit)")
        try:
            ra = _time(refund_after)
        except Exception:
            ge_fail("refund_after must be an ISO-8601 time such as 2026-12-31T00:00:00Z")
        oid = int(self.next_id)
        self.next_id = u256(oid + 1)
        o = {"seller": gl.message.sender_address.as_hex.lower(), "buyer": b.as_hex.lower(), "chain": c,
             "token": ge_address(token, "token"), "pay_to": ge_address(pay_to, "pay_to"), "min_amount": min_amount,
             "payer": ge_address(payer, "payer") if payer else "", "min_block": min_block,
             "refund_after": _iso(ra), "locked": int(gl.message.value), "state": "open"}
        self.orders[str(oid)] = json.dumps(o, sort_keys=True)
        return oid

    def _order(self, order_id: int) -> dict:
        k = str(int(order_id))
        if k not in self.orders:
            ge_fail("no such order")
        return json.loads(self.orders[k])

    @gl.public.write
    def settle(self, order_id: int, tx_hash: str) -> dict:
        o = self._order(order_id)
        if o["state"] != "open":
            ge_fail("order is " + o["state"])
        h = ge_txhash(tx_hash)
        if f"{o['chain']}:{h}" in self.used:
            ge_fail("that transaction already settled an order")
        r = tx_receipt(o["chain"], h)
        if not r:
            ge_fail(UNKNOWN)
        if not r["found"]:
            ge_fail("the endpoints do not know that transaction (yet)")
        if not r["final"]:
            ge_fail("that transaction is not in a finalized block yet; try again later")
        if r["status"] != 1:
            ge_fail("that transaction failed on chain")
        if r["block"] < o["min_block"]:
            ge_fail("that transaction is older than the order's min_block")
        amount = paid_amount(r, o["token"], o["pay_to"], o["payer"])
        if amount < o["min_amount"]:
            ge_fail(f"that transaction pays {amount}, the order needs {o['min_amount']}")
        o["state"] = "released"
        o["payment"] = {"tx_hash": h, "block": r["block"], "block_hash": r["block_hash"], "amount": amount,
                        "logs_sha256": r["logs_sha256"]}
        self.orders[str(int(order_id))] = json.dumps(o, sort_keys=True)
        self.used[f"{o['chain']}:{h}"] = str(int(order_id))
        if o["locked"] > 0:
            _Account(Address(o["buyer"])).emit_transfer(value=u256(o["locked"]))
        return o

    @gl.public.write
    def refund(self, order_id: int) -> dict:
        o = self._order(order_id)
        if o["state"] != "open":
            ge_fail("order is " + o["state"])
        if gl.message.sender_address.as_hex.lower() != o["seller"]:
            ge_fail("only the seller can take a refund")
        if _time(gl.message_raw["datetime"]) < _time(o["refund_after"]):
            ge_fail("refund is possible after " + o["refund_after"])
        o["state"] = "refunded"
        self.orders[str(int(order_id))] = json.dumps(o, sort_keys=True)
        if o["locked"] > 0:
            _Account(Address(o["seller"])).emit_transfer(value=u256(o["locked"]))
        return o

    @gl.public.view
    def order(self, order_id: int) -> dict:
        k = str(int(order_id))
        return json.loads(self.orders[k]) if k in self.orders else {}

    # ------------------------------------------------------------ readings

    def _record(self, key: str, read) -> dict:
        if key in self.readings:
            return json.loads(self.readings[key])
        r = read()
        if not r:
            ge_fail(UNKNOWN)
        self.readings[key] = json.dumps(r, sort_keys=True)
        return r

    def _record_at(self, kind: str, chain: str, args: str, block: int, read) -> dict:
        """block -1: the finalized block now (the key uses the block the read landed on)."""
        if block != -1:
            b = ge_block(block)
            return self._record(f"{kind}|{chain}|{args}|{b}", lambda: read(b))
        r = read(GE_FINALIZED)
        if not r:
            ge_fail(UNKNOWN)
        k = f"{kind}|{chain}|{args}|{r['block']}"
        if k not in self.readings:
            self.readings[k] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.write
    def record_balance(self, chain: str, address: str, block: int) -> dict:
        c, a = ge_chain(chain), ge_address(address)
        return self._record_at("balance", c, a, block, lambda b: balance_at(c, a, b))

    @gl.public.write
    def record_erc20_balance(self, chain: str, token: str, holder: str, block: int) -> dict:
        c, t, h = ge_chain(chain), ge_address(token, "token"), ge_address(holder, "holder")
        return self._record_at("erc20_balance", c, f"{t},{h}", block, lambda b: erc20_balance_at(c, t, h, b))

    @gl.public.write
    def record_total_supply(self, chain: str, token: str, block: int) -> dict:
        c, t = ge_chain(chain), ge_address(token, "token")
        return self._record_at("total_supply", c, t, block, lambda b: erc20_total_supply_at(c, t, b))

    @gl.public.write
    def record_storage(self, chain: str, address: str, slot: str, block: int) -> dict:
        c, a, s = ge_chain(chain), ge_address(address), ge_slot(slot)
        return self._record_at("storage", c, f"{a},{s}", block, lambda b: storage_at(c, a, s, b))

    @gl.public.write
    def record_call(self, chain: str, to: str, data: str, block: int) -> dict:
        c, t, d = ge_chain(chain), ge_address(to, "to"), ge_calldata(data)
        return self._record_at("call", c, f"{t},{d}", block, lambda b: call_at(c, t, d, b))

    @gl.public.write
    def check_block(self, chain: str, number: int) -> dict:
        """Stores the hash once the block is final; "not final yet" is returned, not stored."""
        c = ge_chain(chain)
        k = f"block|{c}|{int(number)}"
        if k in self.readings:
            return json.loads(self.readings[k])
        r = block_finalized(c, number)
        if not r:
            ge_fail(UNKNOWN)
        if r["final"]:
            self.readings[k] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.view
    def reading(self, key: str) -> dict:
        return json.loads(self.readings[key]) if key in self.readings else {}
