#!/usr/bin/env python3
"""Write watchlist.json for glv-protocol-watch from a genlayer-networks checkout (standard library only).

    python3 make_watchlist.py <genlayer-networks checkout at f1f0c92> [out.json]

The same selection as the dashboard's scripts/extract-protocol-abis.mjs (clarke-network-dashboard,
docs/PROTOCOL_CHANGES.md "What is watched"), per deployment folder (clarke, bradbury-phase-3):
  proxies   every book key K with a "KImplementation" key; keys at one address are one proxy. Its events are
            the three ERC-1967 events plus the watched events its own artifact declares (DeepthoughtReserve
            also takes DeepthoughtReservePlaceholder). Field names come from the artifact (the factories call
            the BeaconUpgraded field newImplementation or implementation).
  admins    every "...ProxyAdmin" key (OpenZeppelin v5 ProxyAdmin: OwnershipTransferred).
  beacons   VestingBeacon, ValidatorWalletBeacon (Upgraded, OwnershipTransferred).
  plain     GovernancePause, from its artifact.
  readme    deployer and owner, manifest commitment (README.md).
  names     staking selectors, "..._ROLE" role hashes, book-key hashes.
Every declaration of a watched event in either folder must have the standard signature and indexed flags.
"""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glv_protocol_watch import khex  # noqa: E402

WATCHED = ["Upgraded", "AdminChanged", "BeaconUpgraded", "Initialized", "OwnershipTransferStarted", "OwnershipTransferred",
           "RoleGranted", "RoleRevoked", "AddressUpdated", "ProtocolSealed", "ProtocolPauseBound", "FacetSet", "FacetBatchApplied", "Paused", "Unpaused"]
ERC1967 = ["Upgraded", "AdminChanged", "BeaconUpgraded"]
FOLDERS = {"clarke": "clarke", "bradbury": "bradbury-phase-3"}
BEACONS = {"VestingBeacon": "VestingBlueprint", "ValidatorWalletBeacon": "ValidatorWalletBlueprint"}


def I(name, typ, indexed):
    return {"name": name, "type": typ, "indexed": indexed}


STD = {
    "Upgraded": [I("implementation", "address", True)],
    "AdminChanged": [I("previousAdmin", "address", False), I("newAdmin", "address", False)],
    "BeaconUpgraded": [I("beacon", "address", True)],
    "OwnershipTransferred": [I("previousOwner", "address", True), I("newOwner", "address", True)],
}


def canon(i):
    t = i["type"]
    if t.startswith("tuple"):
        return "(%s)%s" % (",".join(canon(c) for c in i["components"]), t[5:])
    return t


def sig(name, inputs):
    return "%s(%s)" % (name, ",".join(canon(i) for i in inputs))


