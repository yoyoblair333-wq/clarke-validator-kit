#!/usr/bin/env python3
"""Official test vectors: fetch the full upstream files (pinned to a commit, SHA-256 checked),
run every verifier over ALL of them, and write the shipped subset.

    python scripts/vectors.py fetch     # -> $PQCOST_SCRATCH/vec (default /tmp/pqcost/vec), network
    python scripts/vectors.py full      # run all upstream cases -> data/vector_results_full.json
    python scripts/vectors.py subset    # write data/vectors/*.json.gz (what the offline tests use)

Sources (read 4 Dec 2026):
  NIST ACVP-Server, gen-val/json-files, commit c719d09b: ML-DSA-sigVer-FIPS204,
      SLH-DSA-sigVer-FIPS205, SLH-DSA-sigGen-FIPS205 (internalProjection.json, which carries
      the expected result of every case)
  Botan, src/tests/data/pubkey, commit 2bf33f9e: xmss_verify.vec (63 valid signatures,
      21 parameter sets) and xmss_invalid.vec (336 invalid signatures, 12 parameter sets)
Lamport and standalone WOTS+ have no official vectors; they are covered by round-trip and
tamper tests only.
"""
import base64
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import pqv  # noqa: E402
import pqv_sign  # noqa: E402

SCRATCH = os.path.join(os.environ.get("PQCOST_SCRATCH", "/tmp/pqcost"), "vec")
UA = "glkit-research/1.0 (pq-verify-cost)"
ACVP = "https://raw.githubusercontent.com/usnistgov/ACVP-Server/c719d09ba78c58c8a2083f0967c23fafb2e088bc/gen-val/json-files/"
BOTAN = "https://raw.githubusercontent.com/randombit/botan/2bf33f9e7e3188e54ae04f74480488a94fe4123e/src/tests/data/pubkey/"
FILES = {
    "ML-DSA-sigVer-FIPS204.json": (ACVP + "ML-DSA-sigVer-FIPS204/internalProjection.json",
                                   "4854f7925098fab1a5d934ad9d18c7173588257fded326749977630d5fe9173a"),
    "SLH-DSA-sigVer-FIPS205.json": (ACVP + "SLH-DSA-sigVer-FIPS205/internalProjection.json",
                                    "fc63f0985992bad1e68d24a74b3eec2b82199b4a94b06ba7195b61c44ec092d0"),
    "SLH-DSA-sigGen-FIPS205.json": (ACVP + "SLH-DSA-sigGen-FIPS205/internalProjection.json",
                                    "88ebee9d9aa95a38cd4ecf6c0bb63668782c3af9a931acbcd6364f86e6693347"),
    "xmss_verify.vec": (BOTAN + "xmss_verify.vec",
                        "511f78f0fa0faf6b8c908ddacfd2ac7427dbf9e14f040765c18bbf540d57ceff"),
    "xmss_invalid.vec": (BOTAN + "xmss_invalid.vec",
                         "60e22f66ccc2d264754fa1bdaf2396e184390ae92d4d2f75bff9eb512a590d8c"),
}
OUT = os.path.join(ROOT, "data", "vectors")


def path(name):
    return os.path.join(SCRATCH, name)


def fetch():
    os.makedirs(SCRATCH, exist_ok=True)
    for name, (url, sha) in FILES.items():
        p = path(name)
        if not (os.path.exists(p) and hashlib.sha256(open(p, "rb").read()).hexdigest() == sha):
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            data = urllib.request.urlopen(req, timeout=300).read()
            open(p, "wb").write(data)
            time.sleep(3)
        got = hashlib.sha256(open(p, "rb").read()).hexdigest()
        print(name, "OK" if got == sha else "SHA-256 MISMATCH " + got)
        if got != sha:
            sys.exit(1)


def parse_vec(p, sigkey):
    out, cur, note = [], {}, ""
    for line in open(p):
        line = line.rstrip("\n")
        if line.startswith("#"):
            note = line.lstrip("# ").strip()
            continue
        if not line.strip():
            if cur.get(sigkey) is not None:
                out.append(cur)
            cur = {}
            continue
        k, _, v = line.partition("=")
        cur[k.strip()] = v.strip()
        cur["note"] = note
    if cur.get(sigkey) is not None:
        out.append(cur)
    return out


def b64(h):
    return base64.b64encode(bytes.fromhex(h)).decode()


# ------------------------------------------------------------------ run everything

