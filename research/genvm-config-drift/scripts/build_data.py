#!/usr/bin/env python3
"""Build data/model.json: the key paths each description of GenVM's config files allows.

    python3 -I build_data.py GM_CHECKOUT RELEASE_SMALL_DIR_RC17 RELEASE_SMALL_DIR_RC19

GM_CHECKOUT is genvm-manager v0.6.0-rc17 with submodules; the release dirs hold the small text files
streamed out of the published amd64-linux tarballs (see ../runner-pins/scripts/fetch_release.py).
Needs PyYAML here only, to read the shipped YAML; everything downstream is standard library.
Stores key paths, value kinds and enum values, not the files themselves.
"""
import hashlib
import json
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMA = 'docs/schemas/default-config.json'
FILES = {  # section -> shipped file (relative to a release dir)
	'llm': 'config/genvm-module-llm.yaml',
	'web': 'config/genvm-module-web.yaml',
	'manager': 'config/genvm-manager.yaml',
	'genvm': None,  # executor line; filled per release
}
EXEC_LINE = {'rc17': 'executor/v0.4.0-rc1/config/genvm.yaml', 'rc19': 'executor/v0.4.0/config/genvm.yaml'}


# ---------------------------------------------------------------- schema


def resolve(schema, node):
	while isinstance(node, dict) and '$ref' in node:
		ref = node['$ref'].split('/')[1:]
		extra = {k: v for k, v in node.items() if k != '$ref'}
		node = schema
		for r in ref:
			node = node[r]
		if extra:
			node = {**node, **extra}
	return node


def merged_object(schema, node):
	"""Merge allOf branches into one {properties, required, closed, pattern} view."""
	node = resolve(schema, node)
	props, req, closed, pattern = {}, set(), False, None
	branches = node.get('allOf', []) + [node]
	for b in branches:
		b = resolve(schema, b)
		if b is node and 'allOf' in b and 'properties' not in b:
			continue
		if 'allOf' in b and b is not node:
			sub = merged_object(schema, b)
			props.update(sub['properties'])
			req |= set(sub['required'])
			closed |= sub['closed']
			pattern = pattern or sub['pattern']
			continue
		props.update(b.get('properties', {}))
		req |= set(b.get('required', []))
		if b.get('additionalProperties') is False:
			closed = True
		if isinstance(b.get('additionalProperties'), dict):
			pattern = b['additionalProperties']
		for _k, v in b.get('patternProperties', {}).items():
			pattern = v
	return {'properties': props, 'required': sorted(req), 'closed': closed, 'pattern': pattern}


def schema_types(schema, node):
	node = resolve(schema, node)
	t = node.get('type')
	out = set([t] if isinstance(t, str) else (t or []))
	for k in ('oneOf', 'anyOf'):
		for b in node.get(k, []):
			out |= schema_types(schema, b)
	if 'properties' in node or 'allOf' in node or 'patternProperties' in node:
		out.add('object')
	return out


def schema_paths(schema, node, prefix, out):
	view = merged_object(schema, node)
	for name, sub in view['properties'].items():
		p = prefix + [name]
		subr = resolve(schema, sub)
		types = schema_types(schema, subr)
		rec = {'required': name in view['required'], 'parent_closed': view['closed'],
		       'types': sorted(types), 'enum': subr.get('enum')}
		out['.'.join(p)] = rec
		if 'object' in types and (subr.get('properties') or subr.get('allOf') or subr.get('patternProperties')
		                          or isinstance(subr.get('additionalProperties'), dict)):
			schema_paths(schema, subr, p, out)
	if view['pattern'] is not None:
		p = prefix + ['*']
		sub = resolve(schema, view['pattern'])
		out['.'.join(p)] = {'required': False, 'parent_closed': False, 'types': sorted(schema_types(schema, sub)),
		                    'enum': sub.get('enum')}
		schema_paths(schema, sub, p, out)


# ---------------------------------------------------------------- rust

TYPE_MAP = {
	'BackendConfig': 'llm.BackendConfig', 'ScriptBackendConfig': 'llm.ScriptBackendConfig',
	'ModelConfig': 'llm.ModelConfig', 'PromptTemplates': 'llm.PromptTemplates',
	'genvm_common::BaseConfig': 'common.BaseConfig', 'common::ModuleBaseConfig': 'common.ModuleBaseConfig',
	'PermitsConfig': 'manager.PermitsConfig', 'Modules': 'executor.Modules', 'Module': 'executor.Module',
	'FeesConfig': 'executor.FeesConfig', 'FeesBucketConfig': 'executor.FeesBucketConfig',
}
ROOTS = {'llm': 'llm.Config', 'web': 'web.Config', 'manager': 'manager.Config', 'genvm': 'executor.Config'}
ANY = ('serde_json::Value',)


def unwrap(t):
	t = t.strip()
	opt = False
	if t.startswith('Option<') and t.endswith('>'):
		opt, t = True, t[7:-1]
	for w in ('Arc<', 'Box<'):
		if t.startswith(w) and t.endswith('>'):
			t = t[len(w):-1]
	return opt, t


