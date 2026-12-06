import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))
import metrics_contract as mc  # noqa: E402

MDX = """**CPU Metrics**

**genlayer_node_cpu_usage_percent**

Current CPU usage.

**Type:** Gauge

**Labels:**
- `component`: One of `node`, `webdriver`

**genlayer_node_consensus_submit_total**

Terminal outcome.

**Type:** Counter

**Labels:**
- `method`: Contract method name
- `outcome`: One of `success`, `reverted`, `failed`

The next lines are prose, not labels:

- `sync-batches`: 1,000 waiting batches.

**genlayer_node_rpc_seconds**

**Type:** Histogram

**Labels:**
- `method`: method

**Pruning metrics**

All are gauges labelled with `node`; the `_total` ones count since start.

| Metric | Description |
|---|---|
| `genlayer_node_state_pruned_versions_total` | versions |

- `genlayer_node_operator_condition_state{condition,state}`: one-hot gauge.

- `go_memstats_*` - Go memory statistics
"""


class Catalogue(unittest.TestCase):
	def setUp(self):
		self.cat = mc.parse_catalogue(MDX)
		self.m = self.cat['metrics']

	def test_shapes_and_types(self):
		self.assertEqual(self.m['genlayer_node_cpu_usage_percent']['type'], 'gauge')
		self.assertEqual(self.m['genlayer_node_consensus_submit_total']['type'], 'counter')
		self.assertEqual(self.m['genlayer_node_state_pruned_versions_total'], {'type': 'gauge', 'labels': {'node': []}, 'shape': 'table'})
		self.assertEqual(self.m['genlayer_node_operator_condition_state']['labels'], {'condition': [], 'state': []})
		self.assertEqual(mc.independent_name_count(MDX), len(self.m))

	def test_labels_and_values(self):
		self.assertEqual(self.m['genlayer_node_consensus_submit_total']['labels'],
		                 {'method': [], 'outcome': ['failed', 'reverted', 'success']})
		self.assertNotIn('sync-batches', self.m['genlayer_node_consensus_submit_total']['labels'])

	def test_lookup_histogram_and_standard(self):
		self.assertEqual(mc.lookup(self.cat, 'genlayer_node_rpc_seconds_bucket')[1], 'histogram')
		self.assertEqual(mc.lookup(self.cat, 'genlayer_node_cpu_usage_percent_bucket')[1], None)
		self.assertEqual(mc.lookup(self.cat, 'go_memstats_alloc_bytes')[1], 'standard')


class PromQL(unittest.TestCase):
	def uses(self, e):
		return [(u['name'], u['fn']) for u in mc.analyze(e)]

	def test_aggregation_forms(self):
		self.assertEqual(self.uses('sum by (method) (rate(x_total{a="1"}[5m]))'), [('x_total', 'rate')])
		self.assertEqual(self.uses('sum(rate(x_total[5m])) by (method)'), [('x_total', 'rate')])
		self.assertEqual(self.uses('max by (node) (g)'), [('g', 'max')])

	def test_binary_and_grafana_vars(self):
		u = mc.analyze('increase(a[$__rate_interval]) / on(instance) group_left(version) b{node=~"(?i)$node"} offset 5m')
		self.assertEqual([(x['name'], x['fn']) for x in u], [('a', 'increase'), ('b', None)])
		self.assertEqual(u[1]['matchers'], [('node', '=~', '(?i)$node')])

	def test_name_matcher_and_subquery(self):
		self.assertEqual(self.uses('{__name__="genlayer_node_synced"}'), [('genlayer_node_synced', None)])
		self.assertEqual(self.uses('max_over_time(rate(c_total[1m])[1h:5m])'), [('c_total', 'rate')])

	def test_keywords_not_metrics(self):
		self.assertEqual(self.uses('a and on() vector(0) or b unless bool c'), [('a', None), ('b', None), ('c', None)])

	def test_lint_rules(self):
		cat = mc.parse_catalogue(MDX)
		self.assertEqual([r for r, *_ in mc.lint_expr('rate(genlayer_node_cpu_usage_percent[5m])', cat)], ['L2'])
		self.assertEqual([r for r, *_ in mc.lint_expr('genlayer_node_consensus_submit_total > 1', cat)], ['L3'])
		self.assertEqual([r for r, *_ in mc.lint_expr('genlayer_node_cpu_usage_percent{host="a"}', cat)], ['L4'])
		self.assertEqual(mc.lint_expr('genlayer_node_cpu_usage_percent{host="a"}', cat, ['host']), [])
		self.assertEqual([r for r, *_ in mc.lint_expr('rate(genlayer_node_consensus_submit_total{outcome="x"}[1m])', cat)], ['L5'])
		self.assertEqual(mc.lint_expr('rate(genlayer_node_consensus_submit_total{outcome="$o"}[1m])', cat), [])
		self.assertEqual([r for r, *_ in mc.lint_expr('genlayer_node_nope', cat)], ['L1'])


