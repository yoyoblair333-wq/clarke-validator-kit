"""Independent check of the live studionet demo and the saved data.

    python3 verify.py            (needs: pyhsslms, dilithium-py, slh-dsa, eth-keys, eth-hash; see requirements.txt)

It does NOT import the pqreg package or the contract. It re-implements the payload encoding and the
registry's rules from the README, and checks every post-quantum signature with OTHER libraries:
LMS with pyhsslms (Russ Housley's RFC 8554 implementation), ML-DSA with dilithium-py, SLH-DSA with the
slh-dsa package, and the operator binding with eth-keys. Then, for every transaction, it predicts
from scratch whether the registry should have accepted it and why, and compares that with what the
studionet leader receipt says. It also recomputes the contract's audit-log head, every number in
data/summary.json, the hashes in MANIFEST.json, and scans for leaked secrets.
"""
import base64
import gzip
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The independent verifiers are hard requirements: a missing library must stop the check, never turn
# into "signature does not verify". `python3 reproduce.py` installs them into ./.venv if needed.
try:
    import dilithium_py.ml_dsa  # noqa: F401
    import eth_hash.auto  # noqa: F401
    import eth_keys  # noqa: F401
    import pyhsslms.pyhsslms  # noqa: F401
    import slhdsa  # noqa: F401
except ImportError as _e:
    sys.exit("verify.py needs the independent verifier libraries (%s). Run `python3 reproduce.py`, which "
             "installs requirements.txt into ./.venv, or `pip install -r requirements.txt`." % _e)
D = os.path.join(HERE, "data")
CTX = b"GLPQREG1"
FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
    return cond


# ------------------------------------------------------------------ independent primitives

def enc_payload(chain, reg, action, wallet, owner, operator, seq, scheme, pk, prev):
    a = lambda x: bytes.fromhex(x[2:] if x.lower().startswith("0x") else x)  # noqa: E731
    return (b"GLPQREG1" + chain.to_bytes(8, "big") + a(reg) + bytes([action]) + a(wallet) + a(owner) + a(operator)
            + seq.to_bytes(4, "big") + scheme.to_bytes(2, "big") + len(pk).to_bytes(2, "big") + pk
            + (bytes.fromhex(prev) if prev else bytes(32)))


def kid_of(scheme, pk):
    return hashlib.sha256(b"GLPQREG1/key" + scheme.to_bytes(2, "big") + pk).hexdigest()


def pq_ok(scheme, pk, msg, sig):
    try:
        if scheme == 0x0101:
            from pyhsslms.pyhsslms import LmsPublicKey
            return bool(LmsPublicKey.deserialize(pk).verify(msg, sig))
        if scheme in (0x0201, 0x0202, 0x0203):
            from dilithium_py.ml_dsa import ML_DSA_44, ML_DSA_65, ML_DSA_87
            impl = {0x0201: ML_DSA_44, 0x0202: ML_DSA_65, 0x0203: ML_DSA_87}[scheme]
            return bool(impl.verify(pk, msg, sig, ctx=CTX))
        import slhdsa
        par = {0x0301: slhdsa.sha2_128s, 0x0302: slhdsa.sha2_128f, 0x0303: slhdsa.shake_128s}[scheme]
        return bool(slhdsa.PublicKey.from_digest(pk, par).verify_pure(msg, sig, ctx=CTX))
    except Exception:  # noqa: BLE001  (a library refusing a malformed input counts as "does not verify")
        return False


def recover(digest32, sig65):
    from eth_hash.auto import keccak
    from eth_keys import keys
    try:
        h = keccak(b"\x19Ethereum Signed Message:\n32" + digest32)
        v = sig65[64] - 27 if sig65[64] >= 27 else sig65[64]
        s = keys.Signature(sig65[:64] + bytes([v]))
        if s.s > 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0:
            return None
        return s.recover_public_key_from_msg_hash(h).to_checksum_address().lower()
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ replay of the live run

def leader(tx):
    lr = (tx.get("consensus_data") or {}).get("leader_receipt")
    return lr[0] if isinstance(lr, list) and lr else (lr or {})


