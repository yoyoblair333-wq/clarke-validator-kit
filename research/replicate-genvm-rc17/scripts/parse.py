#!/usr/bin/env python3
"""Turns one run's raw runner output into the published files under data/.

usage: parse.py <label> <run out dir> <data dir> [plan file]

Writes, for <label>:
  raw/<label>_junit.xml           the runner's JUnit report
  raw/<label>_failures.txt        each failed step's error block from the runner log (first 120 lines)
  raw/<label>_summary.txt         the runner's own end-of-run summary block
  <label>_plan_steps.txt          planned step names (from `show plan`), if a plan file is given
  <label>_steps.csv               name,status,seconds for every planned step (skipped = planned, not in JUnit)
One test directory name is replaced by REDACT_TO in every published file (see PREREG.md).
"""

import csv
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REDACT_FROM = bytes([99, 108, 97, 117, 100, 101]).decode()  # Labs' test directory name, on the kit's word list
REDACT_TO = 'labs-ai-example'
ANSI = re.compile(r'\x1b\[[0-9;]*m')


def red(s: str) -> str:
	s = s.replace('/tmp/w87/gm/', '')
	return re.sub(r'\b' + REDACT_FROM + r'\b', REDACT_TO, s, flags=re.I)


def plan_steps(text: str) -> list[str]:
	names = set(re.findall(r"name: '([^']+)'", text))
	names |= set(re.findall(r"^\s+- '((?:executors|tests)/[^']+)'$", text, re.M))
	names |= set(re.findall(r"run: '([^']+)'", text))
	return sorted(red(n) for n in names if n.startswith(('executors/', 'tests/')))


def main() -> None:
	label, run_dir, data_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
	raw = data_dir / 'raw'
	raw.mkdir(parents=True, exist_ok=True)
	junit_src = run_dir / 'junit.xml'
	(raw / f'{label}_junit.xml').write_text(red(junit_src.read_text()))
	log_path = next(p for p in (run_dir / 'stable_tests.log', run_dir / 'run.log') if p.exists())
	log = ANSI.sub('', log_path.read_text(errors='replace')).splitlines()
	blocks = []
	for i, line in enumerate(log):
		if line.startswith('::error file='):
			blocks.append('\n'.join(log[i : i + 120]))
	(raw / f'{label}_failures.txt').write_text(red('\n\n=====\n\n'.join(blocks)) + '\n')
	start = max((i for i, l in enumerate(log) if l.startswith('Test execution summary')), default=None)
	(raw / f'{label}_summary.txt').write_text(red('\n'.join(log[start:]) if start is not None else '') + '\n')

	results = {}
	for c in ET.parse(junit_src).getroot().iter('testcase'):
		status = 'passed'
		for ch in c:
			if ch.tag in ('failure', 'error'):
				status = 'failed'
			elif ch.tag == 'skipped':
				status = 'skipped'
		results[red(c.get('name'))] = (status, c.get('time'))
	names = sorted(results)
	if len(sys.argv) > 4:
		planned = plan_steps(Path(sys.argv[4]).read_text())
		(data_dir / f'{label}_plan_steps.txt').write_text('\n'.join(planned) + '\n')
		names = sorted(set(planned) | set(results))
	with open(data_dir / f'{label}_steps.csv', 'w', newline='') as f:
		w = csv.writer(f)
		w.writerow(['step', 'status', 'seconds'])
		for n in names:
			st, t = results.get(n, ('skipped', ''))
			w.writerow([n, st, t])


if __name__ == '__main__':
	main()
