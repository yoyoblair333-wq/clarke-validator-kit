#!/usr/bin/env python3
"""Independent check of this study's results. Standard library only; no network; does not
import qdv/ or the contract. It re-implements what it needs from the specifications:

  1. LMS verification (RFC 8554 Algorithms 4b and 6), written separately from qdv/lms.py,
     run first on RFC 8554 Appendix F test case 2's final LMS signature level and on the
     NIST ACVP sigVer vectors, then on every co-signature in data/bundles/.
  2. The pinned committee: the Merkle root is rebuilt from the public keys (format v2:
     EMPTY-leaf padding, no duplicated nodes, no duplicate keys) and the pin
     H(PIN_TAG || root || threshold || size) is recomputed. Threshold and size are taken
     from the pin, never from a receipt body. Root and pin are printed in README.md.
  3. The verdict hash, the receipt hash chain (seq, prev) and the head the contract reported.
  4. One-time keys: no (public key, q) appears twice among the bundles, and, across EVERY
     signature published in raw transaction calldata (accepted or rejected), no production
     leaf carries two different signatures. The reuse-test key shows exactly the one leaf it
     burned by design, and the superseded v1 data shows its burned leaf (key 0, q = 3).
  5. The negative cases were rejected and the positive ones accepted, read from the raw
     saved transactions (data/txs/*.json.gz), not from tx_table.csv.
  6. Headline numbers in data/summary.json, recomputed from raw files, and the README's
     copies of the run-dependent ones.
  7. MANIFEST.json hashes.

    python3 verify.py        # exit status 0 = everything checked out
"""
import base64, csv, glob, gzip, hashlib, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def J(p):
    return json.load(open(os.path.join(HERE, p)))


# ------------------------------------------------------------- LMS, from RFC 8554 text
def H(fam_n, data):
    n = fam_n
    return hashlib.sha256(data).digest()[:n]


def ots_params(t):
    # SHA-256 types only (RFC 8554 1-4: n=32; RFC 9858 5-8: n=24): (n, w)
    table = {1: (32, 1), 2: (32, 2), 3: (32, 4), 4: (32, 8), 5: (24, 1), 6: (24, 2), 7: (24, 4), 8: (24, 8)}
    n, w = table[t]
    u = (8 * n + w - 1) // w
    v = (((2 ** w - 1) * u).bit_length() + w - 1) // w
    return n, w, u + v, 16 - v * w


def lms_params(t):
    table = {5: (32, 5), 6: (32, 10), 7: (32, 15), 8: (32, 20), 9: (32, 25),
             10: (24, 5), 11: (24, 10), 12: (24, 15), 13: (24, 20), 14: (24, 25)}
    return table[t]


