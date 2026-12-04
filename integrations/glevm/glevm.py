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
