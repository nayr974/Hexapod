"""Every `except Exception` in perception/, classified by what its body DOES.

Not a grep: the classification is the handler's own AST. `reraise` means the
body raises (so nothing is swallowed); `swallow` means it does not.
"""
import ast, pathlib, sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "perception/src/perception")
rows = []
for p in sorted(ROOT.rglob("*.py")):
    tree = ast.parse(p.read_text("utf-8"))
    parents = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parents[ch] = node
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        t = node.type
        name = ast.unparse(t) if t is not None else "bare"
        if "Exception" not in name:
            continue
        # enclosing def
        fn, cur = "?", node
        while cur in parents:
            cur = parents[cur]
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn = cur.name
                break
        body_src = "\n".join(ast.unparse(s) for s in node.body)
        reraise = any(isinstance(s, ast.Raise) for s in ast.walk(node))
        levels = [ast.unparse(s.value.func).rsplit(".", 1)[-1]
                  for s in node.body
                  if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
                  and isinstance(s.value.func, ast.Attribute)
                  and s.value.func.attr in {"debug", "info", "warning", "error", "exception"}]
        rows.append((str(p).replace("perception/src/perception/", ""), node.lineno,
                     fn, "reraise" if reraise else "SWALLOW",
                     ",".join(levels) or "-silent-",
                     body_src.replace("\n", " ; ")[:70]))
sw = [r for r in rows if r[3] == "SWALLOW"]
print(f"total except-Exception handlers: {len(rows)}")
print(f"  re-raise (nothing swallowed): {len(rows)-len(sw)}")
print(f"  SWALLOW:                      {len(sw)}")
from collections import Counter
print("  swallow handlers by log level:", dict(Counter(r[4] for r in sw)))
print()
for r in sw:
    print(f"{r[0]:>26}:{r[1]:<5} {r[2]:<34} {r[4]:<12} {r[5]}")
