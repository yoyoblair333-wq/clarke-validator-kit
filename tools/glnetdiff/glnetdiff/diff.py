"""Typed semantic diff between two normalized deployments (SPEC section 2)."""
from collections import defaultdict

from .abi import kind_name


def _item(code, cat, subject, a_loc=None, b_loc=None, **kw):
    d = {"code": code, "category": cat, "subject": subject}
    if a_loc is not None:
        d["a"] = a_loc
    if b_loc is not None:
        d["b"] = b_loc
    d.update(kw)
    return d


def _alias_sets(book):
    by = defaultdict(list)
    for k, r in book.items():
        by[r["address"].lower()].append(k)
    return {tuple(sorted(v)) for v in by.values() if len(v) > 1}


def diff_entries(cname, ea, eb, a_loc, b_loc):
    out = []
    ka, kb = set(ea), set(eb)
    removed, added = sorted(ka - kb), sorted(kb - ka)
    # E3 pairing: same artifact, kind, name; exactly one removed and one added
    rem_by, add_by = defaultdict(list), defaultdict(list)
    for k in removed:
        rem_by[kind_name(k)].append(k)
    for k in added:
        add_by[kind_name(k)].append(k)
    paired = set()
    for kn in sorted(set(rem_by) & set(add_by)):
        if len(rem_by[kn]) == 1 and len(add_by[kn]) == 1:
            r, a = rem_by[kn][0], add_by[kn][0]
            paired.update((r, a))
            out.append(_item("E3", "entry.signature_changed", "%s.%s" % (cname, kn[1]), a_loc, b_loc,
                             kind=kn[0], before=r, after=a))
    for k in removed:
        if k not in paired:
            out.append(_item("E2", "entry.removed", "%s %s" % (cname, k), a_loc, None, artifact=cname, entry=k))
    for k in added:
        if k not in paired:
            out.append(_item("E1", "entry.added", "%s %s" % (cname, k), None, b_loc, artifact=cname, entry=k))
    for k in sorted(ka & kb):
        x, y = ea[k], eb[k]
        if x == y:
            continue
        if x.get("mutability") != y.get("mutability"):
            out.append(_item("E4", "function.mutability_changed", "%s %s" % (cname, k), a_loc, b_loc,
                             before=x.get("mutability"), after=y.get("mutability")))
        if x.get("outputs") != y.get("outputs"):
            out.append(_item("E5", "function.outputs_changed", "%s %s" % (cname, k), a_loc, b_loc,
                             before=x.get("outputs"), after=y.get("outputs")))
        if x.get("indexed") != y.get("indexed") or x.get("anonymous") != y.get("anonymous"):
            out.append(_item("E6", "event.indexing_changed", "%s %s" % (cname, k), a_loc, b_loc,
                             before={"indexed": x.get("indexed"), "anonymous": x.get("anonymous")},
                             after={"indexed": y.get("indexed"), "anonymous": y.get("anonymous")}))
    return out


def diff_deployments(A, B):
    items = []
    ba, bb = A["book"], B["book"]
    for k in sorted(set(bb) - set(ba)):
        items.append(_item("B1", "book.key_added", k, None, bb[k]["loc"], address=bb[k]["address"]))
    for k in sorted(set(ba) - set(bb)):
        items.append(_item("B2", "book.key_removed", k, ba[k]["loc"], None, address=ba[k]["address"]))
    for k in sorted(set(ba) & set(bb)):
        if ba[k]["address"].lower() != bb[k]["address"].lower():
            items.append(_item("B3", "book.key_repointed", k, ba[k]["loc"], bb[k]["loc"],
                               before=ba[k]["address"], after=bb[k]["address"]))
        else:
            items.append(_item("B4", "book.key_unchanged", k, ba[k]["loc"], bb[k]["loc"], address=bb[k]["address"]))
    sa, sb = _alias_sets(ba), _alias_sets(bb)
    for s in sorted(sb - sa):
        items.append(_item("B5", "book.alias_added", " = ".join(s), None, bb[s[0]]["loc"], keys=list(s)))
    for s in sorted(sa - sb):
        items.append(_item("B5", "book.alias_removed", " = ".join(s), ba[s[0]]["loc"], None, keys=list(s)))

    xa, xb = A["artifacts"], B["artifacts"]
    for n in sorted(set(xb) - set(xa)):
        items.append(_item("X1", "artifact.added", n, None, xb[n]["loc"], entries=len(xb[n]["entries"])))
    for n in sorted(set(xa) - set(xb)):
        items.append(_item("X2", "artifact.removed", n, xa[n]["loc"], None, entries=len(xa[n]["entries"])))
    for n in sorted(set(xa) & set(xb)):
        if xa[n]["sourceName"] != xb[n]["sourceName"]:
            items.append(_item("X3", "artifact.moved", n, xa[n]["loc"], xb[n]["loc"],
                               before=xa[n]["sourceName"], after=xb[n]["sourceName"]))
        if xa[n]["code"] != xb[n]["code"]:
            items.append(_item("X4", "artifact.code_changed", n, xa[n]["loc"], xb[n]["loc"]))
        items.extend(diff_entries(n, xa[n]["entries"], xb[n]["entries"], xa[n]["loc"], xb[n]["loc"]))

    pa, pb = A["readme"]["params"], B["readme"]["params"]
    for p in sorted(set(pb) - set(pa)):
        items.append(_item("P1", "param.added", p, None, pb[p]["loc"], after=pb[p]["value"]))
    for p in sorted(set(pa) - set(pb)):
        items.append(_item("P1", "param.removed", p, pa[p]["loc"], None, before=pa[p]["value"]))
    for p in sorted(set(pa) & set(pb)):
        if pa[p]["value"] != pb[p]["value"]:
            items.append(_item("P1", "param.changed", p, pa[p]["loc"], pb[p]["loc"],
                               before=pa[p]["value"], after=pb[p]["value"]))

    ia, ib = A.get("index"), B.get("index")
    if ia and ib:
        for f in ("network", "set", "book", "abi", "addressManager", "consensusCommit"):
            va, vb = ia.get(f), ib.get(f)
            if f in ("book", "abi") and va and vb and va.replace(A["name"], "*") == vb.replace(B["name"], "*"):
                continue
            if f == "set" and va and vb and va.replace(A["name"].replace("-", "_"), "*") == vb.replace(B["name"].replace("-", "_"), "*"):
                continue
            if va != vb:
                items.append(_item("I1", "index.changed", f, ia["loc"], ib["loc"], before=va, after=vb))
    return items


def summarize(items):
    c = defaultdict(int)
    for it in items:
        c[it["category"]] += 1
    return dict(sorted(c.items()))
