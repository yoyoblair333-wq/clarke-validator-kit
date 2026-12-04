#!/usr/bin/env python3
"""Turn the raw GenVM test logs in data/logs/ into the CSV and JSON tables in data/.

Producer of: data/release_preset_results.csv, data/py_std_results.csv,
data/ci_coverage.csv, data/full_suite_results.csv, data/summary.json.
Inputs: only files under data/logs/ and data/genvm_presets/. No network.
"""
from __future__ import annotations

import csv
import gzip
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LOGS = HERE / 'data' / 'logs'
PRESETS = HERE / 'data' / 'genvm_presets'
OUT = HERE / 'data'

ANSI = re.compile(r'\x1b\[[0-9;]*m')
STATUS = {'✓': 'pass', '✗': 'fail', '⊘': 'skipped'}

# Which CI job runs which tag filter, read from GenVM v0.3.0-rc7 (b84d5b83):
#   .github/workflows/queue.yaml  module-test-rust      -> support/ci/pipelines/src/test-rust.sh       -> presets/rust.txt
#   .github/workflows/queue.yaml  module-test-rust-fuzz -> support/ci/pipelines/src/test-rust-fuzz.sh  -> presets/rust-fuzz.txt
#   .github/workflows/release.yaml test-linux-amd64 / test-macos-arm64                                   -> presets/release.txt
#   .github/workflows/pr.yaml + queue.yaml module-test-python -> support/ci/pipelines/src/test-python.sh
#       runs `poetry run -- pytest` in runners/genlayer-py-std directly (the same suite as the
#       ya-test-runner case 'runners/genlayer-py-std/test'), so that case counts as covered.
CI_JOBS = {
	'queue/module-test-rust': 'rust.txt',
	'queue/module-test-rust-fuzz': 'rust-fuzz.txt',
	'release/test-linux-amd64+macos': 'release.txt',
}
PYTHON_DIRECT_CASE = 'runners/genlayer-py-std/test'


def read_text(p: Path) -> str:
	if p.suffix == '.gz':
		return gzip.open(p, 'rt', encoding='utf-8', errors='replace').read()
	return p.read_text(encoding='utf-8', errors='replace')


# ---------------------------------------------------------------- tag expressions
def tokenize(expr: str) -> list[str]:
	return re.findall(r'[A-Za-z0-9_\-]+|[()&|!]', expr)


def tag_expr(expr: str):
	"""Small recursive-descent parser for ya-test-runner tag filters: | lowest, then &, then !."""
	toks = tokenize(expr)
	pos = 0

	def peek():
		return toks[pos] if pos < len(toks) else None

	def take():
		nonlocal pos
		pos += 1
		return toks[pos - 1]

	def p_or():
		left = p_and()
		while peek() == '|':
			take()
			right = p_and()
			left = (lambda a, b: lambda t: a(t) or b(t))(left, right)
		return left

	def p_and():
		left = p_not()
		while peek() == '&':
			take()
			right = p_not()
			left = (lambda a, b: lambda t: a(t) and b(t))(left, right)
		return left

	def p_not():
		if peek() == '!':
			take()
			inner = p_not()
			return lambda t: not inner(t)
		if peek() == '(':
			take()
			inner = p_or()
			if take() != ')':
				raise ValueError(f'unbalanced: {expr}')
			return inner
		name = take()
		if name == 'true':
			return lambda t: True
		return lambda t, n=name: n in t

	fn = p_or()
	if pos != len(toks):
		raise ValueError(f'trailing tokens in {expr!r}')
	return fn


# ---------------------------------------------------------------- parsers
def parse_inventory(text: str) -> list[tuple[str, frozenset[str]]]:
	cases = re.findall(r"name: '([^']+)'\n      tags:\n((?:        - '[^']+'\n)*)", text)
	return [(n, frozenset(re.findall(r"'([^']+)'", t))) for n, t in cases]


def parse_status_lines(text: str) -> dict[str, str]:
	out = {}
	for line in ANSI.sub('', text).splitlines():
		m = re.match(r'^([✓✗⊘]) (\S+)', line)
		if m:
			out[m.group(2)] = STATUS[m.group(1)]
	return out


