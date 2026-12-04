import hashlib
import json
import os
import subprocess

from iex import pages as P


def test_page_bytes_match_index():
    idx = json.load(open(P.INDEX, encoding="utf-8"))
    assert idx["commit"] == P.COMMIT and len(idx["pages"]) == len(P.PATHS)
    for r in idx["pages"]:
        b = open(os.path.join(P.ROOT, r["file"]), "rb").read()
        assert hashlib.sha256(b).hexdigest() == r["sha256"] and len(b) == r["bytes"]
        assert r["url"] == "https://raw.githubusercontent.com/%s/%s/%s" % (P.REPO, P.COMMIT, r["path"])


def test_page_bytes_match_git_blob_when_available():
    ok = subprocess.run(["git", "-C", P.KIT, "cat-file", "-e", P.COMMIT], capture_output=True).returncode == 0
    if not ok:
        return
    for r in json.load(open(P.INDEX, encoding="utf-8"))["pages"]:
        blob = subprocess.run(["git", "-C", P.KIT, "show", "%s:%s" % (P.COMMIT, r["path"])],
                              capture_output=True, check=True).stdout
        assert hashlib.sha256(blob).hexdigest() == r["sha256"]
