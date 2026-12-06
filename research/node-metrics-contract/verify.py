"""Independent re-check of research/node-metrics-contract. Standard library only, offline.

    python3 -I verify.py

1. Rebuilds the catalogue from the committed docs page and every result from data/, and
   requires both to equal the committed files.
2. Checks the numbers quoted in README.md and RESULTS.md against the recomputed results.
3. Checks the source pins (PREREG hashes, the kit pack files when the repo is present).
4. Runs the unit tests and checks MANIFEST.sha256.
Exit code 1 on any FAIL. A check that needs the rest of the kit SKIPs when run from a
folder-only extract.
"""
import hashlib
import io
import json
import os
import re
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'scripts'))
import analyze  # noqa: E402
import metrics_contract as mc  # noqa: E402

R = []


def check(name, ok, detail=''):
	R.append('PASS' if ok else 'FAIL')
	print(('PASS ' if ok else 'FAIL ') + name + (f'  ({detail})' if detail else ''))


def skip(name, detail=''):
	R.append('SKIP')
	print('SKIP ' + name + (f'  ({detail})' if detail else ''))


def sha(path):
	with open(path, 'rb') as f:
		return hashlib.sha256(f.read()).hexdigest()


def read(rel):
	with open(os.path.join(HERE, rel), encoding='utf-8') as f:
		return f.read()


