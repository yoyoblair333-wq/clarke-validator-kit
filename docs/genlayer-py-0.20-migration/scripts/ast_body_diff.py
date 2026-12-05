"""List every function / method whose *code* changed between two source trees, ignoring
type annotations, imports, docstrings and formatting.

    python3 -I scripts/ast_body_diff.py <old genlayer_py dir> <new genlayer_py dir> data/ast_body_diff.json

Most of the 0.19.2 -> 0.20.0rc1 text diff is typing modernisation (Optional[X] -> X | None, List -> list).
Stripping annotations leaves the functions whose behaviour can actually differ; each one is then
read by hand and either explained in the guide or marked "no user-visible effect" in data/triage.json.
"""
import ast
import json
import os
import sys


class Strip(ast.NodeTransformer):
    def visit_arg(self, node):
        node.annotation = None
        return node

    def visit_FunctionDef(self, node):
        node.returns = None
        node.type_params = []
        if node.body and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None),
                                                                              ast.Constant):
            node.body = node.body[1:] or [ast.Pass()]
        self.generic_visit(node)
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        if node.value is None:
            return None
        return ast.copy_location(ast.Assign(targets=[node.target], value=node.value, lineno=node.lineno), node)

    def visit_Import(self, node):
        return None

    def visit_ImportFrom(self, node):
        return None

    def visit_If(self, node):  # drop `if TYPE_CHECKING:` blocks
        t = node.test
        if isinstance(t, ast.Name) and t.id == "TYPE_CHECKING":
            return None
        self.generic_visit(node)
        return node

    def visit_Call(self, node):  # cast(T, x) -> x
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "cast" and len(node.args) == 2:
            return node.args[1]
        return node


def functions(path):
    tree = Strip().visit(ast.parse(open(path, encoding="utf-8").read()))
    out = {}

    def walk(nodes, prefix):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + n.name] = ast.dump(n, annotate_fields=False, include_attributes=False)
            elif isinstance(n, ast.ClassDef):
                walk(n.body, prefix + n.name + ".")
    walk(tree.body, "")
    return out


def tree(root):
    res = {}
    for dp, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(".py"):
                p = os.path.join(dp, f)
                mod = os.path.relpath(p, root)[:-3].replace(os.sep, ".")
                for k, v in functions(p).items():
                    res[f"{mod}:{k}"] = v
    return res


if __name__ == "__main__":
    a, b = tree(sys.argv[1]), tree(sys.argv[2])
    d = {"removed": sorted(set(a) - set(b)), "added": sorted(set(b) - set(a)),
         "changed": sorted(k for k in set(a) & set(b) if a[k] != b[k]),
         "unchanged": len([k for k in set(a) & set(b) if a[k] == b[k]])}
    json.dump(d, open(sys.argv[3], "w"), indent=1)
    print({k: (len(v) if isinstance(v, list) else v) for k, v in d.items()})
