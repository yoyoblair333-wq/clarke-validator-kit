#!/usr/bin/env python3
"""glv-config-lint: check a GenVM config file against what GenVM's own loader accepts.

    python3 config_lint.py /opt/genlayer/third_party/genvm/config/genvm-module-llm.yaml
    python3 config_lint.py my.yaml --section manager

Sections: llm (genvm-module-llm.yaml), web (genvm-module-web.yaml), manager (genvm-manager.yaml),
genvm (executor/<version>/config/genvm.yaml). The rules come from ../data/model.json, extracted from
genvm-manager v0.6.0-rc17's Rust structs, not from the JSON schema (which disagrees with them).

Findings:
  ERROR  missing-key   the loader needs this key; GenVM will not start
  ERROR  bad-value     a provider or log_level the loader does not accept
  ERROR  unknown-key   in a struct that rejects unknown keys; GenVM will not start
  WARN   ignored-key   GenVM silently ignores this key (usually a typo) and uses its default
Exit code: 2 if any ERROR, 1 if any WARN, else 0. Reading YAML needs PyYAML; lint() takes a dict.
"""
import argparse
import difflib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(os.path.dirname(HERE), 'data', 'model.json')
SECTION_BY_FILE = {'genvm-module-llm.yaml': 'llm', 'genvm-module-web.yaml': 'web',
                   'genvm-manager.yaml': 'manager', 'genvm.yaml': 'genvm'}
ENUM_FIELDS = {'provider': 'llm.Provider', 'log_level': 'logger.Level'}


def load_model(path=MODEL):
	with open(path) as f:
		return json.load(f)


def children(rust, parent):
	"""Direct child key paths of `parent` ('' = root) in the Rust path map."""
	depth = 0 if parent == '' else parent.count('.') + 1
	pre = '' if parent == '' else parent + '.'
	return {p.split('.')[-1]: p for p in rust if p.startswith(pre) and p.count('.') == depth}


def struct_denies(rust, parent, root_denies):
	if parent == '':
		return root_denies
	kids = children(rust, parent)
	return any(rust[p]['parent_denies_unknown'] for p in kids.values())


def lint(model, section, data):
	rust = model['rust'][section]
	enums = model['enums']
	root_denies = False
	out = []

	def walk(node, parent, shown):
		kids = children(rust, parent)
		if not isinstance(node, dict):
			return
		for name, p in kids.items():
			if name == '*':
				continue
			if rust[p]['required'] and name not in node:
				out.append(('ERROR', 'missing-key', f'{shown}{name}', 'required by the loader; GenVM will not start without it'))
		for k, v in node.items():
			k = str(k)
			here = f'{shown}{k}'
			if k in kids:
				p = kids[k]
			elif '*' in kids:
				p = kids['*']
			else:
				denies = struct_denies(rust, parent, root_denies)
				near = difflib.get_close_matches(k, [n for n in kids if n != '*'], n=1)
				hint = f' (did you mean `{near[0]}`?)' if near else ''
				if denies:
					out.append(('ERROR', 'unknown-key', here, 'this struct rejects unknown keys; GenVM will not start' + hint))
				else:
					out.append(('WARN', 'ignored-key', here, 'GenVM ignores this key without a message and uses its default' + hint))
				continue
			rec = rust[p]
			if k in ENUM_FIELDS and isinstance(v, str):
				allowed = enums[ENUM_FIELDS[k]]['variants']
				if v not in allowed:
					out.append(('ERROR', 'bad-value', here, f'`{v}` is not accepted; the loader takes {", ".join(allowed)}'))
			if rec['kind'] in ('struct', 'map') and isinstance(v, dict):
				walk(v, p, here + '.')

	walk(data, '', '')
	return out


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
	ap.add_argument('file')
	ap.add_argument('--section', choices=['llm', 'web', 'manager', 'genvm'])
	ap.add_argument('--json', action='store_true', help='the file is JSON, not YAML')
	a = ap.parse_args(argv)
	section = a.section or SECTION_BY_FILE.get(os.path.basename(a.file))
	if not section:
		ap.error('cannot tell the section from the file name; pass --section')
	with open(a.file) as f:
		if a.json:
			data = json.load(f)
		else:
			try:
				import yaml
			except ImportError:
				print('reading YAML needs PyYAML (pip install pyyaml), or pass a JSON copy with --json', file=sys.stderr)
				return 3
			data = yaml.safe_load(f)
	found = lint(load_model(), section, data or {})
	for level, code, path, msg in found:
		print(f'{level:5} {code:12} {path}: {msg}')
	print(f'{len(found)} finding(s) in {a.file} ({section})')
	if any(x[0] == 'ERROR' for x in found):
		return 2
	return 1 if found else 0


if __name__ == '__main__':
	sys.exit(main())
