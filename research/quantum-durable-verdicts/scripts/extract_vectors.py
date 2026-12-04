#!/usr/bin/env python3
"""Copy the published LMS test vectors into data/vectors/ with their provenance.

  RFC 8554 Appendix F, test cases 1 and 2 (HSS, L=2): the byte arrays in
    cisco/hash-sigs test_testvector.c (Cisco's reference implementation by an RFC 8554
    co-author's employer). rfc-editor.org itself was not reachable from the sandbox; the
    first bytes of each public key were checked against the RFC text with a web reader.
  NIST ACVP sample vectors: usnistgov/ACVP-Server gen-val/json-files/LMS-{keyGen,sigGen,
    sigVer}-1.0/internalProjection.json (prompt + expected answers in one file).

    python scripts/extract_vectors.py --hash-sigs /tmp/qdv/ext/hash-sigs --acvp /tmp/qdv/ext/acvp
"""
import argparse, hashlib, json, os, re, subprocess, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "vectors")


def arrays(src: str, fn: str) -> dict:
    body = src.split(f"bool {fn}(void)")[1].split("\nbool ")[0]
    out = {}
    for name in ("public_key", "message", "signature"):
        m = re.search(r"static const unsigned char " + name + r"\[\] = \{(.*?)\};", body, re.S)
        out[name] = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", m.group(1))).hex()
    return out


def head(repo):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hash-sigs", required=True)
    ap.add_argument("--acvp", required=True)
    a = ap.parse_args()
    os.makedirs(os.path.join(OUT, "acvp"), exist_ok=True)
    path = os.path.join(a.hash_sigs, "test_testvector.c")
    raw = open(path, "rb").read()
    src = raw.decode()
    rfc = {
        "source": "RFC 8554 Appendix F test cases 1 and 2, as byte arrays in cisco/hash-sigs test_testvector.c",
        "repo": "https://github.com/cisco/hash-sigs", "commit": head(a.hash_sigs),
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "cases": {"tc1": arrays(src, "test_testvector_1"), "tc2": arrays(src, "test_testvector_2")},
    }
    json.dump(rfc, open(os.path.join(OUT, "rfc8554_appendix_f.json"), "w"), indent=1)
    meta = {"repo": "https://github.com/usnistgov/ACVP-Server", "commit": head(a.acvp), "files": {}}
    for d in ("LMS-keyGen-1.0", "LMS-sigGen-1.0", "LMS-sigVer-1.0"):
        s = os.path.join(a.acvp, "gen-val", "json-files", d, "internalProjection.json")
        dst = os.path.join(OUT, "acvp", f"{d}.internalProjection.json")
        shutil.copyfile(s, dst)
        meta["files"][os.path.relpath(dst, ROOT)] = {
            "upstream": f"gen-val/json-files/{d}/internalProjection.json",
            "sha256": hashlib.sha256(open(dst, "rb").read()).hexdigest()}
    json.dump(meta, open(os.path.join(OUT, "acvp", "provenance.json"), "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
