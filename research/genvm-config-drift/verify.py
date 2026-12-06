"""Independent re-check of research/genvm-config-drift. Standard library only, offline.

    python3 -I verify.py

Re-derives every result from data/ and requires it to equal data/results.json, checks the numbers the
README quotes, re-checks the struct extraction's internal consistency, runs the linter tests and checks
MANIFEST.sha256. With GM_CHECKOUT=<genvm-manager v0.6.0-rc17 checkout> it also re-extracts the structs
from source and compares (SKIP otherwise). Exit code 1 on any FAIL.
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'scripts'))
import analyze  # noqa: E402

R = []


def check(name, ok, detail=''):
	R.append('PASS' if ok else 'FAIL')
	print(('PASS ' if ok else 'FAIL ') + name + (f'  ({detail})' if detail else ''))


def skip(name, detail=''):
	R.append('SKIP')
	print('SKIP ' + name + (f'  ({detail})' if detail else ''))


def main():
	res = json.loads(json.dumps(analyze.compute()))
	committed = json.load(open(os.path.join(HERE, 'data', 'results.json')))
	check('results.json equals a fresh recomputation', res == committed)
	m = analyze.load('model.json')
	rs = json.load(open(os.path.join(HERE, 'data', 'rust_structs.json')))

	d = res['h1_drift']
	check('H1 fails as predicted: manager omits 2 loader keys, executor 3',
	      d['manager']['rust_only'] == ['execution_retention', 'max_message_bytes']
	      and d['genvm']['rust_only'] == ['cache_dir', 'registry_dir', 'runners_dir'])
	req = sum(len(v['required_in_rust_not_schema']) for v in d.values())
	check('10 keys required by the loader are optional in the schema; bind_address the reverse (llm, web)',
	      req == 10 and d['llm']['required_in_schema_not_rust'] == ['bind_address'] == d['web']['required_in_schema_not_rust'])
	check('enum drift: provider simulator; log_level off (schema only) and warn (loader only)',
	      res['enum_drift'] == {'provider': {'schema_only': ['simulator'], 'loader_only': []},
	                            'log_level': {'schema_only': ['off'], 'loader_only': ['warn']}})
	denies = sorted(k for k, v in rs['structs'].items() if v['deny_unknown_fields'])
	check('only executor.FeesBucketConfig carries deny_unknown_fields', denies == ['executor.FeesBucketConfig'])
	sh = res['h2_shipped_rc17']
	check('H2 0 unknown keys in 140 shipped keys, 0 linter findings',
	      sum(v['keys'] for v in sh.values()) == 140 and not any(v['unknown_to_loader'] or v['lint_findings_unmutated'] for v in sh.values()))
	check('rc19 bodies equal rc17 apart from the $schema line (4/4 files)', all(res['rc19_body_equals_rc17'].values()))

	cs = res['corpus_summary']
	check('corpus 301 typos; loader ignores 79, rejects 222', (cs['all']['typos'], cs['all']['ignored'], cs['all']['rejected']) == (301, 79, 222))
	check('H3 not supported: modules 76 / 215 ignored (35.3%)',
	      cs['modules']['typos'] == 215 and cs['modules']['ignored'] == 76 and round(100 * 76 / 215, 1) == 35.3)
	check('H4 not supported: schema flags 60 / 76 ignored module typos (78.9%)',
	      cs['modules']['schema_flags_ignored'] == 60 and round(100 * 60 / 76, 1) == 78.9)
	check('18 of 87 distinct keys have typos the loader ignores', cs['all']['distinct_keys'] == 87 and cs['all']['distinct_ignored'] == 18)
	check('7 keys: loader ignores and schema does not flag', cs['all']['distinct_ignored_schema_silent'] == [
		'genvm:log_level', 'llm:timeout', 'manager:allow_two_workers', 'manager:execution_retention',
		'manager:log_level', 'manager:max_message_bytes', 'manager:permits'])
	check('linter flags 301 / 301 (consistency check)', cs['all']['linter_flags'] == 301)
	# re-classify each typo directly from the struct table (independent of analyze.corpus)
	bad = 0
	for i in res['corpus']:
		r = m['rust'][i['section']][i['key']]
		exp = 'rejected-unknown' if r['parent_denies_unknown'] else ('rejected-missing' if r['required'] else 'ignored')
		bad += exp != i['loader']
		f = next((x for x in rs['structs'].values() if x['file'] == r['file'] and any(fl['line'] == r['line'] for fl in x['fields'])), None)
		bad += f is None
	check('every typo classification agrees with the extracted struct line it cites', bad == 0, f'{bad} disagreements')

	u = {tuple(x['named_by']): x for x in res['urls']}
	check('H5 fails as predicted: 4 / 4 $schema URLs return 404',
	      sum(1 for x in res['urls'] if x['status'] == 404 and any(':' in n for n in x['named_by'])) == 4)
	check('schema $id resolves (200) but to a different file; the genvm-manager URL serves rc17\'s schema',
	      u[('schema $id',)]['status'] == 200 and not u[('schema $id',)]['same_as_rc17_schema']
	      and any(x['status'] == 200 and x['same_as_rc17_schema'] for x in res['urls']))
	c = res['controls']
	check('NC2 fee-bucket typo -> unknown-key error', 'unknown-key' in c['nc2_lint_codes'] and c['nc2_model_denies'])
	check('NC3 removed required key -> missing-key', c['nc3_lint_codes'] == ['missing-key'])
	check('NC4 provider simulator -> bad-value', c['nc4_lint_codes'] == ['bad-value'])

	readme = open(os.path.join(HERE, 'README.md')).read()
	for s in ['79 of 301', '76 of 215', '60 of the\n  76', '35.3%', '78.9%', '18 of 87', '140 shipped keys', 'HTTP 404', '10 keys']:
		check(f'README quotes "{s.replace(chr(10), " ")}"', s in readme)

	gm = os.environ.get('GM_CHECKOUT')
	if gm and os.path.isdir(gm):
		with tempfile.TemporaryDirectory() as t:
			out = os.path.join(t, 'rs.json')
			subprocess.run([sys.executable, '-I', os.path.join(HERE, 'scripts', 'extract_rust.py'), gm, out], check=True)
			check('re-extraction from GM_CHECKOUT equals data/rust_structs.json', json.load(open(out)) == rs)
	else:
		skip('re-extract structs from source', 'set GM_CHECKOUT to a genvm-manager v0.6.0-rc17 checkout')

	suite = unittest.defaultTestLoader.discover(os.path.join(HERE, 'tests'))
	r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
	check('linter unit tests pass', r.wasSuccessful() and r.testsRun == 9, f'{r.testsRun} tests')
	bad = []
	for line in open(os.path.join(HERE, 'MANIFEST.sha256')):
		h, p = line.split(None, 1)
		fp = os.path.join(HERE, p.strip())
		if not os.path.exists(fp) or hashlib.sha256(open(fp, 'rb').read()).hexdigest() != h:
			bad.append(p.strip())
	check('MANIFEST.sha256 matches', not bad, ', '.join(bad))
	ips = []
	for dp, dn, fn in os.walk(HERE):
		dn[:] = [x for x in dn if x != '__pycache__']
		for n in fn:
			if re.search(rb'\b(?:\d{1,3}\.){3}\d{1,3}\b', open(os.path.join(dp, n), 'rb').read()):
				ips.append(n)
	check('no IPv4-like strings except loopback examples', set(ips) <= set(), ', '.join(ips))
	n = R.count('FAIL')
	print(f'\n{R.count("PASS")} pass, {n} fail, {R.count("SKIP")} skip')
	return 1 if n else 0


if __name__ == '__main__':
	sys.exit(main())
