# glevm: consensus-safe reads of other EVM chains for GenLayer Intelligent Contracts

A small, dependency-free library that lets any Intelligent Contract read **Ethereum, Base,
Arbitrum One and OP Mainnet** through public, key-free JSON-RPC endpoints, and get an answer
validators agree on **exactly**:

```python
balance_at("base", "0x4200000000000000000000000000000000000006", "finalized")
# {"chain": "base", "block": 65824525, "address": "0x4200…0006", "wei": 296202488468821269074238}
erc20_balance_at("base", usdc, holder, 65811002)
# {"chain": "base", "block": 65811002, "token": "0x8335…2913", "holder": "0x6b0f…a1be", "amount": 685584198849}
erc20_total_supply_at("ethereum", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "finalized")
storage_at("base", usdc, "0x7050c9e0…f8c3", "finalized")      # raw 32-byte word
call_at("optimism", usdc_op, "0x95d89b41", "finalized")          # any read-only call, raw return data
tx_receipt("base", "0xde10f189…e850")
# {"found": True, "final": True, "status": 1, "block": 65811002, "block_hash": "0xa87f…35fb",
#  "from": …, "to": …, "contract_address": "", "logs": [[address, [topics], data], …], "logs_sha256": …}
block_finalized("base", 65811002)
# {"chain": "base", "number": 65811002, "final": True, "hash": "0xa87f6d7d…0f35fb"}
```

It ships with an example contract, **CrossChainEscrow**: a seller locks GEN on GenLayer, the buyer
pays an ERC-20 (for example USDC) on Base, and the GEN is released to the buyer once a finalized
Base receipt shows the payment. The same contract records the other readings for contracts that
need them.

Status: `genvm-lint check` passes (lint and validation, CrossChainEscrow: 11 methods). Tests:
**152 passed** (GenVM v0.2.16 SDK, genlayer-test 0.29.2). Deployed and exercised on studionet:
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

## Why this source is hard to agree on

A leader and several validators each query the chain themselves, seconds or minutes apart, through
endpoints that do not see the same block at the same moment.

| Problem | What glevm does |
|---|---|
| `latest` moves every 0.2 to 12 seconds, and a recent block can still be reorganised | **Only finalized state.** Each validator asks every endpoint for its `finalized` block. The chain's finalized height is the highest number that **at least two** endpoints call finalized. State is read at that **explicit number**, never at `latest` |
| Validators run after the leader and see a higher finalized block | The block number is **part of the result**. A validator accepts the leader's block only if it is finalized in its own view and not older than about one hour of blocks, then reads **that same block** and requires an identical result |
| Endpoints disagree on what is finalized. In our capture `base-rpc.publicnode.com` reported a finalized Base block 1,906 blocks (about 6 minutes) behind the other two | "At least two endpoints" makes one lagging or racing endpoint harmless. Two endpoints naming different hashes for the same height make the answer unknown |
| One public endpoint can be down, rate-limited, lagging or wrong. We captured `429` from `mainnet.base.org` and `eth.drpc.org`, `403 Archive requests require a personal token` from publicnode, `historical state … is not available` from `arb1.arbitrum.io`, Cloudflare `504`/`525` pages and `method is not whitelisted` | **Three independent operators per chain.** Every read goes to all three. At least two must answer and **every** answer must be identical. One endpoint failing is tolerated; any disagreement is **unknown**, returned as `{}` |
| An error or a missing answer must never look like "zero" or "not paid" | Every HTTP error, JSON-RPC `error`, wrong `id`, odd document or malformed value counts as "no answer from that endpoint". `{}` reverts the caller; nothing is stored |
| Hex has many spellings (`0x0A` vs `0xa`, checksummed addresses, short storage words) and nodes add their own fields (`blockTimestamp`, `l1Fee`, `gasUsedForL1`) | **Canonical hex:** quantities become Python ints, byte strings lower-case `0x…`, addresses lower-case, storage words padded to 32 bytes. Receipts keep only fields that cannot change for a finalized block |
| A receipt can come from a block that was later replaced | A receipt counts only when its block is finalized **and** the agreed canonical hash of that block equals the receipt's `blockHash`. A receipt in a block that is not final yet is reported as `{"found": True, "final": False}` |
| A leader could claim "unknown" or "not final" to block a payout | Validators repeat the read. One that gets an agreed answer disagrees with `{}`; one that sees the block final disagrees with "not final" |

## Use it

GenVM contracts deploy as one file, so the library is inlined. Put `# @@GLEVM@@` in your contract
under `from genlayer import *` and `import hashlib, json, re`, then run `python build.py`
(it writes `contracts/<name>.py` from `src/<name>.py`).