def error_code(tx):
    res = leader(tx).get("result")
    text = json.dumps(res) if not isinstance(res, str) else res
    raw = text
    try:
        raw = base64.b64decode(res).decode("utf-8", "replace") if isinstance(res, str) else text
    except Exception:  # noqa: BLE001
        pass
    m = re.search(r"PQREG (E_[A-Z_]+)", raw) or re.search(r"PQREG (E_[A-Z_]+)", text)
    return m.group(1) if m else None


def replay():
    run = json.load(open(os.path.join(D, "live", "run.json")))
    txs = {}
    with gzip.open(os.path.join(D, "live", "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            r = json.loads(line)
            txs[r["step"]] = r["tx"]                      # last record per step wins (refetch)
    reg = run["contract"]
    chain = run["chain_id"]
    steps = run["steps"]
    order = sorted(steps, key=lambda n: txs[n]["created_at"])   # the chain's own creation time = send order
    deploy = steps["S00_deploy"]
    vals = {v["wallet"].lower(): {"owner": v["owner"].lower(), "operator": v["operator"].lower(), "seq": 0,
                                  "key": None, "status": "none"} for v in json.loads(deploy["args"][0])}
    admin = (txs["S00_deploy"].get("from_address") or txs["S00_deploy"].get("sender") or "").lower()
    keys_seen = {}                                        # kid -> {"scheme","pk","status","wallet"}
    used = {}                                             # (kid, q) -> sha256(msg)
    phase = 0
    head = bytes(32)
    rows = []

    def log(item):
        nonlocal head
        head = hashlib.sha256(head + hashlib.sha256(item).digest()).digest()

    for name in order:
        s = steps[name]
        tx = txs.get(name)
        if not check(tx is not None, name + ": no saved transaction"):
            continue
        execu = leader(tx).get("execution_result")
        got = "ok" if execu == "SUCCESS" else error_code(tx)
        sender = (tx.get("from_address") or tx.get("sender") or "").lower()
        # calldata on chain carries exactly the arguments run.json says were sent
        cd = base64.b64decode((tx.get("data") or {}).get("calldata") or "")
        for a in s["args"]:
            if isinstance(a, str) and len(a) > 40:
                check(a.encode() in cd, name + ": argument not found in on-chain calldata")
        predicted, reason = "ok", ""
        if name == "S00_deploy":
            rows.append((name, s["expect"], predicted, got))
            continue
        method = s.get("method")
        if method == "set_phase":
            if sender != admin:
                predicted = "E_ADMIN"
            elif predicted == "ok":
                phase = max(phase, int(s["args"][0]))
                log(b"phase" + bytes([int(s["args"][0])]))
        elif method == "report_index_reuse":
            kid, msg, sig = s["args"][0], bytes.fromhex(s["args"][1]), bytes.fromhex(s["args"][2])
            q = int.from_bytes(sig[:4], "big")
            k = keys_seen.get(kid)
            d = hashlib.sha256(msg).hexdigest()
            if k is None or (kid, q) not in used or used[(kid, q)] == d or not pq_ok(k["scheme"], k["pk"], msg, sig):
                predicted = "E_NO_EVIDENCE"
            else:
                k["status"] = "compromised"
                v = vals[k["wallet"]]
                if v["key"] == kid:
                    v["status"] = "compromised"
                log(b"reuse" + bytes.fromhex(kid) + q.to_bytes(4, "big") + bytes.fromhex(d))
        else:
            action, wallet, seq, scheme, pkh, nsh, osh, oph = s["args"]
            wallet = wallet.lower()
            pk, nsig, osig, opsig = (bytes.fromhex(x) for x in (pkh, nsh, osh, oph))
            v = vals.get(wallet)
            payload = enc_payload(chain, reg, action, wallet, v["owner"], v["operator"], seq, scheme, pk, v["key"] or "")
            dg = hashlib.sha256(payload).digest()
            kid = kid_of(scheme, pk)
            if sender != v["owner"]:
                predicted = "E_NOT_OWNER"
            elif seq != v["seq"] + 1:
                predicted = "E_SEQ"
            elif recover(dg, opsig) != v["operator"]:
                predicted = "E_OPERATOR_SIG"
            elif action == 1 and v["status"] == "active" or action in (2, 3) and v["status"] != "active":
                predicted = "E_STATE"
            elif action in (1, 2) and kid in keys_seen:
                predicted = "E_DUP_KEY"
            elif action in (1, 2) and scheme == 0x0101 and (kid, int.from_bytes(nsig[:4], "big")) in used:
                predicted = "E_INDEX_REUSE"
            elif action in (1, 2) and not pq_ok(scheme, pk, payload, nsig):
                predicted = "E_POP"
            elif action in (2, 3) and not osig and phase >= 1:
                predicted = "E_LOCKED"
            elif action in (2, 3) and osig and keys_seen[v["key"]]["scheme"] == 0x0101 and \
                    (v["key"], int.from_bytes(osig[:4], "big")) in used:
                predicted = "E_INDEX_REUSE"
                ok_sig = pq_ok(0x0101, keys_seen[v["key"]]["pk"], payload, osig)
                reason = "old-key signature is VALID (%s) but its leaf was already used" % ok_sig
            elif action in (2, 3) and osig and not pq_ok(keys_seen[v["key"]]["scheme"], keys_seen[v["key"]]["pk"], payload, osig):
                predicted = "E_OLD_SIG"
            if predicted == "ok":
                if action in (1, 2) and scheme == 0x0101:
                    used[(kid, int.from_bytes(nsig[:4], "big"))] = dg.hex()
                if action in (2, 3) and osig and keys_seen[v["key"]]["scheme"] == 0x0101:
                    used[(v["key"], int.from_bytes(osig[:4], "big"))] = dg.hex()
                if action in (2, 3):
                    keys_seen[v["key"]]["status"] = "rotated" if action == 2 else "revoked"
                if action in (1, 2):
                    keys_seen[kid] = {"scheme": scheme, "pk": pk, "status": "active", "wallet": wallet}
                    v.update({"key": kid, "status": "active"})
                else:
                    v["status"] = "revoked"
                v["seq"] = seq
                log(payload)
        check(predicted == s["expect"], "%s: independent prediction %s != planned %s" % (name, predicted, s["expect"]))
        check(got == s["expect"], "%s: studionet outcome %s != planned %s" % (name, got, s["expect"]))
        rows.append((name, s["expect"], predicted, got) + ((reason,) if reason else ()))
    return run, txs, rows, head.hex(), vals, keys_seen, used


def main():
    run, txs, rows, head, vals, keys_seen, used = replay()
    for r in rows:
        print("  %-36s expect %-15s independent %-15s studionet %s %s" % (r[0], r[1], r[2], r[3], r[4] if len(r) > 4 else ""))
    reads = json.load(open(os.path.join(D, "live", "reads.json")))
    check(reads["status"]["log_head"] == head, "audit-log head differs from the independent recomputation")
    check(reads["status"]["actions"] == sum(1 for r in rows if r[3] == "ok") - 1, "action count differs")
    for w, v in vals.items():
        rv = reads["validators"][w]
        check(rv["status"] == v["status"] and rv["seq"] == v["seq"] and rv["key_id"] == (v["key"] or ""),
              "final validator state differs for " + w)
    check(len(reads["storage_report"]["per_key"]) == len(keys_seen), "key count differs")
    check(reads["storage_report"]["lms_used"]["entries"] == len(used), "burned LMS leaf count differs")
    for kid, k in keys_seen.items():
        rk = reads["keys"][kid]
        check(rk["pk"] == k["pk"].hex(), "stored public key differs for " + kid[:12])
        check(rk["status"] == k["status"], "key status differs for %s: %s vs %s" % (kid[:12], rk["status"], k["status"]))
    # summary.json numbers
    sp = os.path.join(D, "summary.json")
    if check(os.path.exists(sp), "data/summary.json missing"):
        s = json.load(open(sp))
        check(s["transactions"]["sent"] == len(rows) == run["sent"], "transactions sent")
        check(s["transactions"]["accepted_as_planned"] == sum(1 for r in rows if r[1] == "ok" and r[3] == "ok"), "accepted count")
        check(s["transactions"]["rejected_as_planned"] == sum(1 for r in rows if r[1] != "ok" and r[3] == r[1]), "rejected count")
        check(s["transactions"]["unexpected"] == sum(1 for r in rows if r[3] != r[1]), "unexpected count")
        check(s["storage"]["total_bytes"] == sum(reads["storage_report"][m]["bytes"] for m in ("validators", "keys", "lms_used")),
              "storage total")
        fees = []
        for n, t in txs.items():
            fa = (t.get("data") or {}).get("fee_accounting") or {}
            if fa.get("primary_fee_spent") not in (None, 0, "0"):
                fees.append(int(fa["primary_fee_spent"]))
        if fees:
            check(s["cost"]["fee_spent_wei"]["max"] == max(fees) and s["cost"]["fee_spent_wei"]["min"] == min(fees), "fee range")
    # manifest
    mp = os.path.join(HERE, "MANIFEST.json")
    if check(os.path.exists(mp), "MANIFEST.json missing"):
        man = json.load(open(mp))
        for rel, h in man["files"].items():
            p = os.path.join(HERE, rel)
            check(os.path.exists(p) and hashlib.sha256(open(p, "rb").read()).hexdigest() == h, "manifest mismatch: " + rel)
    # leak scan: no value from keys.json, if present, appears in any file here
    kp = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if os.path.exists(kp):
        secrets = []
        for v in json.load(open(kp)).values():
            if isinstance(v, str):
                secrets.append(v.lower().removeprefix("0x"))
            elif isinstance(v, dict) and v.get("private_key"):
                secrets.append(str(v["private_key"]).lower().removeprefix("0x"))
        secrets = [x for x in secrets if len(x) >= 32]
        for root, dirs, files in os.walk(HERE):
            dirs[:] = [x for x in dirs if x not in ("__pycache__", ".venv", ".pytest_cache")]
            for fn in files:
                p = os.path.join(root, fn)
                blob = open(p, "rb").read()
                if p.endswith(".gz"):
                    blob = gzip.decompress(blob)
                low = blob.lower()
                for sec in secrets:
                    check(sec.encode() not in low, "possible secret in " + os.path.relpath(p, HERE))
    # second derivation of the headline numbers, written from the spec, no shared code with analyze.py
    fees2 = []
    for n, t in txs.items():
        fa = (t.get("data") or {}).get("fee_accounting") or {}
        fees2.append(int(fa["paid_fee_value"]) - int(fa["total_refunded"]))     # paid minus refunded
    codes = {}
    for r in rows:
        if r[3] != "ok":
            codes[r[3]] = codes.get(r[3], 0) + 1
    xv = {"derivation": "verify.py: outcomes predicted from scratch with independent libraries; fee = paid_fee_value - total_refunded",
          "sent": len(rows), "accepted_as_planned": sum(1 for r in rows if r[1] == "ok" and r[3] == "ok"),
          "rejected_as_planned": sum(1 for r in rows if r[1] != "ok" and r[3] == r[1]),
          "independent_predictions_agree": sum(1 for r in rows if r[2] == r[3]),
          "rejections_by_code": codes,
          "fee_wei": {"min": min(fees2), "max": max(fees2), "total": sum(fees2), "distinct": sorted(set(fees2))},
          "log_head": head, "lms_leaves_burned": len(used), "keys": len(keys_seen),
          "storage_total_bytes_chain_read": sum(reads["storage_report"][m]["bytes"] for m in ("validators", "keys", "lms_used"))}
    if os.path.exists(sp):
        c = s["cost"]
        check(xv["fee_wei"]["total"] == c["fee_total_wei"] and xv["fee_wei"]["distinct"] == c["distinct_fees_wei"],
              "fees: paid-minus-refunded disagrees with primary_fee_spent")
        check(xv["rejections_by_code"] == s["rejections_by_code"], "rejection codes disagree")
    json.dump(xv, open(os.path.join(D, "crosscheck_verify.json"), "w"), indent=1, sort_keys=True)
    print("\n%d rows checked; %s" % (len(rows), "ALL CHECKS PASSED" if not FAILS else "%d FAILURES" % len(FAILS)))
    for f in FAILS:
        print("  FAIL:", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
