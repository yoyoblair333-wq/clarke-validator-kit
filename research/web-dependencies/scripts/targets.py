"""The endpoints the live probe reads: the most-used hosts of the static and observed maps, each with
one URL of the shape contracts actually use (from the corpus), fetched the way most contracts fetch it
(GET for APIs, the browser renderer for pages).

Chosen to be polite: public, unauthenticated, read-only endpoints; identifiers are GenLayer's own
repositories, posts and handles or well-known public records. Left out on purpose:
    opendata.aemet.es        needs an API key in the URL
    www.linkedin.com         its terms forbid automated access to member profiles
    storage.yandexcloud.net, *.vercel.app, *.github.io and other tenant hosts: one project's own storage
"""

CID = "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG"   # the IPFS project's own readme directory
TWEET = "https://x.com/GenLayer/status/2033575658165867008"

TARGETS = [
    # host, spec, what contracts use it for
    ("api.github.com", {"u": "https://api.github.com/repos/genlayerlabs/genvm", "m": "GET"}, "repository and commit facts"),
    ("raw.githubusercontent.com", {"u": "https://raw.githubusercontent.com/genlayerlabs/genvm/main/README.md", "m": "GET"}, "files in repositories"),
    ("www.bbc.com", {"u": "https://www.bbc.com/sport/football/scores-fixtures", "m": "RENDER"}, "sports results, news"),
    ("en.wikipedia.org", {"u": "https://en.wikipedia.org/w/api.php?action=query&format=json&prop=revisions&rvprop=content&rvslots=main&titles=Bitcoin", "m": "GET"}, "articles and current events"),
    ("api.coingecko.com", {"u": "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd", "m": "GET"}, "crypto prices"),
    ("github.com", {"u": "https://github.com/genlayerlabs", "m": "GET"}, "profiles, pull requests"),
    ("eth.blockscout.com", {"u": "https://eth.blockscout.com/api/v2/main-page/blocks", "m": "GET"}, "Ethereum blocks and contracts"),
    ("x.com", {"u": TWEET, "m": "RENDER"}, "posts"),
    ("medium.com", {"u": "https://medium.com/cdn-cgi/trace", "m": "RENDER"}, "a clock reading (Cloudflare trace)"),
    ("api.coinbase.com", {"u": "https://api.coinbase.com/v2/prices/ETH-USD/spot", "m": "GET"}, "spot prices"),
    ("cloudflare.com", {"u": "https://cloudflare.com/cdn-cgi/trace", "m": "RENDER"}, "a clock reading (Cloudflare trace)"),
    ("www.digitalocean.com", {"u": "https://www.digitalocean.com/cdn-cgi/trace", "m": "RENDER"}, "a clock reading (Cloudflare trace)"),
    ("lodestar-mainnet.chainsafe.io", {"u": "https://lodestar-mainnet.chainsafe.io/eth/v1/beacon/headers/head", "m": "RENDER"}, "a clock reading (beacon head)"),
    ("ethereum-beacon-api.publicnode.com", {"u": "https://ethereum-beacon-api.publicnode.com/eth/v1/beacon/headers/head", "m": "RENDER"}, "a clock reading (beacon head)"),
    ("hermes.pyth.network", {"u": "https://hermes.pyth.network/v2/updates/price/latest?ids[]=0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43&parsed=true", "m": "GET"}, "oracle prices"),
    ("ipfs.io", {"u": "https://ipfs.io/ipfs/" + CID, "m": "GET"}, "content-addressed files"),
    ("publish.twitter.com", {"u": "https://publish.twitter.com/oembed?omit_script=1&dnt=1&url=" + TWEET, "m": "GET"}, "post text via oEmbed"),
    ("studio.genlayer.com", {"u": "https://studio.genlayer.com/api", "m": "POST", "b": '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}'}, "Studio's own JSON-RPC"),
    ("api.open-meteo.com", {"u": "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true", "m": "GET"}, "weather"),
    ("api.osv.dev", {"u": "https://api.osv.dev/v1/vulns/GHSA-jfh8-c2jp-5v3q", "m": "GET"}, "vulnerability records"),
    ("web.archive.org", {"u": "https://web.archive.org/cdx/search/cdx?url=genlayer.com&to=2024&limit=3&output=json", "m": "GET"}, "archived captures"),
    ("api.coinpaprika.com", {"u": "https://api.coinpaprika.com/v1/tickers/btc-bitcoin", "m": "GET"}, "crypto prices"),
    ("httpbin.org", {"u": "https://httpbin.org/get", "m": "GET"}, "test echo"),
    ("unavatar.io", {"u": "https://unavatar.io/x/genlayer", "m": "GET"}, "avatars"),
    ("api.warpcast.com", {"u": "https://api.warpcast.com/v2/user-by-username?username=farcaster", "m": "GET"}, "Farcaster profiles"),
    ("earthquake.usgs.gov", {"u": "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&eventid=us7000pn9s", "m": "GET"}, "earthquake events"),
    ("docs.genlayer.com", {"u": "https://docs.genlayer.com/", "m": "RENDER"}, "GenLayer documentation"),
    ("cloudflare-ipfs.com", {"u": "https://cloudflare-ipfs.com/ipfs/" + CID, "m": "GET"}, "content-addressed files"),
    ("gateway.pinata.cloud", {"u": "https://gateway.pinata.cloud/ipfs/" + CID, "m": "GET"}, "content-addressed files"),
    ("w3s.link", {"u": "https://w3s.link/ipfs/" + CID, "m": "GET"}, "content-addressed files"),
    # observed in fewer contracts, probed only by observe()
    ("publish.x.com", {"u": "https://publish.x.com/oembed?omit_script=1&dnt=1&url=" + TWEET, "m": "GET"}, "post text via oEmbed"),
    ("api.gopluslabs.io", {"u": "https://api.gopluslabs.io/api/v1/token_security/1?contract_addresses=0xdac17f958d2ee523a2206206994597c13d831ec7", "m": "GET"}, "token security"),
    ("www.reuters.com", {"u": "https://www.reuters.com/world/", "m": "RENDER"}, "news"),
    ("arxiv.org", {"u": "https://arxiv.org/abs/1706.03762", "m": "GET"}, "papers"),
    ("www.gdacs.org", {"u": "https://www.gdacs.org/gdacsapi/api/events/geteventdata?eventtype=EQ&eventid=1474477", "m": "GET"}, "disaster alerts"),
    ("zenodo.org", {"u": "https://zenodo.org/api/records/7348585", "m": "GET"}, "research records"),
]

AGREE_N = 30          # the first 30 also get a per-endpoint agreement transaction
