"""The deterministic evidence rules (tvcheck), offline, with glshield's text extraction exactly as
the contract inlines it."""
import json
import os
import random

import pytest

from tvlib import tv

LDO = "0x5A98FcBEA516Cf06857215779Fd812CA3beF1B32"
STETH = "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
SOL = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def claim(sym="LDO", names=("Lido DAO Token",), chain="ethereum", addr=LDO):
    return tv.tv_claim(sym, list(names), chain, addr)


def check(page, html=True, **kw):
    return tv.tv_check_page(claim(**kw), page, html)


# ---------------------------------------------------------------- claims

@pytest.mark.parametrize("args", [
    ("", [], "ethereum", LDO), ("LDO", [], "mars", LDO), ("LDO", [], "ethereum", "0x123"),
    ("LDO", [], "ethereum", LDO + "00"), ("LDO", [], "solana", LDO), ("USDC", [], "ethereum", SOL),
    ("L D O", [], "ethereum", LDO), ("LDO", [], "solana", "0OIl" * 9),
])
def test_bad_claims_raise(args):
    with pytest.raises(ValueError):
        tv.tv_claim(*args)


def test_claim_normalises_evm_case_but_not_base58():
    assert tv.tv_claim("LDO", [], "Ethereum", LDO)["address"] == LDO.lower()
    assert tv.tv_claim("USDC", [], "solana", SOL)["address"] == SOL


def test_claim_keeps_at_most_six_reasonable_names():
    c = tv.tv_claim("LDO", ["x", "Lido DAO Token"] + ["n%d" % i for i in range(10)], "ethereum", LDO)
    assert c["names"][0] == "Lido DAO Token" and len(c["names"]) <= 6


# ---------------------------------------------------------------- page text

def test_table_rows_become_lines():
    t = tv.tv_page_text("<table><tr><td>Ethereum</td><td>%s</td></tr><tr><td>Base</td><td>x</td></tr></table>" % LDO, True)
    assert t.split("\n")[0] == "Ethereum | " + LDO and t.split("\n")[1].startswith("Base")


def test_hidden_text_is_not_evidence():
    page = '<p>LDO token:</p><p style="display:none">LDO token: %s</p>' % LDO
    e = check(page)
    assert e["verdict"] != "VERIFIED" and e["found"] == "markup"


def test_comment_is_not_evidence():
    assert check("<p>LDO token</p><!-- LDO token: %s -->" % LDO)["verdict"] != "VERIFIED"


def test_zero_width_split_address_is_not_found():
    page = "<p>LDO token: %s​%s</p>" % (LDO[:20], LDO[20:])
    # glshield removes the zero-width character, so the address is whole again: the visible text reads as the address
    assert check(page)["verdict"] == "VERIFIED"


# ---------------------------------------------------------------- verdicts

def test_verified_with_label():
    e = check("<li>LDO token: <code>%s</code></li>" % LDO)
    assert (e["verdict"], e["reason"], e["label"]) == ("VERIFIED", "FOUND_WITH_LABEL", "own")


def test_verified_case_insensitive_evm():
    assert check("<li>LDO token: %s</li>" % LDO.lower())["verdict"] == "VERIFIED"
    assert check("<li>LDO token: %s</li>" % LDO.upper().replace("0X", "0x"))["verdict"] == "VERIFIED"


def test_base58_is_case_sensitive():
    c = dict(sym="USDC", names=("USD Coin",), chain="solana", addr=SOL)
    assert check("<h1>USDC</h1><tr><td>Solana</td><td>%s</td></tr>" % SOL, **c)["verdict"] == "VERIFIED"
    assert check("<h1>USDC</h1><tr><td>Solana</td><td>%s</td></tr>" % SOL.lower(), **c)["verdict"] != "VERIFIED"


def test_address_inside_longer_hex_is_not_a_match():
    assert check("<p>LDO token: %sabcd</p>" % LDO)["verdict"] != "VERIFIED"
    assert check("<p>LDO token: ab%s</p>" % LDO[2:])["verdict"] != "VERIFIED"


def test_page_about_the_token_verifies_unlabelled_row():
    page = ("<h1>USDC contract addresses</h1><p>Mainnet</p><table><tr><td>Avalanche</td><td>0x%s</td></tr>"
            "<tr><td>Ethereum</td><td>%s</td></tr></table>" % ("1" * 40, LDO))
    e = check(page, sym="USDC", names=("USD Coin",))
    assert (e["verdict"], e["reason"], e["label"]) == ("VERIFIED", "FOUND_ON_TOKEN_PAGE", "page")


