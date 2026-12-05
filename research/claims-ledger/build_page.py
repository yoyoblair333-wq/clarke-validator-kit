#!/usr/bin/env python3
"""Write index.html: a single offline page to browse ledger.json.

Standard library only. The ledger is embedded in the page; nothing is loaded
from the network. Open index.html in any browser.
"""
import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GenLayer research claims ledger</title>
<style>
:root { --fg:#1d1d1f; --muted:#6b6b70; --line:#e3e3e6; --bg:#fff; --ok:#1f7a44; --warn:#9a6700; --bad:#b3261e; --pend:#5b4bb7; --chip:#f3f3f5; }
@media (prefers-color-scheme: dark) { :root { --fg:#ececef; --muted:#a0a0a8; --line:#33343a; --bg:#151518; --chip:#24252b; --ok:#5fc88a; --warn:#e3b341; --bad:#f28b82; --pend:#b3a6ff; } }
body { font: 14px/1.45 system-ui, -apple-system, Segoe UI, Roboto, sans-serif; color: var(--fg); background: var(--bg); margin: 0; }
header { padding: 20px 24px 8px; }
h1 { font-size: 20px; margin: 0 0 4px; }
.sub { color: var(--muted); }
.stats { display: flex; flex-wrap: wrap; gap: 10px; margin: 14px 0 6px; }
.stat { border: 1px solid var(--line); border-radius: 8px; padding: 8px 12px; min-width: 110px; }
.stat b { display: block; font-size: 18px; }
.controls { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 24px 12px; position: sticky; top: 0; background: var(--bg); border-bottom: 1px solid var(--line); }
input, select { font: inherit; color: inherit; background: var(--bg); border: 1px solid var(--line); border-radius: 6px; padding: 6px 8px; }
input[type=search] { min-width: 260px; flex: 1; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: 7px 10px; border-bottom: 1px solid var(--line); }
th { font-weight: 600; color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .03em; }
td.q { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; max-width: 520px; }
.badge { display: inline-block; border-radius: 10px; padding: 1px 8px; font-size: 12px; background: var(--chip); white-space: nowrap; }
.checked { color: var(--ok); } .not_reproduced { color: var(--bad); } .not_run { color: var(--warn); } .pending { color: var(--pend); } .unchecked { color: var(--muted); }
.id { font-family: ui-monospace, monospace; font-size: 12px; }
details summary { cursor: pointer; color: var(--muted); }
a { color: inherit; }
.wrap { padding: 0 24px 40px; overflow-x: auto; }
.small { font-size: 12px; color: var(--muted); }
</style>
</head>
<body>
<header>
<h1>GenLayer research claims ledger</h1>
<div class="sub">Every labelled statement, assumption sentence and printed result number in Whitepaper v2 and Parts 1&ndash;4 (genlayerlabs/research @ 9ffae92), with where each has been independently checked. Page numbers are PDF page indices.</div>
<div class="stats" id="stats"></div>
</header>
<div class="controls">
<input type="search" id="q" placeholder="Search text, label or ID (e.g. Theorem C.6, i.i.d., 0.0671)">
<select id="paper"><option value="">All papers</option></select>
<select id="type"><option value="">All types</option></select>
<select id="status"><option value="">All check statuses</option></select>
<select id="tag"><option value="">Any tag</option></select>
</div>
<div class="wrap">
<div class="small" id="count"></div>
<table>
<thead><tr><th>ID</th><th>Page</th><th>Type</th><th>Statement (quoted)</th><th>Depends on</th><th>Check</th></tr></thead>
<tbody id="rows"></tbody>
</table>
</div>
<script id="ledger-data" type="application/json">__DATA__</script>
<script>
(function () {
  var L = JSON.parse(document.getElementById('ledger-data').textContent);
  var C = L.claims;
  var byId = {}; C.forEach(function (c) { byId[c.id] = c; });
  function uniq(f) { var s = {}; C.forEach(function (c) { [].concat(f(c)).forEach(function (v) { if (v) s[v] = (s[v] || 0) + 1; }); }); return s; }
  function fill(id, counts) { var el = document.getElementById(id); Object.keys(counts).sort().forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = k + ' (' + counts[k] + ')'; el.appendChild(o); }); }
  fill('paper', uniq(function (c) { return c.paper; }));
  fill('type', uniq(function (c) { return c.type; }));
  fill('status', uniq(function (c) { return c.check_status; }));
  fill('tag', uniq(function (c) { return c.tags; }));
  var st = uniq(function (c) { return c.check_status; });
  var stats = [['Claims', C.length], ['Checked', st.checked || 0], ['Not reproduced', st.not_reproduced || 0], ['Pending', st.pending || 0], ['Not run', st.not_run || 0], ['Unchecked', st.unchecked || 0]];
  document.getElementById('stats').innerHTML = stats.map(function (s) { return '<div class="stat"><b>' + s[1] + '</b>' + s[0] + '</div>'; }).join('');
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (ch) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[ch]; }); }
  function link(k) { return 'https://github.com/' + k.repo + '/blob/' + k.commit + '/' + k.path; }
  function render() {
    var q = document.getElementById('q').value.toLowerCase();
    var p = document.getElementById('paper').value, t = document.getElementById('type').value;
    var s = document.getElementById('status').value, g = document.getElementById('tag').value;
    var out = [], n = 0;
    C.forEach(function (c) {
      if (p && c.paper !== p) return; if (t && c.type !== t) return; if (s && c.check_status !== s) return;
      if (g && c.tags.indexOf(g) < 0) return;
      if (q) { var hay = (c.id + ' ' + (c.kind_label || '') + ' ' + (c.title || '') + ' ' + c.quote + ' ' + c.tags.join(' ')).toLowerCase(); if (hay.indexOf(q) < 0) return; }
      n++; if (n > 600) return;
      var deps = c.depends_on.map(function (d) { return '<span class="id">' + esc(d) + '</span>'; }).join('<br>');
      if (c.refers_to.length) deps += (deps ? '<br>' : '') + '<span class="small">refers to: ' + c.refers_to.map(esc).join(', ') + '</span>';
      var chk = '<span class="badge ' + c.check_status + '">' + c.check_status.replace('_', ' ') + '</span>';
      if (c.checks.length) chk += '<details><summary>' + c.checks.length + ' link' + (c.checks.length > 1 ? 's' : '') + '</summary>' + c.checks.map(function (k) { return '<div class="small"><a href="' + esc(link(k)) + '">' + esc(k.path.split('/')[1]) + ' @ ' + esc(k.commit.slice(0, 7)) + '</a> &middot; ' + esc(k.target) + ' &middot; ' + esc(k.verdict.replace(/_/g, ' ')) + '<br>' + esc(k.note) + '</div>'; }).join('') + '</details>';
      var head = c.kind_label ? '<b>' + esc(c.kind_label) + '</b>' + (c.title ? ' (' + esc(c.title) + ')' : '') + '<br>' : (c.value ? '<b>' + esc(c.value) + '</b><br>' : '');
      out.push('<tr><td class="id">' + esc(c.id) + '</td><td>' + c.anchor.page + '<div class="small">line ' + c.anchor.line + '</div></td><td>' + esc(c.type.replace('_', ' ')) + (c.paper_support === 'proof_in_paper' ? '<div class="small">proof in paper</div>' : '') + (c.tags.length ? '<div class="small">' + c.tags.map(esc).join(', ') + '</div>' : '') + '</td><td class="q">' + head + esc(c.quote) + '<div class="small">' + esc(c.anchor.section || '') + '</div></td><td>' + deps + '</td><td>' + chk + '</td></tr>');
    });
    document.getElementById('rows').innerHTML = out.join('');
    document.getElementById('count').textContent = n + ' matching' + (n > 600 ? ' (first 600 shown; narrow the filters)' : '');
  }
  ['q', 'paper', 'type', 'status', 'tag'].forEach(function (id) { document.getElementById(id).addEventListener('input', render); });
  render();
})();
</script>
</body>
</html>
"""


def main():
    ledger = json.load(open(os.path.join(HERE, "ledger.json"), encoding="utf-8"))
    data = json.dumps(ledger, ensure_ascii=False).replace("</", "<\\/")
    with open(os.path.join(HERE, "index.html"), "w", encoding="utf-8") as f:
        f.write(PAGE.replace("__DATA__", data))
    print("index.html written")


if __name__ == "__main__":
    main()
