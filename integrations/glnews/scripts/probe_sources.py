#!/usr/bin/env python3
"""
Which event sources can a GenVM contract on studionet read without an API key?

    python scripts/probe_sources.py            deploy probe/source_probe.py once, then capture every
                                               batch in SOURCES that is not done yet
    python scripts/probe_sources.py status

Each batch is one studionet transaction: the leader fetches up to 6 URLs with a plain GET (the way
glnews fetches) and returns status, size, digest and the compressed body. The bodies are written to
tests/payloads/<name>.gz so the parsers are tested on exactly the bytes GenVM received; the
transaction log goes to docs/live/probe.json. Resumable; at most 6 transactions in all.

Throw-away key outside the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json), role
"glnews-probe", never printed. Paced: one transaction at a time, receipts polled every 6 s,
backoff on JSON-RPC -32029 (studionet's shared 300 requests/minute limit).
"""
import base64
import gzip
import hashlib
import json
import os
import sys
import time
import zlib
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "docs", "live", "probe.json")
PAY = os.path.join(ROOT, "tests", "payloads")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")

HN = ("https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=story&hitsPerPage=60"
      "&numericFilters=created_at_i%3E{a},created_at_i%3C{b}&attributesToRetrieve=title,url,created_at_i"
      "&attributesToHighlight=none")
WIKI = ("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&prop=revisions"
        "&rvprop=content&rvslots=main&titles={t}")
GDELT = ("https://api.gdeltproject.org/api/v2/doc/doc?query={q}&mode=artlist&format=json&maxrecords=75"
         "&sort=datedesc&startdatetime={a}&enddatetime={b}")


def wiki_days(days):
    return WIKI.format(t="%7C".join("Portal:Current_events/" + d.replace(" ", "_") for d in days))


# name -> URL. Batches of up to 6, one transaction each.
SOURCES = [
    [   # A: archives that can answer for a past window
        ("hn_ftx_2022-11", HN.format(q="FTX", a=1667865600, b=1668297600)),
        ("hn_aave_2023-03", HN.format(q="Aave", a=1678665600, b=1678838400)),
        ("wiki_ce_2022-11-08_12", wiki_days(["2022 November 8", "2022 November 9", "2022 November 10",
                                             "2022 November 11", "2022 November 12"])),
        ("defillama_hacks", "https://api.llama.fi/hacks"),
        ("gdelt_ftx_2022-11", GDELT.format(q="FTX", a="20221108000000", b="20221113000000")),
        ("gdelt_exploit_recent", GDELT.format(q="crypto%20exploit", a="20261125000000", b="20261202000000")),
    ],
    [   # B: official status pages (Atlassian Statuspage JSON) and an official forum
        ("status_coinbase", "https://status.coinbase.com/api/v2/incidents.json"),
        ("status_kraken", "https://status.kraken.com/api/v2/incidents.json"),
        ("status_circle", "https://status.circle.com/api/v2/incidents.json"),
        ("status_gemini", "https://status.gemini.com/api/v2/incidents.json"),
        ("status_paxos", "https://status.paxos.com/api/v2/incidents.json"),
        ("forum_aave_search", "https://governance.aave.com/search.json?q=exploit%20after%3A2023-03-12%20before%3A2023-03-16"),
    ],
    [   # C: news RSS and fetchable stand-ins for X
        ("rss_coindesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
        ("rss_cointelegraph", "https://cointelegraph.com/rss"),
        ("rss_decrypt", "https://decrypt.co/feed"),
        ("rss_theblock", "https://www.theblock.co/rss.xml"),
        ("bsky_search", "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=exploit&limit=25"),
        ("reddit_search", "https://www.reddit.com/r/CryptoCurrency/search.json?q=FTX&restrict_sr=1&limit=25"),
    ],
]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=10):
    delay = 8
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if i == tries - 1:
                raise
            limited = "-32029" in msg or "rate" in msg.lower() or "429" in msg
            print("  retry%s: %s" % (" (rate limited)" if limited else "", msg[:100]), flush=True)
            time.sleep(delay * (3 if limited else 1))
            delay = min(delay * 2, 60)


def client(role):
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        keys[role] = Account.create().key.hex()
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        json.dump(keys, open(KEYS, "w"))
        os.chmod(KEYS, 0o600)
    acct = create_account(keys[role])
    c = create_client(chain=studionet, account=acct)
    try:
        c.fund_account(acct.address, 10 ** 20)
    except Exception as e:
        print("fund:", str(e)[:80])
    return c