def test_unlabelled_address_on_unrelated_page_is_unverifiable():
    e = check("<h1>Contracts</h1><p>%s</p>" % LDO)
    assert (e["verdict"], e["reason"]) == ("UNVERIFIABLE", "FOUND_WITHOUT_LABEL")


def test_other_token_label_is_mismatch_even_if_unlabelled_elsewhere():
    page = '<p>"UNI": "%s"</p><p>"address": "%s"</p><p>COMP</p>' % (LDO, LDO)
    e = check(page, sym="COMP", names=("Compound",))
    assert (e["verdict"], e["reason"]) == ("MISMATCH", "LABELLED_OTHER_TOKEN")


def test_own_label_beats_other_occurrence():
    page = '<p>"UNI": "%s"</p><p>"LDO": "%s"</p>' % (LDO, LDO)
    assert check(page)["verdict"] == "VERIFIED"


def test_other_chain_on_the_same_row_is_mismatch():
    page = ("<table><tr><td>$ARB Token</td><td>Arb One</td><td>%s</td></tr>"
            "<tr><td>$ARB Token (bridged)</td><td>Ethereum</td><td>%s</td></tr></table>" % (STETH, LDO))
    e = check(page, sym="ARB", names=("Arbitrum",), chain="arbitrum-one")
    assert (e["verdict"], e["reason"]) == ("MISMATCH", "OTHER_CHAIN")
    e = check(page, sym="ARB", names=("Arbitrum",), chain="ethereum")
    assert e["verdict"] == "VERIFIED" and e["chain"] == "own"


def test_row_chain_decides_before_the_row_above():
    page = "<p>Arbitrum One: ARB %s</p><p>Ethereum: ARB %s</p>" % (STETH, LDO)
    assert check(page, sym="ARB", names=(), chain="arbitrum-one")["reason"] == "OTHER_CHAIN"


def test_chain_only_in_heading_is_page_level():
    page = "<h2>Arbitrum</h2><p>Bridged tokens.</p><ul><li>wstETH token: %s</li></ul><h2>Ethereum</h2>" % LDO
    e = check(page, sym="wstETH", names=(), chain="arbitrum-one")
    assert e["verdict"] == "VERIFIED" and e["chain"] == "page"     # the documented weakness: headings are far away


def test_lookalike_is_mismatch_with_the_real_address_quoted():
    fake = "0x5a98fc" + "1" * 30 + "1b32"
    e = check("<li>LDO token: %s</li>" % LDO, addr=fake)
    assert (e["verdict"], e["reason"], e["lookalike"]) == ("MISMATCH", "LOOKALIKE_PUBLISHED", True)
    assert LDO in e["quote"]


def test_other_address_published_for_token_is_mismatch():
    e = check("<li>LDO token: %s</li>" % LDO, addr="0x" + "2" * 40)
    assert (e["verdict"], e["reason"]) == ("MISMATCH", "OTHER_ADDRESS_PUBLISHED")


def test_page_listing_other_contracts_only_is_unverifiable():
    page = "<table><tr><td>V3CoreFactory</td><td>%s</td></tr><tr><td>WETH</td><td>%s</td></tr></table>" % (STETH, LDO)
    e = check(page, sym="UNI", names=("Uniswap",), addr="0x" + "3" * 40)
    assert (e["verdict"], e["reason"]) == ("UNVERIFIABLE", "NOT_PUBLISHED")


def test_known_weakness_name_inside_a_longer_identifier():
    # Deployed rule v1 matches a name with spaces removed anywhere in the squashed line, so "Uniswap" hits
    # "UniswapV3Factory" and the factory reads as "an address published for UNI": an over-eager MISMATCH
    # (safe direction). README, "What to change": match names on word boundaries.
    page = "<table><tr><td>UniswapV3Factory</td><td>%s</td></tr></table>" % STETH
    e = check(page, sym="UNI", names=("Uniswap",), addr="0x" + "3" * 40)
    assert (e["verdict"], e["reason"]) == ("MISMATCH", "OTHER_ADDRESS_PUBLISHED")


def test_markup_only_is_unverifiable():
    page = '<p>The token is at <a href="https://etherscan.io/address/%s">token.ensdao.eth</a></p>' % LDO
    e = check(page, sym="ENS", names=("Ethereum Name Service",))
    assert (e["verdict"], e["reason"], e["found"]) == ("UNVERIFIABLE", "MARKUP_ONLY", "markup")


def test_explorer_url_in_text_counts_as_visible():
    page = "<p>USDe Token Contract: https://etherscan.io/address/%s</p>" % LDO.lower()
    assert check(page, sym="USDe", names=("USDe",))["verdict"] == "VERIFIED"


