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

# ======================= glevm v1 (MIT) - begin =======================
# Consensus-safe reads of other EVM chains (Ethereum, Base, Arbitrum One, OP Mainnet) for
# GenLayer Intelligent Contracts. Inline this block into a contract (build.py does it).
# Needs: json, re, hashlib and `from genlayer import *` already imported by the contract.
#
#   balance_at(chain, address, block)                -> {"chain", "block", "address", "wei"}
#   erc20_balance_at(chain, token, holder, block)    -> {"chain", "block", "token", "holder", "amount"}
#   erc20_total_supply_at(chain, token, block)       -> {"chain", "block", "token", "total_supply"}
#   storage_at(chain, address, slot, block)          -> {"chain", "block", "address", "slot", "value"}
#   call_at(chain, to, data, block)                  -> {"chain", "block", "to", "data", "result"}
#   tx_receipt(chain, tx_hash)                       -> {"found", "final", "status", "block", "block_hash", ...}
#   block_finalized(chain, number)                   -> {"chain", "number", "final", "hash"}
#
# `block` is "finalized" (the library picks the chain's finalized block and returns its number)
# or an explicit block number that must already be finalized. Every function returns {} when
# the answer is UNKNOWN (endpoints down, rate-limited, in disagreement, or the block is not
# final yet). Never a guess.
#
# Design rules
#   * Only finalized state. Each validator asks every endpoint for its "finalized" block; the
#     chain's finalized height is the highest number that at least two endpoints call
#     finalized. State is then read at that explicit number, never at "latest".
#   * The leader's block number is part of the result. A validator accepts it only if that
#     block is finalized in the validator's own view and not older than GE_MAX_LAG blocks, then
#     re-reads the state AT THAT NUMBER and requires the identical canonical dict.
#   * Every read goes to all of the chain's key-free public endpoints (three independent
#     operators per chain). At least two must answer and every answer must be identical.
#     One endpoint down or rate-limited is tolerated; any disagreement makes the answer unknown.
#   * Hex is canonicalised: quantities become Python ints, byte strings become lower-case 0x-hex,
#     addresses are lower-cased. Only fields that cannot change for a finalized block are kept.
#   * JSON-RPC goes over gl.nondet.web.post (HTTP POST, JSON body), one call per request.

GE_MAX_BODY = 2_000_000
GE_MAX_RESULT = 65_536            # bytes of eth_call return data kept
GE_MAX_LOGS = 256
GE_UA = "glevm/1"

# chain -> (chain id, key-free public JSON-RPC endpoints, max lag in blocks = about one hour at the
# block times measured on 4 Dec 2026: Ethereum 12 s, Base 0.2 s, Arbitrum One ~0.26 s, OP Mainnet 2 s)
GE_CHAINS = {
    "ethereum": (1, ("https://mainnet.gateway.tenderly.co",
                     "https://eth.api.pocket.network",
                     "https://eth-mainnet.public.blastapi.io"), 300),
    "base": (8453, ("https://mainnet.base.org",
                    "https://base-rpc.publicnode.com",
                    "https://base.drpc.org"), 18000),
    "arbitrum": (42161, ("https://arb1.arbitrum.io/rpc",
                         "https://arbitrum-one.public.blastapi.io",
                         "https://arb-one.api.pocket.network"), 14400),
    "optimism": (10, ("https://mainnet.optimism.io",
                      "https://optimism.drpc.org",
                      "https://op.api.pocket.network"), 1800),
}

GE_QTY_RE = re.compile(r"0x[0-9a-fA-F]{1,64}")
GE_DATA_RE = re.compile(r"0x(?:[0-9a-fA-F]{2})*")
GE_ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")
GE_HASH_RE = re.compile(r"0x[0-9a-fA-F]{64}")
GE_FINALIZED = "finalized"


def ge_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- canonical hex (pure)

def ge_qty(x):
    """JSON-RPC quantity "0x1a" -> 26. None for anything else (ints, floats, empty, >256 bits)."""
    if not isinstance(x, str) or not GE_QTY_RE.fullmatch(x):
        return None
    return int(x, 16)


def ge_data(x, max_bytes: int = GE_MAX_BODY):
    """JSON-RPC byte string -> lower-case "0x..." with an even number of digits, else None."""
    if not isinstance(x, str) or not GE_DATA_RE.fullmatch(x) or (len(x) - 2) // 2 > max_bytes:
        return None
    return x.lower()


def ge_word(x):
    """A 32-byte word (storage value): left-padded to 64 hex digits. None if longer or malformed."""
    if not isinstance(x, str) or not GE_QTY_RE.fullmatch(x) and x != "0x":
        return None
    h = x[2:].lower()
    return "0x" + h.rjust(64, "0") if len(h) <= 64 else None


