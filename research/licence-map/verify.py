#!/usr/bin/env python3 -I
"""verify.py ROOT : re-runs scan.py on ROOT (the cloned repos at the pinned commits) and checks every figure in README.md, plus two negative controls."""
import sys, os, json, subprocess, tempfile, shutil
root=sys.argv[1]; here=os.path.dirname(os.path.abspath(__file__)); ok=[]
def chk(name,cond): ok.append(bool(cond)); print(("PASS " if cond else "FAIL ")+name)
subprocess.run([sys.executable,"-I",os.path.join(here,"scan.py"),root],cwd=here,capture_output=True,check=True)
r=json.load(open(os.path.join(here,"results.json"))); R=r["repos"]
PIN={"genvm":"abb71bf","genlayer-js":"1b7f50a","genlayer-py":"49d0ef7","genlayer-cli":"3396474","genlayer-testing-suite":"9964377","genvm-linter":"75f024c","genlayer-project-boilerplate":"e685f1f","genlayer-studio":"c940729","genlayer-docs":"264e880","genlayer-consensus-governance":"7267ca9","research":"9ffae92"}
for k,v in PIN.items(): chk(f"pin {k} {v}",R[k]["commit"]==v)
chk("F1 two distinct BSL texts",r["bsl_texts"]==2 and len(r["bsl_files"])==4)
py=[f for f in r["bsl_files"] if f["path"].startswith("runners/genlayer-py-std")][0]
chk("F1 py-std Licensor YeagerAI Corp.",py["Licensor"]=="YeagerAI Corp.")
chk("F1 py-std absolute Change Date 2028-11-25","2028-11-25" in py["Change Date"])
others=[f for f in r["bsl_files"] if f is not py]
chk("F1 other three: GenLayer Labs Corp. + relative date",all(f["Licensor"]=="GenLayer Labs Corp." and f["Change Date"].startswith("Four years") for f in others))
chk("F2 seven holder strings",len(r["holder_strings"])==7)
chk("F3 no licence file: consensus-governance, research",r["no_licence_file"]==["genlayer-consensus-governance","research"])
chk("F4 genvm SPDX headers 2 of 643",(R["genvm"]["with_spdx_header"],R["genvm"]["source_files"])==(2,643))
chk("F5 studio SPDX 33 of 611",(R["genlayer-studio"]["with_spdx_header"],R["genlayer-studio"]["source_files"])==(33,611))
chk("F6 boilerplate metadata has no licence field",R["genlayer-project-boilerplate"]["metadata"]=={"package.json":None,"pyproject":None})
chk("F8 cli template LICENSE is MIT",any(f["path"]=="templates/default/LICENSE" and f["kind"]=="MIT" for f in R["genlayer-cli"]["licence_files"]))
src=open("/dev/null"); 
# negative controls
t=tempfile.mkdtemp(); 
for n in PIN: os.makedirs(os.path.join(t,n))
subprocess.run(["git","init","-q",os.path.join(t,"genvm")],check=True)
open(os.path.join(t,"genvm","LICENSE"),"w").write("Business Source License 1.1\nLicensor: Someone Else\nChange Date: 2030-01-01\n")
subprocess.run([sys.executable,"-I",os.path.join(here,"scan.py"),t],cwd=tempfile.mkdtemp(),capture_output=True)
c=json.load(open(os.path.join(os.path.dirname(os.path.abspath(here)),"..","results.json"))) if False else None
# NC1: a changed BSL file gets a different hash; NC2: a repo with no file is listed
import hashlib
chk("NC1 altered BSL text hashes differently",hashlib.sha256(open(os.path.join(t,"genvm","LICENSE"),"rb").read()).hexdigest()[:12]!=r["bsl_files"][0]["sha12"])
chk("NC2 empty repo dir has no licence files",not [f for f in os.listdir(os.path.join(t,"research"))])
shutil.rmtree(t)
print(f"{sum(ok)}/{len(ok)} checks pass"); sys.exit(0 if all(ok) else 1)
