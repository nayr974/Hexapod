"""BRIEF 917 (1): the census of store calls made on the event loop's thread.

Not collected (no `test_` prefix): `test_917_the_last_store_calls_leave_the_loop`
holds it. 906's census, widened: every coroutine (`async def`) in `brain/src`
and `mind/src`, and every loop callback (a function handed to `call_soon`,
`call_later`, `call_at`, `call_soon_threadsafe` or `add_done_callback`), is
walked through the plain calls it makes on its own thread, and a route that
reaches a STORE CALL is named:

* a call of one of the store's reads or writes (`STORE_METHODS`) on a
  receiver named `store` (`store.query`, `self.store.set`, `self._store.append`);
* or a call that hands a store to code the census cannot follow (`self.rest.save(
  self.store)`, a function of another package): what it does with the store is
  unseen, so it counts as a call.

A call inside `asyncio.to_thread`, `run_in_executor` or the store's writer
(`write_off_the_loop`, `written_off_the_loop`, `submit_off_the_loop`,
`awaited_on_own_thread`) is off the loop and is not walked; nor is a nested
`def` or `lambda`. A constructor (a capitalised name) is not a call of the
store. The resolution is 906's: `self.method`, a module function, an imported
name; an `async def` reached is a root of its own.
"""

from __future__ import annotations

import ast
import pathlib
from collections.abc import Mapping

REPO = pathlib.Path(__file__).resolve().parents[2]
ROOTS = ("brain/src", "mind/src")

STORE_METHODS = frozenset({
    "get", "set", "set_if", "delete_if", "append", "set_speech_outcome",
    "set_turn_marks_became", "mark_superseded", "mark_overheard", "query",
    "query_one_row", "read_sql", "pragma", "current_session_id", "day_boundary",
})
STORE_NAMES = frozenset({"store", "_store"})
OFFLOADS = frozenset({"to_thread", "run_in_executor", "write_off_the_loop",
                      "written_off_the_loop", "submit_off_the_loop",
                      "awaited_on_own_thread"})
CALLBACK_HOOKS = frozenset({"call_soon", "call_later", "call_at",
                            "call_soon_threadsafe", "add_done_callback"})


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _is_store(node: ast.AST) -> bool:
    return isinstance(node, (ast.Name, ast.Attribute)) and _name(node) in STORE_NAMES


def _direct(call: ast.Call) -> bool:
    f = call.func
    return (isinstance(f, ast.Attribute) and f.attr in STORE_METHODS
            and _is_store(f.value))


def _hands_the_store(call: ast.Call) -> bool:
    if _name(call.func)[:1].isupper():
        return False
    return any(_is_store(a) for a in [*call.args, *(k.value for k in call.keywords)])


def _offloaded(call: ast.Call) -> bool:
    return _name(call.func) in OFFLOADS


def _calls(fn: ast.AST) -> list[ast.Call]:
    """The calls `fn`'s own body makes on its thread."""
    out: list[ast.Call] = []

    def walk(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Call):
                if _offloaded(child):
                    continue
                out.append(child)
            walk(child)

    walk(fn)
    return out


def census(allowed: Mapping[str, str], overrides: Mapping[str, str] | None = None
           ) -> list[str]:
    """Every route from loop-run code to a store call, but the `allowed`
    roots' (keyed `module.Qualname`). `overrides` maps a repo-relative path
    to source read in its place (the test's restored call)."""
    overrides = dict(overrides or {})
    funcs: dict[tuple[str, str], tuple[ast.AST, str, str | None]] = {}
    names: dict[str, dict[str, str]] = {}
    for root in ROOTS:
        for path in sorted((REPO / root).rglob("*.py")):
            rel = str(path.relative_to(REPO))
            tree = ast.parse(overrides.get(rel) or path.read_text())
            al: dict[str, str] = {}
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom):
                    for a in n.names:
                        al[a.asname or a.name] = a.name
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        al[a.asname or a.name.rpartition(".")[2]] = a.name.rpartition(".")[2]
            names[rel] = al
            for n in tree.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs[(path.stem, n.name)] = (n, rel, None)
                elif isinstance(n, ast.ClassDef):
                    for m in n.body:
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            funcs[(path.stem, f"{n.name}.{m.name}")] = (m, rel, n.name)

    def resolve_ref(f: ast.AST, mod: str, rel: str, cls: str | None):
        al = names[rel]
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            if f.value.id == "self" and cls:
                return (mod, f"{cls}.{f.attr}")
            return (al.get(f.value.id, f.value.id), f.attr)
        if isinstance(f, ast.Name):
            if (mod, f.id) in funcs:
                return (mod, f.id)
            return (al[f.id], f.id) if f.id in al else None
        return None

    memo: dict[tuple[str, str], str | None] = {}

    def site(call: ast.Call, rel: str) -> str:
        return f"{_name(call.func)}@{pathlib.Path(rel).name}"

    def step(call: ast.Call, key: tuple[str, str], rel: str, cls: str | None,
             stack: tuple) -> str | None:
        """The route this one call opens to a store call, or None."""
        if _direct(call):
            return f"store.{site(call, rel)}"
        k = resolve_ref(call.func, key[0], rel, cls)
        if k is not None and k in funcs:
            got = reach(k, stack)
            return f"{'.'.join(k)} -> {got}" if got else None
        if _hands_the_store(call):
            return f"hands the store to {site(call, rel)}"
        return None

    def reach(key: tuple[str, str], stack: tuple = ()) -> str | None:
        if key in memo:
            return memo[key]
        if key in stack or isinstance(funcs[key][0], ast.AsyncFunctionDef):
            return None
        node, rel, cls = funcs[key]
        memo[key] = None
        for c in _calls(node):
            got = step(c, key, rel, cls, (*stack, key))
            if got:
                memo[key] = got
                return got
        return None

    roots: dict[tuple[str, str], str] = {}
    for key, (node, rel, cls) in funcs.items():
        if isinstance(node, ast.AsyncFunctionDef):
            roots[key] = "coroutine"
        for c in _calls(node):
            if _name(c.func) in CALLBACK_HOOKS:
                for a in c.args[:2]:
                    k = resolve_ref(a, key[0], rel, cls)
                    if k is not None and k in funcs:
                        roots.setdefault(k, "loop callback")

    found: list[str] = []
    for key in sorted(roots):
        node, rel, cls = funcs[key]
        if f"{key[0]}.{key[1]}" in allowed:
            continue
        for c in _calls(node):
            got = step(c, key, rel, cls, (key,))
            if got:
                found.append(f"{rel}:{c.lineno} {key[0]}.{key[1]} ({roots[key]}) -> {got}")
    return found
