"""Build data/sources.json: the pinned per-market source list, from
  data/inputs/pmr_questions.json   (byte copy of research/prediction-market-resolution/data/questions.json)
  data/candidates.json             (Wikipedia title candidates, fixed before the probe)
  data/probe/probe_result.json     (which titles exist, redirects, wikibase_item)
  WIKINEWS_QUERY / ESPN below      (fixed with the list; GDELT and the Wikipedia REST API were dropped by the probe)
Deterministic; python -m gms.sources.
"""
import hashlib
import json
import os
import urllib.parse as up

from . import DATA
from .lib import gms

WIKINEWS_QUERY = {
    "d01": "Zelenskyy suit", "d02": "Ukraine minerals deal United States", "d03": "Ukraine minerals deal United States",
    "d04": "TikTok sale", "d05": "TikTok sale", "d06": "government shutdown 2026",
    "d07": "Israel Hezbollah ceasefire 2026", "d08": "Israel Hezbollah ceasefire 2026", "d09": "Hezbollah Israel 2026",
    "d10": "Ukraine minerals deal United States", "c01": "Ukraine minerals deal United States",
    "c02": "TikTok ban United States", "c03": "Romania presidential election 2024",
    "k01": "United States presidential election 2024", "k02": "United States presidential election 2024",
    "k03": "Trump inauguration 2025", "k04": "NBA Finals 2025", "k05": "Romania presidential election 2024",
    "k06": "Romania presidential election 2025", "k07": "Romania presidential election 2025", "k08": "Georgescu",
    "k09": "conclave 2025 pope", "k10": "conclave 2025 pope", "k11": "conclave 2025 pope", "k12": "Pope Francis 2023",
    "k13": "TikTok ban United States", "k14": "McCourt TikTok", "k15": "GPT-5", "k16": "GPT-5",
    "k17": "government shutdown 2025", "k18": "Hezbollah Israel 2023", "k19": "Israel Hezbollah ceasefire 2024",
    "k20": "Maduro", "k21": "Federal Reserve interest rate 2026", "k22": "MicroStrategy bitcoin",
    "k23": "FIFA World Cup 2026 final", "k24": "Nobel Peace Prize 2026", "k25": "Iran United States 2026",
}
ESPN = {  # glsports' ESPN scoreboard URL form; the deciding game's US date
    "k04": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20250622",
    "k23": "https://site.api.espn.com/apis/site/v2/sports/soccer/fifa.world/scoreboard?dates=20260719",
}


def _q(**kw):
    return up.urlencode(kw, quote_via=up.quote, safe="|")


def asof(prefix, title, cutoff):
    return prefix + _q(action="query", format="json", formatversion="2", prop="revisions",
                       rvprop="ids|timestamp|content", rvslots="main", rvlimit="1", rvdir="older",
                       rvstart=cutoff, titles=title)


def wikinews(query):
    return gms.GMS_PREFIX["wikinews"] + _q(action="query", format="json", formatversion="2", generator="search",
                                           gsrsearch=query, gsrnamespace="0", gsrlimit="8", prop="revisions",
                                           rvprop="timestamp|content", rvslots="main")


def titles_from_probe():
    res = json.load(open(os.path.join(DATA, "probe", "probe_result.json")))
    body = json.loads(res[0]["head"])
    q = body["query"]
    redirect = {r["from"]: r["to"] for r in q.get("redirects", [])}
    norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
    pages = {p["title"]: p for p in q["pages"]}
    return redirect, norm, pages


def build():
    qs = [x for x in json.load(open(os.path.join(DATA, "inputs", "pmr_questions.json")))
          if x["cls"] in ("disputed", "contested_reporting", "clean")]
    cands = json.load(open(os.path.join(DATA, "candidates.json")))["candidates"]
    redirect, norm, pages = titles_from_probe()
    out = {}
    for m in qs:
        qid = m["qid"]
        cutoff = gms.gms_cutoff(m["deadline"])
        chosen = None
        for t in cands[qid]:
            t2 = redirect.get(norm.get(t, t), norm.get(t, t))
            p = pages.get(t2)
            if p and not p.get("missing"):
                chosen = {"candidate": t, "title": t2, "qid_wikidata": (p.get("pageprops") or {}).get("wikibase_item")}
                break
        src = [{"ch": "wikipedia", "url": asof(gms.GMS_PREFIX["wikipedia"], chosen["title"], cutoff)}]
        if chosen["qid_wikidata"]:
            src.append({"ch": "wikidata", "url": asof(gms.GMS_PREFIX["wikidata"], chosen["qid_wikidata"], cutoff)})
        src.append({"ch": "wikinews", "url": wikinews(WIKINEWS_QUERY[qid])})
        if qid in ESPN:
            src.append({"ch": "espn", "url": ESPN[qid]})
        gms.gms_check_sources(src, cutoff)
        out[qid] = {"cls": m["cls"], "official": m["official"], "question": m["question"], "rules": m["rules"],
                    "deadline": m["deadline"], "cutoff": cutoff, "wikipedia": chosen, "sources": src}
    doc = {"note": "Pinned per-market evidence channels for glmultisource (see data/prereg.json). Channels "
                   "dropped by the source probe: GDELT DOC 2.0 API (HTTP 429 in both probes), Wikipedia REST "
                   "API (current content only; no revision as of the cutoff).",
           "inputs_sha256": {
               "data/inputs/pmr_questions.json": hashlib.sha256(open(os.path.join(DATA, "inputs", "pmr_questions.json"), "rb").read()).hexdigest(),
               "data/candidates.json": hashlib.sha256(open(os.path.join(DATA, "candidates.json"), "rb").read()).hexdigest(),
               "data/probe/probe_result.json": hashlib.sha256(open(os.path.join(DATA, "probe", "probe_result.json"), "rb").read()).hexdigest()},
           "markets": out}
    with open(os.path.join(DATA, "sources.json"), "w") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False, sort_keys=True)
    return doc


if __name__ == "__main__":
    d = build()
    for k, v in sorted(d["markets"].items()):
        print(k, v["cutoff"], v["wikipedia"]["title"], [s["ch"] for s in v["sources"]])
