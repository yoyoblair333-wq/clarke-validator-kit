"""Pinned source access with provenance (repo, commit, path, sha256)."""
import hashlib
import json
import os


class Source:
    def __init__(self, name, root, commit):
        self.name, self.root, self.commit = name, root, commit
        self.files = {}

    def path(self, rel):
        return os.path.join(self.root, rel)

    def exists(self, rel):
        return os.path.exists(self.path(rel))

    def read(self, rel):
        with open(self.path(rel), "rb") as f:
            b = f.read()
        self.files[rel] = hashlib.sha256(b).hexdigest()
        return b.decode("utf-8")

    def json(self, rel):
        return json.loads(self.read(rel))

    def loc(self, rel, line=None, pointer=None):
        d = {"repo": self.name, "commit": self.commit[:12], "path": rel}
        if line is not None:
            d["line"] = line
        if pointer is not None:
            d["pointer"] = pointer
        return d

    def walk(self, rel):
        base = self.path(rel)
        out = []
        for dp, dn, fn in os.walk(base):
            dn.sort()
            for f in sorted(fn):
                out.append(os.path.relpath(os.path.join(dp, f), self.root))
        return out


def load_lock(lock_path, sources_dir):
    lock = json.load(open(lock_path))
    srcs = {}
    for name, r in lock["repos"].items():
        root = os.path.join(sources_dir, name)
        srcs[name] = Source(name, root, r["commit"])
    return srcs


def line_of(text, needle, start=0):
    i = text.find(needle, start)
    if i < 0:
        return None
    return text.count("\n", 0, i) + 1
