#!/usr/bin/env python3
"""Combine the raw scan outputs in data/ into data/findings.json (stdlib only).

Reads: prereg.json, data/scan/*.json (method B), data/reuse/*.json (method A),
data/manifests.json, data/registry/registry.json, data/controls/*, data/inline_notices.json,
data/patch_check/*.

Hand-reading rule (stated in RESULTS.md, applied here): a licence file whose fingerprints
include BUSL-1.1 is mapped as BUSL-1.1, because its MIT and Apache-2.0 fingerprints sit inside
the BUSL parameter block (LICENSE:9 and LICENSE:16). word_piece_tokenizer/LICENSE.txt, which
the fingerprints do not class, reads by hand as CC0-1.0. genlayer-docs/NOTICE is a one-line
pointer to the README and not a licence text.

Usage: python3 -I build_results.py   (run from the study folder)
"""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(HERE, "data")
pre = json.load(open(os.path.join(HERE, "prereg.json")))
repos = [r["repo"] for r in pre["repos"]]
scan = {r: json.load(open(os.path.join(D, "scan", r + ".json"))) for r in repos}
reuse = {r: json.load(open(os.path.join(D, "reuse", r + ".json"))) for r in repos}
manifests = json.load(open(os.path.join(D, "manifests.json")))
registry = json.load(open(os.path.join(D, "registry", "registry.json")))
i5_kinds = json.load(open(os.path.join(D, "i5_kinds.json")))

HAND = {("genvm", "runners/py-libs/pure-py/word_piece_tokenizer/LICENSE.txt"): "CC0-1.0",
        ("genlayer-docs", "NOTICE"): "pointer (not a licence text)"}


def mapped(repo, entry):
    if (repo, entry["path"]) in HAND:
        return HAND[(repo, entry["path"])]
    c = entry["classes"]
    if "BUSL-1.1" in c:
        return "BUSL-1.1"
    return "+".join(c) if c else "UNCLASSIFIED"


out = {"repos": {}, "inconsistencies": {}, "controls": {}, "cross_check": {}}

# per-repo map
for r in repos:
    s, a = scan[r], reuse[r]
    lic = [{"path": e["path"], "fingerprints": e["classes"], "mapped": mapped(r, e), "sha256": e["sha256"]} for e in s["licence_files"]]
    root = sorted({x["mapped"] for x in lic if "/" not in x["path"] or os.path.dirname(x["path"]) == "LICENSES"} - {"pointer (not a licence text)"})
    out["repos"][r] = {
        "commit": next(x["commit"] for x in pre["repos"] if x["repo"] == r),
        "root_licence": root,
        "licence_files": lic,
        "B_files_needing_tag": s["files_needing_tag"],
        "B_files_with_spdx_tag": s["files_with_spdx_tag"],
        "A_files_total": a["summary"]["files_total"],
        "A_files_with_licensing_info": a["summary"]["files_with_licensing_info"],
        "A_compliant": a["summary"]["compliant"],
        "A_missing_licenses": a["non_compliant"]["missing_licenses"],
    }

# I1: root licence vs in-repo manifest field
i1, missing_fields = [], []
for m in manifests:
    root = out["repos"][m["repo"]]["root_licence"]
    if not m.get("fields"):
        missing_fields.append(f'{m["repo"]}/{m["path"]}')
        continue
    for f in m["fields"]:
        if f["key"] == "license-file":
            declared = "BUSL-1.1" if "BUSL-1.1" in f.get("file_classes", []) else "+".join(f.get("file_classes", []))
        elif f["key"] == "classifier":
            declared = "MIT" if f["value"] == "License :: OSI Approved :: MIT License" else f["value"]
        else:
            declared = f["value"].strip('"')
        if declared not in root:
            i1.append({"manifest": f'{m["repo"]}/{m["path"]}', "line": f["line"], "field": f["key"], "value": f["value"], "root_licence": root})
out["inconsistencies"]["I1"] = i1
out["manifests_without_licence_field"] = missing_fields

# I2: registry vs licence file / manifest
i2, unpublished = [], []
for p in registry:
    if p["http_status"] != 200:
        unpublished.append(f'{p["registry"]}:{p["name"]}')
        continue
    published = p.get("license_expression") or p.get("license")
    if p["registry"] == "pypi" and not published:
        published = "MIT" if "License :: OSI Approved :: MIT License" in p.get("classifiers", []) else None
    m = next(x for x in manifests if x["repo"] == p["repo"] and x["path"] == p["manifest"])
    sub = os.path.dirname(p["manifest"])
    nearest = None
    for e in out["repos"][p["repo"]]["licence_files"]:
        if os.path.dirname(e["path"]) == sub:
            nearest = e["mapped"]
    if nearest is None:
        nearest = "+".join(out["repos"][p["repo"]]["root_licence"])
    repo_version = m.get("version")
    if published != nearest:
        i2.append({"package": f'{p["registry"]}:{p["name"]}', "published_licence": published, "published_version": p.get("version"),
                   "nearest_licence_file": nearest, "manifest_field": [(f["key"], f["value"], f["line"]) for f in m.get("fields", [])],
                   "manifest_version": repo_version})
out["inconsistencies"]["I2"] = i2
out["unpublished_packages"] = unpublished
out["package_versions"] = [{"package": f'{p["registry"]}:{p["name"]}', "published": p.get("version"),
                            "manifest": next((x.get("version") for x in manifests if x["repo"] == p["repo"] and x["path"] == p["manifest"]), None),
                            "published_licence": p.get("license_expression") or p.get("license")} for p in registry]

