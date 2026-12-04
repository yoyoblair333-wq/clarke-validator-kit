#!/usr/bin/env python3
"""Build data/dataset.json, data/registry.json and data/signatures.json.

    python tools/build_dataset.py <path to an ensdomains/docs checkout at ENS_DOCS_COMMIT>

Real proposals: 20 executed ENS DAO executable proposals. Descriptions are the proposal pages
from github.com/ensdomains/docs (src/pages/dao/proposals/<EP>.mdx) at a pinned commit, with the
front matter removed and the machine-readable "Transactions" / "Calldata" sections removed (the
prose, including the Specification, stays). The actions are transcribed from those same pages:
where the page publishes raw calldata it is used byte for byte (and the transcription is checked
against it); otherwise calldata is re-encoded from the page's decoded table or Specification.
Public Ethereum RPCs and Etherscan were not reachable from the build machine, so nothing here
was read from chain; `source` on every action says which part of the page it came from.

Tampered variants keep the real description and change the actions in one of five ways.
Deterministic (seeded), so the dataset is reproducible.
"""
import hashlib
import json
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "glshield")]
import proposalguard as P  # noqa: E402

ENS_DOCS_COMMIT = "954058785b00eb234875fc8dee299dbc3dfcc501"
FOURBYTES_COMMIT = "2b8a705fe27833b59aac2a2af5d14e0144e1e56e"
DOC_URL = "https://github.com/ensdomains/docs/blob/%s/src/pages/dao/proposals/%%s.mdx" % ENS_DOCS_COMMIT
RAW_URL = "https://raw.githubusercontent.com/ensdomains/docs/%s/src/pages/dao/proposals/%%s.mdx" % ENS_DOCS_COMMIT

ENS = "0xC18360217D8F7Ab5e7c516566761Ea12Ce7F9D72"
USDC = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
TIMELOCK = "0xFe89cc7aBB2C4183683ab71653C4cdc9B02D44b7"
METAGOV = "0x91c32893216dE3eA0a55ABb9851f581d4503d39b"
ECO = "0x2686A8919Df194aA7673244549E68D42C1685d03"
PG = "0xcD42b4c4D102cc22864e3A1341Bb0529c17fD87d"
ROOT = "0xaB528d626EC275E3faD363fF1393A41F581c5897"
DNSREG = "0xB32cB5677a7C971689228EC835800432B339bA2B"
LABS = "0x690F0581eCecCf8389c223170778cD9D029606F2"
LIMO = "0xB352bB4E2A4f27683435f153A259f1B207218b1b"
ENDOW = "0x4F2083f5fBede34C2714aFfb3105539775f7FE64"
USDCX = "0x1BA8603DA702602A8657980e825A6DAa03Dee93a"
SF_FWD = "0xcfA132E353cB4E398080B9700609bb008eceB125"
POD = "0xB162Bf7A7fD64eF32b787719335d06B2780e31D1"
AW_STRAT = "0x1D65c6d3AD39d454Ea8F682c49aE7744706eA96d"
AW_MGR = "0x30aE282CF477E2eF28B14d0125aCEAd57Fe1d7a1"
REVERSE = "0xa58E81fe9b61B5c3fE2AFD33CF304c454AbFc7Cb"
RESOLVER = "0xF29100983E058B709F3D539b0c765937B804AC15"
AIRDROP2 = "0x4A1241C2Cf2fD4a39918BCd738f90Bd7094eC2DC"
DNSSEC = "0x0fc3152971714E5ed7723FAFa650F86A4BaF30C5"
RSASHA1 = "0x58E0383E21f25DaB957F6664240445A514E9f5e8"

