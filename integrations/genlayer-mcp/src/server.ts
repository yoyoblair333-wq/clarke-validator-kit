// The MCP server: 8 read-only tools, 3 resources, 3 prompts.
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import * as T from './tools.js';
import { networksDoc, consensusDoc, limitsDoc } from './docs.js';

export const VERSION = '0.1.0';
const net = z.enum(['bradbury', 'clarke', 'studionet']).describe('bradbury and clarke are the two GenLayer testnet deployments on chain 4221; studionet is the hosted GenLayer Studio (chain 61999)');
const chainOnly = z.enum(['bradbury', 'clarke']).describe('a chain-4221 deployment (studionet has no staking contract)');
const addr = z.string().regex(/^0x[0-9a-fA-F]{40}$/, 'a 0x-prefixed 20-byte address');
const RO = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true } as const;

function bigintSafe(_k: string, v: unknown) { return typeof v === 'bigint' ? v.toString() : v; }
async function run(fn: () => Promise<unknown>) {
  try {
    const out = await fn();
    return { content: [{ type: 'text' as const, text: JSON.stringify(out, bigintSafe, 2) }] };
  } catch (e: any) {
    const msg = e instanceof T.ToolError ? e.message : `RPC or decoding error: ${e?.message || String(e)}`;
    return { isError: true, content: [{ type: 'text' as const, text: msg }] };
  }
}