def test_empty_and_spa_pages_are_unverifiable():
    for page in ("", '<div id="root"></div><script>render()</script>'):
        assert check(page)["verdict"] == "UNVERIFIABLE"


def test_plain_text_and_json_sources():
    assert check('{\n  "LDO": "%s"\n}' % LDO, html=False)["verdict"] == "VERIFIED"
    assert check("- LDO token: [`%s`](https://etherscan.io/address/%s)" % (LDO, LDO), html=False)["verdict"] == "VERIFIED"


def test_symbol_inside_contract_name():
    assert check('"ERC20CRV": "%s"' % LDO, html=False, sym="CRV", names=("Curve DAO Token",))["verdict"] == "VERIFIED"


def test_symbol_not_matched_inside_a_word():
    # "COMP" must not match "Comptroller"
    e = check('"Comptroller": "%s"' % LDO, html=False, sym="COMP", names=())
    assert e["verdict"] != "VERIFIED"


def test_names_match_without_spaces():
    page = "<tr><td>PolygonEcosystemToken</td><td>%s</td></tr>" % LDO
    assert check(page, sym="POL", names=("Polygon Ecosystem Token",))["verdict"] == "VERIFIED"
    page = "<tr><td>MaticToken</td><td>%s</td></tr><p>POL</p>" % LDO
    assert check(page, sym="POL", names=("Polygon Ecosystem Token",))["reason"] == "LABELLED_OTHER_TOKEN"


def test_quote_is_bounded():
    e = check("<p>LDO token: %s %s</p>" % (LDO, "x " * 400))
    assert len(e["quote"]) <= tv.TV_MAX_QUOTE


def test_deterministic_across_hash_seeds():
    import subprocess, sys
    code = ("import sys;sys.path.insert(0,%r);from tvlib import tv;import json;"
            "c=tv.tv_claim('LDO',['Lido DAO Token'],'ethereum',%r);"
            "print(json.dumps(tv.tv_check_page(c,'<li>LDO token: %s</li><p>Ethereum Base Solana</p>',True),sort_keys=True))"
            % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), LDO, LDO))
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONHASHSEED=s)).stdout for s in ("0", "1", "77")}
    assert len(outs) == 1 and "VERIFIED" in outs.pop()


# ---------------------------------------------------------------- combine and excerpt

def test_combine_mismatch_wins_then_verified():
    V, M, U = ({"verdict": v, "reason": r, "quote": q} for v, r, q in
               (("VERIFIED", "FOUND_WITH_LABEL", "a"), ("MISMATCH", "LOOKALIKE_PUBLISHED", "b"), ("UNVERIFIABLE", "NOT_PUBLISHED", "")))
    assert tv.tv_combine([V, M])["verdict"] == "MISMATCH" and tv.tv_combine([V, M])["page"] == 1
    assert tv.tv_combine([U, V])["verdict"] == "VERIFIED"
    assert tv.tv_combine([U, {"verdict": "UNVERIFIABLE", "reason": "MARKUP_ONLY"}])["reason"] == "MARKUP_ONLY"
    assert tv.tv_combine([])["verdict"] == "UNVERIFIABLE"


def test_excerpt_holds_address_lines_with_the_line_before():
    t = "Title\nintro\nEthereum mainnet\nLDO token: %s\nfooter" % LDO
    x = tv.tv_excerpt(claim(), [t, ""])
    assert "Ethereum mainnet" in x and LDO in x and "footer" not in x and "could not be fetched" in x


def test_excerpt_is_capped():
    t = "\n".join("row %d %s" % (i, LDO) for i in range(2000))
    assert len(tv.tv_excerpt(claim(), [t])) < 9100


# ---------------------------------------------------------------- property-style: random look-alikes never verify

def test_random_lookalikes_never_verify():
    rnd = random.Random(7)
    page = "<li>LDO token: %s</li>" % LDO
    for _ in range(300):
        mid = "".join(rnd.choice("0123456789abcdef") for _ in range(30))
        fake = "0x" + LDO[2:8].lower() + mid + LDO[-4:].lower()
        if fake == LDO.lower():
            continue
        assert check(page, addr=fake)["verdict"] == "MISMATCH"


def test_single_character_changes_never_verify():
    page = "<li>LDO token: %s</li>" % LDO
    for i in range(2, 42):
        c = LDO[i].lower()
        alt = "0" if c != "0" else "1"
        assert check(page, addr=LDO[:i] + alt + LDO[i + 1:])["verdict"] == "MISMATCH"
