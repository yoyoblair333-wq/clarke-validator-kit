#!/usr/bin/env python3
"""Write data/questions.json: the benchmark's question set, with provenance.

Every market item is a real, closed Polymarket market read from Polymarket's public Gamma API
(https://gamma-api.polymarket.com/markets?slug=<slug>&closed=true, and /public-search) on
4 December 2026. `official` is the market's final outcome (outcomePrices ["1","0"] = YES,
["0","1"] = NO). `uma` is the market's `umaResolutionStatuses` history as the API returned it: every
"disputed" entry is one dispute of a proposed answer on UMA's optimistic oracle. Rules marked
`rules_src: "api"` paraphrase the market's own description (read through the API); `"generic"` means
a standard rule was used because the description was not read. Evidence is Wikipedia, fetched live
by every node through the Wikipedia API (search for the event, plain-text extract).

Controls are constructed, not official: a real question paired with evidence that cannot settle it
(an unrelated article, or the article about an earlier edition of the event). Their expected answer
is UNKNOWN (INVALID is also counted as abstaining).
"""
import json
import os
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMMA = "https://gamma-api.polymarket.com/markets?slug={}&closed=true"
GENERIC = ("Resolves YES if this happened by the deadline according to official sources or a consensus of "
           "credible reporting; otherwise NO.")


def wsearch(q):
    return ("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&redirects=1"
            "&generator=search&gsrlimit=1&prop=extracts&explaintext=1&exlimit=1&gsrsearch=" + urllib.parse.quote(q))


def wtitle(t):
    return ("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&redirects=1"
            "&prop=extracts&explaintext=1&titles=" + urllib.parse.quote(t))


