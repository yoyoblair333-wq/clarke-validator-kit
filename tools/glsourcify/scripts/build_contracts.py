"""Copy the canonicaliser block of glsourcify/canon.py into each contract between its BEGIN/END markers."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B, E = "# --- BEGIN glsourcify canon ---\n", "# --- END glsourcify canon ---\n"


def block(text):
    i, j = text.index(B), text.index(E)
    return text[i:j + len(E)]


canon = block(open(os.path.join(ROOT, "glsourcify", "canon.py")).read())
for name in ("source_registry.py", "patch_bounty.py"):
    p = os.path.join(ROOT, "contracts", name)
    t = open(p).read()
    t2 = t.replace(block(t), canon)
    open(p, "w").write(t2)
    print(name, "updated" if t2 != t else "unchanged")