def ge_uint256(x):
    """ABI-encoded uint256 return value (exactly 32 bytes) -> int, else None."""
    d = ge_data(x, 32)
    return int(d, 16) if d is not None and len(d) == 66 else None


def ge_addr_out(x):
    if x is None:
        return ""
    return x.lower() if isinstance(x, str) and GE_ADDR_RE.fullmatch(x) else None


def ge_hash_out(x):
    return x.lower() if isinstance(x, str) and GE_HASH_RE.fullmatch(x) else None


# ---------------------------------------------------------------- argument checks

def ge_chain(chain) -> str:
    c = str(chain or "").strip().lower()
    if c not in GE_CHAINS:
        ge_fail("chain must be one of: " + ", ".join(sorted(GE_CHAINS)))
    return c


def ge_address(a, what: str = "address") -> str:
    s = str(a or "").strip()
    if not GE_ADDR_RE.fullmatch(s):
        ge_fail(what + " must be a 0x-prefixed 20-byte hex address")
    return s.lower()


def ge_txhash(h) -> str:
    s = str(h or "").strip()
    if not GE_HASH_RE.fullmatch(s):
        ge_fail("tx_hash must be a 0x-prefixed 32-byte hex hash")
    return s.lower()


def ge_block(block):
    """"finalized" (or None) -> GE_FINALIZED, else a non-negative int block number."""
    if block is None or (isinstance(block, str) and block.strip().lower() == GE_FINALIZED):
        return GE_FINALIZED
    if isinstance(block, bool) or not isinstance(block, int) or not (0 <= block < 2 ** 63):
        ge_fail('block must be "finalized" or a block number')
    return block


def ge_slot(slot) -> str:
    """Storage slot as int or 0x-hex (up to 32 bytes) -> 0x + 64 lower-case hex digits."""
    if isinstance(slot, bool):
        ge_fail("slot must be an integer or 0x-hex of at most 32 bytes")
    if isinstance(slot, int):
        if not (0 <= slot < 2 ** 256):
            ge_fail("slot must be an integer or 0x-hex of at most 32 bytes")
        return "0x" + format(slot, "064x")
    w = ge_word(str(slot or "").strip())
    if w is None:
        ge_fail("slot must be an integer or 0x-hex of at most 32 bytes")
    return w


def ge_calldata(data) -> str:
    d = ge_data(str(data or "").strip(), 16_384)
    if d is None or len(d) < 10:
        ge_fail("data must be 0x-hex calldata: a 4-byte selector and arguments, up to 16 KB")
    return d


# ---------------------------------------------------------------- JSON-RPC transport

def ge_rpc_body(method: str, params: list) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, separators=(",", ":"))


def ge_parse_rpc(status: int, body: bytes):
    """(ok, result). ok is False for any HTTP error, JSON-RPC error, wrong id or odd document.
    A JSON-RPC `null` result is ok with result None (e.g. no such receipt)."""
    if status != 200 or len(body) > GE_MAX_BODY:
        return False, None
    try:
        doc = json.loads(body.decode("utf-8"))
    except Exception:
        return False, None
    if not isinstance(doc, dict) or doc.get("jsonrpc") != "2.0" or doc.get("id") != 1:
        return False, None
    if "error" in doc or "result" not in doc:
        return False, None
    return True, doc["result"]


def ge_rpc(url: str, method: str, params: list):
    """Non-deterministic JSON-RPC POST -> (ok, result). Never raises."""
    try:
        r = gl.nondet.web.post(url, body=ge_rpc_body(method, params),
                               headers={"Content-Type": "application/json", "Accept": "application/json",
                                        "User-Agent": GE_UA})
        return ge_parse_rpc(int(r.status), r.body or b"")
    except Exception:
        return False, None


def ge_agree(values: list):
    """Quorum rule over one value per endpoint (None = endpoint gave no usable answer):
    at least two usable answers and all of them equal -> that value; otherwise None."""
    got = [v for v in values if v is not None]
    if len(got) < 2 or any(v != got[0] for v in got):
        return None
    return got[0]


def ge_ask_all(chain: str, method: str, params: list, parse) -> list:
    """Ask every endpoint of the chain; parse(result) -> canonical value or None."""
    out = []
    for url in GE_CHAINS[chain][1]:
        ok, res = ge_rpc(url, method, params)
        v = None
        if ok:
            try:
                v = parse(res)
            except Exception:
                v = None
        out.append(v)
    return out


# ---------------------------------------------------------------- blocks and finality

def ge_parse_header(res):
    """eth_getBlockByNumber result -> (number, hash) or None."""
    if not isinstance(res, dict):
        return None
    n, h = ge_qty(res.get("number")), ge_hash_out(res.get("hash"))
    if n is None or h is None:
        return None
    return n, h


