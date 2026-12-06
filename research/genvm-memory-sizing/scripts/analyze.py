"""Summarise data/*.jsonl into data/results.json (tables, H1-H3, NC1-NC3, sizing).

python3 -I scripts/analyze.py
"""
import json
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(HERE, 'data')
PLAN = json.load(open(os.path.join(HERE, 'prereg', 'plan.json')))
GIB = 1 << 30
MIB = 1 << 20
CONTRACTS = PLAN['contracts']
CONTROL = PLAN['control_contract']
PY = [c for c in CONTRACTS if c != 'rust']


def load(name):
	p = os.path.join(D, name)
	if not os.path.exists(p):
		return []
	return [json.loads(x) for x in open(p)]


def p95(xs):
	xs = sorted(xs)
	return xs[max(0, math.ceil(0.95 * len(xs)) - 1)]


def cell_table(recs):
	out = {}
	for r in recs:
		out.setdefault(r['class'], {}).setdefault(r['contract'], []).append(r)
	tab = {}
	for cls, by in out.items():
		tab[cls] = {}
		for c, rs in by.items():
			ok = [r for r in rs if r.get('result_kind') == 'RETURN']
			pk = [r['peak_tree_rss'] for r in ok]
			tab[cls][c] = {
				'n': len(rs), 'n_return': len(ok),
				'median_mib': round(st.median(pk) / MIB, 1), 'min_mib': round(min(pk) / MIB, 1), 'max_mib': round(max(pk) / MIB, 1),
				'p95_mib': round(p95(pk) / MIB, 1),
				'median_sum_hwm_mib': round(st.median(r['sum_hwm'] for r in ok) / MIB, 1),
				'median_cg_delta_mib': round(st.median(r['cg_peak'] - r['cg_before'] for r in ok) / MIB, 1),
				'median_total_s': round(st.median(r['t_end'] - r['t_submit'] for r in ok), 2),
				'median_start_s': round(st.median(r['t_started'] - r['t_submit'] for r in ok), 3),
				'max_procs': max(r['max_concurrent_procs'] for r in ok),
			}
	return tab


