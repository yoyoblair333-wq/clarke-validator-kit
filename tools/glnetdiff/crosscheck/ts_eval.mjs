// Independent cross-check of glnetdiff's TypeScript literal reader.
// Bundles a genlayer-js preset with esbuild (viem and @/types stubbed), evaluates it
// in Node, and prints {address, abi} per contract role as JSON.
// Usage: node ts_eval.mjs <genlayer-js root> <src/chains/file.ts> <exportName>
import { build } from "esbuild";
import { writeFileSync, mkdtempSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
const [root, file, name] = process.argv.slice(2);
const dir = mkdtempSync(join(tmpdir(), "glnd-"));
writeFileSync(join(dir, "viem.js"), "export const defineChain = (x) => x; export const Address = undefined;");
writeFileSync(join(dir, "types.js"), "export const GenLayerChain = undefined;");
const out = join(dir, "out.mjs");
await build({
  entryPoints: [join(root, file)], bundle: true, format: "esm", outfile: out, logLevel: "silent",
  plugins: [{ name: "stub", setup(b) {
    b.onResolve({ filter: /^viem$/ }, () => ({ path: join(dir, "viem.js") }));
    b.onResolve({ filter: /^@\/types$/ }, () => ({ path: join(dir, "types.js") }));
    b.onResolve({ filter: /^@\// }, (a) => ({ path: join(root, "src", a.path.slice(2) + ".ts") }));
  } }],
});
const m = await import(out);
const c = m[name];
const roles = {};
for (const [k, v] of Object.entries(c)) if (k.endsWith("Contract") && v) roles[k] = { address: v.address, abi: v.abi };
console.log(JSON.stringify({ id: c.id, rpc: c.rpcUrls.default.http[0], explorer: c.blockExplorers.default.url, roles }));
