// Fixed client corpus B: 12 planted misuses, one per line tagged BUG-NN.
// Type-checked only; never executed. A checker "catches" BUG-NN when it
// reports an error on the tagged line.
import {abi, createAccount, createClient} from "genlayer-js";
import {studionet} from "genlayer-js/chains";
import type {Address, TransactionHash} from "genlayer-js/types";

export async function misuse(code: string, addr: Address, tx: TransactionHash): Promise<void> {
  const account = createAccount();
  const client = createClient({chain: studionet, account});
  await client.readContract({address: addr, functionName: 42}); // BUG-01
  await client.writeContract({address: addr, functionName: "set", args: "42", value: 0n}); // BUG-02
  await client.waitForTransactionReceipt({hash: tx, status: "accepted"}); // BUG-03
  createClient({chain: "studionet"}); // BUG-04
  createAccount(12345); // BUG-05
  abi.calldata.encode(1.5); // BUG-06
  await client.deployContract({code, leaderOnly: "yes"}); // BUG-07
  const asText: string = await client.readContract({address: addr, functionName: "get"}); // BUG-08
  const receipt = await client.waitForTransactionReceipt({hash: tx});
  receipt.no_such_field; // BUG-09
  await client.getContractSchema(addr, 1); // BUG-10
  await client.readContrat({address: addr, functionName: "get"}); // BUG-11
  await client.writeContract({address: addr, functionName: "set", value: "1 GEN"}); // BUG-12
  console.log(asText);
}
