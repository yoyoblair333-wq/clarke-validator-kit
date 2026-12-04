"""Domain units, receipt classification and the statistics helpers."""
import base64

import pytest
from genlayer_py.abi import calldata

from webdeps.analysis import provider_from, spearman, wilson
from webdeps.domains import host_label, hosts_in_text, is_real, operator, registrable
from webdeps.observe import decode_call, failure_of, observe, trouble, votes


@pytest.mark.parametrize("host,dom", [
    ("api.coingecko.com", "coingecko.com"),
    ("raw.githubusercontent.com", "githubusercontent.com"),   # GitHub's own service, not a tenant
    ("alice.github.io", "*.github.io"),                        # a tenant: collapsed to the platform
    ("my-app.vercel.app", "*.vercel.app"),
    ("bucket.s3.amazonaws.com", "*.s3.amazonaws.com"),
    ("*.blockscout.com", "blockscout.com"),
    ("news.bbc.co.uk", "bbc.co.uk"),
    ("example.com", "placeholder"), ("api.example.com", "placeholder"), ("x.invalid", "placeholder"),
    ("localhost", "placeholder"), ("10.0.0.1", "ip-address"),
])
def test_registrable(host, dom):
    assert registrable(host) == dom


def test_tenants_never_published_by_name():
    assert host_label("alice.github.io") == "*.github.io"
    assert host_label("API.GitHub.com") == "api.github.com"
    assert not is_real("placeholder") and is_real("github.com")
    assert operator("githubusercontent.com") == operator("github.com") == "GitHub"


def test_hosts_in_text():
    t = "see https://en.wikipedia.org/wiki/X and http://1.2.3.4:8080/a, not ftp://z.com"
    assert hosts_in_text(t) == {"en.wikipedia.org", "1.2.3.4"}
    assert hosts_in_text("docs.genlayer.com", bare=True) == {"docs.genlayer.com"}
    assert hosts_in_text("Brightline Notes", bare=True) == set()


def _tx(eq=(), stderr="", validators=(), rounds=1, method="check", args=("https://www.bbc.com/x",)):
    cd = base64.b64encode(calldata.encode({"method": method, "args": list(args)})).decode()
    return {"hash": "0x1", "to": "0xc", "type": 2, "calldata": cd, "eq": [list(x) for x in eq],
            "leader_error": [None, stderr], "validators": [list(v) for v in validators], "rounds": rounds}


def test_decode_call_both_layouts():
    assert decode_call(_tx())[0:2] == ("check", ["https://www.bbc.com/x"])
    cd = base64.b64encode(calldata.encode({"": "review", "args": [2]})).decode()
    assert decode_call({"type": 2, "calldata": cd})[0] == "review"
    assert decode_call({"type": 1, "calldata": None})[0] == "__init__"


def test_failure_classes():
    web = _tx(eq=[(2, "exit_code 1")], stderr="NondetException: {'causes': ['WEBPAGE_LOAD_FAILED'], 'ctx': "
              "{'body': '403 Forbidden', 'status': 403, 'url': 'https://pubmed.ncbi.nlm.nih.gov/1/'}}")
    k, st, cause, hosts = failure_of(web)
    assert (k, st, cause, hosts) == ("web", 403, "WEBPAGE_LOAD_FAILED", {"pubmed.ncbi.nlm.nih.gov"})
    assert failure_of(_tx(eq=[(1, "[TRANSIENT] source returned 503")]))[:2] == ("web", 503)
    assert failure_of(_tx(eq=[(1, "[LLM_ERROR] bad")]))[0] == "llm"
    assert failure_of(_tx(eq=[(1, "[EXPECTED] amount must be positive")]))[0] == "other"
    assert failure_of(_tx(eq=[(0, "{'status': 'UNAVAILABLE'}")]))[0] == "soft"
    assert failure_of(_tx(eq=[(0, "{'verdict': 'yes'}")]))[0] == "ok"


def test_votes_count_block_index_zero_as_flagged():
    v = votes(_tx(validators=[("disagree", 0, "SUCCESS"), ("disagree", None, "ERROR"), ("agree", None, "SUCCESS"),
                              ("idle", None, "ERROR"), ("timeout", None, None)]))
    assert (v["disagree"], v["flagged"], v["agree"], v["idle"], v["timeout"]) == (2, 1, 1, 1, 1)


def test_observe_and_trouble():
    sc = {"methods": {"check": [0], "other": []},
          "sites": [{"api": "render", "wrappers": ["strict_eq"], "kinds": {"dynamic_arg": []}}]}
    r = observe(_tx(eq=[(0, "ok")], validators=[("agree", None, "S")] * 3), sc)
    assert r["hosts"] == ["www.bbc.com"] and r["arg_hosts"] == ["www.bbc.com"] and r["ran_nondet"]
    assert not trouble(r)
    assert trouble(dict(r, rounds=2)) and trouble(dict(r, v_disagree=1)) and trouble(dict(r, v_timeout=1))
    assert observe(_tx(method="other"), sc) is None
    # an unknown method falls back to every site, and says so
    assert observe(_tx(method="nope"), sc)["method_known"] is False


def test_wilson_and_spearman():
    assert wilson(0, 0) == (None, None)
    lo, hi = wilson(50, 100)
    assert lo < 50 < hi and round(hi - lo) == 19
    rho, p = spearman([1, 2, 3, 4, 5, 6, 7, 8], [2, 4, 6, 8, 10, 12, 14, 16])
    assert rho == 1.0 and p < 0.01
    rho, p = spearman([1, 2, 3, 4, 5, 6], [3, 1, 2, 3, 1, 2])
    assert abs(rho) < 0.5 and p > 0.2


@pytest.mark.parametrize("obs,prov", [
    ({"hv": {"server": "cloudflare"}, "hp": ["cf-ray"]}, "Cloudflare"),
    ({"hv": {}, "hp": ["x-github-request-id", "x-fastly-request-id"]}, "Fastly"),
    ({"hv": {"server": "github.com"}, "hp": ["x-github-request-id"]}, "GitHub (own network)"),
    ({"hv": {"server": "nginx"}, "hp": ["x-amz-cf-id"]}, "Amazon CloudFront"),
    ({"hv": {"server": "Google Frontend"}, "hp": []}, "Google Cloud"),
    ({"hv": {"server": "mw-api-ext.eqiad.main"}, "hp": []}, "Wikimedia (own CDN)"),
    ({"hv": {"server": "nginx/1.2"}, "hp": []}, "origin server, no CDN seen"),
])
def test_provider_from_headers(obs, prov):
    assert provider_from(obs) == prov
