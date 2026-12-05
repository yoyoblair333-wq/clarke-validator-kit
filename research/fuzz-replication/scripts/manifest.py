"""Write MANIFEST.sha256 for every file in this folder (except itself). Standard library only."""
import hashlib, os
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = []
for dp, dn, fn in os.walk(HERE):
    dn[:] = sorted(d for d in dn if d != "__pycache__")
    for n in sorted(fn):
        rel = "./" + os.path.relpath(os.path.join(dp, n), HERE)
        if rel != "./MANIFEST.sha256":
            out.append("%s  %s" % (hashlib.sha256(open(os.path.join(dp, n), "rb").read()).hexdigest(), rel))
open(os.path.join(HERE, "MANIFEST.sha256"), "w").write("\n".join(sorted(out, key=lambda l: l.split("  ", 1)[1])) + "\n")
print(len(out), "files")
