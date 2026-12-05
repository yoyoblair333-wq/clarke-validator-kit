"""Build dashboard/index.html: one static, self-contained page (inline CSS, JS and data; no external hosts).

    python -m glweather dashboard
"""
import datetime as dt
import html
import json
import os

from . import ingest as I

OUT = os.path.join(os.path.dirname(I.DATA), "dashboard", "index.html")


def _hb():
    p = os.path.join(I.DATA, "studionet", "heartbeat.json")
    if not os.path.exists(p):
        return None
    hb = json.load(open(p))
    seats = []
    rec = os.path.join(I.DATA, "studionet", "receipts.jsonl")
    beats = []
    if os.path.exists(rec):
        for ln in open(rec):
            r = json.loads(ln)
            if r["listed_for"].lower() == (hb.get("contract") or "").lower():
                beats.append(r)
    out = []
    for b in sorted(beats, key=lambda r: r["created_at"] or ""):
        c = {}
        for s in b["seats"]:
            c[s["vote"]] = c.get(s["vote"], 0) + 1
        out.append({"hash": b["hash"], "created_at": b["created_at"], "result": b["result"], "votes": c,
                    "seats": [{"family": s["family"], "gateway": s["gateway"], "vote": s["vote"]} for s in b["seats"]]})
    return {"contract": hb.get("contract"), "transactions": sum(1 for s in hb["steps"] if s.get("tx")), "beats": out}


def _refresh():
    p = os.path.join(I.DATA, "studionet", "fetch_log.jsonl")
    if not os.path.exists(p):
        return None
    log = [json.loads(l) for l in open(p) if l.strip()]
    vr = os.path.join(I.DATA, "verify_report.json")
    v = json.load(open(vr)) if os.path.exists(vr) else None
    raw = next((c for c in (v or {}).get("checks", []) if c["check"].startswith("raw re-read: votes")), None)
    return {"last": log[-1]["at"] if log else None, "addresses": len({e["address"] for e in log}),
            "transactions": sum(e.get("new", 0) for e in log), "raw_check": raw}


def build():
    S = json.load(open(os.path.join(I.DATA, "summary.json")))
    W = json.load(open(os.path.join(I.DATA, "weather.json")))
    V = json.load(open(os.path.join(I.DATA, "verify_report.json"))) if os.path.exists(os.path.join(I.DATA, "verify_report.json")) else None
    X = json.load(open(os.path.join(I.DATA, "atlas_verify_crosscheck.json"))) if os.path.exists(os.path.join(I.DATA, "atlas_verify_crosscheck.json")) else None
    payload = {"S": S, "W": W, "V": {"pass": V["pass"], "total": V["total"]} if V else None,
               "X": {"pass": X["checks_pass"], "total": X["checks_total"]} if X else None, "HB": _hb(), "R": _refresh(),
               "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
    data = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    page = TEMPLATE.replace("/*DATA*/", data)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write(page)
    return OUT


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>glweather - LLM provider weather for GenLayer studionet</title>
<style>
.viz-root{color-scheme:light;--surface-0:#f6f6f4;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;
 --hairline:#e4e4e2;--grid:#efefef;--s1:#257de0;--s2:#f47230;--s3:#00b894;--seq0:#efefef;--flag:#dc3c3d;--gap:#efefef;--accent:#191919}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--surface-0:#111111;
 --surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--hairline:#2e2e2e;--grid:#262626;--s1:#338ced;--s2:#e76624;
 --s3:#00a888;--seq0:#262626;--flag:#eb6263;--gap:#222222;--accent:#efefef}}
*{box-sizing:border-box}body{margin:0}
.viz-root{background:var(--surface-0);color:var(--text-primary);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;min-height:100vh}
main{max-width:1180px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:26px;line-height:1.2;margin:0 0 6px;letter-spacing:-.01em}h2{font-size:17px;margin:0 0 4px}p{margin:6px 0}
a{color:var(--s1)}.muted{color:var(--text-secondary)}.small{font-size:13px}.lead{font-size:16px;max-width:820px}
.card{background:var(--surface-1);border:1px solid var(--hairline);border-radius:12px;padding:18px;margin-top:16px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-top:16px}
.tile{background:var(--surface-1);border:1px solid var(--hairline);border-radius:12px;padding:14px 16px}
.tile .v{font-size:28px;font-weight:650;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.tile .k{font-size:13px;color:var(--text-secondary)}
.badge{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:1px 8px;border:1px solid var(--hairline)}
.seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--hairline);border-radius:999px;padding:3px;background:var(--surface-1)}
.seg button{font:inherit;font-size:13px;border:0;background:transparent;color:var(--text-secondary);padding:6px 12px;border-radius:999px;cursor:pointer}
.seg button[aria-pressed="true"]{background:var(--accent);color:var(--surface-1)}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:14px}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--hairline);vertical-align:top}
th{font-size:11.5px;font-weight:600;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.03em}
td.n{text-align:right;white-space:nowrap}
svg text{fill:var(--text-secondary);font-size:11px}svg .lbl{fill:var(--text-primary);font-size:12px}
.facets{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media (max-width:760px){.facets{grid-template-columns:1fr}}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--hairline);
 border-radius:8px;padding:8px 10px;font-size:12.5px;box-shadow:0 4px 14px rgba(0,0,0,.12);display:none;max-width:300px;z-index:9}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12.5px;color:var(--text-secondary);margin:6px 0}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-2px}
