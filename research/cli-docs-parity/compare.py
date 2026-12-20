#!/usr/bin/env python3 -I
"""compare.py CLI_HELP.json DOCS_ROOT OUT.json : what the CLI's own --help lists vs what the CLI docs pages say. Offline."""
import sys, re, json, os
tree=json.load(open(sys.argv[1])); root=sys.argv[2]; out=sys.argv[3]
PAGES=["pages/api-references/genlayer-cli.mdx","pages/developers/intelligent-contracts/tools/genlayer-cli.mdx","pages/developers/staking-guide.mdx"]
for dp,dn,fn in os.walk(os.path.join(root,"pages/api-references/genlayer-cli")):
    for f in sorted(fn):
        if f.endswith((".mdx",".md")): PAGES.append(os.path.relpath(os.path.join(dp,f),root))
PAGES=sorted(p for p in set(PAGES) if os.path.exists(os.path.join(root,p)))
alltext="\n".join(open(os.path.join(root,p),errors="replace").read() for p in PAGES)
nodes=[k for k in tree if k!="genlayer"]
cli_flags={o for v in tree.values() for o in v["options"]}-{"--help","--version"}
def documented(path):
    w=path.split()
    if re.search(r"genlayer\s+"+r"\s+".join(map(re.escape,w))+r"\b",alltext): return True
    return bool(re.search(r"^\s{2,}"+re.escape(w[-1])+r"(\s|$)",alltext,re.M))
undoc_cmds=[n for n in nodes if not documented(n)]
undoc_flags=sorted(f for f in cli_flags if f not in alltext)
doc_flags=set(re.findall(r"(?<![\w-])(--[a-z][\w-]*)",alltext))
stale=sorted(doc_flags-cli_flags-{"--help","--version"})
res={"doc_pages":len(PAGES),"cli_nodes":len(tree),"cli_flags":len(cli_flags),"undocumented_commands":undoc_cmds,"undocumented_flags":undoc_flags,"doc_flags":len(doc_flags),"stale_flags":stale}
json.dump(res,open(out,"w"),indent=1)
for k,v in res.items(): print(k, v if not isinstance(v,list) else (len(v), v[:6]))
