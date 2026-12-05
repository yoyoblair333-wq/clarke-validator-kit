// Independent JavaScript verifier for the pq-committee-vrf study.
// Written from the specification in README.md section 2 (not translated from the Python files); its only
// dependency is @noble/hashes (SHA-256, Keccak-256). It shares no code with pqvrf/ or the contract.
//
//   python3 scripts/simulate.py --stream | node js/verify.mjs offline   re-verifies the 480,000 offline proofs,
//                                                                        recomputes 10,000 sqrt and 10,000 linear
//                                                                        committees, recomputes the chi-square tests
//   node js/verify.mjs live                                              re-verifies the on-chain run from saved
//                                                                        calldata (data/live/run.json) and replays
//                                                                        the six tamper cases
// Writes data/crosscheck_js_<mode>.json; exit code 0 only if everything matches.
import { sha256 } from "@noble/hashes/sha2.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const DATA = join(ROOT, "data");
const enc = new TextEncoder();
const TAG = (s) => Uint8Array.from([...enc.encode("GLPQVRF/v1/" + s), 0]);
const T_LEAF = TAG("leaf"), T_NODE = TAG("node"), T_BEACON = TAG("beacon"), T_SCORE = TAG("score"), T_GEN = TAG("genesis");

const hex = (b) => Buffer.from(b).toString("hex");
const unhex = (s) => Uint8Array.from(Buffer.from(s.replace(/^0x/, ""), "hex"));
function cat(...parts) {
  let n = 0; for (const p of parts) n += p.length;
  const o = new Uint8Array(n); let off = 0;
  for (const p of parts) { o.set(p, off); off += p.length; }
  return o;
}
const be = (x, n) => { const o = new Uint8Array(n); let v = BigInt(x); for (let i = n - 1; i >= 0; i--) { o[i] = Number(v & 0xffn); v >>= 8n; } return o; };
const rdU = (b, off, n) => { let v = 0; for (let i = 0; i < n; i++) v = v * 256 + b[off + i]; return v; };
const eq = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const toBig = (b) => BigInt("0x" + (hex(b) || "0"));

// ---- proof: u32 epoch | y (32) | depth sibling hashes; leaf index = epoch - first epoch
class Reject extends Error {}
function verifyProof(root, first, depth, expectEpoch, proof) {
  if (proof.length !== 36 + 32 * depth) throw new Reject("E_LEN");
  const e = rdU(proof, 0, 4);
  if (e !== expectEpoch) throw new Reject("E_EPOCH");
  const idx = e - first;
  if (idx < 0 || idx >= 2 ** depth) throw new Reject("E_EPOCH");
  const y = proof.slice(4, 36);
  let h = sha256(cat(T_LEAF, be(e, 4), y));
  for (let l = 0; l < depth; l++) {
    const s = proof.slice(36 + 32 * l, 68 + 32 * l);
    h = Math.floor(idx / 2 ** l) % 2 === 1 ? sha256(cat(T_NODE, s, h)) : sha256(cat(T_NODE, h, s));
  }
  if (!eq(h, root)) throw new Reject("E_PROOF");
  return y;
}

// ---- weights: floor(sqrt(floor((6*self + 4*delegated) / 10))) in wei
function isqrt(n) {
  if (n < 2n) return n;
  let x = n, y = (x + 1n) >> 1n;
  while (y < x) { x = y; y = (x + n / x) >> 1n; }
  return x;
}
// ---- -log2(u) with 64 fractional bits, u = (score + 1) / 2^256; mantissa kept with 128 fractional bits
function log2fp(x) {
  const n = BigInt(x.toString(2).length - 1);
  const P = 128n;
  let m = n <= P ? x << (P - n) : x >> (n - P);
  let frac = 0n;
  const two = 2n << P;
  for (let i = 0; i < 64; i++) {
    m = (m * m) >> P;
    frac <<= 1n;
    if (m >= two) { m >>= 1n; frac |= 1n; }
  }
  return (n << 64n) | frac;
}
const keyOf = (y, beacon, w) => (((256n << 64n) - log2fp(toBig(sha256(cat(T_SCORE, y, beacon))) + 1n)) << 96n) / w;
function draw(revealed, weights, beacon, k) {        // revealed: Map id -> y
  const ks = [...revealed].map(([i, y]) => [keyOf(y, beacon, weights[i]), i]);
  ks.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : a[1] - b[1]));
  return ks.slice(0, k).map((x) => x[1]);
}
function nextBeacon(e, beacon, revealed) {
  const ids = [...revealed.keys()].sort((a, b) => a - b);
  return sha256(cat(T_BEACON, be(e, 4), beacon, ...ids.flatMap((i) => [be(i, 2), revealed.get(i)])));
}
const genesis = (roots, entropy) => sha256(cat(T_GEN, sha256(cat(...roots)), entropy));

