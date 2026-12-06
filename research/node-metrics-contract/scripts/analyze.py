#!/usr/bin/env python3
"""Compute every number in RESULTS.md from data/ and write data/results.json.

    python3 -I scripts/analyze.py          # writes data/results.json
    python3 -I scripts/analyze.py --check  # recompute and compare, write nothing
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import metrics_contract as mc  # noqa: E402

DATA = os.path.join(ROOT, 'data')


def load(name):
	with open(os.path.join(DATA, name), encoding='utf-8') as f:
		return json.load(f) if name.endswith('.json') else f.read()


def alloy_keep_regex(monitoring_mdx):
	m = re.search(r'rule \{\s*source_labels = \["__name__"\]\s*regex\s*=\s*"([^"]+)"\s*action\s*=\s*"keep"', monitoring_mdx)
	label = re.search(r'Option 2: ([^\n]*)', monitoring_mdx)
	return m.group(1), label.group(1).strip()


def compute():
	mdx = load('sources/docs/metrics.mdx')
	cat = mc.parse_catalogue(mdx)
	committed_cat = load('catalogue.json')
	mets = cat['metrics']
	corpus = load('corpus.json')
	queries = corpus['queries']
	res = {}

	types = {}
	for e in mets.values():
		types[str(e['type'])] = types.get(str(e['type']), 0) + 1
	l6 = sorted(n for n, e in mets.items() if (e['type'] == 'gauge' and n.endswith('_total'))
	            or (e['type'] == 'counter' and not n.endswith('_total')))
	res['catalogue'] = {
		'equals_committed': cat == committed_cat,
		'metrics': len(mets),
		'by_type': dict(sorted(types.items())),
		'untyped': sorted(n for n, e in mets.items() if e['type'] is None),
		'standard_entries': len(cat['standard']),
		'nc2_independent_count': mc.independent_name_count(mdx),
		'l6': l6,
		'l6_gauge_total': [n for n in l6 if n.endswith('_total')],
	}

	mentions = load('docs_mentions.json')
	res['docs_mentions_not_in_catalogue'] = {n: f for n, f in mentions.items()
	                                        if mc.lookup(cat, n)[1] is None}

	per = {}
	findings = []
	for q in queries:
		c = per.setdefault(q['corpus'], {'queries': 0, 'promql': 0, 'logql': 0, 'other': 0,
		                                 'names': set(), 'genlayer_names': set(), 'l3': 0})
		c['queries'] += 1
		c[q['class']] += 1
		if q['class'] != 'promql':
			continue
		for u in mc.analyze(q['expr']):
			c['names'].add(u['name'])
			if u['name'].startswith('genlayer_'):
				c['genlayer_names'].add(u['name'])
		for rule, name, detail in mc.lint_expr(q['expr'], cat):
			if rule == 'L3':
				c['l3'] += 1
				continue
			findings.append({'corpus': q['corpus'], 'rule': rule, 'name': name, 'detail': detail,
			                 'file': q['file'], 'title': q['title'], 'expr': q['expr']})
	for k, c in per.items():
		absent = sorted(n for n in c['genlayer_names'] if mc.lookup(cat, n)[1] is None)
		c['absent'] = absent
		c['names'] = sorted(c['names'])
		c['genlayer_names'] = sorted(c['genlayer_names'])
		counts = {}
		for f in findings:
			if f['corpus'] == k:
				counts[f['rule']] = counts.get(f['rule'], 0) + 1
		c['finding_counts'] = dict(sorted(counts.items()))
		c['distinct'] = {r: sorted({f['name'] for f in findings if f['corpus'] == k and f['rule'] == r})
		                 for r in ('L1', 'L2', 'L4', 'L5')}
	res['corpora'] = dict(sorted(per.items()))
	res['findings'] = findings

	pack = corpus['kit_pack_metrics_json']
	fnd = sorted(n for n, s in pack.items() if s == 'foundation_repo')
	h1_absent = [n for n in fnd if mc.lookup(cat, n)[1] is None]
	res['h1'] = {'foundation_sourced': fnd, 'absent': h1_absent, 'supported': len(h1_absent) >= 5}

	F = per['F']
	frac = len(F['absent']) / len(F['genlayer_names'])
	res['h2'] = {'distinct': len(F['genlayer_names']), 'absent': len(F['absent']),
	             'fraction': round(frac, 4), 'supported': frac >= 0.10}

	regex, label = alloy_keep_regex(load('sources/docs/monitoring.mdx'))
	metric_like = lambda ns: [n for n in ns if re.fullmatch(r'[a-z_:][a-z0-9_:]*', n) and '_' in n]
	drops_cat = mc.keep_rule_drops(regex, list(mets) + [s for s in cat['standard'] if '*' not in s])
	drops_F = mc.keep_rule_drops(regex, [n for n in metric_like(F['names'])
	                                     if n.startswith(('genlayer_', 'go_', 'process_', 'promhttp_'))])
	drops_K = mc.keep_rule_drops(regex, [n for n in metric_like(per['K']['names']) if n.startswith('genlayer_')])
	f_alerts_dropped = sorted({q['title'] for q in queries if q['corpus'] == 'F' and q['class'] == 'promql'
	                           and q['file'].startswith('grafana-alerts/')
	                           and any(u['name'] in drops_F for u in mc.analyze(q['expr']))})
	res['h3'] = {'regex': regex, 'label': label, 'drops_catalogue': drops_cat, 'drops_F_used': drops_F,
	             'drops_K_used': drops_K, 'F_alerts_silenced': f_alerts_dropped,
	             'supported': len(drops_F) >= 1}
	res['h4'] = {'l6': len(l6), 'supported': len(l6) >= 1}
	K = per['K']['finding_counts']
	res['h5'] = {'l2': K.get('L2', 0), 'l4': K.get('L4', 0), 'l5': K.get('L5', 0),
	             'supported': (K.get('L2', 0) + K.get('L4', 0) + K.get('L5', 0)) >= 1}

	planted = load('nc1_planted.json')
	got = []
	for p in planted['queries']:
		got += [[p['id'], r] for r, n, d in mc.lint_expr(p['expr'], cat)]
	res['nc1'] = {'expected': planted['expected'], 'got': got, 'pass': got == planted['expected']}
	res['nc2'] = {'parser': len(mets), 'regex': res['catalogue']['nc2_independent_count'],
	              'pass': len(mets) == res['catalogue']['nc2_independent_count']}
	D = per['D']['finding_counts']
	res['nc3'] = {'l1': D.get('L1', 0), 'l4': D.get('L4', 0), 'l5': D.get('L5', 0),
	              'pass': D.get('L1', 0) + D.get('L4', 0) + D.get('L5', 0) == 0}
	side = load('side_observations.json')
	o1 = []
	for r in side['readme_queries']:
		json_exprs = sorted({q['expr'] for q in queries if q['file'] == r['alert_file'] and q['class'] == 'promql'})
		o1.append({'alert_file': r['alert_file'], 'readme_query': r['query'], 'json_exprs': json_exprs,
		           'readme_query_in_json': r['query'] in json_exprs,
		           'readme_query_lint': [x[0] for x in mc.lint_expr(r['query'], cat)]})
	res['o1_readme_vs_json'] = o1
	return res


def main():
	res = json.loads(json.dumps(compute(), sort_keys=True))
	path = os.path.join(DATA, 'results.json')
	if '--check' in sys.argv:
		with open(path) as f:
			ok = json.load(f) == res
		print('results.json matches' if ok else 'results.json DIFFERS')
		return 0 if ok else 1
	with open(path, 'w') as f:
		json.dump(res, f, indent=1, sort_keys=True)
		f.write('\n')
	print(json.dumps({k: v for k, v in res.items() if k.startswith(('h', 'nc'))}, indent=1))
	return 0


if __name__ == '__main__':
	sys.exit(main())
