"""Check glsourcify's pure-Python Keccak-256 and EIP-55 checksum against eth_utils (needs eth-utils installed)."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from glsourcify.keccak import keccak256, to_checksum  # noqa: E402
from eth_utils import keccak, to_checksum_address  # noqa: E402

r = random.Random(20261205)
k = sum(keccak256(d) == keccak(d) for d in (bytes(r.randrange(256) for _ in range(r.randrange(0, 600))) for _ in range(1000)))
c = sum(to_checksum(a) == to_checksum_address(a) for a in ("0x" + bytes(r.randrange(256) for _ in range(20)).hex() for _ in range(1000)))
res = {"keccak256_equal": k, "checksum_equal": c, "n": 1000}
print(f"keccak256 {k}/1000, EIP-55 {c}/1000")
json.dump(res, open(os.path.join(ROOT, "data", "keccak_check.json"), "w"), indent=1)