function epochFromBlob(blob, e, beacon, roots, firsts, weights, depth, k, extraWeights) {
  const L = 2 + 36 + 32 * depth;
  if (blob.length % L) throw new Reject("E_LEN");
  const rev = new Map();
  for (let j = 0; j < blob.length; j += L) {
    const i = rdU(blob, j, 2);
    if (!(i in roots)) throw new Reject("E_UNKNOWN");
    if (rev.has(i)) throw new Reject("E_DUP");
    rev.set(i, verifyProof(roots[i], firsts[i], depth, e, blob.slice(j + 2, j + L)));
  }
  const com = draw(rev, weights, beacon, k);
  const other = extraWeights ? draw(rev, extraWeights, beacon, k) : null;
  return { com, other, next: nextBeacon(e, beacon, rev), proofs: rev.size };
}

// ---- chi-square upper tail Q(df/2, x/2) (series / Lentz continued fraction), own implementation
function lgamma(z) {
  const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
  let x = z, y = z, t = x + 5.5; t -= (x + 0.5) * Math.log(t);
  let s = 1.000000000190015; for (const ci of c) s += ci / ++y;
  return -t + Math.log(2.5066282746310005 * s / x);
}
function gammq(a, x) {
  if (x < a + 1) {
    let ap = a, del = 1 / a, sum = del;
    for (let n = 0; n < 1000; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-15) break; }
    return 1 - sum * Math.exp(-x + a * Math.log(x) - lgamma(a));
  }
  let b = x + 1 - a, c = 1e300, d = 1 / b, h = d;
  for (let i = 1; i < 1000; i++) {
    const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
    c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; const del = d * c; h *= del;
    if (Math.abs(del - 1) < 1e-15) break;
  }
  return Math.exp(-x + a * Math.log(x) - lgamma(a)) * h;
}
function chi2(counts, probs) {
  const N = counts.reduce((a, b) => a + b, 0);
  let x = 0; counts.forEach((o, i) => { const e = N * probs[i]; x += (o - e) ** 2 / e; });
  return { x2: x, df: counts.length - 1, p: gammq((counts.length - 1) / 2, x / 2) };
}

function readCsv(p) {
  return readFileSync(p, "utf8").trim().split("\n").slice(1).map((l) => l.split(",").map(Number));
}

