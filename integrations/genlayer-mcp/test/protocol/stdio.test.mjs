// MCP protocol test over stdio: spawn the built server (node dist/src/index.js) with its RPC URLs pointed at a local
// HTTP server that answers from the fixtures, then list and call every tool, resource and prompt.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { chainNode, studioNode, startMockServer, loadJson } from '../helpers/mock-node.mjs';
import { exercise } from '../helpers/protocol.mjs';

const chainFx = loadJson('chain-4221.json');
const SERVER = new URL('../../dist/src/index.js', import.meta.url).pathname;

test('stdio: tools, resources and prompts over the MCP protocol', { timeout: 180_000 }, async () => {
  const mock = await startMockServer({ '/chain': chainNode(chainFx), '/studio': studioNode(loadJson('studionet.json')) });
  const transport = new StdioClientTransport({ command: process.execPath, args: [SERVER], env: { ...process.env, GENLAYER_CHAIN_RPC: `${mock.base}/chain`, GENLAYER_STUDIONET_RPC: `${mock.base}/studio`, GENLAYER_RPC_PACE_MS: '20' }, stderr: 'pipe' });
  const client = new Client({ name: 'genlayer-mcp-test', version: '0.0.0' });
  try {
    await client.connect(transport);
    assert.equal(client.getServerVersion().name, 'genlayer-mcp');
    assert.match(client.getInstructions() || '', /Read-only/);
    await exercise(client);
  } finally { await client.close(); await mock.close(); }
});
