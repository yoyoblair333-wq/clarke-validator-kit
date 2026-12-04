import { createClient } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';
const c = createClient({ chain: studionet });
const tx = await c.getTransaction({ hash: process.argv[2] });
const big = (k, v) => typeof v === 'bigint' ? v.toString() : v;
const t = { ...tx }; delete t.data;
if (t.consensus_data) { const cd = {...t.consensus_data}; cd.leader_receipt = (cd.leader_receipt||[]).map(r => ({...r, contract_state: '<omitted>', calldata: '<omitted>', node_config: '<omitted>', genvm_result: r.genvm_result})); cd.validators = (cd.validators||[]).length; t.consensus_data = cd; }
console.log(Object.keys(tx).join(','));
console.log(JSON.stringify(t, big, 1).slice(0, 7000));