def parse_summary_counts(text: str) -> dict[str, int]:
	t = ANSI.sub('', text)
	s = re.search(r'success_count: (\d+)\n\s+failed_count: (\d+)', t)
	return {'success_count': int(s.group(1)), 'failed_count': int(s.group(2))} if s else {}


def parse_plan_names(text: str) -> list[str]:
	"""Every quoted test name in a `show plan` dump (services and step labels excluded)."""
	names = re.findall(r"'((?:tests|executor|modules|runners)/[^']+)'", text)
	seen, out = set(), []
	for n in names:
		if n not in seen:
			seen.add(n)
			out.append(n)
	return out


def parse_junit(p: Path) -> list[dict]:
	root = ET.parse(p).getroot()
	rows = []
	for tc in root.iter('testcase'):
		if tc.find('failure') is not None:
			st, el = 'fail', tc.find('failure')
		elif tc.find('error') is not None:
			st, el = 'error', tc.find('error')
		elif tc.find('skipped') is not None:
			st, el = 'skipped', tc.find('skipped')
		else:
			st, el = 'pass', None
		msg = (el.get('message') or '') if el is not None else ''
		rows.append({
			'classname': tc.get('classname') or '',
			'name': tc.get('name') or '',
			'status': st,
			'message': msg.splitlines()[0][:200] if msg else '',
		})
	return rows


def classify_py(row: dict) -> str:
	m = row['message']
	if row['status'] == 'pass':
		return ''
	if "name 'S' is not defined" in m or (row['status'] == 'error' and 'vecdb' in row['name']):
		return 'env: CPython 3.12.3 typing bug (PEP 695 + __future__ annotations)'
	if row['status'] == 'error' and ('embeddings' in row['name'] or 'embeddings' in row['classname']):
		return 'env: huggingface.co unreachable (model download at import)'
	return 'not investigated'


def pytest_tail(text: str) -> dict:
	t = ANSI.sub('', text)
	m = re.findall(r'=+ (.*?) in [\d.]+s', t)
	cov = re.search(r'Total coverage: ([\d.]+)%', t) or re.search(r'total of (\d+) is less', t)
	plat = re.search(r'platform linux -- Python ([0-9.]+)', t)
	return {
		'final_line': m[-1] if m else '',
		'coverage_percent': float(cov.group(1)) if cov else None,
		'python': plat.group(1) if plat else None,
		'exit': int(re.search(r'EXIT (\d+)', t).group(1)),
	}



FULL_RUN_CAUSES = [
	('modules are required but not running', 'env: run used a bare manager (LLM module needs keys, web module needs the webdriver image)'),
	('wasm32-wasip1', 'env: wasm32-wasip1 Rust std not downloadable'),
	('LSQLITE3', 'env: nix-shell variables (LSQLITE3_SRC, LUA_INCLUDE) not set; nix cache unreachable'),
	('cargo-afl', 'env: cargo-afl / AFL++ not installed (fuzz job tooling)'),
	('permits were not consumed', 'test bug: permits test calls run_genvm without required bucket_totals (see permits probe)'),
	("name 'S' is not defined", 'env: CPython 3.12.3 typing bug + huggingface.co unreachable'),
	('huggingface.co', 'env: huggingface.co unreachable'),
	("'internal error'", 'env: memory cgroup OOM-kill under parallel load'),
]


def full_run_reasons(text: str) -> dict[str, str]:
	t = ANSI.sub('', text)
	out = {}
	blocks = re.split(r'^(?=[✓✗⊘] )', t, flags=re.M)
	for b in blocks:
		m = re.match(r'✗ (\S+)', b)
		if not m:
			continue
		reason = 'not investigated'
		for needle, label in FULL_RUN_CAUSES:
			if needle in b[:20000]:
				reason = label
				break
		out[m.group(1)] = reason
	return out


