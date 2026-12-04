// Runs collector/index.html's script against a fake JSON-RPC chain (no network) and prints the saved JSON.
// Used by tests/test_collector_page.py.
import { readFileSync } from 'node:fs';
const html = readFileSync(new URL('../collector/index.html', import.meta.url), 'utf8');
const code = html.split('<script>')[1].split('</script>')[0];
const T = { New: '0xdab9102861c7483a187584d6371d88316f005af507982ccf95c110879f3ed5a5', Accepted: '0xf250caa116f9eac0e4e82d403f131ce0a520b6c232dbcbe270b3729b0aaca09e',
  Appeal: '0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff', Revealed: '0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a',
  Finalized: '0x24196ec40f90671b7144e716978686b4f3c7d6b00b23da3971ef2b52af27d87f' };
const id = (n) => '0x' + String(n).repeat(64).slice(0, 64);
const pad = (x) => BigInt(x).toString(16).padStart(64, '0');
const addr = '0x' + '00'.repeat(12) + 'c1'.repeat(20);
const logs = [
  [705010, T.New, id(1), addr, ''], [705011, T.Accepted, id(1)], [705900, T.Finalized, id(1)],
  [705020, T.New, id(2), addr, ''], [705021, T.Accepted, id(2)], [705030, T.Appeal, id(2), addr],
  [705031, T.Revealed, id(2), null, '0x' + pad(4) + pad(1) + pad(2)], [705040, T.Accepted, id(2)], [705990, T.Finalized, id(2)],
].map(([b, t, tx, a, d], i) => ({ blockNumber: '0x' + b.toString(16), logIndex: '0x0', topics: [t, tx, a ? '0x' + '00'.repeat(12) + a.slice(26) : undefined].filter(Boolean), data: d || '0x', address: '0x0f4f0e05475723790e4a2ed0598370783c300926' }));
let calls = 0; const methods = new Set();
globalThis.fetch = async (_url, opt) => {
  const { method, params } = JSON.parse(opt.body); calls++; methods.add(method);
  let result;
  if (method === 'eth_blockNumber') result = '0x' + (706000).toString(16);
  else if (method === 'eth_getLogs') { const f = parseInt(params[0].fromBlock, 16), t = parseInt(params[0].toBlock, 16); result = logs.filter((l) => { const b = parseInt(l.blockNumber, 16); return b >= f && b <= t; }); }
  else if (method === 'eth_getBlockByNumber') result = { timestamp: '0x' + (1_700_000_000 + 2 * parseInt(params[0], 16)).toString(16) };
  else throw new Error('unexpected method ' + method);
  return { json: async () => ({ jsonrpc: '2.0', id: 1, result }) };
};
const els = {}; const el = (k) => (els[k] ||= { value: '', textContent: '', style: {}, disabled: false, onclick: null });
el('rpc').value = 'http://fake'; el('dep').value = 'bradbury|0x0f4f0e05475723790e4a2ed0598370783c300926|705000';
el('from').value = '705000'; el('to').value = '706000'; el('tsmode').value = 'all'; el('sample').value = '0';
globalThis.document = { getElementById: el, createElement: () => ({ click() {} }) };
let saved = null;
globalThis.Blob = class { constructor(parts) { saved = parts.join(''); } };
globalThis.URL = { createObjectURL: () => 'blob:' };
globalThis.setTimeout = ((orig) => (fn, ms) => orig(fn, 0))(setTimeout);
new Function(code)();
await el('go').onclick();
for (let i = 0; i < 50 && el('save').disabled; i++) await new Promise((r) => setImmediate(r));
el('save').onclick();
process.stdout.write(JSON.stringify({ saved: JSON.parse(saved), methods: [...methods], calls, status: el('status').textContent }));
