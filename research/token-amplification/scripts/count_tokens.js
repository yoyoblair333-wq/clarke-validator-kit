// Count tokens with two offline BPE tokenizers (o200k_base and cl100k_base, from the npm package
// gpt-tokenizer) for every text in the JSON array at argv[2]; write {sha256: {o200k, cl100k, chars}}
// merged into argv[3]. Needs: npm install gpt-tokenizer@2 in a scratch directory, passed as NODE_PATH.
const fs = require("fs");
const crypto = require("crypto");
const o200k = require("gpt-tokenizer/cjs/encoding/o200k_base");
const cl100k = require("gpt-tokenizer/cjs/encoding/cl100k_base");
const texts = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const outPath = process.argv[3];
let out = { tokenizers: ["o200k_base", "cl100k_base"], source: "gpt-tokenizer (npm)", counts: {} };
if (fs.existsSync(outPath)) out = JSON.parse(fs.readFileSync(outPath, "utf8"));
for (const t of texts) {
  const k = crypto.createHash("sha256").update(t, "utf8").digest("hex");
  if (out.counts[k]) continue;
  out.counts[k] = { o200k: o200k.encode(t).length, cl100k: cl100k.encode(t).length, chars: t.length };
}
const sorted = {};
for (const k of Object.keys(out.counts).sort()) sorted[k] = out.counts[k];
out.counts = sorted;
fs.writeFileSync(outPath, JSON.stringify(out, null, 1) + "\n");
console.log(`counted ${texts.length} texts, cache now ${Object.keys(sorted).length}`);
