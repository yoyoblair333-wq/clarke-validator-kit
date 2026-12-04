#!/usr/bin/env python3
"""Quantum exposure census of GenLayer's chain 4221: analysis step.

Standard library only. No network access. Reads the files the collection step
saved in data/ and writes the tables quoted in README.md.

Usage
  python3 analyze.py             read the inputs, write the outputs
  python3 analyze.py --prepare   rebuild data/admin_keys.csv and
                                 data/stake_bradbury_by_name.csv from the
                                 upgrade-keys and stake-economics studies

Inputs (data/)
  validators.csv   one row per validator wallet from getValidatorsJoined on
                   Bradbury and Clarke: network, name, validator_wallet, owner,
                   operator, self_stake_gen, delegated_stake_gen,
                   banned_until_epoch, selectable, validator_code_bytes,
                   owner_tx_count, owner_code_bytes, operator_tx_count,
                   operator_code_bytes
  accounts.csv     address, tx_count, code_bytes, in_bradbury_staking_events,
                   in_clarke_staking_events
  read_meta.json   head block and time, topic counts, 12 sample transactions
  admin_keys.csv   address, label, source (from ../upgrade-keys/data)
  stake_bradbury_by_name.csv   name, stake (from ../stake-economics/data);
                   used only as a cross-check of validators.csv
  owner_key_recovery.csv   written by recover_keys.py from
                   owner_tx_samples.json: one recovered public key per address.
                   Optional input here; summarised under "key_recovery".
  signature_check.csv   check, subject, result, read_at, note: the RPC's client
                   version and chain id, and the type and signature fields of
                   the 12 sample transactions, read by hand at about block
                   812,000. An input: this script summarises it, it does not
                   regenerate it.

Classes
  contract            code size > 0 and not 23 bytes
  code_23_bytes       code size exactly 23, the size of an EIP-7702 delegation
                      indicator; flagged, not decided, because only the size
                      was read
  exposed             no code and transaction count > 0: the account has
                      signed a transaction, so its secp256k1 public key can be
                      recovered from that signature
  not_exposed_by_tx   no code and transaction count = 0
  no_account_data     the address is not in accounts.csv

Signature and key sizes are constants copied from the standards:
  FIPS 204 (August 13, 2024), Table 2: ML-DSA key and signature sizes
  FIPS 205 (August 13, 2024), Table 2: SLH-DSA parameter sets
The ECDSA figure is the 65-byte r || s || v form used on Ethereum-style
chains (32 + 32 + 1), from which the public key is recovered.

Assumptions (stated in README.md, not tested by this script)
  1. An account with no code can only originate a transaction that carries a
     secp256k1 ECDSA signature, as in the standard Ethereum transaction types.
     Support: the RPC identifies as an Arbitrum Nitro client, and the 12 sample
     transactions are type 0x2 with r, s and yParity (signature_check.csv).
     For the 74 owner addresses and the shared upgrade address the public key
     was recovered directly (recover_keys.py, owner_key_recovery.csv), so for
     those exposure is measured. For operator addresses and the other admin
     addresses it is inferred from the transaction count plus the format.
  2. In the signature-size table, each commit event and each reveal event
     stands for one signature. That is an assumption about how votes are
     authenticated, taken from 12 sampled transactions, not a measured fact.
  3. ML-DSA and SLH-DSA verification takes the public key as an input and
     neither standard defines recovery of the key from a signature, so the
     "signature plus public key" columns show the cost if the key travels with
     every signature. The key_registry figures show the alternative: each key
     stored once.
"""
import csv
import datetime
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
REPO_RESEARCH = os.path.dirname(HERE)

CLASSES = ["contract", "code_23_bytes", "exposed", "not_exposed_by_tx", "no_account_data"]
NETS = ["bradbury", "clarke"]
SHARED_UPGRADE_ADDRESS = "0x913c8ca13923bff9f6459e1f2630c39a1e15a2ee"

