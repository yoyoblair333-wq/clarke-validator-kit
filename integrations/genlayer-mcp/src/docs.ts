// MCP resources: short reference texts generated from the constants this server actually uses, so they cannot
// drift from the code. Sources are named next to each table.
import { transactionsStatusNumberToName, transactionResultNumberToName, voteTypeNumberToName } from 'genlayer-js/types';
import { VOTE_CLASS, STRIKE_TYPE, PACE_MS, BACKOFF_MS } from './vendor/dash/consensus/core.mjs';
import { WEIGHT, ACTIVATION_DELAY_EPOCHS } from './vendor/dash/chooser/core.mjs';
import { MAX_SCAN_BLOCKS } from './chain.js';
import type { Network, NetworkKey } from './networks.js';

export function networksDoc(nets: Record<NetworkKey, Network>): string {
  const rows = Object.values(nets).map((n) => n.kind === 'chain'
    ? `| ${n.key} | ${n.name} | ${n.chainId} | ${n.rpcUrl} | ConsensusMain ${n.main}, ConsensusData ${n.data}, Staking ${n.staking}${n.slashing ? `, slashing ${n.slashing}` : ''} |`
    : `| ${n.key} | ${n.name} | ${n.chainId} | ${n.rpcUrl} | hosted GenLayer Studio: sim_* / gen_* JSON-RPC, no staking contract, no event logs |`);
  return [
    '# GenLayer networks this server reads',
    '',
    '| key | name | chain id | RPC | contracts / notes |', '|---|---|---|---|---|', ...rows,
    '',
    'Sources: genlayer-js 2.2.0 chain configs (testnetBradbury, testnetClarke, studionet); Bradbury slashing contract from clarke-validator-kit research/idleness-bans.',
    'Bradbury and Clarke are two deployments of the GenLayer consensus contracts on the same EVM chain (4221, one RPC). Each has its own validators, staking contract and epochs.',
    'RPC URLs can be overridden with GENLAYER_CHAIN_RPC, GENLAYER_BRADBURY_RPC, GENLAYER_CLARKE_RPC and GENLAYER_STUDIONET_RPC.',
  ].join('\n');
}

export function consensusDoc(): string {
  const tbl = (m: Record<string, string>) => Object.entries(m).map(([k, v]) => `| ${k} | ${v} |`).join('\n');
  return [
    '# Consensus vocabulary (as decoded by this server)',
    '',
    '## Transaction status (genlayer-js transactionsStatusNumberToName)', '| n | name |', '|---|---|', tbl(transactionsStatusNumberToName as Record<string, string>),
    '',
    '## Round / transaction result (genlayer-js transactionResultNumberToName)', '| n | name |', '|---|---|', tbl(transactionResultNumberToName as Record<string, string>),
    '',
    '## Vote type in VoteRevealed (genlayer-js voteTypeNumberToName) and the class used in statistics', '| n | name | class |', '|---|---|---|',
    Object.entries(voteTypeNumberToName as Record<string, string>).map(([k, v]) => `| ${k} | ${v} | ${(VOTE_CLASS as Record<string, string>)[k] || 'other'} |`).join('\n'),
    'The agree / timeout / disagree classes follow clarke-validator-kit research/full-history (types 1 and 2 count as agree).',
    '',
    '## Idleness strike types (SlashedFromIdleness, Bradbury)', '| n | reading |', '|---|---|', tbl(Object.fromEntries(Object.entries(STRIKE_TYPE).map(([k, v]) => [k, String(v)]))),
    'These readings are an inference from 24 Bradbury strikes (clarke-validator-kit research/idleness-bans). GenLayer does not document them.',
    '',
    '## Staking facts used in explanations',
    `- Selection weight parameters from the GenLayer staking docs as quoted in the research: alpha ${WEIGHT.alpha}, beta ${WEIGHT.beta}.`,
    `- Deposits become active ${ACTIVATION_DELAY_EPOCHS} epochs after they are made (staking docs, confirmed in research/stake-economics).`,
    '',
    '## Studionet',
    'Studionet answers eth_getTransactionByHash with the whole GenLayer transaction: consensus_history (every round with leader and validator results), last_round (round_validators with validator_votes_name), fee accounting and the leader receipt. Its vote names (agree, disagree, idle, timeout, ...) are reported as Studionet returns them.',
  ].join('\n');
}

export function limitsDoc(): string {
  return [
    '# Limits and behaviour',
    `- Read-only: no private keys, no signing, no transaction submission. estimate_fees with write_call runs Studio's fee simulation only.`,
    `- One RPC request in flight at a time, at least ${PACE_MS} ms apart; after a rate-limit answer every request waits ${BACKOFF_MS} ms and failed requests are retried with growing back-off.`,
    `- Log scans are bounded: at most ${MAX_SCAN_BLOCKS.toLocaleString('en-US')} blocks per tool call (20,000 for recent_consensus_activity), in chunks of at most 10,000 blocks that shrink when the node refuses.`,
    '- Answers are cached in memory: chain head 4 s, contract views 15 s, log ranges 10 min, block timestamps and contract code up to 1 h.',
    '- Statistics cover only the scanned window and say so. Nothing is estimated from outside the data read.',
    '- Studionet has no logs: per-validator statistics there are computed over the transactions of an address you name.',
  ].join('\n');
}
