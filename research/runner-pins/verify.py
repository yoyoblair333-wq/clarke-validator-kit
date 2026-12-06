"""Independent re-check of research/runner-pins. Standard library only, offline.

    python3 -I verify.py

1. Re-derives every result from data/ (release snapshots, template pins, the kit's studionet
   source table) and requires it to equal the committed data/results.json.
2. Checks each number quoted in README.md and RESULTS.md against the recomputed results.
3. Runs the tool's unit tests and checks MANIFEST.sha256.
SKIPs (does not fail) the studionet check if ../direct-mode-in-the-wild is not present.
Exit code 1 on any FAIL.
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
import runner_pins as rp  # noqa: E402

R = []


def check(name, ok, detail=''):
	R.append('PASS' if ok else 'FAIL')
	print(('PASS ' if ok else 'FAIL ') + name + (f'  ({detail})' if detail else ''))


def skip(name, detail=''):
	R.append('SKIP')
	print('SKIP ' + name + (f'  ({detail})' if detail else ''))


def main():
	have_sources = os.path.exists(analyze.SOURCES_CSV)
	if not have_sources:
		analyze.studionet_pins = lambda rels: None
	res = json.loads(json.dumps(analyze.compute()))
	with open(os.path.join(HERE, 'data', 'results.json')) as f:
		committed = json.load(f)
	if have_sources:
		check('results.json equals a fresh recomputation', res == committed)
	else:
		committed['h4'] = None
		check('results.json equals a fresh recomputation (except H4)', res == committed)
		skip('H4 studionet pins', 'research/direct-mode-in-the-wild/data/sources.csv not present')

	rels = res['releases']
	check('20 releases, v0.6.0-rc0 .. v0.6.0-rc19', len(rels) == 20 and rels[0] == 'v0.6.0-rc0' and rels[-1] == 'v0.6.0-rc19')
	a17 = res['archive_sha256']['v0.6.0-rc17']
	check('rc17 archive hashes equal those genvm-memory-sizing recorded',
	      a17['amd64-linux'].startswith('e3066713') and a17['amd64-linux'].endswith('24d9')
	      and a17['universal'].startswith('b786dafe') and a17['universal'].endswith('01f7'))
	check('rc0 has no universal tarball (HTTP 404); its runners ship in the amd64 one',
	      res['archive_sha256']['v0.6.0-rc0']['universal'] == 'HTTP 404')

	h1 = res['h1']
	check('H1 every runner archive matches its content address',
	      h1['match'] == h1['instances'] == 718 and h1['distinct_archives'] == 51,
	      f"{h1['match']}/{h1['instances']}, {h1['distinct_archives']} distinct")
	check('H1 includes the one hard link (rc0) and it also matches', h1['hardlinks'] == 1)
	check('NC1 a flipped bit changes the id for every archive', h1['nc1_flip_detected'] == h1['instances'])
	check('NC2 the other encoding matches no archive', h1['nc2_other_rule_matches'] == 0)

	bad = {t: v for t, v in res['h2'].items() if v['registered_not_shipped'] or v['shipped_not_registered']}
	check('H2 registries and shipped archives agree in all 20 releases', not bad, str(bad) if bad else '')

	lines = res['lines_by_release']
	v03_present = [t for t in rels if any(x.startswith('v0.3') for x in lines[t])]
	check('a v0.3 executor line ships in rc0..rc17 and in no later release',
	      v03_present == rels[:18] and not any(x.startswith('v0.3') for x in lines['v0.6.0-rc18'] + lines['v0.6.0-rc19']))
	v04_present = [t for t in rels if any(x.startswith('v0.4') for x in lines[t])]
	check('a v0.4 executor line ships from rc12 on', v04_present == rels[12:])
	reg02 = {(rp.archive_members(rp.load_release(t))['executor/v0.2.17/data/all.json']['sha256'],
	          rp.archive_members(rp.load_release(t))['executor/v0.2.17/data/latest.json']['sha256']) for t in rels}
	n02 = sum(len(v) for v in rp.load_release(rels[0])['registries']['v0.2.17']['runners'].values())
	check('the v0.2.17 all.json and latest.json are byte-identical in all 20 releases (25 runners)',
	      len(reg02) == 1 and n02 == 25)

	step = {s['to']: s for s in res['upgrade_steps']}['v0.6.0-rc18']
	check('rc17 -> rc18 removes the v0.3.0 line and 3 runners only v0.3 used',
	      'v0.3.0' in step['lines_removed'] and len(step['runners_removed']) == 3
	      and sorted(x.split(':')[0] for x in step['runners_removed']) == ['py-genlayer', 'py-genlayer-multi', 'py-lib-genlayer-std'])
	hist = res['history']
	v03_py = [k for k, v in hist.items() if k.startswith('py-genlayer:')
	          and any('genvm/executor/v0.3' in f for f in sum(v.values(), []))
	          and not any('genvm/executor/v0.4' in f for f in sum(v.values(), []))]
	check('3 py-genlayer hashes were ever v0.3-only; none ships in rc19',
	      len(v03_py) == 3 and not any('v0.6.0-rc19' in hist[k] for k in v03_py), ', '.join(k[12:20] for k in v03_py))
	rel = res['h3_relabeled']
	check('H3 fails as predicted: 7 runners change fork set (v0.3 -> v0.3|v0.4 -> v0.4)',
	      len(rel) == 7 and all(set(map(tuple, v.values())) == {('genvm/executor/v0.3',),
	                                                           ('genvm/executor/v0.3', 'genvm/executor/v0.4'),
	                                                           ('genvm/executor/v0.4',)} for v in rel.values()))
	kz = 'py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0'
	check('kzybg95x first ships in rc12 and only ever under the v0.4 fork',
	      list(hist[kz])[0] == 'v0.6.0-rc12' and all(v == ['genvm/executor/v0.4'] for v in hist[kz].values()))

	if have_sources:
		h4 = res['h4']
		check('H4 2,295 of 2,295 concrete py-genlayer studionet pins ship in rc19',
		      h4['concrete_py_genlayer'] == h4['concrete_py_genlayer_in_last'] == 2295)
		check('H4 all 2,306 concrete pins ship in rc19; 2,294 in every release (the 12 kzybg95x pins since rc12)',
		      h4['concrete_all'] == h4['concrete_all_in_last'] == 2306 and h4['concrete_all_in_every_release'] == 2294
		      and h4['distinct_pins'].get(kz) == 12)
		check('studionet sources: 2,736 rows, 424 tag pins', h4['sources'] == 2736 and h4['kinds'].get('tag') == 424)

	h5 = res['h5']
	ok = True
	exp = {
		('genlayer-docs', 'py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6'): (25, 20),
		('genlayer-docs', 'py-lib-genlayermodelwrappers:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6'): (2, 0),
		('genlayer-project-boilerplate', 'py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6'): (4, 20),
		('genlayer-studio@v0.123.6', kz): (35, 8),
		('genlayer-studio@main', 'py-genlayer:9b8kjyda2ycxyq4ea6g4yfpnydxhd52gqba5rb8dw7krkh5mn9p0'): (33, 3),
	}
	for (repo, pin), (occ, n) in exp.items():
		e = h5[repo]['pins'][pin]
		ok &= e['occurrences'] == occ and len(e['ships_in']) == n
	check('H5 template pins: docs/boilerplate 1jb45aa8 in 20/20, Studio v0.123.6 kzybg95x in 8, Studio main 9b8kjyda in 3 (rc0-rc2), docs modelwrappers in 0', ok)
	check('genlayer-cli template pins a tag (py-genlayer:test)', h5['genlayer-cli']['pins']['py-genlayer:test']['kind'] == 'tag')
	check('NC3 a planted pin ships in 0 releases', res['nc']['nc3_planted_pin_releases'] == 0)
	check('NC4 :test and :latest are tag pins', res['nc']['nc4_tag_kinds'] == ['tag', 'tag'])

	# numbers quoted in the prose
	prose = open(os.path.join(HERE, 'README.md')).read() + open(os.path.join(HERE, 'RESULTS.md')).read()
	for s in ['718', '51 distinct', '2,295', '2,306', '424', '25 runners', 'rc18', '9b8kjyda', 'kzybg95x', 'babwp9t3']:
		check(f'prose quotes "{s}"', s in prose)

	suite = unittest.defaultTestLoader.discover(os.path.join(HERE, 'tests'))
	out = io.StringIO()
	r = unittest.TextTestRunner(stream=out, verbosity=0).run(suite)
	check('tool unit tests pass', r.wasSuccessful() and r.testsRun == 14, f'{r.testsRun} tests')

	man = os.path.join(HERE, 'MANIFEST.sha256')
	bad = []
	with open(man) as f:
		for line in f:
			h, p = line.split(None, 1)
			p = p.strip()
			fp = os.path.join(HERE, p)
			if not os.path.exists(fp) or hashlib.sha256(open(fp, 'rb').read()).hexdigest() != h:
				bad.append(p)
	check('MANIFEST.sha256 matches', not bad, ', '.join(bad))
	ips = [p for p in analyze_files() if re.search(rb'\b(?:\d{1,3}\.){3}\d{1,3}\b', open(p, 'rb').read())]
	check('no IPv4-like strings in the folder', not ips, ', '.join(os.path.relpath(p, HERE) for p in ips))

	n_fail = R.count('FAIL')
	print(f'\n{R.count("PASS")} pass, {n_fail} fail, {R.count("SKIP")} skip')
	return 1 if n_fail else 0


def analyze_files():
	out = []
	for dp, dn, fn in os.walk(HERE):
		dn[:] = [d for d in dn if d != '__pycache__']
		out += [os.path.join(dp, n) for n in fn if not n.endswith('.pyc')]
	return sorted(out)


if __name__ == '__main__':
	sys.exit(main())
