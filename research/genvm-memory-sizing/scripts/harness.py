"""Drive a GenVM release manager through Labs' MockHost and measure memory.

Phase `rss`:  one run at a time, every (contract, class) cell, N reps.
Phase `conc`: N concurrent validator runs inside a memory-limited cgroup.
Phase `admit`: permits exhaustion under each permits formula.
Phase `autoperm`: the manager's own permit autodetection vs /proc/meminfo.

Writes one JSON object per line. Never prints keys or addresses from outside
this harness; every address is a fixed test address.
"""

import argparse
import asyncio
import contextlib
import json
import os
import pickle
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PORT = 3978
URI = f'http://127.0.0.1:{PORT}'
CG_ROOT = None  # set in main: our own memory cgroup v1 directory

sys.path.insert(0, os.environ.get('GENVM_TEST_RUNNER', '/tmp/w78/gm/tests/runner'))
import origin.base_host as bh  # noqa: E402
import origin.calldata as cd  # noqa: E402
import origin.fees as fees  # noqa: E402
from gvm_extra.mock_host import MockHost, MockStorage  # noqa: E402
from origin.calldata import Address  # noqa: E402

PAGE = 4096
GIB = 1 << 30


def addr(n: int) -> Address:
	return Address(bytes([n]) + bytes(19))


# ---------------------------------------------------------------- contracts

