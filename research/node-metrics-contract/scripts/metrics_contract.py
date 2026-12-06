#!/usr/bin/env python3
"""metrics_contract: check alerts, dashboards and a live scrape against GenLayer's node
metrics reference. Standard library only.

    # lint queries against the docs catalogue
    python3 metrics_contract.py --catalogue catalogue.json --rules my.rules.yml
    python3 metrics_contract.py --catalogue catalogue.json --grafana dashboard.json
    python3 metrics_contract.py --catalogue catalogue.json --expr 'rate(genlayer_node_synced[5m])'

    # compare your node's /metrics page with the catalogue (read-only, a few seconds)
    curl -s http://localhost:9153/metrics | python3 metrics_contract.py --catalogue catalogue.json --scrape -

    # rebuild the catalogue from a docs checkout
    python3 metrics_contract.py --build-catalogue path/to/metrics.mdx > catalogue.json

Exit code 1 when any L1, L2, L4 or L5 finding (or a scrape mismatch) is printed.
"""
import argparse
import json
import re
import sys

COUNTER_FNS = {'rate', 'irate', 'increase', 'resets'}
TARGET_LABELS = {'instance', 'job', 'network', 'validator_name', '__name__'}
HIST_SUFFIXES = ('_bucket', '_sum', '_count')
TEMPLATE_VALUE_TYPES = {'custom', 'constant', 'textbox', 'interval', 'datasource', 'adhoc'}

# ---------------------------------------------------------------- catalogue

_HEADER = re.compile(r'^\*\*((?:genlayer)_[a-z0-9_]+)\*\*\s*$')
_TYPE = re.compile(r'^\*\*Type:\*\*\s*(\w+)')
_BULLET_METRIC = re.compile(r'^- `((?:genlayer)_[a-z0-9_]+)(?:\{([a-z0-9_,]*)\})?`:\s*(.*)$')
_TABLE_ROW = re.compile(r'^\|\s*`((?:genlayer)_[a-z0-9_]+)`\s*\|')
_LABEL_BULLET = re.compile(r'^- `([A-Za-z_][A-Za-z0-9_]*)`:\s*(.*)$')
_STD_BULLET = re.compile(r'^- `((?:go|process|promhttp)_[a-z0-9_*]+)`\s*-\s*(.*)$')
_TICK = re.compile(r'`([^`]+)`')


def _label_values(desc):
	vals = []
	for t in _TICK.findall(desc):
		if t.startswith('genlayer_') or any(c in t for c in '.= '):
			continue
		vals.append(t)
	return sorted(set(vals))


def parse_catalogue(text):
	"""Parse metrics.mdx into {name: {type, labels: {key: [values]}, shape}} plus standard names."""
	cat = {}
	standard = {}
	cur = None
	in_labels = False
	section_type = None
	for raw in text.splitlines():
		line = raw.rstrip()
		s = line.strip()
		m = _HEADER.match(s)
		if m:
			cur = cat.setdefault(m.group(1), {'type': None, 'labels': {}, 'shape': 'header'})
			in_labels = False
			continue
		if s.startswith('**') and not s.startswith('**Labels:**') and not s.startswith('**Type:**'):
			# any other bold line (section title, Example, Note) ends a labels list
			in_labels = False
			if s.endswith('**') and ':' not in s:
				# a section title such as **Gas Metrics (duty transactions)**
				section_type = None
				cur = None
		m = _TYPE.match(s)
		if m and cur is not None:
			cur['type'] = m.group(1).lower()
			continue
		if s.startswith('**Labels:**'):
			in_labels = cur is not None
			continue
		if in_labels:
			m = _LABEL_BULLET.match(s)
			if m:
				cur['labels'][m.group(1)] = _label_values(m.group(2))
				continue
			if s == '':
				continue
			in_labels = False
		if re.search(r'All are gauges', s):
			section_type = 'gauge'
		elif re.search(r'All are (true )?counters', s):
			section_type = 'counter' if section_type is None else section_type
		m = _TABLE_ROW.match(s)
		if m:
			labels = {'node': []} if 'labelled with `node`' in text else {}
			cat.setdefault(m.group(1), {'type': section_type, 'labels': labels, 'shape': 'table'})
			continue
		m = _BULLET_METRIC.match(s)
		if m:
			desc = m.group(3).lower()
			typ = 'gauge' if 'gauge' in desc else ('counter' if 'counter' in desc else None)
			labels = {k: [] for k in (m.group(2) or '').split(',') if k}
			cat.setdefault(m.group(1), {'type': typ, 'labels': labels, 'shape': 'bullet'})
			continue
		m = _STD_BULLET.match(s)
		if m:
			standard[m.group(1)] = m.group(2)
	return {'metrics': dict(sorted(cat.items())), 'standard': dict(sorted(standard.items()))}


