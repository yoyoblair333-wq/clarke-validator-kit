# genlayer-mcp: GenLayer chain data for any AI assistant

A **Model Context Protocol server** that lets Claude, ChatGPT, Cursor or any MCP-capable agent
**read and explain GenLayer chain data**: validators, consensus rounds and votes, appeals,
Intelligent Contract source, staking events and fees. It covers the two testnet deployments on
chain 4221 (**Bradbury** and **Clarke**) and **Studionet** (chain 61999).

It is **read-only**. It holds no private keys, has no write tools and submits nothing.
Every number in an answer comes from an RPC response. When something could not be read, the tool
says so; it does not estimate or fill gaps.

```
You:    What happened to 0xd334f8ee…4dfdb4 on studionet?
Claude: (calls get_transaction)
        This transaction on Studionet called record_rate("USD", "JPY", "2026-11-27", 0) on contract
        0xbc29…a82d, sent by 0x914b…ce71.
        Consensus took 1 round:
          1. round "Accepted", leader 0x6fe9…f98f, 5 validators; votes: 4 agree, 1 idle; outcome: Accepted.
        No appeal was started.
        Current status: FINALIZED (consensus result MAJORITY_AGREE); execution FINISHED_WITH_RETURN.
        Timing (Studionet clock): accepted 19 s after submission, finalized 49 s after submission.
        The leader's execution ended with "return": {"base":"USD", ..., "rate_e9":159541845396, ...}.
```

That `explain` text is the server's real output for a live Studionet transaction (recorded
2026-12-04). It is built only from decoded fields.

## Install

Requires Node.js 20 or newer.

```bash
cd integrations/genlayer-mcp
npm install          # also builds dist/ (prepare script)
npm test             # 46 tests, no network needed
```

The server entry point is `dist/src/index.js`. In the configs below, replace
`/ABSOLUTE/PATH/TO` with the folder that holds your checkout of this repository.

### Claude Desktop

Edit `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows:
`%APPDATA%\Claude\`) and restart Claude Desktop:

```json
{
  "mcpServers": {
    "genlayer": {
      "command": "node",
      "args": ["/ABSOLUTE/PATH/TO/integrations/genlayer-mcp/dist/src/index.js"]
    }
  }
}
```

### Claude Code

```bash
claude mcp add --transport stdio genlayer -- node /ABSOLUTE/PATH/TO/integrations/genlayer-mcp/dist/src/index.js
```

Add `--scope project` before `--` to share it through the repository's `.mcp.json`, which then holds:

```json
{
  "mcpServers": {
    "genlayer": {
      "command": "node",
      "args": ["/ABSOLUTE/PATH/TO/integrations/genlayer-mcp/dist/src/index.js"]
    }
  }
}
```

### Cursor

`~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project):

```json
{
  "mcpServers": {
    "genlayer": {
      "command": "node",
      "args": ["/ABSOLUTE/PATH/TO/integrations/genlayer-mcp/dist/src/index.js"],
      "env": { "GENLAYER_RPC_PACE_MS": "250" }
    }
  }
}
```

### Streamable HTTP (optional)

```bash
node dist/src/index.js --http --port 3333          # POST http://127.0.0.1:3333/mcp
node dist/src/index.js --http --host 0.0.0.0       # listen on all interfaces (put it behind your own auth)
```

The HTTP mode is stateless (a fresh MCP session per request) and shares one RPC limiter and
cache across requests. It binds to 127.0.0.1 unless you pass `--host`.

### Environment

| Variable | Default | Use |
|---|---|---|
| `GENLAYER_CHAIN_RPC` | `https://rpc.testnet-chain.genlayer.com` | chain 4221 RPC for Bradbury and Clarke |
| `GENLAYER_BRADBURY_RPC`, `GENLAYER_CLARKE_RPC` | the chain RPC | per-deployment override (e.g. your own node) |
| `GENLAYER_STUDIONET_RPC` | `https://studio.genlayer.com/api` | Studionet |
| `GENLAYER_RPC_PACE_MS` | `250` | minimum gap between RPC requests |

Behind an HTTPS proxy, pass your proxy and CA variables in the `env` block of the client config:
MCP clients start servers with a reduced environment.

## Tools

All tools take `network`: `bradbury`, `clarke` or `studionet`. All are annotated `readOnlyHint: true`.