```python
@gl.public.write
def release(self, order_id: int, tx_hash: str) -> None:
    o = self.orders[order_id]
    r = tx_receipt("base", tx_hash)
    if not r:
        raise gl.vm.UserError("[EXPECTED] no agreed, finalized answer; try again later")
    if not (r["found"] and r["final"] and r["status"] == 1):
        raise gl.vm.UserError("[EXPECTED] not a final, successful transaction (yet)")
    ...check r["logs"] for the Transfer you expect, then pay out...
```

Always handle `{}`. For receipts, also handle `found: False` and `final: False`: both mean "not yet".

### API

| Function | Result | JSON-RPC used (at the explicit finalized block) |
|---|---|---|
| `balance_at(chain, address, block)` | `{"chain", "block", "address", "wei"}` | `eth_getBalance` |
| `erc20_balance_at(chain, token, holder, block)` | `{"chain", "block", "token", "holder", "amount"}` | `eth_call` `balanceOf(holder)` |
| `erc20_total_supply_at(chain, token, block)` | `{"chain", "block", "token", "total_supply"}` | `eth_call` `totalSupply()` |
| `storage_at(chain, address, slot, block)` | `{"chain", "block", "address", "slot", "value"}` | `eth_getStorageAt` |
| `call_at(chain, to, data, block)` | `{"chain", "block", "to", "data", "result"}` | `eth_call` |
| `tx_receipt(chain, tx_hash)` | see above, or `{"found": False}` / `{"found": True, "final": False}` | `eth_getTransactionReceipt`, then `eth_getBlockByNumber` |
| `block_finalized(chain, number)` | `{"chain", "number", "final", "hash"}` (`hash` only when final) | `eth_getBlockByNumber` |

Every function first asks each endpoint for `eth_getBlockByNumber("finalized", false)`.

* `chain` is `ethereum`, `base`, `arbitrum` or `optimism`.
* `block` is `"finalized"` (the library picks the agreed finalized height and returns it as `block`)
  or an explicit block number. An explicit block that is not finalized yet gives `{}`.
