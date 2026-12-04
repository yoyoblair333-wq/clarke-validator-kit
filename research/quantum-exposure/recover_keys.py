#!/usr/bin/env python3
"""Recover the secp256k1 public key from one signed transaction per address.

Reads   data/owner_tx_samples.json  (one raw signed transaction per address,
        as returned by eth_getTransactionByHash / eth_getRawTransactionByHash
        on chain 4221; collected separately, public chain data only)
Writes  data/owner_key_recovery.csv

For each sample it rebuilds the digest the sender signed (legacy, EIP-2930 or
EIP-1559 form), recovers the public key from the signature (r, s and the
recovery value), hashes the key to an address and compares that with the
address the sample was collected for. A public key is not a private key:
nothing here can sign for, or move anything from, any account.

Needs the third-party packages eth-account, eth-keys, eth-utils and rlp
(analyze.py itself stays standard-library only). No network access.

Usage:  python3 recover_keys.py
"""
import csv
import json
import os
import sys
from collections import Counter

import rlp
from eth_account import Account
from eth_keys import keys
from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "data", "owner_tx_samples.json")
OUT = os.path.join(HERE, "data", "owner_key_recovery.csv")
FIELDS = ["address", "role", "tx_hash", "block", "tx_type", "recovered_signer", "public_key_uncompressed",
          "pubkey_address", "matches", "sig_bytes"]


def digest_and_signature(raw):
    """Return (signing digest, recovery value, r, s) for a raw signed transaction."""
    first = raw[0]
    if first in (1, 2):                       # EIP-2930 / EIP-1559: type || rlp([... , yParity, r, s])
        f = rlp.decode(raw[1:])
        return (keccak(bytes([first]) + rlp.encode(f[:-3])), int.from_bytes(f[-3], "big"),
                int.from_bytes(f[-2], "big"), int.from_bytes(f[-1], "big"))
    if first >= 0xc0:                         # legacy: rlp([nonce, gasPrice, gas, to, value, data, v, r, s])
        f = rlp.decode(raw)
        v = int.from_bytes(f[6], "big")
        r, s = int.from_bytes(f[7], "big"), int.from_bytes(f[8], "big")
        if v >= 35:                           # EIP-155 replay protection
            chain_id = (v - 35) // 2
            cid = chain_id.to_bytes((chain_id.bit_length() + 7) // 8, "big")
            return keccak(rlp.encode(f[:6] + [cid, b"", b""])), (v - 35) % 2, r, s
        return keccak(rlp.encode(f[:6])), v - 27, r, s
    raise ValueError("transaction type %d not handled" % first)


def main():
    samples = json.load(open(SAMPLES))["samples"]
    rows = []
    for addr, s in sorted(samples.items()):
        row = {"address": addr, "role": s.get("role"), "tx_hash": s.get("h"), "block": s.get("bn"),
               "tx_type": s.get("type")}
        try:
            raw = bytes.fromhex(s["raw"][2:])
            signer = Account.recover_transaction(s["raw"]).lower()   # library's own recovery, as a second route
            h, v, r, sv = digest_and_signature(raw)
            pk = keys.Signature(vrs=(v, r, sv)).recover_public_key_from_msg_hash(h)
            pk_addr = pk.to_address().lower()
            row.update(recovered_signer=signer, public_key_uncompressed="0x04" + pk.to_bytes().hex(),
                       pubkey_address=pk_addr, matches=str(pk_addr == addr.lower() == signer), sig_bytes=65)
        except Exception as e:  # recorded, not hidden
            row.update(recovered_signer="", public_key_uncompressed="", pubkey_address="",
                       matches="error: " + str(e)[:80], sig_bytes="")
        rows.append(row)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    ok = sum(1 for r in rows if r["matches"] == "True")
    print("samples %d, recovered key hashes to the expected address: %d, not: %d" % (len(rows), ok, len(rows) - ok))
    print(dict(Counter("%s type %s" % (r["role"], r["tx_type"]) for r in rows)))
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
