#!/usr/bin/env python3
"""config_history: what changed in the node's config.yaml template between releases, and
whether the release notes said so. Needs PyYAML (python3-yaml), nothing else.

    # every key added, removed or re-defaulted between two releases, with changelog lines
    python3 config_history.py diff --from v0.5.14 --to v0.6.0

    # check your own config.yaml against a release (prints key paths only, never your values)
    python3 config_history.py check --mine /opt/genlayer/current/configs/node/config.yaml --to v0.6.0

    python3 config_history.py releases
"""
import argparse
import difflib
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), 'data')

# ---------------------------------------------------------------- parsing


def active_keys(text):
	"""{dotted path: value} for every mapping path in the YAML; lists and scalars are values."""
	out = {}

	def walk(o, pre):
		if isinstance(o, dict):
			if not o and pre:
				out[pre] = {}
			for k, v in o.items():
				p = f'{pre}.{k}' if pre else str(k)
				if isinstance(v, dict) and v:
					out[p] = None  # a parent key
					walk(v, p)
				else:
					out[p] = v
	walk(yaml.safe_load(text) or {}, '')
	return out


_ACTIVE = re.compile(r'^(\s*)([A-Za-z_][A-Za-z0-9_]*):(\s|$)')
_COMMENTED = re.compile(r'^(\s*)#( +)([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$')
_VALUE_OK = re.compile(r'''^(?:"[^"]*"|'[^']*'|-?[0-9][0-9_.]*[a-zA-Z]{0,2}|true|false|null|\[\]|\{\})?\s*(?:#.*)?$''')


def optional_keys(text):
	"""{dotted path: raw value} for keys shown only as commented examples (heuristic layer).

	Nesting: the column of the '#' plus the spaces after it, minus one. A commented key whose
	parent would be an active key holding a scalar is an example block written inside prose,
	not an optional key; it and its children are discarded (amendment A1)."""
	out = {}
	stack = []  # (column, key, kind) with kind in active-map, active-scalar, commented, discarded
	for line in text.splitlines():
		m = _ACTIVE.match(line)
		col = None
		if m and not line.lstrip().startswith('#'):
			col, key = len(m.group(1)), m.group(2)
			rest = line[m.end():].split(' #')[0].strip()
			kind = 'active-map' if rest == '' else 'active-scalar'
		else:
			m = _COMMENTED.match(line)
			if not (m and _VALUE_OK.match(m.group(4))):
				continue
			col = len(m.group(1)) + len(m.group(2)) - 1
			key = m.group(3)
			kind = 'commented'
		while stack and stack[-1][0] >= col:
			stack.pop()
		if kind == 'commented' and stack and stack[-1][2] in ('active-scalar', 'discarded'):
			kind = 'discarded'
		stack.append((col, key, kind))
		if kind == 'commented':
			path = '.'.join(k for _, k, _ in stack)
			out[path] = m.group(4).split(' #')[0].strip()
	return out


# ---------------------------------------------------------------- diff


def _same(a, b):
	return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def diff(old, new):
	"""Changes between two {path: value} maps (parents carry None)."""
	added = sorted(k for k in new if k not in old)
	removed = sorted(k for k in old if k not in new)
	changed = sorted(k for k in old if k in new and old[k] is not None and new[k] is not None
	                 and not _same(old[k], new[k]))
	renames = []
	for r in removed:
		rp, rl = r.rsplit('.', 1) if '.' in r else ('', r)
		for a in added:
			ap, al = a.rsplit('.', 1) if '.' in a else ('', a)
			if ap != rp:
				continue
			sim = difflib.SequenceMatcher(None, rl, al).ratio()
			eq = old[r] is not None and _same(old[r], new[a])
			if sim >= 0.8 or eq:
				renames.append([r, a])
	return {'added': added, 'removed': removed, 'changed': changed, 'renames': renames}


# ---------------------------------------------------------------- mentions


def env_form(path):
	return 'GENLAYERNODE_' + path.replace('.', '_').upper()


def mentioned(path, texts, strict=False):
	"""Is a key named in any of the changelog texts? Lenient by default (whole-word leaf)."""
	leaf = path.rsplit('.', 1)[-1]
	for t in texts:
		if env_form(path) in t:
			return True
		if strict:
			segs = path.split('.')
			for i in range(len(segs) - 1):
				if '.'.join(segs[i:]) in t:
					return True
			if f'`{leaf}`' in t:
				return True
		elif re.search(r'(?<![A-Za-z0-9_])' + re.escape(leaf) + r'(?![A-Za-z0-9_])', t, re.I):
			return True
	return False


# ---------------------------------------------------------------- releases


def vkey(v):
	"""Order key: v0.6.0-rc.2 < v0.6.0 < v0.6.1; testnet tags sort before v0.3."""
	m = re.match(r'v(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?', v)
	if not m:
		return (9, 9, 9, 9)
	rc = int(m.group(4)) if m.group(4) else 10 ** 6
	return (int(m.group(1)), int(m.group(2)), int(m.group(3)), rc)


def load_index():
	with open(os.path.join(DATA, 'snapshots.json')) as f:
		return json.load(f)


