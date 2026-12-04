"""Host names -> the units this study counts: registrable domain, operator, and what may be published.

* registrable domain: the host's name under its public suffix (api.coingecko.com -> coingecko.com),
  from the Public Suffix List bundled with tldextract (offline, no download).
* tenant platforms: hosts under a PSL *private* suffix (alice.github.io, x.vercel.app,
  bucket.s3.amazonaws.com) belong to one tenant of a hosting platform. They are collapsed to
  "*.github.io" etc.: a tenant's name can name a person, and the platform is the shared dependency.
* placeholders: example.com, *.invalid, *.test, localhost and IP addresses are not real dependencies.
* operator: the organisation behind a domain, for the domains this study names (curated below; an
  inference from public knowledge, labelled as such in the README).
"""
import ipaddress
import re

import tldextract

_EXT = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True, cache_dir=None)

PLACEHOLDER_DOMAINS = {"example.com", "example.org", "example.net", "localhost"}
# PSL private suffixes that are one company's own service rather than a tenant platform
SERVICE_SUFFIXES = {"githubusercontent.com"}
PLACEHOLDER_TLDS = (".invalid", ".test", ".example", ".localhost", ".local", ".internal")

# Registrable domain (or collapsed tenant platform) -> operator. Public knowledge; see README "Limits".
OPERATORS = {
    "genlayer.foundation": "GenLayer", "paste.rs": "paste.rs", "github.com": "GitHub", "githubusercontent.com": "GitHub", "*.github.io": "GitHub", "githubassets.com": "GitHub",
    "twitter.com": "X", "x.com": "X", "fxtwitter.com": "FxTwitter (X mirror)", "vxtwitter.com": "vxTwitter (X mirror)",
    "fixupx.com": "FxTwitter (X mirror)",
    "wikipedia.org": "Wikimedia", "wikimedia.org": "Wikimedia", "wikidata.org": "Wikimedia",
    "coingecko.com": "CoinGecko", "coinpaprika.com": "Coinpaprika", "binance.vision": "Binance", "binance.com": "Binance",
    "blockscout.com": "Blockscout", "genlayer.com": "GenLayer", "genlayerlabs.com": "GenLayer",
    "bbc.com": "BBC", "bbc.co.uk": "BBC", "cloudflare.com": "Cloudflare", "*.workers.dev": "Cloudflare",
    "*.pages.dev": "Cloudflare", "cloudflare-ipfs.com": "Cloudflare", "digitalocean.com": "DigitalOcean",
    "medium.com": "Medium", "publicnode.com": "PublicNode (Allnodes)", "chainsafe.io": "ChainSafe",
    "osv.dev": "Google (OSV)", "aemet.es": "AEMET (Spain)", "archive.org": "Internet Archive",
    "open-meteo.com": "Open-Meteo", "ipfs.io": "IPFS Foundation / Protocol Labs", "arxiv.org": "arXiv (Cornell)",
    "linkedin.com": "LinkedIn (Microsoft)", "warpcast.com": "Farcaster", "unavatar.io": "unavatar",
    "usgs.gov": "US Geological Survey", "drpc.org": "dRPC", "duckduckgo.com": "DuckDuckGo", "asksurf.ai": "Surf",
    "pinata.cloud": "Pinata", "storyapis.com": "Story Protocol", "w3s.link": "Storacha (web3.storage)",
    "bsky.app": "Bluesky", "wttr.in": "wttr.in", "aviationstack.com": "aviationstack (apilayer)",
    "nasa.gov": "NASA", "gopluslabs.io": "GoPlus", "api-sports.io": "API-Sports", "worldtimeapi.org": "worldtimeapi",
    "stockanalysis.com": "Stock Analysis", "nasdaq.com": "Nasdaq", "etherscan.io": "Etherscan", "reuters.com": "Reuters",
    "*.vercel.app": "Vercel", "gdacs.org": "GDACS (EU JRC / UN)", "npmjs.org": "npm (GitHub)", "httpbin.org": "httpbin",
    "google.com": "Google", "googleapis.com": "Google", "figshare.com": "Figshare", "zenodo.org": "Zenodo (CERN)",
    "pypi.org": "PyPI (PSF)", "*.s3.amazonaws.com": "Amazon Web Services", "amazonaws.com": "Amazon Web Services",
    "nih.gov": "US National Institutes of Health", "ebi.ac.uk": "EMBL-EBI", "reddit.com": "Reddit",
    "youtube.com": "Google", "coinbase.com": "Coinbase", "kraken.com": "Kraken", "frankfurter.app": "Frankfurter",
    "exchangerate-api.com": "ExchangeRate-API", "er-api.com": "ExchangeRate-API", "openweathermap.org": "OpenWeather",
    "*.netlify.app": "Netlify", "*.onrender.com": "Render", "*.herokuapp.com": "Heroku (Salesforce)",
    "*.firebaseapp.com": "Google (Firebase)", "*.web.app": "Google (Firebase)", "*.ngrok-free.app": "ngrok",
    "*.ngrok.io": "ngrok", "*.railway.app": "Railway", "*.replit.app": "Replit", "*.trycloudflare.com": "Cloudflare",
    "*.blogspot.com": "Google (Blogger)", "*.substack.com": "Substack", "substack.com": "Substack",
    "w3.org": "W3C", "espn.com": "ESPN", "polymarket.com": "Polymarket", "hacker-news.firebaseio.com": "Y Combinator",
    "*.firebaseio.com": "Google (Firebase)", "ycombinator.com": "Y Combinator", "kalshi.com": "Kalshi",
    "dexscreener.com": "DEX Screener", "defillama.com": "DefiLlama", "llama.fi": "DefiLlama",
    "cryptocompare.com": "CryptoCompare", "coincap.io": "CoinCap", "chain.link": "Chainlink", "pyth.network": "Pyth",
    "openlibrary.org": "Internet Archive", "jsonplaceholder.typicode.com": "Typicode", "typicode.com": "Typicode",
    "nytimes.com": "The New York Times", "cnn.com": "CNN", "theguardian.com": "The Guardian", "apnews.com": "AP",
    "sec.gov": "US SEC", "federalregister.gov": "US Federal Register", "weather.gov": "US National Weather Service",
    "noaa.gov": "NOAA", "ecb.europa.eu": "European Central Bank", "europa.eu": "European Union",
    "crossref.org": "Crossref", "doi.org": "DOI Foundation", "ncbi.nlm.nih.gov": "US National Institutes of Health",
    "imdb.com": "IMDb (Amazon)", "themoviedb.org": "TMDB", "tvmaze.com": "TVmaze", "openai.com": "OpenAI",
    "huggingface.co": "Hugging Face", "gitlab.com": "GitLab", "bitbucket.org": "Atlassian",
    "jsdelivr.net": "jsDelivr", "unpkg.com": "unpkg", "cloudflare-eth.com": "Cloudflare", "infura.io": "Infura (Consensys)",
    "alchemy.com": "Alchemy", "ankr.com": "Ankr", "llamarpc.com": "LlamaNodes", "thirdweb.com": "thirdweb",
    "base.org": "Base (Coinbase)", "optimism.io": "Optimism", "arbitrum.io": "Arbitrum (Offchain Labs)",
    "sepolia.org": "Ethereum community", "ethereum.org": "Ethereum Foundation", "rpc.org": "rpc.org",
    "nitter.net": "Nitter (X mirror)", "nitter.poast.org": "Nitter (X mirror)", "poast.org": "Nitter (X mirror)",
    "instagram.com": "Meta", "facebook.com": "Meta", "threads.net": "Meta", "tiktok.com": "TikTok",
    "discord.com": "Discord", "telegram.org": "Telegram", "t.me": "Telegram",
}


