#!/usr/bin/env python3
"""Recomputes every number in README.md and RESULTS.md from data/.

Run from a fresh shell, from this folder or from anywhere:
    python3 -I verify.py
Needs only Python 3.10+ (standard library). Exits 0 when every check passes;
checks whose inputs are not present print SKIP and do not fail.
"""

import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE / 'data'
RAW = D / 'raw'
fails = 0
passes = 0


def check(label, ok, **ctx):
	global fails, passes
	if ok:
		passes += 1
		print(f'PASS  {label}')
	else:
		fails += 1
		print(f'FAIL  {label}  {ctx}')


def skip(label, why):
	print(f'SKIP  {label}  ({why})')


def sha(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def junit(path):
	out = {}
	for c in ET.parse(path).getroot().iter('testcase'):
		st = 'passed'
		for ch in c:
			if ch.tag in ('failure', 'error'):
				st = 'failed'
			elif ch.tag == 'skipped':
				st = 'skipped'
		out[c.get('name')] = st
	return out


def case_of(step: str) -> str:
	return step.rsplit('/', 1)[0]


if sys.version_info < (3, 10):
	skip('all checks', 'Python 3.10+ needed')
	sys.exit(0)

plan = json.loads((HERE / 'prereg' / 'plan.json').read_text())

# ---- pre-registration and manifest ------------------------------------------------------------
for line in (HERE / 'PREREG.sha256').read_text().splitlines():
	h, rel = line.split()
	check(f'PREREG.sha256: {rel} unchanged since pre-registration', sha((HERE / rel).read_bytes()) == h)

man = HERE / 'MANIFEST.sha256'
if man.exists():
	bad = []
	for line in man.read_text().splitlines():
		h, rel = line.split(maxsplit=1)
		p = HERE / rel
		if not p.exists() or sha(p.read_bytes()) != h:
			bad.append(rel)
	check('MANIFEST.sha256: every listed file matches', not bad, bad=bad)
else:
	skip('MANIFEST.sha256', 'file missing')

# ---- the plan --------------------------------------------------------------------------------
planned = (D / 'rc17_plan_steps.txt').read_text().split()
check('planned steps = 3,576 (prereg)', len(planned) == plan['planned_steps_rc17'] == 3576, n=len(planned))
area = {}
for s in planned:
	p = s.split('/')
	k = '/'.join(p[:2]) if p[0] == 'executors' else '/'.join(p[:3])
	area[k] = area.get(k, 0) + 1
check('planned steps by area match prereg', area == plan['planned_by_area_rc17'], got=area)
check('inventory plan (run after the main run) = pre-run plan',
      (D / 'rc17_plan_steps_inventory.txt').read_text().split() == planned)

# ---- the main run ----------------------------------------------------------------------------
main = junit(RAW / 'rc17_junit.xml')
status = {s: main.get(s, 'skipped') for s in planned}
check('every JUnit test case is a planned step', set(main) <= set(planned))
with open(D / 'rc17_steps.csv') as f:
	csv_status = {r['step']: r['status'] for r in csv.DictReader(f)}
check('rc17_steps.csv = JUnit + plan', csv_status == status)
n_pass = sum(v == 'passed' for v in status.values())
n_fail = sum(v == 'failed' for v in status.values())
n_skip = sum(v == 'skipped' for v in status.values())
check('main run: 3,542 passed / 12 failed / 22 skipped', (n_pass, n_fail, n_skip) == (3542, 12, 22), got=(n_pass, n_fail, n_skip))
frac = n_pass / len(planned)
check(f'pass fraction {frac:.4f} = 99.05% >= 98%', round(frac * 100, 2) == 99.05 and frac >= plan['thresholds']['H1_pass_fraction'])
summ = (RAW / 'rc17_summary.txt').read_text()
check("runner's own summary: success_count 3021 printed + 521 silent prepare passes = 3,542",
      'success_count: 3021' in summ and 'failed_count: 34' in summ
      and sum(1 for s, v in status.items() if v == 'passed' and s.endswith('/prepare')) >= 521)

cell = dict(l.split('\t')[:2] for l in (RAW / 'rc17_cell_steps.tsv').read_text().splitlines() if '\t' in l)
check('cell steps: post-install 0, smoke 124 (pass), configure 0, stable tests 1',
      cell == {'post_install': '0', 'smoke': '124', 'configure': '0', 'stable_tests': '1'}, got=cell)
arts = (RAW / 'rc17_artifacts.sha256').read_text()
check('tested tarballs = pre-registered hashes',
      all(v['sha256'] in arts for v in plan['releases']['primary']['assets'].values()))

# ---- causes of the 12 failures ------------------------------------------------------------------
failures_txt = (RAW / 'rc17_failures.txt').read_text().split('\n\n=====\n\n')
rerun = junit(RAW / 'rc17_rerun_junit.xml')
dmesg = (RAW / 'rc17_dmesg_oom.txt').read_text()
causes = {}
for s, v in status.items():
	if v != 'failed':
		continue
	block = next((b for b in failures_txt if f'file={case_of(s)}::' in b), '')
	if s.endswith('/prepare') and 'wasm32-wasip1` target may not be installed' in block:
		causes[s] = 'sandbox: no wasm32-wasip1 std'
	elif "reason: 'internal error'" in block and rerun.get(s) == 'passed':
		causes[s] = 'sandbox: memory (passes alone)'
	else:
		causes[s] = 'unexplained'
cc = {}
for c in causes.values():
	cc[c] = cc.get(c, 0) + 1
check('failures: 6 rust-contract prepares without wasm32-wasip1, 6 memory steps that pass alone, 0 unexplained',
      cc == {'sandbox: no wasm32-wasip1 std': 6, 'sandbox: memory (passes alone)': 6}, got=cc)
check('kernel log: memory-cgroup kills of genvm processes during the main run',
      len(re.findall(r'Killed process \d+ \(genvm\)', dmesg)) >= 6)
failed_cases = {case_of(s) for s, v in status.items() if v == 'failed'}
check('all 22 skipped steps belong to a case with a failed step (dependency failed)',
      all(case_of(s) in failed_cases for s, v in status.items() if v == 'skipped'))
still = sorted(s for s in causes if causes[s].startswith('sandbox: memory') and rerun.get(s) != 'passed')
check('rerun alone: every memory step passes', not still)
check('rerun alone: the 6 rust prepares fail again', sum(1 for s, v in rerun.items() if s.endswith('/prepare') and v == 'failed') == 6)
by_area = {}
for s, v in status.items():
	p = s.split('/')
	k = '/'.join(p[:2]) if p[0] == 'executors' else '/'.join(p[:3])
	by_area.setdefault(k, {'passed': 0, 'failed': 0, 'skipped': 0})[v] += 1
check('per-area table (RESULTS.md)', by_area == {
	'executors/v0.2.x': {'passed': 703, 'failed': 1, 'skipped': 0},
	'executors/v0.3.x': {'passed': 1330, 'failed': 6, 'skipped': 11},
	'executors/v0.4.x': {'passed': 1406, 'failed': 5, 'skipped': 11},
	'tests/system/cross-major': {'passed': 61, 'failed': 0, 'skipped': 0},
	'tests/system/cross-major-observability': {'passed': 23, 'failed': 0, 'skipped': 0},
	'tests/system/manager-socket': {'passed': 17, 'failed': 0, 'skipped': 0},
	'tests/system/permits': {'passed': 1, 'failed': 0, 'skipped': 0},
	'tests/system/check-install': {'passed': 1, 'failed': 0, 'skipped': 0}}, got=by_area)
rust_cases = {case_of(s) for s, c in causes.items() if 'wasm32' in c}
sk = [s for s, v in status.items() if v == 'skipped']
check('skipped: 18 behind the Rust prepares, 4 behind the memory steps',
      sum(case_of(s) in rust_cases for s in sk) == 18 and sum(case_of(s) not in rust_cases for s in sk) == 4)
check('the 4 memory-dependent skipped steps pass in the rerun',
      all(rerun.get(s) == 'passed' for s in sk if case_of(s) not in rust_cases))
win = {l.split('\t')[0]: int(l.split('\t')[1]) for l in (RAW / 'rc17_run_window.tsv').read_text().splitlines()}
lo, hi = win['stable_tests_start_epoch_s'] - win['boot_epoch_s'], win['stable_tests_end_epoch_s'] - win['boot_epoch_s']
kills = [(float(t), int(r)) for t, r in re.findall(r'\[\s*([\d.]+)\] Memory cgroup out of memory: Killed process \d+ \(genvm\) total-vm:\d+kB, anon-rss:(\d+)kB', dmesg)]
check('dmesg: 9 genvm kills, all inside the main run window; 5 of them above 2 GB anon RSS',
      len(kills) == 9 and all(lo <= t <= hi for t, _ in kills) and sum(r > 2_000_000 for _, r in kills) == 5)
cell_t = {l.split('\t')[0]: l.split('\t')[2] for l in (RAW / 'rc17_cell_steps.tsv').read_text().splitlines() if l.count('\t') == 2}
check('main test run took 2,982 s (49 min)', cell_t.get('stable_tests') == '2982')
check('post-install took 1,185 s; unpacked install 1,791,158,135 bytes',
      cell_t.get('post_install') == '1185' and (RAW / 'rc17_unpacked_bytes.txt').read_text().split()[0] == '1791158135')
pt = [c.get('time') for c in ET.parse(RAW / 'rc17_junit.xml').getroot().iter('testcase') if c.get('name') == 'tests/system/permits/queued-run']
check('permits test time 5.7 s', pt and round(float(pt[0]), 1) == 5.7)
h1 = frac >= 0.98 and cc.get('unexplained', 0) == 0
check('H1 supported (>= 98% pass and every failure has a shown cause)', h1)

# ---- H2 ----------------------------------------------------------------------------------------
check('H2 supported: tests/system/permits/queued-run passed', status.get('tests/system/permits/queued-run') == 'passed')

# ---- the cross-major suites ------------------------------------------------------------------------
xm = [s for s in planned if s.startswith('tests/system/cross-major')]
check('cross-major steps in plan: 61 + 23 = 84', len(xm) == 84)
check('main run: all 84 cross-major steps passed', all(status[s] == 'passed' for s in xm))
runs = [junit(RAW / f'rc17_xm_run{i}.junit.xml') for i in (1, 2, 3)]
check('three repeat runs: same 84 steps, all passed each time',
      all(set(r) == set(xm) and all(v == 'passed' for v in r.values()) for r in runs))
hashes = {}
with open(D / 'rc17_xm_hashes.csv') as f:
	for r in csv.DictReader(f):
		hashes.setdefault(r['artifact'], {})[int(r['run'])] = r['hash_b64']
check('40 hash artifacts per run', len(hashes) == 40 and all(set(v) == {1, 2, 3} for v in hashes.values()))
check('H3 supported: every hash identical across the three runs', all(len(set(v.values())) == 1 for v in hashes.values()))
check('cross-major routing at rc17 pairs executor lines v0.2 and v0.3 (both directions)', any('v02-to-v03' in a for a in hashes) and any('v03-to-v02' in a for a in hashes) and not any('v04' in a for a in hashes))

# ---- negative controls ---------------------------------------------------------------------------
ctl = dict(l.split('\t') for l in (D / 'rc17_controls.tsv').read_text().splitlines() if '\t' in l)
nc1 = junit(RAW / 'rc17_nc1.junit.xml')
check('NC1: edited expected output is reported failed (semantics mismatch); tree restored',
      any(v == 'failed' for v in nc1.values()) and 'semantics mismatch' in (RAW / 'rc17_nc1_failure.txt').read_text()
      and ctl['nc1_exit'] != '0' and ctl['nc1_restored'] == '0')
nc2 = junit(RAW / 'rc17_nc2.junit.xml')
check('NC2 / F6 still present: removed golden hash is written back and the step passes',
      ctl['nc2_file_written'] == '1' and ctl['nc2_exit'] == '0' and nc2 and all(v == 'passed' for v in nc2.values())
      and (RAW / 'rc17_nc2_original.hash').read_bytes() == (RAW / 'rc17_nc2_rewritten.hash').read_bytes())

# ---- F1, F4, F5 and coverage ------------------------------------------------------------------------
with open(D / 'rc17_tests_tags.csv') as f:
	tests = [(r['test'], set(r['tags'].split())) for r in csv.DictReader(f)]


def in_queue(n, t):  # support/ci/pipelines/tests.py: the five queue cells' filters
	return ((n.startswith('executors/') and 'rust' in t and 'integration' not in t)
	        or (not n.startswith('executors/') and 'rust' in t)
	        or ('rust' not in t and 'integration' not in t)
	        or ('integration' in t))


orphans = [n for n, t in tests if not in_queue(n, t)]
check('F1 fixed: 0 of 4,109 test steps are in no CI job', len(tests) == 4109 and not orphans, n=len(orphans))
rel = [n for n, t in tests if {'integration', 'stable'} <= t and 'bench' not in t]
check('release filter selects 3,576 of 4,109 (87.0%); 533 (13.0%) left to other jobs',
      len(rel) == 3576 and sorted(rel) == planned and round(533 / 4109 * 100, 1) == 13.0)
smoke = (RAW / 'rc17_smoke.log').read_text()
check('F4 still present: smoke passes (exit 124) while the module logs no valid backend',
      cell.get('smoke') == '124' and 'no valid backend detected' in smoke)
check('F5 fixed: a filter placed before the subcommand is now rejected, not ignored',
      'unrecognized arguments: --filter-tag' in (RAW / 'rc17_f5_filter_before.txt').read_text())

# ---- text and key scans -------------------------------------------------------------------------
files = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
ban = set(json.loads((HERE / 'prereg' / 'wordscan.json').read_text())['sha256'])
hits = []
for p in files:
	t = p.read_bytes().decode('utf-8', 'ignore').lower()
	toks = re.findall(r'[a-z0-9][a-z0-9-]*', t)
	if any(sha(c.encode()) in ban for c in toks + [a + ' ' + b for a, b in zip(toks, toks[1:])]):
		hits.append(str(p.relative_to(HERE)))
check('word scan: no listed word in any file', not hits, files=hits)
keys = Path('/root/.config/glkit/keys.json')
if keys.exists():
	vals = set()

	def walk(o):
		if isinstance(o, dict):
			for v in o.values():
				walk(v)
		elif isinstance(o, list):
			for v in o:
				walk(v)
		elif isinstance(o, str) and len(o) >= 16:
			vals.add(o.lower().removeprefix('0x'))

	walk(json.loads(keys.read_text()))
	leaks = [str(p.relative_to(HERE)) for p in files if any(v in p.read_bytes().decode('utf-8', 'ignore').lower() for v in vals)]
	check('key scan: no key material in any file', not leaks, files=leaks)
else:
	skip('key scan', 'no local key file on this machine')
check('studionet transactions = 0', plan['studionet_transactions'] == 0)

print(f'\n{passes} passed, {fails} failed')
sys.exit(1 if fails else 0)
