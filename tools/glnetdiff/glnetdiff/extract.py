"""Extract SDK presets, genlayer-docs network facts and governance POC facts."""
import json
import re

from .abi import normalize_abi
from .pylit import PyModules
from .tslit import TsModules

ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")
CLAIM_RE = re.compile(r"Bradbury Phase 3 contracts")

PY_ROLES = {"consensus_main_contract": "consensusMain", "consensus_data_contract": "consensusData",
            "staking_contract": "staking", "fee_manager_contract": "feeManager",
            "rounds_storage_contract": "roundsStorage", "appeals_contract": "appeals"}
JS_ROLES = {"consensusMainContract": "consensusMain", "consensusDataContract": "consensusData",
            "stakingContract": "staking", "feeManagerContract": "feeManager",
            "roundsStorageContract": "roundsStorage", "appealsContract": "appeals"}

PRESETS = [
    # (id, source, kind, file, variable, deployment, docs network section)
    ("genlayer-py:testnet_clarke", "genlayer-py", "py", "genlayer_py/chains/testnet_clarke.py", "testnet_clarke", "clarke", "Testnet Clarke"),
    ("genlayer-py:testnet_bradbury", "genlayer-py", "py", "genlayer_py/chains/testnet_bradbury.py", "testnet_bradbury", "bradbury-phase-3", "Testnet Bradbury"),
    ("genlayer-js@v2:testnetClarke", "genlayer-js@v2", "ts", "src/chains/testnetClarke.ts", "testnetClarke", "clarke", "Testnet Clarke"),
    ("genlayer-js@v2:testnetBradbury", "genlayer-js@v2", "ts", "src/chains/testnetBradbury.ts", "testnetBradbury", "bradbury-phase-3", "Testnet Bradbury"),
    ("genlayer-js@feat/testnet-clarke:testnetClarke", "genlayer-js@feat/testnet-clarke", "ts", "src/chains/testnetClarke.ts", "testnetClarke", "clarke", "Testnet Clarke"),
    ("genlayer-js@feat/testnet-clarke:testnetBradbury", "genlayer-js@feat/testnet-clarke", "ts", "src/chains/testnetBradbury.ts", "testnetBradbury", "bradbury-phase-3", "Testnet Bradbury"),
]


def _find_line(src, rels, needle):
    for rel in rels:
        if src.exists(rel):
            t = src.read(rel)
            i = t.find(needle)
            if i >= 0:
                return rel, t.count("\n", 0, i) + 1
    return rels[0], None


def _claims(src, rel):
    t = src.read(rel)
    out = []
    for m in CLAIM_RE.finditer(t):
        ln = t.count("\n", 0, m.start()) + 1
        line = t.split("\n")[ln - 1].strip()
        out.append({"text": line[:240], "loc": src.loc(rel, line=ln)})
    return out


def extract_preset(srcs, spec):
    pid, sname, kind, rel, var, dep, section = spec
    src = srcs[sname]
    if not src.exists(rel):
        return None
    if kind == "py":
        mods = PyModules(src)
        env = mods.module(rel[:-3].replace("/", "."))
        chain = env.get(var)
        roles = PY_ROLES
        cid = chain.get("id")
        rpc = (chain.get("rpc_urls") or {}).get("default", {}).get("http", [None])[0]
        expl = (chain.get("block_explorers") or {}).get("default", {}).get("url")
        imported = [rel, "genlayer_py/chains/testnet_bradbury.py"]
    else:
        mods = TsModules(src)
        env = mods.module(rel)
        chain = env.get(var)
        roles = JS_ROLES
        cid = chain.get("id")
        rpc = (chain.get("rpcUrls") or {}).get("default", {}).get("http", [None])[0]
        expl = (chain.get("blockExplorers") or {}).get("default", {}).get("url")
        imported = [rel, "src/chains/testnetBradbury.ts"]
    contracts = {}
    for k, role in roles.items():
        c = chain.get(k)
        if not isinstance(c, dict):
            continue
        addr = c.get("address")
        abi = c.get("abi") if isinstance(c.get("abi"), list) else []
        entries, dups = normalize_abi(abi)
        frel, ln = _find_line(src, imported, addr or "\x00")
        contracts[role] = {"address": addr, "entries": entries, "abi_len": len(abi), "loc": src.loc(frel, line=ln)}
    return {
        "id": pid, "deployment": dep, "docs_section": section,
        "chain_id": cid, "rpc": rpc, "explorer": expl,
        "contracts": contracts,
        "loc": src.loc(rel, line=(env.get("__lines__") or {}).get(var)),
        "claims": _claims(src, rel),
    }