def is_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def registrable(host):
    """Registrable domain of a host, '*.<platform suffix>' for tenant hosts, 'placeholder' or 'ip-address'."""
    h = (host or "").lower().strip().rstrip(".")
    if h.startswith("*."):
        h = "x" + h[1:]                    # wildcard: judge by its constant suffix
    if not h:
        return "placeholder"
    if is_ip(h):
        return "ip-address"
    if h in PLACEHOLDER_DOMAINS or h.endswith(PLACEHOLDER_TLDS) or any(h.endswith("." + d) for d in PLACEHOLDER_DOMAINS):
        return "placeholder"
    r = _EXT(h)
    if not r.suffix:
        return "placeholder"
    if r.suffix in SERVICE_SUFFIXES:
        return r.suffix
    if r.is_private and r.domain:
        return "*." + r.suffix
    return r.top_domain_under_public_suffix or h


def is_real(domain):
    return domain not in ("placeholder", "ip-address")


def operator(domain):
    return OPERATORS.get(domain)


def host_label(host):
    """A host as it may be published: tenant hosts collapse to their platform."""
    d = registrable(host)
    if d.startswith("*."):
        return d
    return (host or "").lower().rstrip(".")


_URL_IN_TEXT = re.compile(r"https?://([A-Za-z0-9.-]+)(?::\d+)?(?:[/?#][^\s'\"<>]*)?", re.I)
_BARE_HOST = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$", re.I)


def hosts_in_text(text, bare=False):
    """Host names of http(s) URLs in a string; with bare=True also a string that is only a host name."""
    out = {m.group(1).lower().rstrip(".") for m in _URL_IN_TEXT.finditer(text or "")}
    if bare and text and _BARE_HOST.match(text.strip()):
        t = text.strip().lower()
        r = _EXT(t)
        if r.suffix and r.domain:
            out.add(t)
    return {h for h in out if "." in h or is_ip(h)}