def template(release):
	with open(os.path.join(DATA, 'templates', release + '.yaml'), encoding='utf-8') as f:
		return f.read()


def changelogs():
	out = {}
	d = os.path.join(DATA, 'changelog')
	for fn in sorted(os.listdir(d)):
		with open(os.path.join(d, fn), encoding='utf-8') as f:
			out[fn[:-4]] = f.read()
	return out


def step_changelogs(a, b, logs):
	"""Changelog versions a step from release a to release b is checked against.

	An rc counts as its final release. The step covers the versions after a up to b; a step
	inside one final release (rc to rc, rc to final) is covered by that release's notes.
	The last step, to today's docs, covers every version after a."""
	fin = lambda v: vkey(v)[:3] + (10 ** 6,)
	lo = fin(a)
	hi = (99, 0, 0, 0) if b.startswith('docs-') else fin(b)
	vers = [v for v in logs if 'testnet' not in v]
	if lo == hi:
		return [v for v in vers if fin(v) == hi]
	return sorted((v for v in vers if lo < fin(v) <= hi), key=vkey)


def step_report(a, b, logs):
	ta, tb = template(a), template(b)
	oa, ob = active_keys(ta), active_keys(tb)
	d = diff(oa, ob)
	vers = step_changelogs(a, b, logs)
	texts = [logs[v] for v in vers]
	men = {}
	for cls in ('added', 'removed', 'changed'):
		men[cls] = {k: [mentioned(k, texts), mentioned(k, texts, strict=True)] for k in d[cls]}
	opt = diff(optional_keys(ta), optional_keys(tb))
	return {'from': a, 'to': b, 'changelogs': vers, 'active': d, 'mentioned': men,
	        'values': {k: [oa.get(k), ob.get(k)] for k in d['changed']},
	        'optional': opt}


# ---------------------------------------------------------------- operator check


def check(mine_text, release):
	"""Key paths in an operator's config against a release template. Never returns values."""
	mine = active_keys(mine_text)
	ref_t = template(release)
	ref = active_keys(ref_t)
	opt = optional_keys(ref_t)
	known = set(ref) | set(opt)
	unknown = sorted(k for k in mine if k not in known)
	hints = {}
	for k in unknown:
		cands = [c for c in known if c.rsplit('.', 1)[0] == (k.rsplit('.', 1)[0] if '.' in k else '')]
		best = difflib.get_close_matches(k, cands, n=1, cutoff=0.75)
		if best:
			hints[k] = best[0]
	missing = sorted(k for k in ref if k not in mine and not any(m.startswith(k + '.') for m in mine))
	return {'release': release, 'unknown': unknown, 'did_you_mean': hints, 'missing': missing}


def main(argv=None):
	ap = argparse.ArgumentParser(description='node config.yaml history and upgrade check')
	sub = ap.add_subparsers(dest='cmd', required=True)
	d = sub.add_parser('diff')
	d.add_argument('--from', dest='a', required=True)
	d.add_argument('--to', dest='b', required=True)
	c = sub.add_parser('check')
	c.add_argument('--mine', required=True)
	c.add_argument('--to', dest='b', required=True)
	sub.add_parser('releases')
	a = ap.parse_args(argv)
	rels = [x['release'] for x in load_index()]
	if a.cmd == 'releases':
		print('\n'.join(rels))
		return 0
	if a.cmd == 'diff':
		if a.a not in rels or a.b not in rels or rels.index(a.a) >= rels.index(a.b):
			ap.error(f'releases must be two of: {", ".join(rels)} (older first)')
		logs = changelogs()
		total = {'added': [], 'removed': [], 'changed': []}
		ia, ib = rels.index(a.a), rels.index(a.b)
		for x, y in zip(rels[ia:ib], rels[ia + 1:ib + 1]):
			r = step_report(x, y, logs)
			for cls in total:
				for k in r['active'][cls]:
					flag = 'in notes' if r['mentioned'][cls][k][0] else 'NOT IN NOTES'
					extra = ''
					if cls == 'changed':
						extra = f"  {json.dumps(r['values'][k][0], default=str)} -> {json.dumps(r['values'][k][1], default=str)}"
					print(f'{y:13} {cls:8} {k}{extra}  [{flag}]')
					total[cls].append(k)
			for old, new in r['active']['renames']:
				print(f'{y:13} rename?  {old} -> {new}')
		print(f"{len(total['added'])} added, {len(total['removed'])} removed, {len(total['changed'])} defaults changed")
		return 0
	with open(a.mine, encoding='utf-8') as f:
		r = check(f.read(), a.b)
	for k in r['unknown']:
		hint = f"  (did you mean {r['did_you_mean'][k]}?)" if k in r['did_you_mean'] else ''
		print(f'UNKNOWN  {k}: not in the {a.b} template{hint}')
	for k in r['missing']:
		print(f'MISSING  {k}: in the {a.b} template, not in yours (the node default applies, if it has one)')
	print(f"{len(r['unknown'])} unknown, {len(r['missing'])} missing")
	return 1 if r['unknown'] else 0


if __name__ == '__main__':
	sys.exit(main())