// ---------------------------------------------------------------- offline
async function offline() {
  const S = JSON.parse(readFileSync(join(DATA, "offline", "setup.json"), "utf8"));
  const ids = S.ids, depth = S.depth, k = S.k;
  const roots = {}, firsts = {}, wS = {}, wL = {};
  for (const i of ids) { roots[i] = unhex(S.roots[i]); firsts[i] = S.first_epoch; wS[i] = BigInt(S.weights_sqrt[i]); wL[i] = BigInt(S.weights_linear[i]); }
  // the weights in setup.json must themselves follow the rule from the stake
  let weightRule = 0;
  for (const i of ids) {
    if (isqrt((6n * BigInt(S.stake_wei[i])) / 10n) === wS[i] && BigInt(S.stake_wei[i]) === wL[i]) weightRule++;
  }
  let beacon = genesis(ids.map((i) => roots[i]), unhex(S.genesis_entropy_hex));
  const gOk = hex(beacon) === S.genesis_beacon;
  const refS = readCsv(join(DATA, "offline", "committees_sqrt.csv")), refL = readCsv(join(DATA, "offline", "committees_linear.csv"));
  const L = ids.length * (2 + 36 + 32 * depth);
  const chunks = []; for await (const c of process.stdin) chunks.push(c);
  const all = new Uint8Array(Buffer.concat(chunks));
  const streamHash = hex(sha256(all));
  let proofs = 0, matchS = 0, matchL = 0, epochs = 0, rejected = 0;
  const firstS = new Array(ids.length).fill(0), firstL = new Array(ids.length).fill(0), incS = new Array(ids.length).fill(0);
  for (let t = 0; t < S.epochs; t++) {
    const e = S.first_epoch + t;
    const blob = all.subarray(t * L, (t + 1) * L);
    let r;
    try { r = epochFromBlob(blob, e, beacon, roots, firsts, wS, depth, k, wL); } catch (x) { rejected++; continue; }
    proofs += r.proofs; epochs++;
    if (refS[t][0] === e && r.com.every((v, j) => v === refS[t][j + 1])) matchS++;
    if (refL[t][0] === e && r.other.every((v, j) => v === refL[t][j + 1])) matchL++;
    firstS[r.com[0]]++; firstL[r.other[0]]++; r.com.forEach((i) => incS[i]++);
    beacon = r.next;
  }
  const sumW = ids.reduce((a, i) => a + Number(wS[i]), 0), sumL = ids.reduce((a, i) => a + Number(wL[i]), 0);
  const out = {
    stream_bytes: all.length, stream_sha256: streamHash, genesis_beacon_matches: gOk,
    weights_follow_rule: `${weightRule} of ${ids.length}`,
    epochs_checked: epochs, epochs_rejected: rejected, proofs_verified: proofs,
    committees_sqrt_match: `${matchS} of ${S.epochs}`, committees_linear_match: `${matchL} of ${S.epochs}`,
    final_beacon: hex(beacon),
    first_seat_counts_sqrt: firstS, inclusion_counts_sqrt: incS, first_seat_counts_linear: firstL,
    chi2_first_seat_sqrt_vs_sqrt: chi2(firstS, ids.map((i) => Number(wS[i]) / sumW)),
    chi2_first_seat_linear_vs_sqrt: chi2(firstL, ids.map((i) => Number(wS[i]) / sumW)),
    chi2_first_seat_linear_vs_linear: chi2(firstL, ids.map((i) => Number(wL[i]) / sumL)),
  };
  writeFileSync(join(DATA, "crosscheck_js_offline.json"), JSON.stringify(out, null, 1));
  const ok = gOk && rejected === 0 && matchS === S.epochs && matchL === S.epochs && weightRule === ids.length;
  console.log(JSON.stringify({ mode: "offline", ok, proofs_verified: proofs, committees_sqrt_match: out.committees_sqrt_match, committees_linear_match: out.committees_linear_match, chi2_first_seat: out.chi2_first_seat_sqrt_vs_sqrt, chi2_linear_flagged: out.chi2_first_seat_linear_vs_sqrt }));
  return ok;
}

