#!/usr/bin/env python3
"""Independent check of every headline number in README.md.

Reads only the raw logs in data/logs/ (and data/genvm_presets/), using its own simple
string handling. It shares no code with scripts/parse_logs.py. It then compares each
number with data/summary.json and with the value written in the README, and prints
PASS or FAIL for each. Exit code 0 only if every check passes.
"""
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / 'data' / 'logs'


def txt(name):
	p = LOGS / name
	raw = gzip.open(p, 'rb').read() if name.endswith('.gz') else p.read_bytes()
	return re.sub(r'\x1b\[[0-9;]*m', '', raw.decode('utf-8', 'replace'))


def marks(text, sym):
	return [l[2:].split(' in ')[0].split(' skipped')[0] for l in text.splitlines() if l.startswith(sym + ' ')]


results = []


def check(label, derived, summary_value, readme_token=None):
	ok = derived == summary_value
	if readme_token is not None:
		ok = ok and readme_token in README
	results.append((ok, label, derived, summary_value))


README = (ROOT / 'README.md').read_text()
S = json.loads((ROOT / 'data' / 'summary.json').read_text())

# 1. inventory
inv = txt('inventory_show_test.txt')
total = int(re.search(r'total: (\d+)', inv).group(1))
check('inventory: test cases', total, S['inventory']['total_cases'], '958')

# 2. never run by CI: evaluate presets by brute force over tag sets
blocks = inv.split('    -\n')[1:]
cases = []
for b in blocks:
	name = re.search(r"name: '([^']+)'", b).group(1)
	tags = set(re.findall(r"        - '([^']+)'", b))
	cases.append((name, tags))


def ev(expr, tags):
	py = expr
	for t in sorted(set(re.findall(r'[A-Za-z_\-]+', expr)), key=len, reverse=True):
		py = re.sub(r'(?<![\w\-])' + re.escape(t) + r'(?![\w\-])', repr(t in tags), py)
	py = py.replace('&', ' and ').replace('|', ' or ').replace('!', ' not ')
	return eval(py)


pre = {f.stem: f.read_text().strip() for f in (ROOT / 'data' / 'genvm_presets').glob('*.txt')}
never = [n for n, t in cases if not (ev(pre['rust'], t) or ev(pre['rust-fuzz'], t) or ev(pre['release'], t)) and n != 'runners/genlayer-py-std/test']
check('inventory: cases no CI job selects', len(never), S['inventory']['never_run_by_ci'], '26')

# 3. filter placement
def plan_count(name):
	return len(set(re.findall(r"'((?:tests|executor|modules|runners)/[^']+)'", txt(name))))
pb, pa, pn = plan_count('plan_filter_before_run.txt'), plan_count('plan_filter_after_run.txt'), plan_count('plan_no_filter.txt')
check('filter before `run`: planned steps (= unfiltered)', (pb, pb == pn), (S['filter_placement']['plan_steps_filter_before_subcommand'], S['filter_placement']['before_equals_unfiltered']))
check('filter after `run`: planned steps', pa, S['filter_placement']['plan_steps_filter_after_subcommand'], '758')

# 4. release preset
rel = txt('release_preset.log')
ok_, bad, skip = marks(rel, '✓'), marks(rel, '✗'), marks(rel, '⊘')
silent = pa - len(ok_) - len(bad) - len(skip)
check('release preset: printed passes', len(ok_), S['release_preset']['printed_pass'], '626')
check('release preset: silent prepare passes', silent, S['release_preset']['silent_prepare_pass'], '123')
check('release preset: total passing steps', len(ok_) + silent, S['release_preset']['printed_pass'] + S['release_preset']['silent_prepare_pass'], '749')
check('release preset: failed', len(bad), S['release_preset']['fail'])
check('release preset: skipped (dependency failed)', len(skip), S['release_preset']['skipped_dependency_failed'])
files = {l.split('.jsonnet')[0] for l in re.findall(r"'((?:tests)/[^']+\.jsonnet/[^']+)'", txt('plan_filter_after_run.txt'))}
badfiles = {n.split('.jsonnet')[0] for n in bad + skip}
check('release preset: test files', len(files), S['release_preset']['test_files'], '125')
check('release preset: test files fully green', len(files) - len(badfiles), S['release_preset']['test_files'] - S['release_preset']['test_files_not_all_green'], '122')

