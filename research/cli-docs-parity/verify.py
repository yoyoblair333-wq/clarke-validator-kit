#!/usr/bin/env python3 -I
"""verify.py: independent re-check of results-0.40.5.json plus a planted-tree control."""
import json, os, re, subprocess, sys, tempfile
HERE=os.path.dirname(os.path.abspath(__file__)); DOCS=sys.argv[1]
ok=0
def check(c,m):
    global ok
    print(("PASS " if c else "FAIL ")+m); ok+=bool(c)
    if not c: sys.exit(1)
tree=json.load(open(os.path.join(HERE,"cli-help.json"))); res=json.load(open(os.path.join(HERE,"results-0.40.5.json")))
old=json.load(open(os.path.join(HERE,"cli-help-0.40.3.json")))
check(len(tree)==res["cli_nodes"]==97,"97 command nodes in the 0.40.5 crawl")
check(len(res["undocumented_commands"])==30,"30 undocumented commands")
check(len(res["undocumented_flags"])==41,"41 undocumented flags")
check(res["stale_flags"]==["--branch","--status"],"2 flags in the docs that the CLI does not list")
check(set(old)==set(tree),"0.40.3 and 0.40.5 expose the same command tree")
# independent text check: stale flags really appear in docs and really are absent from every help node
txt=""
for dp,dn,fn in os.walk(os.path.join(DOCS,"pages")):
    for f in fn:
        if f.endswith(".mdx"): txt+=open(os.path.join(dp,f),errors="replace").read()
allopts={o for v in tree.values() for o in v["options"]}
for fl in res["stale_flags"]:
    check(fl in txt and fl not in allopts,f"{fl} is in the docs and in no CLI help node")
check("--wait-until" in tree["receipt"]["options"] and "--status" not in tree["receipt"]["options"],"receipt --help lists --wait-until, not --status")
check("--wait-until" not in txt,"--wait-until appears nowhere in the docs")
# planted control
d=tempfile.mkdtemp(); os.makedirs(d+"/pages/api-references/genlayer-cli")
open(d+"/pages/api-references/genlayer-cli.mdx","w").write("genlayer foo --bar\nfoo\n--ghost\n")
tj=d+"/t.json"; json.dump({"genlayer":{"options":["--help"]},"foo":{"options":["--help","--bar"]},"baz":{"options":["--help","--qux"]}},open(tj,"w"))
out=d+"/o.json"; subprocess.run([sys.executable,"-I",os.path.join(HERE,"compare.py"),tj,d,out],check=True,capture_output=True)
r=json.load(open(out))
check(r["undocumented_commands"]==["baz"] and r["undocumented_flags"]==["--qux"] and r["stale_flags"]==["--ghost"],"planted tree: finds exactly baz, --qux and --ghost")
print(ok,"checks passed")
