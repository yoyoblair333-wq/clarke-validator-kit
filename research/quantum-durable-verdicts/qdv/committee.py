"""The study's co-signer committee: 3 LMS keys, threshold 2, plus one outsider key.

Parameter set: LMS_SHA256_M24_H10 with LMOTS_SHA256_N24_W8 (SHA-256/192, the LMS
parameter family CNSA 2.0 recommends; 1,024 signatures per key; 48-byte public key;
900-byte signature). Seeds live in ~/.config/glkit/keys.json (qdv/keys.py); the next
unused leaf index of each key lives in data/signer_state/ (public, not secret).
"""
import json, os

from . import keys, lms, receipt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "signer_state")
COMMITTEE_FILE = os.path.join(ROOT, "data", "committee.json")
LMS_TYPE = lms.LMS_BY_NAME["LMS_SHA256_M24_H10"].typecode
OTS_TYPE = lms.OTS_BY_NAME["LMOTS_SHA256_N24_W8"].typecode
SIZE, THRESHOLD = 3, 2


def _key(role: str) -> lms.LmsPrivateKey:
    m = lms.LMS[LMS_TYPE].m
    material = bytes.fromhex(keys.get_or_create(role, lambda: os.urandom(16 + m).hex()))
    os.makedirs(STATE, exist_ok=True)
    return lms.LmsPrivateKey(LMS_TYPE, OTS_TYPE, material[:16], material[16:],
                             state_path=os.path.join(STATE, f"{role}.json"))


def load(with_outsider: bool = False):
    signers = [_key(f"qdv-lms-{i}") for i in range(SIZE)]
    pubs = [s.public_key() for s in signers]
    root = receipt.committee_root(pubs).hex()
    info = {"parameter_set": {"lms": lms.LMS[LMS_TYPE].name, "lmots": lms.OTS[OTS_TYPE].name},
            "size": SIZE, "threshold": THRESHOLD, "root": root,
            "public_keys": [p.hex() for p in pubs],
            "leaf_hashes": [receipt.leaf_hash(p).hex() for p in pubs]}
    if os.path.exists(COMMITTEE_FILE):
        old = json.load(open(COMMITTEE_FILE))
        if old["root"] != root:
            raise SystemExit("committee root changed: keys.json no longer matches data/committee.json")
    else:
        json.dump(info, open(COMMITTEE_FILE, "w"), indent=1)
    outsider = _key("qdv-lms-outsider") if with_outsider else None
    return signers, pubs, root, outsider
