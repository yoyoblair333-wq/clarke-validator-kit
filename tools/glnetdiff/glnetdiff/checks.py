"""Cross-source consistency checks C1-C11 (SPEC section 3)."""
import re

from .book import effective_abi
from .keccak import checksum_ok, to_checksum

ROLE_KEY = {"consensusMain": "ConsensusMain", "consensusData": "ConsensusData", "staking": "Staking",
            "feeManager": "FeeManager", "roundsStorage": "RoundsStorage", "appeals": "Appeals"}
GOV_MAP = {"ValidatorWallet": "ValidatorWalletBlueprint"}
DOCS_CHAIN_ID = "4221"


def F(code, level, title, *sides, **kw):
    d = {"code": code, "level": level, "title": title, "sides": list(sides)}
    d.update(kw)
    return d


def side(label, value, loc):
    return {"source": label, "value": value, "loc": loc}


OTHER_BOOKS = {}


def _holders(deps, addr):
    """Every (deployment, key) holding addr, across the compared books and every other book in index.json."""
    a = (addr or "").lower()
    out = ["%s:%s" % (n, k) for n, d in sorted(deps.items()) for k, r in sorted(d["book"].items()) if r["address"].lower() == a]
    out += ["%s:%s" % (n, k) for n, b in sorted(OTHER_BOOKS.items()) if n not in deps for k, v in sorted(b.items()) if v.lower() == a]
    return out


def _found_in(dep, ident):
    return sorted(n for n, art in dep["artifacts"].items() if ident in art["entries"])


def _url(u):
    return (u or "").rstrip("/")


def subset_findings(code, who, entries, deployed, dep_label, key, loc, art_names, dep_loc, dep=None):
    out = []
    for ident, at in sorted(entries.items()):
        if ident.startswith(("constructor", "fallback", "receive")):
            continue
        if ident not in deployed:
            out.append(F(code, "DRIFT", "%s: ABI entry %s is not in the deployed %s ABI (%s)" % (who, ident, key, dep_label),
                         side(who, ident, loc), side("%s effective ABI of %s (%s)" % (dep_label, key, "+".join(art_names)), None, dep_loc),
                         entry_found_in_other_artifacts=_found_in(dep, ident) if dep else []))
            continue
        d = deployed[ident]
        for attr in ("mutability", "outputs", "indexed", "anonymous"):
            if attr in at and attr in d and at[attr] != d[attr]:
                out.append(F(code, "DRIFT", "%s: %s of %s differs from the deployed %s ABI (%s)" % (who, attr, ident, key, dep_label),
                             side(who, at[attr], loc), side("%s %s" % (dep_label, key), d[attr], dep_loc)))
    return out


