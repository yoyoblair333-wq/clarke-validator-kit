#!/usr/bin/env python3
"""Re-derive every count reported in RESULTS.md from the committed data, standard library only.

Shares no code with scripts/. Where a count depends on classifying a licence text, it uses its
own classifier (title line first, then a different set of distinctive phrases from the one in
scripts/scan_spdx.py) on the committed copies in data/licence-texts/, after checking each copy's
sha256 against the scan record.

Usage: python3 verify.py
"""
import difflib
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
results, n_ok = [], 0


def check(name, ok, **detail):
    global n_ok
    n_ok += bool(ok)
    results.append({"check": name, "ok": bool(ok), **detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: " + ", ".join(f"{k}={v}" for k, v in detail.items()))


def J(*p):
    return json.load(open(os.path.join(D, *p), encoding="utf-8"))


pre = json.load(open(os.path.join(HERE, "prereg.json")))
repos = [r["repo"] for r in pre["repos"]]
scan = {r: J("scan", r + ".json") for r in repos}
reuse = {r: J("reuse", r + ".json") for r in repos}
F = J("findings.json")

# 1. pre-registration unchanged, apart from the one documented change to scripts/registry.py
DEV_OLD = 'with gzip.open(os.path.join(out_dir, "raw", fn), "wb", mtime=0) as fh:'
DEV_NEW = 'with gzip.GzipFile(os.path.join(out_dir, "raw", fn), "wb", mtime=0) as fh:'
changed, deviation_ok = [], False
for line in open(os.path.join(HERE, "PREREGISTRATION.sha256")):
    digest, path = line.split()
    data = open(os.path.join(HERE, path), "rb").read()
    if hashlib.sha256(data).hexdigest() == digest:
        continue
    if path == "scripts/registry.py":
        text = data.decode()
        restored = text.replace(DEV_NEW, DEV_OLD).encode()
        deviation_ok = text.count(DEV_NEW) == 1 and hashlib.sha256(restored).hexdigest() == digest
        if deviation_ok:
            continue
    changed.append(path)
check("01 pre-registration files unchanged (registry.py: one documented line)", not changed and deviation_ok, changed=changed)

# 2-3. negative controls
codes = dict(l.split(" reuse exit=") for l in open(os.path.join(D, "controls", "reuse_exit_codes.txt")).read().split("\n") if l)
pwa, pwb = J("controls", "reuse_planted-wrong.json"), J("controls", "scan_planted-wrong.json")
cla, clb = J("controls", "reuse_clean-reuse.json"), J("controls", "scan_clean-reuse.json")
nc1 = (codes["planted-wrong"] == "1" and "NotARealLicence-9" in pwa["non_compliant"]["missing_licenses"]
       and any(p.endswith("no_header.py") for p in pwa["non_compliant"]["missing_licensing_info"])
       and [x["path"] for x in pwb["i3_header_vs_nearest_licence"] if x["expr"] == "MIT"] == ["sub/wrong_header.py"]
       and [x["id"] for x in pwb["ids_without_licence_text"]] == ["NotARealLicence-9"])
check("02 NC1 planted wrong header flagged by both methods", nc1)
nc2 = (codes["clean-reuse"] == "0" and cla["summary"]["compliant"] and clb["files_with_spdx_tag"] == 2
       and clb["files_needing_tag"] == 2 and not clb["i3_header_vs_nearest_licence"] and not clb["ids_without_licence_text"])
check("03 NC2 clean REUSE tree passes both methods", nc2)

# 4. scope
check("04 12 pinned repos scanned by both methods", len(repos) == 12 and all(scan[r]["label"] == r for r in repos)
      and all(reuse[r]["reuse_tool_version"] == "6.3.0" for r in repos), repos=len(repos))

# 5. licence texts: hashes, own classifier
def classify2(text):
    first = text.strip().split("\n")[0].strip()
    if first.startswith("Business Source License 1.1"):
        return "BUSL-1.1"
    if "CC0 1.0 Universal" in text:
        return "CC0-1.0"
    if "Creative Commons Attribution 4.0 International Public License" in text:
        return "CC-BY-4.0"
    if "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in text:
        return "Apache-2.0"
    if "endorse or promote products derived" in text:
        return "BSD-3-Clause"
    if re.search(r'PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND', text) and "sublicense" in text:
        return "MIT"
    if len(text) < 200:
        return "pointer"
    return "UNCLASSIFIED"


lic_rows, bad_hash = [], []
for r in repos:
    for e in scan[r]["licence_files"]:
        p = os.path.join(D, "licence-texts", r + "__" + e["path"].replace("/", "__"))
        raw = open(p, "rb").read()
        if hashlib.sha256(raw).hexdigest() != e["sha256"]:
            bad_hash.append(p)
        lic_rows.append((r, e["path"], classify2(raw.decode("utf-8", "replace"))))
check("05 20 licence files, committed copies match scanned sha256", len(lic_rows) == 20 and not bad_hash, files=len(lic_rows), bad=bad_hash)

counts = {}
for _, _, c in lic_rows:
    counts[c] = counts.get(c, 0) + 1
expect = {"MIT": 10, "BUSL-1.1": 4, "BSD-3-Clause": 2, "Apache-2.0": 1, "CC0-1.0": 1, "CC-BY-4.0": 1}
# 10 MIT = 8 root LICENSE files + cli templates/default/LICENSE + docs LICENSES/MIT.txt; plus docs NOTICE (pointer)
expect_all = dict(expect, pointer=1)
check("06 licence-file classes (second classifier)", counts == expect_all, counts=counts)

mapped2 = {(r, p): c for r, p, c in lic_rows}
mapped1 = {(r, e["path"]): e["mapped"] for r in repos for e in F["repos"][r]["licence_files"]}
norm = {"pointer (not a licence text)": "pointer"}
agree = sum(1 for k in mapped1 if norm.get(mapped1[k], mapped1[k]) == mapped2[k])
check("07 second classifier agrees with the mapped class of every licence file", agree == len(mapped1) == 20, agree=f"{agree}/{len(mapped1)}")

# 8. root licence map
root2 = {}
for r in repos:
    root2[r] = sorted({c for (rr, p, c) in lic_rows if rr == r and ("/" not in p or p.startswith("LICENSES/")) and c != "pointer"})
mit_only = [r for r in repos if root2[r] == ["MIT"]]
check("08 root licence map: 8 MIT-only, docs CC-BY-4.0+MIT, genvm BUSL-1.1, 2 with none",
      len(mit_only) == 8 and root2["genlayer-docs"] == ["CC-BY-4.0", "MIT"] and root2["genvm"] == ["BUSL-1.1"]
      and sorted(r for r in repos if not root2[r]) == ["genlayer-consensus-governance", "research"]
      and all(root2[r] == F["repos"][r]["root_licence"] for r in repos), mit_only=len(mit_only))

# 9. BUSL fingerprint over-match explained (method B multi-class)
busl_multi = [e["path"] for e in scan["genvm"]["licence_files"] if set(e["classes"]) == {"BUSL-1.1", "MIT", "Apache-2.0"}]
t = open(os.path.join(D, "licence-texts", "genvm__LICENSE"), encoding="utf-8").read().split("\n")
check("09 4 BUSL files also match MIT/Apache fingerprints, from LICENSE:9 and :16",
      len(busl_multi) == 4 and t[8].startswith("Permission is hereby granted, free of charge") and t[15] == "Change License: Apache License, Version 2.0",
      files=len(busl_multi))

# 10. SPDX tag coverage, method B vs method A
tot_need = sum(scan[r]["files_needing_tag"] for r in repos)
tot_tag_b = sum(len({t["path"] for t in scan[r]["spdx_tags"]}) for r in repos)
hdr_a = {r: sorted({f["path"] for f in reuse[r]["files"] if any(x["source_type"] == "file-header" for x in f["spdx_expressions"])}) for r in repos}
tot_tag_a = sum(len(v) for v in hdr_a.values())
agree_r = sum(1 for r in repos if hdr_a[r] == sorted({t["path"] for t in scan[r]["spdx_tags"]}))
check("10 SPDX-tagged files: 2 of 5,328 (both in genvm onnx), methods agree in 12/12 repos",
      tot_tag_b == tot_tag_a == 2 and tot_need == 5328 and agree_r == 12
      and sorted(p for v in hdr_a.values() for p in v) == ["runners/genlayer-py-std/src-emb/onnx/mapping.py", "runners/genlayer-py-std/src-emb/onnx/serialization.py"],
      tagged=tot_tag_b, files=tot_need, repos_agree=f"{agree_r}/12")

# 11. reuse lint: 0/12 compliant
comp = sum(1 for r in repos if reuse[r]["summary"]["compliant"])
check("11 reuse lint compliant repos", comp == 0, compliant=f"{comp}/12")

# 12. file universes: every difference is an empty file (B only) or docs NOTICE (A only)
ud = J("universe_diff.json")
ok = all(set(v["only_in_B"]) <= {"empty file (REUSE skips zero-byte files)"} for v in ud.values()) \
    and [p for v in ud.values() for p in v["only_in_A"]] == ["NOTICE"]
n_empty = sum(len(x) for v in ud.values() for x in v["only_in_B"].values())
tot_a = sum(reuse[r]["summary"]["files_total"] for r in repos)
check("12 method A/B file-count differences fully explained", ok and n_empty == 64 and tot_a == 5265 == tot_need - n_empty + 1,
      empty_files=n_empty, reuse_files=tot_a)

# 13. I1 from manifests
man = J("manifests.json")
i1 = []
for m in man:
    root = root2[m["repo"]]
    for f in m.get("fields", []):
        v = f["value"].strip('"')
        if f["key"] == "license-file":
            v = "BUSL-1.1" if "BUSL-1.1" in f.get("file_classes", []) else v
        if f["key"] == "classifier":
            v = "MIT" if v.endswith(":: MIT License") else v
        if v not in root:
            i1.append((m["repo"], m["path"], f["line"], v))
check("13 I1 manifest field vs root licence", i1 == [("genlayer-project-boilerplate", "frontend/package.json", 14, "ISC")], I1=len(i1))
nofield = [m["path"] for m in man if not m.get("fields")]
check("14 manifests without any licence field", len(nofield) == 8 and len(man) == 18, without=f"{len(nofield)}/{len(man)}")

# 15. registry
reg = J("registry", "registry.json")
pub = [p for p in reg if p["http_status"] == 200]
unpub = sorted(f'{p["registry"]}:{p["name"]}' for p in reg if p["http_status"] == 404)
mit_pub = sorted(p["name"] for p in pub if (p.get("license_expression") or p.get("license")) == "MIT")
nonstd = sorted(p["name"] for p in pub if p.get("license") == "non-standard")
check("15 registry: 7 published (5 MIT, 2 crates non-standard), 3 not published",
      len(pub) == 7 and mit_pub == ["genlayer", "genlayer-js", "genlayer-py", "genlayer-test", "genvm-linter"]
      and nonstd == ["genlayer_calldata", "genlayer_sdk"]
      and unpub == ["crates:genlayer_calldata_derive", "crates:genvm-common", "pypi:genvm-sdk-python"],
      i2=len(nonstd))
# raw gz bodies reproduce the summary
import gzip
raw_ok = 0
for p in pub:
    body = json.loads(gzip.open(os.path.join(D, "registry", p["raw"])).read())
    if p["registry"] == "npm":
        raw_ok += body["license"] == p["license"]
    elif p["registry"] == "pypi":
        raw_ok += body["info"]["license_expression"] == p["license_expression"]
    else:
        mv = body["crate"]["max_version"]
        raw_ok += next(v for v in body["versions"] if v["num"] == mv)["license"] == p["license"]
check("16 registry summary re-read from raw responses", raw_ok == 7, matched=f"{raw_ok}/7")

# 17. I3, I4
i3 = sum(len(scan[r]["i3_header_vs_nearest_licence"]) for r in repos)
check("17 I3 tag vs nearest licence file", i3 == 0, I3=i3)
check("18 I4 repos without a root licence", sorted(r for r in repos if not root2[r]) == ["genlayer-consensus-governance", "research"], I4=2)

# 19. I5 re-classified from the stored hit lines
k = J("i5_kinds.json")
def kind(h):
    if h["depends_text"] is not None and h["depends_line"] <= 10 and h["depends_text"].startswith("#"):
        return "contract_file"
    return "runtime_import" if h["import_text"] is not None else "string_mention"
mis = [(r, h["path"]) for r, hs in k.items() for h in hs if kind(h) != h["kind"]]
i5 = {r: len(k[r]) for r in repos if root2[r] == ["MIT"] and k.get(r)}
contract_files = sum(1 for r in i5 for h in k[r] if kind(h) == "contract_file")
check("19 I5 MIT repos shipping `genlayer` importers (py-std LICENSE is BUSL-1.1)",
      sorted(i5) == sorted(["genlayer-cli", "genlayer-py", "genlayer-testing-suite", "genvm-linter", "genlayer-project-boilerplate"])
      and sum(i5.values()) == 57 and contract_files == 39 and not mis and mapped2[("genvm", "runners/genlayer-py-std/LICENSE")] == "BUSL-1.1",
      repos=len(i5), files=sum(i5.values()), contract_files=contract_files)

# 20. I6
i6 = sorted(p for (r, p, c) in lic_rows if r == "genvm" and "/" in p and c != "BUSL-1.1")
check("20 I6 third-party licence files inside genvm", len(i6) == 4 and all(
    c not in root2[r] for (r, p, c) in lic_rows if p in i6), files=i6)

# 21. H1
h1 = len(i1) + len(nonstd) + len(i5)
check("21 H1 >= 3 inconsistencies of types I1, I2, I5", h1 == 8 and h1 - len(nonstd) == 6
      and F["H1"]["total"] == h1, total=h1, without_non_standard=h1 - len(nonstd))

# 22. BUSL parameters of the two GenVM licence files
def params(fn):
    out = {}
    for i, line in enumerate(open(os.path.join(D, "licence-texts", fn), encoding="utf-8").read().split("\n"), 1):
        for key in ("Licensor", "Licensed Work", "Change Date", "Change License", "Additional Use Grant"):
            if line.startswith(key + ":"):
                out[key] = (i, line.split(":", 1)[1].strip())
    return out
a, b = params("genvm__LICENSE"), params("genvm__runners__genlayer-py-std__LICENSE")
diff = sorted(k2 for k2 in a if a[k2] != b.get(k2))
same_crates = all(open(os.path.join(D, "licence-texts", "genvm__" + p), "rb").read() == open(os.path.join(D, "licence-texts", "genvm__LICENSE"), "rb").read()
                  for p in ("executor__crates__sdk-rs__LICENSE.txt", "executor__crates__calldata__LICENSE.txt"))
check("22 py-std LICENSE differs from root in Licensor, Licensed Work, Change Date; crate LICENSE.txt files identical to root",
      diff == ["Change Date", "Licensed Work", "Licensor"] and "Additional Use Grant" not in a and "Additional Use Grant" not in b
      and same_crates and a["Change Date"][0] == 15 and b["Change Date"][1].startswith("The earlier of: 2028-11-25"), differing=diff)

# 23. comparison with the SPDX BUSL-1.1 reference
def paras(x):
    x = x.replace("“", '"').replace("”", '"').replace("’", "'").replace("©", "(c)")
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", x) if p.strip()]
ref = paras(open(os.path.join(D, "reference", "BUSL-1.1.spdx.txt"), encoding="utf-8").read())
cand = " ".join(paras(open(os.path.join(D, "licence-texts", "genvm__LICENSE"), encoding="utf-8").read()))
missing = [p[:40] for p in ref if p.startswith(("The Licensor hereby grants", "Effective on the Change Date", "4. Not to modify")) and p not in cand]
bc = J("busl_compare.json")
check("23 SPDX BUSL-1.1 grant, Change-Date-effect and no-modification paragraphs absent from GenVM LICENSE",
      len(missing) == 3 and bc["reference_paragraphs"] == len(ref) == 18
      and all(not c["has_additional_use_grant_parameter"] for c in bc["candidates"]), absent=len(missing))

# 24. inline notices and the NOTICE reference
inl = J("inline_notices.json")
g = inl["genvm"]
by = {}
for h in g["inline_notice_files"]:
    key = h["path"].split("/")[1] if h["path"].startswith("runners/") else h["path"]
    by[key] = by.get(key, 0) + 1
check("24 genvm inline notices: 116 files (114 softfloat, cloudpickle, keccak.py); keccak.py cites a NOTICE file, none in repo",
      len(g["inline_notice_files"]) == 116 and by.get("softfloat") == 114 and by.get("py-libs") == 1 and by.get("genlayer-py-std") == 1
      and [x["path"] for x in g["notice_file_references"]] == ["runners/genlayer-py-std/src/genlayer/types/keccak.py"] and g["notice_files"] == [],
      files=len(g["inline_notice_files"]))

# 25. drafted patches make the eight MIT repos REUSE-compliant
pc = dict(l.split() for l in open(os.path.join(D, "patch_check", "exit_codes.txt")).read().split("\n") if l)
comp_p = sum(1 for r, c in pc.items() if c == "0" and J("patch_check", r + ".json")["summary"]["compliant"])
pf = sorted(f for f in os.listdir(os.path.join(HERE, "pr")) if f.endswith(".patch"))
check("25 drafted REUSE patches: patched copies lint compliant", comp_p == 8 and len(pf) == 8, compliant=f"{comp_p}/8")

# 26. questions for Labs
qs = J("questions.json")
texts = {}
for fn in os.listdir(os.path.join(D, "licence-texts")):
    texts[fn] = open(os.path.join(D, "licence-texts", fn), encoding="utf-8").read().split("\n")
cited_ok, cited_n = 0, 0
for q in qs:
    for s in q["sources"]:
        fn = s["repo"] + "__" + s["path"].replace("/", "__")
        for n, line in s["text"].items():
            if fn in texts:
                cited_n += 1
                cited_ok += texts[fn][int(n) - 1] == line
check("26 12 questions, each with sources; quotes from licence files match committed copies",
      len(qs) == 12 and all(q["sources"] and all(s["lines"] for s in q["sources"]) for q in qs) and cited_ok == cited_n > 0,
      questions=len(qs), licence_quotes=f"{cited_ok}/{cited_n}")

# 27. findings.json agrees with what was re-derived here
fi = F["inconsistencies"]
check("27 findings.json agrees", len(fi["I1"]) == 1 and len(fi["I2"]) == 2 and len(fi["I3"]) == 0 and len(fi["I4"]) == 2
      and len(fi["I5"]) == 5 and len(fi["I6"]) == 4 and F["controls"] == {"NC1": True, "NC2": True})

n = len(results)
print(f"\n{n_ok}/{n} checks pass")
json.dump({"passed": n_ok, "total": n, "checks": results}, open(os.path.join(HERE, "verify_results.json"), "w"), indent=1)
sys.exit(0 if n_ok == n else 1)
