#!/usr/bin/env node
// genlayer-mcp entry point.
//   genlayer-mcp                      stdio transport (Claude Desktop, Claude Code, Cursor)
//   genlayer-mcp --http [--port 3333] [--host 127.0.0.1]   streamable HTTP on /mcp (stateless)
import { createServer as createHttpServer } from 'node:http';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { createServer, VERSION } from './server.js';
import { createContext } from './tools.js';

const argv = process.argv.slice(2);
const flag = (n: string) => argv.includes(n);
const opt = (n: string, d: string) => { const i = argv.indexOf(n); return i >= 0 && argv[i + 1] ? argv[i + 1] : d; };

async function main() {
  if (flag('--version')) { process.stdout.write(`${VERSION}\n`); return; }
  if (flag('--help')) {
    process.stdout.write('genlayer-mcp: read-only MCP server for GenLayer chain data\n  (no flags)  stdio transport\n  --http [--port 3333] [--host 127.0.0.1]  streamable HTTP at /mcp\nEnv: GENLAYER_CHAIN_RPC, GENLAYER_BRADBURY_RPC, GENLAYER_CLARKE_RPC, GENLAYER_STUDIONET_RPC, GENLAYER_RPC_PACE_MS (default 250)\n');
    return;
  }
  const ctx = createContext();
  if (!flag('--http')) {
    const server = createServer(ctx);
    await server.connect(new StdioServerTransport());
    return;
  }
  const port = Number(opt('--port', process.env.PORT || '3333')); const host = opt('--host', '127.0.0.1');
  const http = createHttpServer(async (req, res) => {
    if (!req.url || !req.url.startsWith('/mcp')) { res.writeHead(404, { 'content-type': 'text/plain' }).end('not found: use /mcp'); return; }
    if (req.method !== 'POST') { res.writeHead(405, { 'content-type': 'application/json', allow: 'POST' }).end(JSON.stringify({ jsonrpc: '2.0', error: { code: -32000, message: 'Method not allowed (stateless server: POST only)' }, id: null })); return; }
    let body = ''; for await (const chunk of req) { body += chunk; if (body.length > 1_000_000) { res.writeHead(413).end(); return; } }
    let json: unknown; try { json = JSON.parse(body); } catch { res.writeHead(400, { 'content-type': 'application/json' }).end(JSON.stringify({ jsonrpc: '2.0', error: { code: -32700, message: 'Parse error' }, id: null })); return; }
    // Stateless mode: a fresh server + transport per request, sharing one context (one RPC limiter and cache).
    const server = createServer(ctx);
    const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
    res.on('close', () => { transport.close(); server.close(); });
    await server.connect(transport);
    await transport.handleRequest(req, res, json);
  });
  http.listen(port, host, () => { const a = http.address(); const p = a && typeof a === 'object' ? a.port : port; process.stderr.write(`genlayer-mcp ${VERSION} listening on http://${host}:${p}/mcp\n`); });
}

main().catch((e) => { process.stderr.write(`genlayer-mcp: ${e?.stack || e}\n`); process.exit(1); });
