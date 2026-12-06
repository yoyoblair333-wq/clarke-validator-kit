"""Independent re-check of research/node-config-history. Python 3 + PyYAML, offline.

    python3 -I verify.py

Recomputes every result from data/ and requires it to equal data/results.json, checks the
numbers quoted in README.md and RESULTS.md, the template hashes, the pre-registration hash,
the unit tests and MANIFEST.sha256. Exit code 1 on any FAIL.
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
import config_history as ch  # noqa: E402

R = []


def check(name, ok, detail=''):
	R.append('PASS' if ok else 'FAIL')
	print(('PASS ' if ok else 'FAIL ') + name + (f'  ({detail})' if detail else ''))


def sha(path):
	with open(path, 'rb') as f:
		return hashlib.sha256(f.read()).hexdigest()


def read(rel):
	with open(os.path.join(HERE, rel), encoding='utf-8') as f:
		return f.read()


def frozen_optional_count(text):
	"""The optional-key rule exactly as frozen in PREREG (no scalar-parent guard), for A1."""
	stack, n = [], set()
	for line in text.splitlines():
		m = ch._ACTIVE.match(line)
		if m and not line.lstrip().startswith('#'):
			col, key, com = len(m.group(1)), m.group(2), False
		else:
			m = ch._COMMENTED.match(line)
			if not (m and ch._VALUE_OK.match(m.group(4))):
				continue
			col, key, com = len(m.group(1)) + len(m.group(2)) - 1, m.group(3), True
		while stack and stack[-1][0] >= col:
			stack.pop()
		stack.append((col, key))
		if com:
			n.add('.'.join(k for _, k in stack))
	return n


def main():
	res = json.loads(json.dumps(analyze.compute(), sort_keys=True, default=str))
	check('results.json equals a fresh recomputation', res == json.loads(read('data/results.json')))
	check('PREREG.md is the pushed pre-registration (sha256 f3519a96...9310)',
	      sha(os.path.join(HERE, 'PREREG.md')) == 'f3519a9641e7b4f920e5fde2c50829541ac71cb728d96346a799ebb5ef1c9310')
	idx = ch.load_index()
	prereg = read('PREREG.md')
	check('18 templates, each matching its recorded sha256', len(idx) == 18 and res['template_sha256_ok'])
	check('every template commit is the one frozen in PREREG',
	      all(x['commit'][:7] in prereg for x in idx[:-1]) and idx[-1]['commit'].startswith('a171ba9e'))
	check('41 changelog pages', len(ch.changelogs()) == 41)
	counts = res['active_key_counts']
	check('active keys per template 61..75, today 75',
	      min(counts.values()) == 61 and max(counts.values()) == 75 and counts['docs-a171ba9'] == 75)

	t = res['totals']
	check('totals: 43 added (30/36 unnamed), 36 removed (26/31), 16 changed (10/10)',
	      t == {'added': {'n': 43, 'unmentioned': 30, 'unmentioned_strict': 36},
	            'removed': {'n': 36, 'unmentioned': 26, 'unmentioned_strict': 31},
	            'changed': {'n': 16, 'unmentioned': 10, 'unmentioned_strict': 10}})
	check('H1 supported: 26/36 = 72.2%', res['h1'] == {'removed': 36, 'unmentioned': 26, 'fraction': 0.7222, 'supported': True})
	check('H2 supported: 10/16 = 62.5%', res['h2'] == {'changed': 16, 'unmentioned': 10, 'fraction': 0.625, 'supported': True})
	check('H3 supported: rc.1 step has 34 changes, the most', res['h3']['supported'] and res['h3']['rc1_changes'] == 34)
	check('H4 supported: 49 keys only as commented examples today', res['h4']['n'] == 49 and res['h4']['supported'])
	head = ch.template('docs-a171ba9')
	fro = frozen_optional_count(head) - set(ch.active_keys(head))
	check('A1: the frozen optional rule gives at least as many (49+) optional-only keys', len(fro) >= 49, f'{len(fro)} under the frozen rule')

	st = {s['to']: s for s in res['steps']}
	s41 = st['v0.4.1']
	check('v0.4.1 renames rollup.zksync*url to rollup.genlayerchain*url, unnamed in v0.4.0/v0.4.1 notes',
	      res['v041_rollup_rename']['removed'] == ['rollup.zksyncurl', 'rollup.zksyncwebsocketurl']
	      and res['v041_rollup_rename']['added'] == ['rollup.genlayerchainrpcurl', 'rollup.genlayerchainwebsocketurl']
	      and not res['v041_rollup_rename']['notes_name_zksyncurl']
	      and {'rollup.zksyncurl', 'rollup.zksyncwebsocketurl'} <= set(s41['removed_unmentioned'])
	      and s41['changelogs'] == ['v0.4.0', 'v0.4.1'])
	check('v0.4.1 replaces genvm.manage_modules with start_manager and drops bin_dir, unnamed',
	      ['genvm.manage_modules', 'genvm.start_manager'] in s41['renames']
	      and {'genvm.manage_modules', 'genvm.bin_dir'} <= set(s41['removed_unmentioned']))
	k = 'node.rpc.endpoints.methods.eth_sendRawTransaction'
	check('v0.4.1 eth_sendRawTransaction false -> true, unnamed',
	      s41['values'].get(k) == ['false', 'true'] and k in s41['changed_unmentioned'])
	ph = res['posthoc']
	check('post hoc: 4 behaviour defaults (1 unnamed), 12 deployment values',
	      len(ph['changed_behaviour']) == 4 and len(ph['changed_deployment']) == 12
	      and [r[1] for r in ph['changed_behaviour'] if not r[4]] == [k])
	s58 = st['v0.5.8']
	meth = [x for x in s58['removed'] if x.startswith('node.rpc.endpoints.methods')]
	check('v0.5.8 removes the 12-key per-method list, 10 unnamed',
	      len(meth) == 12 and len([x for x in meth if x in s58['removed_unmentioned']]) == 10)
	check('v0.6.0 notes say the node ignores the old RPC groups form',
	      'the node ignores the old form' in ch.changelogs()['v0.6.0'])
	check('5 contract-address keys removed (3 in v0.3.9, 2 in v0.5.0), none named',
	      [r[0] for r in ph['removed_address_keys']] == ['v0.3.9'] * 3 + ['v0.5.0'] * 2
	      and not any(r[2] for r in ph['removed_address_keys']))
	rc1 = st['v0.6.0-rc.1']
	check('rc.1: permits 8->32 and sync_permits 64->256',
	      rc1['values']['genvm.permits'] == ['8', '32'] and rc1['values']['genvm.sync_permits'] == ['64', '256'])

	check('NC1 self-diff gives 0 changes', res['nc1']['pass'])
	check('NC2 planted rename, change and deletion recovered exactly', res['nc2']['pass'])
	check('NC3 mention test', res['nc3']['pass'])
	check('NC4 v0.5.14 vs v0.6.0: 8 unknown, 19 missing', res['nc4']['pass']
	      and len(res['nc4']['unknown']) == 8 and len(res['nc4']['missing']) == 19)

	text = read('README.md') + read('RESULTS.md')
	for phrase in ('36 keys removed and 16 defaults changed', '26 of the removals (72%)', '10 of the default changes (62.5%)',
	               '| Keys removed | **36** | **26 (72.2%)** | 31 |', '| Defaults changed | **16** | **10 (62.5%)** | 10 |',
	               '| Keys added | 43 | 30 | 36 |', '34 active-key changes', '49 keys only as commented examples',
	               '8 UNKNOWN keys', 'and 19 MISSING', '(12 keys, 10 unnamed)', 'Active keys per template: 61 to 75; today 75',
	               '41 changelog files', '0 transactions'):
		check(f'text quotes "{phrase}"', phrase in text)

	buf = io.StringIO()
	r = unittest.TextTestRunner(stream=buf, verbosity=0).run(unittest.defaultTestLoader.discover(os.path.join(HERE, 'tests')))
	check(f'unit tests ({r.testsRun})', r.wasSuccessful() and r.testsRun == 8)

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
	print(f"\n{R.count('PASS')} PASS, {n_fail} FAIL")
	return 1 if n_fail else 0


if __name__ == '__main__':
	sys.exit(main())