* Amounts are integers in the smallest unit (wei, or the token's base unit: USDC has 6 decimals).
* `erc20_*` require the call to return exactly 32 bytes. `call_at` returns the raw return data (up
  to 64 KB) for you to decode. A call that reverts comes back as `{}`, because nodes report a revert
  as an error.
* `slot` is an int or 0x-hex up to 32 bytes; `data` is 0x-hex calldata (4-byte selector and
  arguments, up to 16 KB). Addresses are 0x-hex (checksums are not verified; case is ignored).
* `logs_sha256` is the SHA-256 of the canonical `logs` list as compact JSON, a short handle to store.
* Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`.

Pure helpers you can reuse or test: `ge_qty`, `ge_data`, `ge_word`, `ge_uint256`, `ge_parse_rpc`,
`ge_agree`, `ge_parse_header`, `ge_pick_finalized`, `ge_parse_receipt`.

### Endpoints and where they come from

All endpoints are HTTPS, key-free and called with `POST` and a JSON body through
`gl.nondet.web.post`, which the GenVM v0.2.16 SDK provides (`genlayer/gl/nondet/web.py`) and which
studionet validators executed in the live run. Each chain uses three different operators.

| Chain | Endpoints | Listed in |
|---|---|---|
| Ethereum (1) | `mainnet.gateway.tenderly.co`, `eth.api.pocket.network`, `eth-mainnet.public.blastapi.io` | Tenderly: `ethereum-lists/chains` `eip155-1.json`. Pocket and Blast: chainlist `extraRpcs.js` |
| Base (8453) | `mainnet.base.org`, `base-rpc.publicnode.com`, `base.drpc.org` | `mainnet.base.org`: docs.base.org/base-chain/quickstart/connecting-to-base and `eip155-8453.json`. publicnode: `eip155-8453.json`. dRPC: chainlist `extraRpcs.js` |
| Arbitrum One (42161) | `arb1.arbitrum.io/rpc`, `arbitrum-one.public.blastapi.io`, `arb-one.api.pocket.network` | `arb1.arbitrum.io/rpc`: docs.arbitrum.io/build-decentralized-apps/reference/node-providers and `eip155-42161.json`. Blast and Pocket: chainlist `extraRpcs.js` |
| OP Mainnet (10) | `mainnet.optimism.io`, `optimism.drpc.org`, `op.api.pocket.network` | `mainnet.optimism.io`: docs.optimism.io/superchain/networks and `eip155-10.json`. dRPC: `eip155-10.json`. Pocket: chainlist `extraRpcs.js` |

`ethereum-lists/chains` (`_data/chains/eip155-<id>.json`, commit `b8262035ad3e`) is the registry
chainlist.org is built from; `extraRpcs.js` is chainlist's own list (`DefiLlama/chainlist`, commit
`ff9bbf58dc8c`). Both were read on 4 Dec 2026.

The choice was made by probing 39 candidate endpoints from studionet on 4 Dec 2026: each one had
to answer `finalized`, and serve `eth_getBalance` and `eth_call` at a finalized block. Left out
because they failed that: `ethereum-rpc.publicnode.com` (state 200 blocks behind the finalized
block refused with "Archive requests require a personal token"), `arbitrum-one-rpc.publicnode.com`
and `optimism-rpc.publicnode.com` (the same refusal at the finalized block itself), `rpc.flashbots.net` (`eth_call` not allowed), `arbitrum.drpc.org` ("Unknown
state"), `eth.llamarpc.com` and `base.llamarpc.com` (Cloudflare 525), `cloudflare-eth.com`
("Cannot fulfill request"), `base.meowrpc.com` (`eth_call` not supported), `eth.merkle.io` and
`eth.api.onfinality.io` (429), `eth.blockrazor.xyz`, `ethereum-json-rpc.stakely.io` and
`public.1rpc.io/eth` (no historical state), `1rpc.io/*` (finalized block far behind the others),
`rpc.mevblocker.io` (504 on `eth_call`), `optimism-mainnet.public.blastapi.io` (403),
`api.securerpc.com`, `arbitrum.llamarpc.com` and `optimism.llamarpc.com` (connection failed).
`eth.drpc.org`, `ethereum-public.nodies.app`, `base-mainnet.public.blastapi.io` and
`base.api.pocket.network` passed but were not chosen (three per chain is enough, and `eth.drpc.org`
returned 429 after one or two requests). The Base and Optimism docs call their public endpoints rate-limited
(Base: "not suitable for production apps"); the Arbitrum docs give "no uptime, latency, or
rate-limit guarantees".

## CrossChainEscrow (example contract, `src/cross_chain_escrow.py`)

* `open_order(buyer, chain, token, pay_to, min_amount, payer, min_block, refund_after)`, payable: the seller locks the GEN sent with the call for `buyer`
* `settle(order_id, tx_hash)`: reads the receipt by consensus. Releases the GEN to the buyer only if the receipt is finalized, `status` 1, at or after `min_block`, and its Transfer logs from `token` to `pay_to` (and from `payer`, if set) add up to at least `min_amount`. A transaction hash can settle one order only. "Unknown", "not found" and "not final yet" revert and change nothing
* `refund(order_id)`: the seller takes the GEN back after `refund_after` if the order is still open
* `order(order_id)`: the stored order, with the payment's block, block hash, amount and `logs_sha256` once released
* `record_balance`, `record_erc20_balance`, `record_total_supply`, `record_storage`, `record_call` (block number, or `-1` for the finalized block now) and `check_block`: readings stored once per block; `reading(key)` serves them with no web request
* GEN is paid out with an external transfer message through a `gl.evm.contract_interface`, as the GenLayer value-transfer docs prescribe for accounts. It executes when the transaction is finalized

## Tests (`tests/test_glevm.py`, 152)

* **Real answers:** 78 HTTP answers captured on 4 Dec 2026 through a studionet probe contract, in `tests/captured.json` with the probe transaction hashes: 67 from the 12 chosen endpoints and `eth.drpc.org` (finalized heads, block headers, balances, `eth_call` results, a storage word, receipts, and the 429s and 403 they returned), plus 11 error answers from other candidates (429s, a 403 archive refusal, Cloudflare 504 and 525 pages, "method not whitelisted", "historical state not available", "Unknown state"). Header bodies are trimmed (transaction list cut to 2, `logsBloom` and `withdrawals` removed)
* **Canonical hex and inputs (34):** quantities, byte strings, 32-byte words, uint256 returns, addresses, slots, blocks, calldata
* **JSON-RPC envelope (25):** real answers from five endpoints parse to the same result; every captured error is "no answer"; wrong `id`, missing `jsonrpc`, HTML and oversized bodies are rejected
* **Quorum and finality (12):** the real finalized heads of all four chains; one lagging endpoint; two hashes for one height; malformed headers
* **Receipts (18):** the real Base receipt is identical from all three servers after canonicalisation; payment matching on it; 13 malformed receipts rejected
* **Contract, state reads (36, direct mode with a fake network replaying the captured answers):** explicit and finalized block; the leader never reads `latest`; a validator further ahead agrees; a validator for whom the block is not final, or for whom it is older than the lag, rejects; another value rejects; one endpoint down (6 real error answers) is tolerated; two down, a disagreement, or missing finality is unknown and stores nothing; a block that is not final is unknown; leader `{}` against a validator that can read; ERC-20, total supply, storage, raw call, revert; real answers from Ethereum, Arbitrum One and OP Mainnet
* **Contract, blocks and escrow (27):** final and not-final blocks, hash disagreement; settle on the real Base payment; payer filter; replay across orders; amount too low; `min_block`; wrong token or recipient; not final yet then final; unknown and failed transactions; receipt from a non-canonical block; receipt disagreement; two endpoints rate-limited; a validator that sees no receipt rejects; refund rules; the locked GEN goes to the buyer through an external transfer; input rules

```
pip install -r requirements-dev.txt
python build.py && python -m pytest                   # 152 passed
genvm-lint check contracts/cross_chain_escrow.py      # lint + validation passed
```

## Live evidence

CrossChainEscrow was deployed to GenLayer studionet on 4 Dec 2026 and sent 18 transactions against
the real public endpoints of all four chains. All 18 were decided `MAJORITY_AGREE`: 15 executed
and 3 were refused as designed (a replayed payment, a payment below the order's amount, an unknown
transaction hash). One settlement released 1 GEN on a real, finalized USDC transfer on Base. The
erc20 balance and block hash agreed on chain equal what `mainnet.base.org` returned to an earlier,
separate probe. A first attempt that paid out with an internal message ended `NO_MAJORITY` on both
value-carrying settlements; it is documented there too. Contract address, every transaction hash,
the returned values and the reads are in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); the raw
record is `docs/live/run.json`. To repeat it: `python scripts/live_run.py` (needs `genlayer-py`
0.19 or newer; the throw-away key is kept outside the repository).

## Limits

* **Public endpoints are the weak point.** They are rate-limited and best effort. With every validator sending several requests to each of three endpoints, heavy use will see `{}` answers and reverted calls. That is the safe failure, and nothing wrong is stored, but it is still a failed call. Store readings once, as CrossChainEscrow does.
* **Two endpoints agreeing is evidence, not proof.** glevm does not verify state proofs or block headers against chain consensus. If two of the three operators serve the same wrong answer while the third is down, the wrong answer is accepted. The protection is that the operators are independent, and that any one honest endpoint that answers vetoes a wrong value.
* **"Finalized" is what the endpoints report.** On Base and OP Mainnet it follows Ethereum finality of the batches; on Arbitrum One it is the node's own finalized tag. glevm trusts the tag; it does not check L1 itself.
* **Finality makes things slow.** A payment counts only once its block is finalized: on Ethereum that takes two epochs (about 13 minutes), and the rollups' finalized tags follow Ethereum finality of their batches, so they lag further. We did not measure the lag behind the head. Settlement before that reverts with "not final yet".
* **Old blocks need archive endpoints.** Explicit block numbers well before the finalized head work only where at least two endpoints keep that state. In the probe, `arb1.arbitrum.io` refused state 5,000 blocks behind the finalized block, and publicnode refused older state without a token.
* **Lag window.** In "finalized" mode a validator rejects a leader block older than about one hour of blocks (Ethereum 300, Base 18,000, Arbitrum One 14,400, OP Mainnet 1,800, from block times measured on 4 Dec 2026). If block times change, these numbers need updating.
* **Reverts are not facts here.** A reverting `eth_call` returns `{}` (unknown), not "reverted", because nodes word revert errors differently.
* **Receipts:** the payment check reads Transfer logs only. Native ETH payments, tokens that do not emit standard Transfer events, and payments routed so that the Transfer goes to another address are not seen. More than 256 logs in one receipt gives `{}`.
* **`found: False` is not final.** It means the endpoints do not know the transaction now; it may still be mined later. Never treat it as proof of non-payment.
* **No chain-id check per request.** Endpoint URLs are fixed in the library and every answer must match the others, but glevm does not call `eth_chainId` on each read.
* **Not exercised live:** endpoint outages, rate limits that took two endpoints out, endpoint disagreement, a receipt that is not final yet and a rejected leader block ran only in the unit tests. The live run did not record which endpoints each validator reached. The released GEN was emitted as a message that executes on finalization; its credit was not observed.
* SDK: written and tested against the GenVM v0.2.16 Python SDK, the version the test runner and studionet accepted. It has not been run against a later SDK.

MIT licensed.
