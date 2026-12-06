"""Independent re-check of research/executor-label-drift. Standard library only, offline.

    python3 -I verify.py

Re-derives every result from data/revisions.json (and ../runner-pins/data/releases for binary hashes)
and requires it to equal data/results.json; checks the README's numbers; checks MANIFEST.sha256.
"""
import hashlib
import json
import os
import re
import sys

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
	have = os.path.isdir(analyze.PINS)
	res = json.loads(json.dumps(analyze.compute()))
	com = json.load(open(os.path.join(HERE, 'data', 'results.json')))
	if have:
		check('results.json equals a fresh recomputation', res == com)
	else:
		keys = ('h4_registry_sha256_distinct', 'binary_sha256_distinct', 'binary_by_release', 'same_commit_different_binary')
		check('results.json equals a fresh recomputation (except binary hashes)',
		      {k: v for k, v in res.items() if k not in keys} == {k: v for k, v in com.items() if k not in keys})
		skip('binary and registry hashes', '../runner-pins/data/releases not present')
	d = json.load(open(os.path.join(HERE, 'data', 'revisions.json')))
	rels = d['releases']
	check('20 releases; rc0 has no executors/v0.2.x submodule', len(rels) == 20 and rels[0]['commit'] is None
	      and all(r['commit'] for r in rels[1:]))
	check('12 distinct source commits in 19 releases', res['distinct_commits'] == 12 and res['releases_with_submodule'] == 19)
	check('11 source changes; 9 touch runtime code (H1)', res['commit_changes'] == 11 and len(res['h1_runtime_changes']) == 9)
	w = [v for _, vs in res['h2_wasmtime_by_release'] for v in vs]
	steps = sum(1 for a, b in zip(res['h2_wasmtime_by_release'], res['h2_wasmtime_by_release'][1:]) if a[1] != b[1])
	check('H2 wasmtime 42.0.1 -> 48.0.1 -> 48.0.3 -> 48.0.8 -> 48.0.10, changed in 4 steps',
	      res['h2_wasmtime_versions'] == ['42.0.1', '48.0.1', '48.0.3', '48.0.8', '48.0.10'] and steps == 4 and len(w) == 19)
	check('5 rebases of the vendored patches', len(res['vendored_changes']) == 5)
	check('H3 encoding paths changed in 2 steps, incl. rfc3339.rs at rc16->rc17',
	      len(res['h3_encoding_changes']) == 2 and 'executor/crates/calldata/src/codec/rfc3339.rs' in res['h3_encoding_changes']['v0.6.0-rc16->v0.6.0-rc17'])
	sub = {p['to']: p.get('subjects', []) for p in d['pairs']}
	check('rc17 step subject names the chrono -> jiff swap', any('replace chrono with jiff' in s for s in sub['v0.6.0-rc17']))
	check('2 non-ancestor steps (rc4->rc5, rc5->rc6)', res['non_ancestor_steps'] == ['v0.6.0-rc4->v0.6.0-rc5', 'v0.6.0-rc5->v0.6.0-rc6'])
	if have:
		check('H4 the v0.2.17 registry file has 1 sha256 in 20 releases', res['h4_registry_sha256_distinct'] == 1)
		check('17 distinct shipped binaries in 20 releases', res['binary_sha256_distinct'] == 17)
		nr = res['same_commit_different_binary']
		check('4 commits shipped twice or more, each with different binaries; 3 builds of 4efc78f3',
		      len(nr) == 4 and len(set(nr['4efc78f3'].values())) == 3)
	same = [p for p in res['pairs'] if p['same_commit']]
	check('NC1 7 same-commit pairs, all empty diffs', len(same) == 7 and res['nc1_same_commit_pairs_empty'])
	check('NC2 self-diff empty; classifier puts src in runtime and tests in tests',
	      res['nc2_self_diff_lines'] == 0 and res['nc2_classifier'] == ['runtime', 'tests'])
	readme = open(os.path.join(HERE, 'README.md')).read()
	for s in ['12 different source revisions', '17 different binaries', '9 of the 11', '42.0.1', '48.0.10', '7 pairs', '2,277']:
		check(f'README quotes "{s}"', s in readme)
	bad = []
	for line in open(os.path.join(HERE, 'MANIFEST.sha256')):
		h, p = line.split(None, 1)
		fp = os.path.join(HERE, p.strip())
		if not os.path.exists(fp) or hashlib.sha256(open(fp, 'rb').read()).hexdigest() != h:
			bad.append(p.strip())
	check('MANIFEST.sha256 matches', not bad, ', '.join(bad))
	ips = [n for dp, dn, fn in os.walk(HERE) for n in fn
	       if re.search(rb'\b(?:\d{1,3}\.){3}\d{1,3}\b', open(os.path.join(dp, n), 'rb').read())]
	check('no IPv4-like strings', not ips, ', '.join(ips))
	n = R.count('FAIL')
	print(f'\n{R.count("PASS")} pass, {n} fail, {R.count("SKIP")} skip')
	return 1 if n else 0


if __name__ == '__main__':
	sys.exit(main())