def parse_cargo(text: str) -> dict:
	res = {'binaries': [], 'failed_tests': {}}
	cur = None
	for line in text.splitlines():
		m = re.match(r'\s+Running (unittests )?(\S+)', line)
		if m:
			cur = (m.group(1) or '') + m.group(2)
		m = re.match(r'test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored', line)
		if m and cur:
			res['binaries'].append({'target': cur, 'passed': int(m.group(2)), 'failed': int(m.group(3)), 'ignored': int(m.group(4))})
		m = re.match(r'^test (\S+) \.\.\. FAILED', line)
		if m:
			res['failed_tests'][m.group(1)] = ''
	blocks = re.split(r'^---- ', text, flags=re.M)
	for b in blocks[1:]:
		name = b.split(' ', 1)[0]
		if 'test-server.genlayer.com' in b or ('READING_BODY' in b and 'max_size' in name):
			cause = 'env: test-server.genlayer.com not resolvable from the sandbox'
		elif 'localhost.direct' in b or 'loopback' in name:
			cause = 'env: localhost.direct not resolvable (no local DNS in the sandbox)'
		elif 'dflt_requests' in b or name.startswith('test_status') or name == 'test_echo_post':
			cause = 'env: external test server not resolvable from the sandbox'
		else:
			cause = 'not investigated'
		res['failed_tests'][name] = cause
	res['totals'] = {k: sum(b[k] for b in res['binaries']) for k in ('passed', 'failed', 'ignored')}
	res['exit'] = int(re.search(r'EXIT (\d+)', text).group(1))
	return res