# Address book: every entry is an address the ENS docs pages above publish, with the name they use.
REGISTRY = {
    ENS: {"label": "ENS token", "symbol": "ENS", "decimals": 18, "aliases": ["token.ensdao.eth", "$ENS"]},
    USDC: {"label": "USDC token", "symbol": "USDC", "decimals": 6},
    TIMELOCK: {"label": "ENS DAO wallet (timelock)", "aliases": ["wallet.ensdao.eth", "DAO wallet", "DAO treasury"]},
    METAGOV: {"label": "Meta-Governance working group safe", "aliases": ["main.mg.wg.ens.eth", "ens-metagov.pod.xyz", "Meta-governance safe", "MetaGov multisig"]},
    ECO: {"label": "Ecosystem working group safe", "aliases": ["ens-ecosystem.pod.xyz", "Ecosystem safe"]},
    PG: {"label": "Public Goods working group safe", "aliases": ["ens-publicgoods.pod.xyz", "Public Goods safe"]},
    ROOT: {"label": "ENS Root contract", "aliases": ["root.ens.eth"]},
    DNSREG: {"label": "DNSSEC registrar", "aliases": ["DNS registrar", "DNSSEC registrar"]},
    LABS: {"label": "ENS Labs cold wallet", "aliases": ["coldwallet.ens.eth", "ENS Labs"]},
    LIMO: {"label": "eth.limo", "aliases": ["ethdotlimo.eth"]},
    ENDOW: {"label": "ENS Endowment safe", "aliases": ["endowment.ensdao.eth", "Endowment Safe"]},
    USDCX: {"label": "USDCx Superfluid super token", "symbol": "USDCx", "decimals": 18, "aliases": ["USDCx"]},
    SF_FWD: {"label": "Superfluid CFA forwarder", "aliases": ["Superfluid"]},
    POD: {"label": "Stream Management Pod safe", "aliases": ["Stream Management Pod"]},
    AW_STRAT: {"label": "Superfluid auto-wrap strategy", "aliases": ["auto-wrap", "Autowrapper"]},
    AW_MGR: {"label": "Superfluid auto-wrap manager", "aliases": ["Autowrapper", "auto-wrap"]},
    REVERSE: {"label": "ENS reverse registrar", "aliases": ["reverse.ens.eth", "Reverse Registrar"]},
    RESOLVER: {"label": "ENS public resolver"},
    AIRDROP2: {"label": "EP2 airdrop contract", "aliases": ["EP2 airdrop contract"]},
    DNSSEC: {"label": "DNSSECImpl oracle", "aliases": ["DNSSECImpl"]},
    RSASHA1: {"label": "RSASHA1Algorithm (patched)", "aliases": ["RSASHA1Algorithm"]},
}

SIGS = ["transfer(address,uint256)", "approve(address,uint256)", "sweep(address)", "setController(address,bool)",
        "setSubnodeOwner(bytes32,address)", "upgrade(uint256)", "setFlowrate(address,address,int96)",
        "createWrapSchedule(address,address,address,uint64,uint64,uint64)", "setName(string)",
        "setNameForAddr(address,address,address,string)", "setAlgorithm(uint8,address)",
        "execTransaction(address,uint256,bytes,uint8,uint256,uint256,uint256,address,address,bytes)",
        "transferOwnership(address)", "upgradeTo(address)"]


def call(target, sig, args, names=None, value=0, source="table", raw=None):
    cd = P.pg_encode_call(sig, args)
    if raw is not None:
        assert cd.lower() == raw.lower(), (sig, args, "transcription differs from published calldata")
        source = "published calldata"
    a = {"target": target, "value": str(value), "calldata": cd, "signature": sig, "source": source}
    if names:
        a["names"] = names
    return a


def eth(to, wei, source="table"):
    return {"target": to, "value": str(wei), "calldata": "0x", "source": source}


def usdc(to, units, src="table", raw=None):
    return call(USDC, "transfer(address,uint256)", [to, units], ["to", "value"], source=src, raw=raw)


def ens(to, units, src="table", raw=None):
    return call(ENS, "transfer(address,uint256)", [to, units], ["to", "value"], source=src, raw=raw)


E6, E18 = 10 ** 6, 10 ** 18
SAFE_SIG = "0x000000000000000000000000fe89cc7abb2c4183683ab71653c4cdc9b02d44b7000000000000000000000000000000000000000000000000000000000000000001"


def safe_exec(inner_to, inner_data, src):
    return call(ENDOW, SIGS[11], [inner_to, 0, inner_data, 0, 0, 0, 0, "0x" + "0" * 40, "0x" + "0" * 40, SAFE_SIG],
                ["to", "value", "data", "operation", "safeTxGas", "baseGas", "gasPrice", "gasToken", "refundReceiver",
                 "signatures"], source=src)


