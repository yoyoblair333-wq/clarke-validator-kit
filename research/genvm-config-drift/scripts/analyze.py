#!/usr/bin/env python3
"""Compute every result of genvm-config-drift from data/ and write data/results.json.

    python3 -I scripts/analyze.py

Standard library only; verify.py imports compute() and re-derives the same numbers.
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config_lint  # noqa: E402

ROOT = os.path.dirname(HERE)
SECTIONS = ('llm', 'web', 'manager', 'genvm')
MODULES = ('llm', 'web', 'manager')
PLACEHOLDER = {'string': 'x', 'integer': 1, 'number': 1.5, 'boolean': True, 'null': None, 'array': [], 'object': {}}


def load(name):
	with open(os.path.join(ROOT, 'data', name)) as f:
		return json.load(f)


def normalize(rust, segs):
	"""Map a concrete key path (list of segments) onto the Rust path map: map keys become `*`.
	Returns (normalised path, inside_free_form) or (None, False) if unknown."""
	out = []
	for seg in segs:
		parent = '.'.join(out)
		if parent and rust.get(parent, {}).get('kind') == 'any':
			return parent, True
		if parent and rust.get(parent, {}).get('kind') == 'map':
			out.append('*')
		else:
			out.append(seg)
		if '.'.join(out) not in rust:
			return None, False
	return '.'.join(out), False


def skeleton(keys):
	root = {}
	for segs, rec in keys:
		node = root
		for s in segs[:-1]:
			node = node[s]
		node[segs[-1]] = rec.get('value', copy.deepcopy(PLACEHOLDER[rec['kind']]))
	return root


def mutations(name):
	out = []
	n = len(name)
	if n >= 2:
		i = n // 2
		out.append(('drop', name[:i] + name[i + 1:]))
		out.append(('swap', name[:i - 1] + name[i] + name[i - 1] + name[i + 1:]))
	if '_' in name:
		out.append(('sep', name.replace('_', '-', 1)))
	elif '-' in name:
		out.append(('sep', name.replace('-', '_', 1)))
	return out


def drift(m):
	res = {}
	for sec in SECTIONS:
		rust, schema = m['rust'][sec], m['schema'][sec]
		free = [p for p, v in rust.items() if v['kind'] == 'any']
		s = {p for p in schema if not any(p.startswith(a + '.') for a in free)}
		r = set(rust)
		req = sorted(p for p in r & s if rust[p]['required'] != schema[p]['required'])
		res[sec] = {
			'rust_paths': len(r), 'schema_paths': len(s),
			'rust_only': sorted(r - s), 'schema_only': sorted(s - r),
			'required_in_rust_not_schema': [p for p in req if rust[p]['required']],
			'required_in_schema_not_rust': [p for p in req if not rust[p]['required']],
			'denies_unknown_structs': sorted({v['struct'] for v in rust.values() if v['parent_denies_unknown']}),
		}
	enum = {}
	for field, ename in config_lint.ENUM_FIELDS.items():
		rv = set(m['enums'][ename]['variants'])
		sv = set()
		for sec in SECTIONS:
			for p, x in m['schema'][sec].items():
				if p.split('.')[-1] == field and x.get('enum'):
					sv |= set(x['enum'])
		enum[field] = {'schema_only': sorted(sv - rv), 'loader_only': sorted(rv - sv)}
	return res, enum


def shipped_vs_rust(m, tag):
	out = {}
	for sec in SECTIONS:
		rust = m['rust'][sec]
		unknown = []
		for path, _rec in m['shipped'][tag][sec]['keys']:
			norm, _free = normalize(rust, path)
			if norm is None:
				unknown.append(path)
		findings = config_lint.lint(m, sec, skeleton(m['shipped'][tag][sec]['keys']))
		out[sec] = {'keys': len(m['shipped'][tag][sec]['keys']), 'unknown_to_loader': unknown,
		            'lint_findings_unmutated': [list(x) for x in findings]}
	return out


def corpus(m):
	items = []
	for sec in SECTIONS:
		rust, schema = m['rust'][sec], m['schema'][sec]
		keys = m['shipped']['rc17'][sec]['keys']
		base = skeleton(keys)
		for path, _rec in keys:
			norm, free = normalize(rust, path)
			if norm is None or free or norm.split('.')[-1] == '*':
				continue
			segs = path
			parent_norm = norm.rsplit('.', 1)[0] if '.' in norm else ''
			siblings = set(config_lint.children(rust, parent_norm))
			for kind, new in mutations(segs[-1]):
				if new == segs[-1] or new in siblings:
					continue
				r = rust[norm]
				if r['parent_denies_unknown']:
					loader = 'rejected-unknown'
				elif r['required']:
					loader = 'rejected-missing'
				else:
					loader = 'ignored'
				s = schema.get(norm)
				if s is None:
					sch = 'flags' if any(v['parent_closed'] for p, v in schema.items()
					                     if p.rsplit('.', 1)[0] == parent_norm or (parent_norm == '' and '.' not in p)) else 'silent'
				elif s['parent_closed'] or s['required']:
					sch = 'flags'
				else:
					sch = 'silent'
				data = copy.deepcopy(base)
				node = data
				for x in segs[:-1]:
					node = node[x]
				node[new] = node.pop(segs[-1])
				lint = config_lint.lint(m, sec, data)
				items.append({'section': sec, 'path': path, 'key': norm, 'mutation': kind, 'new_key': new,
				              'loader': loader, 'schema': sch, 'linter_flags': bool(lint),
				              'linter_codes': sorted({x[1] for x in lint})})
	return items


def summarize(items, secs):
	sel = [i for i in items if i['section'] in secs]
	ign = [i for i in sel if i['loader'] == 'ignored']
	keys = {}
	for i in sel:
		keys[(i['section'], i['key'])] = (i['loader'], i['schema'])
	return {'distinct_keys': len(keys),
	        'distinct_ignored': sum(1 for v in keys.values() if v[0] == 'ignored'),
	        'distinct_ignored_schema_silent': sorted(f'{k[0]}:{k[1]}' for k, v in keys.items() if v == ('ignored', 'silent')),
	        'typos': len(sel), 'ignored': len(ign),
	        'rejected': sum(1 for i in sel if i['loader'] != 'ignored'),
	        'schema_flags_ignored': sum(1 for i in ign if i['schema'] == 'flags'),
	        'linter_flags': sum(1 for i in sel if i['linter_flags'])}


def controls(m):
	# NC2: a typo inside a deny_unknown_fields struct (executor fees bucket)
	keys = m['shipped']['rc17']['genvm']['keys']
	data = skeleton(keys)
	data['fees']['storage']['delta_exprr'] = data['fees']['storage'].pop('delta_expr')
	nc2 = [x[1] for x in config_lint.lint(m, 'genvm', data)]
	nc2_model = m['rust']['genvm']['fees.storage.delta_expr']['parent_denies_unknown']
	# NC3: remove a required key
	data = skeleton(m['shipped']['rc17']['manager']['keys'])
	data.pop('chainforks_path')
	nc3 = [x[1] for x in config_lint.lint(m, 'manager', data)]
	# NC4: a provider value the loader does not accept
	data = skeleton(m['shipped']['rc17']['llm']['keys'])
	first = next(iter(data['backends']))
	data['backends'][first]['provider'] = 'simulator'
	nc4 = [x[1] for x in config_lint.lint(m, 'llm', data)]
	return {'nc2_lint_codes': nc2, 'nc2_model_denies': nc2_model, 'nc3_lint_codes': nc3, 'nc4_lint_codes': nc4}


def compute():
	m = load('model.json')
	urls = load('url_checks.json')
	d, enum = drift(m)
	items = corpus(m)
	rc19_same = {sec: m['shipped']['rc17'][sec]['sha256_without_first_line'] == m['shipped']['rc19'][sec]['sha256_without_first_line']
	             for sec in SECTIONS}
	return {
		'h1_drift': d, 'enum_drift': enum,
		'h2_shipped_rc17': shipped_vs_rust(m, 'rc17'),
		'rc19_body_equals_rc17': rc19_same,
		'corpus_summary': {'modules': summarize(items, MODULES), 'genvm': summarize(items, ('genvm',)),
		                   'all': summarize(items, SECTIONS)},
		'corpus': items,
		'urls': [{'named_by': u['named_by'], 'status': u['status'], 'url': u['url'],
		          'same_as_rc17_schema': u['body_sha256'] == m['sources']['schema_sha256']} for u in urls['urls']],
		'urls_checked_utc': urls['checked_utc'],
		'controls': controls(m),
	}


def main():
	r = compute()
	with open(os.path.join(ROOT, 'data', 'results.json'), 'w') as f:
		json.dump(r, f, indent=1)
		f.write('\n')
	for sec, v in r['h1_drift'].items():
		print(sec, {k: v[k] for k in v if k not in ('rust_paths', 'schema_paths')}, v['rust_paths'], v['schema_paths'])
	print(r['enum_drift'])
	print({k: (len(v['unknown_to_loader']), len(v['lint_findings_unmutated'])) for k, v in r['h2_shipped_rc17'].items()})
	print(r['rc19_body_equals_rc17'])
	print(r['corpus_summary'])
	print(r['controls'])
	for u in r['urls']:
		print(u['status'], u['named_by'], u['same_as_rc17_schema'])


if __name__ == '__main__':
	main()
