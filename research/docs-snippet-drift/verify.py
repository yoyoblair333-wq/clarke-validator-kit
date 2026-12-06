"""Independent re-check of research/docs-snippet-drift. Python 3 + PyYAML, offline.

    python3 -I verify.py

Recomputes every result from data/ and requires it to equal data/results.json, checks the
numbers quoted in README.md and RESULTS.md, the pinned hashes, the unit tests and
MANIFEST.sha256. Exit code 1 on any FAIL; SKIP for checks that need the rest of the kit.
"""
import hashlib
import io
import json
import os
import sys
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


def sha(p):
	with open(p, 'rb') as f:
		return hashlib.sha256(f.read()).hexdigest()


def read(rel):
	with open(os.path.join(HERE, rel), encoding='utf-8') as f:
		return f.read()


def main():
	res = json.loads(json.dumps(analyze.compute(), sort_keys=True))
	check('results.json equals a fresh recomputation', res == json.loads(read('data/results.json')))
	check('PREREG.md is the pushed pre-registration (sha256 d4579c2b...be6e)',
	      sha(os.path.join(HERE, 'PREREG.md')) == 'd4579c2bd47ff4b1583fbd69e34d1f94c7535d19412cea3c9bf3333208f4be6e')
	sib = os.path.join(HERE, '..', 'node-config-history', 'scripts', 'config_history.py')
	if os.path.exists(sib):
		check('scripts/config_history.py is an unchanged copy of node-config-history',
		      sha(sib) == sha(os.path.join(HERE, 'scripts', 'config_history.py')))
	else:
		skip('config_history.py copy', 'folder-only extract')
	check('30 pages, 6 shipped files', res['pages'] == 30 and len(res['shipped']) == 6)
	check('18 blocks: 7 exact, 3 drifted, 8 unrelated', res['counts'] == {'exact': 7, 'drifted': 3, 'unrelated': 8})
	m = {(p, h): n for p, h, n in res['mirrors_exact_now']}
	check('four mirrors exact: Alloy 123, compose 99, monitoring 80, config 75',
	      m == {('monitoring.mdx', 'alloy-config.river'): 123, ('setup-guide.mdx', 'docker-compose.yaml'): 99,
	            ('monitoring.mdx', 'docker-compose-monitoring.yaml'): 80, ('setup-guide.mdx', 'config.yaml'): 75})
	ex = sorted((b['home'], b['lines']) for b in res['blocks'] if b['class'] == 'exact' and b['lines'] < 20)
	check('plus exact overlays clarke 11, bradbury 9 and a 3-line config excerpt',
	      ex == [('bradbury.yaml', 9), ('clarke.yaml', 11), ('config.yaml', 3)])
	dr = [b for b in res['blocks'] if b['class'] == 'drifted']
	check('H1: 3 drifted blocks of 2-12 lines, supported as registered',
	      res['h1']['supported'] and sorted(b['lines'] for b in dr) == [2, 2, 12])
	check('H1 drifts are example values (permits 32, metrics intervals, operatorAddress "0x...")',
	      any('permits: 32' in x for b in dr for x in b['missing'])
	      and any('interval:' in x for b in dr for x in b['missing'])
	      and any('operatorAddress: "0x..."' in x for b in dr for x in b['missing']))
	check('H2 not supported: 4 images, 0 pinned two ways, 3 by digest',
	      not res['h2']['supported'] and len(res['images']) == 4 and res['side_node_version']['digest_pinned_images'] == 3)
	check('H3 supported as registered: only consensus.genesis; template writes it with a <deploy-block> placeholder',
	      res['h3']['unknown_keys'] == ['consensus.genesis']
	      and res['h3_check']['template_genesis_line'].startswith('# genesis: <deploy-block>')
	      and res['h3_check']['genesis_active_in_overlays'])
	check('NC1 89 windows exact', res['nc1'] == {'windows': 89, 'pass': True})
	check('NC2 planted change detected', res['nc2']['pass'])
	check('NC3 planted keys unrelated', res['nc3']['pass'])
	h = res['history']
	check('history: 176 commits 2025-07-20..2026-11-26', (h['commits'], h['first'], h['last']) == (176, '2025-07-20', '2026-11-26'))
	check('history mirrors present in 176/141/71/71 commits',
	      sorted(h['mirrors'].values()) == [71, 71, 141, 176])
	check('3 drift episodes, all config.yaml mirror, 6/6/0 days, none open',
	      [e['days'] for e in h['episodes']] == [6, 6, 0] and h['open_episodes'] == 0
	      and all(e['mirror'] == 'setup-guide.mdx > config.yaml' for e in h['episodes']) and h['max_days'] == 6)
	check('no commit had an image pinned two ways', h['pin_conflict_commits'] == 0)
	sv = res['side_node_version']
	check('side: env.example and the guide set NODE_VERSION=latest while the guide warns against latest',
	      sv['env_example'] == 'NODE_VERSION=latest' and sv['guide_env_block_latest'] and sv['guide_warns_latest']
	      and sv['node_image_refs'] == ['yeagerai/genlayer-node:${NODE_VERSION:-latest}'])
	text = read('README.md') + read('RESULTS.md')
	for ph in ('**7 exact**, **3 drifted**', '18: 7 exact, 3 drifted', 'all **176**', '176 docs commits', 'only 3 times, for at most 6 days',
	           '| 123 |', '| 99 |', '| 80 |', '| 75 |', '89 ten-line windows', '0 transactions'):
		check(f'text quotes "{ph}"', ph in text)
	buf = io.StringIO()
	r = unittest.TextTestRunner(stream=buf, verbosity=0).run(unittest.defaultTestLoader.discover(os.path.join(HERE, 'tests')))
	check(f'unit tests ({r.testsRun})', r.wasSuccessful() and r.testsRun == 5)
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
	n = R.count('FAIL')
	print(f"\n{R.count('PASS')} PASS, {n} FAIL, {R.count('SKIP')} SKIP")
	return 1 if n else 0


if __name__ == '__main__':
	sys.exit(main())
