#!/usr/bin/env python3
"""Compute every number in RESULTS.md from data/ and write data/results.json.

    python3 -I scripts/analyze.py [--check]
"""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import snippet_drift as sd  # noqa: E402

DATA = os.path.join(ROOT, 'data')
MIRROR_MIN_LINES = 20


def compute():
	pages = sd.load_tree(os.path.join(DATA, 'pages'), ('.md', '.mdx'))
	shipped = sd.load_tree(os.path.join(DATA, 'shipped'), ('.yaml', '.yml', '.river'))
	r = sd.run(pages, shipped)
	blocks = r['blocks']
	res = {'pages': len(pages), 'shipped': sorted(shipped), 'blocks': blocks,
	       'counts': {c: sum(1 for b in blocks if b['class'] == c) for c in ('exact', 'drifted', 'unrelated')},
	       'images': r['images'], 'pin_conflicts': r['pin_conflicts']}
	drifted = [b for b in blocks if b['class'] == 'drifted']
	unknown = sorted({k for b in blocks for k in (b.get('unknown_keys') or [])})
	res['h1'] = {'drifted': len(drifted), 'max_lines': max((b['lines'] for b in drifted), default=0),
	             'supported': len(drifted) >= 1}
	res['h2'] = {'conflicts': len(r['pin_conflicts']), 'supported': len(r['pin_conflicts']) >= 1}
	res['h3'] = {'unknown_keys': unknown, 'supported': len(unknown) >= 1}
	tmpl = shipped['config.yaml']
	res['h3_check'] = {
		'template_genesis_line': next((ln.strip()[:40] for ln in tmpl.splitlines() if 'genesis:' in ln), None),
		'genesis_active_in_overlays': all('genesis' in shipped[f] for f in ('clarke.yaml', 'bradbury.yaml')),
	}
	mirrors = sorted((b['page'].rsplit('/', 1)[-1], b['home'], b['lines']) for b in blocks
	                 if b['class'] == 'exact' and b['lines'] >= MIRROR_MIN_LINES)
	res['mirrors_exact_now'] = mirrors

	# side observation (not pre-registered): the image tag the env template sets
	with open(os.path.join(DATA, 'side', 'env.example'), encoding='utf-8') as f:
		env = f.read()
	guide = pages['pages/validators/setup-guide.mdx']
	res['side_node_version'] = {
		'env_example': next((ln for ln in env.splitlines() if ln.startswith('NODE_VERSION=')), None),
		'guide_env_block_latest': 'NODE_VERSION=latest' in guide,
		'guide_warns_latest': 'The `latest` image can belong to an older release family' in guide,
		'node_image_refs': sorted(i for i in r['images'] if 'genlayer-node' in i),
		'digest_pinned_images': sum(1 for i in r['images'] if '@sha256:' in i)}

	# controls
	nc1 = []
	for name, text in shipped.items():
		lines = text.splitlines()
		for i in range(0, len(lines), 10):
			w = '\n'.join(lines[i:i + 10])
			if not sd.keep_lines(w):
				continue
			c, home, _, _ = sd.classify(w, shipped)
			nc1.append(c == 'exact' and (home == name or set(sd.keep_lines(w)) <= set(sd.keep_lines(shipped[home]))))
	res['nc1'] = {'windows': len(nc1), 'pass': all(nc1)}
	win = '\n'.join(shipped['docker-compose.yaml'].splitlines()[0:40])
	kl = sd.keep_lines(win)
	target = next(x for x in kl if ':' in x and x.split(':', 1)[1].strip())
	planted = win.replace(target, target + 'X', 1)
	c, home, _, missing = sd.classify(planted, shipped)
	res['nc2'] = {'class': c, 'home': home, 'missing': missing, 'pass': c == 'drifted' and missing == [target + 'X']}
	c3, _, share3, _ = sd.classify('planted_root:\n  planted_child: 1\n  planted_other: "x"\n', shipped)
	res['nc3'] = {'class': c3, 'share': share3, 'pass': c3 == 'unrelated'}

	# history arm (A1)
	with open(os.path.join(DATA, 'history.json')) as f:
		hist = json.load(f)
	series = {}
	for row in hist:
		st = {}
		for page, line, cls, home, n, share in row['blocks']:
			if n >= MIRROR_MIN_LINES and cls != 'unrelated':
				k = page.rsplit('/', 1)[-1] + ' > ' + home
				if k not in st or n > st[k][1]:
					st[k] = (cls, n)
		for k, (cls, n) in st.items():
			series.setdefault(k, []).append((row['date'], row['commit'][:7], cls))
	episodes = []
	for k, seq in sorted(series.items()):
		start = None
		for date, commit, cls in seq:
			if cls == 'drifted' and start is None:
				start = (date, commit)
			elif cls == 'exact' and start is not None:
				days = (datetime.date.fromisoformat(date) - datetime.date.fromisoformat(start[0])).days
				episodes.append({'mirror': k, 'from': start[0], 'from_commit': start[1], 'to': date, 'to_commit': commit, 'days': days})
				start = None
		if start is not None:
			episodes.append({'mirror': k, 'from': start[0], 'from_commit': start[1], 'to': None, 'days': None})
	res['history'] = {'commits': len(hist), 'first': hist[0]['date'], 'last': hist[-1]['date'],
	                  'last_commit': hist[-1]['commit'][:8],
	                  'mirrors': {k: len(v) for k, v in sorted(series.items())},
	                  'episodes': episodes, 'max_days': max((e['days'] or 0 for e in episodes), default=0),
	                  'open_episodes': sum(1 for e in episodes if e['to'] is None),
	                  'pin_conflict_commits': sum(1 for row in hist if row['pin_conflicts'])}
	return res


def main():
	res = json.loads(json.dumps(compute(), sort_keys=True))
	path = os.path.join(DATA, 'results.json')
	if '--check' in sys.argv:
		with open(path) as f:
			ok = json.load(f) == res
		print('results.json matches' if ok else 'results.json DIFFERS')
		return 0 if ok else 1
	with open(path, 'w') as f:
		json.dump(res, f, indent=1, sort_keys=True)
		f.write('\n')
	print(json.dumps({k: res[k] for k in ('counts', 'h1', 'h2', 'h3', 'h3_check', 'nc1', 'nc2', 'nc3', 'mirrors_exact_now')}, indent=1))
	print(json.dumps(res['history'], indent=1))
	return 0


if __name__ == '__main__':
	sys.exit(main())