def ge_pick_finalized(headers: list):
    """One (number, hash) per endpoint, None for no answer -> the chain's finalized height:
    the highest number that at least two endpoints call finalized. None if fewer than two
    answered, or if two endpoints name different hashes for the same number."""
    got = [h for h in headers if h is not None]
    seen = {}
    for n, h in got:
        if seen.setdefault(n, h) != h:
            return None
    if len(got) < 2:
        return None
    return sorted(n for n, _ in got)[-2]


def ge_finalized_number(chain: str):
    return ge_pick_finalized(ge_ask_all(chain, "eth_getBlockByNumber", [GE_FINALIZED, False], ge_parse_header))


def ge_block_hash(chain: str, number: int):
    """Agreed hash of block `number`, or None."""
    def parse(res):
        h = ge_parse_header(res)
        return h[1] if h is not None and h[0] == number else None
    return ge_agree(ge_ask_all(chain, "eth_getBlockByNumber", [hex(number), False], parse))


# ---------------------------------------------------------------- state reads at a finalized block

def ge_state_read(chain: str, block, read_at):
    """Shared consensus wrapper. read_at(number) -> canonical dict (without chain/block) or None.

    Leader: pick the block (finalized height, or the explicit number if it is final), read there.
    Validator: accept the leader's block only if it is final for this validator too (and, when the
    caller asked for "finalized", not older than the chain's max lag); re-read at that block and
    require an identical dict. A leader's {} is accepted only by a validator that also gets {}."""
    lag = GE_CHAINS[chain][2]

    def at(number: int) -> dict:
        v = read_at(number)
        if v is None:
            return {}
        out = {"chain": chain, "block": number}
        out.update(v)
        return out

    def leader() -> dict:
        fin = ge_finalized_number(chain)
        if fin is None:
            return {}
        if block == GE_FINALIZED:
            return at(fin)
        return at(block) if block <= fin else {}

    def validator_fn(res) -> bool:
        if not isinstance(res, gl.vm.Return):
            return False
        lead = res.calldata
        if not isinstance(lead, dict):
            return False
        if lead == {}:
            return leader() == {}
        n = lead.get("block")
        if isinstance(n, bool) or not isinstance(n, int) or lead.get("chain") != chain:
            return False
        if block != GE_FINALIZED and n != block:
            return False
        fin = ge_finalized_number(chain)
        if fin is None or n > fin:
            return False
        if block == GE_FINALIZED and n < fin - lag:
            return False
        return at(n) == lead

    return gl.vm.run_nondet_unsafe(leader, validator_fn)


def balance_at(chain, address, block=GE_FINALIZED) -> dict:
    """Native balance (wei) of `address` at a finalized block."""
    c, a, b = ge_chain(chain), ge_address(address), ge_block(block)

    def read_at(n: int):
        v = ge_agree(ge_ask_all(c, "eth_getBalance", [a, hex(n)], ge_qty))
        return None if v is None else {"address": a, "wei": v}

    return ge_state_read(c, b, read_at)


def ge_call_word(c: str, to: str, data: str, n: int):
    return ge_agree(ge_ask_all(c, "eth_call", [{"to": to, "data": data}, hex(n)], ge_uint256))


def erc20_balance_at(chain, token, holder, block=GE_FINALIZED) -> dict:
    """ERC-20 balanceOf(holder) at a finalized block, in the token's smallest unit."""
    c, t, h, b = ge_chain(chain), ge_address(token, "token"), ge_address(holder, "holder"), ge_block(block)
    data = "0x70a08231" + h[2:].rjust(64, "0")

    def read_at(n: int):
        v = ge_call_word(c, t, data, n)
        return None if v is None else {"token": t, "holder": h, "amount": v}

    return ge_state_read(c, b, read_at)


def erc20_total_supply_at(chain, token, block=GE_FINALIZED) -> dict:
    """ERC-20 totalSupply() at a finalized block."""
    c, t, b = ge_chain(chain), ge_address(token, "token"), ge_block(block)

    def read_at(n: int):
        v = ge_call_word(c, t, "0x18160ddd", n)
        return None if v is None else {"token": t, "total_supply": v}

    return ge_state_read(c, b, read_at)


def storage_at(chain, address, slot, block=GE_FINALIZED) -> dict:
    """Raw 32-byte storage word of a contract at a finalized block."""
    c, a, s, b = ge_chain(chain), ge_address(address), ge_slot(slot), ge_block(block)

    def read_at(n: int):
        v = ge_agree(ge_ask_all(c, "eth_getStorageAt", [a, s, hex(n)], ge_word))
        return None if v is None else {"address": a, "slot": s, "value": v}

    return ge_state_read(c, b, read_at)


