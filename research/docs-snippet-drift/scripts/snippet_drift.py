#!/usr/bin/env python3
"""snippet_drift: compare the config blocks shown on docs pages with the files they come from.

    python3 snippet_drift.py --pages <dir> --shipped <dir> [--json]

Works on any docs tree: point --pages at the markdown pages and --shipped at the folder of
real files (compose, Alloy, config). Prints each block that drifts from its home file, every
image pinned two ways, and every config key a page sets that the template lacks.
Needs PyYAML for the config-key check only.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

LANGS = {'yaml', 'yml', 'river', 'hcl', 'alloy'}
CONFIG_HOMES = {'config.yaml', 'clarke.yaml', 'bradbury.yaml'}


def keep_lines(text):
	"""Lines compared: trailing space stripped; blank and comment-only lines dropped."""
	out = []
	for ln in text.splitlines():
		s = ln.rstrip()
		t = s.strip()
		if not t or t.startswith('#') or t.startswith('//'):
			continue
		out.append(s)
	return out


_FENCE = re.compile(r'^(\s*)(```+|~~~+)\s*([A-Za-z0-9_+-]*)[^\n]*$')


def blocks(text):
	"""Fenced code blocks: (info string, start line, body)."""
	out = []
	lines = text.splitlines()
	i = 0
	while i < len(lines):
		m = _FENCE.match(lines[i])
		if not m:
			i += 1
			continue
		fence, info, ind = m.group(2), m.group(3).lower(), len(m.group(1))
		body = []
		j = i + 1
		while j < len(lines) and not lines[j].strip().startswith(fence):
			body.append(lines[j][ind:] if lines[j][:ind].strip() == '' else lines[j])
			j += 1
		out.append((info, i + 1, '\n'.join(body)))
		i = j + 1
	return out


def is_candidate(info, body):
	if info in LANGS:
		return True
	if info:
		return False
	kl = keep_lines(body)
	return len(body.splitlines()) >= 3 and bool(kl) and bool(re.match(r'^\s*[A-Za-z_][A-Za-z0-9_.-]*:(\s|$)', kl[0]))


def in_order(sub, seq):
	it = iter(seq)
	return all(any(x == y for y in it) for x in sub)


def classify(block_text, shipped):
	"""(class, home, share, missing lines). class: exact, drifted, unrelated."""
	bl = keep_lines(block_text)
	if not bl:
		return 'unrelated', None, 0.0, []
	best = (None, -1.0)
	for name, text in sorted(shipped.items()):
		fl = set(keep_lines(text))
		share = sum(1 for x in bl if x in fl) / len(bl)
		if share > best[1]:
			best = (name, share)
	home, share = best
	if share < 0.5:
		return 'unrelated', home, round(share, 4), []
	fl_list = keep_lines(shipped[home])
	fl = set(fl_list)
	missing = [x for x in bl if x not in fl]
	if not missing and in_order(bl, fl_list):
		return 'exact', home, 1.0, []
	return 'drifted', home, round(share, 4), missing


_IMAGE = re.compile(r'^\s*image:\s*["\']?([^"\'\s#]+)')


def images(text):
	out = []
	for ln in text.splitlines():
		m = _IMAGE.match(ln)
		if not m:
			continue
		ref = m.group(1)
		name, digest = (ref.split('@', 1) + [None])[:2]
		tag = None
		if ':' in name.rsplit('/', 1)[-1]:
			name, tag = name.rsplit(':', 1)
		out.append({'name': name, 'tag': tag, 'digest': digest, 'ref': ref})
	return out


def pin_conflicts(refs):
	"""refs: list of (where, image dict). Image names seen with more than one (tag, digest)."""
	seen = {}
	for where, im in refs:
		seen.setdefault(im['name'], {}).setdefault((im['tag'], im['digest']), []).append(where)
	return {n: {f'{t}@{d}': sorted(set(w)) for (t, d), w in v.items()} for n, v in sorted(seen.items()) if len(v) > 1}


def config_key_issues(block_text, template_text):
	import config_history as ch
	import yaml
	try:
		keys = ch.active_keys(block_text)
	except yaml.YAMLError:
		return None
	known = set(ch.active_keys(template_text)) | set(ch.optional_keys(template_text))
	return sorted(k for k in keys if k not in known)


def load_tree(root, exts):
	out = {}
	for d, _, fs in os.walk(root):
		for f in fs:
			if f.endswith(exts):
				p = os.path.join(d, f)
				with open(p, encoding='utf-8') as fh:
					out[os.path.relpath(p, root)] = fh.read()
	return dict(sorted(out.items()))


def run(pages, shipped):
	rows = []
	refs = []
	for name, text in shipped.items():
		refs += [(f'shipped/{name}', im) for im in images(text)]
	for page, text in pages.items():
		for info, line, body in blocks(text):
			if not is_candidate(info, body):
				continue
			cls, home, share, missing = classify(body, shipped)
			row = {'page': page, 'line': line, 'info': info, 'lines': len(keep_lines(body)),
			       'class': cls, 'home': home, 'share': share, 'missing': missing}
			if cls != 'unrelated' and home in CONFIG_HOMES and 'config.yaml' in shipped:
				row['unknown_keys'] = config_key_issues(body, shipped['config.yaml'])
			rows.append(row)
			refs += [(f'{page}:{line}', im) for im in images(body)]
	return {'blocks': rows, 'pin_conflicts': pin_conflicts(refs),
	        'images': sorted({im['ref'] for _, im in refs})}


def main(argv=None):
	ap = argparse.ArgumentParser(description='docs config blocks vs shipped files')
	ap.add_argument('--pages', required=True)
	ap.add_argument('--shipped', required=True)
	ap.add_argument('--json', action='store_true')
	a = ap.parse_args(argv)
	r = run(load_tree(a.pages, ('.md', '.mdx')), load_tree(a.shipped, ('.yaml', '.yml', '.river')))
	if a.json:
		print(json.dumps(r, indent=1))
		return 0
	bad = 0
	for b in r['blocks']:
		if b['class'] == 'drifted':
			bad += 1
			print(f"DRIFT  {b['page']}:{b['line']}  vs {b['home']} ({b['share']:.0%} of lines found)")
			for m in b['missing']:
				print(f'         page only: {m.strip()}')
		for k in b.get('unknown_keys') or []:
			bad += 1
			print(f"KEY    {b['page']}:{b['line']}  {k} is not in the config.yaml template")
	for n, v in r['pin_conflicts'].items():
		bad += 1
		print(f'PIN    {n} pinned {len(v)} ways: ' + '; '.join(f'{k} in {", ".join(w)}' for k, w in v.items()))
	ex = sum(1 for b in r['blocks'] if b['class'] == 'exact')
	print(f"{len(r['blocks'])} blocks: {ex} exact, {sum(1 for b in r['blocks'] if b['class'] == 'drifted')} drifted; {bad} findings")
	return 1 if bad else 0


if __name__ == '__main__':
	sys.exit(main())
