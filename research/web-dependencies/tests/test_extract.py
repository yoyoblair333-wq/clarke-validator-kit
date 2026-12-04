"""The static extractor on a synthetic contract that covers every way a URL reaches a web call."""
import os

import pytest

from webdeps.extract import ARG, OTHER, STATE, classify, scan

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "sample_contract.py")


@pytest.fixture(scope="module")
def r():
    return scan(open(FIX).read())


def site(r, method):
    idx = r["methods"][method]
    assert len(idx) == 1, (method, idx)
    return r["sites"][idx[0]]


def test_every_web_call_is_found_and_nothing_else(r):
    assert len(r["sites"]) == 9
    assert r["methods"]["not_web"] == []            # dict.get is not a web call
    assert r["methods"]["__init__"] == []


@pytest.mark.parametrize("method,kind,hosts", [
    ("price", "template", ["api.coingecko.com"]),           # module constant + .format through a helper's parameter
    ("mirrors", "template", ["ipfs.io", "w3s.link"]),        # loop over a module list, then concatenation
    ("feeds", "literal", ["api.coinbase.com", "api.kraken.com"]),   # dict .values() through an alias of gl.nondet.web
    ("wildcard", "wildcard", ["*.blockscout.com"]),          # f-string host with a constant suffix, .lazy form
    ("helper_return", "template", ["api.github.com"]),       # the return value of a helper
    ("legacy", "literal", ["en.wikipedia.org"]),             # gl.get_webpage, URL in a self field set to a constant
    ("post_rpc", "literal", ["studio.genlayer.com"]),
])
def test_static_hosts(r, method, kind, hosts):
    assert site(r, method)["kinds"] == {kind: hosts}


def test_runtime_urls_are_labelled_by_origin(r):
    assert site(r, "from_caller")["kinds"] == {"dynamic_arg": []}      # a public method's parameter
    assert site(r, "from_storage")["kinds"] == {"dynamic_state": []}   # a storage field set from the constructor


def test_api_verb_and_mode(r):
    assert (site(r, "legacy")["api"], site(r, "legacy")["mode"]) == ("get_webpage", "text")
    assert (site(r, "from_caller")["api"], site(r, "from_caller")["mode"]) == ("render", "text")
    assert (site(r, "helper_return")["api"], site(r, "helper_return")["verb"]) == ("request", "GET")
    assert site(r, "post_rpc")["verb"] == "POST"


def test_wrappers_follow_scope_not_name(r):
    # every method defines its own `leader`; each site must carry only its own method's wrapper
    assert site(r, "from_caller")["wrappers"] == ["prompt_comparative"]
    assert site(r, "from_storage")["wrappers"] == ["custom_validator"]
    assert site(r, "price")["wrappers"] == ["strict_eq"]


def test_docstring_urls_are_not_evidence(r):
    assert "docs.example-in-docstring.org" not in r["module_url_hosts"]
    assert "api.kraken.com" in r["module_url_hosts"]


@pytest.mark.parametrize("tmpl,expect", [
    ("https://api.x.com/v1", ("literal", "api.x.com")),
    ("https://API.X.com:8443/v1?" + OTHER, ("template", "api.x.com")),
    ("https://" + ARG + ".example.org/", ("wildcard", "*.example.org")),
    ("https://" + ARG + "/path", ("dynamic_arg", None)),
    (STATE + "/v1/price", ("dynamic_state", None)),
    (OTHER, ("dynamic_other", None)),
    ("ftp://x.com", ("not_a_url", None)),
    ("https://invalid", ("not_a_url", None)),
    ("https://user:pw@host.example.net/x", ("literal", "host.example.net")),
])
def test_classify(tmpl, expect):
    assert classify(tmpl) == expect


def test_closure_and_param_through_call_sites():
    src = '''
from genlayer import *
def get_text(u):
    return gl.nondet.web.render(u, mode="text")
class C(gl.Contract):
    @gl.public.write
    def a(self) -> None:
        url = "https://www.bbc.com/news"
        def lf():
            return get_text(url)
        gl.eq_principle.strict_eq(lf)
    @gl.public.write
    def b(self, page: str) -> None:
        def lf():
            return get_text("https://www.reuters.com/" + page)
        gl.vm.run_nondet_unsafe(lf, lambda x: True)
'''
    r = scan(src)
    s = r["sites"][0]
    assert s["kinds"] == {"literal": ["www.bbc.com"], "template": ["www.reuters.com"]}
    assert s["wrappers"] == ["custom_validator", "strict_eq"]
    assert r["methods"] == {"a": [0], "b": [0]}


def test_syntax_error_raises():
    with pytest.raises(SyntaxError):
        scan("def (:")
