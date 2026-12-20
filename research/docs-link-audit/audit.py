#!/usr/bin/env python3 -I
"""audit.py DOCS_ROOT : internal link and anchor audit of genlayer-docs pages (offline, read-only). Writes results.json."""
import sys, os, re, json
root=sys.argv[1]; pages=os.path.join(root,"pages"); pub=os.path.join(root,"public")
def slug(h):
    h=re.sub(r"`|\*","",h.strip()); h=re.sub(r"<[^>]+>","",h); h=re.sub(r"\[([^\]]*)\]\([^)]*\)",r"\1",h)
    h=h.lower(); h=re.sub(r"[^\w\- ]","",h,flags=re.U); return re.sub(r" ","-",h)
def strip_fences(t):
    out=[];inb=False;fence=""
    for line in t.split("\n"):
        m=re.match(r"^ {0,3}(`{3,}|~{3,})",line)
        if m:
            if not inb: inb=True; fence=m.group(1)[0]*len(m.group(1)); continue
            if line.strip().startswith(fence) and set(line.strip())<=set(fence[0]): inb=False; continue
        if not inb: out.append(line)
    return "\n".join(out)
files=[]
for dp,dn,fn in os.walk(pages):
    for f in fn:
        if f.endswith((".mdx",".md")): files.append(os.path.join(dp,f))
files.sort()
def route(p):
    r=os.path.relpath(p,pages); r=re.sub(r"\.mdx?$","",r)
    if r.endswith("index"): r=r[:-5].rstrip("/")
    return "/"+r if r else "/"
routes={}
coll={}
for p in files: coll.setdefault(route(p),[]).append(p)
for r,ps in coll.items(): routes[r]=ps[0]
collisions={r:[os.path.relpath(x,root) for x in ps] for r,ps in coll.items() if len(ps)>1}
heads={}
for p in files:
    t=strip_fences(open(p,errors="replace").read())
    seen={}; s=set()
    for m in re.finditer(r"^#{1,6}\s+(.+?)\s*#*$",t,re.M):
        b=slug(m.group(1)); n=seen.get(b,0); seen[b]=n+1; s.add(b if n==0 else f"{b}-{n}")
    for m in re.finditer(r'id="([^"]+)"',t): s.add(m.group(1))
    heads[p]=s
# redirects: old/new pairs in next.config.js (":page*" is a wildcard)
RED=[]
cfg=os.path.join(root,"next.config.js")
if os.path.exists(cfg):
    t=open(cfg,errors="replace").read()
    for m in re.finditer(r"old:\s*[\"']([^\"']+)[\"']\s*,\s*new:\s*[\"']([^\"']+)[\"']",t): RED.append((m.group(1),m.group(2)))
def redirect(r):
    for o,n in RED:
        if o.endswith("/:page*"):
            b=o[:-7]
            if r==b or r.startswith(b+"/"): return n.replace("/:page*","")+(r[len(b):] if "/:page*" in n else "")
        elif r==o: return n
    return None
def resolve(r):
    for _ in range(6):
        if r in routes: return routes[r]
        if os.path.exists(os.path.join(pub,r.lstrip("/"))): return "PUBLIC"
        n=redirect(r)
        if n is None: return None
        r=n
    return None
red=set(o for o,_ in RED)
bad=[];tot=0;anch=0
LINK=re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|href=\"([^\"]+)\"")
for p in files:
    t0=strip_fences(open(p,errors="replace").read())
    for m in LINK.finditer(t0):
        u=m.group(1) or m.group(2)
        if re.match(r"^(https?:|mailto:|tel:|data:|#?$)",u) and not u.startswith("#"): continue
        tot+=1
        path,_,frag=u.partition("#"); path=path.split("?")[0]
        if path=="" : tgt=p
        else:
            if path.startswith("/"): r=path.rstrip("/") or "/"
            else: r=os.path.normpath(os.path.join(route(p) if os.path.basename(p).startswith("index") else os.path.dirname(route(p)),path)).replace(os.sep,"/")
            tgt=resolve(r)
            if tgt is None:
                bad.append({"file":os.path.relpath(p,root),"link":u,"kind":"missing-page"}); continue
            if tgt=="PUBLIC": continue
        if frag:
            anch+=1
            allh=set().union(*[heads[x] for x in coll.get(route(tgt),[tgt])]) if tgt in heads else set()
            if frag not in allh and frag.lower() not in allh:
                bad.append({"file":os.path.relpath(p,root),"link":u,"kind":"missing-anchor"})
res={"pages":len(files),"internal_links":tot,"anchor_links":anch,"broken":len(bad),
     "missing_page":sum(b["kind"]=="missing-page" for b in bad),"missing_anchor":sum(b["kind"]=="missing-anchor" for b in bad),"redirect_rules":len(RED),"route_collisions":collisions,"items":bad}
json.dump(res,open("results.json","w"),indent=1)
print({k:v for k,v in res.items() if k!="items"})
for b in bad[:40]: print(b["kind"],b["file"],b["link"])
