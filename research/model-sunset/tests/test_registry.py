import csv
import os

import pytest

from sunsetkit.registry import DATA, LIFECYCLES, Registry, load, norm

ROOT = os.path.dirname(DATA)


def test_loads_every_row():
    models = load()
    assert len(models) == 33
    assert {m.lifecycle for m in models} <= LIFECYCLES


def test_every_date_has_a_source_file_and_url():
    srcs = {f[:3] for f in os.listdir(os.path.join(DATA, "sources"))}
    for m in load():
        if m.shutdown or m.earliest or m.announced:
            assert m.source_id in srcs, m.key
            assert m.source_url.startswith("https://"), m.key


def test_sources_record_url_and_fetch_date():
    for f in os.listdir(os.path.join(DATA, "sources")):
        text = open(os.path.join(DATA, "sources", f), encoding="utf-8").read()
        assert "fetched: 2026-12-04" in text, f
        assert "https://" in text, f


def test_no_alias_collisions():
    Registry()   # raises on collision


@pytest.mark.parametrize("written,key", [
    ("claude-haiku-4.5", "claude-haiku-4-5"),
    ("anthropic/claude-haiku-4.5", "claude-haiku-4-5"),
    ("claude-haiku-4-5-20251001", "claude-haiku-4-5"),
    ("policy:prd-claude-sonnet-5.5", "claude-sonnet-5-5"),
    ("openrouter:qwen/qwen3-235b-a22b-2507", "qwen3-235b-a22b-2507"),
    ("meta-llama/Llama-3.3-70B-Instruct", "llama-3.3-70b-instruct"),
    ("gpt-4o-2024-11-20", "gpt-4o"),
    ("x-ai/grok-3", "grok-3"),
    ("policy:prd-mistral-large-2512", "mistral-large-2512"),
])
def test_lookup(written, key):
    m = Registry().lookup(written.split(":", 1)[1] if written.startswith("openrouter:") else written)
    assert m is not None and m.key == key


def test_lookup_does_not_confuse_versions():
    reg = Registry()
    assert reg.lookup("gpt-5.1").key == "gpt-5.1"
    assert reg.lookup("gpt-5").key == "gpt-5"
    assert reg.lookup("mistral-large-2411") is None
    assert reg.lookup("grok-3-mini").key == "grok-3-mini"


def test_norm():
    assert norm("policy:prd-gpt-6.1-sol") == "gpt-6-1-sol"
    assert norm("OpenAI/GPT-4o") == "gpt-4o"


def test_lifecycle_needs_shutdown(tmp_path):
    p = tmp_path / "m.csv"
    rows = list(csv.reader(open(os.path.join(DATA, "models.csv"))))
    bad = rows[0:1] + [["x", "P", "x", "deprecated", "", "", "", "reject", "", "S01", "https://a", ""]]
    csv.writer(open(p, "w", newline="")).writerows(bad)
    with pytest.raises(ValueError):
        load(str(p))


def test_date_without_source_rejected(tmp_path):
    p = tmp_path / "m.csv"
    rows = list(csv.reader(open(os.path.join(DATA, "models.csv"))))
    bad = rows[0:1] + [["x", "P", "x", "deprecated", "", "2027-01-01", "", "reject", "", "", "", ""]]
    csv.writer(open(p, "w", newline="")).writerows(bad)
    with pytest.raises(ValueError):
        load(str(p))


def test_references_point_to_registry():
    keys = {m.key for m in load()}
    for r in csv.DictReader(open(os.path.join(DATA, "references.csv"))):
        assert r["model_key"] in keys, r
