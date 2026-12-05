#!/usr/bin/env python3
"""Remove machine-specific lines and paths from TLC logs and traces before they are committed.

Usage: python3 scripts/scrub_log.py <file>...   (edits in place; standard library only)
Drops the JVM's "Picked up ..._OPTIONS" lines and replaces absolute paths with <study>/, <jar> and <tmp>.
"""
import os, re, sys

STUDY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for path in sys.argv[1:]:
    text = open(path).read()
    text = "".join(l for l in text.splitlines(True) if not l.startswith("Picked up "))
    text = text.replace(STUDY + "/", "<study>/")
    text = re.sub(r"jar:file:[^!]*tla2tools\.jar!", "jar:<jar>!", text)
    text = re.sub(r"/tmp/tlc-\d+/", "<tmp>/", text)
    text = re.sub(r"/tmp/gov48/[\w./-]*", "<states>", text)
    open(path, "w").write(text)