def main():
	res = json.loads(json.dumps(analyze.compute(), sort_keys=True))
	committed = json.loads(read('data/results.json'))
	check('results.json equals a fresh recomputation', res == committed)
	check('catalogue.json equals the catalogue rebuilt from metrics.mdx', res['catalogue']['equals_committed'])

	prereg = read('PREREG.md')
	check('PREREG.md is the pushed pre-registration (sha256 7647671b...64f7)',
	      sha(os.path.join(HERE, 'PREREG.md')) == '7647671becea76831b66d3064ffa91ad6028f9aa1386065c12ebdd8650c064f7')
	m1 = sha(os.path.join(HERE, 'data/sources/docs/metrics.mdx'))
	m2 = sha(os.path.join(HERE, 'data/sources/docs/monitoring.mdx'))
	check('metrics.mdx is the pinned copy', m1.startswith('4b0fe986') and m1.endswith('fee28') and '4b0fe986' in prereg)
	check('monitoring.mdx is the pinned copy', m2.startswith('7a0a9e86') and m2.endswith('de35b') and '7a0a9e86' in prereg)
	corpus = json.loads(read('data/corpus.json'))
	docq = {q['file_sha256'] for q in corpus['queries'] if q['corpus'] == 'D'}
	check('corpus D was extracted from the pinned docs pages', docq <= {m1, m2})

	kit = os.path.normpath(os.path.join(HERE, '..', '..'))
	pack_files = sorted({q['file'] for q in corpus['queries'] if q['corpus'] == 'K'})
	if all(os.path.exists(os.path.join(kit, p)) for p in pack_files):
		live = {p: sha(os.path.join(kit, p)) for p in pack_files}
		rec = {q['file']: q['file_sha256'] for q in corpus['queries'] if q['corpus'] == 'K'}
		check('corpus K hashes equal the kit pack files in this checkout', live == rec,
		      'pack changed since the run' if live != rec else f'{len(live)} files')
		names = json.load(open(os.path.join(kit, 'tools/monitoring-pack/metrics.json')))['metrics']
		check("kit pack metrics.json equals the snapshot used for H1", names == corpus['kit_pack_metrics_json'])
	else:
		skip('corpus K hashes against tools/monitoring-pack', 'folder-only extract')
		skip('kit pack metrics.json snapshot', 'folder-only extract')

	c = res['catalogue']
	check('catalogue: 90 metrics, 53 gauge, 34 counter, 3 untyped, 12 standard',
	      c['metrics'] == 90 and c['by_type'] == {'None': 3, 'counter': 34, 'gauge': 53} and c['standard_entries'] == 12)
	check('NC2 independent regex count equals the parser (90)', res['nc2']['pass'] and res['nc2']['regex'] == 90)
	check('H4/L6: 14 gauges named _total, 0 counters without _total, supported',
	      len(c['l6']) == 14 and c['l6'] == c['l6_gauge_total'] and res['h4']['supported'])
	groups = {g: sum(1 for n in c['l6'] if n.startswith('genlayer_node_' + g)) for g in ('transactions_', 'fee_claim_', 'state_')}
	check('L6 split: 6 transactions, 4 fee_claim, 4 state', groups == {'transactions_': 6, 'fee_claim_': 4, 'state_': 4}, str(groups))
	mn = res['docs_mentions_not_in_catalogue']
	check('docs pages name genlayer_node_info (v0.4.5 changelog) and the reconcile tick age (health page), absent from the reference',
	      'content/validators/changelog/v0.4.5.mdx' in mn.get('genlayer_node_info', [])
	      and 'pages/api-references/genlayer-node/ops/health.mdx' in mn.get('genlayer_node_transact_reconcile_last_tick_age_seconds', []))
	check('no catalogue name starts with genlayer_node_replay_ (v0.6.1 changelog family)',
	      'genlayer_node_replay' in mn and not any(n.startswith('genlayer_node_replay_') for n in json.loads(read('data/catalogue.json'))['metrics']))

	co = res['corpora']
	check('corpus sizes: D 11/11, F 274 (185 PromQL, 74 LogQL, 15 other), K 61/61',
	      (co['D']['queries'], co['D']['promql']) == (11, 11)
	      and (co['F']['queries'], co['F']['promql'], co['F']['logql'], co['F']['other']) == (274, 185, 74, 15)
	      and (co['K']['queries'], co['K']['promql']) == (61, 61))
	h1 = res['h1']
	check('H1: 6 of 15 Foundation-sourced kit names absent, supported',
	      len(h1['foundation_sourced']) == 15 and len(h1['absent']) == 6 and h1['supported'])
	check('H1 names used in 11 places in corpus K', co['K']['finding_counts'].get('L1') == 11)
	k_alerts = sorted({f['title'] for f in res['findings'] if f['corpus'] == 'K' and f['rule'] == 'L1'
	                   and f['file'].endswith('.rules.yml')})
	check('H1 touches 5 kit alerts', len(k_alerts) == 5, ', '.join(k_alerts))
	h2 = res['h2']
	check('H2: 13 of 32 F names absent (40.6%), supported',
	      (h2['absent'], h2['distinct'], h2['fraction'], h2['supported']) == (13, 32, 0.4062, True))
	check('F: 64 L1 uses, 17 L2 uses, 0 L4, 0 L5', co['F']['finding_counts'] == {'L1': 64, 'L2': 17})
	info_uses = sum(1 for f in res['findings'] if f['corpus'] == 'F' and f['name'] == 'genlayer_node_info')
	check('genlayer_node_info: 26 uses in F, including the Validator Down alert',
	      info_uses == 26 and any(f['title'] == 'Validator Down' and f['name'] == 'genlayer_node_info' for f in res['findings']))
	vd = [q['expr'] for q in corpus['queries'] if q['file'] == 'grafana-alerts/alert-validator-down.json' and q['class'] == 'promql']
	check('Validator Down multiplies up==0 by a genlayer_node_info join',
	      any('group_left' in e and 'genlayer_node_info' in e and 'up{' in e for e in vd))
	l2f = [f for f in res['findings'] if f['corpus'] == 'F' and f['rule'] == 'L2']
	check('F L2: 15 increase() on 5 transactions_*_total, 2 resets() on uptime',
	      sum(1 for f in l2f if 'transactions_' in f['name'] and 'increase' in f['detail']) == 15
	      and len({f['name'] for f in l2f if 'transactions_' in f['name']}) == 5
	      and sum(1 for f in l2f if f['name'] == 'genlayer_node_uptime_seconds' and 'resets' in f['detail']) == 2)
	h3 = res['h3']
	check('H3: the keep rule is genlayer_node_.* and is labelled recommended',
	      h3['regex'] == 'genlayer_node_.*' and '(recommended)' in h3['label'])
	check('H3: drops 12 documented names, 6 F-used names, 2 K-used names; silences 3 F memory alerts; supported',
	      len(h3['drops_catalogue']) == 12 and len(h3['drops_F_used']) == 6 and len(h3['drops_K_used']) == 2
	      and len(h3['F_alerts_silenced']) == 3 and all('Memory' in t for t in h3['F_alerts_silenced'])
	      and 'go_memstats_alloc_bytes' in h3['drops_F_used'] and h3['supported'])
	cat = json.loads(read('data/catalogue.json'))
	concrete = list(cat['metrics']) + [s for s in cat['standard'] if '*' not in s]
	wild = [s[:-1] for s in cat['standard'] if s.endswith('*')]
	proposed = 'genlayer_.*|go_.*|process_.*|promhttp_.*'
	check('the proposed keep rule keeps all 102 documented names',
	      len(concrete) + len(wild) == 102 and mc.keep_rule_drops(proposed, concrete) == []
	      and all(re.match(proposed, w + 'x') for w in wild))
	h5 = res['h5']
	check('H5: K has 1 L2 and 10 L4, 0 L5; supported as registered',
	      (h5['l2'], h5['l4'], h5['l5'], h5['supported']) == (1, 10, 0, True))
	check('H5 L4 findings are all the host label',
	      all('label host ' in f['detail'] for f in res['findings'] if f['corpus'] == 'K' and f['rule'] == 'L4'))
	check('with --allow-label host, K has no L4',
	      not any(r == 'L4' for q in corpus['queries'] if q['corpus'] == 'K'
	              for r, *_ in mc.lint_expr(q['expr'], cat, ['host'])))
	check('NC1: planted corpus gives exactly L1-L5 on ids 1-5', res['nc1']['pass'])
	check('NC3: docs examples give 0 L1/L4/L5 (9 L3 notes)', res['nc3']['pass'] and co['D']['l3'] == 9)
	dir_matchers = [q for q in corpus['queries'] if q['class'] == 'promql'
	                for u in mc.analyze(q['expr']) for k, _, _ in u['matchers'] if k == 'directory']
	check('A4: no query matches on the directory label', not dir_matchers)
	o1 = res['o1_readme_vs_json']
	check('side observation: both README queries are absent from their alert JSON; the blocks-behind one is itself L2',
	      all(not x['readme_query_in_json'] for x in o1) and o1[0]['readme_query_lint'] == ['L2'])

	text = read('README.md') + read('RESULTS.md')
	for phrase in ('13 of them\n(40.6%)', '13 of the 32', '14 `_total` metrics', '90 metrics: 53 gauges, 34 counters, 3 untyped',
	               '6 of its 15', '6 of the kit pack\'s 15', '64 uses', '(15 uses)', '26 uses', '274 (185 PromQL)',
	               '| 274 | 185 | 74 | 15 |', '0 transactions'):
		check(f'text quotes "{phrase.replace(chr(10), " ")}"', phrase in text)

	buf = io.StringIO()
	suite = unittest.defaultTestLoader.discover(os.path.join(HERE, 'tests'))
	r = unittest.TextTestRunner(stream=buf, verbosity=0).run(suite)
	check(f'unit tests ({r.testsRun})', r.wasSuccessful() and r.testsRun == 13, buf.getvalue().strip().splitlines()[-1])

	man = read('MANIFEST.sha256').splitlines()
	bad = [ln for ln in man if ln.split('  ', 1)[0] != sha(os.path.join(HERE, ln.split('  ', 1)[1]))]
	listed = {ln.split('  ', 1)[1] for ln in man}
	present = set()
	for d, _, fs in os.walk(HERE):
		if '__pycache__' in d:
			continue
		for fn in fs:
			rel = os.path.relpath(os.path.join(d, fn), HERE)
			if rel != 'MANIFEST.sha256':
				present.add(rel)
	check('MANIFEST.sha256 matches every file', not bad and listed == present,
	      f'{len(listed)} files' if not bad and listed == present else f'bad={bad} missing={sorted(present - listed)}')

	n_fail = R.count('FAIL')
	print(f"\n{R.count('PASS')} PASS, {n_fail} FAIL, {R.count('SKIP')} SKIP")
	return 1 if n_fail else 0


if __name__ == '__main__':
	sys.exit(main())
