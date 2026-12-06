#!/usr/bin/env python3
"""Compute every result of executor-label-drift from data/ and ../runner-pins/data/. Writes data/results.json.

    python3 -I scripts/analyze.py
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join(ROOT, '..', 'runner-pins', 'data', 'releases')
BIN = 'executor/v0.2.17/bin/genvm'
REG = 'executor/v0.2.17/data/all.json'


def category(path):
	p = path
	if re.search(r'(^|/)tests?(/|$)|_test\.rs$|(^|/)test_[^/]*$|/fuzz/', p):
		return 'tests'
	if p.endswith('Cargo.lock'):
		return 'lock'
	if p.startswith('.git-third-party/'):
		return 'vendored'
	if re.match(r'^executor/(src|crates)/', p) or p in ('executor/Cargo.toml', 'executor/build.rs'):
		return 'runtime'
	if p.startswith('runners/'):
		return 'runners'
	if p.startswith(('.github/', 'doc/', 'docs/')) or p.endswith('.md'):
		return 'ci_docs'
	return 'other'


def members(tag):
	p = os.path.join(PINS, tag + '.json')
	if not os.path.exists(p):
		return None
	out = {}
	for a in json.load(open(p))['archives'].values():
		for m in a['members']:
			out[m['name'].lstrip('./')] = m
	return out


def compute():
	d = json.load(open(os.path.join(ROOT, 'data', 'revisions.json')))
	rels = d['releases']
	binaries, registries = {}, {}
	have_pins = os.path.isdir(PINS)
	for r in rels:
		m = members(r['tag']) if have_pins else None
		if m:
			binaries[r['tag']] = m[BIN]['sha256']
			registries[r['tag']] = m[REG]['sha256']
	pairs = []
	for p in d['pairs']:
		cats = {}
		for f in p['files']:
			c = category(f['path'])
			x = cats.setdefault(c, {'files': 0, 'lines': 0})
			x['files'] += 1
			x['lines'] += (f['added'] or 0) + (f['deleted'] or 0)
		enc = sorted(f['path'] for f in p['files'] if category(f['path']) == 'runtime'
		             and re.search(r'calldata|storage|result', f['path']))
		pairs.append({'from': p['from'], 'to': p['to'], 'same_commit': p['same_commit'],
		              'linear': p.get('linear'), 'commits': p.get('commits'), 'categories': cats,
		              'encoding_paths': enc})
	changed = [p for p in pairs if not p['same_commit'] and p['categories']]
	commits = [r['commit'] for r in rels if r['commit']]
	wasm = []
	for r in rels:
		if r.get('locks'):
			wasm.append((r['tag'], r['locks']['executor/Cargo.lock']['wasmtime']))
	same_commit_groups = {}
	for r in rels:
		if r['commit']:
			same_commit_groups.setdefault(r['commit'], []).append(r['tag'])
	nonrepro = {c[:8]: {t: binaries.get(t, '')[:12] for t in ts} for c, ts in same_commit_groups.items()
	            if len(ts) > 1 and binaries and len({binaries[t] for t in ts}) > 1}
	return {
		'releases_with_submodule': sum(1 for r in rels if r['commit']),
		'distinct_commits': len(set(commits)),
		'commit_changes': len(changed),
		'non_ancestor_steps': [f"{p['from']}->{p['to']}" for p in changed if p['linear'] is False],
		'h1_runtime_changes': [f"{p['from']}->{p['to']}" for p in changed if 'runtime' in p['categories']],
		'h2_wasmtime_by_release': wasm,
		'h2_wasmtime_versions': sorted({v for _, vs in wasm for v in vs}, key=lambda s: [int(x) for x in s.split('.')]),
		'h3_encoding_changes': {f"{p['from']}->{p['to']}": p['encoding_paths'] for p in changed if p['encoding_paths']},
		'h4_registry_sha256_distinct': len(set(registries.values())) if registries else None,
		'binary_sha256_distinct': len(set(binaries.values())) if binaries else None,
		'binary_by_release': {t: s[:16] for t, s in binaries.items()},
		'same_commit_different_binary': nonrepro,
		'nc1_same_commit_pairs_empty': all(not p['categories'] for p in pairs if p['same_commit']),
		'nc2_self_diff_lines': d['nc2_self_diff_lines'],
		'nc2_classifier': [category('executor/src/x.rs'), category('executor/tests/x.rs')],
		'vendored_changes': [f"{p['from']}->{p['to']}" for p in changed if 'vendored' in p['categories']],
		'pairs': pairs,
	}


def main():
	r = compute()
	json.dump(r, open(os.path.join(ROOT, 'data', 'results.json'), 'w'), indent=1)
	for k, v in r.items():
		if k != 'pairs':
			print(k, v)
	for p in r['pairs']:
		if p['categories']:
			print(p['from'], p['to'], p['commits'], p['linear'], p['categories'], len(p['encoding_paths']))


if __name__ == '__main__':
	main()
