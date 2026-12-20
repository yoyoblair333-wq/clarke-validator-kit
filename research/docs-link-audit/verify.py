#!/usr/bin/env python3 -I
"""verify.py DOCS_ROOT : checks the figures in README.md and four planted-case controls."""
import sys, os, json, subprocess, tempfile
root=sys.argv[1]; here=os.path.dirname(os.path.abspath(__file__)); ok=[]
def chk(n,c): ok.append(bool(c)); print(("PASS " if c else "FAIL ")+n)
def run(r):
    subprocess.run([sys.executable,"-I",os.path.join(here,"audit.py"),r],cwd=here,capture_output=True,check=True)
    return json.load(open(os.path.join(here,"results.json")))
head=subprocess.run(["git","-C",root,"rev-parse","--short","HEAD"],capture_output=True,text=True).stdout.strip()
chk("pin 264e880",head=="264e880")
r=run(root)
chk("241 pages",r["pages"]==241); chk("432 internal links",r["internal_links"]==432); chk("72 anchor links",r["anchor_links"]==72)
chk("25 broken = 17 pages + 8 anchors",(r["broken"],r["missing_page"],r["missing_anchor"])==(25,17,8))
chk("59 redirect rules",r["redirect_rules"]==59)
chk("one route collision genlayer-cli",list(r["route_collisions"])==["/api-references/genlayer-cli"])
# controls on a planted tree
t=tempfile.mkdtemp(); os.makedirs(os.path.join(t,"pages","a")); os.makedirs(os.path.join(t,"public"))
open(os.path.join(t,"next.config.js"),"w").write('const x=[{old:"/old",new:"/a/b"}];')
open(os.path.join(t,"pages","a","b.mdx"),"w").write("# Title\n\n## Sub Part\n\n```\n[x](/nope)\n```\n")
open(os.path.join(t,"pages","index.mdx"),"w").write("[ok](/a/b#sub-part) [redir](/old#sub-part) [badpage](/a/c) [badanchor](/a/b#nope) [ext](https://x.org/y)\n")
p=run(t)
chk("C1 planted tree: exactly 2 broken",p["broken"]==2)
chk("C2 redirect and good anchor accepted, link in code fence ignored",{(b['kind']) for b in p['items']}=={"missing-page","missing-anchor"} and p["internal_links"]==4)
print(f"{sum(ok)}/{len(ok)} checks pass"); sys.exit(0 if all(ok) else 1)
