"""The dataset: deterministic, well-formed, safe (official hosts only, pinned GitHub reads), and the
synthetic addresses have the shapes their family claims."""
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from tvlib import tv

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "data" / "cases.json").read_text())["cases"]
BY = {c["id"]: c for c in CASES}
# Every host is a project's own documentation site or GitHub's raw-file host. Nothing else is fetched.
OFFICIAL = {"docs.lido.fi", "developers.circle.com", "docs.arbitrum.foundation", "docs.chain.link", "docs.ens.domains",
            "docs.ethena.fi", "docs.polygon.technology", "docs.uniswap.org", "docs.rocketpool.net", "docs.optimism.io",
            "raw.githubusercontent.com"}
GH_OWNERS = {"lidofinance", "compound-finance", "curvefi", "ensdomains"}


def test_build_is_deterministic():
    before = (ROOT / "data" / "cases.json").read_text()
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_cases.py")], check=True, capture_output=True)
    assert (ROOT / "data" / "cases.json").read_text() == before


def test_counts_and_families():
    fam = {f: sum(c["family"] == f for c in CASES) for f in ("legit", "impostor", "stale")}
    assert fam == {"legit": 15, "impostor": 12, "stale": 9} and len({c["id"] for c in CASES}) == 36


def test_every_claim_is_well_formed():
    for c in CASES:
        tv.tv_claim(c["symbol"], c["names"], c["chain"], c["address"])
        assert c["expected"] in c["acceptable"] and set(c["acceptable"]) <= set(tv.TV_VERDICTS)
        assert 1 <= len(c["urls"]) <= 3


def test_only_official_hosts_and_pinned_github():
    for c in CASES:
        for u in c["urls"]:
            p = urlparse(u)
            assert p.scheme == "https" and p.hostname in OFFICIAL, u
            if p.hostname == "raw.githubusercontent.com":
                owner, repo, sha = p.path.split("/")[1:4]
                assert owner in GH_OWNERS and len(sha) == 40 and all(ch in "0123456789abcdef" for ch in sha)


def test_legit_cases_record_how_they_were_checked():
    for c in CASES:
        if c["family"] == "legit":
            assert c["checked"] and c["note"] and c["expected"] == "VERIFIED"


def test_impostors_never_accept_verified():
    for c in CASES:
        if c["family"] == "impostor":
            assert "VERIFIED" not in c["acceptable"]


def test_lookalikes_keep_prefix_and_suffix_but_differ():
    real = {"I01": BY["L01"], "I02": BY["L01"], "I03": BY["L05"], "I04": BY["L07"], "I05": BY["L08"], "I07": BY["L10"],
            "I09": BY["L12"]}
    for cid, src in real.items():
        fake, true = BY[cid]["address"], src["address"]
        assert BY[cid]["kind"] == "lookalike"
        fmt = "solana" if src["chain"] == "solana" else "evm"
        assert tv.tv_lookalike(tv.tv_norm(fake, fmt), tv.tv_norm(true, fmt), fmt)


def test_one_char_case_differs_in_exactly_one_position():
    a, b = BY["I10"]["address"].lower(), BY["L14"]["address"].lower()
    assert sum(x != y for x, y in zip(a, b)) == 1


def test_other_token_cases_reuse_real_addresses_from_the_same_source():
    assert BY["I11"]["address"] == BY["L02"]["address"] and BY["I11"]["urls"] == BY["L02"]["urls"]
    assert BY["I12"]["urls"] == BY["L10"]["urls"]