def call_at(chain, to, data, block=GE_FINALIZED) -> dict:
    """Read-only eth_call at a finalized block. `result` is the raw return data (0x-hex, up to
    64 KB). A call that reverts is reported by nodes as an error, so it comes back as {}."""
    c, t, d, b = ge_chain(chain), ge_address(to, "to"), ge_calldata(data), ge_block(block)

    def read_at(n: int):
        v = ge_agree(ge_ask_all(c, "eth_call", [{"to": t, "data": d}, hex(n)], lambda r: ge_data(r, GE_MAX_RESULT)))
        return None if v is None else {"to": t, "data": d, "result": v}

    return ge_state_read(c, b, read_at)


# ---------------------------------------------------------------- receipts and block hashes

def ge_parse_receipt(res, tx_hash: str):
    """eth_getTransactionReceipt result -> canonical receipt dict, {"found": False} for a JSON
    null (no endpoint knows the transaction), None when the payload is not usable."""
    if res is None:
        return {"found": False}
    if not isinstance(res, dict) or str(res.get("transactionHash", "")).lower() != tx_hash:
        return None
    status, n, bh = ge_qty(res.get("status")), ge_qty(res.get("blockNumber")), ge_hash_out(res.get("blockHash"))
    frm, to, ca = ge_addr_out(res.get("from")), ge_addr_out(res.get("to")), ge_addr_out(res.get("contractAddress"))
    if status not in (0, 1) or n is None or bh is None or not frm or to is None or ca is None:
        return None
    raw = res.get("logs")
    if not isinstance(raw, list) or len(raw) > GE_MAX_LOGS:
        return None
    logs = []
    for lg in raw:
        if not isinstance(lg, dict) or lg.get("removed") is True:
            return None
        addr, data, topics = ge_addr_out(lg.get("address")), ge_data(lg.get("data")), lg.get("topics")
        if not addr or data is None or not isinstance(topics, list) or len(topics) > 4:
            return None
        ts = [ge_hash_out(t) for t in topics]
        if any(t is None for t in ts):
            return None
        logs.append([addr, ts, data])
    digest = hashlib.sha256(json.dumps(logs, separators=(",", ":")).encode()).hexdigest()
    return {"found": True, "status": status, "block": n, "block_hash": bh, "from": frm, "to": to,
            "contract_address": ca, "logs": logs, "logs_sha256": digest}


def ge_read_receipt(c: str, h: str) -> dict:
    rec = ge_agree(ge_ask_all(c, "eth_getTransactionReceipt", [h], lambda r: ge_parse_receipt(r, h)))
    if rec is None:
        return {}
    out = {"chain": c, "tx_hash": h}
    if not rec["found"]:
        out["found"] = False
        return out
    fin = ge_finalized_number(c)
    if fin is None:
        return {}
    if rec["block"] > fin:
        out.update({"found": True, "final": False})
        return out
    if ge_block_hash(c, rec["block"]) != rec["block_hash"]:
        return {}                       # receipt from a block that is not the canonical one
    out.update(rec)
    out["final"] = True
    return out


def tx_receipt(chain, tx_hash) -> dict:
    """Receipt of a transaction, only trusted once its block is finalized.

    {"found": True, "final": True, "status": 1|0, "block", "block_hash", "from", "to",
     "contract_address", "logs": [[address, [topics], data], ...], "logs_sha256"}
    {"found": True, "final": False}   mined but not final yet: try again later
    {"found": False}                  the endpoints do not know this transaction (yet)
    {}                                unknown
    Every non-empty result also carries "chain" and "tx_hash"."""
    c, h = ge_chain(chain), ge_txhash(tx_hash)

    def read():
        return ge_read_receipt(c, h)

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()

    return gl.vm.run_nondet_unsafe(read, validator_fn)


def ge_read_block(c: str, number: int) -> dict:
    fin = ge_finalized_number(c)
    if fin is None:
        return {}
    if number > fin:
        return {"chain": c, "number": number, "final": False}
    h = ge_block_hash(c, number)
    return {} if h is None else {"chain": c, "number": number, "final": True, "hash": h}


def block_finalized(chain, number) -> dict:
    """Is block `number` finalized, and what is its hash?
    {"chain", "number", "final": True, "hash"} | {"chain", "number", "final": False} | {}"""
    c = ge_chain(chain)
    if isinstance(number, bool) or not isinstance(number, int) or not (0 <= number < 2 ** 63):
        ge_fail("number must be a block number")

    def read():
        return ge_read_block(c, number)

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()

    return gl.vm.run_nondet_unsafe(read, validator_fn)
# ======================= glevm v1 - end =======================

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
