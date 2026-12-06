#!/usr/bin/env python3
"""Compute every result of the runner-pins study from data/ and write data/results.json.

    python3 -I scripts/analyze.py

Inputs: data/releases/*.json (fetch_release.py), data/template_pins.json (collect_pins.py),
and the kit's committed ../direct-mode-in-the-wild/data/sources.csv (runner column only).
Standard library only; verify.py imports compute() and re-derives the same numbers.
"""
import collections
import csv
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import runner_pins as rp  # noqa: E402

ROOT = os.path.dirname(HERE)
SOURCES_CSV = os.path.join(ROOT, '..', 'direct-mode-in-the-wild', 'data', 'sources.csv')
CURRENT_TEMPLATES = ('genlayer-docs', 'genlayer-project-boilerplate', 'genlayer-studio@v0.123.6',
                     'genlayer-cli')


def content_addresses(rels):
	"""H1 and NC1/NC2 over every runner archive instance in every release."""
	inst = ok = 0
	distinct = {}
	wrong_rule = 0
	flipped_detected = 0
	hardlinks = 0
	for t in rels:
		mem = rp.archive_members(rp.load_release(t))
		for n, m in mem.items():
			aid = rp.archive_id(n)
			if not aid:
				continue
			inst += 1
			name, hid, enc = aid
			sha = rp.member_sha256(mem, m)
			if m.get('linkname'):
				hardlinks += 1
			if rp.expected_id(sha, enc) == hid:
				ok += 1
			distinct[(name, hid)] = sha
			# NC2: the other encoding must never match
			other = 'gvm32' if enc == 'nix32' else 'nix32'
			if rp.expected_id(sha, other) == hid:
				wrong_rule += 1
			# NC1: one flipped bit in the digest must change the id
			d = bytearray(bytes.fromhex(sha))
			d[0] ^= 1
			if rp.expected_id(d.hex(), enc) != hid:
				flipped_detected += 1
	return {'instances': inst, 'match': ok, 'distinct_archives': len(distinct),
	        'hardlinks': hardlinks, 'nc1_flip_detected': flipped_detected, 'nc2_other_rule_matches': wrong_rule}


def consistency(rels):
	"""H2: registry entries vs shipped archives, per release."""
	out = {}
	for t in rels:
		r = rp.load_release(t)
		arch = set()
		for n in rp.archive_members(r):
			aid = rp.archive_id(n)
			if aid:
				arch.add((aid[0], aid[1]))
		reg = set(rp.shipped(r))
		out[t] = {'archives': len(arch), 'registered': len(reg),
		          'registered_not_shipped': len(reg - arch), 'shipped_not_registered': len(arch - reg)}
	return out


def history(rels):
	"""Per (runner, hash): releases that ship it and the normalised fork set in each."""
	h = collections.OrderedDict()
	for t in rels:
		for k, forks in rp.shipped_forks(rp.load_release(t)).items():
			h.setdefault(f'{k[0]}:{k[1]}', {})[t] = list(forks)
	return h


def lines_by_release(rels):
	return {t: sorted(rp.load_release(t)['registries']) for t in rels}


def upgrade_steps(rels):
	steps = []
	for a, b in zip(rels, rels[1:]):
		sa, sb = rp.shipped_forks(rp.load_release(a)), rp.shipped_forks(rp.load_release(b))
		la, lb = set(rp.load_release(a)['registries']), set(rp.load_release(b)['registries'])
		removed = sorted(f'{k[0]}:{k[1]}' for k in set(sa) - set(sb))
		added = sorted(f'{k[0]}:{k[1]}' for k in set(sb) - set(sa))
		relabeled = sorted(f'{k[0]}:{k[1]}' for k in set(sa) & set(sb) if sa[k] != sb[k])
		steps.append({'from': a, 'to': b, 'lines_removed': sorted(la - lb), 'lines_added': sorted(lb - la),
		              'runners_removed': removed, 'runners_added': added, 'runners_relabeled': relabeled})
	return steps