# (scheme, standard, claimed security category, public key bytes, signature bytes)
# pk = 0 for ECDSA because the key is recovered from the signature, not sent.
SIG_SCHEMES = [
    ("ECDSA secp256k1 (r,s,v)", "in use today", "", 0, 65),
    ("ML-DSA-44", "FIPS 204 Table 2", "2", 1312, 2420),
    ("ML-DSA-65", "FIPS 204 Table 2", "3", 1952, 3309),
    ("ML-DSA-87", "FIPS 204 Table 2", "5", 2592, 4627),
    ("SLH-DSA-128s (SHA2 or SHAKE)", "FIPS 205 Table 2", "1", 32, 7856),
    ("SLH-DSA-128f (SHA2 or SHAKE)", "FIPS 205 Table 2", "1", 32, 17088),
    ("SLH-DSA-192s (SHA2 or SHAKE)", "FIPS 205 Table 2", "3", 48, 16224),
    ("SLH-DSA-192f (SHA2 or SHAKE)", "FIPS 205 Table 2", "3", 48, 35664),
    ("SLH-DSA-256s (SHA2 or SHAKE)", "FIPS 205 Table 2", "5", 64, 29792),
    ("SLH-DSA-256f (SHA2 or SHAKE)", "FIPS 205 Table 2", "5", 64, 49856),
]

TX_BUCKETS = [(0, 0, "0"), (1, 10, "1-10"), (11, 100, "11-100"), (101, 1000, "101-1,000"),
              (1001, 10000, "1,001-10,000"), (10001, None, "over 10,000")]


def norm(a):
    return str(a).strip().lower()


def cls(n, c):
    if c == 23:
        return "code_23_bytes"
    if c > 0:
        return "contract"
    return "exposed" if n > 0 else "not_exposed_by_tx"


