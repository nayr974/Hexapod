"""AST walk for every reference to a name, over the whole repo's tracked .py.

Not a grep: records Call sites, bare Name/Attribute references (a callable
passed as a value), and import bindings, with the enclosing function.
"""
import ast, subprocess, sys

TARGETS = set(sys.argv[1:]) or {"spoken_text"}
root = "/home/ryan/build/wt-269"
files = subprocess.run(["git", "-C", root, "ls-files", "*.py"],
                       capture_output=True, text=True, check=True).stdout.split()

class V(ast.NodeVisitor):
    def __init__(self, path):
        self.path, self.stack, self.hits = path, [], []
    def _scope(self):
        return ".".join(self.stack) or "<module>"
    def visit_FunctionDef(self, n):
        self.stack.append(n.name); self.generic_visit(n); self.stack.pop()
    visit_AsyncFunctionDef = visit_FunctionDef
    def visit_ClassDef(self, n):
        self.stack.append(n.name); self.generic_visit(n); self.stack.pop()
    def visit_ImportFrom(self, n):
        for a in n.names:
            if a.name in TARGETS:
                self.hits.append(("import-from", n.lineno, self._scope(),
                                  f"from {n.module} import {a.name}"
                                  + (f" as {a.asname}" if a.asname else "")))
        self.generic_visit(n)
    def visit_Name(self, n):
        if n.id in TARGETS and isinstance(n.ctx, ast.Load):
            self.hits.append(("name", n.lineno, self._scope(), n.id))
        self.generic_visit(n)
    def visit_Attribute(self, n):
        if n.attr in TARGETS:
            self.hits.append(("attribute", n.lineno, self._scope(),
                              ast.unparse(n)))
        self.generic_visit(n)
    def visit_Call(self, n):
        f = n.func
        nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
        if nm in TARGETS:
            self.hits.append(("CALL", n.lineno, self._scope(), ast.unparse(n)[:110]))
        self.generic_visit(n)
    def visit_FunctionDef_def(self, n):  # unused
        pass

total = 0
for rel in files:
    p = f"{root}/{rel}"
    try:
        tree = ast.parse(open(p, encoding="utf-8").read(), filename=p)
    except SyntaxError as e:
        print(f"UNPARSED {rel}: {e}"); continue
    # a definition of the target
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in TARGETS:
            print(f"DEF      {rel}:{n.lineno}  def {n.name}")
            total += 1
    v = V(p); v.visit(tree)
    seen = set()
    for kind, line, scope, txt in v.hits:
        k = (kind, line)
        if k in seen: continue
        seen.add(k)
        print(f"{kind:9} {rel}:{line}  in {scope}  ::  {txt}")
        total += 1
print(f"\nFILES PARSED: {len(files)}   REFERENCES: {total}   TARGETS: {sorted(TARGETS)}")
