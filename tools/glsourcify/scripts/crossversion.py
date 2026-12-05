"""S3: canonical digests of every corpus and control file under the running Python; --compare merges the three.

python3.11 -I scripts/crossversion.py --repos /path/to/clones --out data/crossversion_py3.11.json   (and 3.12, 3.13)
python3 -I scripts/crossversion.py --compare data/crossversion_py3.11.json data/crossversion_py3.12.json data/crossversion_py3.13.json
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def collect(repos):
    from glsourcify.canon import gs_canon
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from corpus_fuzz import corpus
    out = {}
    import hashlib
    # corpus files are recorded by repository and content hash
    items = [("corpus/" + rel.split(os.sep)[0] + "/" + hashlib.sha256(b).hexdigest()[:16], b) for rel, b in corpus(repos)]
    for p in sorted(glob.glob(os.path.join(ROOT, "cases", "files", "*")) + glob.glob(os.path.join(ROOT, "cases", "posthoc", "*"))
                    + glob.glob(os.path.join(ROOT, "contracts", "*.py"))):
        items.append((os.path.relpath(p, ROOT), open(p, "rb").read()))
    for name, b in items:
        r, _ = gs_canon(b)
        out[name] = {"canon_sha256": r["canon_sha256"], "refusals": r["refusals"], "warnings": r["warnings"]}
    return out


def compare(paths):
    runs = [json.load(open(p)) for p in paths]
    names = sorted(set().union(*[r["files"] for r in runs]))
    same, differ_refusal, differ_digest = 0, [], []
    for n in names:
        vals = [r["files"].get(n) for r in runs]
        if all(v == vals[0] for v in vals):
            same += 1
            continue
        if any(v is None or v["refusals"] for v in vals):
            differ_refusal.append({"file": n, "by_version": {r["python"]: (v["refusals"] if v else None) for r, v in zip(runs, vals)}})
        else:
            differ_digest.append(n)
    return {"versions": [r["python"] for r in runs], "files": len(names), "identical": same,
            "differ_only_in_refusal": differ_refusal, "differ_in_digest_without_refusal": differ_digest}


if __name__ == "__main__":
    if "--compare" in sys.argv:
        paths = sys.argv[sys.argv.index("--compare") + 1:]
        r = compare(paths)
        print(f"S3: {r['identical']} / {r['files']} files identical on {', '.join(r['versions'])}; "
              f"{len(r['differ_in_digest_without_refusal'])} differ with no refusal; {len(r['differ_only_in_refusal'])} differ by refusal")
        with open(os.path.join(ROOT, "data", "crossversion_summary.json"), "w") as f:
            json.dump(r, f, indent=1)
            f.write("\n")
    else:
        repos = sys.argv[sys.argv.index("--repos") + 1]
        out = {"python": "%d.%d.%d" % sys.version_info[:3], "files": collect(repos)}
        with open(os.path.join(ROOT, sys.argv[sys.argv.index("--out") + 1]), "w") as f:
            json.dump(out, f, indent=1, sort_keys=True)
            f.write("\n")
        print(out["python"], len(out["files"]), "files")
