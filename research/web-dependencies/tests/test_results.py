"""The published data: internally consistent, anonymous, within the probe budget."""
import csv
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
S = json.load(open(os.path.join(DATA, "summary.json")))


def rows(name):
    return list(csv.DictReader(open(os.path.join(DATA, name))))


def test_url_origin_split_adds_up():
    assert S["contracts_static_host"] + S["contracts_runtime_only"] == S["contracts_with_web"]
    assert S["contracts_runtime_only_with_arg_hosts"] <= S["contracts_runtime_only"]
    assert S["sources_with_a_static_host"] + S["sources_only_runtime_urls"] == S["sources_with_web"]
    assert sum(S["site_kind_best"].values()) == S["web_call_sites"]
    assert sum(S["sites_by_api"].values()) == S["web_call_sites"]


def test_observed_counts_are_consistent():
    assert S["obs_txs_ran_nondet"] <= S["obs_web_reaching_txs"]
    assert sum(S["obs_fail_kinds"].values()) == S["obs_txs_ran_nondet"]
    assert S["obs_flagged_disagree_tx"] <= S["obs_disagree_tx"] <= S["obs_trouble"]
    t = S["trouble_by"]
    assert t["source:web_only"]["n"] + t["source:web_and_llm"]["n"] == S["obs_txs_ran_nondet"]
    assert t["no_ai:all"]["n"] <= t["source:web_only"]["n"]


def test_concentration_numbers():
    assert 0 < S["hhi_domains"] < 1
    assert abs(S["effective_domains"] - 1 / S["hhi_domains"]) < 0.1
    assert S["top5_domain_share_pct"] <= S["top10_domain_share_pct"] <= 100


def test_domains_published_only_when_public():
    from webdeps.domains import operator
    for r in rows("domains.csv"):
        if not r["rank"]:
            assert r["domain"].startswith("other (")
            continue
        d = r["domain"]
        assert d.startswith("*.") or operator(d) or int(r["deployers"]) >= 3, d


def test_blast_radius_is_ranked_and_bounded():
    b = rows("blast_radius.csv")
    for lvl in ("host", "domain", "operator", "provider"):
        r = [x for x in b if x["level"] == lvl]
        assert r, lvl
        c = [int(x["contracts"]) for x in r]
        assert c == sorted(c, reverse=True)
        assert all(int(x["sole_dependency"]) <= int(x["contracts"]) for x in r)
        assert all(0 <= float(x["contracts_pct_of_web"]) <= 100 for x in r)
    assert not any(x["unit"].startswith("origin server") for x in b if x["level"] == "provider")


@pytest.mark.parametrize("name", sorted(f for f in os.listdir(DATA) if f.endswith((".csv", ".json"))))
def test_no_contract_wallet_or_tenant_names_leak(name):
    txt = open(os.path.join(DATA, name)).read()
    if name == "probe_run.json":
        # only this study's own deploy, sender and transactions are named in the probe log
        d = json.loads(txt)
        own = {d.get("sender", "").lower()} | {(s.get("address") or "").lower() for s in d["steps"]}
        own |= {(s.get("receipt") or {}).get("to", "") and s["receipt"]["to"].lower() for s in d["steps"]}
        addrs = {a.lower() for a in re.findall(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])", txt)}
        assert addrs <= own | {""}, addrs - own
        return
    assert not re.search(r"0x[0-9a-fA-F]{40}", txt)
    assert not re.search(r"[a-z0-9-]+\.(github\.io|vercel\.app|netlify\.app|ngrok-free\.app|pages\.dev)\b", txt)


def test_signing_key_never_written():
    p = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if not os.path.exists(p):
        pytest.skip("no local key file")
    keys = json.load(open(p))
    for name in os.listdir(DATA):
        txt = open(os.path.join(DATA, name)).read().lower()
        for k in keys.values():
            k = str(k).lower().removeprefix("0x")
            assert k not in txt, name


def test_probe_budget_and_table():
    run = json.load(open(os.path.join(DATA, "probe_run.json")))
    n = sum(1 for s in run["steps"] if s.get("tx"))
    assert 0 < n <= 60
    p = rows("probe_endpoints.csv")
    assert len(p) >= 30
    assert S["probe"]["transactions"] == n
    for r in p:
        assert r["probes"] in ("1", "2", "3")
