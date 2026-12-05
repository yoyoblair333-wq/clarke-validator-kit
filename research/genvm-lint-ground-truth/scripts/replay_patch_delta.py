"""Post-hoc (not pre-registered): how many findings on the determinism-replay studionet sources change
when the AST layer is the patched one from patch/. AST only; sources are never imported or executed.

<venv-with-PATCHED-genvm-linter>/bin/python -I scripts/replay_patch_delta.py /tmp/determinism-raw/sources \
    <venv-with-PINNED-genvm-linter>/bin/python
"""
import json
import os
import subprocess
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKER = r'''
import json, os, sys
from genvm_linter.lint.safety import check_safety
from genvm_linter.lint.structure import check_structure
d = sys.argv[1]
out = {}
for f in sorted(x for x in os.listdir(d) if x.endswith(".py")):
    src = open(os.path.join(d, f), errors="replace").read()
    try:
        compile(src, f, "exec", flags=0x400, dont_inherit=True)  # ast only
    except SyntaxError:
        continue
    out[f] = sorted({w.code for w in check_safety(src)} | {w.code for w in check_structure(src)})
print(json.dumps(out))
'''


def run(py, d):
    p = subprocess.run([py, "-I", "-c", WORKER, d], capture_output=True, text=True, cwd="/")
    return json.loads(p.stdout)


def main():
    d, pinned_py = sys.argv[1], sys.argv[2]
    new = run(sys.executable, d)
    old = run(pinned_py, d)
    delta = {}
    for code in sorted({c for v in list(new.values()) + list(old.values()) for c in v}):
        o = {f for f, v in old.items() if code in v}
        n = {f for f, v in new.items() if code in v}
        delta[code] = {"pinned": len(o), "patched": len(n), "removed": len(o - n), "added": len(n - o)}
    blk = lambda v: any(c.startswith("E") or c == "GL-S03" for c in v)  # noqa: E731
    out = {"sources": len(new), "per_code": delta,
           "blocking_pinned": sum(1 for v in old.values() if blk(v)),
           "blocking_patched": sum(1 for v in new.values() if blk(v))}
    with open(os.path.join(ROOT, "data", "replay_patch_delta.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