code{font:12.5px ui-monospace,Menlo,Consolas,monospace}
</style>
</head>
<body>
<div class="viz-root"><main>
<h1>LLM provider weather for GenLayer</h1>
<p class="lead">When GenLayer validators time out, get cancelled at early quorum or dissent, is it the model provider, the gateway, or GenLayer itself? This page tracks those three signals per model family and per gateway (GenLayer's LLM router vs OpenRouter) over time, flags anomalies with a calibrated detector, and joins every flagged period to the providers' public status histories.</p>
<p class="small muted" id="meta"></p>
<div class="tiles" id="tiles"></div>

<div class="card"><h2>Timeouts over time, all validators</h2>
<p class="small muted">Bars: timed-out seats per 15 minutes. Line: expected from each seated validator's own all-day rate. Red band: flagged by the detector (CUSUM or scan, family-wise false-alarm rate 5% on permuted data). Dots: rounds where two or more validators timed out together. The receipts hold no per-seat data between 05:15 and 18:30 UTC, so the day is shown as two panels.</p>
<div class="legend"><span><i style="background:var(--s1)"></i>observed timeouts</span><span><i style="background:var(--s2);height:3px"></i>expected</span><span><i style="background:var(--flag);opacity:.18"></i>flagged</span><span><i style="background:var(--text-primary);border-radius:50%"></i>cluster round (2+ timeouts)</span></div>
<div class="facets" id="primary"></div></div>

<div class="card"><h2>Weather map by model family and gateway</h2>
<p class="small muted">Each cell: observed / expected events in that 15-minute bin (expected from each validator's own all-day rate). Darker = more than usual. Outlined = flagged by that stream's own calibrated detector. Dissent depends on which contracts were running, so dissent flags that light up for every family at once describe the workload, not a provider.</p>
<div class="seg" id="evseg" role="group" aria-label="signal"></div>
<div class="tbl" id="heat" style="margin-top:10px"></div></div>

<div class="card"><h2>Router vs OpenRouter</h2><div class="tbl" id="gw"></div></div>
<div class="card"><h2>Detected clusters and published incidents</h2><div class="tbl" id="eps"></div>
<p class="small muted" style="margin-top:10px">Status pages read, with dates: <code>data/status/fetches.json</code>.</p><div class="tbl" id="cov"></div></div>
<div class="card"><h2>Pre-registered claims</h2><div class="tbl" id="claims"></div></div>
<div class="card"><h2>Live: refresh and heartbeat</h2><div id="live"></div></div>
<div class="card"><h2>Limitations and strongest counter-argument</h2><div id="lim"></div></div>
<p class="small muted" style="margin-top:18px">3books / ForeignRiches Capital, Clarke validator operator. Telegram @yoyofx333. Reproduce: <code>python3 reproduce.py</code> in <code>tools/glweather</code>. Data: studionet (chain 61999) only.</p>
</main></div>
<div id="tip"></div>
<script>
const D=/*DATA*/;
const S=D.S,W=D.W,$=id=>document.getElementById(id),esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const pct=x=>x==null?"-":(100*x).toFixed(1)+"%",hm=t=>new Date(t*1000).toISOString().slice(11,16);
const tip=$("tip");function showTip(e,h){tip.innerHTML=h;tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-310)+"px";tip.style.top=(e.clientY+14)+"px"}
function hideTip(){tip.style.display="none"}
$("meta").textContent=`Atlas window ${S.C2.study_window[0]} to ${S.C2.study_window[1]} · ${S.seats.toLocaleString()} validator seats · built ${D.built}`+(D.V?` · independent verifier ${D.V.pass}/${D.V.total} PASS`:"")+(D.X?` · atlas verifier ${D.X.pass}/${D.X.total} PASS`:"");
const C1=S.C1,C2=S.C2,C3=S.C3;
const tiles=[
 [`${C1.detected} of ${C1.cluster_rounds}`,`cluster rounds flagged (${pct(C1.detected_share)}; target 80%) - C1 ${C1.pass?"met":"not met"}`],
 [pct(C1.false_alarm.false_alarm_share),`false-alarm rate on ${C1.false_alarm.n_perm} permuted days (target <= 5%)`],
 [`${C2.within_15min_any_provider} of ${C2.detected_clusters}`,`flagged periods within 15 min of a published incident`],
 [`${C3.router_cancelled.glweather.or.toFixed(2)} / ${C3.claude_sonnet_timeouts.glweather.or.toFixed(1)}`,`router cancellation OR / claude-sonnet timeout OR - ${C3.pass?"identical to the atlas":"differs from the atlas"}`]];
$("tiles").innerHTML=tiles.map(([v,k])=>`<div class="tile"><div class="v">${esc(v)}</div><div class="k">${esc(k)}</div></div>`).join("");

// ---------------------------------------------------------------- primary facets
const P=W.primary,BIN=W.bin_seconds,t0=W.t0,nb=W.bins;
const runs=[];{let s=null;for(let b=0;b<nb;b++){const has=P.seats[b]>0;if(has&&s==null)s=b;if(!has&&s!=null){runs.push([s,b-1]);s=null}}if(s!=null)runs.push([s,nb-1])}
const ymax=Math.max(...P.observed,...P.expected,1);
$("primary").innerHTML=runs.map(([a,b])=>{
 const w=520,h=220,ml=34,mr=8,mt=10,mb=28,n=b-a+1,bw=(w-ml-mr)/n,y=v=>mt+(h-mt-mb)*(1-v/ymax);let g="";
 for(let k=0;k<=4;k++){const v=Math.round(ymax*k/4);g+=`<line x1="${ml}" x2="${w-mr}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${ml-6}" y="${y(v)+4}" text-anchor="end">${v}</text>`}
 for(let i=0;i<n;i++){const bb=a+i,x=ml+i*bw;
  if(P.flag[bb])g+=`<rect x="${x}" y="${mt}" width="${bw}" height="${h-mt-mb}" fill="var(--flag)" opacity=".14"/>`;
  const o=P.observed[bb];if(o>0)g+=`<path d="M${x+2},${y(0)} V${y(o)+3} q0,-3 3,-3 h${Math.max(bw-10,1)} q3,0 3,3 V${y(0)}Z" fill="var(--s1)"/>`;
  g+=`<rect x="${x}" y="${mt}" width="${bw}" height="${h-mt-mb}" fill="transparent" data-b="${bb}"/>`;
  if(i%2==0)g+=`<text x="${x+bw/2}" y="${h-10}" text-anchor="middle">${hm(t0+bb*BIN)}</text>`}
 let d="";for(let i=0;i<n;i++){const x=ml+i*bw+bw/2;d+=(i?"L":"M")+x+","+y(P.expected[a+i])}
 g+=`<path d="${d}" fill="none" stroke="var(--s2)" stroke-width="2"/>`;
 const cnt={};P.cluster_bins.forEach(c=>{if(c>=a&&c<=b){cnt[c]=(cnt[c]||0)+1;g+=`<circle cx="${ml+(c-a)*bw+bw/2}" cy="${mt+6+(cnt[c]-1)*10}" r="4" fill="var(--text-primary)" stroke="var(--surface-1)" stroke-width="2"/>`}});
 return `<svg viewBox="0 0 ${w} ${h}" width="100%" role="img" aria-label="Timeouts ${hm(t0+a*BIN)} to ${hm(t0+(b+1)*BIN)} UTC">${g}</svg>`}).join("");
$("primary").addEventListener("mousemove",e=>{const b=e.target.dataset&&e.target.dataset.b;if(b==null)return hideTip();
 showTip(e,`<b>${hm(t0+b*BIN)}-${hm(t0+(+b+1)*BIN)} UTC</b><br>${P.observed[b]} timeouts, ${P.expected[b].toFixed(2)} expected<br>${P.seats[b]} seats · CUSUM ${P.cusum[b]} (alarm at ${P.h_cusum.toFixed(2)})${P.flag[b]?"<br><b>flagged</b>":""}`)});
$("primary").addEventListener("mouseleave",hideTip);

// ---------------------------------------------------------------- heatmap
const dataBins=[];runs.forEach(([a,b])=>{for(let x=a;x<=b;x++)dataBins.push(x)});
let ev="timeout";const evs=[["timeout","Timeouts"],["idle","Cancelled at early quorum"],["disagree","Dissent"]];
function heat(){
 $("evseg").innerHTML=evs.map(([k,l])=>`<button aria-pressed="${k==ev}" data-k="${k}">${l}</button>`).join("");
 const rows=W.streams.filter(s=>s.event==ev).sort((a,b)=>(a.kind>b.kind?-1:a.kind<b.kind?1:a.value<b.value?-1:1));
 const cw=22,ch=22,ml=210,mt=8,w=ml+dataBins.length*cw+10,h=mt+rows.length*ch+34;let g="";
 rows.forEach((r,j)=>{const y=mt+j*ch;g+=`<text class="lbl" x="${ml-8}" y="${y+15}" text-anchor="end">${esc(r.value)}${r.kind=="gateway"?" (gateway)":""}</text>`;
  dataBins.forEach((b,i)=>{const x=ml+i*cw,o=r.observed[b],e=r.expected[b],n=r.n[b];let fill="var(--seq0)",op=1;
   if(n>0&&e>0){const q=Math.min(o/e,4)/4;fill=q<=0.25?"var(--seq0)":"var(--s1)";op=q<=0.25?1:Math.max(.25,q)}
   if(n==0)fill="var(--gap)";
   g+=`<rect x="${x+1}" y="${y+1}" width="${cw-2}" height="${ch-2}" rx="3" fill="${fill}" opacity="${op}" ${r.flag[b]?'stroke="var(--flag)" stroke-width="2"':""} data-j="${j}" data-b="${b}"/>`})});
 dataBins.forEach((b,i)=>{if(i%4==0)g+=`<text x="${ml+i*cw+2}" y="${h-14}">${hm(t0+b*BIN)}</text>`});
 const si=runs.length>1?runs[0][1]-runs[0][0]+1:-1;if(si>0)g+=`<line x1="${ml+si*cw}" x2="${ml+si*cw}" y1="${mt}" y2="${h-30}" stroke="var(--text-secondary)" stroke-dasharray="3 3"/>`;
 $("heat").innerHTML=`<svg viewBox="0 0 ${w} ${h}" width="${w}" role="img" aria-label="Weather map">${g}</svg>`;
 $("heat").onmousemove=e=>{const d=e.target.dataset;if(d.j==null)return hideTip();const r=rows[d.j],b=+d.b;
  showTip(e,`<b>${esc(r.value)}</b> · ${hm(t0+b*BIN)} UTC<br>${r.observed[b]} ${ev} of ${r.n[b]} seats, ${r.expected[b].toFixed(2)} expected${r.flag[b]?"<br><b>flagged</b>":""}<br>all day: ${r.events} of ${r.seats} (${pct(r.rate)})`)};
 $("heat").onmouseleave=hideTip;
 $("evseg").onclick=e=>{if(e.target.dataset.k){ev=e.target.dataset.k;heat()}}}
heat();

// ---------------------------------------------------------------- gateways
const gs=["llm-router","openrouter"],gst=k=>W.streams.filter(s=>s.kind=="gateway"&&s.event==k);
let gt=`<table><tr><th>Signal</th>${gs.map(g=>`<th class="n">${g}</th>`).join("")}<th>Within-round comparison</th></tr>`;
[["timeout","Timed out"],["idle","Cancelled at early quorum"],["disagree","Dissented (of answering seats)"]].forEach(([k,l])=>{
 const r=gst(k);gt+=`<tr><td>${l}</td>${gs.map(g=>{const x=r.find(s=>s.value==g);return `<td class="n">${x?`${x.events.toLocaleString()} of ${x.seats.toLocaleString()} (${pct(x.rate)})`:"-"}</td>`}).join("")}<td class="small">${k=="idle"?`router OR ${C3.router_cancelled.glweather.or.toFixed(2)} [${C3.router_cancelled.glweather.ci95.join(" to ")}], ${C3.router_cancelled.glweather.strata} rounds (atlas labels)`:""}</td></tr>`});
const cg=S.claude_sonnet_by_gateway,cr=S.claude_sonnet_router_vs_openrouter_same_round;
gt+=`<tr><td>claude-sonnet-5.5 timeouts</td>${gs.map(g=>`<td class="n">${cg[g].timeouts} of ${cg[g].seats} (${pct(cg[g].timeouts/cg[g].seats)})</td>`).join("")}<td class="small">router vs OpenRouter, same round: OR ${cr.or} [${cr.ci95.join(" to ")}], p = ${cr.p}, ${cr.strata} rounds</td></tr></table>`;
gt+=`<p class="small muted">Rates use each validator's own configured gateway (one per validator all day). The same model family times out through both gateways at similar rates, so its timeouts are not a router-only problem.</p>`;
$("gw").innerHTML=gt;

// ---------------------------------------------------------------- episodes + coverage
const fam=o=>Object.entries(o).map(([k,v])=>`${esc(k)} ${v}`).join(", ");
$("eps").innerHTML=`<table><tr><th>Flagged period (UTC)</th><th class="n">Timeouts / expected</th><th class="n">Cluster rounds</th><th>Timeouts by family</th><th>By gateway</th><th>Published incident within 15 min</th></tr>`+
 S.episodes.map(e=>`<tr><td>${e.start.slice(11,16)}-${e.end.slice(11,16)}</td><td class="n">${e.observed} / ${e.expected.toFixed(1)}</td><td class="n">${e.cluster_rounds}</td><td class="small">${fam(e.timeouts_by_family)}</td><td class="small">${fam(e.timeouts_by_gateway)}</td><td>${e.incidents_within_15min.length?esc(e.incidents_within_15min.join("; ")):"none"}</td></tr>`).join("")+`</table>`+
 `<p class="small">Incidents published during the study day: ${C2.incidents_in_study_window.length?C2.incidents_in_study_window.map(i=>`${esc(i.provider)}, ${esc(i.name)}, ${i.start.slice(11,16)}-${i.end.slice(11,16)} UTC (no validator seats were recorded at that time)`).join("; "):"none"}.</p>`;
$("cov").innerHTML=`<table><tr><th>Status page</th><th>Read by</th><th>Could not read</th></tr>`+Object.entries(C2.coverage).map(([p,c])=>`<tr><td>${esc(p)}</td><td class="small">${c.readable_routes.length?esc(c.readable_routes.join(", ")):"<b>none</b>"}</td><td class="small muted">${esc(c.failed_routes.join(", "))}</td></tr>`).join("")+`</table>`;

// ---------------------------------------------------------------- claims
const cl=[
 ["C1","Detector flags >= 80% of the atlas's 13 cluster rounds, false alarms <= 5% on within-validator permuted data",
  `${C1.detected} of ${C1.cluster_rounds} = ${pct(C1.detected_share)} [${pct(C1.detected_wilson95[0])} to ${pct(C1.detected_wilson95[1])}]; false alarms ${C1.false_alarm.replicates_with_any_alarm} of ${C1.false_alarm.n_perm} = ${pct(C1.false_alarm.false_alarm_share)} [${pct(C1.false_alarm_wilson95[0])} to ${pct(C1.false_alarm_wilson95[1])}]`,C1.pass?"met":`not met (detection ${pct(C1.detected_share)} < 80%)`],
 ["C2","Share of detected clusters within 15 min of a published provider incident; < 25% means GenLayer side",
  `${C2.within_15min_any_provider} of ${C2.detected_clusters} [${pct(C2.share_any_wilson95[0])} to ${pct(C2.share_any_wilson95[1])}]`,C2.share_lt_25pct?"< 25%: not explained by any published incident on the pages read":">= 25%"],
 ["C3","Reproduce the atlas's router OR 2.08 and claude-sonnet-5.5 OR 13.2 exactly",
  `router ${C3.router_cancelled.glweather.or} (${C3.router_cancelled.glweather.exposed.join("/")} vs ${C3.router_cancelled.glweather.unexposed.join("/")}); claude-sonnet ${C3.claude_sonnet_timeouts.glweather.or} (${C3.claude_sonnet_timeouts.glweather.exposed.join("/")} vs ${C3.claude_sonnet_timeouts.glweather.unexposed.join("/")})`,C3.pass?"met: identical margins and OR":"not met"]];
$("claims").innerHTML=`<table><tr><th>ID</th><th>Pre-registered claim</th><th>Observed (n, 95% CI)</th><th>Verdict</th></tr>`+cl.map(r=>`<tr><td><b>${r[0]}</b></td><td>${esc(r[1])}</td><td class="small">${esc(r[2])}</td><td>${esc(r[3])}</td></tr>`).join("")+`</table>`+
 `<p class="small muted">Controls: unflagged bins O/E = ${S.controls.quiet_unflagged_bins.ratio} (${S.controls.quiet_unflagged_bins.observed} vs ${S.controls.quiet_unflagged_bins.expected}); flagged bins O/E = ${S.controls.flagged_bins.ratio}; on permuted days the detector flagged on average ${C1.null_cluster_rounds_flagged.mean} of the 13 cluster rounds (max ${C1.null_cluster_rounds_flagged.max}).</p>`;

// ---------------------------------------------------------------- live
let lv="";
if(D.R)lv+=`<p>Last read-only refresh: ${esc(D.R.last)} · ${D.R.addresses} addresses listed · ${D.R.transactions.toLocaleString()} transactions stored.${D.R.raw_check?` Re-read from the raw receipts with a separate parser: ${D.R.raw_check.recomputed.toLocaleString()} of ${D.R.raw_check.reported.toLocaleString()} matched seats carry the same vote as the atlas.`:""}</p>`;
if(D.HB){lv+=`<p>Heartbeat contract <code>${esc(D.HB.contract)}</code> (fixed prompt, strict equality; ${D.HB.transactions} of 24 transactions used).</p><table><tr><th>Beat (UTC)</th><th>Result</th><th>Seats</th></tr>`+
 D.HB.beats.map(b=>`<tr><td>${esc((b.created_at||"").slice(0,19))}</td><td class="small">${esc(b.result||"(deploy)")}</td><td class="small">${b.seats.map(s=>`${esc(s.family||"?")} via ${esc(s.gateway||"?")}: ${esc(s.vote)}`).join("; ")}</td></tr>`).join("")+`</table>`}
$("live").innerHTML=lv||"<p class='muted'>No refresh yet.</p>";

$("lim").innerHTML=`<ul>
<li><b>Strongest counter-argument to the GenLayer-side attribution.</b> Status pages under-report: degraded latency that never becomes a published incident would look exactly like this. The evening storm is ${fam(S.episodes[S.episodes.length-1].timeouts_by_family)} timeouts, and claude-sonnet-5.5 times out through OpenRouter as well as through the router, which points at the model's response time (or GenLayer's own per-call time limit, which both gateways share) rather than at the router alone. "GenLayer side" here means "not explained by any incident on the pages that could be read".</li>
<li><b>Coverage.</b> OpenRouter and xAI status histories could not be read at all; Mistral's only once. The one incident published during the day (Mistral, 10:17-10:32 UTC) fell in the 05:15-18:30 gap with no validator seats, so it could not have matched anything.</li>
<li><b>C1 ${C1.pass?"met":"missed"} its target.</b> ${C1.detected} of ${C1.cluster_rounds} cluster rounds (${pct(C1.detected_share)}, 95% CI ${pct(C1.detected_wilson95[0])} to ${pct(C1.detected_wilson95[1])}). The misses (${C1.missed.map(m=>m.time.slice(11,16)).sort().join(", ")} UTC) are isolated pairs of timeouts in otherwise normal periods; a detector on 15-minute bins does not see a single round.</li>
<li><b>Few flagged periods.</b> C2 rests on n = ${C2.detected_clusters}; its interval runs from ${pct(C2.share_any_wilson95[0])} to ${pct(C2.share_any_wilson95[1])}.</li>
<li><b>One day, one network.</b> Studionet only, one UTC day; nothing here is about Bradbury or Clarke.</li>
<li><b>Dissent is workload.</b> Dissent flags appear for almost every family in the same bins; they track which contracts ran, not provider health.</li></ul>`;
</script>
</body>
</html>
"""


if __name__ == "__main__":
    print(build())
