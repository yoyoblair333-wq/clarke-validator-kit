#!/usr/bin/env python3
"""Re-derive every number in README.md and RESULTS.md from the raw records in data/. Standard library only, offline.

    python3 -I verify.py

Shares no code with scripts/. Recomputes the per-cell tables, H1-H3, the negative controls, the admission and
autodetection checks and the sizing table from data/*.jsonl, compares them with data/results.json and with the
figures quoted in the prose, and checks the pre-registration hashes, the frozen inputs, MANIFEST.sha256, the
word scan and (if a GenVM release is named in GENVM_RELEASE) the release's own version string. Without that
release the live check prints SKIP and the rest still runs.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, 'data')
OK = []
MIB = 1 << 20
GIB = 1 << 30


def check(name, cond, **kw):
	OK.append(bool(cond))
	print('[%s] %s%s' % ('PASS' if cond else 'FAIL', name, (': ' + ', '.join('%s=%s' % kv for kv in kw.items())) if kw else ''))


def rb(*p):
	with open(os.path.join(HERE, *p), 'rb') as f:
		return f.read()


def sha(b):
	return hashlib.sha256(b).hexdigest()


def jl(name):
	p = os.path.join(D, name)
	return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def med(xs):
	xs = sorted(xs)
	n = len(xs)
	return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def q95(xs):
	xs = sorted(xs)
	return xs[max(0, math.ceil(0.95 * len(xs)) - 1)]


plan = json.loads(rb('prereg', 'plan.json'))
R = json.loads(rb('data', 'results.json'))
readme = rb('README.md').decode()
results_md = rb('RESULTS.md').decode()
prose = readme + results_md

# ---- pre-registration, frozen inputs, manifest --------------------------------------------------
pre = dict(reversed(l.split()) for l in open(os.path.join(HERE, 'PREREG.sha256')))
check('PREREG.md hash matches PREREG.sha256', sha(rb('PREREG.md')) == pre['PREREG.md'])
check('PREREG.md hash is the one quoted in README', pre['PREREG.md'] in readme)
check('frozen_inputs.sha256 hash matches PREREG.sha256', sha(rb('prereg', 'frozen_inputs.sha256')) == pre['prereg/frozen_inputs.sha256'])
bad = [p for h, p in (l.split() for l in open(os.path.join(HERE, 'prereg', 'frozen_inputs.sha256'))) if sha(rb(p)) != h]
amended = {p: h for h, p in (l.split() for l in open(os.path.join(HERE, 'prereg', 'amended_inputs.sha256')))}
check('frozen inputs unchanged, except the harness change recorded for amendments A1/A3', set(bad) == set(amended) == {'scripts/harness.py'}
      and all(sha(rb(p)) == h for p, h in amended.items()), changed=bad)
diff = rb('prereg', 'harness-amendments-A1-A3.diff').decode()
added = [l for l in diff.splitlines() if l.startswith('+') and not l.startswith('+++')]
check('the recorded harness change touches only per_gib and the manager oom_score_adj', added and all(('per_gib' in l or 'per-gib' in l or 'mgr_adj=None' in l) for l in added), added_lines=len(added))
man = [l.split() for l in open(os.path.join(HERE, 'MANIFEST.sha256'))]
badm = [p for h, p in man if sha(rb(p)) != h]
check('MANIFEST.sha256 matches every listed file', not badm and len(man) > 20, files=len(man), changed=badm)
listed = {p for _, p in man}
on_disk = set()
for root, _, fs in os.walk(HERE):
	for f in fs:
		rel = os.path.relpath(os.path.join(root, f), HERE)
		if rel != 'MANIFEST.sha256' and '__pycache__' not in rel:
			on_disk.add(rel)
check('MANIFEST.sha256 lists every file in the folder', on_disk == listed, missing=sorted(on_disk - listed)[:5])

# ---- word scan -----------------------------------------------------------------------------------
ban = set(json.loads(rb('prereg', 'wordscan.json'))['sha256'])
hits = []
for rel in sorted(on_disk):
	t = rb(rel).decode('utf-8', 'ignore').lower()
	toks = re.findall(r'[a-z0-9][a-z0-9-]*', t)
	for c in toks + [a + ' ' + b for a, b in zip(toks, toks[1:])]:
		if sha(c.encode()) in ban:
			hits.append(rel)
check('word scan: no listed word in any file', not hits, files=sorted(set(hits)))

# ---- single-run tables ---------------------------------------------------------------------------


def table(recs):
	by = {}
	for r in recs:
		by.setdefault(r['class'], {}).setdefault(r['contract'], []).append(r)
	out = {}
	for cls, d in by.items():
		out[cls] = {}
		for c, rs in d.items():
			ok = [r for r in rs if r.get('result_kind') == 'RETURN']
			pk = [r['peak_tree_rss'] for r in ok]
			out[cls][c] = {'n': len(rs), 'n_return': len(ok), 'median_mib': round(med(pk) / MIB, 1),
			               'min_mib': round(min(pk) / MIB, 1), 'max_mib': round(max(pk) / MIB, 1), 'p95_mib': round(q95(pk) / MIB, 1),
			               'median_sum_hwm_mib': round(med([r['sum_hwm'] for r in ok]) / MIB, 1),
			               'median_cg_delta_mib': round(med([r['cg_peak'] - r['cg_before'] for r in ok]) / MIB, 1),
			               'median_total_s': round(med([r['t_end'] - r['t_submit'] for r in ok]), 2),
			               'median_start_s': round(med([r['t_started'] - r['t_submit'] for r in ok]), 3),
			               'max_procs': max(r['max_concurrent_procs'] for r in ok)}
	return out


contracts = plan['contracts']
control = plan['control_contract']
py = [c for c in contracts if c != 'rust']
rss = jl('rss-rc17.jsonl')
T = table(rss)
check('rc17 table recomputes exactly', T == R['rc17'])
cells = sum(len(v) for v in T.values())
check('rc17: 25 cells x 10 runs, every run returned', cells == 25 and all(v['n'] == 10 and v['n_return'] == 10 for d in T.values() for v in d.values()),
      cells=cells, runs=len(rss))
check('rc17: every run was alone (one measured run, at most one executor process)', all(r['max_concurrent_procs'] <= 1 for r in rss))
rss19 = jl('rss-rc19.jsonl')
if rss19:
	T19 = table(rss19)
	check('rc19 table recomputes exactly', T19 == R.get('rc19'))
	check('rc19: every run returned', all(v['n_return'] == v['n'] for d in T19.values() for v in d.values()), runs=len(rss19))
else:
	print('[SKIP] rc19 records absent')

# ---- H1 ------------------------------------------------------------------------------------------
nd = [r['peak_tree_rss'] for r in rss if r['class'] == 'nondet' and r['contract'] in contracts and r.get('result_kind') == 'RETURN']
h1 = med(nd) < 2 * GIB and max(nd) < 8 * GIB
check('H1 recomputed', len(nd) == 80 and h1 == R['H1']['supported'] and round(med(nd) / MIB, 1) == R['H1']['median_mib']
      and round(max(nd) / MIB, 1) == R['H1']['max_mib'], median_mib=round(med(nd) / MIB, 1), max_mib=round(max(nd) / MIB, 1), supported=h1)

# ---- H2 ------------------------------------------------------------------------------------------
worst = max(contracts, key=lambda c: T['nondet'][c]['median_mib'])
wp95 = T['nondet'][worst]['p95_mib'] / 1024
check('worst contract by the frozen rule', worst == R['worst_contract'], worst=worst, p95_gib=round(wp95, 3))
h = plan['recommended_host']


def perm(ram, swap, thr, free=None):
	fr = ram - 2 if free is None else free
	m = max(8, math.floor(fr + swap))
	n = max(2, min(thr * 8, math.floor(ram) - 2))
	return m, max(1, m // 8), n, max(1, n // 8)


m, md, n, nd_ = perm(h['ram_gib'], h['swap_gib'], h['threads'])
a = md * wp95 > h['ram_gib']
b = nd_ < md
band = [perm(h['ram_gib'], h['swap_gib'], h['threads'], fr)[1] for fr in (8, h['ram_gib'])]
check('H2 recomputed', (m, md, n, nd_) == (R['H2']['F_mgr_permits'], R['H2']['F_mgr_duty'], R['H2']['F_node_permits'], R['H2']['F_node_duty'])
      and a == R['H2']['a'] and b == R['H2']['b'] and (a and b) == R['H2']['supported'] and band == R['H2']['F_mgr_duty_band'],
      F_mgr=f'{m} permits/{md} duty', F_node=f'{n} permits/{nd_} duty', demand_gib=round(md * wp95, 2), supported=a and b)

# ---- NC1, NC2 ------------------------------------------------------------------------------------
for cls in ('det', 'nondet', 'sync'):
	pm = {c: v['median_mib'] for c, v in T[cls].items() if c in py}
	low = min(pm, key=pm.get)
	check(f'NC1 {cls}: noop lowest of the Python contracts', low == 'noop' and R['NC1'][cls]['pass'], lowest=low)
	d = (T[cls][control]['median_mib'] - T[cls]['noop']['median_mib']) / 1024
	check(f'NC2 {cls}: alloc_1g - noop within 10% of 1 GiB', 0.9 <= d <= 1.1 and R['NC2'][cls]['pass'] and round(d, 4) == R['NC2'][cls]['diff_gib'], diff_gib=round(d, 4))
	check(f'rust below noop ({cls}, predicted)', (T[cls]['rust']['median_mib'] < T[cls]['noop']['median_mib']) == R['NC1'][cls]['rust_below_noop'],
	      rust=T[cls]['rust']['median_mib'], noop=T[cls]['noop']['median_mib'])

# ---- admission, NC3, autodetection ---------------------------------------------------------------
adm = jl('admit-rc17.jsonl')
if adm:
	by = {}
	for r in adm:
		by.setdefault(r['formula'], {}).setdefault(r['round'], []).append(r)
	for fm, rounds in sorted(by.items()):
		got = []
		for rn, rs in sorted(rounds.items()):
			fe = min(r['t_end'] for r in rs)
			w = sum(1 for r in rs if r['t_started'] >= fe - 0.05)
			got.append({'round': rn, 'K': len(rs), 'waited': w, 'started_at_once': len(rs) - w,
			            'all_return': all(r.get('result_kind') == 'RETURN' for r in rs)})
		check(f'admission {fm} recomputed', got == R['admission'][fm]['rounds'], rounds=[(g['started_at_once'], g['waited']) for g in got])
		exp_once = rs[0]['total'] // 8
		by_start = [sum(1 for r in rs2 if r['t_started'] - r['round_start'] < 1.0) for _, rs2 in sorted(rounds.items())]
		check(f'admission {fm}: by start time (< 1 s after submission, read after the fact), floor(total/8) start at once every round',
		      all(x == min(exp_once, len(rs)) for x in by_start), started_within_1s=by_start, expected=exp_once)
	nc3 = all(g['waited'] == 1 for g in [
		{'waited': sum(1 for r in rs if r['t_started'] >= min(x['t_end'] for x in rs) - 0.05)} for rs in by.get('nc3_total8', {}).values()])
	check('NC3: with 8 permits the second duty run waits, every round', nc3 and R['NC3']['pass'] and len(by.get('nc3_total8', {})) == 3)
else:
	print('[SKIP] admission records absent')
ap = jl('autoperm-rc17.jsonl')
if ap:
	allm, disc, disc_av = True, 0, 0
	for r in ap:
		pg = r.get('per_gib', 1)
		f = [(x['MemFree'] + x['SwapFree']) // GIB for x in (r['meminfo_before'], r['meminfo_after'])]
		v = [(x['MemAvailable'] + x['SwapFree']) // GIB for x in (r['meminfo_before'], r['meminfo_after'])]
		got = r['status_permits']['max']
		allm &= max(8, min(f) * pg) <= got <= max(8, max(f) * pg)
		if max(8, max(f) * pg) < max(8, min(v) * pg):
			disc += 1
			disc_av += max(8, min(v) * pg) <= got <= max(8, max(v) * pg)
	check('autodetect: permits = floor((MemFree + SwapFree) / GiB) x per_gib, raised to 8, every start', allm and allm == R['autoperm']['all_match_free'],
	      permits=[r['status_permits']['max'] for r in ap])
	check('autodetect: in the rounds where free and available differ, permits follow free, never available',
	      disc >= 5 and disc_av == 0 and disc == R['autoperm']['discriminating_rounds'], discriminating=disc, matched_available=disc_av)
else:
	print('[SKIP] autodetection records absent')

# ---- concurrency, H3 -----------------------------------------------------------------------------
cc = jl('conc-rc17.jsonl')
if cc:
	thr = plan['concurrency']['swap_touched_threshold_bytes']
	rounds = {}
	for r in cc:
		rounds.setdefault((r['arm'], r['N'], r['round']), []).append(r)
	sw = {}
	for (arm, N, rn), rs in rounds.items():
		if arm == 'swap':
			wall = rs[0]['round_end'] - rs[0]['round_start']
			sw.setdefault(N, []).append((round(wall / N, 2), rs[0]['round_peak_cg_swap'] >= thr))
	clean = sorted(N for N, v in sw.items() if not any(t for _, t in v))
	swp = sorted(N for N, v in sw.items() if all(t for _, t in v))
	if clean and swp and min(swp) > max(clean):
		B = med([x for x, _ in sw[max(clean)]])
		S = med([x for x, _ in sw[min(swp)]])
		check('H3 recomputed', R['H3']['testable'] and abs(R['H3']['ratio'] - round(S / B, 2)) < 0.006 and (S > 3 * B) == R['H3']['supported'],
		      B_s=round(B, 2), S_s=round(S, 2), ratio=round(S / B, 2), supported=S > 3 * B)
	else:
		check('H3 judged not testable, as recomputed', R['H3']['testable'] is False, clean=clean, swapping=swp)
	for arm in R['concurrency']:
		for N, rs in R['concurrency'][arm].items():
			mine = rounds_arm = [rounds[(arm, int(N), x['round'])] for x in rs]
			ok = all(sum(1 for r in g if r.get('result_kind') == 'RETURN') == x['n_return'] for g, x in zip(mine, rs))
			check(f'concurrency {arm} N={N}: outcomes recomputed', ok, n_return=[x['n_return'] for x in rs], peak_swap_mib=[x['peak_swap_mib'] for x in rs])
else:
	print('[SKIP] concurrency records absent')

# ---- sizing --------------------------------------------------------------------------------------
pmed = med([T['nondet'][c]['median_mib'] for c in py if c != worst]) / 1024
rows = []
for ram in plan['sizing_hosts']['ram_gib']:
	for swap in (0, 8 * ram):
		m, md, n, nd_ = perm(ram, swap, ram // 2)
		usable = ram - plan['sizing_hosts']['reserve_gib']
		rows.append((ram, swap, m, md, n, nd_, math.floor(usable / wp95), math.floor(usable / pmed), math.floor(usable / 9),
		             round(md * wp95, 1) > usable, n))
mine = [(x['ram_gib'], x['swap_gib'], x['F_mgr_permits'], x['F_mgr_duty'], x['F_node_permits'], x['F_node_duty'], x['ram_holds_worst'],
         x['ram_holds_typical'], x['bound_safe_runs'], x['F_mgr_overcommits'], x['permits_to_set']) for x in R['sizing']]
check('sizing table recomputed', rows == mine, rows=len(rows))

# ---- prose quotes the recomputed numbers ---------------------------------------------------------
quotes = [f"{R['H1']['median_mib']:,}", f"{T['nondet']['noop']['median_mib']:,}", f"{T['nondet'][worst]['median_mib']:,}",
          f"{T['nondet'][control]['median_mib']:,}", f"{T['nondet']['rust']['median_mib']:,}"]
missing = [q for q in quotes if q not in prose]
check('README/RESULTS quote the recomputed medians', not missing, missing=missing)
for row in R['sizing']:
	pass
tbl_ok = all(f"| {x['ram_gib']} GiB | {x['swap_gib']} GiB |" in readme for x in R['sizing'])
check('README sizing table has every row', tbl_ok)

# ---- live check (optional) -----------------------------------------------------------------------
rel = os.environ.get('GENVM_RELEASE')
exe = os.path.join(rel, 'bin', 'genvm-modules') if rel else None
if exe and os.access(exe, os.X_OK):
	v = subprocess.run([exe, '--version'], capture_output=True, text=True).stdout
	check('named release reports its version', 'v0.6.0-rc' in v, version=v.strip())
else:
	print('[SKIP] live release check: set GENVM_RELEASE to an unpacked GenVM release to run it')

print('%d/%d checks passed' % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