export function createServer(ctx: T.Ctx = T.createContext()): McpServer {
  const s = new McpServer({ name: 'genlayer-mcp', version: VERSION }, {
    instructions: 'Read-only access to GenLayer chain data. Prefer get_transaction for "what happened to this transaction", get_validator for one validator, network_status first when unsure which network is up. Every number comes from an RPC answer; tools report what they could not read instead of guessing. Never present a value that is not in a tool result.',
  });

  s.registerTool('network_status', {
    title: 'Network status', annotations: { title: 'Network status', ...RO },
    description: 'Head block, head age, current epoch, validator counts (joined / selectable / banned / quarantined), staking minimums and contract addresses for bradbury or clarke; chain id, block number and the Studio validator set for studionet.',
    inputSchema: { network: net },
  }, (a) => run(() => T.networkStatus(ctx, a)));

  s.registerTool('list_validators', {
    title: 'List validators', annotations: { title: 'List validators', ...RO },
    description: 'Validators of a network sorted by total stake (bradbury/clarke: staking contract views + on-chain identity; studionet: sim_getAllValidators).',
    inputSchema: { network: net, limit: z.number().int().min(1).max(100).optional().describe('default 20'), offset: z.number().int().min(0).optional(), include_identity: z.boolean().optional().describe('read monikers and owners (default true)') },
  }, (a) => run(() => T.listValidators(ctx, a)));

  s.registerTool('get_validator', {
    title: 'Get validator', annotations: { title: 'Get validator', ...RO },
    description: 'One validator: identity, owner, operator, stake, status, ban state, and over the last N blocks its revealed votes by type, leader activations, committee replacements, idleness strikes, bans and staking events. Includes a plain-English `explain`. On studionet: the Studio node config, plus vote stats over the transactions of `sample_address` if given.',
    inputSchema: { network: net, address: addr, blocks: z.number().int().min(1).max(50000).optional().describe('window size in blocks (default 5000, max 50000)'), sample_address: addr.optional().describe('studionet only: contract or sender whose recent transactions are used for vote stats'), sample_size: z.number().int().min(1).max(100).optional() },
  }, (a) => run(() => T.getValidator(ctx, a)));

  s.registerTool('get_transaction', {
    title: 'Get GenLayer transaction', annotations: { title: 'Get GenLayer transaction', ...RO },
    description: 'A GenLayer transaction by its 32-byte id: contract, method and arguments, status and result, every consensus round with leader, committee and each validator\'s vote, appeals, leader timeouts, timing to acceptance and finality, and an `explain` field in plain English built only from the decoded data.',
    inputSchema: { network: net, tx_id: z.string().regex(/^0x[0-9a-fA-F]{64}$/, '0x + 64 hex characters'), span_blocks: z.number().int().min(500).max(50000).optional().describe('bradbury/clarke: blocks scanned from activation for the round events (default 20000)') },
  }, (a) => run(() => T.getTransaction(ctx, a)));

  s.registerTool('get_contract', {
    title: 'Get Intelligent Contract', annotations: { title: 'Get Intelligent Contract', ...RO },
    description: 'An Intelligent Contract: its Python source (current code, or from the deploy transaction), public methods from the schema and from the source, detected features (LLM, web, equivalence principle, payable), deploy transaction and transaction counts.',
    inputSchema: { network: net, address: addr, blocks: z.number().int().min(1).max(50000).optional().describe('bradbury/clarke: window searched for transactions to the contract (default 20000)'), max_source_chars: z.number().int().min(0).max(200000).optional().describe('default 20000; 0 returns metadata only') },
  }, (a) => run(() => T.getContract(ctx, a)));

  s.registerTool('staking_events', {
    title: 'Staking events', annotations: { title: 'Staking events', ...RO },
    description: 'Decoded staking-contract events (joins, deposits, exits, delegations, reward primes, slashes, bans, quarantine, epoch advances, claims) and Bradbury idleness strikes over the last N blocks, newest first, amounts in GEN.',
    inputSchema: { network: chainOnly, blocks: z.number().int().min(1).max(50000).optional().describe('default 5000'), validator: addr.optional(), events: z.array(z.string()).optional().describe('filter by event name, e.g. ["ValidatorPrime","SlashedFromIdleness"]'), limit: z.number().int().min(1).max(500).optional() },
  }, (a) => run(() => T.stakingEventsTool(ctx, a)));

  s.registerTool('recent_consensus_activity', {
    title: 'Recent consensus activity', annotations: { title: 'Recent consensus activity', ...RO },
    description: 'What consensus did recently: event counts, votes by type, round results, appeals, leader-timeout rate, most active validators and contracts over the last N blocks (bradbury/clarke). On studionet pass `address` to summarise that contract\'s or sender\'s recent transactions.',
    inputSchema: { network: net, blocks: z.number().int().min(1).max(20000).optional().describe('default 1000'), address: addr.optional().describe('required on studionet'), limit: z.number().int().min(1).max(100).optional() },
  }, (a) => run(() => T.recentConsensus(ctx, a)));

  s.registerTool('estimate_fees', {
    title: 'Estimate transaction fees', annotations: { title: 'Estimate transaction fees', ...RO },
    description: 'Fee estimate from genlayer-js (estimateTransactionFees, or estimateTransactionFeesForWrite with `write_call` on studionet): the fee distribution, the fee value to attach in wei and GEN, and the price policy used. Nothing is submitted.',
    inputSchema: {
      network: net, leader_timeunits: z.number().int().min(0).optional(), validator_timeunits: z.number().int().min(0).optional(), appeal_rounds: z.number().int().min(0).max(10).optional(),
      rotations: z.array(z.number().int().min(0)).optional(), execution_budget_per_round_wei: z.string().regex(/^\d+$/).optional(),
      write_call: z.object({ address: addr, function_name: z.string().min(1), args: z.array(z.any()).optional() }).optional().describe('studionet only: simulate this write to size the execution budget'),
    },
  }, (a) => run(() => T.estimateFees(ctx, a as any)));

  // ---- resources ----
  s.registerResource('networks', 'genlayer://docs/networks', { title: 'GenLayer networks', description: 'Networks, RPC URLs and contract addresses this server reads', mimeType: 'text/markdown' },
    async (uri) => ({ contents: [{ uri: uri.href, mimeType: 'text/markdown', text: networksDoc(ctx.nets) }] }));
  s.registerResource('consensus', 'genlayer://docs/consensus', { title: 'Consensus vocabulary', description: 'Status, result, vote-type and strike-type tables used to decode GenLayer data', mimeType: 'text/markdown' },
    async (uri) => ({ contents: [{ uri: uri.href, mimeType: 'text/markdown', text: consensusDoc() }] }));
  s.registerResource('limits', 'genlayer://docs/limits', { title: 'Limits', description: 'Rate limiting, scan bounds, caching and what the tools do not do', mimeType: 'text/markdown' },
    async (uri) => ({ contents: [{ uri: uri.href, mimeType: 'text/markdown', text: limitsDoc() }] }));

  // ---- prompts ----
  s.registerPrompt('audit_validator', {
    title: 'Audit this validator', description: 'Check a validator\'s health from on-chain data',
    argsSchema: { network: z.string().describe('bradbury, clarke or studionet'), address: z.string().describe('validator address') },
  }, ({ network, address }) => ({ messages: [{ role: 'user', content: { type: 'text', text:
    `Audit GenLayer validator ${address} on ${network}. Call network_status, then get_validator (blocks 20000), then staking_events filtered to this validator. Report: status and ban state, stake and delegators, vote mix and timeout rate compared with recent_consensus_activity for the same window, strikes and bans with their epochs, and anything unusual. Quote numbers only from tool results, give the block window they cover, and list what could not be read.` } }] }));

  s.registerPrompt('explain_transaction', {
    title: 'Explain this transaction', description: 'Plain-English walk through one GenLayer transaction',
    argsSchema: { network: z.string().describe('bradbury, clarke or studionet'), tx_id: z.string().describe('GenLayer transaction id (0x + 64 hex)') },
  }, ({ network, tx_id }) => ({ messages: [{ role: 'user', content: { type: 'text', text:
    `Explain GenLayer transaction ${tx_id} on ${network} to a non-specialist. Call get_transaction, then get_contract for its contract (max_source_chars 4000) to say what the called method does. Describe who sent it, what it asked the contract to do, how each consensus round voted, whether it was appealed, how long it took to accept and finalize, and what it returned. Use only facts from the tool results; say plainly when something was not available.` } }] }));

  s.registerPrompt('review_contract', {
    title: 'Review this Intelligent Contract', description: 'Summarise an Intelligent Contract and its recent use',
    argsSchema: { network: z.string().describe('bradbury, clarke or studionet'), address: z.string().describe('contract address') },
  }, ({ network, address }) => ({ messages: [{ role: 'user', content: { type: 'text', text:
    `Review GenLayer Intelligent Contract ${address} on ${network}. Call get_contract, then recent_consensus_activity (on studionet with address set to the contract). Summarise its public methods, which ones use LLM calls or web access and which equivalence principle they use, how it is being used, and how its transactions fared in consensus. Point out non-deterministic code paths. Only state what the source and tool results show.` } }] }));

  return s;
}