def digit(S, i, w):
    byte = S[i * w // 8]
    shift = 8 - (w * (i % (8 // w)) + w)
    return (byte >> shift) & ((1 << w) - 1)


def lms_ok(pub, msg, sig):
    try:
        ltype, otype = int.from_bytes(pub[:4], "big"), int.from_bytes(pub[4:8], "big")
        m, h = lms_params(ltype)
        n, w, p, ls = ots_params(otype)
        if n != m or len(pub) != 24 + m:
            return False
        I, root = pub[8:24], pub[24:]
        q = int.from_bytes(sig[:4], "big")
        ots = sig[4:8 + n + p * n]
        if int.from_bytes(ots[:4], "big") != otype or q >= 2 ** h:
            return False
        rest = sig[8 + n + p * n:]
        if int.from_bytes(rest[:4], "big") != ltype or len(rest) != 4 + h * m:
            return False
        path = [rest[4 + k * m: 4 + (k + 1) * m] for k in range(h)]
        C, y = ots[4:4 + n], [ots[4 + n + k * n: 4 + n + (k + 1) * n] for k in range(p)]
        Qh = H(n, I + q.to_bytes(4, "big") + b"\x81\x81" + C + msg)
        cks = sum((2 ** w - 1) - digit(Qh, k, w) for k in range((8 * n + w - 1) // w)) << ls
        full = Qh + (cks & 0xFFFF).to_bytes(2, "big")
        z = b""
        for k in range(p):
            t = y[k]
            for j in range(digit(full, k, w), 2 ** w - 1):
                t = H(n, I + q.to_bytes(4, "big") + k.to_bytes(2, "big") + bytes([j]) + t)
            z += t
        K = H(n, I + q.to_bytes(4, "big") + b"\x80\x80" + z)
        r = 2 ** h + q
        node = H(m, I + r.to_bytes(4, "big") + b"\x82\x82" + K)
        for k in range(h):
            left, right = (path[k], node) if r % 2 else (node, path[k])
            r //= 2
            node = H(m, I + r.to_bytes(4, "big") + b"\x83\x83" + left + right)
        return node == root
    except (KeyError, IndexError, ValueError):
        return False


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


LEAF = b"GLQDV/v2/committee-leaf\x00"
NODE = b"GLQDV/v2/committee-node\x00"
EMPTY = hashlib.sha256(b"GLQDV/v2/committee-empty\x00").digest()
PIN = b"GLQDV/v2/committee-pin\x00"
PREFIX = b"GLQDV/v2/verdict-receipt\x00"


def sha(b):
    return hashlib.sha256(b).digest()


def tree_root(pubs):
    if len(set(pubs)) != len(pubs):
        return None
    width = 1
    while width < len(pubs):
        width *= 2
    level = [sha(LEAF + p) for p in pubs] + [EMPTY] * (width - len(pubs))
    while len(level) > 1:
        level = [sha(NODE + level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def pin_of(root, threshold, size):
    return sha(PIN + root + threshold.to_bytes(2, "big") + size.to_bytes(2, "big"))


def merkle_ok(root, pub, idx, proof, size):
    if not 0 <= idx < size or len(proof) != (size - 1).bit_length():
        return False
    node = sha(LEAF + pub)
    for s in proof:
        s = bytes.fromhex(s)
        node = sha(NODE + (s + node if idx % 2 else node + s))
        idx //= 2
    return node == root


def blob_cosigs(b):
    """Decode the attach() blob (count | per co-signature: u16 idx, u16 len, pub, u8 depth, proofs, u32 len, sig)."""
    n, off, out = b[0], 1, []
    for _ in range(n):
        idx = int.from_bytes(b[off:off + 2], "big")
        pl = int.from_bytes(b[off + 2:off + 4], "big")
        pub = b[off + 4:off + 4 + pl]
        off += 4 + pl
        depth = b[off]
        off += 1 + 32 * depth
        sl = int.from_bytes(b[off:off + 4], "big")
        sig = b[off + 4:off + 4 + sl]
        off += 4 + sl
        out.append((idx, pub, sig))
    if off != len(b):
        raise ValueError("trailing bytes")
    return out


def raw_attach_sigs(txdir):
    """Every (pub, sig) inside every attach() calldata saved under txdir, read from the raw tx."""
    out = []
    for f in sorted(glob.glob(os.path.join(txdir, "*.json.gz"))):
        t = json.load(gzip.open(f))
        lr = [x for x in t["consensus_data"]["leader_receipt"] if x.get("mode") == "leader"][0]
        call = json.loads(lr["calldata"]["readable"])
        if call.get("") != "attach":
            continue
        for idx, pub, sig in blob_cosigs(bytes.fromhex(call["args"][1])):
            out.append((pub.hex(), sig.hex(), os.path.basename(f)[:-8]))
    return out


def burned(published, pubs):
    groups = {}
    for pub, sig, where in published:
        if pub in pubs:
            groups.setdefault((pub, int(sig[:8], 16)), set()).add(sig)
    return sorted((pubs.index(p), q) for (p, q), sigs in groups.items() if len(sigs) > 1), len(groups)


def hss_last_level(pub, sig):
    """RFC 8554 TC2: check the final LMS signature (bottom level) against the signed child key."""
    off = 4
    o = int.from_bytes(sig[off + 4:off + 8], "big")
    n, w, p, ls = ots_params(o)
    lt = int.from_bytes(sig[off + 8 + n + p * n: off + 12 + n + p * n], "big")
    m, h = lms_params(lt)
    sl = 4 + (4 + n + p * n) + 4 + h * m
    first = sig[off:off + sl]
    child = sig[off + sl: off + sl + 24 + m]
    return first, child, sig[off + sl + 24 + m:]


def main():
    # 1. the verifier itself against published vectors
    tc = J("data/vectors/rfc8554_appendix_f.json")["cases"]
    for name, c in tc.items():
        pk, msg, sig = (bytes.fromhex(c[k]) for k in ("public_key", "message", "signature"))
        first, child, last = hss_last_level(pk, sig)
        check(lms_ok(pk[4:], child, first) and lms_ok(child, msg, last) and not lms_ok(child, msg + b"x", last),
              f"RFC 8554 Appendix F {name}: both LMS levels verify, altered message fails")
    sv = J("data/vectors/acvp/LMS-sigVer-1.0.internalProjection.json")
    res = [lms_ok(bytes.fromhex(g["publicKey"]), bytes.fromhex(t["message"]), bytes.fromhex(t["signature"])) == t["testPassed"]
           for g in sv["testGroups"] for t in g["tests"]]
    check(all(res), f"NIST ACVP LMS sigVer: {sum(res)} of {len(res)} expected results")
    sg = J("data/vectors/acvp/LMS-sigGen-1.0.internalProjection.json")
    res = [lms_ok(bytes.fromhex(g["publicKey"]), bytes.fromhex(t["message"]), bytes.fromhex(t["signature"]))
           for g in sg["testGroups"] for t in g["tests"]]
    check(all(res), f"NIST ACVP LMS sigGen signatures verify: {sum(res)} of {len(res)}")

    # 2. pinned committee
    com = J("data/committee.json")
    pubs = [bytes.fromhex(p) for p in com["public_keys"]]
    root_b = tree_root(pubs)
    root = com["root"]
    T, N = com["threshold"], com["size"]
    pin = pin_of(bytes.fromhex(root), T, N).hex()
    check(root_b is not None and root_b.hex() == root and N == len(pubs) and 1 <= T <= N and pin == com["pin"],
          f"committee: root rebuilt from {len(pubs)} keys (v2 tree), pin recomputed, threshold {T} of {N}")
    readme = open(os.path.join(HERE, "README.md")).read() if os.path.exists(os.path.join(HERE, "README.md")) else ""
    check(root in readme and pin in readme, "committee root and pin are printed in README.md")

    # 3-4. bundles
    onc = J("data/onchain_records.json")
    bundles = sorted((json.load(open(p)) for p in glob.glob(os.path.join(HERE, "data/bundles/*.json"))),
                     key=lambda b: b["body"]["seq"])
    prev, leaves, n_valid, n_sigs = "00" * 32, {}, 0, 0
    for i, b in enumerate(bundles):
        body, v = b["body"], b["verdict"]
        ok = body["seq"] == i and body["prev"] == prev and body["v"] == 2
        ok &= (body["committee_root"], body["committee_pin"], body["threshold"], body["committee_size"]) == (root, pin, T, N)
        ok &= hashlib.sha256(canon(v)).hexdigest() == body["verdict_sha256"] and v["id"] == body["verdict_id"]
        msg = PREFIX + canon(body)
        good, good_pubs = set(), set()
        for c in b["cosigs"]:
            pub, sig = bytes.fromhex(c["pub"]), bytes.fromhex(c["sig"])
            if c["index"] in good or c["pub"] in good_pubs:
                ok = False
                continue
            if merkle_ok(root_b, pub, c["index"], c["proof"], N) and lms_ok(pub, msg, sig):
                good.add(c["index"])
                good_pubs.add(c["pub"])
                n_sigs += 1
                key = (c["pub"], int.from_bytes(sig[:4], "big"))
                ok &= key not in leaves
                leaves[key] = body["seq"]
        ok &= len(good) >= T
        n_valid += ok
        prev = hashlib.sha256(canon(body)).hexdigest()
        ok_onchain = onc["verdicts"][v["id"]]["body"] == body
        check(ok and ok_onchain, f"bundle {v['id']}: chain link, verdict hash, {len(good)} valid LMS co-signatures "
                                 f"(pinned threshold {T}), no (key, q) seen twice, body equals on-chain record")
    check(prev == onc["info"]["head"] and onc["info"]["committee_pin"] == pin, "hash-chain head and pin equal the contract's info()")
    src = open(os.path.join(HERE, "contracts/pq_verdict_registry.py"), "rb").read()
    rcom = J("data/reuse_test/committee.json")
    for name, d, c in (("production", J("data/deployment.json"), com), ("reuse-test", J("data/reuse_test/deployment.json"), rcom)):
        check(hashlib.sha256(src).hexdigest() == d["source_sha256"] and d["committee_pin"] == c["pin"]
              and (d["threshold"], d["committee_size"]) == (c["threshold"], c["size"]),
              f"{name} deployment: contract file byte-identical to the deployed source; deployed with the pinned parameters")

    # one-time keys across every published signature, from raw calldata
    old = J("data/superseded-v1/committee.json")
    rpubs = rcom["public_keys"]
    check(not (set(com["public_keys"]) & set(rpubs)) and not (set(com["public_keys"]) & set(old["public_keys"]))
          and old["root"] != root and tree_root([bytes.fromhex(p) for p in rpubs]).hex() == rcom["root"],
          "production keys are new: none shared with the reuse-test committee or the superseded v1 committee")
    pub_raw = raw_attach_sigs(os.path.join(HERE, "data/txs"))
    for f in sorted(glob.glob(os.path.join(HERE, "data/cosigs/anchor_*.hex"))):     # anchors carry a hash on chain
        blob = bytes.fromhex(open(f).read().strip())
        check(hashlib.sha256(blob).hexdigest() == json.load(open(f + ".json"))["blob_sha256"],
              f"{os.path.basename(f)}: saved bundle hashes to the anchored value")
        pub_raw += [(p.hex(), s.hex(), os.path.basename(f)) for _, p, s in blob_cosigs(blob)]
    b_prod, n_prod = burned(pub_raw, com["public_keys"])
    b_rt, _ = burned(pub_raw, rpubs)
    check(not b_prod, f"production one-time keys: {n_prod} leaves published (accepted and rejected tx), 0 with two signatures")
    check(len(b_rt) == 1, f"reuse-test key: exactly 1 leaf burned, by design ({b_rt})")
    b_old, _ = burned(raw_attach_sigs(os.path.join(HERE, "data/superseded-v1/txs")), old["public_keys"])
    sup = J("data/superseded-v1/SUPERSEDED.json")
    check(b_old == [(0, 3)] and sup["burned"] == {"key_index": 0, "q": 3} and old["root"] == sup["root"]
          and "do not trust" in sup["status"].lower(),
          "superseded v1: raw calldata shows key 0 burned at q = 3, and the folder is labelled do-not-trust")

    # 5. raw transactions
    plan = {}
    for line in open(os.path.join(HERE, "data/tx_log.jsonl")):
        r = json.loads(line)
        plan.setdefault(r["job"], {}).update(r)
    acc = rej = bad = 0
    fees = {}
    for job, r in plan.items():
        if not r.get("tx"):
            continue
        t = json.load(gzip.open(os.path.join(HERE, "data/txs", job.replace(":", "_") + ".json.gz")))
        lr = [x for x in t["consensus_data"]["leader_receipt"] if x.get("mode") == "leader"][0]
        returned = lr["result"]["status"] == "return"
        if r.get("expect") == "reject":
            msg = base64.b64decode(lr["result"].get("raw") or "")[1:].decode("utf-8", "replace")
            want = {"neg-below-threshold": "below threshold", "neg-tampered-sig": "invalid LMS signature",
                    "neg-wrong-body": "invalid LMS signature", "neg-outsider-key": "key not in committee",
                    "neg-duplicate-key": "duplicate signer", "neg-leaf-reuse": "LMS leaf already used"}[job.split(":")[0]]
            reasons_ok = want in msg
            bad += not reasons_ok
        if r.get("expect") == "reject":
            rej += not returned
            bad += returned
        else:
            acc += returned
            bad += not returned
        fa = t["data"]["fee_accounting"]
        key = r["kind"] if r.get("expect") != "reject" else "rejected"
        if r["kind"] == "attach" and r.get("expect") != "reject":
            key = f"attach{r['n_cosigs']}"
        fees.setdefault(key, []).append(int(fa["primary_fee_spent"]) + int(fa.get("message_fee_consumed") or 0))
        fees.setdefault("llm" if r["kind"] == "decide" else "non-llm", []).append(fees[key][-1])
    s = J("data/summary.json")
    check(bad == 0, f"raw transactions: {acc} accepted as expected, {rej} rejected as expected (each with the intended "
                    f"error), {bad} unexpected")
    n_neg = sum(1 for r in plan.values() if r.get("tx") and r.get("expect") == "reject")
    check(s["negative_cases_rejected_on_chain"] == f"{rej} of {n_neg}", "summary: negative cases rejected on chain")
    check(s["transactions_sent"] == sum(1 for r in plan.values() if r.get("tx")), "summary: transactions sent")
    for k, sk in (("record", "fee_record_gen"), ("anchor", "fee_anchor_gen"), ("attach3", "fee_attach_3_cosigs_gen"),
                  ("attach2", "fee_attach_2_cosigs_gen"), ("decide", "fee_decide_llm_gen")):
        check(abs(statistics.median(fees[k]) / 1e18 - s[sk]) < 1e-15, f"summary: {sk} = median charged fee of raw '{k}' transactions")
    for k, lo, hi in (("non-llm", "fee_non_llm_gwei_min", "fee_non_llm_gwei_max"),
                      ("llm", "fee_llm_decide_gwei_min", "fee_llm_decide_gwei_max")):
        check(abs(min(fees[k]) / 1e9 - s[lo]) < 1e-3 and abs(max(fees[k]) / 1e9 - s[hi]) < 1e-3,
              f"summary: {k} fee range {s[lo]:,.0f}-{s[hi]:,.0f} Gwei from raw transactions")
    for txt in (f"{s['fee_llm_decide_gwei_min']:,.0f}", f"{s['fee_llm_decide_gwei_max']:,.0f}",
                f"{s['fee_non_llm_gwei_min']:,.0f}", f"{s['offline_check_ms_all_bundles']} ms"):
        check(txt in readme, f"README quotes the recorded value '{txt}' from data/summary.json")
    check(s["offline_bundles_valid"] == n_valid and s["verdicts_recorded"] == len(bundles),
          f"summary: {n_valid} valid bundles of {len(bundles)}")
    check(s["committee"] == {"root": root, "threshold": T, "size": N, "pin": pin} and s["lms_signature_bytes"] == 900,
          "summary: pinned committee and signature size")
    check(s["production_leaves_burned"] == 0 and s["reuse_test_leaves_burned_by_design"] == 1,
          "summary: leaf audit (0 production leaves burned; 1 test leaf burned by design)")

    # 6. CBOM well-formed (schema validation itself is in tests/, it needs jsonschema)
    cb = J("data/cbom.cdx.json")
    refs = {c["bom-ref"] for c in cb["components"]}
    check(cb["bomFormat"] == "CycloneDX" and cb["specVersion"] == "1.6"
          and all(d["ref"] in refs | {"genlayer-public-stack"} and set(d["dependsOn"]) <= refs for d in cb["dependencies"]),
          "CBOM: CycloneDX 1.6, every dependency reference resolves")
    inv = list(csv.DictReader(open(os.path.join(HERE, "data/inventory.csv"))))
    check(len(inv) == s["inventory_rows"], f"inventory: {len(inv)} rows")

    # 7. manifest
    man = J("MANIFEST.json")
    badf = [p for p, m in man["files"].items()
            if hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest() != m["sha256"]]
    check(not badf, f"MANIFEST.json: {len(man['files'])} files, {len(badf)} mismatched")
    print(f"\n{len(FAILS)} failure(s)")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