C = HERE / 'contracts'
BIG = bytes(range(256)) * (4 * 1024 * 1024 // 256)  # 4 MiB argument


def contract_plan(name: str):
	"""(setup steps, measured step). A step: (address, code path | None, calldata)."""
	empty = cd.encode({})
	if name == 'rust':
		return [], (1, C / 'rust_storage_root.wasm', empty)
	if name == 'c2c':
		return (
			[(3, C / 'c2c_callee.py', empty), (1, C / 'c2c_caller.py', empty)],
			(1, None, cd.encode({'': 'main', 'args': [addr(3)]})),
		)
	args = {
		'big_calldata': [BIG],
		'web_render': ['http://192.88.99.78:8078/page.html'],
	}.get(name, [])
	return [(1, C / f'{name}.py', empty)], (1, None, cd.encode({'': 'main', 'args': args}))


CONTRACTS = ['noop', 'storage_heavy', 'big_calldata', 'web_render', 'llm_call', 'vecdb', 'c2c', 'rust']
CONTROL = 'alloc_1g'
NEEDS_MODULES = {'web_render', 'llm_call'}

# ---------------------------------------------------------------- /proc sampling


def _children(pid: int) -> list[int]:
	out = []
	try:
		for t in os.listdir(f'/proc/{pid}/task'):
			with open(f'/proc/{pid}/task/{t}/children') as f:
				out += [int(x) for x in f.read().split()]
	except OSError:
		pass
	return out


def descendants(pid: int) -> list[int]:
	res, todo = [], [pid]
	while todo:
		p = todo.pop()
		for c in _children(p):
			res.append(c)
			todo.append(c)
	return res


def _status(pid: int) -> dict[str, int]:
	d = {}
	try:
		with open(f'/proc/{pid}/status') as f:
			for line in f:
				k, _, v = line.partition(':')
				if k in ('VmRSS', 'VmHWM', 'VmSwap'):
					d[k] = int(v.split()[0]) * 1024
	except OSError:
		pass
	return d


def _comm(pid: int) -> str:
	try:
		with open(f'/proc/{pid}/comm') as f:
			return f.read().strip()
	except OSError:
		return ''


class Sampler(threading.Thread):
	"""Every `interval` s: sum VmRSS / VmSwap over the manager's descendants
	(the executor tree; the manager itself and its in-process modules are not
	in it), keep the per-pid VmHWM high-water mark, and optionally raise each
	new executor's oom_score_adj."""

	def __init__(self, mgr_pid: int, interval=0.01, cg: str | None = None, exec_adj: int | None = None):
		super().__init__(daemon=True)
		self.mgr_pid, self.interval, self.cg, self.exec_adj = mgr_pid, interval, cg, exec_adj
		self.stop_ev = threading.Event()
		self.lock = threading.Lock()
		self.reset()
		self.first_seen: dict[int, float] = {}
		self.adj_done: set[int] = set()

	def reset(self):
		with getattr(self, 'lock', contextlib.nullcontext()):
			self.peak_rss = 0
			self.peak_swap = 0
			self.peak_cg_swap = 0
			self.hwm: dict[int, int] = {}
			self.pids_seen: set[int] = set()
			self.samples = 0
			self.max_procs = 0

	def run(self):
		while not self.stop_ev.is_set():
			pids = descendants(self.mgr_pid)
			rss = swap = 0
			for p in pids:
				s = _status(p)
				if not s:
					continue
				rss += s.get('VmRSS', 0)
				swap += s.get('VmSwap', 0)
				if p not in self.first_seen:
					self.first_seen[p] = time.time()
				if self.exec_adj is not None and p not in self.adj_done:
					with contextlib.suppress(OSError):
						with open(f'/proc/{p}/oom_score_adj', 'w') as f:
							f.write(str(self.exec_adj))
					self.adj_done.add(p)
				with self.lock:
					self.pids_seen.add(p)
					if s.get('VmHWM', 0) > self.hwm.get(p, 0):
						self.hwm[p] = s['VmHWM']
			cg_swap = 0
			if self.cg:
				cg_swap = max(0, cg_read(self.cg, 'memory.memsw.usage_in_bytes') - cg_read(self.cg, 'memory.usage_in_bytes'))
			with self.lock:
				self.samples += 1
				self.max_procs = max(self.max_procs, len(pids))
				self.peak_rss = max(self.peak_rss, rss)
				self.peak_swap = max(self.peak_swap, swap)
				self.peak_cg_swap = max(self.peak_cg_swap, cg_swap)
			time.sleep(self.interval)

	def snapshot(self) -> dict:
		with self.lock:
			return {
				'peak_tree_rss': self.peak_rss,
				'sum_hwm': sum(self.hwm.values()),
				'max_hwm': max(self.hwm.values(), default=0),
				'peak_tree_swap': self.peak_swap,
				'peak_cg_swap': self.peak_cg_swap,
				'procs_seen': len(self.pids_seen),
				'max_concurrent_procs': self.max_procs,
				'samples': self.samples,
			}


# ---------------------------------------------------------------- cgroup v1


def cg_read(cg: str, f: str) -> int:
	with open(f'{cg}/{f}') as fh:
		return int(fh.read().split()[0])


def cg_write(cg: str, f: str, v) -> None:
	with open(f'{cg}/{f}', 'w') as fh:
		fh.write(str(v))


def cg_make(name: str, limit: int | None = None, memsw: int | None = None) -> str:
	cg = f'{CG_ROOT}/{name}'
	os.makedirs(cg, exist_ok=True)
	if limit is not None:
		# memsw must be raised first / lowered last
		with contextlib.suppress(OSError):
			cg_write(cg, 'memory.memsw.limit_in_bytes', -1)
		cg_write(cg, 'memory.limit_in_bytes', limit)
		cg_write(cg, 'memory.memsw.limit_in_bytes', memsw if memsw is not None else limit)
	return cg


# ---------------------------------------------------------------- manager


class Manager:
	def __init__(self, release: Path, work: Path, total: int | None, cg: str | None, two_workers=True, mgr_adj: int | None = None, per_gib: int | None = None):
		self.release, self.work, self.total, self.cg = release, work, total, cg
		work.mkdir(parents=True, exist_ok=True)
		src = (release / 'config/genvm-manager.yaml').read_text()
		if per_gib is not None:
			src = src.replace('  per_gib: 1 ', f'  per_gib: {per_gib} ')
			assert f'  per_gib: {per_gib} ' in src
		if total is not None:
			src = src.replace('  total: null', f'  total: {total}')
			assert f'  total: {total}' in src
		if not two_workers:
			src = src.replace('allow_two_workers: true', 'allow_two_workers: false')
		self.cfg = work / 'genvm-manager.yaml'
		self.cfg.write_text(src)
		self.log = open(work / 'manager.log', 'ab')

		def pre():
			os.setsid()
			if cg:
				cg_write(cg, 'cgroup.procs', os.getpid())
			if mgr_adj is not None:
				with open('/proc/self/oom_score_adj', 'w') as f:
					f.write(str(mgr_adj))

		self.proc = subprocess.Popen(
			[str(release / 'bin/genvm-modules'), 'manager', '--port', str(PORT), '--config', str(self.cfg)],
			stdout=self.log, stderr=subprocess.STDOUT, preexec_fn=pre,
			env={k: v for k, v in os.environ.items() if k.lower() not in ('http_proxy', 'https_proxy', 'all_proxy')},
		)
		for _ in range(100):
			with contextlib.suppress(Exception):
				self.status()
				break
			time.sleep(0.1)
		else:
			raise RuntimeError('manager did not start')

	def status(self) -> dict:
		with urllib.request.urlopen(URI + '/status', timeout=5) as r:
			return json.loads(r.read())

	def post(self, path: str, body: dict) -> str:
		req = urllib.request.Request(URI + path, data=json.dumps(body).encode(), headers={'content-type': 'application/json'}, method='POST')
		with urllib.request.urlopen(req, timeout=30) as r:
			return r.read().decode()

	def start_modules(self, stack_dir: Path):
		import yaml  # harness-only dependency

		web = yaml.safe_load((HERE / 'config/genvm-module-web.yaml').read_text())
		llm = yaml.safe_load((stack_dir / 'genvm-module-llm.yaml').read_text())
		self.post('/module/start', {'module_type': 'Web', 'config': web})
		self.post('/module/start', {'module_type': 'Llm', 'config': llm})
		for _ in range(50):
			s = self.status()
			if s['llm_module'] != 'stopped' and s['web_module'] != 'stopped':
				return s
			time.sleep(0.2)
		raise RuntimeError(f'modules did not start: {self.status()}')

	def stop(self):
		with contextlib.suppress(Exception):
			os.killpg(self.proc.pid, signal.SIGTERM)
		with contextlib.suppress(Exception):
			self.proc.wait(10)
		with contextlib.suppress(Exception):
			os.killpg(self.proc.pid, signal.SIGKILL)
		self.log.close()


# ---------------------------------------------------------------- one run


class Ctx(bh.Context):
	class _L:
		def __getattr__(self, n):
			return lambda *a, **k: None

	def __init__(self):
		self.logger = Ctx._L()
		self.stats = {}

	def on_genvm_success(self): ...
	def on_genvm_failure(self): ...

	def add_stat(self, k, v):
		self.stats[k] = v

	def get_manager_connect_timeout(self):
		return 30


EVENTS: dict[int, list] = {}
TERMINALS: dict[int, dict] = {}
_orig_queue = bh.ManagerClient._queue_event


def _queue_event(self, state, event):
	t = time.time()
	for k in event:
		EVENTS.setdefault(state.genvm_id, []).append((k, t))
	if 'finished' in event or 'failed_to_start' in event:
		TERMINALS[state.genvm_id] = event
	return _orig_queue(self, state, event)


bh.ManagerClient._queue_event = _queue_event
_orig_run = bh.ManagerClient.run
RUN_IDS: dict[str, int] = {}


async def _run(self, payload):
	st = await _orig_run(self, payload)
	RUN_IDS[payload['host_genvm_id']] = st.genvm_id
	return st


bh.ManagerClient.run = _run

SOCK_N = [0]


async def one_run(mc, *, address: int, code: bytes | None, calldata: bytes, pre: Path, post: Path,
                  mode: str, lpd: bytes | None, modules: bool, timeout=600):
	ctx = Ctx()
	msg = {'contract_address': addr(address), 'sender_address': addr(2), 'origin_address': addr(2),
	       'signer_address': addr(2), 'chain_id': 0, 'value': 0}
	SOCK_N[0] += 1
	sock = f'/tmp/w78/run/h{os.getpid()}-{SOCK_N[0]}.sock'
	host = MockHost(path=sock, storage_path_pre=pre, storage_path_post=post, balances={addr(address): 0},
	                running_address=addr(address), ctx=ctx)
	alloc = [fees.DEFAULT_EXTERNAL_MESSAGE_ALLOC, fees.DEFAULT_INTERNAL_FIN_MESSAGE_ALLOC, fees.DEFAULT_INTERNAL_DEC_MESSAGE_ALLOC]
	hid = f'w78-{time.time_ns()}-{SOCK_N[0]}'
	extra = {'host_genvm_id': hid}
	if not modules:
		extra['no_modules'] = True
	rec = {'t_submit': time.time()}
	err = None
	r = None
	with host as h:
		try:
			r = await bh.run_genvm(
				h, manager_uri=URI, manager_client=mc, message=msg, timeout=timeout, is_sync=(mode == 's'),
				host_data=json.dumps({'node_address': '0x' + '00' * 20, 'tx_id': '0x' + '00' * 32}), ctx=ctx,
				host='unix://' + h.path, code=code, calldata=calldata, bucket_totals=bh.default_bucket_totals(4),
				leader_public_data=lpd, message_fee_allocation=alloc, request_extra=extra, network='dev', debug_mode=os.environ.get('W78_DEBUG', 'disabled'))
			await h.stop_connections()
			for k, v in r.result_storage_deltas:
				h.storage.write(h.running_address, k[:32], int.from_bytes(k[32:], 'big') * 32, v)
		except Exception as e:  # recorded, never counted as a result
			err = f'{type(e).__name__}: {e}'[:300]
	rec['t_end'] = time.time()
	gid = RUN_IDS.get(hid)
	ev = dict(EVENTS.get(gid, [])) if gid is not None else {}
	rec['genvm_id'] = gid
	rec['t_queued'] = ev.get('queued')
	rec['t_started'] = ev.get('started')
	term = TERMINALS.get(gid, {}) if gid is not None else {}
	fin = term.get('finished') or {}
	rec['cause'] = fin.get('cause') if fin else ('failed_to_start' if 'failed_to_start' in term else None)
	rec['exit_code'] = fin.get('exit_code') if fin else None
	rec['error'] = err
	if r is not None:
		rec['result_kind'] = r.result_kind.name
		rd = r.result_data
		rec['result_data'] = rd if isinstance(rd, (int, str)) and len(str(rd)) < 200 else repr(rd)[:200]
		rec['stderr_tail'] = (r.stderr or '')[-600:]
		rec['stdout_tail'] = (r.stdout or '')[-300:]
		if r.result_kind.name != 'RETURN':
			rec['log_tail'] = [str(x)[:400] for x in (r.genvm_log or [])[-6:]]
		rec['_lpd'] = r.result_leader_public_data
	return rec


def loadavg() -> float:
	with open('/proc/loadavg') as f:
		return float(f.read().split()[0])


def meminfo() -> dict[str, int]:
	d = {}
	with open('/proc/meminfo') as f:
		for line in f:
			k, _, v = line.partition(':')
			d[k] = int(v.split()[0]) * 1024
	return d


# ---------------------------------------------------------------- phases


async def prepare(mc, name: str, work: Path) -> tuple[Path, bytes | None, tuple]:
	"""Deploy setup steps; return (pre-storage for the measured step, code, step)."""
	steps, measured = contract_plan(name)
	st = work / f'{name}.empty.pickle'
	st.write_bytes(pickle.dumps(MockStorage()))
	for i, (a, path, cdata) in enumerate(steps):
		nxt = work / f'{name}.setup{i}.pickle'
		rec = await one_run(mc, address=a, code=path.read_bytes(), calldata=cdata, pre=st, post=nxt, mode='l', lpd=None, modules=False)
		if rec.get('result_kind') != 'RETURN':
			raise RuntimeError(f'setup of {name} failed: {rec}')
		st = nxt
	return st, measured


CLASSES = {
	# class: (mode, modules)
	'det': ('l', False),
	'leader': ('l', True),
	'nondet': ('v', True),
	'sync': ('s', False),
}


async def phase_rss(a):
	out = open(a.out, 'a')
	work = Path(a.work) / 'rss'
	work.mkdir(parents=True, exist_ok=True)
	cg = cg_make('rss')
	mgr = Manager(Path(a.release), work, total=None, cg=cg)
	try:
		mgr.start_modules(Path(a.stack))
		mpid = mgr.proc.pid
		samp = Sampler(mpid, cg=None)
		samp.start()
		names = a.contracts.split(',')
		classes = a.classes.split(',')
		async with bh.ManagerClient(URI) as mc:
			plans = {}
			for n in names:
				pre, (addr_, path, cdata) = await prepare(mc, n, work)
				plans[n] = (pre, addr_, path.read_bytes() if path else None, cdata)
			lpds = {}
			for rep in range(1, a.reps + 1):
				for n in names:
					pre, addr_, code, cdata = plans[n]
					for cls in classes:
						if cls == 'det' and n in NEEDS_MODULES:
							continue
						mode, modules = CLASSES[cls]
						if mode in ('v', 's') and n not in lpds:
							r0 = await one_run(mc, address=addr_, code=code, calldata=cdata, pre=pre,
							                   post=work / 'post.pickle', mode='l', lpd=None, modules=True)
							if r0.get('result_kind') != 'RETURN':
								raise RuntimeError(f'leader run for {n} failed: {r0}')
							lpds[n] = r0['_lpd']
						# idle before every measured run
						for _ in range(200):
							if not descendants(mpid):
								break
							await asyncio.sleep(0.05)
						cg_write(cg, 'memory.max_usage_in_bytes', 0)
						cg_before = cg_read(cg, 'memory.usage_in_bytes')
						mgr_rss_before = _status(mpid).get('VmRSS', 0)
						la = loadavg()
						samp.reset()
						rec = await one_run(mc, address=addr_, code=code, calldata=cdata, pre=pre,
						                    post=work / 'post.pickle', mode=mode,
						                    lpd=lpds.get(n) if mode in ('v', 's') else None, modules=modules)
						await asyncio.sleep(0.05)
						rec.pop('_lpd', None)
						rec.update(samp.snapshot())
						rec.update({
							'phase': 'rss', 'release': a.label, 'contract': n, 'class': cls, 'rep': rep,
							'cg_peak': cg_read(cg, 'memory.max_usage_in_bytes'), 'cg_before': cg_before,
							'mgr_rss_before': mgr_rss_before, 'mgr_rss_after': _status(mpid).get('VmRSS', 0),
							'loadavg1': la,
						})
						out.write(json.dumps(rec) + '\n')
						out.flush()
						print(rep, n, cls, rec.get('result_kind'), rec.get('error'), round(rec['peak_tree_rss'] / 2**20), 'MiB',
						      round(rec['t_end'] - rec['t_submit'], 2), 's', flush=True)
		samp.stop_ev.set()
	finally:
		mgr.stop()


async def phase_conc(a):
	"""Concurrency curve in a memory-limited cgroup."""
	out = open(a.out, 'a')
	work = Path(a.work) / f'conc-{a.arm}'
	work.mkdir(parents=True, exist_ok=True)
	limit = int(a.limit)
	memsw = limit + int(a.swap) if a.arm == 'swap' else limit
	cg = cg_make(f'conc-{a.arm}', limit, memsw)
	cg_write(cg, 'memory.swappiness', 60)
	steps = [int(x) for x in a.steps.split(',')]
	mgr = Manager(Path(a.release), work, total=8 * max(steps), cg=cg, mgr_adj=None)
	try:
		mgr.start_modules(Path(a.stack))
		mpid = mgr.proc.pid
		samp = Sampler(mpid, cg=cg, exec_adj=500)
		samp.start()
		n = a.contract
		async with bh.ManagerClient(URI) as mc:
			pre, (addr_, path, cdata) = await prepare(mc, n, work)
			code = path.read_bytes() if path else None
			r0 = await one_run(mc, address=addr_, code=code, calldata=cdata, pre=pre, post=work / 'p.pickle', mode='l', lpd=None, modules=True)
			lpd = r0['_lpd']
			for N in steps:
				for rnd in range(1, a.reps + 1):
					for _ in range(400):
						if not descendants(mpid):
							break
						await asyncio.sleep(0.05)
					cg_write(cg, 'memory.max_usage_in_bytes', 0)
					with contextlib.suppress(OSError):
						cg_write(cg, 'memory.memsw.max_usage_in_bytes', 0)
					fail0 = cg_read(cg, 'memory.failcnt')
					samp.reset()
					la = loadavg()
					t0 = time.time()
					recs = await asyncio.gather(*[
						one_run(mc, address=addr_, code=code, calldata=cdata, pre=pre, post=work / f'p{i}.pickle',
						        mode='v', lpd=lpd, modules=True, timeout=a.run_timeout)
						for i in range(N)])
					t1 = time.time()
					snap = samp.snapshot()
					stat = {}
					with open(f'{cg}/memory.stat') as f:
						for line in f:
							k, v = line.split()
							stat[k] = int(v)
					for i, rec in enumerate(recs):
						rec.pop('_lpd', None)
						rec.update({
							'phase': 'conc', 'release': a.label, 'arm': a.arm, 'contract': n, 'N': N, 'round': rnd, 'slot': i,
							'limit': limit, 'memsw_limit': memsw, 'round_start': t0, 'round_end': t1,
							'round_peak_tree_rss': snap['peak_tree_rss'], 'round_peak_cg_swap': snap['peak_cg_swap'],
							'round_peak_tree_swap': snap['peak_tree_swap'],
							'cg_peak': cg_read(cg, 'memory.max_usage_in_bytes'),
							'cg_memsw_peak': cg_read(cg, 'memory.memsw.max_usage_in_bytes'),
							'cg_failcnt_delta': cg_read(cg, 'memory.failcnt') - fail0,
							'cg_oom_kills': stat.get('oom_kill', None),
							'mgr_alive': mgr.proc.poll() is None, 'loadavg1': la,
						})
						out.write(json.dumps(rec) + '\n')
					out.flush()
					kinds = [r.get('result_kind') or r.get('cause') or r.get('error', '')[:30] for r in recs]
					print(a.arm, N, rnd, round(t1 - t0, 1), 's', round(snap['peak_tree_rss'] / 2**20), 'MiB rss',
					      round(snap['peak_cg_swap'] / 2**20), 'MiB swap', kinds, flush=True)
					if mgr.proc.poll() is not None:
						raise RuntimeError('manager died')
		samp.stop_ev.set()
	finally:
		mgr.stop()


async def phase_admit(a):
	"""Permit exhaustion: with `total` permits, submit K concurrent runs and
	record which start at once and which wait."""
	out = open(a.out, 'a')
	work = Path(a.work) / f'admit-{a.formula}'
	work.mkdir(parents=True, exist_ok=True)
	cg = cg_make('admit', int(a.limit), int(a.limit) + int(a.swap))
	mgr = Manager(Path(a.release), work, total=int(a.total), cg=cg, mgr_adj=None)
	try:
		mgr.start_modules(Path(a.stack))
		st = mgr.status()
		samp = Sampler(mgr.proc.pid, exec_adj=500)
		samp.start()
		n = a.contract
		async with bh.ManagerClient(URI) as mc:
			pre, (addr_, path, cdata) = await prepare(mc, n, work)
			code = path.read_bytes() if path else None
			r0 = await one_run(mc, address=addr_, code=code, calldata=cdata, pre=pre, post=work / 'p.pickle', mode='l', lpd=None, modules=True)
			lpd = r0['_lpd']
			K = int(a.k)
			for rnd in range(1, a.reps + 1):
				while descendants(mgr.proc.pid):
					await asyncio.sleep(0.05)
				t0 = time.time()
				recs = await asyncio.gather(*[
					one_run(mc, address=addr_, code=code, calldata=cdata, pre=pre, post=work / f'p{i}.pickle',
					        mode='v', lpd=lpd, modules=True) for i in range(K)])
				for i, rec in enumerate(recs):
					rec.pop('_lpd', None)
					rec.update({'phase': 'admit', 'release': a.label, 'formula': a.formula, 'total': int(a.total),
					            'status_max': st['permits']['max'], 'per_nondet': st['permits']['per_nondet_run'],
					            'K': K, 'round': rnd, 'slot': i, 'round_start': t0, 'contract': n})
					out.write(json.dumps(rec) + '\n')
				out.flush()
				print(a.formula, rnd, [round((r['t_started'] or 0) - t0, 2) for r in recs], flush=True)
		samp.stop_ev.set()
	finally:
		mgr.stop()


async def phase_autoperm(a):
	"""Start the manager with `total: null` and compare its logged permit count
	with /proc/meminfo read just before and after the start."""
	out = open(a.out, 'a')
	work = Path(a.work) / 'autoperm'
	if work.exists():
		shutil.rmtree(work)
	work.mkdir(parents=True)
	for rnd in range(1, a.reps + 1):
		m0 = meminfo()
		mgr = Manager(Path(a.release), work, total=None, cg=None, per_gib=a.per_gib)
		m1 = meminfo()
		st = mgr.status()
		mgr.stop()
		est = None
		mem_status = None
		for line in (work / 'manager.log').read_text().splitlines():
			with contextlib.suppress(Exception):
				j = json.loads(line)
				if j.get('message') == 'estimated concurrent GenVM permits':
					est = j
				if j.get('message') == 'memory status':
					mem_status = j
		keep = ('MemTotal', 'MemFree', 'MemAvailable', 'SwapTotal', 'SwapFree')
		rec = {'phase': 'autoperm', 'release': a.label, 'round': rnd, 'per_gib': a.per_gib or 1,
		       'meminfo_before': {k: m0[k] for k in keep}, 'meminfo_after': {k: m1[k] for k in keep},
		       'status_permits': st['permits'],
		       'log_estimated': {k: est.get(k) for k in ('permits', 'permits_sync', 'permits_nondet', 'per_gib')} if est else None,
		       'log_memory_status': {k: mem_status.get(k) for k in ('free_memory', 'free_swap')} if mem_status else None}
		out.write(json.dumps(rec) + '\n')
		out.flush()
		(work / 'manager.log').unlink()
		print(rec, flush=True)


def main():
	global CG_ROOT
	p = argparse.ArgumentParser()
	p.add_argument('phase', choices=['rss', 'conc', 'admit', 'autoperm'])
	p.add_argument('--release', required=True)
	p.add_argument('--label', required=True)
	p.add_argument('--stack', default='/tmp/w78/run/stack')
	p.add_argument('--work', default='/tmp/w78/run')
	p.add_argument('--out', required=True)
	p.add_argument('--reps', type=int, default=10)
	p.add_argument('--contracts', default=','.join(CONTRACTS + [CONTROL]))
	p.add_argument('--classes', default='det,nondet,sync')
	p.add_argument('--contract', default='noop')
	p.add_argument('--arm', default='noswap')
	p.add_argument('--limit', default=str(2 * GIB))
	p.add_argument('--swap', default=str(GIB))
	p.add_argument('--steps', default='1,2,3,4,5,6')
	p.add_argument('--run-timeout', type=int, default=600)
	p.add_argument('--total', default='8')
	p.add_argument('--k', default='2')
	p.add_argument('--formula', default='nc3')
	p.add_argument('--per-gib', type=int, default=None)
	a = p.parse_args()
	with open('/proc/self/cgroup') as f:
		mem = [ln.split(':')[2].strip() for ln in f if ':memory:' in ln][0]
	CG_ROOT = f'/sys/fs/cgroup/memory{mem}/w78'
	os.makedirs(CG_ROOT, exist_ok=True)
	asyncio.run({'rss': phase_rss, 'conc': phase_conc, 'admit': phase_admit, 'autoperm': phase_autoperm}[a.phase](a))


if __name__ == '__main__':
	main()
