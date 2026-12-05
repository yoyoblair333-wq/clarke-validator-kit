import { readFileSync } from "fs";
import path from "path";
import type { GenLayerClient } from "genlayer-js/types";

// `genlayer deploy` runs this file with its own client. The CLI executes a transpiled copy from a
// temporary directory, so this script must not import anything from genlayer-js at run time
// (`import type` is erased). Fees are estimated because fee-enabled networks such as Studionet
// reject a deploy without them.
export default async function main(client: GenLayerClient<any>) {
  const filePath = path.resolve(process.cwd(), "contracts/football_bets.py");
  const code = readFileSync(filePath, "utf-8");
  const c = client as any;

  const estimate = await c.estimateTransactionFees();
  const hash = await c.deployContract({
    code,
    args: [],
    fees: { distribution: estimate.distribution, feeValue: estimate.feeValue },
  });
  console.log(`Deployment Transaction Hash: ${hash}`);

  const receipt = await c.waitForTransactionReceipt({
    hash,
    waitUntil: "decided",
    retries: 60,
    interval: 5000,
    fullTransaction: true,
  });

  const result = receipt.txExecutionResultName ?? receipt.tx_execution_result_name;
  if (result !== "FINISHED_WITH_RETURN") {
    throw new Error(`Deployment ${hash} was decided with ${result ?? "an unknown result"}`);
  }
  const address = receipt.data?.contract_address ?? receipt.txDataDecoded?.contractAddress ?? receipt.to_address;
  console.log(`Contract Address: ${address}`);
}