def independent_name_count(text):
	"""NC2: count names in header, bullet and table position with three plain regexes."""
	names = set(re.findall(r'(?m)^\*\*(genlayer_[a-z0-9_]+)\*\*\s*$', text))
	names |= set(re.findall(r'(?m)^- `(genlayer_[a-z0-9_]+)[{`]', text))
	names |= set(re.findall(r'(?m)^\|\s*`(genlayer_[a-z0-9_]+)`', text))
	return len(names)


def lookup(cat, name):
	"""Return (entry, kind) for a name: kind is 'metric', 'histogram', 'standard' or None."""
	mets = cat['metrics']
	if name in mets:
		return mets[name], 'metric'
	for suf in HIST_SUFFIXES:
		if name.endswith(suf) and name[: -len(suf)] in mets:
			e = mets[name[: -len(suf)]]
			if e.get('type') in ('histogram', 'summary'):
				return e, 'histogram'
	for std in cat['standard']:
		if std == name or (std.endswith('*') and name.startswith(std[:-1])):
			return None, 'standard'
	return None, None


# ---------------------------------------------------------------- PromQL

KEYWORDS = {'by', 'without', 'on', 'ignoring', 'group_left', 'group_right', 'bool', 'offset',
            'and', 'or', 'unless', 'atan2', 'inf', 'nan', 'start', 'end'}
AGGREGATORS = {'sum', 'min', 'max', 'avg', 'group', 'stddev', 'stdvar', 'count', 'count_values',
               'bottomk', 'topk', 'quantile', 'limitk', 'limit_ratio'}

_TOKEN = re.compile(r'''
	(?P<ws>\s+)
	|(?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`]*`)
	|(?P<range>\[[^\]]*\])
	|(?P<var>\$\{[^}]*\}|\$[A-Za-z_][A-Za-z0-9_]*|\[\[[^\]]*\]\])
	|(?P<num>0x[0-9a-fA-F]+|[0-9]*\.?[0-9]+(?:[eE][+-]?[0-9]+)?[smhdwy]?)
	|(?P<id>[A-Za-z_:][A-Za-z0-9_:.]*)
	|(?P<op>=~|!~|!=|==|>=|<=|[-+*/%^<>=(){},@])
''', re.X)


def tokenize(expr):
	out = []
	pos = 0
	while pos < len(expr):
		m = _TOKEN.match(expr, pos)
		if not m:
			out.append(('op', expr[pos]))
			pos += 1
			continue
		pos = m.end()
		kind = m.lastgroup
		if kind != 'ws':
			out.append((kind, m.group(kind)))
	return out


def is_logql(expr):
	return bool(re.search(r'\|=|\|~|\|\s*(json|logfmt|pattern|regexp|line_format|label_format|unwrap)\b|!=\s*"[^"]*"\s*$', expr)) \
		or bool(re.search(r'\b(count_over_time|rate|bytes_over_time|bytes_rate)\s*\(\s*\{[^}]*\}\s*(\||\[)', expr) and '|' in expr)


def analyze(expr):
	"""Return a list of selector uses: {name, fn, matchers: [(key, op, value)]}.

	fn is the innermost function or aggregation whose argument list directly contains the
	selector (None at top level)."""
	toks = tokenize(expr)
	uses = []
	stack = []  # one entry per open paren: function name, 'group' (by/on lists) or None
	i = 0
	n = len(toks)
	while i < n:
		kind, val = toks[i]
		nxt = toks[i + 1] if i + 1 < n else (None, None)
		if kind == 'op' and val == '(':
			stack.append(None)
			i += 1
			continue
		if kind == 'op' and val == ')':
			if stack:
				stack.pop()
			i += 1
			continue
		if kind == 'id' and val in ('by', 'without', 'on', 'ignoring', 'group_left', 'group_right') \
				and nxt == ('op', '('):
			# label list: skip to its closing paren
			depth = 0
			i += 1
			while i < n:
				if toks[i] == ('op', '('):
					depth += 1
				elif toks[i] == ('op', ')'):
					depth -= 1
					if depth == 0:
						break
				i += 1
			i += 1
			continue
		if kind == 'id' and nxt == ('op', '(') and val not in KEYWORDS:
			stack.append(val)
			i += 2
			continue
		if kind == 'id' and val in AGGREGATORS and nxt[0] == 'id' and nxt[1] in ('by', 'without'):
			# sum by (x) (expr): the aggregation's argument parens come after the label list
			j = i + 2
			depth = 0
			while j < n:
				if toks[j] == ('op', '('):
					depth += 1
				elif toks[j] == ('op', ')'):
					depth -= 1
					if depth == 0:
						break
				j += 1
			if j + 1 < n and toks[j + 1] == ('op', '('):
				stack.append(val)
				i = j + 2
				continue
		if (kind == 'id' and val not in KEYWORDS) or (kind == 'op' and val == '{'):
			name = val if kind == 'id' else None
			j = i + 1 if kind == 'id' else i
			matchers = []
			if j < n and toks[j] == ('op', '{'):
				j += 1
				while j < n and toks[j] != ('op', '}'):
					if toks[j][0] == 'id' and j + 2 < n and toks[j + 1][0] == 'op' \
							and toks[j + 1][1] in ('=', '!=', '=~', '!~'):
						v = toks[j + 2][1]
						if toks[j + 2][0] == 'str':
							v = v[1:-1]
						matchers.append((toks[j][1], toks[j + 1][1], v))
						j += 3
						continue
					j += 1
				j += 1
			if name is None:
				for k, op, v in matchers:
					if k == '__name__' and op == '=':
						name = v
			if name is not None:
				fn = next((s for s in reversed(stack) if s is not None), None) if stack else None
				# only the innermost paren counts: a selector two calls deep is not "in" the outer one
				fn = stack[-1] if stack else None
				uses.append({'name': name, 'fn': fn, 'matchers': matchers})
			i = j
			continue
		i += 1
	return uses