def write_csv(name, header, rows):
    with open(os.path.join(DATA, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def read_csv(path):
    with open(path, newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def pct(a, b):
    return round(100.0 * a / b, 2) if b else None


def r2(x):
    return round(x, 3)


def median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def bucket(n):
    for lo, hi, name in TX_BUCKETS:
        if n >= lo and (hi is None or n <= hi):
            return name


def vote_counts():
    path = os.path.join(REPO_RESEARCH, "full-history", "data", "stats.json")
    st = json.load(open(path))
    out = {"source": "research/full-history/data/stats.json", "scan_blocks": st["scan"]["blocks"], "networks": {}}
    for net in ("bradbury", "d3"):
        d = st[net]
        out["networks"][net] = {"transactions": d["txs"], "commits": d["commits"], "reveals": d["reveals"],
                                "commit_plus_reveal": d["commits"] + d["reveals"],
                                "first_block": d["first_block"], "last_block": d["last_block"]}
    return out


def signature_table(votes):
    base = SIG_SCHEMES[0][4]
    nets = sorted(votes["networks"])
    header = ["scheme", "source", "nist_category", "public_key_bytes", "signature_bytes", "signature_x_vs_ecdsa",
              "per_vote_two_signatures_bytes", "signature_plus_public_key_bytes", "sig_plus_pk_x_vs_ecdsa"]
    for net in nets:
        header += ["%s_signatures" % net, "%s_MB_signature_only" % net, "%s_MB_signature_plus_key" % net]
    rows, js = [], []
    for name, src, cat, pk, sig in SIG_SCHEMES:
        row = [name, src, cat, pk, sig, round(sig / base, 1), 2 * sig, sig + pk, round((sig + pk) / base, 1)]
        e = {"scheme": name, "source": src, "nist_category": cat, "public_key_bytes": pk, "signature_bytes": sig,
             "signature_x_vs_ecdsa": round(sig / base, 1), "per_vote_two_signatures_bytes": 2 * sig,
             "signature_plus_public_key_bytes": sig + pk,
             "sig_plus_pk_x_vs_ecdsa": round((sig + pk) / base, 1), "totals": {}}
        for net in nets:
            k = votes["networks"][net]["commit_plus_reveal"]
            row += [k, round(k * sig / 1e6, 2), round(k * (sig + pk) / 1e6, 2)]
            e["totals"][net] = {"signatures": k, "MB_signature_only": round(k * sig / 1e6, 2),
                                "MB_signature_plus_key": round(k * (sig + pk) / 1e6, 2)}
        rows.append(row)
        js.append(e)
    return header, rows, js


def admin_group(addr, label):
    if addr == SHARED_UPGRADE_ADDRESS:
        return "shared upgrade authority"
    if "upgrade authority" in label:
        return "other upgrade authority"
    if "deployer of" in label:
        return "deployer"
    if "sent upgrade call" in label:
        return "upgrade sender"
    return "controller-chain contract"


def prepare():
    """Build the two inputs that come from other studies in this repository."""
    os.makedirs(DATA, exist_ok=True)
    uk = os.path.join(REPO_RESEARCH, "upgrade-keys", "data")
    keys = {}

    def add(addr, label):
        addr = norm(addr)
        if addr.startswith("0x") and len(addr) == 42:
            keys.setdefault(addr, [])
            if label not in keys[addr]:
                keys[addr].append(label)

    for r in read_csv(os.path.join(uk, "contracts.csv")):
        what = "%s proxy %s%s" % (r["kind"], r["proxy"][:10], (" (" + r["known_as"] + ")") if r["known_as"] else "")
        add(r["proxy_admin_owner_and_contract_owner"], "upgrade authority and owner of " + what)
        add(r["deployer_eoa"], "deployer of " + what)
    for r in read_csv(os.path.join(uk, "role_holders.csv")):
        if r.get("deployer_holds_role") == "yes":
            add(r["deployer"], "holds role 0x155e7f76 on staking " + r["staking"][:10])
    for r in read_csv(os.path.join(uk, "controller_contracts.csv")):
        add(r["contract"], "controller contract (%s)" % r["role_in_study"])
        add(r["owner"], "owner of controller contract " + r["contract"][:10])
    for r in read_csv(os.path.join(uk, "upgrades.csv")):
        add(r["sender_eoa"], "sent upgrade call " + r["call"] + " at block " + r["block"])
    write_csv("admin_keys.csv", ["address", "label", "source"],
              [[a, "; ".join(l), "research/upgrade-keys/data"] for a, l in sorted(keys.items())])
    se = json.load(open(os.path.join(REPO_RESEARCH, "stake-economics", "data", "bradbury_epochs.json")))
    write_csv("stake_bradbury_by_name.csv", ["name", "stake", "epoch", "source"],
              [[r[0], r[1][-1], se["epochs"][-1], "research/stake-economics/data/bradbury_epochs.json"]
               for r in se["rows"]])
    print("wrote data/admin_keys.csv (%d rows), data/stake_bradbury_by_name.csv (%d rows)"
          % (len(keys), len(se["rows"])))


def main():
    if "--prepare" in sys.argv:
        prepare()
        return 0
    V = read_csv(os.path.join(DATA, "validators.csv"))
    for r in V:
        for k in ("validator_wallet", "owner", "operator"):
            r[k] = norm(r[k])
        for k in ("validator_code_bytes", "owner_tx_count", "owner_code_bytes", "operator_tx_count",
                  "operator_code_bytes"):
            r[k] = int(r[k])
        r["self"] = float(r["self_stake_gen"])
        r["deleg"] = float(r["delegated_stake_gen"])
        r["owner_class"] = cls(r["owner_tx_count"], r["owner_code_bytes"])
        r["operator_class"] = cls(r["operator_tx_count"], r["operator_code_bytes"])
    ACC = {}
    for r in read_csv(os.path.join(DATA, "accounts.csv")):
        a = norm(r["address"])
        ACC[a] = {"n": int(r["tx_count"]), "c": int(r["code_bytes"]),
                  "b": r["in_bradbury_staking_events"] == "1", "k": r["in_clarke_staking_events"] == "1"}
        ACC[a]["class"] = cls(ACC[a]["n"], ACC[a]["c"])
    meta = json.load(open(os.path.join(DATA, "read_meta.json")))

    S = {"head_block": meta["head"], "head_time_unix": meta["head_time_unix"],
         "head_time_utc": datetime.datetime.fromtimestamp(
             meta["head_time_unix"], datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
         "rpc": meta["rpc"],
         "assumptions": {
             "signature_recovery": "an account with no code can only originate a transaction carrying a secp256k1 "
                                   "ECDSA signature (standard Ethereum transaction types); checked by signature "
                                   "fields on the 12 sample transactions (see signature_check) and by direct key "
                                   "recovery for the addresses in owner_key_recovery.csv (see key_recovery); for "
                                   "all other addresses it is inferred from the transaction count and the format",
             "one_signature_per_vote_event": "each commit event and each reveal event is counted as one signature; "
                                             "assumed, not measured",
             "no_key_recovery_in_fips_204_205": "ML-DSA and SLH-DSA verification needs the public key as an input"},
         "definitions": {
             "exposed": "no contract code and transaction count > 0: the account has signed a transaction, so its "
                        "secp256k1 public key can be recovered from chain data",
             "not_exposed_by_tx": "no contract code and transaction count = 0; the key may be exposed another way",
             "contract": "code size > 0 and not 23 bytes",
             "code_23_bytes": "code size exactly 23 bytes (size of an EIP-7702 delegation indicator); not decided",
             "no_account_data": "address not in accounts.csv"},
         "networks": {}}

    # consistency of validators.csv against accounts.csv
    mism = sum(1 for r in V for k in ("owner", "operator")
               if r[k] not in ACC or ACC[r[k]]["n"] != r[k + "_tx_count"] or ACC[r[k]]["c"] != r[k + "_code_bytes"])
    S["validators_csv_vs_accounts_csv_mismatches"] = mism

    role_rows, stake_rows, tx_rows, owner_rows = [], [], [], []
    owners_by_net = {n: Counter() for n in NETS}
    for net in NETS:
        v = [r for r in V if r["network"] == net]
        total = sum(r["self"] for r in v)
        d = {"validators": len(v),
             "validator_wallets_with_code": sum(1 for r in v if r["validator_code_bytes"] > 0),
             "validator_wallet_code_sizes": dict(Counter(str(r["validator_code_bytes"]) for r in v)),
             "selectable": sum(1 for r in v if r["selectable"] == "1"),
             "self_stake_GEN": r2(total), "delegated_stake_GEN": r2(sum(r["deleg"] for r in v)),
             "validators_at_or_above_42000": sum(1 for r in v if r["self"] >= 42000),
             "validators_below_42000": sum(1 for r in v if r["self"] < 42000),
             "validators_with_zero_stake": sum(1 for r in v if r["self"] == 0),
             "owner_equals_operator": sum(1 for r in v if r["owner"] == r["operator"]),
             "roles": {}}
        for role in ("owner", "operator"):
            addrs = {}
            for r in v:
                addrs[r[role]] = (r[role + "_tx_count"], r[role + "_code_bytes"])
            ac = Counter(cls(n, c) for n, c in addrs.values())
            vc = Counter(r[role + "_class"] for r in v)
            sc = Counter()
            for r in v:
                sc[r[role + "_class"]] += r["self"]
            txs = [n for n, c in addrs.values()]
            d["roles"][role] = {
                "distinct_addresses": len(addrs),
                "addresses_by_class": {k: ac.get(k, 0) for k in CLASSES[:4]},
                "validators_by_class": {k: vc.get(k, 0) for k in CLASSES[:4]},
                "self_stake_by_class_GEN": {k: r2(sc.get(k, 0.0)) for k in CLASSES[:4]},
                "self_stake_pct_by_class": {k: pct(sc.get(k, 0.0), total) for k in CLASSES[:4]},
                "tx_count": {"min": min(txs), "median": median(txs), "max": max(txs), "sum": sum(txs)},
                "tx_count_buckets_addresses": {}}
            for k in CLASSES[:4]:
                role_rows.append([net, role, k, ac.get(k, 0), vc.get(k, 0), r2(sc.get(k, 0.0)),
                                  pct(sc.get(k, 0.0), total)])
            bc = Counter(bucket(n) for n in txs)
            bs = Counter()
            for r in v:
                bs[bucket(r[role + "_tx_count"])] += r["self"]
            for lo, hi, name in TX_BUCKETS:
                d["roles"][role]["tx_count_buckets_addresses"][name] = bc.get(name, 0)
                tx_rows.append([net, role, name, bc.get(name, 0), r2(bs.get(name, 0.0)), pct(bs.get(name, 0.0), total)])
        # owner concentration
        oc, os_ = Counter(), Counter()
        for r in v:
            oc[r["owner"]] += 1
            os_[r["owner"]] += r["self"]
            owners_by_net[net][r["owner"]] += 1
        top = max(oc, key=lambda a: (oc[a], os_[a]))
        ranked = sorted(os_.values(), reverse=True)
        d["owner_concentration"] = {
            "second_largest_owner_self_stake_GEN": r2(ranked[1]) if len(ranked) > 1 else None,
            "second_largest_owner_stake_pct": pct(ranked[1], total) if len(ranked) > 1 else None,
            "owner_addresses_with_more_than_one_validator": sum(1 for a in oc if oc[a] > 1),
            "largest_owner_address": top, "largest_owner_validators": oc[top],
            "largest_owner_validator_names": sorted(r["name"] for r in v if r["owner"] == top) if oc[top] > 1 else [],
            "largest_owner_self_stake_GEN": r2(os_[top]), "largest_owner_stake_pct": pct(os_[top], total),
            "largest_owner_tx_count": ACC[top]["n"], "largest_owner_class": ACC[top]["class"]}
        # the one validator whose operator has not signed, if any
        d["validators_with_operator_tx_count_0"] = {
            "count": sum(1 for r in v if r["operator_tx_count"] == 0),
            "self_stake_GEN": r2(sum(r["self"] for r in v if r["operator_tx_count"] == 0)),
            "selectable": sum(1 for r in v if r["operator_tx_count"] == 0 and r["selectable"] == "1")}
        S["networks"][net] = d

    # across the two networks
    ob, ok = set(owners_by_net["bradbury"]), set(owners_by_net["clarke"])
    pb = {r["operator"] for r in V if r["network"] == "bradbury"}
    pk = {r["operator"] for r in V if r["network"] == "clarke"}
    shared_o = ob & ok
    cross = {"owner_addresses_on_both_networks": len(shared_o),
             "operator_addresses_on_both_networks": len(pb & pk),
             "addresses_that_are_owner_somewhere_and_operator_somewhere": len((ob | ok) & (pb | pk)),
             "distinct_owner_addresses_both_networks": len(ob | ok),
             "distinct_operator_addresses_both_networks": len(pb | pk)}
    for net in NETS:
        v = [r for r in V if r["network"] == net]
        tot = sum(r["self"] for r in v)
        sv = [r for r in v if r["owner"] in shared_o]
        cross["%s_validators_with_shared_owner" % net] = len(sv)
        cross["%s_self_stake_with_shared_owner_GEN" % net] = r2(sum(r["self"] for r in sv))
        cross["%s_self_stake_with_shared_owner_pct" % net] = pct(sum(r["self"] for r in sv), tot)
    all_owner, all_oper = ob | ok, pb | pk
    cross["owner_addresses_exposed"] = sum(1 for a in all_owner if ACC[a]["class"] == "exposed")
    cross["operator_addresses_exposed"] = sum(1 for a in all_oper if ACC[a]["class"] == "exposed")
    cross["operator_addresses_not_exposed_by_tx"] = sum(1 for a in all_oper if ACC[a]["class"] == "not_exposed_by_tx")
    cross["validator_wallets"] = len(V)
    cross["validator_wallets_with_code"] = sum(1 for r in V if r["validator_code_bytes"] > 0)
    cx = [r for r in V if r["network"] == "clarke" and r["operator_class"] == "exposed"]
    cross["clarke_exposed_operators"] = {"count": len(cx),
                                         "also_a_bradbury_operator_address": sum(1 for r in cx if r["operator"] in pb),
                                         "same_address_as_owner": sum(1 for r in cx if r["operator"] == r["owner"])}
    S["across_networks"] = cross
    for a in sorted(ob | ok):
        owner_rows.append([a, ACC[a]["class"], ACC[a]["n"], owners_by_net["bradbury"].get(a, 0),
                           r2(sum(r["self"] for r in V if r["network"] == "bradbury" and r["owner"] == a)),
                           owners_by_net["clarke"].get(a, 0),
                           r2(sum(r["self"] for r in V if r["network"] == "clarke" and r["owner"] == a)),
                           int(a in pb or a in pk)])

    # every address read, and the ones named in staking events
    scopes = [("named in Bradbury staking events", lambda x: x["b"]),
              ("named in Clarke staking events", lambda x: x["k"]),
              ("named in either network's staking events", lambda x: x["b"] or x["k"]),
              ("named in both", lambda x: x["b"] and x["k"]),
              ("all addresses read", lambda x: True)]
    ev_rows, S["address_sets"] = [], {}
    for name, f in scopes:
        m = [x for x in ACC.values() if f(x)]
        c = Counter(x["class"] for x in m)
        nc = c["exposed"] + c["not_exposed_by_tx"]
        S["address_sets"][name] = {"addresses": len(m), **{k: c.get(k, 0) for k in CLASSES[:4]},
                                   "exposed_pct_of_no_code": pct(c["exposed"], nc)}
        ev_rows.append([name, len(m)] + [c.get(k, 0) for k in CLASSES[:4]] + [pct(c["exposed"], nc)])
    S["address_sets"]["all addresses read"]["not_exposed_by_tx_that_are_operator_addresses"] = sum(
        1 for a in (pb | pk) if ACC[a]["class"] == "not_exposed_by_tx")
    S["staking_event_logs"] = {"bradbury": {"event_types": len(meta["bradbury_topics"]),
                                            "logs": sum(meta["bradbury_topics"].values())},
                               "clarke": {"event_types": len(meta["clarke_topics"]),
                                          "logs": sum(meta["clarke_topics"].values())}}

    # admin keys
    adm_rows, groups = [], {}
    for r in read_csv(os.path.join(DATA, "admin_keys.csv")):
        a = norm(r["address"])
        g = admin_group(a, r["label"])
        x = ACC.get(a)
        c = x["class"] if x else "no_account_data"
        holds = "yes" if "holds role 0x155e7f76" in r["label"] else ""
        adm_rows.append([a, g, c, x["n"] if x else "", x["c"] if x else "", holds, r["label"]])
        G = groups.setdefault(g, {"addresses": 0, "by_class": Counter(), "tx": [], "role_holders_exposed": 0,
                                  "role_holders": 0})
        G["addresses"] += 1
        G["by_class"][c] += 1
        if c == "exposed":
            G["tx"].append(x["n"])
        if holds:
            G["role_holders"] += 1
            G["role_holders_exposed"] += int(c == "exposed")
    S["admin_keys"] = {"source": "data/admin_keys.csv, built from research/upgrade-keys/data", "addresses": len(adm_rows),
                       "by_class": dict(Counter(r[2] for r in adm_rows)), "groups": {}}
    grp_rows = []
    for g, G in groups.items():
        e = {"addresses": G["addresses"], "by_class": {k: G["by_class"].get(k, 0) for k in CLASSES},
             "exposed_tx_count_min": min(G["tx"]) if G["tx"] else None,
             "exposed_tx_count_max": max(G["tx"]) if G["tx"] else None,
             "holders_of_role_0x155e7f76": G["role_holders"],
             "holders_of_role_0x155e7f76_exposed": G["role_holders_exposed"]}
        S["admin_keys"]["groups"][g] = e
        grp_rows.append([g, G["addresses"]] + [G["by_class"].get(k, 0) for k in CLASSES] +
                        [e["exposed_tx_count_min"], e["exposed_tx_count_max"], G["role_holders"],
                         G["role_holders_exposed"]])
    sh = ACC[SHARED_UPGRADE_ADDRESS]
    S["shared_upgrade_address"] = {"address": SHARED_UPGRADE_ADDRESS, "tx_count": sh["n"], "code_bytes": sh["c"],
                                   "class": sh["class"], "in_bradbury_staking_events": sh["b"],
                                   "in_clarke_staking_events": sh["k"],
                                   "tx_count_in_upgrade_keys_study_at_block_811175": 7498}

    # the 12 sample transactions
    op_of = {r["operator"]: r for r in V}
    wallet_of = {r["validator_wallet"]: r for r in V}
    samp_rows, sc = [], Counter()
    for t in meta["sample_consensus_txs"]:
        f, to = norm(t["from"]), norm(t["to"])
        frole = "operator" if f in op_of else ("owner" if any(r["owner"] == f for r in V) else "other")
        if to in wallet_of:
            trole = "validator wallet of the same validator" if (f in op_of and op_of[f]["validator_wallet"] == to) \
                else "another validator wallet"
        else:
            trole = "Bradbury consensus contract" if to.startswith("0x0f4f0e05") else "other"
        sc[(frole, trole)] += 1
        samp_rows.append([t["bn"], t["h"], f, frole, to, trole, t["sel"], t["len"], t["t0"]])
    S["sample_transactions"] = {"count": len(samp_rows),
                                "by_sender_and_target": {"%s -> %s" % k: n for k, n in sorted(sc.items())},
                                "distinct_operator_senders": len({r[2] for r in samp_rows if r[3] == "operator"}),
                                "selectors": dict(Counter(r[6] for r in samp_rows))}

    # the hand-read check of client version and signature fields
    sc_path = os.path.join(DATA, "signature_check.csv")
    if os.path.exists(sc_path):
        rows = read_csv(sc_path)
        txr = [r for r in rows if r["check"] == "transaction_type_and_signature_fields"]
        sample_from = {r[1]: r[3] for r in samp_rows}
        S["signature_check"] = {
            "source": "data/signature_check.csv, read by hand at about block 812,000",
            "client_version": next((r["result"] for r in rows if r["check"] == "web3_clientVersion"), None),
            "chain_id_hex": next((r["result"] for r in rows if r["check"] == "eth_chainId"), None),
            "transactions_checked": len(txr),
            "type_0x2_with_r_s_yParity": sum(1 for r in txr if r["result"].startswith("type 0x2") and "yParity" in r["result"]),
            "checked_that_are_in_the_sample": sum(1 for r in txr if r["subject"] in sample_from),
            "sent_by_operator_addresses": sum(1 for r in txr if sample_from.get(r["subject"]) == "operator"),
            "sent_by_owner_addresses": sum(1 for r in txr if sample_from.get(r["subject"]) == "owner"),
            "public_key_recovery_run": False}

    # direct public-key recovery (written by recover_keys.py; summarised here, not recomputed)
    kr_path = os.path.join(DATA, "owner_key_recovery.csv")
    if os.path.exists(kr_path):
        kr = read_csv(kr_path)
        good = {norm(r["address"]) for r in kr if r["matches"] == "True"}
        kro = {norm(r["address"]) for r in kr if r["role"] == "owner"}
        blocks = [int(r["block"]) for r in kr]
        S["key_recovery"] = {
            "source": "data/owner_key_recovery.csv, written by recover_keys.py from data/owner_tx_samples.json",
            "samples": len(kr), "recovered_key_hashes_to_expected_address": len(good),
            "by_role": dict(Counter(r["role"] for r in kr)),
            "by_tx_type": dict(Counter(r["tx_type"] for r in kr)),
            "sample_block_min": min(blocks), "sample_block_max": max(blocks),
            "bradbury_owner_addresses": len(ob), "bradbury_owner_addresses_recovered": len(ob & good & kro),
            "clarke_owner_addresses": len(ok), "clarke_owner_addresses_recovered": len(ok & good & kro),
            "owner_addresses_both_networks": len(ob | ok),
            "owner_addresses_both_networks_recovered": len((ob | ok) & good & kro),
            "owner_addresses_not_recovered": sorted((ob | ok) - (good & kro)),
            "sample_addresses_that_are_not_owners": sorted(norm(r["address"]) for r in kr if norm(r["address"]) not in (ob | ok)),
            "shared_upgrade_address_recovered": SHARED_UPGRADE_ADDRESS in good,
            "operator_only_addresses_recovered": len(((pb | pk) - (ob | ok)) & good),
            "bradbury_self_stake_behind_recovered_owner_keys_GEN": r2(sum(
                r["self"] for r in V if r["network"] == "bradbury" and r["owner"] in good)),
            "clarke_self_stake_behind_recovered_owner_keys_GEN": r2(sum(
                r["self"] for r in V if r["network"] == "clarke" and r["owner"] in good))}

    # cross-check of names and stake against the stake-economics study
    by_name = {r["name"]: float(r["stake"]) for r in read_csv(os.path.join(DATA, "stake_bradbury_by_name.csv"))}
    bv = {r["name"]: r["self"] for r in V if r["network"] == "bradbury"}
    xc_rows, within1 = [], 0
    for name, s0 in sorted(by_name.items()):
        s1 = bv.get(name)
        diff = None if s1 is None else round(s1 - s0, 3)
        within1 += int(diff is not None and abs(diff) <= 1)
        xc_rows.append([name, s0, s1 if s1 is not None else "", diff if diff is not None else ""])
    S["stake_cross_check"] = {
        "against": "research/stake-economics/data/bradbury_epochs.json (epoch 10 step, scan head 807,573)",
        "names_in_stake_economics": len(by_name), "names_matched": sum(1 for n in by_name if n in bv),
        "within_1_GEN": within1, "total_stake_economics_GEN": r2(sum(by_name.values())),
        "total_validators_csv_GEN": r2(sum(bv.values())),
        "validators_csv_names_not_in_stake_economics": sum(1 for n in bv if n not in by_name)}

    votes = vote_counts()
    sig_header, sig_rows, sig_json = signature_table(votes)
    S["votes"] = votes
    S["votes"]["bradbury_signatures_per_transaction"] = round(
        votes["networks"]["bradbury"]["commit_plus_reveal"] / votes["networks"]["bradbury"]["transactions"], 2)
    S["signature_sizes"] = {"note": "Sizes: FIPS 204 Table 2, FIPS 205 Table 2. ECDSA: 65-byte r,s,v. ASSUMPTION: "
                                    "one signature per commit event and per reveal event. public_key_bytes is 0 for "
                                    "ECDSA because the key is recovered from the signature; ML-DSA and SLH-DSA need "
                                    "the key sent or stored.", "schemes": sig_json}
    # the alternative to sending a key with every signature: store each operator key once
    nb = votes["networks"]["bradbury"]["commit_plus_reveal"]
    ops_b = S["networks"]["bradbury"]["roles"]["operator"]["distinct_addresses"]
    S["key_registry"] = {
        "note": "public-key bytes if every Bradbury operator key were stored once, against sending it with each "
                "of the Bradbury signatures counted above",
        "bradbury_operator_addresses": ops_b, "operator_addresses_both_networks": len(pb | pk),
        "schemes": [{"scheme": name, "public_key_bytes": pk_,
                     "bradbury_keys_stored_once_bytes": ops_b * pk_,
                     "both_networks_keys_stored_once_bytes": len(pb | pk) * pk_,
                     "bradbury_key_sent_with_every_signature_MB": round(nb * pk_ / 1e6, 2)}
                    for name, _src, _cat, pk_, _sig in SIG_SCHEMES if pk_]}

    write_csv("exposure_by_role.csv", ["network", "role", "class", "distinct_addresses", "validators",
                                       "self_stake_GEN", "self_stake_pct"], role_rows)
    write_csv("tx_count_distribution.csv", ["network", "role", "transactions_sent", "distinct_addresses",
                                            "self_stake_GEN_of_their_validators", "self_stake_pct"], tx_rows)
    write_csv("owner_addresses.csv", ["owner_address", "class", "tx_count", "bradbury_validators",
                                      "bradbury_self_stake_GEN", "clarke_validators", "clarke_self_stake_GEN",
                                      "is_also_an_operator_address"], owner_rows)
    write_csv("address_sets.csv", ["set", "addresses"] + CLASSES[:4] + ["exposed_pct_of_no_code"], ev_rows)
    write_csv("admin_keys_exposure.csv", ["address", "group", "class", "tx_count", "code_bytes",
                                          "holds_role_0x155e7f76_per_upgrade_keys", "label"], adm_rows)
    write_csv("admin_keys_by_group.csv", ["group", "addresses"] + CLASSES +
              ["exposed_tx_count_min", "exposed_tx_count_max", "role_holders", "role_holders_exposed"], grp_rows)
    write_csv("sample_transactions.csv", ["block", "tx_hash", "from", "from_role", "to", "to_role", "selector",
                                          "input_bytes", "first_event_topic0_prefix"], samp_rows)
    write_csv("stake_cross_check.csv", ["name", "stake_economics_GEN", "validators_csv_GEN", "difference_GEN"], xc_rows)
    write_csv("signature_sizes.csv", sig_header, sig_rows)
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(S, f, indent=1)
    print(json.dumps({k: v for k, v in S.items() if k not in ("signature_sizes", "definitions")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