def run_checks(deps, presets, docs, gov, literals, other_books=None):
    OTHER_BOOKS.clear()
    OTHER_BOOKS.update(other_books or {})
    out = []
    # C1, C2, C3: SDK presets
    for p in presets:
        dep = deps.get(p["deployment"])
        if dep is None:
            continue
        for role, c in sorted(p["contracts"].items()):
            key = ROLE_KEY[role]
            brec = dep["book"].get(key)
            if brec and (c["address"] or "").lower() != brec["address"].lower():
                out.append(F("C1", "DRIFT", "%s %s address differs from the %s book key %s" % (p["id"], role, p["deployment"], key),
                             side(p["id"], c["address"], c["loc"]), side("%s book %s" % (p["deployment"], key), brec["address"], brec["loc"]),
                             preset_address_held_by=_holders(deps, c["address"])))
            deployed, names = effective_abi(dep, key)
            if deployed is None:
                continue
            dep_loc = dep["artifacts"][names[0]]["loc"]
            out += subset_findings("C2", "%s %s" % (p["id"], role), c["entries"], deployed, p["deployment"], key, c["loc"], names, dep_loc, dep)
        net = docs["networks"].get(p["docs_section"], {})
        pairs = [("chain id", str(p["chain_id"]), net.get("Chain ID")),
                 ("chain RPC", _url(p["rpc"]), net.get("GenLayer Chain RPC")),
                 ("explorer", _url(p["explorer"]), net.get("Chain Explorer"))]
        for what, pv, dv in pairs:
            if dv is not None and pv != _url(dv["value"]):
                out.append(F("C3", "DRIFT", "%s %s differs from genlayer-docs %s" % (p["id"], what, p["docs_section"]),
                             side(p["id"], pv, p["loc"]), side("genlayer-docs networks.mdx", dv["value"], dv["loc"])))
    # C4: docs AddressManager and chain id
    for sec, dname in (("Testnet Clarke", "clarke"), ("Testnet Bradbury", "bradbury-phase-3")):
        dep = deps.get(dname)
        if not dep:
            continue
        am = dep["book"].get("AddressManager")
        net = docs["networks"].get(sec, {})
        setup = docs["setup"].get(sec, {})
        for label, rec in (("networks.mdx AddressManager", net.get("AddressManager")),
                           ("networks.mdx verify sentence", net.get("AddressManager (verify sentence)")),
                           ("setup-guide.mdx consensusaddress", setup.get("consensusaddress"))):
            if rec and am and rec["value"].lower() != am["address"].lower():
                out.append(F("C4", "DRIFT", "genlayer-docs %s (%s) differs from the %s book AddressManager" % (label, sec, dname),
                             side("genlayer-docs " + label, rec["value"], rec["loc"]), side(dname + " book AddressManager", am["address"], am["loc"])))
        for label, rec in (("networks.mdx Chain ID", net.get("Chain ID")), ("networks.mdx AddToWallet chainId", net.get("AddToWallet chainId")),
                           ("setup-guide.mdx chainid", setup.get("chainid"))):
            if rec and rec["value"] != DOCS_CHAIN_ID:
                out.append(F("C4", "DRIFT", "genlayer-docs %s (%s) is not %s" % (label, sec, DOCS_CHAIN_ID),
                             side("genlayer-docs " + label, rec["value"], rec["loc"])))
    # C5: docs protocol manifests
    for dname, man in sorted(docs["manifests"].items()):
        dep = deps.get(dname)
        if not dep:
            continue
        book = dep["book"]
        am = book.get("AddressManager")
        if am and (man["registry"] or "").lower() != am["address"].lower():
            out.append(F("C5", "DRIFT", "genlayer-docs %s manifest registry differs from the book AddressManager" % dname,
                         side("manifest registry", man["registry"], man["loc"]), side(dname + " book AddressManager", am["address"], am["loc"])))
        by_addr = {}
        for k, r in book.items():
            by_addr.setdefault(r["address"].lower(), []).append(k)
        for e in man["entries"]:
            k, a = e["key"], e["addr"]
            if k in book and book[k]["address"].lower() != a.lower():
                out.append(F("C5", "DRIFT", "genlayer-docs %s manifest entry %s points elsewhere than the book" % (dname, k),
                             side("manifest " + k, a, e["loc"]), side(dname + " book " + k, book[k]["address"], book[k]["loc"]),
                             manifest_address_held_by=_holders(deps, a)))
            elif k not in book and a.lower() not in by_addr:
                out.append(F("C5", "DRIFT", "genlayer-docs %s manifest entry %s has an address that is not in the %s book" % (dname, k, dname),
                             side("manifest " + k, a, e["loc"]), manifest_address_held_by=_holders(deps, a)))
            elif k not in book:
                out.append(F("C5", "NOTE", "genlayer-docs %s manifest key %s is not a book key; its address is book key(s) %s" % (dname, k, ", ".join(sorted(by_addr[a.lower()]))),
                             side("manifest " + k, a, e["loc"])))
        rc = dep["readme"].get("commitment")
        if rc and man.get("commitment") and rc["value"].lower() != man["commitment"].lower():
            out.append(F("C5", "DRIFT", "genlayer-docs %s manifest commitment differs from the README commitment" % dname,
                         side("manifest commitment", man["commitment"], man["loc"]), side(dname + " README", rc["value"], rc["loc"])))
        if man.get("chainId") and str(man["chainId"]) != DOCS_CHAIN_ID:
            out.append(F("C5", "DRIFT", "genlayer-docs %s manifest chainId is not %s" % (dname, DOCS_CHAIN_ID), side("manifest chainId", man["chainId"], man["loc"])))
    # C6: README key-address table vs book; C7: index vs book/COMMIT; C11: unresolvable ABI
    for dname, dep in sorted(deps.items()):
        book = dep["book"]
        for label, rec in sorted(dep["readme"]["addresses"].items()):
            keys = [re.sub(r"\s*\(.*?\)\s*", "", x).strip() for x in label.split(" / ")]
            for k in keys:
                if k in book:
                    if book[k]["address"].lower() != rec["address"].lower():
                        out.append(F("C6", "DRIFT", "%s README key address %s differs from the book" % (dname, k),
                                     side("README " + label, rec["address"], rec["loc"]), side("book " + k, book[k]["address"], book[k]["loc"])))
                else:
                    out.append(F("C6", "NOTE", "%s README label '%s' is not a book key" % (dname, k),
                                 side("README " + label, rec["address"], rec["loc"]), address_held_by=_holders(deps, rec["address"])))
        idx = dep.get("index")
        am = book.get("AddressManager")
        if idx and am and (idx.get("addressManager") or "").lower() != am["address"].lower():
            out.append(F("C7", "DRIFT", "%s index.json addressManager differs from the book" % dname,
                         side("index.json", idx.get("addressManager"), idx["loc"]), side("book AddressManager", am["address"], am["loc"])))
        cf = dep.get("commit_file")
        if idx and cf and (idx.get("consensusCommit") or "") != cf["value"]:
            out.append(F("C7", "DRIFT", "%s index.json consensusCommit differs from COMMIT" % dname,
                         side("index.json", idx.get("consensusCommit"), idx["loc"]), side("COMMIT", cf["value"], cf["loc"])))
        for k in sorted(book):
            e, _ = effective_abi(dep, k)
            if e is None:
                out.append(F("C11", "NOTE", "%s book key %s has no resolvable ABI artifact" % (dname, k), side("book " + k, book[k]["address"], book[k]["loc"])))
    # C8: governance POC
    clarke = deps.get("clarke")
    if gov and clarke:
        for fname, rec in sorted(gov["abis"].items()):
            key = GOV_MAP.get(fname, fname)
            deployed, names = effective_abi(clarke, key)
            if deployed is None:
                out.append(F("C8", "NOTE", "governance POC ABI %s has no Clarke artifact to compare with" % fname, side("POC " + fname, None, rec["loc"])))
                continue
            out += subset_findings("C8", "governance POC %s" % fname, rec["entries"], deployed, "clarke", key, rec["loc"], names, clarke["artifacts"][names[0]]["loc"], clarke)
        am = gov["config"].get("addressManager")
        if am:
            hold = _holders(deps, am["value"])
            out.append(F("C8", "NOTE", "governance POC default addressManager belongs to %s" % (", ".join(hold) if hold else "no genlayer-networks book"),
                         side("POC src/config/chain.ts", am["value"], am["loc"]), address_held_by=hold))
    # C9: "Clarke runs the Bradbury Phase 3 contracts" claims
    p3 = deps.get("bradbury-phase-3")
    if p3 and clarke:
        per_role = {}
        for role, key in ROLE_KEY.items():
            a, _ = effective_abi(p3, key)
            b, _ = effective_abi(clarke, key)
            if a is None or b is None:
                per_role[role] = "unresolved"
            else:
                add, rem = len(set(b) - set(a)), len(set(a) - set(b))
                chg = sum(1 for k in set(a) & set(b) if a[k] != b[k])
                per_role[role] = "identical" if not (add or rem or chg) else "differs (+%d, -%d, ~%d entries)" % (add, rem, chg)
        only_b = sorted(set(clarke["artifacts"]) - set(p3["artifacts"]))
        only_a = sorted(set(p3["artifacts"]) - set(clarke["artifacts"]))
        code = sorted(n for n in set(p3["artifacts"]) & set(clarke["artifacts"]) if p3["artifacts"][n]["code"] != clarke["artifacts"][n]["code"])
        claims = [c for p in presets for c in p["claims"]] + docs.get("claims", [])
        for c in claims:
            out.append(F("C9", "NOTE", "text says Clarke is/runs the Bradbury Phase 3 contracts; per SDK role: %s; Clarke has %d artifacts Phase 3 lacks and lacks %d; %d shared artifacts have different runtime code"
                         % (", ".join("%s %s" % kv for kv in per_role.items()), len(only_b), len(only_a), len(code)),
                         side("claim", c["text"], c["loc"]), per_role=per_role, clarke_only_artifacts=only_b,
                         phase3_only_artifacts=only_a, code_changed_artifacts=code))
    # C10: EIP-55
    seen = set()
    for addr, loc in literals:
        if (addr, loc["path"], loc.get("line")) in seen:
            continue
        seen.add((addr, loc["path"], loc.get("line")))
        if not checksum_ok(addr):
            out.append(F("C10", "NOTE", "mixed-case address literal with an invalid EIP-55 checksum", side("literal", addr, loc), expected=to_checksum(addr)))
    return out
