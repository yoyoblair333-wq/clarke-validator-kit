#!/usr/bin/env python3
"""Re-read the validator stake snapshot that this benchmark uses, from a JSON-RPC endpoint.

UNTESTED HERE: written where the chain-4221 RPC is not reachable. The call layouts come
from the staking ABI shipped in genlayer-js (getValidatorsJoined, validatorView,
selectableValidators, validatorsJoinedCount, epoch); selectors were computed with keccak-256
and are listed below so they can be checked with `cast sig`.

Standard library only. Read-only: it sends eth_call / eth_blockNumber / eth_getBlockByNumber
and nothing else. No key, wallet or password is read or needed.

Usage (on the validator server, or anywhere with RPC access):
    python3 refresh_stake_snapshot.py                     # both networks, public RPC
    python3 refresh_stake_snapshot.py --rpc http://127.0.0.1:8545 --out ../data/inputs/validators_refreshed.csv
Then re-run the benchmark on the new file:
    cd .. && python3 run_all.py data/inputs/validators_refreshed.csv
A refreshed run is a new, not pre-registered measurement; keep the original results for comparison.
"""
import argparse
import csv
import json
import sys
import urllib.request

STAKING = {  # from research/three-deployments/data/snapshot.json (block 807,042)
    "clarke": "0x711d111510Af2Bb35c3929b709677a1E9f8ffce2",
    "bradbury": "0xcE16862EAf10B97A0619BeBb662991fb4a52e346",
}
SEL = {
    "validatorsJoinedCount()": "6863c64f",
    "getValidatorsJoined(uint256,uint256)": "799e4e8b",
    "validatorView(address)": "b83f5b39",
    "selectableValidators()": "2d2f135d",
    "epoch()": "900cf0cf",
}
WEI = 10 ** 18


def rpc(url, method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if "error" in out:
        raise RuntimeError(f"{method}: {out['error']}")
    return out["result"]


def call(url, to, sig, args_hex, block):
    data = "0x" + SEL[sig] + args_hex
    res = rpc(url, "eth_call", [{"to": to, "data": data}, block])
    return bytes.fromhex(res[2:])


def word(b, i):
    return int.from_bytes(b[32 * i: 32 * i + 32], "big")


def addr_array(b):
    off = word(b, 0) // 32
    n = word(b, off)
    return ["0x" + b[32 * (off + 1 + k) + 12: 32 * (off + 2 + k)].hex() for k in range(n)]


def u256(x):
    return format(x, "064x")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rpc", default="https://rpc.testnet-chain.genlayer.com")
    ap.add_argument("--networks", default="clarke,bradbury")
    ap.add_argument("--out", default="validators_refreshed.csv")
    a = ap.parse_args()
    head = int(rpc(a.rpc, "eth_blockNumber", []), 16)
    block = hex(head)
    blk = rpc(a.rpc, "eth_getBlockByNumber", [block, False])
    rows = []
    for net in a.networks.split(","):
        st = STAKING[net]
        ep = word(call(a.rpc, st, "epoch()", "", block), 0)
        n = word(call(a.rpc, st, "validatorsJoinedCount()", "", block), 0)
        joined = addr_array(call(a.rpc, st, "getValidatorsJoined(uint256,uint256)", u256(0) + u256(max(n, 1)), block))
        try:
            selectable = {x.lower() for x in addr_array(call(a.rpc, st, "selectableValidators()", "", block))}
        except Exception as e:  # may revert in epoch 0
            print(f"{net}: selectableValidators() unavailable ({e}); selectable left blank", file=sys.stderr)
            selectable = None
        for v in joined:
            b = call(a.rpc, st, "validatorView(address)", "0" * 24 + v[2:].lower(), block)
            # tuple: eBanned, ePrimed, vStake, vShares, dStake, dShares, vDeposit, vWithdrawal, hasUnclaimedRewards
            rows.append(dict(network=net, name="", validator_wallet=v.lower(),
                             self_stake_gen=f"{word(b, 2) / WEI:.3f}", delegated_stake_gen=f"{word(b, 4) / WEI:.3f}",
                             banned_until_epoch=word(b, 0),
                             selectable="" if selectable is None else int(v.lower() in selectable)))
        print(f"{net}: epoch {ep}, {len(joined)} joined (count {n}), "
              f"{'?' if selectable is None else len(selectable)} selectable", file=sys.stderr)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"block {head} (timestamp {int(blk['timestamp'], 16)}): wrote {len(rows)} rows to {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
