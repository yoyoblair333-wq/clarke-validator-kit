import csv

PHASES = ["pending", "first-round", "accepted", "appeal", "finalized"]


def rows(here):
    return list(csv.DictReader(open(here / "data/state_table.csv")))


def test_complete_grid(here):
    r = rows(here)
    types = list(dict.fromkeys(x["upgrade_type"] for x in r))
    assert len(types) == 9
    assert {(x["upgrade_type"], x["phase"]) for x in r} == {(t, p) for t in types for p in PHASES}
    assert len(r) == 45


def test_each_cell_has_basis_and_citation(here, spec):
    ids = {c["id"] for c in spec["citations"]}
    for x in rows(here):
        assert set(x["basis"].split("+")) <= {"code", "docs", "inference", "unknown", "chain"}
        cites = x["citations"].split(";")
        assert cites and all(c in ids for c in cites), x


def test_not_determinable_marked_unknown(here):
    for x in rows(here):
        if "not determinable" in x["behaviour"]:
            assert "unknown" in x["basis"], x


def test_required_upgrade_kinds_covered(here):
    types = " ".join(x["upgrade_type"] for x in rows(here)).lower()
    for k in ["genvm", "node software", "consensus contract", "llm", "timeouts", "committee size", "runner", "deployment"]:
        assert k in types, k


def test_rendered_table_matches_csv(here):
    md = (here / "STATE_TABLE.md").read_text()
    for x in rows(here):
        assert x["behaviour"] in md