def rust_paths(model, struct, prefix, out, parent):
	s = model['structs'][struct]
	for f in s['fields']:
		attrs = ' '.join(f['attrs'])
		opt, t = unwrap(f['type'])
		if 'flatten' in attrs:
			rust_paths(model, TYPE_MAP[t], prefix, out, parent)
			continue
		has_default = 'default' in attrs
		custom = 'deserialize_with' in attrs
		required = not has_default and (not opt or custom)
		p = prefix + [f['name']]
		rec = {'required': required, 'parent_denies_unknown': parent['deny'], 'struct': parent['name'],
		       'type': f['type'], 'line': f['line'], 'file': s['file']}
		key = '.'.join(p)
		if t.startswith('BTreeMap<String,'):
			inner = t[len('BTreeMap<String,'):-1].strip()
			rec['kind'] = 'map'
			out[key] = rec
			if inner in TYPE_MAP:
				sub = model['structs'][TYPE_MAP[inner]]
				rust_paths(model, TYPE_MAP[inner], p + ['*'], out,
				           {'deny': sub['deny_unknown_fields'], 'name': TYPE_MAP[inner]})
				out['.'.join(p + ['*'])] = {'required': False, 'parent_denies_unknown': False, 'struct': struct,
				                            'type': inner, 'kind': 'struct', 'line': f['line'], 'file': s['file']}
			else:
				out['.'.join(p + ['*'])] = {'required': False, 'parent_denies_unknown': False, 'struct': struct,
				                            'type': inner, 'kind': 'leaf', 'line': f['line'], 'file': s['file']}
			continue
		if t in TYPE_MAP:
			rec['kind'] = 'struct'
			out[key] = rec
			sub = model['structs'][TYPE_MAP[t]]
			rust_paths(model, TYPE_MAP[t], p, out, {'deny': sub['deny_unknown_fields'], 'name': TYPE_MAP[t]})
			continue
		rec['kind'] = 'any' if t in ANY else 'leaf'
		out[key] = rec


# ---------------------------------------------------------------- shipped yaml


def kind_of(v):
	if v is None:
		return 'null'
	return {bool: 'boolean', int: 'integer', float: 'number', str: 'string', list: 'array', dict: 'object'}[type(v)]


def yaml_keys(v, prefix, out):
	if isinstance(v, dict):
		for k, x in v.items():
			p = prefix + [str(k)]
			rec = {'kind': kind_of(x)}
			if p[-1] in ('provider', 'log_level') and isinstance(x, str):
				rec['value'] = x
			out.append([p, rec])
			yaml_keys(x, p, out)


def schema_line(text):
	first = text.split('\n', 1)[0]
	return first.split('$schema=', 1)[1].strip() if '$schema=' in first else None


def main():
	gm, rel17, rel19 = sys.argv[1:4]
	with open(os.path.join(gm, SCHEMA)) as f:
		schema_text = f.read()
	schema = json.loads(schema_text)
	rust_json = os.path.join(ROOT, 'data', 'rust_structs.json')
	subprocess.run([sys.executable, '-I', os.path.join(HERE, 'extract_rust.py'), gm, rust_json], check=True)
	with open(rust_json) as f:
		rust = json.load(f)
	out = {'sources': {'genvm-manager': 'v0.6.0-rc17 56341a442a7d2926b54650389f6288768b5d45fb',
	                   'executors/v0.4.x': '441e574520f7a179048293f93e90be90f62168bf',
	                   'schema_sha256': hashlib.sha256(schema_text.encode()).hexdigest(),
	                   'schema_id': schema.get('$id')},
	       'schema': {}, 'rust': {}, 'shipped': {}, 'enums': rust['enums']}
	for sec in ROOTS:
		sp = {}
		schema_paths(schema, schema[sec], [], sp)
		out['schema'][sec] = sp
		rp = {}
		st = rust['structs'][ROOTS[sec]]
		rust_paths(rust, ROOTS[sec], [], rp, {'deny': st['deny_unknown_fields'], 'name': ROOTS[sec]})
		out['rust'][sec] = rp
	for tag, rel in (('rc17', rel17), ('rc19', rel19)):
		out['shipped'][tag] = {}
		for sec, path in FILES.items():
			path = path or EXEC_LINE[tag]
			with open(os.path.join(rel, path), 'rb') as f:
				raw = f.read()
			text = raw.decode()
			keys = []
			yaml_keys(yaml.safe_load(text), [], keys)
			body = text.split('\n', 1)[1] if text.startswith('#') else text
			out['shipped'][tag][sec] = {'file': path, 'sha256': hashlib.sha256(raw).hexdigest(),
			                            'sha256_without_first_line': hashlib.sha256(body.encode()).hexdigest(),
			                            'schema_url': schema_line(text), 'keys': keys}
	with open(os.path.join(ROOT, 'data', 'model.json'), 'w') as f:
		json.dump(out, f, indent=1)
		f.write('\n')
	print('ok')


if __name__ == '__main__':
	main()
