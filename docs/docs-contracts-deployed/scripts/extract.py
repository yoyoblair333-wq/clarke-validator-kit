#!/usr/bin/env python3
"""Frozen extraction rule (PREREG.md section 2). Standard library only.

    python3 -I scripts/extract.py <genlayer-docs checkout> [--out blocks] [--check data/blocks.json]

Rule, applied to every file matching pages/**/*.md and pages/**/*.mdx (walked in sorted order):
  1. A fenced block opens on a line matching   ^(\\s*)(```+|~~~+)\\s*(\\S*)(.*)$
     and closes on the next line consisting only of optional whitespace and at least as many
     of the same fence character.
  2. The block is kept when its info word, lower-cased, is "py" or "python" AND some body line
     contains the text "gl.Contract".
  3. The block is "complete" when one of its first three body lines contains "Depends";
     otherwise it is a "fragment".
  4. Body lines are taken verbatim; the common leading indentation of the fence line is removed
     from each body line (blocks nested in JSX/list items); the file gets a trailing newline.
Blocks are numbered B01.. in walk order. `open_line` is the 1-based line of the opening fence,
`first_line`/`last_line` are the 1-based body lines in the docs file.
"""
import hashlib
import json
import os
import re
import sys

OPEN = re.compile(r"^(\s*)(`{3,}|~{3,})\s*(\S*)(.*)$")


def iter_files(root):
    out = []
    for dp, dn, fn in os.walk(os.path.join(root, "pages")):
        dn.sort()
        for f in fn:
            if re.search(r"\.mdx?$", f):
                out.append(os.path.join(dp, f))
    return sorted(out, key=lambda p: os.path.relpath(p, root))


def extract(root):
    blocks = []
    for p in iter_files(root):
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        lines = open(p, encoding="utf-8").read().split("\n")
        i = 0
        while i < len(lines):
            m = OPEN.match(lines[i])
            if not m:
                i += 1
                continue
            ind, fence, lang, rest = m.groups()
            close = re.compile(r"^\s*" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$")
            j = i + 1
            while j < len(lines) and not close.match(lines[j]):
                j += 1
            body = lines[i + 1:j]
            if lang.lower() in ("py", "python") and any("gl.Contract" in x for x in body):
                strip = len(ind)
                body2 = [x[strip:] if x[:strip].strip() == "" else x for x in body]
                text = "\n".join(body2).rstrip("\n") + "\n"
                kind = "complete" if any("Depends" in x for x in body2[:3]) else "fragment"
                blocks.append({
                    "id": "B%02d" % (len(blocks) + 1), "file": rel, "open_line": i + 1,
                    "first_line": i + 2, "last_line": j, "info": (lang + rest).strip(), "kind": kind,
                    "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "text": text,
                })
            i = j + 1
    return blocks


def main():
    a = sys.argv[1:]
    root = a[0]
    blocks = extract(root)
    if "--out" in a:
        out = a[a.index("--out") + 1]
        os.makedirs(out, exist_ok=True)
        for b in blocks:
            open(os.path.join(out, b["id"] + ".py"), "w", encoding="utf-8").write(b["text"])
    meta = [{k: v for k, v in b.items() if k != "text"} for b in blocks]
    if "--check" in a:
        ref = json.load(open(a[a.index("--check") + 1]))
        ok = [{k: v for k, v in r.items() if k in meta[0]} for r in ref] == meta
        print("extraction matches" if ok else "EXTRACTION DIFFERS")
        sys.exit(0 if ok else 1)
    files = len({b["file"] for b in blocks})
    comp = sum(b["kind"] == "complete" for b in blocks)
    print(json.dumps(meta, indent=1))
    print(f"# {len(blocks)} blocks, {files} files, {comp} complete, {len(blocks) - comp} fragments", file=sys.stderr)


if __name__ == "__main__":
    main()
