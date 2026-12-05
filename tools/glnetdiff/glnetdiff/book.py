"""Normalize one genlayer-networks deployment into a network book (SPEC section 1)."""
import json
import re

from .abi import normalize_abi, runtime_code_hash

ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")


def _md_table(text, heading):
    """Rows of the first Markdown table after '## heading' as (cells, line_no)."""
    lines = text.split("\n")
    rows, inside, seen = [], False, False
    for i, ln in enumerate(lines, 1):
        if ln.strip().lower() == ("## " + heading).lower():
            inside = True
            continue
        if inside and ln.startswith("## "):
            break
        if inside and ln.strip().startswith("|"):
            seen = True
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            rows.append((cells, i))
        elif inside and seen and not ln.strip().startswith("|"):
            break
    return rows[1:] if rows else rows  # drop header row


def load_deployment(src, name):
    """src: Source for genlayer-networks. Returns a JSON-serializable dict."""
    index = src.json("index.json")
    entry = next((d for d in index.get("deployments", []) if d.get("name") == name), None)
    path = entry["path"] if entry else name
    book_rel = entry["book"] if entry else "%s/testnet_deployments.json" % name
    abi_rel = entry["abi"] if entry else "%s/abi" % name
    book_raw = src.json(book_rel)
    if entry:
        network, set_ = entry["network"], entry["set"]
    else:
        network = next(iter(book_raw))
        set_ = next(iter(book_raw[network]))
    group = book_raw[network][set_]
    book_text = src.read(book_rel)
    book = {}
    for k, v in group.items():
        if isinstance(v, str) and ADDR_RE.fullmatch(v):
            line = None
            needle = '"%s": "%s"' % (k, v)
            i = book_text.find(needle)
            if i >= 0:
                line = book_text.count("\n", 0, i) + 1
            book[k] = {"address": v, "loc": src.loc(book_rel, line=line, pointer="/%s/%s/%s" % (network, set_, k))}
    artifacts = {}
    dup_names = []
    for rel in src.walk(abi_rel):
        if not rel.endswith(".json") or rel.endswith(".dbg.json"):
            continue
        art = src.json(rel)
        if not isinstance(art, dict) or "abi" not in art:
            continue
        cname = art.get("contractName") or rel.rsplit("/", 1)[-1][:-5]
        entries, dups = normalize_abi(art["abi"])
        rec = {
            "sourceName": art.get("sourceName"),
            "entries": entries,
            "code": runtime_code_hash(art.get("deployedBytecode", "")),
            "loc": src.loc(rel),
        }
        if dups:
            rec["conflicting_duplicates"] = dups
        if cname in artifacts:
            dup_names.append(cname)
        artifacts[cname] = rec
    commit_txt = src.read("%s/COMMIT" % path).strip() if src.exists("%s/COMMIT" % path) else None
    readme = {"params": {}, "addresses": {}, "commitment": None}
    readme_rel = "%s/README.md" % path
    if src.exists(readme_rel):
        t = src.read(readme_rel)
        for cells, ln in _md_table(t, "Parameters"):
            if len(cells) >= 2:
                readme["params"][re.sub(r"\s+", " ", cells[0])] = {
                    "value": re.sub(r"\s+", " ", cells[1]), "loc": src.loc(readme_rel, line=ln)}
        for cells, ln in _md_table(t, "Key addresses"):
            if len(cells) >= 2:
                m = ADDR_RE.search(cells[1])
                if m:
                    readme["addresses"][cells[0]] = {"address": m.group(0), "loc": src.loc(readme_rel, line=ln)}
        m = re.search(r"manifest commitment `(0x[0-9a-fA-F]{64})`", t)
        if m:
            readme["commitment"] = {"value": m.group(1), "loc": src.loc(readme_rel, line=t.count("\n", 0, m.start()) + 1)}
    idx = None
    if entry:
        idx = {k: entry.get(k) for k in ("network", "set", "book", "abi", "addressManager", "consensusCommit")}
        idx["loc"] = src.loc("index.json", pointer="/deployments/%d" % index["deployments"].index(entry))
    return {
        "name": name,
        "index": idx,
        "commit_file": {"value": commit_txt, "loc": src.loc("%s/COMMIT" % path)} if commit_txt else None,
        "book": book,
        "artifacts": artifacts,
        "duplicate_artifact_names": dup_names,
        "readme": readme,
        "provenance": {"repo": src.name, "commit": src.commit},
    }


def effective_abi(dep, key):
    """SPEC 3: effective deployed ABI of book key `key`. Returns (entries, [artifact names]) or (None, [])."""
    arts = dep["artifacts"]
    if key == "Staking":
        names = [n for n in ("Staking", "IGenLayerStaking") if n in arts]
        names += sorted(n for n, a in arts.items() if (a.get("sourceName") or "").startswith("contracts/staking/"))
        if not names:
            return None, []
        merged = {}
        for n in names:
            for k, v in arts[n]["entries"].items():
                merged.setdefault(k, v)
        return merged, names
    for cand in (key, key[: -len("Implementation")] if key.endswith("Implementation") else None):
        if cand and cand in arts:
            return arts[cand]["entries"], [cand]
    rec = dep["book"].get(key)
    if rec:
        a = rec["address"].lower()
        for k2, r2 in sorted(dep["book"].items()):
            if k2 != key and r2["address"].lower() == a and k2 in arts:
                return arts[k2]["entries"], [k2]
    return None, []
