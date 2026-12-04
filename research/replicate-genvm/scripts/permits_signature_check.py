"""Show that the permits test calls base_host.run_genvm without a required keyword argument.
Run with PYTHONPATH=<genvm>/tests/runner:<genvm>/runners/genlayer-py-std/src."""
import ast, inspect, sys
from pathlib import Path
root = Path(sys.argv[1])
import origin.base_host as bh
sig = inspect.signature(bh.run_genvm)
required = sorted(n for n, p in sig.parameters.items() if p.default is inspect.Parameter.empty and p.kind == p.KEYWORD_ONLY)
tree = ast.parse((root / 'tests/runner/ya_test_runner_plugins/permits.py').read_text())
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'run_genvm':
        passed = sorted(k.arg for k in node.keywords)
        print('call at permits.py line', node.lineno)
        print('required keyword-only params:', required)
        print('passed:', passed)
        print('missing required:', sorted(set(required) - set(passed)))