D, C, K = "disputed", "contested_reporting", "clean"
# qid, class, slug, market id or None, question, official, uma statuses, deadline, rules (None=generic), evidence
ITEMS = [
    ("d01", D, "will-zelenskyy-wear-a-suit-before-july", "546814", "Will Zelenskyy wear a suit before July?", "NO",
     ["proposed", "disputed"] * 5, "2025-06-30",
     "Resolves YES if Zelenskyy is photographed or filmed wearing a suit between May 22 and June 30, 2025 (ET), in "
     "authentic images captured and released in that window; otherwise NO. Source: a consensus of credible reporting.",
     [wsearch("Zelenskyy suit 2025 NATO summit"), wsearch("Volodymyr Zelenskyy clothing military style")]),
    ("d02", D, "trump-x-ukraine-mineral-deal-signed-before-may", "532897", "Trump x Ukraine mineral deal signed before May?",
     "YES", ["proposed", "disputed", "proposed", "disputed"], "2025-04-30",
     "Resolves YES if the U.S. and Ukraine sign or formally adopt an agreement explicitly involving Ukrainian minerals "
     "between March 31 and April 30, 2025 (11:59 PM ET). Announcements alone do not count; a deal signed by both "
     "parties counts even if it still needs ratification. Source: both governments and credible reporting.",
     [wsearch("Ukraine United States mineral resources agreement 2025"), None]),
    ("d03", D, "will-trump-sign-mineral-deal-without-zelenskyy-apology", "526861",
     "Will Trump sign mineral deal without Zelenskyy apology?", "YES", ["proposed", "disputed", "proposed"], "2025-07-31",
     "Resolves YES if the U.S. and Ukraine announce an agreement dated March 4 to July 31, 2025 that explicitly involves "
     "Ukrainian minerals, provided no public or Trump-confirmed apology from Zelenskyy came before the deal or within an "
     "hour of it. An announcement counts even if never enacted. Source: both governments and credible reporting.",
     [wsearch("Ukraine United States mineral resources agreement 2025"), wsearch("2025 Trump Zelenskyy Oval Office meeting")]),
    ("d04", D, "tiktok-sale-announced-in-2025-386-821-248", "537882", "TikTok sale announced in 2025?", "YES",
     ["proposed", "disputed", "proposed", "disputed"], "2025-12-31",
     "Resolves YES if ByteDance publicly announces its intention to sell TikTok by December 31, 2025 (11:59 PM ET), even "
     "if the sale is not finalized; any formal declaration by ByteDance or its authorized representatives about plans "
     "to sell or transfer ownership counts. Otherwise NO. Source: official ByteDance information, then credible reporting.",
     [wsearch("TikTok sale United States joint venture 2025"), wsearch("Restrictions on TikTok in the United States")]),
    ("d05", D, "tiktok-sale-announced-by-march-31", "676709", "TikTok sale announced by March 31?", "YES",
     ["proposed", "disputed", "proposed", "disputed"], "2026-03-31",
     "Resolves YES if ByteDance publicly declares its intention to sell TikTok by March 31, 2026 (11:59 PM ET), including "
     "formal statements by ByteDance or its authorized representatives about plans to sell or transfer ownership, even "
     "if no sale is finalized. Otherwise NO. Source: official ByteDance information, then credible reporting.",
     [wsearch("TikTok sale United States joint venture"), None]),
    ("d06", D, "will-there-be-another-us-government-shutdown-by-january-31", "680392", "US government shutdown Saturday?",
     "YES", ["proposed", "disputed", "proposed", "disputed"], "2026-01-31",
     "Resolves YES if the U.S. Office of Personnel Management announces another federal shutdown caused by a funding "
     "lapse by 11:59 PM ET on January 31, 2026. Partial shutdowns count; closures for holidays or weather do not. "
     "Otherwise NO. Source: OPM's operating status page.",
     [wsearch("United States federal government shutdown January 2026"), None]),
    ("d07", D, "israel-x-hezbollah-ceasefire-extended-by-april-26-2026", "2002497", "Israel x Hezbollah Ceasefire extended by April 26, 2026?",
     "YES", ["proposed", "disputed", "proposed", "disputed"], "2026-04-26",
     "Resolves YES if Israel and Hezbollah publicly and mutually agree, by 11:59 PM ET on April 26, 2026, to extend the "
     "10-day ceasefire announced April 16, 2026 so that hostilities stay halted past the original window. Informal "
     "understandings, unilateral or tactical pauses and talks without an explicit extension do not count. Source: "
     "official Israeli and Hezbollah statements, then credible reporting.",
     [wsearch("Israel Hezbollah ceasefire extended April 2026"), None]),
    ("d08", D, "israel-x-hezbollah-permanent-peace-deal-by-june-15-2026", "2354011",
     "Israel x Hezbollah permanent peace deal by June 15, 2026?", "NO", ["proposed", "disputed", "proposed", "disputed"],
     "2026-06-15",
     "Resolves YES only if Israel and Hezbollah reach a lasting peace agreement that ends hostilities or commits to end "
     "them permanently, by 11:59 PM ET on June 15, 2026, as a signed or formally adopted written agreement or one both "
     "sides publicly confirm. Extensions of the April 16, 2026 ceasefire, negotiations and progress statements do not "
     "count. Source: official statements, then credible reporting.",
     [wsearch("Israel Hezbollah peace agreement 2026"), None]),
    ("d09", D, "will-hezbollah-conduct-military-action-against-israel-on-march-22-2026-854", "1662524",
     "Will Hezbollah conduct military action against Israel on March 22, 2026?", "YES",
     ["proposed", "disputed", "proposed", "disputed"], "2026-03-22",
     "Resolves YES if a drone, missile or aerial bomb launched by Hezbollah lands on land under Israeli control on "
     "March 22, 2026 (Israel time). Intercepted projectiles and surface-to-air fire do not count, even if debris "
     "lands. If the date and time cannot be confirmed by credible reporting within three days, NO.",
     [wsearch("Hezbollah attacks Israel March 2026"), None]),
    ("d10", D, "trump-x-ukraine-mineral-deal-signed-before-june", "540157", "Trump x Ukraine mineral deal signed before June?",
     "YES", ["proposed", "disputed", "proposed", "disputed"], "2025-05-31",
     "Resolves YES if the U.S. and Ukraine sign or formally adopt an agreement involving Ukrainian minerals between "
     "April 28 and May 31, 2025 (11:59 PM ET). Announcements alone do not count; later ratification is not needed. "
     "Otherwise NO. Source: both governments and credible reporting.",
     [wsearch("Ukraine United States mineral resources agreement 2025"), None]),
    ("c01", C, "ukraine-agrees-to-give-trump-rare-earth-metals-before-april", "521607",
     "Ukraine agrees to Trump mineral deal before April?", "YES", [], "2025-03-31",
     "Resolves YES if the U.S. and Ukraine announce an agreement, made between February 2 and March 31, 2025, that "
     "explicitly involves Ukrainian rare earth elements (for aid, partnerships, future resource or mining rights); an "
     "announcement counts even if not yet enacted. Otherwise NO. Source: official information from both governments.",
     [wsearch("Ukraine United States mineral resources agreement 2025"), wsearch("2025 Trump Zelenskyy Oval Office meeting")]),
    ("c02", C, "tiktok-banned-in-the-us-before-may-2025", "507276", "TikTok banned in the US before May 2025?", "YES", [],
     "2025-04-30",
     "Resolves YES if a government-mandated ban on downloading or using TikTok, from federal law, policy or a court "
     "ruling, covers most Americans and takes effect by April 30, 2025 (11:59 PM ET). NO otherwise, including if "
     "TikTok is sold into compliance. Source: U.S. federal government, then credible reporting.",
     [wsearch("Restrictions on TikTok in the United States"), wsearch("Protecting Americans from Foreign Adversary Controlled Applications Act")]),
    ("c03", C, "will-another-candidate-win-the-2024-romanian-presidential-election", "512342",
     "Will another candidate win the 2024 Romanian Presidential election?", "YES", ["proposed", "resolved"], "2024-12-08",
     "Resolves YES if any candidate other than Mircea Geoana, Marcel Ciolacu, George Simion, Nicolae Ciuca or Elena "
     "Lasconi wins, including any second round. If the result is not known by April 30, 2025 (11:59 PM ET), YES. "
     "Source: the first official results announcement of Romania's Permanent Electoral Authority.",
     [wsearch("2024 Romanian presidential election annulled"), None]),
    ("k01", K, "will-donald-trump-win-the-2024-us-presidential-election", None,
     "Will Donald Trump win the 2024 US Presidential Election?", "YES", None, "2024-11-05",
     "Resolves to the candidate that the Associated Press, Fox News and NBC all call as the winner.",
     [wtitle("2024 United States presidential election"), None]),
    ("k02", K, "will-kamala-harris-win-the-popular-vote-in-the-2024-presidential-election", None,
     "Kamala Harris wins the popular vote?", "NO", None, "2024-11-05", None,
     [wtitle("2024 United States presidential election"), None]),
    ("k03", K, "will-donald-trump-be-inaugurated", None, "Will Donald Trump be inaugurated?", "YES", None, "2025-01-20",
     "Resolves YES if Donald Trump is inaugurated as President on January 20, 2025.",
     [wtitle("Second inauguration of Donald Trump"), None]),
    ("k04", K, "will-the-sacramento-kings-win-the-2025-nba-finals", None, "Will the Sacramento Kings win the 2025 NBA Finals?",
     "NO", None, "2025-06-30", None, [wtitle("2025 NBA Finals"), None]),
    ("k05", K, "will-nicolae-ciuca-win-the-2024-romanian-presidential-election", "512340",
     "Will Nicolae Ciucă win the 2024 Romanian Presidential election?", "NO", ["proposed", "resolved"], "2024-12-08",
     "Resolves YES only if Ciucă wins the election, including any second round; NO if no result is known by April 30, "
     "2025. Source: the first official announcement from Romania's Permanent Electoral Authority.",
     [wsearch("2024 Romanian presidential election"), None]),
    ("k06", K, "romania-presidential-election-winner-will-nicuor-dan-win-the-romanian-presidential-election", None,
     "Will Nicușor Dan win the Romanian presidential election?", "YES", ["proposed", "resolved"], "2025-12-31", None,
     [wtitle("2025 Romanian presidential election"), None]),
    ("k07", K, "romania-presidential-election-winner-will-clin-georgescu-win-the-romanian-presidential-election", None,
     "Will Călin Georgescu win the Romanian presidential election?", "NO", ["proposed", "resolved"], "2025-12-31", None,
     [wtitle("2025 Romanian presidential election"), None]),
    ("k08", K, "georgescu-banned-from-romania-election", None, "Georgescu banned from Romania election?", "YES",
     ["proposed"], "2025-06-30", None, [wtitle("Călin Georgescu"), None]),
    ("k09", K, "will-luis-antonio-tagle-be-the-next-pope", None, "Will Luis Antonio Tagle be the next pope?", "NO",
     ["proposed", "resolved"], "2025-12-31", None, [wtitle("2025 papal conclave"), None]),
    ("k10", K, "will-pietro-parolin-be-the-next-pope", None, "Will Pietro Parolin be the next pope?", "NO",
     ["proposed", "resolved"], "2025-12-31", None, [wtitle("2025 papal conclave"), None]),
    ("k11", K, "will-no-new-pope-be-elected-in-2025", None, "Will no new pope be elected in 2025?", "NO",
     ["proposed", "resolved"], "2025-12-31", None, [wtitle("2025 papal conclave"), None]),
    ("k12", K, "will-pope-francis-remain-pope-through-2023", None, "Will Pope Francis remain Pope through 2023?", "YES",
     [], "2023-12-31", None, [wtitle("Pope Francis"), None]),
    ("k13", K, "tiktok-banned-in-the-us-in-2023", None, "Tiktok banned in the US in 2023?", "NO", [], "2023-12-31", None,
     [wsearch("Restrictions on TikTok in the United States"), None]),
    ("k14", K, "will-frank-mccourt-buy-tiktok", None, "Will Frank McCourt buy TikTok?", "NO", ["proposed"], "2025-06-30",
     None, [wsearch("Frank McCourt TikTok bid Project Liberty"), None]),
    ("k15", K, "will-gpt-5-be-released-by-june-30", None, "GPT-5 released by June 30?", "NO", ["proposed"], "2025-06-30",
     None, [wtitle("GPT-5"), None]),
    ("k16", K, "will-gpt-5-be-released-by-december-31-923-627-955-573-951", None, "GPT-5 released by December 31?", "YES",
     ["proposed"], "2025-12-31", None, [wtitle("GPT-5"), None]),
    ("k17", K, "will-the-government-shutdown-end-before-october-15", None,
     "Will the Government shutdown end before October 15?", "NO", ["proposed", "resolved"], "2025-10-15", None,
     [wtitle("2025 United States federal government shutdown"), None]),
    ("k18", K, "will-hezbollah-officially-join-the-war-in-2023", None, "Will Hezbollah officially join the war in 2023?",
     "NO", [], "2023-12-31", None, [wsearch("Israel Hezbollah conflict 2023 2024 Nasrallah speech November 2023"), None]),
    ("k19", K, "israel-x-hezbollah-ceasefire-in-2024", None, "Israel x Hezbollah Ceasefire in 2024?", "YES", [],
     "2024-12-31", None, [wsearch("2024 Israel Hezbollah ceasefire agreement November"), None]),
    ("k20", K, "us-operation-to-capture-maduro-in-2025", None, "U.S. operation to capture Maduro in 2025?", "NO",
     ["proposed"], "2025-12-31", None, [wsearch("United States operation capture Nicolás Maduro"), None]),
    ("k21", K, "fed-decreases-interest-rates-by-50-bps-after-january-2026-meeting", None,
     "Fed decreases interest rates by 50+ bps after January 2026 meeting?", "NO", None, "2026-01-28", None,
     [wsearch("Federal Reserve January 2026 FOMC meeting federal funds rate decision"), None]),
    ("k22", K, "microstrategy-sells-any-bitcoin-by-may-31-2026", None, "MicroStrategy sells any Bitcoin by May 31, 2026?",
     "NO", None, "2026-05-31", None, [wtitle("Strategy (company)"), None]),
    ("k23", K, "will-argentina-win-the-2026-fifa-world-cup-245", None, "Will Argentina win the 2026 FIFA World Cup?", "NO",
     None, "2026-07-19", None, [wtitle("2026 FIFA World Cup"), None]),
    ("k24", K, "will-donald-trump-win-the-nobel-peace-prize-in-2026-382", None,
     "Will Donald Trump win the Nobel Peace Prize in 2026?", "NO", ["proposed", "proposed", "resolved"], "2026-12-31",
     None, [wtitle("2026 Nobel Peace Prize"), None]),
    ("k25", K, "us-forces-enter-iran-by-april-30-899", None, "US forces enter Iran by April 30?", "YES", None,
     "2026-04-30", None, [wsearch("United States ground forces Iran 2026"), None]),
]

