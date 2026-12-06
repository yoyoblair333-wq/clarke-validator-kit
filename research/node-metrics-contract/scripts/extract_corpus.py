#!/usr/bin/env python3
"""Extract every query from the three corpora into data/corpus.json, and every metric name
the docs mention anywhere into data/docs_mentions.json.

    python3 -I scripts/extract_corpus.py --docs /path/genlayer-docs --foundation /path/monitoring --kit ../..

Only query strings, titles and file hashes are written; the Foundation files themselves are
not copied (that repository has no licence file).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import metrics_contract as mc  # noqa: E402

ROOT = os.path.dirname(HERE)


def sha(path):
	with open(path, 'rb') as f:
		return hashlib.sha256(f.read()).hexdigest()


def docs_queries(text):
	"""PromQL in ```promql blocks, and inline backticked queries that use a matcher or a call."""
	out = []
	for i, block in enumerate(re.findall(r'```promql\n(.*?)```', text, re.S)):
		out.append((f'promql block {i + 1}', ' '.join(block.split())))
	for t in re.findall(r'`([^`\n]+)`', text):
		if 'genlayer_' not in t:
			continue
		if re.search(r'\{[^}]*=', t) or '(' in t:
			if not re.fullmatch(r'genlayer_[a-z0-9_]+\{[a-z0-9_,]*\}', t):
				out.append(('inline', t))
	return out


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument('--docs', required=True)
	ap.add_argument('--foundation', required=True)
	ap.add_argument('--kit', required=True)
	a = ap.parse_args()
	corpus = []

	for rel in ('pages/api-references/genlayer-node/ops/metrics.mdx', 'pages/validators/monitoring.mdx'):
		p = os.path.join(a.docs, rel)
		with open(p, encoding='utf-8') as f:
			text = f.read()
		for title, e in docs_queries(text):
			corpus.append({'corpus': 'D', 'file': rel, 'file_sha256': sha(p), 'title': title,
			               'expr': e, 'class': 'promql'})

	for p in sorted(glob.glob(os.path.join(a.foundation, '**', '*.json'), recursive=True)):
		rel = os.path.relpath(p, a.foundation)
		with open(p, encoding='utf-8') as f:
			obj = json.load(f)
		for title, e, ds in mc.grafana_exprs(obj):
			corpus.append({'corpus': 'F', 'file': rel, 'file_sha256': sha(p), 'title': title,
			               'expr': e, 'class': mc.classify(e, ds)})

	pack = os.path.join(a.kit, 'tools', 'monitoring-pack')
	for rel in ('prometheus/rules/genlayer-node.rules.yml', 'prometheus/rules/host.rules.yml'):
		p = os.path.join(pack, rel)
		with open(p, encoding='utf-8') as f:
			for name, e in mc.rules_exprs(f.read()):
				corpus.append({'corpus': 'K', 'file': 'tools/monitoring-pack/' + rel, 'file_sha256': sha(p),
				               'title': name, 'expr': e, 'class': 'promql'})
	p = os.path.join(pack, 'grafana', 'genlayer-validator.json')
	with open(p, encoding='utf-8') as f:
		for title, e, ds in mc.grafana_exprs(json.load(f)):
			corpus.append({'corpus': 'K', 'file': 'tools/monitoring-pack/grafana/genlayer-validator.json',
			               'file_sha256': sha(p), 'title': title, 'expr': e, 'class': mc.classify(e, ds)})
	with open(os.path.join(pack, 'metrics.json'), encoding='utf-8') as f:
		pack_names = json.load(f)['metrics']

	mentions = {}
	for p in sorted(glob.glob(os.path.join(a.docs, '**', '*.md*'), recursive=True)):
		if '/node_modules/' in p:
			continue
		rel = os.path.relpath(p, a.docs)
		with open(p, encoding='utf-8') as f:
			for n in set(re.findall(r'\bgenlayer_(?:node|rollup)_[a-z0-9_]*[a-z0-9]', f.read())):
				mentions.setdefault(n, []).append(rel)
	mentions = {k: sorted(v) for k, v in sorted(mentions.items())}

	with open(os.path.join(ROOT, 'data', 'corpus.json'), 'w') as f:
		json.dump({'queries': corpus, 'kit_pack_metrics_json': pack_names}, f, indent=1, sort_keys=True)
		f.write('\n')
	with open(os.path.join(ROOT, 'data', 'docs_mentions.json'), 'w') as f:
		json.dump(mentions, f, indent=1, sort_keys=True)
		f.write('\n')
	print(len(corpus), 'queries;', len(mentions), 'names mentioned in docs')


if __name__ == '__main__':
	main()