# ---------------------------------------------------------------- main
def main() -> int:
	summary: dict = {'sources': {}}

	# inventory + CI coverage
	inv = parse_inventory(read_text(LOGS / 'inventory_show_test.txt'))
	presets = {f.stem: f.read_text().strip() for f in sorted(PRESETS.glob('*.txt'))}
	jobs = {j: tag_expr(presets[p[:-4]]) for j, p in CI_JOBS.items()}
	ci_rows = []
	for name, tags in inv:
		hit = [j for j, fn in jobs.items() if fn(tags)]
		if name == PYTHON_DIRECT_CASE:
			hit.append('pr+queue/module-test-python (direct poetry)')
		ci_rows.append({'case': name, 'tags': ' '.join(sorted(tags)), 'ci_jobs': '; '.join(hit), 'in_any_ci_job': int(bool(hit))})
	with open(OUT / 'ci_coverage.csv', 'w', newline='') as f:
		w = csv.DictWriter(f, fieldnames=list(ci_rows[0]))
		w.writeheader()
		w.writerows(ci_rows)
	never = [r for r in ci_rows if not r['in_any_ci_job']]
	summary['inventory'] = {
		'total_cases': len(inv),
		'by_tagset': {k: v for k, v in Counter(r['tags'] for r in ci_rows).most_common()},
		'per_job': {j: sum(1 for r in ci_rows if j in r['ci_jobs']) for j in CI_JOBS},
		'never_run_by_ci': len(never),
		'never_run_by_ci_by_tagset': dict(Counter(r['tags'] for r in never).most_common()),
	}

	# filter placement (documented form vs CI form)
	before = parse_plan_names(read_text(LOGS / 'plan_filter_before_run.txt'))
	after = parse_plan_names(read_text(LOGS / 'plan_filter_after_run.txt'))
	none = parse_plan_names(read_text(LOGS / 'plan_no_filter.txt'))
	summary['filter_placement'] = {
		'plan_steps_filter_before_subcommand': len(before),
		'plan_steps_filter_after_subcommand': len(after),
		'plan_steps_no_filter': len(none),
		'before_equals_unfiltered': before == none,
	}

	# release preset run
	rel_text = read_text(LOGS / 'release_preset.log')
	rel_status = parse_status_lines(rel_text)
	rel_counts = parse_summary_counts(rel_text)
	failed_listed = re.findall(r"^\s+- '([^']+)'", ANSI.sub('', rel_text).split('Test execution summary')[-1], re.M)
	rel_rows = []
	for n in after:
		st = rel_status.get(n)
		if st is None:
			st = 'fail' if n in failed_listed else 'pass (silent prepare)'
		cause = ''
		if st != 'pass' and st != 'pass (silent prepare)':
			if '_rust' in n:
				cause = 'env: rustup cannot download wasm32-wasip1 std (static.rust-lang.org unreachable)'
			elif 'exploits/oom' in n:
				cause = 'env: sandbox 6 GiB memory cgroup OOM-killed genvm while the s and v steps ran in parallel'
			else:
				cause = 'unclassified'
		rel_rows.append({'step': n, 'status': st, 'root_cause': cause})
	with open(OUT / 'release_preset_results.csv', 'w', newline='') as f:
		w = csv.DictWriter(f, fieldnames=['step', 'status', 'root_cause'])
		w.writeheader()
		w.writerows(rel_rows)
	c = Counter(r['status'] for r in rel_rows)
	files = sorted({r['step'].split('.jsonnet')[0] for r in rel_rows if '.jsonnet' in r['step']})
	bad_files = sorted({r['step'].split('.jsonnet')[0] for r in rel_rows if '.jsonnet' in r['step'] and r['status'] in ('fail', 'skipped')})
	summary['release_preset'] = {
		'filter': presets['release'],
		'planned_steps': len(after),
		'printed_pass': c['pass'],
		'silent_prepare_pass': c['pass (silent prepare)'],
		'fail': c['fail'],
		'skipped_dependency_failed': c['skipped'],
		'runner_success_count': rel_counts.get('success_count'),
		'runner_failed_count': rel_counts.get('failed_count'),
		'test_files': len(files),
		'test_files_not_all_green': len(bad_files),
		'root_causes': dict(Counter(r['root_cause'] for r in rel_rows if r['root_cause'])),
	}

	# oom isolation
	oom = {}
	for i in (1, 2, 3):
		oom[f'parallel_{i}'] = parse_status_lines(read_text(LOGS / f'oom_parallel_rerun_{i}.log'))
	for s in ('0s', '0v'):
		oom[f'serial_{s}'] = parse_status_lines(read_text(LOGS / f'oom_serial_{s}.log'))
	par_fail = sum(1 for i in (1, 2, 3) for k, v in oom[f'parallel_{i}'].items() if v == 'fail')
	ser_fail = sum(1 for s in ('0s', '0v') for v in oom[f'serial_{s}'].values() if v == 'fail')
	summary['oom_isolation'] = {
		'parallel_reruns': 3,
		'parallel_reruns_with_one_failed_step': sum(1 for i in (1, 2, 3) if 'fail' in oom[f'parallel_{i}'].values()),
		'parallel_failed_steps_total': par_fail,
		'serial_runs': 2,
		'serial_failed_steps': ser_fail,
	}

	# python SDK
	py_rows = []
	py_sum = {}
	for tag, base in [('3.12.3', 'py_std_3.12.3'), ('3.12.3 continue', 'py_std_3.12.3_continue'),
	                  ('3.12.13', 'py_std_3.12.13'), ('3.12.13 continue', 'py_std_3.12.13_continue')]:
		rows = parse_junit(LOGS / f'{base}.junit.xml')
		for r in rows:
			r['run'] = tag
			r['root_cause'] = classify_py(r)
		py_rows += rows
		cc = Counter(r['status'] for r in rows)
		py_sum[tag] = {**dict(cc), **pytest_tail(read_text(LOGS / f'{base}.log'))}
		py_sum[tag]['root_causes'] = dict(Counter(r['root_cause'] for r in rows if r['root_cause']))
	with open(OUT / 'py_std_results.csv', 'w', newline='') as f:
		w = csv.DictWriter(f, fieldnames=['run', 'classname', 'name', 'status', 'message', 'root_cause'])
		w.writeheader()
		w.writerows(py_rows)
	summary['py_std'] = py_sum

	# full unfiltered run (all tiers, this environment)
	full = read_text(LOGS / 'full_suite_unfiltered.log.gz')
	fs = parse_status_lines(full)
	freasons = full_run_reasons(full)
	fcounts = parse_summary_counts(full)
	tagmap = dict(inv)
	frows = []
	for n, st in sorted(fs.items()):
		base = n.split('.jsonnet')[0] + '.jsonnet' if '.jsonnet' in n else n
		tags = tagmap.get(base) or tagmap.get(n) or frozenset()
		frows.append({'step': n, 'status': st, 'tags': ' '.join(sorted(tags)), 'root_cause': freasons.get(n, '') if st == 'fail' else ''})
	with open(OUT / 'full_suite_results.csv', 'w', newline='') as f:
		w = csv.DictWriter(f, fieldnames=['step', 'status', 'tags', 'root_cause'])
		w.writeheader()
		w.writerows(frows)
	def grp(r):
		t = r['tags'].split()
		if 'integration' in t:
			for s in ('unstable', 'semi-stable', 'stable'):
				if s in t:
					return 'integration/' + s + ('+fuzz' if 'fuzz' in t else '')
			return 'integration/no-tier' + ('+fuzz' if 'fuzz' in t else '')
		if 'fuzz' in t:
			return 'rust fuzz'
		if 'rust' in t:
			return 'rust unit/example'
		if 'python' in t:
			return 'python'
		return 'other: ' + r['tags']
	g = Counter((grp(r), r['status']) for r in frows)
	summary['full_suite_unfiltered'] = {
		'runner_success_count': fcounts.get('success_count'),
		'runner_failed_count': fcounts.get('failed_count'),
		'printed': dict(Counter(r['status'] for r in frows)),
		'by_group': {f'{k[0]} | {k[1]}': v for k, v in sorted(g.items())},
		'fail_root_causes': dict(Counter(r['root_cause'] for r in frows if r['status'] == 'fail').most_common()),
	}

	summary['modules_cargo'] = parse_cargo(read_text(LOGS / 'modules_cargo_test.log'))
	nc = read_text(LOGS / 'modules_providers_nocapture.log')
	summary['modules_cargo']['provider_tests_skipped_no_key'] = nc.count('skipping test: API key is not set')
	summary['modules_cargo']['provider_tests_reported_passed'] = int(re.search(r'test result: ok\. (\d+) passed', nc).group(1))
	summary['permits'] = {
		'isolated_unmodified': parse_status_lines(read_text(LOGS / 'permits_isolated.log')),
		'signature_check': read_text(LOGS / 'permits_signature_check.txt').strip().splitlines(),
		'probe_step1_bucket_totals_only': parse_status_lines(read_text(LOGS / 'permits_probe_step1_bucket_totals.log')),
		'probe_step2_all_fields': parse_status_lines(read_text(LOGS / 'permits_probe_step2_all_fields.log')),
	}

	# module self-checks
	mtext = read_text(LOGS / 'module_selfcheck.log')
	checks = re.findall(r'### (S\d) ([^\n]+)\ncmd: [^\n]+\nexit: (\d+)\n(.*?)(?=\n### |\Z)', mtext, re.S)
	summary['module_selfcheck'] = {
		k: {'what': w, 'exit': int(e), 'error_lines': len(re.findall(r'"level":"error"|^Error:', body, re.M)),
		    'no_valid_backend_logged': 'no valid backend detected' in body}
		for k, w, e, body in checks
	}

	# post-install idempotency
	p2 = read_text(LOGS / 'post_install_run2.log')
	shas = read_text(LOGS / 'genvm_bin_sha_before_after_run1.txt').split()
	summary['post_install'] = {
		'run1_exit': int(re.search(r'EXIT (\d+)', read_text(LOGS / 'post_install_run1.log.gz')).group(1)),
		'run2_exit': int(re.search(r'EXIT (\d+)', p2).group(1)),
		'run2_error': 'MemoryError: std::bad_alloc' if 'std::bad_alloc' in p2 else '',
		'genvm_sha_before_run1': shas[0],
		'genvm_sha_after_run1': shas[2],
	}

	# drift + auto-written snapshots
	gs = read_text(LOGS / 'git_status_after_runs.txt').splitlines()
	summary['tree_changes_after_runs'] = {
		'modified_tracked': [l[3:] for l in gs if l.startswith(' M')],
		'new_untracked': [l[3:] for l in gs if l.startswith('??')],
	}
	summary['pep695_repro'] = read_text(LOGS / 'pep695_repro.txt').strip().splitlines()

	for p in sorted(LOGS.iterdir()):
		summary['sources'][p.name] = p.stat().st_size
	(OUT / 'summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
	return 0


if __name__ == '__main__':
	sys.exit(main())
