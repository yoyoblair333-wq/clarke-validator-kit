import hashlib


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_every_excerpt_hash(here, manifest):
    assert len(manifest["excerpts"]) >= 30
    for cid, e in manifest["excerpts"].items():
        assert sha(here / e["file"]) == e["sha256"], cid


def test_every_kit_file_hash(here, manifest):
    assert len(manifest["kit_data"]) == 5
    for f, e in manifest["kit_data"].items():
        assert sha(here / e["file"]) == e["sha256"], f


def test_repos_pinned_to_full_commits(manifest):
    for name, r in manifest["repos"].items():
        assert len(r["commit"]) == 40 and all(c in "0123456789abcdef" for c in r["commit"]), name


def test_no_unlisted_excerpts(here, manifest):
    on_disk = {p.stem for p in (here / "data/sources/code").glob("*.txt")}
    assert on_disk == set(manifest["excerpts"])
