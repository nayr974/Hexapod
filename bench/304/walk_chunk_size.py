import ast, sys, json
path = sys.argv[1]
src = open(path).read()
tree = ast.parse(src)
NAME = "chunk_size"

# 1. every function whose signature declares chunk_size
print("== functions declaring %s in their signature ==" % NAME)
funcs = {}
for n in ast.walk(tree):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        funcs[n.name] = n
        a = n.args
        allargs = list(a.posonlyargs)+list(a.args)+list(a.kwonlyargs)
        names = [x.arg for x in allargs]
        if NAME in names:
            i = names.index(NAME)
            print(f"  {n.name}  line {n.lineno}  arg#{i}  (vararg={a.vararg and a.vararg.arg}, kwarg={a.kwarg and a.kwarg.arg})")

# 2. every WRITE of chunk_size (Assign/AugAssign/For target/with/walrus/comprehension)
print("== writers (rebinding) of %s anywhere in file ==" % NAME)
def enclosing(node):
    for f, fn in funcs.items():
        if fn.lineno <= node.lineno <= (fn.end_lineno or fn.lineno):
            yield f
for n in ast.walk(tree):
    tgts = []
    if isinstance(n, ast.Assign): tgts = n.targets
    elif isinstance(n, (ast.AugAssign, ast.AnnAssign)): tgts = [n.target]
    elif isinstance(n, (ast.For, ast.AsyncFor)): tgts = [n.target]
    elif isinstance(n, ast.NamedExpr): tgts = [n.target]
    elif isinstance(n, ast.comprehension): tgts = [n.target]
    elif isinstance(n, ast.withitem) and n.optional_vars: tgts = [n.optional_vars]
    for t in tgts:
        for sub in ast.walk(t):
            if isinstance(sub, ast.Name) and sub.id == NAME and isinstance(sub.ctx, ast.Store):
                fns = sorted(enclosing(n), key=lambda f: -funcs[f].lineno)
                print(f"  line {n.lineno}: {type(n).__name__} in {fns[:1]}  :: {ast.unparse(n)[:120]}")

# 3. every READ of chunk_size with enclosing function
print("== readers of %s ==" % NAME)
for n in ast.walk(tree):
    if isinstance(n, ast.Name) and n.id == NAME and isinstance(n.ctx, ast.Load):
        fns = sorted(enclosing(n), key=lambda f: -funcs[f].lineno)
        print(f"  line {n.lineno}: in {fns[:1]}")
# 4. keyword passes of chunk_size= at call sites
print("== call sites passing %s= ==" % NAME)
for n in ast.walk(tree):
    if isinstance(n, ast.Call):
        for kw in n.keywords:
            if kw.arg == NAME:
                print(f"  line {n.lineno}: {ast.unparse(n.func)}(... {NAME}={ast.unparse(kw.value)})")