# 5. oom isolation
par = sum(1 for i in (1, 2, 3) if marks(txt(f'oom_parallel_rerun_{i}.log'), '✗'))
ser = sum(len(marks(txt(f'oom_serial_{s}.log'), '✗')) for s in ('0s', '0v'))
check('oom: parallel reruns with a failed step (of 3)', par, S['oom_isolation']['parallel_reruns_with_one_failed_step'], '3 of 3')
check('oom: failed steps when run one at a time', ser, S['oom_isolation']['serial_failed_steps'])

# 6. python SDK
def tail(name):
	return re.findall(r'=+ ([^=]+?) in [\d.]+s', txt(name))[-1].strip()
check('py 3.12.3 as documented', tail('py_std_3.12.3.log'), S['py_std']['3.12.3']['final_line'], '5 errors')
check('py 3.12.3 continue', tail('py_std_3.12.3_continue.log'), S['py_std']['3.12.3 continue']['final_line'], '373 failed, 263 passed')
check('py 3.12.13 continue', tail('py_std_3.12.13_continue.log'), S['py_std']['3.12.13 continue']['final_line'], '642 passed')
c1 = float(re.search(r'Total coverage: ([\d.]+)', txt('py_std_3.12.3_continue.log')).group(1))
c2 = float(re.search(r'Total coverage: ([\d.]+)', txt('py_std_3.12.13_continue.log')).group(1))
check('py coverage 3.12.3 / 3.12.13', (c1, c2), (S['py_std']['3.12.3 continue']['coverage_percent'], S['py_std']['3.12.13 continue']['coverage_percent']), '73.76')
nm = txt('py_std_3.12.3_continue.junit.xml').count("NameError: name 'S' is not defined")
check('py 3.12.3: failures with the PEP 695 NameError (junit messages)', nm >= 373, True)
rep = txt('pep695_repro.txt')
check('CPython repro: 3.12.3 fails, 3.12.13 and 3.13 pass', ('3.12.3 NameError' in rep, '3.12.13 OK' in rep, '3.13.18 OK' in rep), (True, True, True))

# 7. modules cargo
mc = txt('modules_cargo_test.log')
p = sum(int(x) for x in re.findall(r'test result: \w+\. (\d+) passed', mc))
f = sum(int(x) for x in re.findall(r'test result: \w+\. \d+ passed; (\d+) failed', mc))
check('modules cargo: passed / failed', (p, f), (S['modules_cargo']['totals']['passed'], S['modules_cargo']['totals']['failed']), '78 passed')
sk = txt('modules_providers_nocapture.log').count('skipping test: API key is not set')
check('modules: provider tests that skip as "passed" without keys', sk, S['modules_cargo']['provider_tests_skipped_no_key'], '20 of 20')

# 8. module self-checks + post-install
ms = txt('module_selfcheck.log')
s1 = ms.split('### S2')[0]
check('release smoke step: exit 124 (counted as pass) while logging "no valid backend detected"', ('exit: 124' in s1, 'no valid backend detected' in s1), (S['module_selfcheck']['S1']['exit'] == 124, S['module_selfcheck']['S1']['no_valid_backend_logged']))
p2 = txt('post_install_run2.log')
check('post-install second run fails', ('EXIT 1' in p2 and 'std::bad_alloc' in p2), S['post_install']['run2_exit'] == 1)

# 9. permits
check('permits test: fails unmodified, passes with probe patch', (bool(marks(txt('permits_isolated.log'), '✗')), bool(marks(txt('permits_probe_step2_all_fields.log'), '✓'))), (S['permits']['isolated_unmodified'].get('tests/cases/stable/permits') == 'fail', S['permits']['probe_step2_all_fields'].get('tests/cases/stable/permits') == 'pass'))

# 10. artifact pin
sha = txt('release_artifacts.sha256').split()[0]
check('release tarball sha256 matches the kit pin 029df682…4cb5', (sha.startswith('029df682'), sha.endswith('4cb5')), (True, True), '029df682')

w = max(len(r[1]) for r in results)
for ok, label, d, s in results:
	print(f"{'PASS' if ok else 'FAIL'}  {label:<{w}}  derived={d!r}  summary={s!r}")
nfail = sum(1 for r in results if not r[0])
print(f'\n{len(results) - nfail}/{len(results)} checks passed')
sys.exit(1 if nfail else 0)
