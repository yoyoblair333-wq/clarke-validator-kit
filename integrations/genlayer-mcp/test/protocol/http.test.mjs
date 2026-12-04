// The same protocol checks over the optional streamable HTTP transport (stateless, POST /mcp).
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { chainNode, studioNode, startMockServer, loadJson } from '../helpers/mock-node.mjs';
import { exercise } from '../helpers/protocol.mjs';

const SERVER = new URL('../../dist/src/index.js', import.meta.url).pathname;

test('streamable HTTP: tools, resources and prompts over the MCP protocol', { timeout: 180_000 }, async () => {
  const mock = await startMockServer({ '/chain': chainNode(loadJson('chain-4221.json')), '/studio': studioNode(loadJson('studionet.json')) });
  const child = spawn(process.execPath, [SERVER, '--http', '--port', '0'], { env: { ...process.env, GENLAYER_CHAIN_RPC: `${mock.base}/chain`, GENLAYER_STUDIONET_RPC: `${mock.base}/studio`, GENLAYER_RPC_PACE_MS: '20' } });
  try {
    const url = await new Promise((resolve, reject) => {
      let err = ''; child.stderr.on('data', (d) => { err += d; const m = err.match(/listening on (http:\/\/\S+)/); if (m) resolve(m[1]); });
      child.on('exit', (c) => reject(new Error(`server exited ${c}: ${err}`)));
    });
    const get = await fetch(url); assert.equal(get.status, 405, 'stateless server answers GET with 405');
    const client = new Client({ name: 'genlayer-mcp-http-test', version: '0.0.0' });
    await client.connect(new StreamableHTTPClientTransport(new URL(url)));
    await exercise(client);
    await client.close();
  } finally { child.kill(); await mock.close(); }
});
