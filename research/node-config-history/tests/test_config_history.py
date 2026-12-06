import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))
import config_history as ch  # noqa: E402

T = """# top comment
rollup:
  url: "TODO" # the url
  # keyfile: "/run/secrets/key"
consensus:
  address: ""
  # genesis: 47930 # (Optional) the block
  # transaction_cache:
  #   enabled: true
  #   ttl: 15m          # a duration
  # enabled: set to `true` to save logs
node:
  rpc:
    port: 9151
    endpoints:
      zksync:
        enabled: false
        #   genlayer:
        #     enabled: true
list:
  - a
  - b
"""


class Parse(unittest.TestCase):
	def test_active(self):
		a = ch.active_keys(T)
		self.assertEqual(a['rollup.url'], 'TODO')
		self.assertIsNone(a['node.rpc'])
		self.assertEqual(a['node.rpc.endpoints.zksync.enabled'], False)
		self.assertEqual(a['list'], ['a', 'b'])

	def test_optional_nesting_and_guards(self):
		o = ch.optional_keys(T)
		self.assertIn('rollup.keyfile', o)
		self.assertEqual(o['consensus.genesis'], '47930')
		self.assertIn('consensus.transaction_cache.enabled', o)
		self.assertEqual(o['consensus.transaction_cache.ttl'], '15m')
		self.assertNotIn('consensus.enabled', o)  # prose, not a value
		self.assertFalse(any('genlayer' in k for k in o))  # example under a scalar: discarded

	def test_diff_and_renames(self):
		old = {'a': None, 'a.maxbackups': 100, 'a.x': 1, 'b': 'u'}
		new = {'a': None, 'a.max_backups': 100, 'a.x': 2, 'c': 'u'}
		d = ch.diff(old, new)
		self.assertEqual(d['added'], ['a.max_backups', 'c'])
		self.assertEqual(d['removed'], ['a.maxbackups', 'b'])
		self.assertEqual(d['changed'], ['a.x'])
		self.assertEqual(d['renames'], [['a.maxbackups', 'a.max_backups'], ['b', 'c']])


class Mentions(unittest.TestCase):
	def test_lenient_and_strict(self):
		self.assertTrue(ch.mentioned('a.b.sync_permits', ['raise `sync_permits` to 256']))
		self.assertFalse(ch.mentioned('logging.level', ['levelling']))
		self.assertTrue(ch.mentioned('node.rpc.port', ['GENLAYERNODE_NODE_RPC_PORT=1']))
		self.assertFalse(ch.mentioned('node.rpc.port', ['the port changed'], strict=True))
		self.assertTrue(ch.mentioned('node.rpc.port', ['set rpc.port'], strict=True))


class Releases(unittest.TestCase):
	def test_order(self):
		vs = ['v0.6.1', 'v0.6.0', 'v0.6.0-rc.2', 'v0.5.14', 'v0.5.9']
		self.assertEqual(sorted(vs, key=ch.vkey), ['v0.5.9', 'v0.5.14', 'v0.6.0-rc.2', 'v0.6.0', 'v0.6.1'])

	def test_step_changelogs(self):
		logs = {v: '' for v in ('v0.5.13', 'v0.5.14', 'v0.6.0', 'v0.6.1', 'v0.2.0-testnet001')}
		self.assertEqual(ch.step_changelogs('v0.5.13', 'v0.5.14', logs), ['v0.5.14'])
		self.assertEqual(ch.step_changelogs('v0.5.14', 'v0.6.0-rc.1', logs), ['v0.6.0'])
		self.assertEqual(ch.step_changelogs('v0.6.0-rc.2', 'v0.6.0-rc.3', logs), ['v0.6.0'])
		self.assertEqual(ch.step_changelogs('v0.6.0', 'docs-x', logs), ['v0.6.1'])


class Check(unittest.TestCase):
	def test_check_never_prints_values(self):
		mine = ('rollup:\n  genlayerchainrpcurl: "https://secret.example/abc123SECRET"\n'
		        '  genlayerchainrpcurll: "x-SECRET2"\nnode:\n  rpc:\n    endpoints:\n      groups:\n        ethereum:\n          enabled: false\n')
		with tempfile.TemporaryDirectory() as d:
			p = os.path.join(d, 'config.yaml')
			with open(p, 'w') as f:
				f.write(mine)
			out = io.StringIO()
			old = sys.stdout
			sys.stdout = out
			try:
				code = ch.main(['check', '--mine', p, '--to', 'v0.6.0'])
			finally:
				sys.stdout = old
		text = out.getvalue()
		self.assertEqual(code, 1)
		self.assertNotIn('SECRET', text)
		self.assertIn('UNKNOWN  node.rpc.endpoints.groups.ethereum.enabled', text)
		self.assertIn('did you mean rollup.genlayerchainrpcurl', text)
		self.assertIn('MISSING  consensus.chainid', text)

	def test_cli_diff(self):
		out = io.StringIO()
		old = sys.stdout
		sys.stdout = out
		try:
			ch.main(['diff', '--from', 'v0.6.0-rc.3', '--to', 'v0.6.0'])
		finally:
			sys.stdout = old
		self.assertIn('added    genvm.replay.scheduler', out.getvalue())


if __name__ == '__main__':
	unittest.main()
