import ast, sys
path, fname = sys.argv[1], sys.argv[2]
tree = ast.parse(open(path).read())
target = None
for n in ast.walk(tree):
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fname:
        target = n
if target is None: sys.exit("no such function: "+fname)
print(f"-- {fname} lines {target.lineno}-{target.end_lineno} in {path}")
# every Yield / YieldFrom and whether its value is CONSUMED (a .send() channel)
consumed = 0; bare = 0
for n in ast.walk(target):
    if isinstance(n, ast.Expr) and isinstance(n.value,(ast.Yield, ast.YieldFrom)):
        bare += 1; print(f"   line {n.lineno}: BARE yield statement (value discarded -> send() cannot deliver)")
for n in ast.walk(target):
    if isinstance(n,(ast.Yield,ast.YieldFrom)):
        pass
# find yields whose parent is not an Expr: walk with parent links
par = {}
for n in ast.walk(target):
    for c in ast.iter_child_nodes(n): par[c]=n
for n in ast.walk(target):
    if isinstance(n,(ast.Yield,ast.YieldFrom)):
        p = par.get(n)
        if not isinstance(p, ast.Expr):
            consumed += 1
            print(f"   line {n.lineno}: yield value CONSUMED by {type(p).__name__}: {ast.unparse(p)[:100]}")
print(f"   totals: bare={bare} consumed={consumed}")
# parameters: any callable/schedule-shaped name or annotation
a = target.args
allargs = list(a.posonlyargs)+list(a.args)+list(a.kwonlyargs)
print("   params with Callable/List/Dict/Sequence annotation or callback-ish name:")
hits=0
for x in allargs:
    ann = ast.unparse(x.annotation) if x.annotation else ""
    if any(k in ann for k in ("Callable","List","Dict","Sequence","Iterable","Tuple")) or any(k in x.arg.lower() for k in ("callback","sched","hook","fn","func","ramp","sizes")):
        print(f"     {x.arg}: {ann}"); hits+=1
if not hits: print("     (none)")
print(f"   vararg={a.vararg and a.vararg.arg}  kwarg={a.kwarg and a.kwarg.arg}")