def lint_expr(expr, cat, extra_labels=()):
	"""Findings for one PromQL expression: list of (rule, name, detail).

	extra_labels: target labels your own scrape config adds (e.g. host), never flagged."""
	out = []
	for u in analyze(expr):
		name = u['name']
		entry, kind = lookup(cat, name)
		if name.startswith('genlayer_') and kind is None:
			out.append(('L1', name, 'not in the docs catalogue'))
			continue
		if kind != 'metric' and kind != 'histogram':
			continue
		typ = entry.get('type')
		if typ == 'gauge' and u['fn'] in COUNTER_FNS:
			out.append(('L2', name, f"{u['fn']}() on a gauge"))
		if typ == 'counter' and u['fn'] not in COUNTER_FNS:
			out.append(('L3', name, f"counter used {'in ' + u['fn'] + '()' if u['fn'] else 'raw'}"))
		labels = entry.get('labels', {})
		for k, op, v in u['matchers']:
			if k in TARGET_LABELS or k in extra_labels or (k == 'node' and name.startswith('genlayer_node_')):
				continue
			if k not in labels:
				out.append(('L4', name, f'label {k} not documented for this metric'))
				continue
			vals = labels[k]
			if op == '=' and vals and v not in vals and not v.startswith('$'):
				out.append(('L5', name, f'{k}="{v}" not among documented values {vals}'))
	return out


# ---------------------------------------------------------------- corpus extraction

def rules_exprs(text):
	"""Extract (rule name, expr) from a Prometheus rules YAML file without a YAML library."""
	out = []
	lines = text.splitlines()
	name = None
	i = 0
	while i < len(lines):
		line = lines[i]
		m = re.match(r'^\s*-?\s*(alert|record):\s*(.+?)\s*$', line)
		if m:
			name = m.group(2).strip('"\'')
		m = re.match(r'^(\s*)-?\s*expr:\s*(.*)$', line)
		if m:
			ind = len(m.group(1))
			rest = m.group(2).strip()
			if rest in ('|', '>', '|-', '>-', '|+', '>+'):
				block = []
				i += 1
				while i < len(lines) and (lines[i].strip() == '' or len(lines[i]) - len(lines[i].lstrip()) > ind):
					block.append(lines[i].strip())
					i += 1
				out.append((name, ' '.join(b for b in block if b)))
				continue
			if rest[:1] in '"\'':
				rest = rest[1:-1]
			out.append((name, rest))
		i += 1
	return out


def grafana_exprs(obj):
	"""Extract (panel or rule title, expr, datasource text) from any Grafana JSON."""
	out = []

	def walk(o, title, ds):
		if isinstance(o, dict):
			title = o.get('title', title) if isinstance(o.get('title'), str) else title
			d = o.get('datasource', o.get('datasourceUid', ds))
			ds_here = json.dumps(d) if d is not None and not isinstance(d, str) else (d or ds)
			for k in ('expr', 'expression', 'query'):
				v = o.get(k)
				if k == 'query' and o.get('type') in TEMPLATE_VALUE_TYPES:
					continue  # a dashboard variable's literal values, not a query
				if isinstance(v, str) and v.strip():
					out.append((title, v, str(ds_here or '')))
			for k, v in o.items():
				if k not in ('expr', 'expression', 'query'):
					walk(v, title, ds_here)
		elif isinstance(o, list):
			for v in o:
				walk(v, title, ds)
	walk(obj, None, None)
	return out


