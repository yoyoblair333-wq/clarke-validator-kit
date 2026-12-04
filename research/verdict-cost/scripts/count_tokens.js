// Count o200k_base tokens for every text in a JSON array read from argv[2]; merge into argv[3].
// Needs: npm install gpt-tokenizer@2   (run from a scratch directory, pass NODE_PATH)
const fs = require("fs");
const crypto = require("crypto");
const { encode } = require("gpt-tokenizer/cjs/encoding/o200k_base");
const texts = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const outPath = process.argv[3];
let out = { tokenizer: "o200k_base via gpt-tokenizer (npm)", counts: {} };
if (fs.existsSync(outPath)) out = JSON.parse(fs.readFileSync(outPath, "utf8"));
for (const t of texts) {
  const k = crypto.createHash("sha256").update(t, "utf8").digest("hex");
  out.counts[k] = encode(t).length;
}
const sorted = {};
for (const k of Object.keys(out.counts).sort()) sorted[k] = out.counts[k];
out.counts = sorted;
fs.writeFileSync(outPath, JSON.stringify(out, null, 0) + "\n");
console.log(`counted ${texts.length} texts, cache now ${Object.keys(sorted).length}`);
