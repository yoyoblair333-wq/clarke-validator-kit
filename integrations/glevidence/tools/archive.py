#!/usr/bin/env python3
"""
glevidence archive helper: file the exact evidence a GenLayer jury agreed on at a content-addressed
location, and let anyone check a copy against the verdict.

    python tools/archive.py archive <tx_hash> <contract>   take the snapshot out of the transaction
                                                           record, check it against the hash stored in
                                                           the contract, write evidence/sha256/<hash>.*
    python tools/archive.py verify <file-or-url> <sha256>  check any copy (local file or https URL)
    python tools/archive.py cid <file>                     sha256, IPFS CIDv1 and git blob id of a file

The snapshot is taken from the leader's returned value in the transaction record, NOT fetched again:
a second fetch of a volatile page would archive a different page. The helper then checks it against
the record in contract storage (read with `get(id)`), so a tampered or mistaken receipt cannot be
archived. Each archived snapshot gets a manifest beside it:

    evidence/sha256/<sha256>.txt    the snapshot bytes (.bin for a raw profile)
    evidence/sha256/<sha256>.json   record, transaction, contract, network, CIDv1, git blob id, and the
                                    public addresses this file will have

Publishing: commit the evidence/ folder to a public GitHub repository. The file is then at
https://raw.githubusercontent.com/<owner>/<repo>/<commit>/.../evidence/sha256/<sha256>.txt, and
GitHub's own object id for it equals the `git_blob` in the manifest. The CIDv1 is what
`ipfs add --cid-version=1` gives the same file on any IPFS node; pin it there if you run one.
The helper never needs a funded key: reads use a fresh in-memory address that is thrown away.
"""
import argparse
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import gle  # noqa: E402

REPO_RAW = "https://raw.githubusercontent.com/yoyoblair333-wq/clarke-validator-kit/main/integrations/glevidence/"


def summary(r: dict) -> dict:
    """The parts of a decided transaction this kit uses (GenLayer receipt layout, genlayer-py >= 0.19)."""
    out = {"result": str(r.get("result_name") or r.get("result"))}
    cd = r.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    if isinstance(leader, dict):
        out["execution"] = str(leader.get("execution_result"))
        res = leader.get("result")
        if isinstance(res, dict) and isinstance(res.get("payload"), dict):
            out["returned"] = res["payload"].get("readable")
        elif res is not None:
            out["error"] = json.dumps(res, default=str)[:400]
    votes = cd.get("votes")
    if isinstance(votes, dict):
        out["votes"] = sorted(str(v) for v in votes.values())
    out["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    return out


def returned_capture(receipt: dict) -> dict:
    s = summary(receipt)
    ret = s.get("returned")
    obj = json.loads(ret) if isinstance(ret, str) else ret
    if not isinstance(obj, dict) or "evidence" not in obj:
        raise ValueError("this transaction did not return a glevidence capture")
    return obj


def snapshot_of(obj: dict) -> bytes:
    if obj.get("snapshot_b64"):
        return gle.gle_snapshot_bytes({"snapshot_b64": obj["snapshot_b64"]})
    if obj.get("snapshot") is None:
        raise ValueError("no snapshot in the returned value")
    return obj["snapshot"].encode("utf-8")


def manifest(snapshot: bytes, record: dict, tx: str, contract: str, entry_id: int, network: str = "studionet") -> dict:
    sha = gle.gle_sha256(snapshot)
    ext = "bin" if record.get("fmt") == "raw" else "txt"
    rel = f"sha256/{sha}.{ext}"
    return {"schema": "glevidence-archive/1", "sha256": sha, "cid": gle.gle_cid(snapshot),
            "git_blob": gle.gle_git_blob(snapshot), "size": len(snapshot), "file": rel,
            "record": record, "tx": tx, "contract": contract, "entry_id": entry_id, "network": network,
            "addresses": {"github_raw": REPO_RAW + "evidence/" + rel, "ipfs": "ipfs://" + gle.gle_cid(snapshot)}}


def write(outdir: str, snapshot: bytes, man: dict) -> dict:
    path = os.path.join(outdir, man["file"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path) and open(path, "rb").read() != snapshot:
        raise RuntimeError("content-addressed path already holds different bytes")
    with open(path, "wb") as f:
        f.write(snapshot)
    with open(path.rsplit(".", 1)[0] + ".json", "w") as f:
        json.dump(man, f, indent=1, sort_keys=True)
        f.write("\n")
    return man


def archive_capture(obj: dict, onchain: dict, tx: str, contract: str, outdir: str) -> dict:
    """Pure part: check the returned snapshot against the on-chain record, then file it."""
    rec = onchain.get("evidence") if isinstance(onchain, dict) else None
    if not rec:
        raise ValueError("the contract entry has no evidence record")
    snap = snapshot_of(obj)
    chk = gle.gle_verify(rec, snap)
    if not chk["ok"]:
        raise ValueError("snapshot does not match the on-chain record: " + chk["reason"])
    return write(outdir, snap, manifest(snap, rec, tx, contract, int(obj["id"])))


def _client(client=None):
    if client is not None:
        return client
    from eth_account import Account
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    # reads need a "from" address only: a fresh in-memory account, never funded, never stored
    return create_client(chain=studionet, account=create_account(Account.create().key.hex()))


def archive_tx(tx: str, contract: str, outdir: str, client=None) -> dict:
    c = _client(client)
    obj = returned_capture(dict(c.get_transaction(transaction_hash=tx)))
    onchain = c.read_contract(address=contract, function_name="get", args=[int(obj["id"])])
    onchain = json.loads(json.dumps(onchain, default=str))
    return archive_capture(obj, onchain, tx, contract, outdir)


def read_copy(src: str) -> bytes:
    if src.startswith("https://"):
        with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "glevidence-verify"}), timeout=30) as r:
            return r.read()
    return open(src, "rb").read()


def verify_copy(src: str, sha256: str) -> dict:
    b = read_copy(src)
    sha = gle.gle_sha256(b)
    return {"ok": sha == sha256.lower(), "sha256": sha, "cid": gle.gle_cid(b), "git_blob": gle.gle_git_blob(b),
            "size": len(b)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("archive")
    a.add_argument("tx")
    a.add_argument("contract")
    a.add_argument("--out", default=os.path.join(ROOT, "evidence"))
    v = sub.add_parser("verify")
    v.add_argument("src")
    v.add_argument("sha256")
    c = sub.add_parser("cid")
    c.add_argument("file")
    args = ap.parse_args(argv)
    if args.cmd == "archive":
        out = archive_tx(args.tx, args.contract, args.out)
    elif args.cmd == "verify":
        out = verify_copy(args.src, args.sha256)
    else:
        b = open(args.file, "rb").read()
        out = {"sha256": gle.gle_sha256(b), "cid": gle.gle_cid(b), "git_blob": gle.gle_git_blob(b), "size": len(b)}
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
