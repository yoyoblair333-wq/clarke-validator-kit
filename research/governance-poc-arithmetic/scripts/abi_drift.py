"""Compare the POC's vendored governance ABIs with the deployed Clarke ABIs.

Stdlib only. Usage: python3 abi_drift.py <poc_repo> <genlayer-networks_repo> [out.json]
Signatures are canonical (functions, events, errors with full tuple types),
plus state mutability for functions.
"""
import json, os, sys


def canon(p):
    t = p["type"]
    if t.startswith("tuple"):
        return "(" + ",".join(canon(c) for c in p["components"]) + ")" + t[5:]
    return t


def sigs(abi):
    out = set()
    for it in abi:
        if it["type"] in ("function", "event", "error"):
            s = f'{it["type"]} {it["name"]}(' + ",".join(canon(p) for p in it["inputs"]) + ")"
            if it["type"] == "function":
                s += " -> (" + ",".join(canon(p) for p in it["outputs"]) + ") " + it.get("stateMutability", "")
            out.add(s)
    return out


def main(poc, nets, out=None):
    poc_dir = os.path.join(poc, "src", "abi")
    clarke = os.path.join(nets, "clarke", "abi")
    index = {}
    for root, _, files in os.walk(clarke):
        for f in files:
            if f.endswith(".json") and not f.endswith(".dbg.json"):
                index[f[:-5]] = os.path.join(root, f)
    report = {}
    for f in sorted(os.listdir(poc_dir)):
        if not f.endswith(".json") or f == "provenance.json":
            continue
        name = f[:-5]
        a = json.load(open(os.path.join(poc_dir, f)))
        a = a["abi"] if isinstance(a, dict) else a
        if name not in index:
            report[name] = {"inClarke": False}
            continue
        b = json.load(open(index[name]))["abi"]
        sa, sb = sigs(a), sigs(b)
        report[name] = {"inClarke": True, "pocItems": len(sa), "clarkeItems": len(sb),
                        "onlyInPoc": sorted(sa - sb), "onlyInClarke": sorted(sb - sa)}
    summary = {
        "contracts": len(report),
        "matchedInClarke": sum(1 for r in report.values() if r["inClarke"]),
        "pocItemsMissingFromClarke": sum(len(r.get("onlyInPoc", [])) for r in report.values()),
        "clarkeItemsNotVendored": sum(len(r.get("onlyInClarke", [])) for r in report.values()),
    }
    res = {"summary": summary, "perContract": report}
    if out:
        json.dump(res, open(out, "w"), indent=1, sort_keys=True)
    return res


if __name__ == "__main__":
    r = main(*sys.argv[1:4])
    print(json.dumps(r["summary"]))
    for k, v in r["perContract"].items():
        if not v["inClarke"] or v["onlyInPoc"] or v["onlyInClarke"]:
            print(k, json.dumps({kk: vv for kk, vv in v.items()})[:600])
