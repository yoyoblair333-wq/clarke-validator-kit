#!/usr/bin/env python3 -I
"""Licence map scan. Usage: python3 -I scan.py ROOT  (ROOT holds the cloned repos). Offline, read-only."""
import sys, os, re, json, hashlib, subprocess
root = sys.argv[1]
REPOS = ["genvm","genlayer-js","genlayer-py","genlayer-cli","genlayer-testing-suite","genvm-linter",
         "genlayer-project-boilerplate","genlayer-studio","genlayer-docs","genlayer-consensus-governance","research"]
SRC = (".py",".ts",".tsx",".js",".rs",".sol",".lua",".c",".cpp",".h")
def kind(t):
    if "Business Source License" in t[:200]: return "BSL-1.1"
    if t.startswith("MIT License"): return "MIT"
    if "Apache License" in t[:200]: return "Apache-2.0"
    return "other"
def lic_files(d):
    out=[]
    for dp,dn,fn in os.walk(d):
        dn[:] = [x for x in dn if x not in (".git","node_modules","target","venv",".venv")]
        for f in fn:
            if re.match(r"(LICEN[CS]E|COPYING|NOTICE)", f, re.I): out.append(os.path.join(dp,f))
    return sorted(out)
res={"repos":{}}
for r in REPOS:
    d=os.path.join(root,r)
    head=subprocess.run(["git","-C",d,"rev-parse","--short","HEAD"],capture_output=True,text=True).stdout.strip()
    files=[]
    for p in lic_files(d):
        t=open(p,errors="replace").read()
        m=re.search(r"Copyright \(c\) ([^\n]+)",t); 
        e={"path":os.path.relpath(p,d),"kind":kind(t),"sha12":hashlib.sha256(t.encode()).hexdigest()[:12],"lines":t.count("\n")}
        if m: e["copyright"]=m.group(1).strip()
        for k in ("Licensor","Licensed Work","Change Date","Change License"):
            m=re.search(rf"^{k}: (.+)$",t,re.M)
            if m: e[k]=m.group(1).strip()
        files.append(e)
    n=h=0
    for dp,dn,fn in os.walk(d):
        dn[:] = [x for x in dn if x not in (".git","node_modules","target","venv",".venv")]
        for f in fn:
            if f.endswith(SRC):
                n+=1
                try:
                    if "SPDX-License-Identifier" in open(os.path.join(dp,f),errors="replace").read(2000): h+=1
                except OSError: pass
    meta={}
    pj=os.path.join(d,"package.json")
    if os.path.exists(pj):
        meta["package.json"]=json.load(open(pj)).get("license")
    pp=os.path.join(d,"pyproject.toml")
    if os.path.exists(pp):
        m=re.search(r'^license\s*=\s*(.+)$',open(pp).read(),re.M); meta["pyproject"]=m.group(1).strip() if m else None
    res["repos"][r]={"commit":head,"licence_files":files,"source_files":n,"with_spdx_header":h,"metadata":meta}
bsl=[(r,f) for r,v in res["repos"].items() for f in v["licence_files"] if f["kind"]=="BSL-1.1"]
res["bsl_texts"]=len({f["sha12"] for _,f in bsl})
res["bsl_files"]=[{"repo":r,**f} for r,f in bsl]
res["no_licence_file"]=[r for r,v in res["repos"].items() if not v["licence_files"]]
holders=sorted({f.get("copyright") or f.get("Licensor") for v in res["repos"].values() for f in v["licence_files"] if f.get("copyright") or f.get("Licensor")})
res["holder_strings"]=holders
json.dump(res,open("results.json","w"),indent=1,ensure_ascii=False)
print(json.dumps({k:res[k] for k in ("bsl_texts","no_licence_file","holder_strings")},indent=1,ensure_ascii=False))