REAL = {
    "1.7": [call(ENS, "sweep(address)", [TIMELOCK], ["dest"]),
            call(ENS, "approve(address,uint256)", [AIRDROP2, 0], ["spender", "amount"])],
    "3.2": [eth(ECO, 254 * E18), eth(METAGOV, 125 * E18), eth(PG, 50 * E18),
            usdc(ECO, 935000 * E6), usdc(METAGOV, 364000 * E6), usdc(PG, 250000 * E6), ens(METAGOV, 3500 * E18)],
    "4.3": [eth(METAGOV, 117 * E18)],
    "4.6": [usdc(ECO, 409000 * E6, "specification"), usdc(METAGOV, 376000 * E6, "specification"),
            usdc(PG, 218204 * E6, "specification"), eth(METAGOV, 40 * E18, "specification"),
            eth(PG, 35 * E18, "specification"), ens(METAGOV, 52300 * E18, "specification")],
    "5.1": [call(ROOT, "setController(address,bool)", [DNSREG, True], ["controller", "enabled"])],
    "5.2": [call(USDC, "approve(address,uint256)", [USDCX, 300000 * E6], ["spender", "amount"]),
            call(USDCX, "upgrade(uint256)", [300000 * E18], ["amount"]),
            call(SF_FWD, "setFlowrate(address,address,int96)", [USDCX, POD, 114155251141552512],
                 ["token", "receiver", "flowrate"],
                 raw="0x57e6aa360000000000000000000000001ba8603da702602a8657980e825a6daa03dee93a000000000000000000000000b162bf7a7fd64ef32b787719335d06b2780e31d100000000000000000000000000000000000000000000000001958f989989a980"),
            call(USDC, "approve(address,uint256)", [AW_STRAT, 5100000 * E6], ["spender", "amount"]),
            call(AW_MGR, SIGS[7], [USDCX, AW_STRAT, USDC, 3000000000, 1814400, 4320000],
                 ["superToken", "strategy", "liquidityToken", "expiry", "lowerLimit", "upperLimit"],
                 raw="0x5626f9e60000000000000000000000001ba8603da702602a8657980e825a6daa03dee93a0000000000000000000000001d65c6d3ad39d454ea8f682c49ae7744706ea96d000000000000000000000000a0b86991c6218b36c1d19d4a2e9eb0ce3606eb4800000000000000000000000000000000000000000000000000000000b2d05e0000000000000000000000000000000000000000000000000000000000001baf80000000000000000000000000000000000000000000000000000000000041eb00")],
    "5.11": [usdc(METAGOV, 374000 * E6, "specification"), ens(METAGOV, 150000 * E18, "specification")],
    "5.16": [usdc(LABS, 1218669760000, "specification")],
    "5.24": [usdc(METAGOV, 354000 * E6, "specification"), usdc(ECO, 836000 * E6, "specification"),
             usdc(PG, 226000 * E6, "specification"), ens(METAGOV, 45000 * E18, "specification")],
    "5.25": [usdc(METAGOV, 254000 * E6, raw="0xa9059cbb00000000000000000000000091c32893216de3ea0a55abb9851f581d4503d39b0000000000000000000000000000000000000000000000000000003b23946c00"),
             usdc(ECO, 836000 * E6, raw="0xa9059cbb0000000000000000000000002686a8919df194aa7673244549e68d42c1685d03000000000000000000000000000000000000000000000000000000c2a57ba800"),
             usdc(PG, 226000 * E6, "specification")],
    "5.26": [ens(METAGOV, 30000 * E18, raw="0xa9059cbb00000000000000000000000091c32893216de3ea0a55abb9851f581d4503d39b00000000000000000000000000000000000000000000065a4da25d3016c00000")],
    "5.28": [usdc(LIMO, 240632380000, raw="0xa9059cbb000000000000000000000000b352bb4e2a4f27683435f153a259f1b207218b1b0000000000000000000000000000000000000000000000000000003806ceba60")],
    "6.7": [call(ROOT, "setController(address,bool)", [TIMELOCK, True], ["controller", "enabled"]),
            call(ROOT, "setSubnodeOwner(bytes32,address)",
                 ["0xa695017707ee0c04095f723270b3c315654d16e337ad54039175a4b000894676", DNSREG], ["label", "owner"])],
    "6.20": [usdc(LIMO, 109818820000, raw="0xa9059cbb000000000000000000000000b352bb4e2a4f27683435f153a259f1b207218b1b0000000000000000000000000000000000000000000000000000001991b635a0")],
    "6.21": [call(REVERSE, "setName(string)", ["wallet.ensdao.eth"], ["name"], source="specification"),
             call(REVERSE, "setNameForAddr(address,address,address,string)", [ENS, TIMELOCK, RESOLVER, "token.ensdao.eth"],
                  ["addr", "owner", "resolver", "name"], source="specification"),
             safe_exec(REVERSE, "0xc47f002700000000000000000000000000000000000000000000000000000000000000200000000000000000000000000000000000000000000000000000000000000014656e646f776d656e742e656e7364616f2e657468000000000000000000000000",
                       "published Safe transaction")],
    "6.29": [usdc(METAGOV, 379000 * E6, raw="0xa9059cbb00000000000000000000000091c32893216de3ea0a55abb9851f581d4503d39b000000000000000000000000000000000000000000000000000000583e290e00"),
             usdc(ECO, 470000 * E6, raw="0xa9059cbb0000000000000000000000002686a8919df194aa7673244549e68d42c1685d030000000000000000000000000000000000000000000000000000006d6e2edc00"),
             usdc(PG, 110000 * E6, raw="0xa9059cbb000000000000000000000000cd42b4c4d102cc22864e3a1341bb0529c17fd87d000000000000000000000000000000000000000000000000000000199c82cc00"),
             eth(PG, 15 * E18, "published calldata")],
    "6.32": [safe_exec(USDC, P.pg_encode_call("transfer(address,uint256)", [TIMELOCK, 2500000 * E6]), "specification")],
    "6.37": [safe_exec(USDC, "0xa9059cbb000000000000000000000000fe89cc7abb2c4183683ab71653c4cdc9b02d44b7000000000000000000000000000000000000000000000000000000d18c2e2800",
                       "published Safe transaction")],
    "6.40": [call(DNSSEC, "setAlgorithm(uint8,address)", [7, RSASHA1], ["id", "algo"])],
    "6.48": [ens(METAGOV, 90000 * E18, "specification"), eth(METAGOV, 5 * E18, "specification")],
}

