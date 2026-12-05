// Fixed client corpus A (correct, typical genlayer-js usage).
// Type-checked only; never executed. Uses only names present in 1.2.0 and 2.2.0.
import {abi, createAccount, createClient} from "genlayer-js";
import {studionet} from "genlayer-js/chains";
import {TransactionStatus} from "genlayer-js/types";
import type {ContractSchema, GenLayerTransaction} from "genlayer-js/types";

export async function deployAndUse(code: string): Promise<number> {
  const account = createAccount();
  const client = createClient({chain: studionet, account});
  const txId = await client.deployContract({code, args: [1]});
  const receipt: GenLayerTransaction = await client.waitForTransactionReceipt({
    hash: txId,
    status: TransactionStatus.ACCEPTED,
    retries: 5,
  });
  const address = receipt.recipient ?? receipt.to_address;
  if (address === undefined) {
    throw new Error("no contract address in receipt");
  }
  const schema: ContractSchema = await client.getContractSchema(address);
  const methods = Object.keys(schema.methods).sort();
  const value = await client.readContract({address, functionName: "get", args: []});
  const writeId = await client.writeContract({address, functionName: "set", args: [42], value: 0n});
  const final = await client.waitForTransactionReceipt({
    hash: writeId,
    status: TransactionStatus.FINALIZED,
  });
  const outcome = String(final.resultName ?? "");
  const blob = abi.calldata.encode({n: 1n, tags: ["a"]});
  let text: string = abi.calldata.toString(abi.calldata.decode(blob));
  try {
    await client.readContract({address, functionName: "missing"});
  } catch (exc) {
    text += String(exc);
  }
  if (typeof value === "bigint") {
    return Number(value) + methods.length + text.length + outcome.length;
  }
  return methods.length + outcome.length;
}
