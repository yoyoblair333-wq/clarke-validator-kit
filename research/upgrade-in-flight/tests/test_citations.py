import csv, re


def test_quotes_present_in_saved_excerpts(here, spec, manifest):
    for c in spec["citations"]:
        text = (here / manifest["excerpts"][c["id"]]["file"]).read_text()
        assert c["quotes"], c["id"]
        for q in c["quotes"]:
            assert q in text, (c["id"], q)


def test_excerpt_header_names_commit_and_lines(here, spec, manifest):
    for c in spec["citations"]:
        e = manifest["excerpts"][c["id"]]
        head = (here / e["file"]).read_text().splitlines()[:4]
        assert spec["repos"][c["repo"]]["commit"] in head[1]
        assert f"lines {e['lines'][0]}-{e['lines'][1]}" in head[2]
        assert c["path"] in head[2]


def test_excerpt_line_numbers_are_consecutive(here, manifest):
    for cid, e in manifest["excerpts"].items():
        nums = [int(l[:5]) for l in (here / e["file"]).read_text().splitlines() if not l.startswith("#")]
        assert nums == list(range(e["lines"][0], e["lines"][1] + 1)), cid


def test_readme_citation_ids_exist(here, spec):
    ids = {c["id"] for c in spec["citations"]}
    text = (here / "README.md").read_text() + (here / "STATE_TABLE.md").read_text()
    used = set(re.findall(r"\b([GSCD]\d{1,2})\b", text))
    used = {u for u in used if u[1:].isdigit()}
    assert used - ids == set()


def test_every_citation_is_used(here, spec):
    rows = list(csv.DictReader(open(here / "data/state_table.csv")))
    used = {x for r in rows for x in r["citations"].split(";")}
    readme = (here / "README.md").read_text()
    for c in spec["citations"]:
        assert c["id"] in used or re.search(rf"\b{c['id']}\b", readme), c["id"]