def run_xmss(cases):
    res = []
    for c in cases:
        sig = c.get("Signature", c.get("InvalidSignature"))
        ok = pqv.xmss_verify(bytes.fromhex(c["PublicKey"]), bytes.fromhex(c["Msg"]), bytes.fromhex(sig))
        res.append({"params": c["Params"], "expected": "Signature" in c, "got": ok, "note": c["note"]})
    return res


def run_acvp(d, kind):
    res = []
    for g in d["testGroups"]:
        if g.get("preHash") == "preHash":
            continue                    # HashML-DSA / HashSLH-DSA not implemented
        ps = g["parameterSet"]
        for t in g["tests"]:
            pk, sig = bytes.fromhex(t["pk"]), bytes.fromhex(t["signature"])
            if kind == "mldsa":
                if g["signatureInterface"] == "internal":
                    mu = bytes.fromhex(t["mu"]) if g.get("externalMu") else None
                    ok = pqv.mldsa_verify_internal(ps, pk, bytes.fromhex(t.get("message", "")), sig, mu=mu)
                else:
                    ok = pqv.mldsa_verify(ps, pk, bytes.fromhex(t["message"]), sig, bytes.fromhex(t["context"]))
            else:
                if g["signatureInterface"] == "internal":
                    ok = pqv.slh_verify_internal(ps, pk, bytes.fromhex(t["message"]), sig)
                else:
                    ok = pqv.slh_verify(ps, pk, bytes.fromhex(t["message"]), sig, bytes.fromhex(t["context"]))
            res.append({"params": ps, "tg": g["tgId"], "tc": t["tcId"], "interface": g["signatureInterface"],
                        "external_mu": g.get("externalMu", False), "expected": t["testPassed"], "got": ok,
                        "note": t.get("reason", "")})
    return res


def run_siggen(d, only=("128f",), per_group=3):
    """FIPS 205 signer check: our SLH-DSA signer must reproduce ACVP's signatures byte for byte."""
    res = []
    for g in d["testGroups"]:
        ps = g["parameterSet"]
        if g.get("preHash") == "preHash" or not ps.endswith(only):
            continue
        for t in g["tests"][:per_group]:
            sk, m = bytes.fromhex(t["sk"]), bytes.fromhex(t["message"])
            ar = None if g["deterministic"] else bytes.fromhex(t["additionalRandomness"])
            if g["signatureInterface"] == "internal":
                s = pqv_sign.slh_sign_internal(ps, sk, m, ar)
            else:
                s = pqv_sign.slh_sign(ps, sk, m, bytes.fromhex(t["context"]), ar)
            res.append({"params": ps, "tg": g["tgId"], "tc": t["tcId"], "deterministic": g["deterministic"],
                        "match": s.hex() == t["signature"].lower()})
    return res


def summarise(rows):
    s = {}
    for r in rows:
        k = r["params"]
        e = s.setdefault(k, {"cases": 0, "agree": 0, "valid": 0, "invalid": 0})
        e["cases"] += 1
        e["agree"] += r["got"] == r["expected"]
        e["valid" if r["expected"] else "invalid"] += 1
    return s


