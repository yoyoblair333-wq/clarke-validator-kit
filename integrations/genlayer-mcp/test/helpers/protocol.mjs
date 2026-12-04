// Shared MCP protocol checks (used by the stdio and HTTP protocol tests).
import assert from 'node:assert/strict';
import { loadJson } from './mock-node.mjs';
import { STUDIO } from './cases.mjs';

const chainFx = loadJson('chain-4221.json');
export const TOOL_CALLS = [
  ['network_status', { network: 'bradbury' }, (r) => r.headBlock === 704000 && r.validators.joined === 5],
  ['network_status', { network: 'studionet' }, (r) => r.chainId === 61999],
  ['list_validators', { network: 'bradbury', limit: 3 }, (r) => r.validators.length === 3 && r.total === 5],
  ['list_validators', { network: 'studionet', limit: 100 }, (r) => r.total === 20],
  ['get_validator', { network: 'bradbury', address: chainFx.ids.validator }, (r) => r.activity.votesRevealed === 4],
  ['get_validator', { network: 'studionet', address: STUDIO.leader, sample_address: STUDIO.contract }, (r) => r.found === true],
  ['get_transaction', { network: 'bradbury', tx_id: chainFx.ids.tx[1] }, (r) => r.rounds.length === 2 && /appealed 1 time/.test(r.explain)],
  ['get_transaction', { network: 'studionet', tx_id: STUDIO.callTx }, (r) => r.result === 'MAJORITY_AGREE' && r.method === 'record_rate'],
  ['get_contract', { network: 'bradbury', address: chainFx.ids.contracts[0] }, (r) => r.methods.length === 3],
  ['get_contract', { network: 'studionet', address: STUDIO.contract, max_source_chars: 400 }, (r) => r.sourceMatchesDeploy === true],
  ['staking_events', { network: 'bradbury', validator: chainFx.ids.validator }, (r) => r.total === 15],
  ['recent_consensus_activity', { network: 'bradbury', blocks: 5000 }, (r) => r.events.VoteRevealed === 12],
  ['recent_consensus_activity', { network: 'studionet', address: STUDIO.contract }, (r) => r.transactionsRead === 8],
  ['estimate_fees', { network: 'bradbury' }, (r) => r.feeValueWei === BigInt(chainFx.feeManager.otherwise).toString()],
  ['estimate_fees', { network: 'studionet' }, (r) => BigInt(r.feeValueWei) > 0n],
];
const TOOL_NAMES = ['network_status', 'list_validators', 'get_validator', 'get_transaction', 'get_contract', 'staking_events', 'recent_consensus_activity', 'estimate_fees'];

export async function exercise(client) {
  const tools = await client.listTools();
  assert.deepEqual(tools.tools.map((t) => t.name).sort(), [...TOOL_NAMES].sort());
  for (const t of tools.tools) { assert.equal(t.annotations?.readOnlyHint, true, `${t.name} is read-only`); assert.equal(t.annotations?.destructiveHint, false); assert.ok(t.inputSchema?.properties?.network, `${t.name} takes a network`); }
  const res = await client.listResources();
  assert.deepEqual(res.resources.map((r) => r.uri).sort(), ['genlayer://docs/consensus', 'genlayer://docs/limits', 'genlayer://docs/networks']);
  for (const r of res.resources) { const c = await client.readResource({ uri: r.uri }); assert.ok(c.contents[0].text.length > 100); }
  const pr = await client.listPrompts();
  assert.deepEqual(pr.prompts.map((p) => p.name).sort(), ['audit_validator', 'explain_transaction', 'review_contract']);
  const p = await client.getPrompt({ name: 'explain_transaction', arguments: { network: 'studionet', tx_id: STUDIO.callTx } });
  assert.match(p.messages[0].content.text, /get_transaction/);
  for (const n of ['audit_validator', 'review_contract']) { const x = await client.getPrompt({ name: n, arguments: { network: 'bradbury', address: chainFx.ids.validator } }); assert.ok(x.messages.length === 1); }
  const called = new Set();
  for (const [name, args, check] of TOOL_CALLS) {
    const r = await client.callTool({ name, arguments: args });
    assert.ok(!r.isError, `${name} ${JSON.stringify(args)}: ${r.content?.[0]?.text}`);
    const body = JSON.parse(r.content[0].text);
    assert.ok(check(body), `${name} ${JSON.stringify(args)} returned an unexpected body`);
    called.add(name);
  }
  assert.deepEqual([...called].sort(), [...TOOL_NAMES].sort(), 'every tool was called');
  const bad = await client.callTool({ name: 'get_transaction', arguments: { network: 'bradbury', tx_id: 'nope' } });
  assert.equal(bad.isError, true);
  const wrongNet = await client.callTool({ name: 'staking_events', arguments: { network: 'studionet' } });
  assert.equal(wrongNet.isError, true);
  // The fixture has no Clarke contract state: the RPC errors must come back as a tool error, not a made-up answer.
  const noData = await client.callTool({ name: 'list_validators', arguments: { network: 'clarke' } });
  assert.equal(noData.isError, true); assert.match(noData.content[0].text, /execution reverted/);
}

