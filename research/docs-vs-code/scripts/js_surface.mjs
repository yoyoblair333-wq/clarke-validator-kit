import * as G from "genlayer-js";
import * as C from "genlayer-js/chains";
const out = {exports: Object.keys(G).sort(), chains: {}};
for (const [k, c] of Object.entries(C)) {
  if (c && typeof c === "object" && "id" in c) out.chains[k] = {id: c.id, name: c.name, rpc: c.rpcUrls?.default?.http, isStudio: c.isStudio,
     consensusMain: c.consensusMainContract?.address, staking: c.stakingContract?.address, fee: c.feeManagerContract?.address};
}
const client = G.createClient({chain: C.testnetBradbury});
out.clientMethods = Object.keys(client).filter(k => typeof client[k] === "function").sort();
console.log(JSON.stringify(out, null, 1));