def full():
    t0 = time.time()
    out = {"sources": {k: {"url": v[0], "sha256": v[1]} for k, v in FILES.items()}}
    x = run_xmss(parse_vec(path("xmss_verify.vec"), "Signature") + parse_vec(path("xmss_invalid.vec"), "InvalidSignature"))
    m = run_acvp(json.load(open(path("ML-DSA-sigVer-FIPS204.json"))), "mldsa")
    s = run_acvp(json.load(open(path("SLH-DSA-sigVer-FIPS205.json"))), "slh")
    g = run_siggen(json.load(open(path("SLH-DSA-sigGen-FIPS205.json"))))
    out["xmss"] = summarise(x)
    out["mldsa"] = summarise(m)
    out["slh"] = summarise(s)
    out["slh_siggen_128f"] = {"cases": len(g), "match": sum(r["match"] for r in g)}
    tot = len(x) + len(m) + len(s)
    agree = sum(r["got"] == r["expected"] for r in x + m + s)
    out["total"] = {"verify_cases": tot, "agree": agree, "siggen_cases": len(g),
                    "siggen_match": sum(r["match"] for r in g),
                    "skipped": "HashML-DSA / HashSLH-DSA (preHash) groups: not implemented"}
    out["seconds"] = round(time.time() - t0, 1)
    json.dump(out, open(os.path.join(ROOT, "data", "vector_results_full.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out["total"]))


# ------------------------------------------------------------------ shipped subset

def _dump(name, obj):
    os.makedirs(OUT, exist_ok=True)
    with gzip.GzipFile(os.path.join(OUT, name), "wb", mtime=0) as f:
        f.write(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def subset():
    # XMSS: every valid case; invalid cases: one per (h = 10 parameter set, kind of corruption)
    valid = parse_vec(path("xmss_verify.vec"), "Signature")
    inval = parse_vec(path("xmss_invalid.vec"), "InvalidSignature")
    seen, inv = set(), []
    for c in inval:
        kind = c["note"].split(" byte")[0] if c["note"].startswith("Added") else c["note"]
        kind = "Added random prefix" if "prefix" in c["note"] else "Added random suffix" if "suffix" in c["note"] else kind
        if (c["Params"], kind) in seen or "_10_" not in c["Params"]:
            continue
        seen.add((c["Params"], kind))
        inv.append(c)
    xm = [{"params": c["Params"], "msg": b64(c["Msg"]), "pk": b64(c["PublicKey"]),
           "sig": b64(c.get("Signature", c.get("InvalidSignature"))), "valid": "Signature" in c, "note": c["note"]}
          for c in valid + inv]
    _dump("xmss_botan.json.gz", {"source": FILES["xmss_verify.vec"][0] + " + xmss_invalid.vec (subset)", "cases": xm})

    def acvp_subset(fname, keep):
        d = json.load(open(path(fname)))
        cases = []
        for g in d["testGroups"]:
            if g.get("preHash") == "preHash":
                continue
            tests = keep(g)
            for t in tests:
                c = {"params": g["parameterSet"], "tg": g["tgId"], "tc": t["tcId"], "interface": g["signatureInterface"],
                     "external_mu": g.get("externalMu", False), "pk": b64(t["pk"]), "sig": b64(t["signature"]),
                     "valid": t["testPassed"], "note": t.get("reason", "")}
                for k in ("message", "context", "mu"):
                    if k in t:
                        c[k] = b64(t[k])
                cases.append(c)
        return cases

    def one_per_reason(tests):
        seen_r, out = set(), []
        for t in tests:
            if t.get("reason") not in seen_r:
                seen_r.add(t.get("reason"))
                out.append(t)
        return out

    ml = acvp_subset("ML-DSA-sigVer-FIPS204.json", lambda g: one_per_reason(g["tests"]))
    _dump("mldsa_acvp_sigver.json.gz", {"source": FILES["ML-DSA-sigVer-FIPS204.json"][0], "cases": ml})

    def slh_keep(g):
        if g["parameterSet"].endswith(("128s", "128f")):
            return one_per_reason(g["tests"])
        if g["signatureInterface"] == "external":       # bigger sets: one valid + one invalid case
            v = [t for t in g["tests"] if t["testPassed"]][:1]
            iv = [t for t in g["tests"] if not t["testPassed"]][:1]
            return v + iv
        return []
    sl = acvp_subset("SLH-DSA-sigVer-FIPS205.json", slh_keep)
    _dump("slh_acvp_sigver.json.gz", {"source": FILES["SLH-DSA-sigVer-FIPS205.json"][0], "cases": sl})

    d = json.load(open(path("SLH-DSA-sigGen-FIPS205.json")))
    sg = []
    for g in d["testGroups"]:
        if g.get("preHash") == "preHash" or not g["parameterSet"].endswith("128f"):
            continue
        for t in g["tests"][:1]:
            c = {"params": g["parameterSet"], "tg": g["tgId"], "tc": t["tcId"], "interface": g["signatureInterface"],
                 "deterministic": g["deterministic"], "sk": b64(t["sk"]), "message": b64(t["message"]),
                 "sig_sha256": hashlib.sha256(bytes.fromhex(t["signature"])).hexdigest()}
            if "context" in t:
                c["context"] = b64(t["context"])
            if not g["deterministic"]:
                c["addrnd"] = b64(t["additionalRandomness"])
            sg.append(c)
    _dump("slh_acvp_siggen_128f.json.gz", {"source": FILES["SLH-DSA-sigGen-FIPS205.json"][0],
                                           "note": "sk values are NIST's published test keys, not secrets",
                                           "cases": sg})
    print("xmss", len(xm), "mldsa", len(ml), "slh", len(sl), "siggen", len(sg))


if __name__ == "__main__":
    {"fetch": fetch, "full": full, "subset": subset}[sys.argv[1]]()
