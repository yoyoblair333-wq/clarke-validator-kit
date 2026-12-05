"""The study's co-signer committees (receipt format v2).

Parameter set: LMS_SHA256_M24_H10 with LMOTS_SHA256_N24_W8 (SHA-256/192, the LMS
parameter family CNSA 2.0 recommends; 1,024 signatures per key; 48-byte public key;
900-byte signature). Seeds live in ~/.config/glkit/keys.json (qdv/keys.py); the next
unused leaf index of each key lives in data/signer_state/ (public, not secret).

  production  qdv-v2-lms-0..2, threshold 2 of 3. No leaf of these keys has ever signed
              two messages. Pinned in data/committee.json and README.md.
  outsider    qdv-v2-lms-outsider: an LMS key that is NOT in any committee (negative test).
  reuse-test  qdv-v2-reusetest-lms-0, a one-key committee (threshold 1 of 1) on a SEPARATE
              deployment. The leaf-reuse negative test burns one of its leaves on purpose,
              so it is a test key only and shares nothing with the production committee.

The v1 roles (qdv-lms-0..2, qdv-lms-outsider) are retired: the v1 test design published
two signatures from leaf q=3 of qdv-lms-0 (see data/superseded-v1/SUPERSEDED.json).
"""
import json, os

from . import keys, lms, receipt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "signer_state")
LMS_TYPE = lms.LMS_BY_NAME["LMS_SHA256_M24_H10"].typecode
OTS_TYPE = lms.OTS_BY_NAME["LMOTS_SHA256_N24_W8"].typecode

COMMITTEES = {
    "production": {"roles": [f"qdv-v2-lms-{i}" for i in range(3)], "threshold": 2,
                   "file": os.path.join(ROOT, "data", "committee.json")},
    "reusetest": {"roles": ["qdv-v2-reusetest-lms-0"], "threshold": 1,
                  "file": os.path.join(ROOT, "data", "reuse_test", "committee.json")},
}
OUTSIDER_ROLE = "qdv-v2-lms-outsider"
RETIRED_ROLES = ["qdv-lms-0", "qdv-lms-1", "qdv-lms-2", "qdv-lms-outsider"]


def _key(role: str) -> lms.LmsPrivateKey:
    if role in RETIRED_ROLES:
        raise SystemExit(f"{role} is retired (v1); it must not sign again")
    m = lms.LMS[LMS_TYPE].m
    material = bytes.fromhex(keys.get_or_create(role, lambda: os.urandom(16 + m).hex()))
    os.makedirs(STATE, exist_ok=True)
    return lms.LmsPrivateKey(LMS_TYPE, OTS_TYPE, material[:16], material[16:],
                             state_path=os.path.join(STATE, f"{role}.json"))


def load(name: str = "production", with_outsider: bool = False):
    """Returns (signers, pubs, pinned, outsider). pinned = {"root","threshold","size","pin"}."""
    spec = COMMITTEES[name]
    signers = [_key(r) for r in spec["roles"]]
    pubs = [s.public_key() for s in signers]
    pinned = receipt.pinned_params(receipt.committee_root(pubs).hex(), spec["threshold"], len(pubs))
    info = {"format": "GLQDV committee v2", "committee": name,
            "parameter_set": {"lms": lms.LMS[LMS_TYPE].name, "lmots": lms.OTS[OTS_TYPE].name},
            "size": pinned["size"], "threshold": pinned["threshold"], "root": pinned["root"],
            "pin": pinned["pin"],
            "pin_rule": "sha256(b'GLQDV/v2/committee-pin\\x00' || root || u16be(threshold) || u16be(size))",
            "public_keys": [p.hex() for p in pubs],
            "leaf_hashes": [receipt.leaf_hash(p).hex() for p in pubs]}
    if name == "reusetest":
        info["warning"] = ("TEST-ONLY committee. The leaf-reuse negative test deliberately publishes two "
                           "signatures from one leaf of this key; never trust this root or key.")
    if os.path.exists(spec["file"]):
        old = json.load(open(spec["file"]))
        if old["pin"] != pinned["pin"]:
            raise SystemExit(f"{name} committee changed: keys.json no longer matches {spec['file']}")
    else:
        os.makedirs(os.path.dirname(spec["file"]), exist_ok=True)
        json.dump(info, open(spec["file"], "w"), indent=1)
    outsider = _key(OUTSIDER_ROLE) if with_outsider else None
    return signers, pubs, pinned, outsider
