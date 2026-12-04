#!/usr/bin/env python3
"""Independent check of this study's results. Standard library only; no network; does not
import qdv/ or the contract. It re-implements what it needs from the specifications:

  1. LMS verification (RFC 8554 Algorithms 4b and 6), written separately from qdv/lms.py,
     run first on RFC 8554 Appendix F test case 2's final LMS signature level and on the
     NIST ACVP sigVer vectors, then on every co-signature in data/bundles/.
  2. Committee Merkle membership against the root pinned in data/committee.json (the root
     is also printed in README.md, so a reader years later needs neither this repo's
     history nor the chain to know which keys were the committee).
  3. The verdict hash, the receipt hash chain (seq, prev) and the head the contract reported.
  4. No LMS leaf (public key, q) signing two different receipt bodies.
  5. The negative cases were rejected and the positive ones accepted, read from the raw
     saved transactions (data/txs/*.json.gz), not from tx_table.csv.
  6. Headline numbers in data/summary.json, recomputed from raw files.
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


def merkle_root_of(pub, idx, proof):
    node = hashlib.sha256(b"GLQDV/v1/committee-leaf\x00" + pub).digest()
    for s in proof:
        s = bytes.fromhex(s)
        node = hashlib.sha256(b"GLQDV/v1/committee-node\x00" + (s + node if idx % 2 else node + s)).digest()
        idx //= 2
    return node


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

    # 2-4. bundles
    com = J("data/committee.json")
    root = com["root"]
    readme = open(os.path.join(HERE, "README.md")).read() if os.path.exists(os.path.join(HERE, "README.md")) else ""
    check(root in readme, "committee root is printed in README.md")
    onc = J("data/onchain_records.json")
    bundles = sorted((json.load(open(p)) for p in glob.glob(os.path.join(HERE, "data/bundles/*.json"))),
                     key=lambda b: b["body"]["seq"])
    prev, leaves, n_valid, n_sigs = "00" * 32, {}, 0, 0
    for i, b in enumerate(bundles):
        body, v = b["body"], b["verdict"]
        ok = body["seq"] == i and body["prev"] == prev and body["committee_root"] == root
        ok &= hashlib.sha256(canon(v)).hexdigest() == body["verdict_sha256"] and v["id"] == body["verdict_id"]
        msg = b"GLQDV/v1/verdict-receipt\x00" + canon(body)
        good = set()
        for c in b["cosigs"]:
            pub, sig = bytes.fromhex(c["pub"]), bytes.fromhex(c["sig"])
            if merkle_root_of(pub, c["index"], c["proof"]).hex() == root and len(c["proof"]) == (com["size"] - 1).bit_length() \
                    and pub.hex() == com["public_keys"][c["index"]] and lms_ok(pub, msg, sig):
                good.add(c["index"])
                n_sigs += 1
                key = (c["pub"], int.from_bytes(sig[:4], "big"))
                ok &= leaves.setdefault(key, body["seq"]) == body["seq"]
        ok &= len(good) >= body["threshold"]
        n_valid += ok
        prev = hashlib.sha256(canon(body)).hexdigest()
        ok_onchain = onc["verdicts"][v["id"]]["body"] == body
        check(ok and ok_onchain, f"bundle {v['id']}: chain link, verdict hash, {len(good)} valid LMS co-signatures "
                                 f"(threshold {body['threshold']}), no leaf reuse, body equals on-chain record")
    check(prev == onc["info"]["head"], "hash-chain head equals the contract's head()")
    dep = J("data/deployment.json")
    src = open(os.path.join(HERE, "contracts/pq_verdict_registry.py"), "rb").read()
    check(hashlib.sha256(src).hexdigest() == dep["source_sha256"] and dep["committee_root"] == root,
          "contract file is byte-identical to the deployed source; deployed with the pinned root")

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
        lr = t["consensus_data"]["leader_receipt"][0]
        returned = lr["result"]["status"] == "return"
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
    s = J("data/summary.json")
    check(bad == 0, f"raw transactions: {acc} accepted as expected, {rej} rejected as expected, {bad} unexpected")
    n_neg = sum(1 for r in plan.values() if r.get("tx") and r.get("expect") == "reject")
    check(s["negative_cases_rejected_on_chain"] == f"{rej} of {n_neg}", "summary: negative cases rejected on chain")
    check(s["transactions_sent"] == sum(1 for r in plan.values() if r.get("tx")), "summary: transactions sent")
    for k, sk in (("record", "fee_record_gen"), ("anchor", "fee_anchor_gen"), ("attach3", "fee_attach_3_cosigs_gen"),
                  ("attach2", "fee_attach_2_cosigs_gen"), ("decide", "fee_decide_llm_gen")):
        check(abs(statistics.median(fees[k]) / 1e18 - s[sk]) < 1e-15, f"summary: {sk} = median charged fee of raw '{k}' transactions")
    check(s["offline_bundles_valid"] == n_valid and s["verdicts_recorded"] == len(bundles),
          f"summary: {n_valid} valid bundles of {len(bundles)}")
    check(s["committee"]["root"] == root and s["lms_signature_bytes"] == 900, "summary: committee root and signature size")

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