def studionet_pins(rels):
	"""H4 from the kit's committed source table (runner column only)."""
	with open(SOURCES_CSV, newline='') as f:
		rows = list(csv.DictReader(f))
	last = rp.shipped(rp.load_release(rels[-1]))
	every = [rp.shipped(rp.load_release(t)) for t in rels]
	counts = collections.Counter()
	concrete_py = concrete_py_ship = 0
	concrete_all = concrete_all_ship = concrete_all_every = 0
	by_pin = collections.Counter(r['runner'] for r in rows)
	for r in rows:
		kind, name, h = rp.classify_pin(r['runner']) if r['runner'] else ('empty', None, None)
		counts[kind] += 1
		if kind == 'concrete':
			concrete_all += 1
			ships = (name, h) in last
			concrete_all_ship += ships
			concrete_all_every += all((name, h) in s for s in every)
			if name == 'py-genlayer':
				concrete_py += 1
				concrete_py_ship += ships
	return {'sources': len(rows), 'kinds': dict(sorted(counts.items())),
	        'concrete_py_genlayer': concrete_py, 'concrete_py_genlayer_in_last': concrete_py_ship,
	        'concrete_all': concrete_all, 'concrete_all_in_last': concrete_all_ship,
	        'concrete_all_in_every_release': concrete_all_every,
	        'distinct_pins': {k: v for k, v in sorted(by_pin.items(), key=lambda x: (-x[1], x[0]))},
	        'sources_csv_sha256': hashlib.sha256(open(SOURCES_CSV, 'rb').read()).hexdigest()}


def template_pins(rels):
	"""H5: each repository's distinct pins and where they ship."""
	with open(os.path.join(ROOT, 'data', 'template_pins.json')) as f:
		pins = json.load(f)
	ships = {t: rp.shipped(rp.load_release(t)) for t in rels}
	out = collections.OrderedDict()
	for rec in pins:
		repo = out.setdefault(rec['repo'], {'commit': rec['commit'], 'pins': collections.OrderedDict()})
		e = repo['pins'].setdefault(rec['pin'], {'occurrences': 0, 'first': f'{rec["path"]}:{rec["line"]}'})
		e['occurrences'] += 1
	for repo in out.values():
		for pin, e in repo['pins'].items():
			kind, name, h = rp.classify_pin(pin)
			e['kind'] = kind
			if kind == 'concrete':
				e['ships_in'] = [t for t in rels if (name, h) in ships[t]]
				e['in_last'] = rels[-1] in e['ships_in']
	return out


def negative_controls(rels):
	planted = ('py-genlayer', rp.gvm32(hashlib.sha256(b'runner-pins planted control').digest()))
	nc3 = sum(planted in rp.shipped(rp.load_release(t)) for t in rels)
	nc4 = [rp.classify_pin('py-genlayer:test')[0], rp.classify_pin('py-genlayer:latest')[0]]
	return {'nc3_planted_pin_releases': nc3, 'nc4_tag_kinds': nc4}


def compute():
	rels = rp.release_names()
	hist = history(rels)
	relabeled = {k: v for k, v in hist.items() if len({tuple(x) for x in v.values()}) > 1}
	res = {
		'releases': rels,
		'lines_by_release': lines_by_release(rels),
		'archive_sha256': {t: {k: a.get('archive_sha256') or f'HTTP {a["http_status"]}'
		                       for k, a in rp.load_release(t)['archives'].items()} for t in rels},
		'h1': content_addresses(rels),
		'h2': consistency(rels),
		'history': hist,
		'h3_relabeled': relabeled,
		'upgrade_steps': upgrade_steps(rels),
		'h4': studionet_pins(rels),
		'h5': template_pins(rels),
		'nc': negative_controls(rels),
	}
	return res


def main():
	res = compute()
	with open(os.path.join(ROOT, 'data', 'results.json'), 'w') as f:
		json.dump(res, f, indent=1, sort_keys=False)
		f.write('\n')
	h1 = res['h1']
	print(f"H1 {h1['match']}/{h1['instances']} archive instances, {h1['distinct_archives']} distinct")
	print('H2 problems:', sum(v['registered_not_shipped'] + v['shipped_not_registered'] for v in res['h2'].values()))
	print('H3 relabeled:', len(res['h3_relabeled']))
	print('H4', res['h4']['concrete_py_genlayer_in_last'], '/', res['h4']['concrete_py_genlayer'], res['h4']['kinds'])
	for repo, v in res['h5'].items():
		for pin, e in v['pins'].items():
			print('H5', repo, pin[:40], e['kind'], e.get('ships_in', [None])[:1], e.get('ships_in', [None])[-1:], e['occurrences'])
	for s in res['upgrade_steps']:
		if s['lines_removed'] or s['runners_removed'] or s['lines_added']:
			print(s['from'], '->', s['to'], s['lines_removed'], s['lines_added'], len(s['runners_removed']), len(s['runners_added']), len(s['runners_relabeled']))
	print(res['nc'])


if __name__ == '__main__':
	main()