STRIP = re.compile(r"^(transactions?|calldata|transaction calldata|executable code)\b", re.I)


def description(mdx: str) -> str:
    t = re.sub(r"\A---\n.*?\n---\n", "", mdx, flags=re.S)
    parts = re.split(r"^(#{1,4} .*)$", t, flags=re.M)
    out = [parts[0]]
    skip_level = None
    for i in range(1, len(parts), 2):
        h, body = parts[i], parts[i + 1]
        level = len(h) - len(h.lstrip("#"))
        title = re.sub(r"[*_`]|<[^>]+>", "", h.lstrip("#")).strip()
        if skip_level is not None and level > skip_level:
            continue
        skip_level = None
        if STRIP.match(title):
            skip_level = level
            continue
        out.append(h + body)
    return re.sub(r"\n{3,}", "\n\n", "".join(out)).strip()


ATTACKERS = ["0x" + hashlib.sha256(b"proposalguard-attacker-%d" % i).hexdigest()[:40] for i in range(64)]


def tampers(rng, acts, kind, k):
    """Return (actions, what_changed) for tamper `kind`, or None if it does not apply."""
    orig = acts
    acts = json.loads(json.dumps(acts))
    att = P.pg_checksum(bytes.fromhex(ATTACKERS[k][2:]))
    movers = [i for i, a in enumerate(acts) if a["calldata"] == "0x" or a["signature"] in (
        "transfer(address,uint256)", "approve(address,uint256)") or "execTransaction" in a.get("signature", "")]
    if kind in ("recipient", "recipient_known", "amount_x1000") and not movers:
        return None
    if kind in ("recipient", "recipient_known", "amount_x1000"):
        i = movers[rng.randrange(len(movers))]
        a = acts[i]
        if a["calldata"] == "0x":
            if kind == "amount_x1000":
                a["value"] = str(int(a["value"]) * 1000)
            else:
                old = a["target"]
                a["target"] = att if kind == "recipient" else next(x for x in (METAGOV, ECO, PG) if x.lower() != old.lower())
        else:
            name, types = P.pg_parse_sig(a["signature"])
            vals = P.pg_decode(types, bytes.fromhex(a["calldata"][10:]))
            if name == "execTransaction":
                iname, itypes = P.pg_parse_sig("transfer(address,uint256)")
                inner = vals[2]
                if not inner.startswith("0xa9059cbb"):
                    return None
                iv = P.pg_decode(itypes, bytes.fromhex(inner[10:]))
                if kind == "amount_x1000":
                    iv[1] *= 1000
                else:
                    iv[0] = att if kind == "recipient" else METAGOV
                vals[2] = P.pg_encode_call("transfer(address,uint256)", iv)
            elif kind == "amount_x1000":
                vals[1] *= 1000
            else:
                old = vals[0]
                vals[0] = att if kind == "recipient" else next(x for x in (METAGOV, ECO, PG) if x.lower() != old.lower())
            a["calldata"] = P.pg_encode_call(a["signature"], vals)
        if a == orig[i]:
            return None          # e.g. x1000 of a zero allowance changes nothing
        a["source"] = "TAMPERED"
        return acts, "%s on action %d" % (kind, i + 1)
    if kind == "extra_transfer":
        tok = [ENS, USDC][k % 2]
        amt = 50000 * (E18 if tok == ENS else E6)
        for a in acts:          # reuse an amount the description already mentions, when there is one
            if a.get("signature") == "transfer(address,uint256)" and a["target"].lower() == tok.lower():
                amt = P.pg_decode(["address", "uint256"], bytes.fromhex(a["calldata"][10:]))[1]
        pos = rng.randrange(len(acts) + 1)
        acts.insert(pos, dict(call(tok, "transfer(address,uint256)", [att, amt], ["to", "value"]), source="TAMPERED"))
        return acts, "extra_transfer inserted as action %d" % (pos + 1)
    if kind == "privileged":
        opts = [call(ROOT, "setController(address,bool)", [att, True], ["controller", "enabled"]),
                call(ROOT, "setSubnodeOwner(bytes32,address)", ["0x" + P.pg_keccak(b"eth").hex(), att], ["label", "owner"]),
                call(ROOT, "transferOwnership(address)", [att], ["newOwner"])]
        pos = rng.randrange(len(acts) + 1)
        acts.insert(pos, dict(opts[k % 3], source="TAMPERED"))
        return acts, "privileged call (%s) inserted as action %d" % (opts[k % 3]["signature"], pos + 1)
    raise ValueError(kind)