class Extraction(unittest.TestCase):
	def test_rules_yaml(self):
		y = ('groups:\n- name: g\n  rules:\n  - alert: A\n    expr: up == 0\n'
		     '  - alert: B\n    expr: |\n      sum(rate(x_total[5m]))\n        > 3\n    for: 5m\n'
		     '  - record: r\n    expr: "max(y)"\n')
		self.assertEqual(mc.rules_exprs(y), [('A', 'up == 0'), ('B', 'sum(rate(x_total[5m])) > 3'), ('r', 'max(y)')])

	def test_grafana_and_classify(self):
		d = {'panels': [{'title': 'P', 'datasource': {'type': 'prometheus'}, 'targets': [{'expr': 'up'}]},
		                {'title': 'L', 'datasource': {'type': 'loki'}, 'targets': [{'expr': 'sum(count_over_time({job="x"}[5m]))'}]}],
		     'templating': {'list': [{'type': 'custom', 'query': 'a,b'}]}}
		got = [(t, e, mc.classify(e, ds)) for t, e, ds in mc.grafana_exprs(d)]
		self.assertEqual(got, [('P', 'up', 'promql'), ('L', 'sum(count_over_time({job="x"}[5m]))', 'logql')])
		self.assertEqual(mc.classify('{app="n"} |= "error"', ''), 'logql')

	def test_keep_rule(self):
		self.assertEqual(mc.keep_rule_drops('genlayer_node_.*', ['genlayer_node_a', 'genlayer_rollup_b', 'go_x']),
		                 ['genlayer_rollup_b', 'go_x'])


class Scrape(unittest.TestCase):
	def test_three_planted_drifts(self):
		cat = mc.parse_catalogue(MDX)
		text = ('# TYPE genlayer_node_cpu_usage_percent counter\n'
		        'genlayer_node_cpu_usage_percent{component="node"} 1\n'
		        '# TYPE genlayer_node_consensus_submit_total counter\n'
		        'genlayer_node_consensus_submit_total{method="m",outcome="success",shard="1"} 3\n'
		        '# TYPE genlayer_node_consensus_submits_total counter\n'
		        'genlayer_node_consensus_submits_total 3\n'
		        '# TYPE genlayer_node_rpc_seconds histogram\n'
		        'genlayer_node_rpc_seconds_bucket{method="m",le="1"} 1\n'
		        'genlayer_node_rpc_seconds_count{method="m"} 1\n')
		rows = {(s, n) for s, n, d in mc.compare_scrape(mc.parse_scrape(text), cat)}
		self.assertIn(('type', 'genlayer_node_cpu_usage_percent'), rows)
		self.assertIn(('labels', 'genlayer_node_consensus_submit_total'), rows)
		self.assertIn(('new', 'genlayer_node_consensus_submits_total'), rows)
		self.assertIn(('present', 'genlayer_node_rpc_seconds'), rows)
		self.assertIn(('absent', 'genlayer_node_state_pruned_versions_total'), rows)

	def test_cli_exit_codes(self):
		import io
		import json
		import tempfile
		with tempfile.TemporaryDirectory() as d:
			p = os.path.join(d, 'c.json')
			with open(p, 'w') as f:
				json.dump(mc.parse_catalogue(MDX), f)
			out = io.StringIO()
			old = sys.stdout
			sys.stdout = out
			try:
				bad = mc.main(['--catalogue', p, '--expr', 'genlayer_node_nope'])
				good = mc.main(['--catalogue', p, '--expr', 'max(genlayer_node_cpu_usage_percent)'])
			finally:
				sys.stdout = old
			self.assertEqual((bad, good), (1, 0))


if __name__ == '__main__':
	unittest.main()
