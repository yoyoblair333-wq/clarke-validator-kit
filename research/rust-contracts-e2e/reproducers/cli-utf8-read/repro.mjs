// Reproducer: what genlayer CLI 0.40.3 does to a .wasm before deploying it.
//   node repro.mjs <file.wasm>
// deploy.ts:27-31 (3396474) reads the contract with fs.readFileSync(path, "utf-8") and hands the
// string to genlayer-js, which encodes strings as UTF-8. Any byte sequence that is not valid UTF-8
// becomes U+FFFD (EF BF BD). The four magic bytes "\0asm" are ASCII and survive, so the result still
// looks like Wasm to a magic-number check, but the body is different.
import fs from "node:fs";
import crypto from "node:crypto";

const path = process.argv[2];
const original = fs.readFileSync(path);
const asText = fs.readFileSync(path, "utf-8");            // the CLI's read, verbatim
const sent = Buffer.from(new TextEncoder().encode(asText)); // what reaches the RLP payload
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");
const replacements = [...asText].filter((c) => c === "�").length;
const firstDiff = original.findIndex((b, i) => b !== sent[i]);
console.log(JSON.stringify({
  file: path,
  original_bytes: original.length, original_sha256: sha(original),
  sent_bytes: sent.length, sent_sha256: sha(sent),
  identical: original.equals(sent),
  u_fffd_count: replacements,
  starts_with_wasm_magic: sent.subarray(0, 4).equals(Buffer.from([0, 0x61, 0x73, 0x6d])),
  first_differing_offset: firstDiff,
}, null, 1));