def load():
    return json.load(open(LOG)) if os.path.exists(LOG) else {"network": "studionet", "steps": []}


def save(d):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    json.dump(d, open(LOG + ".tmp", "w"), indent=1)
    os.replace(LOG + ".tmp", LOG)


def summary(r):
    cd = r.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    out = {"result": str(r.get("result_name") or r.get("result"))}
    votes = cd.get("votes")
    if isinstance(votes, dict):
        out["votes"] = sorted(str(v) for v in votes.values())
    out["rounds"] = len(cd.get("round_data") or []) or None
    ret = None
    if isinstance(leader, dict):
        out["execution"] = str(leader.get("execution_result"))
        res = leader.get("result")
        if isinstance(res, dict) and isinstance(res.get("raw"), str):
            ret = decode_str(res["raw"])
    out["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    return out, ret


def decode_str(raw_b64):
    """A leader receipt's raw result: one result-code byte (0 = return), then GenLayer calldata
    for a str (tag/length as a ULEB128 varint), then UTF-8."""
    b = base64.b64decode(raw_b64)
    if not b or b[0] != 0:
        return None
    i, shift, v = 1, 0, 0
    while True:
        x = b[i]
        v |= (x & 0x7F) << shift
        i += 1
        shift += 7
        if not x & 0x80:
            break
    n = v >> 3
    return b[i:i + n].decode("utf-8")


def refresh(d, c):
    """Re-read the receipts of captures already sent (no new transactions) and rewrite payloads."""
    for st in d["steps"]:
        if not st["name"].startswith("capture_") or any(e.get("status") for e in st["endpoints"]):
            continue
        k = "ABCDEFG".index(st["name"][-1])
        _, ret = summary(dict(retry(lambda: c.get_transaction(transaction_hash=st["tx"]))))
        st["endpoints"] = unpack(SOURCES[k], ret)
    save(d)


def unpack(batch, ret):
    got = json.loads(ret) if isinstance(ret, str) else []
    per = []
    for (nm, url), g in zip(batch, got if len(got) == len(batch) else [{}] * len(batch)):
        row = {"name": nm, "url": url, "status": g.get("st"), "bytes": g.get("n"), "sha16": g.get("sha"),
               "content_type": g.get("ct"), "error": g.get("err")}
        if g.get("z"):
            body = zlib.decompress(base64.b64decode(g["z"]))
            with open(os.path.join(PAY, nm + ".gz"), "wb") as f:
                f.write(gzip.compress(body, compresslevel=9, mtime=0))
            row["captured_bytes"] = len(body)
        per.append(row)
        print("  %-24s %s %s %s" % (nm, row["status"], row["bytes"], (row["error"] or "")[:80]), flush=True)
    return per


def wait(c, h):
    return dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                              interval=6000, retries=150)))


def main():
    d = load()
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        print(json.dumps([(s["name"], s.get("result")) for s in d["steps"]], indent=1))
        return
    c = client("glnews-probe")
    os.makedirs(PAY, exist_ok=True)
    refresh(d, c)
    if not d.get("contract"):
        src = open(os.path.join(ROOT, "probe", "source_probe.py")).read()
        h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        s, _ = summary(wait(c, h))
        d["contract"] = s["address"]
        d["steps"].append({"name": "deploy", "tx": h, "at": now(), "source_sha256": hashlib.sha256(src.encode()).hexdigest(), **s})
        save(d)
        print("deployed", d["contract"], s["result"])
    os.makedirs(PAY, exist_ok=True)
    for k, batch in enumerate(SOURCES):
        name = "capture_%s" % "ABCDEFG"[k]
        if any(s["name"] == name for s in d["steps"]):
            continue
        urls = [u for _, u in batch]
        t0 = time.time()
        h = retry(lambda: c.write_contract(address=d["contract"], function_name="capture",
                                           args=[name, json.dumps(urls)], fees=c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        s, ret = summary(wait(c, h))
        per = unpack(batch, ret)
        d["steps"].append({"name": name, "tx": h, "at": now(), "seconds": round(time.time() - t0, 1),
                           "endpoints": per, **s})
        save(d)
        print(name, s["result"], s.get("votes"), flush=True)


if __name__ == "__main__":
    main()