def formulas(ram, swap, threads, free_ram=None):
	free = ram - 2 if free_ram is None else free_ram
	f_mgr = max(8, math.floor(free + swap))
	f_node = max(2, min(threads * 8, math.floor(ram) - 2))
	duty = lambda p: max(1, p // 8)
	return {'F_mgr_permits': f_mgr, 'F_mgr_duty': duty(f_mgr), 'F_node_permits': f_node, 'F_node_duty': duty(f_node),
	        'F_example_permits': 32, 'F_example_duty': 4, 'F_example_duty_after_node_clamp': duty(min(32, f_node))}


def main():
	res = {}
	rss = load('rss-rc17.jsonl')
	res['rc17'] = cell_table(rss)
	rss19 = load('rss-rc19.jsonl')
	if rss19:
		res['rc19'] = cell_table(rss19)
	t = res['rc17']
	# H1
	nd = [r['peak_tree_rss'] for r in rss if r['class'] == 'nondet' and r['contract'] in CONTRACTS and r.get('result_kind') == 'RETURN']
	res['H1'] = {'n': len(nd), 'median_mib': round(st.median(nd) / MIB, 1), 'max_mib': round(max(nd) / MIB, 1),
	             'supported': st.median(nd) < 2 * GIB and max(nd) < 8 * GIB}
	# worst contract
	worst = max(CONTRACTS, key=lambda c: t['nondet'][c]['median_mib'])
	worst_p95 = t['nondet'][worst]['p95_mib'] / 1024
	res['worst_contract'] = worst
	# H2
	h = PLAN['recommended_host']
	f = formulas(h['ram_gib'], h['swap_gib'], h['threads'])
	band = [formulas(h['ram_gib'], h['swap_gib'], h['threads'], fr)['F_mgr_duty'] for fr in (8, h['ram_gib'])]
	a = f['F_mgr_duty'] * worst_p95 > h['ram_gib']
	a_band = min(band) * worst_p95 > h['ram_gib']
	b = f['F_node_duty'] < f['F_mgr_duty']
	res['H2'] = {**f, 'F_mgr_duty_band': band, 'worst_p95_gib': round(worst_p95, 3),
	             'F_mgr_demand_gib': round(f['F_mgr_duty'] * worst_p95, 2), 'ram_gib': h['ram_gib'],
	             'a': a, 'a_whole_band': a_band, 'b': b, 'supported': a and b,
	             'ram_holds_worst_runs': math.floor((h['ram_gib'] - 2) / worst_p95)}
	# NC1, NC2
	nc1, nc2 = {}, {}
	for cls in ('det', 'nondet', 'sync'):
		py = {c: v['median_mib'] for c, v in t[cls].items() if c in PY}
		nc1[cls] = {'lowest_python': min(py, key=py.get), 'rust_below_noop': t[cls]['rust']['median_mib'] < t[cls]['noop']['median_mib']}
		nc1[cls]['pass'] = nc1[cls]['lowest_python'] == 'noop'
		diff = (t[cls][CONTROL]['median_mib'] - t[cls]['noop']['median_mib']) / 1024
		nc2[cls] = {'diff_gib': round(diff, 4), 'pass': 0.9 <= diff <= 1.1}
	res['NC1'] = nc1
	res['NC2'] = nc2
	# admission + NC3
	adm = load('admit-rc17.jsonl')
	if adm:
		ad = {}
		for r in adm:
			ad.setdefault(r['formula'], {}).setdefault(r['round'], []).append(r)
		res['admission'] = {}
		for fm, rounds in ad.items():
			per = []
			for rn, rs in sorted(rounds.items()):
				first_end = min(r['t_end'] for r in rs)
				waited = sum(1 for r in rs if r['t_started'] >= first_end - 0.05)
				per.append({'round': rn, 'K': len(rs), 'waited': waited, 'started_at_once': len(rs) - waited,
				            'all_return': all(r.get('result_kind') == 'RETURN' for r in rs)})
			res['admission'][fm] = {'total': rs[0]['total'], 'status_max': rs[0]['status_max'], 'rounds': per}
		r3 = res['admission'].get('nc3_total8', {'rounds': []})['rounds']
		res['NC3'] = {'pass': bool(r3) and all(x['waited'] == 1 for x in r3)}
	ap = load('autoperm-rc17.jsonl')
	if ap:
		rows = []
		for r in ap:
			pg = r.get('per_gib', 1)
			fr = [(m['MemFree'] + m['SwapFree']) // GIB for m in (r['meminfo_before'], r['meminfo_after'])]
			av = [(m['MemAvailable'] + m['SwapFree']) // GIB for m in (r['meminfo_before'], r['meminfo_after'])]
			got = r['status_permits']['max']
			exp_free = (max(8, min(fr) * pg), max(8, max(fr) * pg))
			exp_avail = (max(8, min(av) * pg), max(8, max(av) * pg))
			rows.append({'round': r['round'], 'per_gib': pg, 'permits': got, 'free_based': list(exp_free), 'available_based': list(exp_avail),
			             'matches_free': exp_free[0] <= got <= exp_free[1], 'matches_available': exp_avail[0] <= got <= exp_avail[1],
			             'discriminating': exp_free[1] < exp_avail[0] or exp_avail[1] < exp_free[0]})
		res['autoperm'] = {'rows': rows, 'all_match_free': all(x['matches_free'] for x in rows),
		                   'discriminating_rounds': sum(x['discriminating'] for x in rows),
		                   'discriminating_match_available': sum(x['matches_available'] for x in rows if x['discriminating'])}
	# concurrency + H3
	cc = load('conc-rc17.jsonl')
	if cc:
		thr = PLAN['concurrency']['swap_touched_threshold_bytes']
		rounds = {}
		for r in cc:
			rounds.setdefault((r['arm'], r['N'], r['round']), []).append(r)
		summ = {}
		for (arm, N, rn), rs in sorted(rounds.items()):
			wall = rs[0]['round_end'] - rs[0]['round_start']
			summ.setdefault(arm, {}).setdefault(N, []).append({
				'round': rn, 'wall_s': round(wall, 2), 'makespan_per_run_s': round(wall / N, 2),
				'peak_rss_mib': round(rs[0]['round_peak_tree_rss'] / MIB), 'peak_swap_mib': round(rs[0]['round_peak_cg_swap'] / MIB),
				'touched_swap': rs[0]['round_peak_cg_swap'] >= thr,
				'outcomes': sorted((r.get('result_kind') or r.get('cause') or 'error') for r in rs),
				'n_return': sum(1 for r in rs if r.get('result_kind') == 'RETURN'),
				'median_total_s': round(st.median(r['t_end'] - r['t_submit'] for r in rs), 2),
				'median_start_s': round(st.median((r['t_started'] or r['t_end']) - r['t_submit'] for r in rs), 3),
				'oom_kills_cum': rs[0]['cg_oom_kills'], 'mgr_alive': rs[0]['mgr_alive']})
		res['concurrency'] = {arm: {str(N): v for N, v in d.items()} for arm, d in summ.items()}
		sw = summ.get('swap', {})
		clean = [N for N, v in sw.items() if not any(x['touched_swap'] for x in v)]
		swapping = [N for N, v in sw.items() if all(x['touched_swap'] for x in v)]
		h3 = {'clean_N': clean, 'swapping_N': swapping}
		if clean and swapping and min(swapping) > max(clean):
			B = st.median(x['makespan_per_run_s'] for x in sw[max(clean)])
			S = st.median(x['makespan_per_run_s'] for x in sw[min(swapping)])
			h3.update({'B_s': round(B, 2), 'S_s': round(S, 2), 'ratio': round(S / B, 2), 'supported': S > 3 * B, 'testable': True})
		else:
			h3.update({'testable': False, 'supported': None})
		res['H3'] = h3
	# sizing
	worst_med = t['nondet'][worst]['median_mib'] / 1024
	py_med = st.median(t['nondet'][c]['median_mib'] for c in PY if c != worst) / 1024
	rows = []
	for ram in PLAN['sizing_hosts']['ram_gib']:
		for swap in (0, 8 * ram):
			f = formulas(ram, swap, ram // 2)
			usable = ram - PLAN['sizing_hosts']['reserve_gib']
			holds_worst = math.floor(usable / worst_p95)
			holds_typ = math.floor(usable / py_med)
			bound = math.floor(usable / 9)
			mgr_demand = round(f['F_mgr_duty'] * worst_p95, 1)
			rows.append({'ram_gib': ram, 'swap_gib': swap, 'threads': ram // 2, **f,
			             'ram_holds_worst': holds_worst, 'ram_holds_typical': holds_typ, 'bound_safe_runs': bound,
			             'F_mgr_worst_demand_gib': mgr_demand, 'F_mgr_overcommits': mgr_demand > usable,
			             'permits_to_set': f['F_node_permits'],
			             'permits_measured_fit': 8 * holds_worst})
		res['sizing'] = rows
	res['sizing_inputs'] = {'worst_contract': worst, 'worst_p95_gib': round(worst_p95, 3), 'worst_median_gib': round(worst_med, 3),
	                        'typical_python_median_gib': round(py_med, 3)}
	json.dump(res, open(os.path.join(D, 'results.json'), 'w'), indent=1, sort_keys=True)
	print(json.dumps({k: res[k] for k in ('H1', 'H2', 'NC1', 'NC2') if k in res}, indent=1))


if __name__ == '__main__':
	main()