| Tool | What it returns | Bradbury / Clarke | Studionet |
|---|---|---|---|
| `network_status` | head block and age, epoch, joined / selectable / banned / quarantined counts, staking minimums, contract addresses | staking contract views | chain id, block number, validator set by provider, fee config enabled |
| `list_validators` | validators sorted by stake, with status, moniker, owner, delegators (`limit`, `offset`, `include_identity`) | `getValidatorsJoined` + `validatorView` + wallet `getIdentity` | `sim_getAllValidators` (address, provider, model, stake; node configs are not passed through) |
| `get_validator` | identity, owner, operator, stake, ban state; over the last `blocks` (default 5,000, max 50,000): votes by type and class, timeout rate, commits, leader activations, committee replacements, idleness strikes, bans, staking events; `explain` | consensus and staking logs | node config; vote stats over the recent transactions of `sample_address` |
| `get_transaction` | type (call / deploy), contract, sender, method and arguments, status, result, every round with leader, committee and each validator's vote, appeals with appellant, leader timeouts, timeline, timing to acceptance and finality; `explain` | `getStoredTransactionDataLight` + ConsensusMain events of the tx (`span_blocks` from activation, default 20,000) | `eth_getTransactionByHash` (consensus history, last-round votes, leader receipt, fees) |
| `get_contract` | Python source (current code, or the deploy transaction's), methods from the schema and from the source, detected features (LLM, web, equivalence principle, payable), deploy tx, transaction counts | `gen_getContractCode` / `gen_getContractSchema`, NewTransaction recipient scan | same RPCs plus `sim_getTransactionsForAddress`; says whether the current code equals the deploy's |
| `staking_events` | decoded staking events (join, deposit, exit, delegations, primes with rewards, slashes, bans, quarantine, epoch advances, claims) and Bradbury idleness strikes, amounts in GEN; filters `validator`, `events`, `limit` | staking and slashing logs | not available (no staking contract) |
| `recent_consensus_activity` | event counts, votes by type and class, round results, appeals, leader-timeout rate, most active validators and contracts over the last `blocks` (default 1,000, max 20,000) | ConsensusMain logs | requires `address`: status, execution result, votes per validator, time to finality over that address's recent transactions |
| `estimate_fees` | fee distribution, fee value in wei and GEN, price policy, via genlayer-js `estimateTransactionFees`; on Studionet `write_call` runs `estimateTransactionFeesForWrite` (a simulation, nothing submitted) | FeeManager contract (`calculateRoundFees`) | `sim_getFeeConfig` / `sim_estimateTransactionFees` |

### Resources

| URI | Content |
|---|---|
| `genlayer://docs/networks` | networks, RPC URLs, contract addresses and where they come from |
| `genlayer://docs/consensus` | status, result, vote-type and strike-type tables used for decoding |
| `genlayer://docs/limits` | pacing, scan bounds, caching, what the tools do not do |

These are generated from the constants the code uses, so they cannot drift from it.

### Prompts

| Prompt | Arguments | What it asks the assistant to do |
|---|---|---|
| `audit_validator` | `network`, `address` | status, stake, vote mix against the network, strikes and bans, with the block window and what could not be read |
| `explain_transaction` | `network`, `tx_id` | a plain-English walk-through of one transaction, including what the called method does |
| `review_contract` | `network`, `address` | public methods, LLM and web use, equivalence principles, recent consensus record |

## Example conversations

**"Is validator 0x6fe9… on studionet doing its job on the FX oracle?"** The assistant calls
`get_validator` with `sample_address` set to the contract. Recorded answer: *"0x6fe9…f98f is one of
20 Studionet validators (llm-router, model policy:prd-deepseek-v4.1-flash-1017, stake 100). Across
the 8 most recent transactions of 0xbc29…a82d it sat in 3 round(s), led 2, votes: 3 agree."*

**"How has the FX oracle contract been doing?"** `recent_consensus_activity` with the contract
address returned 8 transactions, all FINALIZED; execution 6 FINISHED_WITH_RETURN and 2
FINISHED_WITH_ERROR; 31 agree and 9 idle votes; median 40.1 s and max 55.6 s to finality. Then
`get_contract` returned its source (SHA-256 `cdae30d2…ac669a15`, the same hash the glfx live run
recorded at deploy time) and six methods from the schema.

**"How much would a transaction cost on studionet?"** `estimate_fees` returned a fee value of
100000000000010352 wei (0.1 GEN) with the default distribution. With `write_call` for
`record_rate("USD","JPY","2026-11-27",0)` it returned 377414400010352 wei, sized from the
simulated execution fee. Both are SDK computations; nothing is sent.

**"Audit my Bradbury validator."** The `audit_validator` prompt chains `network_status`,
`get_validator` (20,000 blocks) and `staking_events`. On the test fixture the validator's
`explain` reads (synthetic data, not a live Bradbury validator; see Limits):

```
Test Node (0xaaaa…aaaa) on Testnet Bradbury: status selectable.
Stake now: 50,660 GEN self-stake and 13,035 GEN delegated (validatorView).
In the last 20,000 blocks (684001–704000, about 11 h 6 min): 4 revealed votes (1 FINISHED_WITH_RETURN,
1 NONDET_DISAGREE, 1 TIMEOUT, 1 FINISHED_WITH_ERROR), 2 leader activations, replaced out of a committee
1 time, 1 idleness strike, 1 ban event.
```

## How it reads the chain

Decoding is not new code. `src/vendor/dash/` holds the four pure decoding modules of the
GenLayer dashboards (consensus, delegator chooser, validator profiles, contract explorer),
byte-identical to their source; a test checks that when the dashboard checkout is present. They
supply the chain-4221 addresses, event topics (each re-derived from the genlayer-js 2.2.0 ABIs in
the dashboard's own tests), log decoders, the stored-transaction reader and the contract-source
analysis. genlayer-js 2.2.0 supplies the chain configs, staking and wallet ABIs, calldata decoding,
status and vote names, and the fee estimate.

**Pacing.** Every request to a GenLayer endpoint, the SDK's included, goes through one serial
queue: one request in flight, at least 250 ms apart. An HTTP 429 or rate-limit error pauses all
requests for 2.5 s, and failed requests are retried with growing back-off (5 attempts). View calls
are sent as JSON-RPC batches of 10.

**Bounded scans.** Log scans cover at most 50,000 blocks per call (20,000 for
`recent_consensus_activity`), in chunks of up to 10,000 blocks that halve when the node refuses a
range. Results always state the block window they cover.

**Cache.** In memory: chain head 4 s, views 15 s, log ranges 10 min, block timestamps and code up to 1 h.

## Limits

- **Chain 4221 has only been tested offline.** The chain RPC was not reachable from the build
  machine. All Bradbury/Clarke tools are tested against a synthetic fixture
  (`test/fixtures/chain-4221.json`) whose logs and call answers are ABI-encoded from the
  genlayer-js ABIs and the dashboard's hand-built scenario. `npm run test:live` runs the chain
  checks automatically when the RPC answers.
- Statistics cover only the scanned window. A validator's lifetime totals need the dashboard's
  full-history scan.
- Studionet keeps no logs. Per-validator statistics there are computed only over an address's
  transactions that you name, and `staking_events` is not available.
- `get_contract` on chain 4221 finds the deploy transaction only when it is the earliest
  transaction to the contract inside the scanned window (deploys can carry a zero recipient).
- Idleness strike type names are a reading of 24 Bradbury strikes from the clarke-validator-kit
  research, not GenLayer documentation. Clarke has no known slashing contract, so no strikes are scanned there.
- On Studionet, contract lookups are case-sensitive; the server sends checksummed addresses.

## Tests

```bash
npm test            # unit + MCP protocol tests, offline
npm run test:live   # live smoke test over stdio against Studionet (and chain 4221 when reachable)
```

- **Unit (44):** every tool on the chain-4221 fixture with expected values from the dashboard's
  hand-worked scenario; every tool on Studionet answers recorded live (`scripts/record-studionet.mjs`),
  checked against the live results and against the glfx live-run evidence (transaction result, source
  hash); pacing, cool-down, retries, batching, cache, scan bounds and the SDK fetch routing;
  explanation text; addresses against genlayer-js.
- **Protocol (2):** the built server is started over **stdio** and over **streamable HTTP**; the
  client lists the 8 tools, 3 resources and 3 prompts, reads every resource, gets every prompt, calls
  every tool on both network kinds, and checks that bad input and RPC failures come back as tool errors.
- **Live:** `docs/live/smoke.json` records the last run (8 Studionet tool calls, all answered; chain 4221 skipped because unreachable).

Fixtures: `npm run fixtures:chain` rebuilds the synthetic chain fixture; `npm run fixtures:studionet`
re-records Studionet (bulky fields no tool reads are trimmed; the list is in the file's `_about`).

## License

MIT. `src/vendor/dash/` is MIT, same author (see its LICENSE).
