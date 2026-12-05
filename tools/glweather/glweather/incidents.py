"""Public provider status histories: direct fetch (Statuspage-style /api/v2/incidents.json and Google's
incidents.json) where the network allows, and normalisation of what was read into one incident list."""
import datetime as dt
import json
import os
import time
import urllib.request

from .ingest import DATA

STATUS = os.path.join(DATA, "status")
UA = "glkit-glweather/0.1 (research; clarke-validator-kit)"

# Statuspage-compatible JSON endpoints (and Google Cloud's own format). Second routes are RSS/Atom.
PAGES = [
    {"provider": "OpenAI", "maker": "OpenAI", "url": "https://status.openai.com/api/v2/incidents.json", "kind": "statuspage"},
    {"provider": "Anthropic", "maker": "Anthropic", "url": "https://status.claude.com/api/v2/incidents.json", "kind": "statuspage"},
    {"provider": "OpenRouter", "maker": "OpenRouter (gateway)", "url": "https://status.openrouter.ai/api/v2/incidents.json", "kind": "statuspage"},
    {"provider": "xAI", "maker": "xAI", "url": "https://status.x.ai/api/v2/incidents.json", "kind": "statuspage"},
    {"provider": "Mistral", "maker": "Mistral", "url": "https://status.mistral.ai/api/v2/incidents.json", "kind": "statuspage"},
    {"provider": "Google Cloud (Vertex AI / Gemini)", "maker": "Google", "url": "https://status.cloud.google.com/incidents.json", "kind": "google"},
]


def ts(s):
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_direct(gap=2.0, timeout=20):
    """Try every page once, politely; write each raw body to data/status/raw-<provider>-<date>.json."""
    os.makedirs(STATUS, exist_ok=True)
    log = []
    for p in PAGES:
        rec = {"provider": p["provider"], "url": p["url"], "fetched_at": iso(time.time())}
        try:
            req = urllib.request.Request(p["url"], headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
            name = "raw-%s-%s.json" % (p["provider"].split()[0].lower(), time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
            open(os.path.join(STATUS, name), "wb").write(body)
            rec.update(ok=True, file=name, bytes=len(body))
        except Exception as e:  # network policy, robots, 4xx: record and go on
            rec.update(ok=False, error="%s: %s" % (type(e).__name__, str(e)[:160]))
        log.append(rec)
        time.sleep(gap)
    json.dump(log, open(os.path.join(STATUS, "direct_fetch_log.json"), "w"), indent=1)
    return log


def from_raw(provider, maker, body, kind):
    d = json.loads(body)
    out = []
    if kind == "google":
        for i in d:
            out.append({"provider": provider, "maker": maker, "id": i.get("id"), "name": i.get("external_desc"),
                        "start": i.get("begin"), "end": i.get("end"), "source": "direct"})
    else:
        for i in d.get("incidents", []):
            out.append({"provider": provider, "maker": maker, "id": i.get("id"), "name": i.get("name"),
                        "start": i.get("started_at") or i.get("created_at"),
                        "end": i.get("resolved_at") or i.get("monitoring_at") or i.get("updated_at"), "source": "direct"})
    return out


def load_incidents(status_dir=STATUS):
    """All incidents read so far: from fetches.json (reader extracts) and any raw direct fetches. De-duplicated by
    (provider, id). Returns (incidents, coverage) where coverage says which providers were readable."""
    fx = json.load(open(os.path.join(status_dir, "fetches.json")))
    inc, cov = {}, {}
    for f in fx["fetches"]:
        c = cov.setdefault(f["provider"], {"maker": f["maker"], "readable_routes": [], "failed_routes": []})
        (c["readable_routes"] if f["ok"] else c["failed_routes"]).append(f["route"])
        for i in f.get("incidents_in_window_asked", []) if f["ok"] else []:
            start = i.get("impact_start") or i.get("started_at") or i.get("created_at") or i.get("pubDate")
            end = i.get("impact_end") or i.get("resolved_at") or i.get("pubDate")
            key = (f["provider"], i["id"])
            rec = inc.setdefault(key, {"provider": f["provider"], "maker": f["maker"], "id": i["id"], "name": i["name"],
                                       "start": start, "end": end, "seen_by": []})
            rec["seen_by"].append(f["route"])
    log = os.path.join(status_dir, "direct_fetch_log.json")
    if os.path.exists(log):
        kinds = {p["provider"]: p for p in PAGES}
        for r in json.load(open(log)):
            if r.get("ok"):
                p = kinds[r["provider"]]
                for i in from_raw(p["provider"], p["maker"], open(os.path.join(status_dir, r["file"]), "rb").read(), p["kind"]):
                    key = (i["provider"], i["id"])
                    rec = inc.setdefault(key, {**i, "seen_by": []})
                    rec["seen_by"].append("direct")
                cov.setdefault(r["provider"], {"maker": p["maker"], "readable_routes": [], "failed_routes": []})["readable_routes"].append("direct")
    out = sorted(inc.values(), key=lambda r: (r["start"] or "", r["provider"]))
    for r in out:
        r["start_ts"], r["end_ts"] = ts(r["start"]), ts(r["end"])
    return out, cov
