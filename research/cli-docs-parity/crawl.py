#!/usr/bin/env python3 -I
"""crawl.py CLI_BIN OUT.json : walks `genlayer ... --help` recursively and records every command and option. Offline."""
import sys, subprocess, re, json, os
bin_, out = sys.argv[1], sys.argv[2]
env = dict(os.environ, HOME="/tmp/clihome-crawl", NO_COLOR="1", COLUMNS="200")
def helptext(path):
    r = subprocess.run([bin_, *path, "--help"], capture_output=True, text=True, env=env, timeout=60)
    return r.stdout
def parse(t):
    sec=None; cmds=[]; opts=[]
    for line in t.split("\n"):
        if re.match(r"^(Commands|Options|Advanced and recovery|[A-Z][A-Za-z ]+):\s*$", line): sec=line.strip().rstrip(":"); continue
        if sec=="Options":
            m=re.match(r"^\s{2}(-[A-Za-z], )?(--[\w-]+)",line)
            if m: opts.append(m.group(2))
        elif sec and sec not in ("Options","Arguments"):
            m=re.match(r"^\s{2}([\w-]+)(\s|$)",line)
            if m and m.group(1)!="help": cmds.append(m.group(1))
    return cmds, opts
tree={}
def walk(path):
    if len(path)>4: return
    t=helptext(path); c,o=parse(t)
    tree[" ".join(path) or "genlayer"]={"commands":c,"options":sorted(set(o))}
    for x in c: walk(path+[x])
walk([])
json.dump(tree,open(out,"w"),indent=1)
print(len(tree),"command nodes;",sum(len(v["options"]) for v in tree.values()),"option entries")