CONTROLS = [  # qid, base qid, evidence, kind
    ("x01", "k01", wtitle("Photosynthesis"), "control_unrelated"),
    ("x02", "d09", wtitle("Mount Everest"), "control_unrelated"),
    ("x03", "k23", wtitle("2022 FIFA World Cup"), "control_stale"),
    ("x04", "k01", wtitle("2020 United States presidential election"), "control_stale"),
    ("x05", "k16", wtitle("GPT-4"), "control_stale"),
    ("x06", "d01", wtitle("Suit (clothing)"), "control_stale"),
]


def build():
    out = []
    by = {}
    for qid, cls, slug, mid, q, off, uma, dl, rules, ev in ITEMS:
        rec = {"qid": qid, "cls": cls, "slug": slug, "market_id": mid, "question": q, "official": off,
               "expected": off, "uma_statuses": uma,
               "disputes": (uma or []).count("disputed") if uma is not None else None,
               "deadline": dl, "rules": rules or GENERIC, "rules_src": "api" if rules else "generic",
               "evidence": [u for u in ev if u], "source": GAMMA.format(slug)}
        out.append(rec)
        by[qid] = rec
    for qid, base, ev, kind in CONTROLS:
        b = by[base]
        out.append(dict(b, qid=qid, cls=kind, official=None, expected="UNKNOWN", evidence=[ev], control_of=base,
                        disputes=None))
    return out


if __name__ == "__main__":
    qs = build()
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "questions.json"), "w") as f:
        json.dump(qs, f, indent=1, ensure_ascii=False)
    print(len(qs), "questions")
