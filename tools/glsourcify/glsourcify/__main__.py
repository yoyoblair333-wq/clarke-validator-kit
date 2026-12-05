"""glsourcify command line. Standard library only.

  python3 -m glsourcify digest FILE                 canonical digests and refusals for one file
  python3 -m glsourcify canon FILE                  print the canonical document
  python3 -m glsourcify compare ONCHAIN CLAIMED     offline comparison of two files
  python3 -m glsourcify verify --address 0x.. --source FILE [--deploy-tx 0x..]
                               [--constructor JSON | --constructor @file.json] [--rpc URL] [--evidence OUT.json]

Exit status: 0 = verified / match, 1 = not verified / no match, 2 = usage or network error.
"""
import argparse
import json
import sys

from . import core
from .canon import gs_canon, gs_compare


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def main(argv=None):
    p = argparse.ArgumentParser(prog="glsourcify", description="Is this GenLayer contract's source what it claims to be?")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("digest")
    d.add_argument("file")
    c = sub.add_parser("canon")
    c.add_argument("file")
    m = sub.add_parser("compare")
    m.add_argument("onchain")
    m.add_argument("claimed")
    v = sub.add_parser("verify")
    v.add_argument("--address", required=True)
    v.add_argument("--source", required=True)
    v.add_argument("--deploy-tx")
    v.add_argument("--constructor")
    v.add_argument("--rpc", default=core.STUDIONET,
                   help="JSON-RPC endpoint with gen_getContractCode (default: Studionet). "
                        "A GenLayer node's own RPC may work too; untested here.")
    v.add_argument("--evidence", help="write the raw bytes read from the chain (base64) to this JSON file")
    a = p.parse_args(argv)

    if a.cmd == "digest":
        r, _ = gs_canon(_read(a.file))
        print(json.dumps(r, indent=1, sort_keys=True))
        return 0 if r["canon_sha256"] else 1
    if a.cmd == "canon":
        _, doc = gs_canon(_read(a.file))
        if doc is None:
            print("refused", file=sys.stderr)
            return 1
        sys.stdout.write(doc)
        return 0
    if a.cmd == "compare":
        r = gs_compare(_read(a.onchain), _read(a.claimed))
        print(json.dumps(r, indent=1, sort_keys=True))
        return 0 if r["source_match"] in ("EXACT", "EQUIVALENT") else 1
    ctor = None
    if a.constructor:
        ctor = json.loads(_read(a.constructor[1:]) if a.constructor.startswith("@") else a.constructor)
    try:
        verdict, ev = core.verify(a.rpc, a.address, _read(a.source), a.deploy_tx, ctor)
    except Exception as e:  # network or node error
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.evidence:
        with open(a.evidence, "w") as f:
            json.dump({"verdict": verdict, "evidence": ev}, f, indent=1, sort_keys=True)
    print(json.dumps(verdict, indent=1, sort_keys=True))
    return 0 if verdict["verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
