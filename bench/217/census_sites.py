#!/usr/bin/env python3
"""217 step 1, the instrument that works: SITES, not a call graph.

Every `read_state` / `store.get` / `write_state` / `store.set` site under
`brain/src/brain`, with its row key resolved and its ENCLOSING function named.
No reachability is inferred: the first census attempt built a call graph keyed
on simple names and every /health entry "reached" every job through paths that
are not calls (`JobLedger.register <- VoiceSession.start`), so it answered
"all jobs" for every row -- a blind instrument whose output looked like data.
Reachability is established here by READING the enclosing functions it names.
"""
from __future__ import annotations

import ast
import pathlib
import sys
from collections import defaultdict

REPO = pathlib.Path("/home/ryan/repos/Hexapod")
ROOT = REPO / "brain/src/brain"

#: THE CONSTANT INDEX SPANS EVERY PACKAGE, not only the one being censused:
#: `mood_engine.STATE` and `route_engine.STATE` are `mind/` constants imported
#: under an alias, and a brain-only index reported them as unresolved names.
SRC = [REPO / "brain/src/brain", REPO / "mind/src/mind",
       REPO / "perception/src/perception", REPO / "body/src/body"]
trees, mod_file = {}, {}
for py in sorted(p for d in SRC for p in d.rglob("*.py")):
    try:
        trees[py] = ast.parse(py.read_text(), filename=str(py))
    except SyntaxError as exc:
        print(f"PARSE FAILED {py}: {exc}", file=sys.stderr)
        continue
    base = next(d for d in SRC if str(py).startswith(str(d)))
    parts = list(py.relative_to(base).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    mod_file[".".join([base.name] + parts)] = py

consts = {}
for py, tree in trees.items():
    table = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for t in targets:
                    if isinstance(t, ast.Name):
                        table[t.id] = node.value.value
    consts[py] = table

aliases = {}
for py, tree in trees.items():
    base = next(d for d in SRC if str(py).startswith(str(d)))
    table, pkg = {}, list(py.relative_to(base).parts[:-1])
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                for a in node.names:
                    if f"{node.module}.{a.name}" in mod_file:
                        table[a.asname or a.name] = mod_file[f"{node.module}.{a.name}"]
            elif node.level:
                rel_base = pkg[: len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                base = rel_base
                for a in node.names:
                    cand = ".".join([next(d for d in SRC
                                           if str(py).startswith(str(d))).name] + base
                                    + ([node.module] if node.module else []) + [a.name])
                    if cand in mod_file:
                        table[a.asname or a.name] = mod_file[cand]
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name in mod_file:
                    table[a.asname or a.name.split(".")[-1]] = mod_file[a.name]
    aliases[py] = table


def key_of(py, node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return consts[py].get(node.id) or f"<name {node.id}>"
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        other = aliases[py].get(node.value.id)
        got = consts.get(other, {}).get(node.attr) if other else None
        return got or f"<attr {node.value.id}.{node.attr}>"
    if isinstance(node, ast.JoinedStr):
        return "<f-string>"
    return f"<{type(node).__name__}>"


def store_attr(call, attr):
    f = call.func
    if not (isinstance(f, ast.Attribute) and f.attr == attr):
        return False
    base = f.value
    if isinstance(base, ast.Name):
        return base.id in ("store", "_store")
    if isinstance(base, ast.Attribute):
        return base.attr in ("store", "_store")
    return False


rows = []  # (kind, key, file, line, enclosing qual)
for py, tree in trees.items():
    #: EVERY PACKAGE, not only brain: `mind.writeback`'s writers live in
    #: `mind/residents.py` and a brain-only walk reported the row as having no
    #: writer at all -- a no-writer claim from a census that could not see them.
    pass
    enclosing = {}

    def mark(node, qual):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{qual}.{child.name}" if qual else child.name
                for n in ast.walk(child):
                    enclosing.setdefault(id(n), q)
                mark(child, q)
            elif isinstance(child, ast.ClassDef):
                q = f"{qual}.{child.name}" if qual else child.name
                mark(child, q)
            else:
                mark(child, qual)

    mark(tree, "")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        kind = None
        arg = None
        if name == "read_state" and len(node.args) >= 2:
            kind, arg = "read", node.args[1]
        elif name == "write_state" and len(node.args) >= 2:
            kind, arg = "write", node.args[1]
        elif store_attr(node, "get") and len(node.args) >= 2:
            #: arg0 is the TABLE and arg1 the row key (`Store.get(table, key)`,
            #: store.py:238). The first cut took arg0 and reported `jobs`,
            #: `knobs` and `entities` as state rows, which are TABLES.
            tbl = key_of(py, node.args[0])
            if tbl == "state":
                kind, arg = "read", node.args[1]
        elif store_attr(node, "set") and len(node.args) >= 2:
            tbl = key_of(py, node.args[0])
            if tbl == "state":
                kind, arg = "write", node.args[1]
        if kind:
            #: `mind.common.state_key` prefixes every name with `mind.` unless it
            #: already starts with it (common.py:446), so the row this site
            #: touches is the PREFIXED name and not the constant's text.
            k = key_of(py, arg)
            if name in ("read_state", "write_state") and not k.startswith("<"):
                k = k if k.startswith("mind.") else "mind." + k
            rows.append((kind, k, str(py.relative_to(REPO)), node.lineno,
                         enclosing.get(id(node), "<module>")))

print(f"sites: {len(rows)} ({sum(1 for r in rows if r[0]=='read')} read, "
      f"{sum(1 for r in rows if r[0]=='write')} write)")
per_key = defaultdict(list)
for kind, key, f, line, qual in rows:
    per_key[key].append((kind, f, line, qual))
for key in sorted(per_key):
    w = [s for s in per_key[key] if s[0] == "write"]
    r = [s for s in per_key[key] if s[0] == "read"]
    print(f"\n{key}  ({len(w)} write, {len(r)} read)")
    for kind, f, line, qual in sorted(per_key[key], key=lambda s: (s[0], s[1], s[2])):
        print(f"    {kind:5s} {f}:{line} in {qual}")
