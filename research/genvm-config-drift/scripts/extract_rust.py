#!/usr/bin/env python3
"""Extract the serde shape of GenVM's config structs from a genvm-manager checkout.

    python3 -I extract_rust.py CHECKOUT OUT.json

Reads only the struct definitions listed in STRUCTS (regex over source text; nothing is built or run).
For each field: name, Rust type, the serde attributes on it, and its line. For each struct: whether it
carries `#[serde(deny_unknown_fields)]`. Standard library only.
"""
import json
import re
import sys

STRUCTS = [
	('implementation/src/llm/config.rs', 'Config', 'llm.Config'),
	('implementation/src/llm/config.rs', 'BackendConfig', 'llm.BackendConfig'),
	('implementation/src/llm/config.rs', 'ScriptBackendConfig', 'llm.ScriptBackendConfig'),
	('implementation/src/llm/config.rs', 'ModelConfig', 'llm.ModelConfig'),
	('implementation/src/llm/config.rs', 'PromptTemplates', 'llm.PromptTemplates'),
	('implementation/src/web/config.rs', 'Config', 'web.Config'),
	('implementation/src/manager/mod.rs', 'Config', 'manager.Config'),
	('implementation/src/manager/mod.rs', 'PermitsConfig', 'manager.PermitsConfig'),
	('implementation/src/common/mod.rs', 'ModuleBaseConfig', 'common.ModuleBaseConfig'),
	('executors/v0.4.x/executor/crates/common/src/lib.rs', 'BaseConfig', 'common.BaseConfig'),
	('executors/v0.4.x/executor/src/config.rs', 'Config', 'executor.Config'),
	('executors/v0.4.x/executor/src/config.rs', 'Modules', 'executor.Modules'),
	('executors/v0.4.x/executor/src/config.rs', 'Module', 'executor.Module'),
	('executors/v0.4.x/executor/src/config.rs', 'FeesConfig', 'executor.FeesConfig'),
	('executors/v0.4.x/executor/src/config.rs', 'FeesBucketConfig', 'executor.FeesBucketConfig'),
]
# Rust enums whose serde names a config value must match
ENUMS = [('implementation/src/llm/config.rs', 'Provider', 'llm.Provider')]


def find_struct(lines, name):
	pat = re.compile(r'^\s*pub struct ' + re.escape(name) + r'\s*\{')
	for i, l in enumerate(lines):
		if pat.match(l):
			return i
	raise SystemExit(f'struct {name} not found')


def container_attrs(lines, i):
	attrs = []
	j = i - 1
	while j >= 0 and (lines[j].strip().startswith('#[') or lines[j].strip().startswith('///')):
		if lines[j].strip().startswith('#['):
			attrs.append(lines[j].strip())
		j -= 1
	return attrs


def fields(lines, i):
	out, pending = [], []
	depth = 0
	for k in range(i, len(lines)):
		l = lines[k]
		depth += l.count('{') - l.count('}')
		s = l.strip()
		if k > i and s.startswith('#[serde'):
			pending.append(s)
		m = re.match(r'^pub (\w+):\s*(.+?),?\s*$', s)
		if k > i and m and depth == 1:
			out.append({'name': m.group(1), 'type': m.group(2).rstrip(','), 'attrs': pending, 'line': k + 1})
			pending = []
		elif s and not s.startswith(('#[', '///', '//')) and not m:
			pending = [] if not s.startswith('#') else pending
		if depth == 0 and k > i:
			break
	return out


def enum_names(lines, name):
	pat = re.compile(r'^\s*pub enum ' + re.escape(name) + r'\s*\{')
	i = next(k for k, l in enumerate(lines) if pat.match(l))
	rename = ' '.join(container_attrs(lines, i))
	variants = []
	for k in range(i + 1, len(lines)):
		s = lines[k].strip()
		if s.startswith('}'):
			break
		m = re.match(r'^(\w+),?$', s)
		if m:
			variants.append(m.group(1))
	if 'kebab-case' in rename:
		conv = [re.sub(r'(?<!^)([A-Z])', r'-\1', v).lower() for v in variants]
	else:
		conv = variants
	return {'variants': conv, 'line': i + 1, 'container_attrs': container_attrs(lines, i)}


def main():
	root, out = sys.argv[1], sys.argv[2]
	res = {'structs': {}, 'enums': {}}
	for path, name, key in STRUCTS:
		lines = open(f'{root}/{path}').read().split('\n')
		i = find_struct(lines, name)
		ca = container_attrs(lines, i)
		res['structs'][key] = {'file': path, 'line': i + 1, 'container_attrs': ca,
		                       'deny_unknown_fields': any('deny_unknown_fields' in a for a in ca),
		                       'fields': fields(lines, i)}
	for path, name, key in ENUMS:
		lines = open(f'{root}/{path}').read().split('\n')
		res['enums'][key] = {'file': path, **enum_names(lines, name)}
	# logger::Level has a hand-written Deserialize that goes through FromStr: read its match arms
	path = 'executors/v0.4.x/executor/crates/common/src/logger/mod.rs'
	lines = open(f'{root}/{path}').read().split('\n')
	i = next(k for k, l in enumerate(lines) if l.strip().startswith('impl FromStr for Level'))
	names = []
	for k in range(i, len(lines)):
		m = re.match(r'^\s*"([a-z]+)" => Ok\(Self::', lines[k])
		if m:
			names.append(m.group(1))
		if lines[k].strip().startswith('_ =>'):
			break
	res['enums']['logger.Level'] = {'file': path, 'variants': names, 'line': i + 1,
	                                'container_attrs': ['FromStr via custom Deserialize']}
	with open(out, 'w') as f:
		json.dump(res, f, indent=1)
		f.write('\n')


if __name__ == '__main__':
	main()