def main(argv):
    root = argv[1]
    out_path = argv[2] if len(argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchlist.json")
    commit = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    files = {}
    events = {n: {"inputs": ins} for n, ins in STD.items()}

    def shape(ins):
        return [(canon(i), bool(i.get("indexed"))) for i in ins]

    out = {"source": {"repo": "genlayerlabs/genlayer-networks", "commit": commit, "files": files}, "watched": WATCHED, "deployments": {}}
    for dep, folder in FOLDERS.items():
        bp = os.path.join(root, folder, "testnet_deployments.json")
        raw = open(bp, "rb").read()
        files[folder + "/testnet_deployments.json"] = hashlib.sha256(raw).hexdigest()
        (_, sets), = json.loads(raw).items()
        (_, c), = sets.items()
        book = {k: v.lower() for k, v in c.items()}
        abis, by_name = {}, {}
        for p in sorted(glob.glob(os.path.join(root, folder, "abi", "**", "*.json"), recursive=True)):
            rel = os.path.relpath(p, root)
            data = open(p, "rb").read()
            files[rel] = hashlib.sha256(data).hexdigest()
            abis[p] = json.loads(data)["abi"]
            by_name.setdefault(os.path.basename(p)[:-5], []).append(p)
            for e in abis[p]:
                if e["type"] == "event" and e["name"] in WATCHED:
                    ins = [{"name": i["name"], "type": canon(i), "indexed": bool(i.get("indexed"))} for i in e["inputs"]]
                    if e["name"] in events:
                        if shape(events[e["name"]]["inputs"]) != shape(ins):
                            raise SystemExit("%s: %s declared differently" % (rel, e["name"]))
                    else:
                        events[e["name"]] = {"inputs": ins}

        def declared(name):
            ps = by_name.get(name, [])
            if len(ps) > 1:
                raise SystemExit("%s: two artifacts named %s" % (folder, name))
            if not ps:
                return None
            evs = [e for e in abis[ps[0]] if e["type"] == "event" and e["name"] in WATCHED]
            names = {}
            for e in evs:
                n = [i["name"] for i in e["inputs"]]
                if n != [i["name"] for i in events[e["name"]]["inputs"]]:
                    names[e["name"]] = n
            return {"events": [e["name"] for e in evs], "names": names}

        by_addr = {}
        for k in book:
            if k + "Implementation" in book:
                by_addr.setdefault(book[k], []).append(k)
        for a, ks in by_addr.items():
            for k in book:
                if book[k] == a and k not in ks:
                    ks.append(k)
        proxies = []
        for a, keys in by_addr.items():
            with_impl = [k for k in keys if k + "Implementation" in book]
            ev, fn = set(ERC1967), {}
            for k in keys + (["DeepthoughtReservePlaceholder"] if "DeepthoughtReserve" in keys else []):
                d = declared(k)
                if d:
                    ev.update(d["events"])
                    fn.update(d["names"])
            p = {"key": with_impl[0], "keys": keys, "address": a, "events": [n for n in WATCHED if n in ev],
                 "entries": [{"key": k, "implementation": book[k + "Implementation"], "admin": book.get(k + "ProxyAdmin")} for k in with_impl]}
            if fn:
                p["fieldNames"] = fn
            proxies.append(p)
        admins = {}
        for k in book:
            if k.endswith("ProxyAdmin"):
                admins.setdefault(book[k], {"key": k, "address": book[k], "events": ["OwnershipTransferred"], "keys": []})["keys"].append(k)
        beacons = [{"key": k, "address": book[k], "blueprint": book.get(bp_), "events": ["Upgraded", "OwnershipTransferred"]} for k, bp_ in BEACONS.items() if k in book]
        plain = []
        if "GovernancePause" in book:
            d = declared("GovernancePause")
            plain.append({"key": "GovernancePause", "address": book["GovernancePause"], "events": d["events"]})
        readme = open(os.path.join(root, folder, "README.md"), encoding="utf-8").read()
        files[folder + "/README.md"] = hashlib.sha256(readme.encode()).hexdigest()
        deployer = re.search(r"^\| Deployer and owner \| `(0x[0-9a-fA-F]{40})`", readme, re.M).group(1).lower()
        commitment = re.search(r"manifest commitment `(0x[0-9a-f]{64})`", readme).group(1)
        selectors = {}
        for p, abi in abis.items():
            if re.search(r"/abi/(Staking\.sol|interfaces/IGenLayerStaking\.sol|staking/)", p):
                for f in abi:
                    if f["type"] == "function":
                        s = sig(f["name"], f["inputs"])
                        sel = khex(s)[:10]
                        selectors[sel] = sorted(set(selectors.get(sel, []) + [s]))
        roles = {"0x" + "0" * 64: "DEFAULT_ADMIN_ROLE"}
        for abi in abis.values():
            for f in abi:
                if f["type"] == "function" and f["name"].endswith("_ROLE") and not f["inputs"] and f["name"] != "DEFAULT_ADMIN_ROLE":
                    roles[khex(f["name"])] = f["name"]
        out["deployments"][dep] = {
            "folder": folder, "deployer": deployer, "manifestCommitment": commitment, "book": book,
            "addressManager": book["AddressManager"], "staking": book["Staking"], "feeManager": book["FeeManager"], "governancePause": book.get("GovernancePause"),
            "reserve": {"proxy": book["DeepthoughtReserve"], "placeholder": book.get("DeepthoughtReservePlaceholder")},
            "proxies": proxies, "admins": list(admins.values()), "beacons": beacons, "plain": plain,
            "selectors": dict(sorted(selectors.items())), "roles": roles, "keyHashes": {khex(k): k for k in book},
        }
    for n in WATCHED:
        if n not in events:
            raise SystemExit("no definition for " + n)
    out["events"] = {n: {"inputs": events[n]["inputs"], "sig": sig(n, events[n]["inputs"]), "topic0": khex(sig(n, events[n]["inputs"]))} for n in WATCHED}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
        fh.write("\n")
    for dep, d in out["deployments"].items():
        print(dep, "proxies", len(d["proxies"]), "admins", len(d["admins"]), "beacons", len(d["beacons"]), "plain", len(d["plain"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
