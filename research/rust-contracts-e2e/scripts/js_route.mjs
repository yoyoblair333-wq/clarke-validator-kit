// Route JS (genlayer-js 2.2.0), as documented: deployContract({code: Uint8Array}) and readContract.
//   node js_route.mjs deploy <endpoint> <file.wasm>          -> prints "HASH 0x…"
//   node js_route.mjs read <endpoint> <address> <method> <arg> -> prints the value as JSON
// The key comes from the environment (RCE2E_KEY), set by run_studionet.py; it is never printed.
import fs from "node:fs";
import { createClient, createAccount } from "genlayer-js";
import { studionet } from "genlayer-js/chains";

const [cmd, endpoint, a, b, c] = process.argv.slice(2);
const account = createAccount(process.env.RCE2E_KEY.startsWith("0x") ? process.env.RCE2E_KEY : "0x" + process.env.RCE2E_KEY);
const client = createClient({ chain: studionet, endpoint, account });

const big = (_k, v) => (typeof v === "bigint" ? v.toString() : v instanceof Map ? Object.fromEntries(v) : v);

if (cmd === "deploy") {
  const code = new Uint8Array(fs.readFileSync(a));
  const fees = await client.estimateTransactionFees();
  const hash = await client.deployContract({ code, args: [], fees });
  console.log("HASH " + hash);
} else if (cmd === "read") {
  const value = await client.readContract({ address: a, functionName: b, args: [c] });
  console.log(JSON.stringify(value, big));
} else {
  throw new Error("unknown command");
}