// ---------------------------------------------------------------- live
function live() {
  const R = JSON.parse(readFileSync(join(DATA, "live", "run.json"), "utf8"));
  const depth = R.depth, k = R.k;
  const reg = unhex(R.register_blob_hex);
  const roots = {}, firsts = {}, w = {}, order = [];
  for (let j = 0; j < reg.length; j += 66) {
    const i = rdU(reg, j, 2);
    roots[i] = reg.slice(j + 2, j + 34); firsts[i] = 1;
    w[i] = isqrt((6n * toBig(reg.slice(j + 34, j + 50)) + 4n * toBig(reg.slice(j + 50, j + 66))) / 10n);
    order.push(i);
  }
  order.sort((a, b) => a - b);
  let beacon = genesis(order.map((i) => roots[i]), enc.encode(R.genesis_entropy));
  const genesisOk = hex(beacon) === R.genesis_beacon_onchain;
  const rows = [];
  let proofs = 0;
  for (const ep of R.epochs) {
    let r, err = null;
    try { r = epochFromBlob(unhex(ep.blob_hex), ep.epoch, beacon, roots, firsts, w, depth, k); } catch (x) { err = x.message; }
    const chain = ep.committee_onchain;
    const match = !err && chain && r.com.length === chain.length && r.com.every((v, j) => v === chain[j]);
    const bOk = !err && hex(r.next) === ep.next_beacon_onchain && hex(beacon) === ep.beacon_onchain;
    rows.push({ epoch: ep.epoch, committee_js: r ? r.com : null, committee_onchain: chain, match, beacons_match: bOk, error: err });
    if (!err) { proofs += r.proofs; beacon = r.next; }
  }
  // tamper replay: each blob at the epoch and beacon it was sent against must be rejected with the planned code
  const tam = [];
  for (const t of R.tampers) {
    let code = "ACCEPTED";
    if (t.method === "register_batch") {
      const b = unhex(t.blob_hex);
      code = rdU(b, 0, 2) in roots ? "E_ROOT_COMMITTED" : "ACCEPTED";
    } else {
      try { epochFromBlob(unhex(t.blob_hex), t.epoch, unhex(t.beacon), roots, firsts, w, depth, k); } catch (x) { code = x.message; }
    }
    tam.push({ case: t.case, expected: t.expected, js: code, ok: code === t.expected });
  }
  // keccak-only onion baseline
  const on = [];
  if (R.onion) {
    const last = {};
    const tips = unhex(R.onion.register_blob_hex); const tipList = [];
    for (let j = 0; j < tips.length; j += 34) { last[rdU(tips, j, 2)] = tips.slice(j + 2, j + 34); tipList.push(tips.slice(j + 2, j + 34)); }
    let ob = sha256(cat(T_GEN, sha256(cat(...tipList)), enc.encode("onion" + R.onion.genesis_entropy)));
    for (const ep of R.onion.epochs) {
      const b = unhex(ep.blob_hex); const rev = new Map(); let bad = 0;
      for (let j = 0; j < b.length; j += 34) {
        const i = rdU(b, j, 2), y = b.slice(j + 2, j + 34);
        if (!eq(keccak_256(y), last[i])) bad++;
        rev.set(i, y);
      }
      const com = draw(rev, w, ob, k);
      on.push({ epoch: ep.epoch, keccak_failures: bad, match: bad === 0 && com.every((v, j) => v === ep.committee_onchain[j]) });
      for (const [i, y] of rev) last[i] = y;
      ob = nextBeacon(ep.epoch, ob, rev);
    }
  }
  const out = {
    genesis_beacon_matches: genesisOk, epochs: rows.length, proofs_verified: proofs,
    committees_match: `${rows.filter((r) => r.match).length} of ${rows.length}`,
    beacons_match: `${rows.filter((r) => r.beacons_match).length} of ${rows.length}`,
    tampers_rejected_as_planned: `${tam.filter((t) => t.ok).length} of ${tam.length}`,
    onion_epochs_match: `${on.filter((o) => o.match).length} of ${on.length}`,
    rows, tampers: tam, onion: on,
  };
  writeFileSync(join(DATA, "crosscheck_js_live.json"), JSON.stringify(out, null, 1));
  const ok = genesisOk && rows.every((r) => r.match && r.beacons_match) && tam.every((t) => t.ok) && on.every((o) => o.match);
  console.log(JSON.stringify({ mode: "live", ok, proofs_verified: proofs, committees_match: out.committees_match, tampers: out.tampers_rejected_as_planned, onion: out.onion_epochs_match }));
  return ok;
}

const mode = process.argv[2];
const ok = mode === "offline" ? await offline() : mode === "live" ? live() : (console.error("usage: verify.mjs offline|live"), false);
process.exit(ok ? 0 : 1);