def _section(text, heading_re):
    """Body of the section whose heading matches, up to the next heading outside code fences."""
    lines = text.split("\n")
    start = None
    fence = False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        if start is None:
            if re.match(heading_re, ln):
                start = i + 1
        elif re.match(r"#{1,6} ", ln):
            return "\n".join(lines[start:i]), start
    if start is None:
        return None, 0
    return "\n".join(lines[start:]), start


def extract_docs(srcs):
    src = srcs["genlayer-docs"]
    out = {"networks": {}, "setup": {}, "manifests": {}, "claims": []}
    rel = "pages/developers/networks.mdx"
    t = src.read(rel)
    for sec in ("Testnet Clarke", "Testnet Bradbury"):
        body, off = _section(t, r"^## %s\s*$" % sec)
        if body is None:
            continue
        rows = {}
        for i, ln in enumerate(body.split("\n")):
            m = re.match(r"\|\s*\*\*(.+?)\*\*\s*\|\s*(.+?)\s*\|\s*$", ln)
            if m:
                val = m.group(2)
                u = re.search(r"\((https?://[^)]+)\)", val) or re.search(r"`([^`]+)`", val)
                rows[m.group(1)] = {"value": u.group(1) if u else val, "loc": src.loc(rel, line=off + i + 1)}
        for m in re.finditer(r"the AddressManager is `(0x[0-9a-fA-F]{40})`", body):
            rows["AddressManager (verify sentence)"] = {"value": m.group(1), "loc": src.loc(rel, line=off + body.count("\n", 0, m.start()) + 1)}
        for m in re.finditer(r'chainId: "(0x[0-9a-fA-F]+)"', body):
            rows["AddToWallet chainId"] = {"value": str(int(m.group(1), 16)), "loc": src.loc(rel, line=off + body.count("\n", 0, m.start()) + 1)}
        out["networks"][sec] = rows
    out["claims"] += _claims(src, rel)
    rel = "pages/validators/setup-guide.mdx"
    t = src.read(rel)
    for sec in ("Testnet Clarke", "Testnet Bradbury"):
        body, off = _section(t, r"^##### %s\s*$" % sec)
        if body is None:
            continue
        vals = {}
        for i, ln in enumerate(body.split("\n")):
            m = re.match(r"\s*(consensusaddress|chainid|genesis|genlayerchainrpcurl|genlayerchainwebsocketurl):\s*\"?([^\"#\s]+)\"?", ln)
            if m and m.group(1) not in vals:
                vals[m.group(1)] = {"value": m.group(2), "loc": src.loc(rel, line=off + i + 1)}
        out["setup"][sec] = vals
    for name, dep in (("clarke", "clarke"), ("bradbury", "bradbury-phase-3")):
        rel = "content/validators/%s.protocol-manifest.json" % name
        if not src.exists(rel):
            continue
        text = src.read(rel)
        d = json.loads(text)
        entries = []
        for e in d.get("entries", []):
            i = text.find('"%s"' % e["addr"])
            entries.append({"key": e["key"], "addr": e["addr"],
                            "loc": src.loc(rel, line=text.count("\n", 0, i) + 1 if i >= 0 else None)})
        out["manifests"][dep] = {"chainId": d.get("chainId"), "registry": d.get("registry"),
                                 "commitment": d.get("commitment"), "entries": entries, "loc": src.loc(rel)}
    return out


def extract_governance(srcs):
    src = srcs["genlayer-consensus-governance"]
    abis = {}
    for rel in src.walk("src/abi"):
        if not rel.endswith(".json") or rel.endswith("provenance.json"):
            continue
        d = src.json(rel)
        if isinstance(d, dict) and "abi" in d:
            d = d["abi"]
        entries, _ = normalize_abi(d)
        abis[rel.rsplit("/", 1)[-1][:-5]] = {"entries": entries, "loc": src.loc(rel)}
    cfg = {}
    rel = "src/config/chain.ts"
    if src.exists(rel):
        t = src.read(rel)
        for key in ("chainId", "rpcUrl", "explorerUrl", "addressManager"):
            m = re.search(r"%s:[^\n]*\?\?\s*'?([^')\n]+)'?" % key, t)
            if m:
                cfg[key] = {"value": m.group(1).strip(), "loc": src.loc(rel, line=t.count("\n", 0, m.start()) + 1)}
    return {"abis": abis, "config": cfg}


def all_address_literals(srcs, rels_by_src):
    """(address, loc) for every 0x40-hex literal in the given files (for C10)."""
    out = []
    for sname, rels in rels_by_src.items():
        src = srcs[sname]
        for rel in rels:
            if not src.exists(rel):
                continue
            t = src.read(rel)
            for m in ADDR_RE.finditer(t):
                if m.end() < len(t) and re.match(r"[0-9a-fA-F]", t[m.end()]):
                    continue  # part of a longer hex string
                out.append((m.group(0), src.loc(rel, line=t.count("\n", 0, m.start()) + 1)))
    return out