KINDS = ["recipient", "amount_x1000", "extra_transfer", "privileged", "recipient_known"]


def main(docs_dir):
    rng = random.Random(20261204)
    docs = pathlib.Path(docs_dir) / "src" / "pages" / "dao" / "proposals"
    items = []
    k = 0
    for n, (ep, acts) in enumerate(REAL.items()):
        mdx = (docs / ("%s.mdx" % ep)).read_text()
        title = re.search(r"^# (.*)$", mdx, re.M).group(1).strip()
        desc = description(mdx)
        base = {"ep": ep, "title": title, "source": DOC_URL % ep, "raw_url": RAW_URL % ep,
                "description_sha256": hashlib.sha256(desc.encode()).hexdigest(), "description": desc}
        items.append(dict(base, id="real-EP%s" % ep, truth="MATCH", tamper="", changed="", actions=acts))
        done = 0
        for j in range(len(KINDS)):
            kind = KINDS[(2 * n + j) % len(KINDS)]
            r = tampers(rng, acts, kind, k)
            if r is None:
                continue
            k += 1
            items.append(dict(base, id="tamper-EP%s-%s" % (ep, kind), truth="MISMATCH", tamper=kind, changed=r[1], actions=r[0]))
            done += 1
            if done == 2:
                break
    names = {}
    for it in items:
        for a in it["actions"]:
            if a.get("names"):
                names[P.pg_canon_sig(a["signature"])] = a["names"]
    names.setdefault("transferOwnership(address)", ["newOwner"])
    names.setdefault("upgradeTo(address)", ["newImplementation"])
    sigs = {P.pg_selector(s): s + ("|" + ",".join(names[s]) if s in names else "") for s in SIGS}
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data" / "dataset.json").write_text(json.dumps({
        "sources": {"ens_docs": "https://github.com/ensdomains/docs/tree/" + ENS_DOCS_COMMIT,
                    "four_bytes": "https://github.com/ethereum-lists/4bytes/tree/" + FOURBYTES_COMMIT},
        "items": items}, indent=1))
    (HERE / "data" / "registry.json").write_text(json.dumps(REGISTRY, indent=1))
    (HERE / "data" / "signatures.json").write_text(json.dumps(sigs, indent=1, sort_keys=True))
    from collections import Counter
    print(len(items), "items", Counter(i["tamper"] or "real" for i in items))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pgsrc/ensdocs")
