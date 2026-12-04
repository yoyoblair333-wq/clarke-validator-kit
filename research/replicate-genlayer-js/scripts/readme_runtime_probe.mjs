// Offline runtime probe for README "Writing a transaction": createClient({network: ...}) is not a ClientConfig key.
// usage: node scripts/readme_runtime_probe.mjs <genlayer-js checkout (built)>   (prints one JSON line)
// globalThis.fetch is replaced with a thrower first, so this makes no network request.
import path from "node:path";
import {pathToFileURL} from "node:url";

globalThis.fetch = async () => { throw new Error("network disabled in probe"); };
const SDK = process.argv[2];
const gl = await import(pathToFileURL(path.join(SDK, "dist/index.js")).href);
const chains = await import(pathToFileURL(path.join(SDK, "dist/chains/index.js")).href);
const asReadme = gl.createClient({network: chains.studionet});
const asTyped = gl.createClient({chain: chains.studionet});
console.log(JSON.stringify({
  probe: "createClient({network: studionet}) vs createClient({chain: studionet})",
  network_key_chain_id: asReadme.chain.id,
  network_key_chain_name: asReadme.chain.name,
  chain_key_chain_id: asTyped.chain.id,
  localnet_id: chains.localnet.id,
  studionet_id: chains.studionet.id,
}));
