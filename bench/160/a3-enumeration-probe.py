"""A.3: enumerate MODULE-LEVEL skips by AST, never by grep.

A module-level `pytest.importorskip` or `pytest.skip(allow_module_level=True)`
stops COLLECTION, so the file's test functions are in no total. A `pytestmark`
skipif collects and skips, which moves the skipped column, not the total.
"""
import ast
import pathlib

root = pathlib.Path("tests")
hits = []
for path in sorted(root.rglob("test_*.py")):
    tree = ast.parse(path.read_text())
    for node in tree.body:                     # TOP LEVEL ONLY
        calls = []
        if isinstance(node, ast.Assign):
            calls = [node.value]
        elif isinstance(node, ast.Expr):
            calls = [node.value]
        for call in calls:
            if not isinstance(call, ast.Call):
                continue
            fn = call.func
            name = ""
            if isinstance(fn, ast.Attribute):
                name = fn.attr
            elif isinstance(fn, ast.Name):
                name = fn.id
            if name == "importorskip":
                mod = call.args[0].value if call.args and isinstance(call.args[0], ast.Constant) else "?"
                hits.append((path, node.lineno, "importorskip", mod))
            elif name == "skip" and any(
                    kw.arg == "allow_module_level" for kw in call.keywords):
                hits.append((path, node.lineno, "skip(allow_module_level)", "-"))

print(f"scanned {len(list(root.rglob('test_*.py')))} test_*.py files under tests/")
print(f"MODULE-LEVEL skips: {len(hits)}")
for path, line, kind, mod in hits:
    n = sum(1 for ln in path.read_text().splitlines()
            if ln.lstrip().startswith("def test_"))
    print(f"  {path}:{line}  {kind}({mod})  test functions: {n}")
