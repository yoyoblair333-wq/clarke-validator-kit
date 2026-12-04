# { "Depends": "py-genlayer:test" }
"""Synthetic contract for the extractor tests. https://docs.example-in-docstring.org/ must not count."""
from genlayer import *
import json

PRICE_API = "https://api.coingecko.com/api/v3/simple/price?ids={}&vs_currencies=usd"
MIRRORS = ["https://ipfs.io/ipfs/", "https://w3s.link/ipfs/"]
FEEDS = {"btc": "https://api.coinbase.com/v2/prices/BTC-USD/spot", "eth": "https://api.kraken.com/0/public/Ticker?pair=ETHUSD"}
web = gl.nondet.web


def _fetch(url):
    return gl.nondet.web.get(url).body


def _status_url(repo: str) -> str:
    return f"https://api.github.com/repos/{repo}/status"


class Sample(gl.Contract):
    base: str
    evidence: TreeMap[str, str]

    def __init__(self, base: str):
        self.base = base
        self.mode = "https://en.wikipedia.org/wiki/Main_Page"

    @gl.public.write
    def price(self, coin: str) -> None:
        def leader():
            return _fetch(PRICE_API.format(coin))
        gl.eq_principle.strict_eq(leader)

    @gl.public.write
    def from_caller(self, url: str) -> None:
        def leader():
            return gl.nondet.web.render(url, mode="text")
        gl.eq_principle.prompt_comparative(leader, "same facts")

    @gl.public.write
    def from_storage(self, key: str) -> None:
        def leader():
            return gl.nondet.web.get(self.base + "/v1/" + key).body
        gl.vm.run_nondet_unsafe(leader, lambda r: True)

    @gl.public.write
    def mirrors(self, cid: str) -> None:
        def leader():
            for m in MIRRORS:
                try:
                    return gl.nondet.web.get(m + cid).body
                except Exception:
                    pass
        gl.eq_principle.strict_eq(leader)

    @gl.public.write
    def feeds(self) -> None:
        def leader():
            return [web.get(u).body for u in FEEDS.values()]
        gl.eq_principle.strict_eq(leader)

    @gl.public.write
    def wildcard(self, sub: str) -> None:
        def leader():
            return gl.nondet.web.get.lazy(f"https://{sub}.blockscout.com/api/v2/stats").get().body
        gl.eq_principle.strict_eq(leader)

    @gl.public.write
    def helper_return(self, repo: str) -> None:
        def leader():
            return gl.nondet.web.request(_status_url(repo), method="GET").body
        gl.eq_principle.strict_eq(leader)

    @gl.public.write
    def legacy(self) -> None:
        def leader():
            return gl.get_webpage(self.mode, mode="text")
        gl.eq_principle.strict_eq(leader)

    @gl.public.write
    def post_rpc(self) -> None:
        def leader():
            return gl.nondet.web.post("https://studio.genlayer.com/api", body="{}").body
        gl.eq_principle.strict_eq(leader)

    @gl.public.view
    def not_web(self, d: str) -> str:
        cfg = {"a": "b"}
        return cfg.get(d, "")