def classify(expr, ds):
	"""'promql', 'logql' or 'other' (Grafana math/classic conditions, SQL, empty refs)."""
	if 'loki' in (ds or '').lower() or is_logql(expr):
		return 'logql'
	if '__expr__' in (ds or ''):
		return 'other'
	if re.fullmatch(r'\s*\$[A-Za-z]+\s*([<>=!]=?\s*[0-9.e]+)?\s*', expr) or expr.strip() in ('A', 'B', 'C'):
		return 'other'
	if re.search(r'(?i)\bselect\b.*\bfrom\b', expr):
		return 'other'
	return 'promql'


# ---------------------------------------------------------------- Alloy keep rule

def keep_rule_drops(regex, names):
	r = re.compile('^(?:' + regex + ')$')
	return sorted(n for n in names if not r.match(n))


# ---------------------------------------------------------------- live scrape

def parse_scrape(text):
	"""Parse Prometheus text format: {family: {type, labels: set, series: int}}."""
	fam = {}
	types = {}
	for line in text.splitlines():
		if line.startswith('# TYPE '):
			p = line.split()
			if len(p) >= 4:
				types[p[2]] = p[3]
			continue
		if not line or line.startswith('#'):
			continue
		m = re.match(r'^([A-Za-z_:][A-Za-z0-9_:]*)(\{(.*)\})?\s', line)
		if not m:
			continue
		name = m.group(1)
		base = name
		for suf in HIST_SUFFIXES + ('_created',):
			if name.endswith(suf) and name[: -len(suf)] in types:
				base = name[: -len(suf)]
		f = fam.setdefault(base, {'type': types.get(base, 'untyped'), 'labels': set(), 'series': 0})
		f['series'] += 1
		for k in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)="', m.group(3) or ''):
			if k != 'le' and k != 'quantile':
				f['labels'].add(k)
	return fam


def compare_scrape(fam, cat):
	"""Rows: (status, name, detail). status in present, type, labels, absent, new."""
	rows = []
	mets = cat['metrics']
	for name, e in mets.items():
		if name not in fam:
			rows.append(('absent', name, 'not exported in this scrape (may appear once its code path runs)'))
			continue
		f = fam[name]
		if e.get('type') and f['type'] != 'untyped' and f['type'] != e['type']:
			rows.append(('type', name, f"docs {e['type']}, scrape {f['type']}"))
		extra = sorted(f['labels'] - set(e.get('labels', {})) - TARGET_LABELS - {'node'})
		if extra:
			rows.append(('labels', name, 'undocumented labels ' + ','.join(extra)))
		if not (e.get('type') and f['type'] != 'untyped' and f['type'] != e['type']) and not extra:
			rows.append(('present', name, f"{f['series']} series"))
	for name in sorted(fam):
		if name.startswith('genlayer_') and name not in mets:
			rows.append(('new', name, f"{fam[name]['type']}, {fam[name]['series']} series, not in the docs"))
	return rows


# ---------------------------------------------------------------- CLI

def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
	ap.add_argument('--catalogue')
	ap.add_argument('--build-catalogue', metavar='METRICS_MDX')
	ap.add_argument('--rules', action='append', default=[])
	ap.add_argument('--grafana', action='append', default=[])
	ap.add_argument('--expr', action='append', default=[])
	ap.add_argument('--scrape', metavar='FILE_OR_-')
	ap.add_argument('--info', action='store_true', help='also print L3 (raw counter) notes')
	ap.add_argument('--allow-label', action='append', default=[], help='a target label your scrape config adds, e.g. host')
	a = ap.parse_args(argv)
	if a.build_catalogue:
		with open(a.build_catalogue, encoding='utf-8') as f:
			print(json.dumps(parse_catalogue(f.read()), indent=1, sort_keys=True))
		return 0
	if not a.catalogue:
		ap.error('--catalogue is required')
	with open(a.catalogue, encoding='utf-8') as f:
		cat = json.load(f)
	bad = 0
	items = [('expr', None, e) for e in a.expr]
	for p in a.rules:
		with open(p, encoding='utf-8') as f:
			items += [(p, n, e) for n, e in rules_exprs(f.read())]
	for p in a.grafana:
		with open(p, encoding='utf-8') as f:
			for t, e, ds in grafana_exprs(json.load(f)):
				if classify(e, ds) == 'promql':
					items.append((p, t, e))
	for src, title, e in items:
		for rule, name, detail in lint_expr(e, cat, a.allow_label):
			if rule == 'L3' and not a.info:
				continue
			bad += rule != 'L3'
			print(f'{rule}  {src}  [{title}]  {name}: {detail}')
	if a.scrape:
		text = sys.stdin.read() if a.scrape == '-' else open(a.scrape, encoding='utf-8').read()
		for status, name, detail in compare_scrape(parse_scrape(text), cat):
			bad += status in ('type', 'labels')
			print(f'{status.upper():8} {name}: {detail}')
	if items:
		print(f'{len(items)} queries checked, {bad} findings')
	return 1 if bad else 0


if __name__ == '__main__':
	sys.exit(main())
