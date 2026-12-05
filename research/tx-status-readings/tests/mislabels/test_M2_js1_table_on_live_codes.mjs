// M2 (class B, live ordinals) and M3 (latent): genlayer-js 1.2.0's exported status table and
// isDecidedState applied to the ordinals studionet itself returned (gen_getTransactionStatus
// {txId} -> statusCode; gen_getTransactionLifecycle -> storedStatusCode). Codes 11 and 12 were
// returned live for T5 (VALIDATORS_TIMEOUT) and T3 (LEADER_TIMEOUT). FAILS on 1.2.0, passes on 2.2.0.
//   JS1_ROOT=<dir with node_modules/genlayer-js@1.2.0> node --test tests/mislabels/
import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import {pathToFileURL} from "node:url";

const JS1 = process.env.JS1_ROOT || "/tmp/txsr/js1";
const T = await import(pathToFileURL(path.join(JS1, "node_modules/genlayer-js/dist/types/index.js")).href);

test("M2a: live code 11 is VALIDATORS_TIMEOUT", () => assert.equal(T.transactionsStatusNumberToName["11"], "VALIDATORS_TIMEOUT"));
test("M2b: live code 12 is LEADER_TIMEOUT", () => assert.equal(T.transactionsStatusNumberToName["12"], "LEADER_TIMEOUT"));
test("M2c: live code 11 (validators timeout) is a decided state", () => assert.equal(T.isDecidedState("11"), true));
test("M3: code 13 (LeaderRevealing, still processing) is not a decided state", () => assert.equal(T.isDecidedState("13"), false));