# I3, I4
out["inconsistencies"]["I3"] = [dict(repo=r, **x) for r in repos for x in scan[r]["i3_header_vs_nearest_licence"]]
out["inconsistencies"]["I4"] = [r for r in repos if not out["repos"][r]["root_licence"]]

# I5: MIT repos shipping files that import `genlayer` / carry the py-genlayer header
pystd = next(e["mapped"] for e in out["repos"]["genvm"]["licence_files"] if e["path"] == "runners/genlayer-py-std/LICENSE")
i5 = []
for r in repos:
    if out["repos"][r]["root_licence"] != ["MIT"]:
        if scan[r]["genlayer_contract_imports"]:
            out.setdefault("I5_not_counted", []).append({"repo": r, "root_licence": out["repos"][r]["root_licence"], "files": len(scan[r]["genlayer_contract_imports"])})
        continue
    hits = scan[r]["genlayer_contract_imports"]
    if not hits or pystd != "BUSL-1.1":
        continue
    kinds = {"contract_file": 0, "runtime_import": 0, "string_mention": 0}
    for h in i5_kinds[r]:
        kinds[h["kind"]] += 1
    i5.append({"repo": r, "files": len(hits), "kinds": kinds})
out["inconsistencies"]["I5"] = i5

# I6: licence files whose mapped class differs from the repo root
i6 = []
for r in repos:
    root = set(out["repos"][r]["root_licence"])
    for e in out["repos"][r]["licence_files"]:
        if os.path.dirname(e["path"]) in ("", "LICENSES"):
            continue
        if {e["mapped"]} != root and not ({e["mapped"]} <= root):
            i6.append({"repo": r, "path": e["path"], "mapped": e["mapped"], "fingerprints": e["fingerprints"]})
out["inconsistencies"]["I6"] = i6

# BUSL parameter blocks, verbatim with line numbers
busl = {}
for e in scan["genvm"]["licence_files"]:
    if "busl_fields" in e:
        busl[e["path"]] = e["busl_fields"]
out["busl_parameters"] = busl
ref = busl["LICENSE"]
out["busl_parameter_differences"] = [
    {"path": p, "field": k, "root_value": ref.get(k, {}).get("value"), "value": v.get("value"), "line": v.get("line")}
    for p, f in busl.items() if p != "LICENSE" for k, v in f.items() if ref.get(k, {}).get("value") != v.get("value")]
out["I5_refined_repos"] = [x["repo"] for x in i5 if x["kinds"]["contract_file"] + x["kinds"]["runtime_import"] > 0]

# H1
h1 = len(i1) + len(i2) + len(i5)
out["H1"] = {"I1": len(i1), "I2": len(i2), "I5_repos": len(i5), "total": h1, "supported": h1 >= 3,
             "total_without_crates_non_standard": h1 - sum(1 for x in i2 if x["published_licence"] == "non-standard")}

# controls
ctl = os.path.join(D, "controls")
codes = dict(l.split(" reuse exit=") for l in open(os.path.join(ctl, "reuse_exit_codes.txt")).read().split("\n") if l)
pw_a = json.load(open(os.path.join(ctl, "reuse_planted-wrong.json")))
pw_b = json.load(open(os.path.join(ctl, "scan_planted-wrong.json")))
cl_b = json.load(open(os.path.join(ctl, "scan_clean-reuse.json")))
nc1 = (any(x["path"] == "sub/wrong_header.py" and x["expr"] == "MIT" for x in pw_b["i3_header_vs_nearest_licence"])
       and any(x["id"] == "NotARealLicence-9" for x in pw_b["ids_without_licence_text"])
       and codes["planted-wrong"] == "1"
       and "NotARealLicence-9" in pw_a["non_compliant"]["missing_licenses"]
       and any(p.endswith("no_header.py") for p in pw_a["non_compliant"]["missing_licensing_info"]))
nc2 = (codes["clean-reuse"] == "0" and cl_b["files_with_spdx_tag"] == 2 and cl_b["files_needing_tag"] == 2
       and not cl_b["i3_header_vs_nearest_licence"] and not cl_b["ids_without_licence_text"])
out["controls"] = {"NC1": nc1, "NC2": nc2}

# cross-check A vs B
xc = {}
for r in repos:
    fa = sorted({f["path"] for f in reuse[r]["files"] if any(e["source_type"] == "file-header" for e in f["spdx_expressions"])})
    fb = sorted({t["path"] for t in scan[r]["spdx_tags"]})
    xc[r] = {"A_file_header": len(fa), "B_tagged": len(fb), "agree": fa == fb,
             "A_universe": reuse[r]["summary"]["files_total"], "B_universe": scan[r]["files_needing_tag"]}
out["cross_check"] = xc

# patch check
pc = os.path.join(D, "patch_check")
out["patch_check"] = {l.split()[0]: int(l.split()[1]) for l in open(os.path.join(pc, "exit_codes.txt")).read().split("\n") if l}

json.dump(out, open(os.path.join(D, "findings.json"), "w"), indent=1, sort_keys=True)
print(json.dumps(out["H1"]), json.dumps(out["controls"]))
print("I1", i1)
print("I2", [(x["package"], x["published_licence"], x["nearest_licence_file"]) for x in i2])
print("I3", len(out["inconsistencies"]["I3"]), "I4", out["inconsistencies"]["I4"])
print("I5", i5)
print("I6", [(x["repo"], x["path"], x["mapped"]) for x in i6])
print("busl diffs", out["busl_parameter_differences"]); print("I5 not counted", out.get("I5_not_counted"), "refined", out["I5_refined_repos"])
print("unpublished", unpublished, "no field", missing_fields)
