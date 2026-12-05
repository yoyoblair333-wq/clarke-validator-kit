// The generated TypeScript constants agree with status_enum.json (runs under Node's type stripping).
//   node --test proposal/tests/
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const P = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const J = JSON.parse(fs.readFileSync(path.join(P, "status_enum.json"), "utf8"));
const g = await import(path.join(P, "generated/genlayer_status.ts"));

test("every status round-trips by code and by both spellings", () => {
  for (const s of J.statuses) {
    assert.equal(g.fromCode(s.code).name, s.name);
    assert.equal(g.fromName(s.protocol).code, s.code);
    assert.equal(g.fromName(s.name).code, s.code);
    assert.equal(g.TransactionStatusCode[s.name], s.code);
  }
});
test("strict: unknown codes and names throw", () => {
  for (const c of [14, 20, -1]) assert.throws(() => g.fromCode(c));
  for (const n of ["FAILED", "READY_TO_FINALIZE"]) assert.throws(() => g.fromName(n));
});
test("mislabel regressions M1-M3, M5", () => {
  assert.equal(g.fromCode(11).name, "VALIDATORS_TIMEOUT");
  assert.equal(g.fromCode(12).name, "LEADER_TIMEOUT");
  assert.equal(g.fromCode(13).state, "processing");
  assert.equal(g.finalizedOutcome(3), null);
  assert.equal(g.fromCode(5).may_change, true);
  assert.equal(g.decodeLegacy("genlayer-js-1.2.0", 11), "READY_TO_FINALIZE");
  assert.equal(g.fromName("ACTIVATED").code, 2);
});
