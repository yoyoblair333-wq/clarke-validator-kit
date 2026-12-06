#!/usr/bin/env python3
"""Compute every number in RESULTS.md from data/ and write data/results.json.

    python3 -I scripts/analyze.py          # writes data/results.json
    python3 -I scripts/analyze.py --check  # compare only
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import config_history as ch  # noqa: E402

DATA = os.path.join(ROOT, 'data')


def compute():
	index = ch.load_index()
	rels = [x['release'] for x in index]
	logs = ch.changelogs()
	res = {'releases': rels}
	res['template_sha256_ok'] = all(
		hashlib.sha256(ch.template(x['release']).encode()).hexdigest() == x['sha256'] for x in index)
	res['active_key_counts'] = {r: len(ch.active_keys(ch.template(r))) for r in rels}
	res['optional_key_counts'] = {r: len(ch.optional_keys(ch.template(r))) for r in rels}

	steps = []
	tot = {c: {'n': 0, 'unmentioned': 0, 'unmentioned_strict': 0} for c in ('added', 'removed', 'changed')}
	for a, b in zip(rels, rels[1:]):
		r = ch.step_report(a, b, logs)
		row = {'from': a, 'to': b, 'changelogs': r['changelogs'],
		       'spans': next(x['spans'] for x in index if x['release'] == b)}
		for c in ('added', 'removed', 'changed'):
			keys = r['active'][c]
			un = [k for k in keys if not r['mentioned'][c][k][0]]
			un_s = [k for k in keys if not r['mentioned'][c][k][1]]
			row[c] = keys
			row[c + '_unmentioned'] = un
			tot[c]['n'] += len(keys)
			tot[c]['unmentioned'] += len(un)
			tot[c]['unmentioned_strict'] += len(un_s)
		row['values'] = {k: [json.dumps(v[0], default=str), json.dumps(v[1], default=str)] for k, v in r['values'].items()}
		row['renames'] = r['active']['renames']
		row['optional_added'] = r['optional']['added']
		row['optional_removed'] = r['optional']['removed']
		row['active_changes'] = len(r['active']['added']) + len(r['active']['removed']) + len(r['active']['changed'])
		steps.append(row)
	res['steps'] = steps
	res['totals'] = tot

	frac = lambda c: round(tot[c]['unmentioned'] / tot[c]['n'], 4) if tot[c]['n'] else None
	res['h1'] = {'removed': tot['removed']['n'], 'unmentioned': tot['removed']['unmentioned'],
	             'fraction': frac('removed'), 'supported': (frac('removed') or 0) >= 0.30}
	res['h2'] = {'changed': tot['changed']['n'], 'unmentioned': tot['changed']['unmentioned'],
	             'fraction': frac('changed'), 'supported': (frac('changed') or 0) >= 0.30}
	big = max(steps, key=lambda s: s['active_changes'])
	rc1 = next(s for s in steps if s['to'] == 'v0.6.0-rc.1')
	res['h3'] = {'largest_step': big['to'], 'largest_changes': big['active_changes'],
	             'rc1_changes': rc1['active_changes'],
	             'supported': all(rc1['active_changes'] > s['active_changes'] for s in steps if s is not rc1)}
	head = rels[-1]
	opt_only = sorted(set(ch.optional_keys(ch.template(head))) - set(ch.active_keys(ch.template(head))))
	res['h4'] = {'optional_only': opt_only, 'n': len(opt_only), 'supported': len(opt_only) >= 10}

	# Post-hoc (A3, not pre-registered): split changes into deployment values and behaviour
	def deployment(key, values):
		leaf = key.rsplit('.', 1)[-1]
		if leaf in ('genesis', 'root_dir', 'consensusaddress') or 'address' in leaf.lower():
			return True
		return any(isinstance(v, str) and (v.startswith('"0x') or v.startswith('"TODO')) for v in values)
	ph = {'changed_behaviour': [], 'changed_deployment': [], 'removed_address_keys': []}
	for st in steps:
		for k in st['changed']:
			rec = [st['to'], k] + st['values'][k] + [k not in st['changed_unmentioned']]
			ph['changed_deployment' if deployment(k, st['values'][k]) else 'changed_behaviour'].append(rec)
		for k in st['removed']:
			if 'address' in k.rsplit('.', 1)[-1].lower():
				ph['removed_address_keys'].append([st['to'], k, k not in st['removed_unmentioned']])
	res['posthoc'] = ph
	res['v041_rollup_rename'] = {
		'removed': [k for k in steps[3]['removed'] if k.startswith('rollup.')],
		'added': [k for k in steps[3]['added'] if k.startswith('rollup.')],
		'notes_name_zksyncurl': any('zksyncurl' in logs[v].lower() for v in steps[3]['changelogs']),
		'notes': steps[3]['changelogs']}

	# NC1: self-diff
	res['nc1'] = {'pass': all(not any(ch.diff(ch.active_keys(ch.template(r)), ch.active_keys(ch.template(r))).values())
	                          for r in rels)}
	# NC2: planted edits on the v0.6.0 template
	with open(os.path.join(DATA, 'nc2_planted.yaml'), encoding='utf-8') as f:
		planted = ch.active_keys(f.read())
	d = ch.diff(ch.active_keys(ch.template('v0.6.0')), planted)
	exp = {'added': ['logging.file.max_backups'], 'removed': ['logging.file.maxbackups', 'node.ops.port'],
	       'changed': ['logging.file.maxage'], 'renames': [['logging.file.maxbackups', 'logging.file.max_backups']]}
	res['nc2'] = {'got': d, 'expected': exp, 'pass': d == exp}
	# NC3: mention test
	res['nc3'] = {'pass': ch.mentioned('consensus.planted_key', ['- New `planted_key` option'])
	              and not ch.mentioned('logging.level', ['levelling of the sync loop'])
	              and ch.mentioned('consensus.chainid', ['set GENLAYERNODE_CONSENSUS_CHAINID'])}
	# NC4: operator check of the v0.5.14 template against v0.6.0
	i14, i60 = rels.index('v0.5.14'), rels.index('v0.6.0')
	removed, added = set(), set()
	for s in steps[i14:i60]:
		removed |= set(s['removed'])
		added |= set(s['added'])
	expect_unknown = sorted(k for k in removed - added
	                        if k not in ch.optional_keys(ch.template('v0.6.0')))
	chk = ch.check(ch.template('v0.5.14'), 'v0.6.0')
	res['nc4'] = {'unknown': chk['unknown'], 'expected': expect_unknown, 'pass': chk['unknown'] == expect_unknown,
	              'missing': chk['missing']}
	return res


def main():
	res = json.loads(json.dumps(compute(), sort_keys=True, default=str))
	path = os.path.join(DATA, 'results.json')
	if '--check' in sys.argv:
		with open(path) as f:
			ok = json.load(f) == res
		print('results.json matches' if ok else 'results.json DIFFERS')
		return 0 if ok else 1
	with open(path, 'w') as f:
		json.dump(res, f, indent=1, sort_keys=True)
		f.write('\n')
	print(json.dumps({k: v for k, v in res.items() if k[:1] in 'hn' and k != 'nc4'}, indent=1)[:3000])
	return 0


if __name__ == '__main__':
	sys.exit(main())
