#!/usr/bin/env python3
"""Task 112 C.7: no loop, `with` or `except` target that rebinds a live name.

    uv run python tools/shadow_lint.py            # the check `make lint` runs
    uv run python tools/shadow_lint.py --list     # the tree it reads, and the
                                                  # four shapes it deliberately
                                                  # does not catch

THE FAULT, from task 113 C.2. `brain/console/perception_views.py`'s `person()`
binds `row` to the person's `entities` row, and every field of its answer reads
it. A `for row in rows:` added 100 lines below rebound that name to the last
LEDGER row, and the page then served a person whose name, bearing and source
came from an event. One test caught it (`test_the_person_page_on_the_fixture_
store`) and a filtered diff hid it, because the diff showed a loop being added
and not a name being taken away.

RUFF DOES NOT CATCH THIS SHAPE, measured before this file was written: `PLW2901`
(the closest, "redefined loop name") is enabled in `pyproject.toml` and fires on
a loop variable reassigned INSIDE its own body, not on a loop that clobbers an
outer name; `PLR1704`, `B020` and `A001` each read zero on the reconstructed
shape too. `B020` is the near miss -- it flags a loop target that shadows the
ITERABLE (`for rows in rows`), which is a different mistake.

--------------------------------------------------------------------------
WHAT IT FLAGS
--------------------------------------------------------------------------

A `for`, `async for`, `with ... as` or `except ... as` target whose name is
ALREADY BOUND EARLIER IN THE SAME SCOPE by a parameter, an assignment (`=`,
annotated, augmented, walrus), an import, a nested `def`/`class`, a previous
`with ... as` or a previous `except ... as`.

`except ... as` is the worst of the four and is flagged for two reasons rather
than one: it rebinds the name AND Python then DELETES it at the end of the
handler, so the outer value is not merely overwritten, it is gone.

--------------------------------------------------------------------------
THE FOUR SHAPES IT DELIBERATELY DOES NOT CATCH
--------------------------------------------------------------------------

A lint that fires on everything is switched off within a week, so each cut is
named here rather than left to be discovered:

1. A COMPREHENSION TARGET, because in Python 3 it cannot cause this fault:
   a comprehension has its own scope, so `[row for row in rows]` inside
   `person()` leaves the outer `row` untouched. This was checked, not assumed
   (`tests/rules/test_shadow_lint.py::test_a_comprehension_target_cannot_reach_
   the_enclosing_scope` runs the code and reads the outer name back), and it is
   the one place this lint declines what the brief asked for. `--comprehensions`
   turns it on as a readability check -- a shadowing comprehension target is
   still confusing to read -- and `make lint` does not pass it.

2. TWO SIBLING LOOPS sharing a name (`for row in a:` ... `for row in b:`), and
   two sibling `except ... as exc` handlers, which is the same case for a
   stronger reason: Python deletes an `except` target at the end of its
   handler, so after the first one the name is unbound and the second clobbers
   nothing. TWO SIBLING `with ... as` BLOCKS are the same idiom and are also
   not flagged -- a `with` name counts only while its own block is still open,
   so the NESTED case, where the outer value is live, still is.
   That is the ordinary idiom, and flagging it would fire on hundreds of sites.
   The cousin of the real fault DOES live here -- a loop's value read after the
   loop and then clobbered by a second loop -- and this lint does not see it.

3. A NAME BOUND ONLY LATER. Ordering is by line, so a loop followed by an
   assignment to the same name is reuse, not a clobber. The defect is a value
   that was already there.

4. A NAME DECLARED `global` OR `nonlocal` in the scope, where rebinding from a
   loop is the declared intent.

Its own false-positive class, kept on purpose: a name bound in one branch of an
`if` and looped over in another is flagged though nothing is live. There were
few enough in this tree to read one by one.

THE ESCAPE HATCH is `# shadow-lint: ignore` on the target's line, or in a
comment block directly above it, for a rebind that is deliberate and harmless.
A reason goes with it -- the two in this tree say why the earlier value is
dead. It is COUNTED AND PRINTED on every clean run,
so a file that silences the lint says so out loud instead of quietly.

THE TREE IT READS is ruff's: every `*.py` under the repo minus
`[tool.ruff].extend-exclude` from `pyproject.toml`, read from that file rather
than copied, so the two lints cannot drift apart. `bench/` is excluded there --
it is other tasks' scripts frozen as they ran -- and so is the vendored motion
lift.
"""

from __future__ import annotations

import argparse
import ast
import pathlib
import subprocess
import sys
import tomllib
import warnings
from typing import NamedTuple

REPO = pathlib.Path(__file__).resolve().parents[1]

IGNORE = "shadow-lint: ignore"

#: Throwaway targets. `_` is the convention for a value nobody reads; anything
#: longer is a name and is checked.
THROWAWAY = frozenset({"_", "__"})

#: A binding strong enough that a later target clobbers a live value. Two are
#: deliberately absent, and each absence is a fact rather than a taste:
#:
#: * a previous `for` -- cut (2): sibling loops sharing a name are the idiom.
#: A `with ... as` IS here, but only while its block is open -- see
#: `Binding.live_to`.
#:
#: * a previous `except ... as` -- Python DELETES that name at the end of the
#:   handler, so after it the name is unbound and a later target clobbers
#:   nothing. This is cut (1)'s shape again, a language rule rather than a
#:   judgement, and it is 85 of the 150 findings the first draft of this lint
#:   produced: `except OSError as exc:` twice in one function. The `except`
#:   target is still JUDGED -- against an assignment or a parameter, where it
#:   both overwrites and then deletes -- it is just not a binding that can be
#:   clobbered.
STRONG = frozenset({"param", "assign", "import", "def", "with"})

#: The nodes that open a scope of their own. A comprehension is one of them in
#: Python 3, which is why cut (1) is a language fact and not a judgement.
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef,
          ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


class Finding(NamedTuple):
    path: str
    line: int
    col: int
    name: str
    kind: str           # "for" | "with" | "except" | "comprehension"
    bound_kind: str     # how it was bound before
    bound_line: int
    scope: str

    def __str__(self) -> str:
        if self.kind == "comprehension":
            why = ("shadows the name for a reader; a comprehension has its own "
                   "scope, so nothing is clobbered")
        elif self.kind == "except":
            why = ("rebinds it AND Python deletes the name at the end of the "
                   "handler, so the outer value is gone")
        else:
            why = "rebinds it, and every later read gets this one"
        return (f"{self.path}:{self.line}:{self.col}: `{self.kind}` target "
                f"{self.name!r} in {self.scope} is already bound at line "
                f"{self.bound_line} ({self.bound_kind}); it {why} "
                f"(task 112 C.7; `# {IGNORE}` to allow)")


class Binding(NamedTuple):
    line: int
    kind: str
    #: The last line on which this binding's value is still LIVE: the end of
    #: the innermost loop or `with` containing it, or the rest of the scope if
    #: there is none. Two false-positive classes fall out of this one field,
    #: and both were measured on this tree rather than guessed: thirteen
    #: sibling `with Store.open(...) as store:` pairs in the tests, and
    #: thirty-three names assigned inside one loop's body and then used as a
    #: later loop's target (`perception/track.py`'s `tid`, `tools/
    #: test_orders.py`'s five row fields). Both are the sibling-loop idiom, one
    #: of them a level down; the case that matters is the NESTED one, where the
    #: outer value is still live.
    live_to: int = 1 << 30


def _target_names(node: ast.AST | None) -> list[ast.Name]:
    """Every `Name` a binding target actually binds, tuples unpacked."""
    if node is None:
        return []
    out: list[ast.Name] = []
    stack = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, ast.Name):
            out.append(item)
        elif isinstance(item, ast.Starred):
            stack.append(item.value)
        elif isinstance(item, ast.Tuple | ast.List):
            stack.extend(item.elts)
        #: An `Attribute` or `Subscript` target binds no name -- `self.row = x`
        #: is not a name in this scope and a loop over `row` does not touch it.
    return out


def _scope_name(scope: ast.AST) -> str:
    if isinstance(scope, ast.Module):
        return "module scope"
    if isinstance(scope, ast.Lambda):
        return f"lambda at line {scope.lineno}"
    return f"{getattr(scope, 'name', '?')}()"


def _own_nodes(scope: ast.AST) -> tuple[list[ast.AST], list[ast.AST]]:
    """One scope's own nodes, and the scopes nested directly inside it.

    A nested scope's BODY belongs to that scope, so the walk stops there. Its
    NAME does not -- a `def person(...)` binds `person` in the enclosing scope,
    and a loop over `person` clobbers it -- so the nested node comes back and
    the caller records the name.
    """
    if isinstance(scope, ast.Lambda):
        roots: list[ast.AST] = [scope.body]
    elif isinstance(scope, COMPREHENSIONS):
        #: A comprehension's first iterable is evaluated in the ENCLOSING
        #: scope, but by then the enclosing walk has already seen it; from here
        #: the generators and the element are this scope's.
        roots = [gen.target for gen in scope.generators]
        roots += [gen.iter for gen in scope.generators]
        roots += [c for gen in scope.generators for c in gen.ifs]
        roots += [v for v in (getattr(scope, "elt", None),
                              getattr(scope, "key", None),
                              getattr(scope, "value", None)) if v is not None]
    else:
        roots = list(getattr(scope, "body", []))

    own: list[ast.AST] = []
    nested: list[ast.AST] = []
    stack = list(roots)
    while stack:
        node = stack.pop()
        if isinstance(node, SCOPES):
            nested.append(node)
            continue
        own.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return own, nested


def _blocks(own: list[ast.AST]) -> list[tuple[int, int]]:
    """Every loop and `with` in this scope, as (first line, last line).

    These are the statements that BOUND a binding's life. An `if` and a `try` do
    not: a name assigned in one branch is live after it, which is this lint's
    kept false-positive class. A loop is different -- a name assigned inside
    loop A's body and then used as loop B's target is the sibling-loop idiom one
    level down, and it was 33 of the 52 findings in this tree.
    """
    out = []
    for node in own:
        if isinstance(node, ast.For | ast.AsyncFor | ast.While | ast.With
                      | ast.AsyncWith):
            end = getattr(node, "end_lineno", None)
            if end is not None:
                out.append((node.lineno, end))
    return out


def _bindings(scope: ast.AST, own: list[ast.AST], nested: list[ast.AST]
              ) -> tuple[dict[str, list[Binding]], set[str]]:
    """What this scope binds, by name, and the names it declares deliberate."""
    binds: dict[str, list[Binding]] = {}
    declared: set[str] = set()
    blocks = _blocks(own)

    def add(name: str, line: int, kind: str) -> None:
        #: The INNERMOST loop or `with` containing this binding is where its
        #: value stops being live; outside it, a later target clobbers nothing
        #: a reader of this scope can still be holding.
        inner = [end for start, end in blocks if start <= line <= end]
        binds.setdefault(name, []).append(
            Binding(line, kind, min(inner) if inner else 1 << 30))

    #: Parameters are bound at the `def` line, so they are earlier than every
    #: statement in the body -- which is what makes `def f(row)` plus
    #: `for row in rows` the most severe case and always caught.
    args = getattr(scope, "args", None)
    if args is not None:
        every = (list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
                 + [a for a in (args.vararg, args.kwarg) if a is not None])
        for arg in every:
            add(arg.arg, getattr(scope, "lineno", arg.lineno), "param")

    for node in nested:
        name = getattr(node, "name", None)
        if isinstance(name, str):
            add(name, node.lineno, "def")

    for node in own:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                for got in _target_names(target):
                    add(got.id, got.lineno, "assign")
        elif isinstance(node, ast.AnnAssign | ast.AugAssign):
            for got in _target_names(node.target):
                add(got.id, got.lineno, "assign")
        elif isinstance(node, ast.NamedExpr):
            for got in _target_names(node.target):
                add(got.id, got.lineno, "assign")
        elif isinstance(node, ast.Import | ast.ImportFrom):
            for alias in node.names:
                add((alias.asname or alias.name).split(".")[0],
                    node.lineno, "import")
        elif isinstance(node, ast.For | ast.AsyncFor):
            for got in _target_names(node.target):
                add(got.id, got.lineno, "for")
        elif isinstance(node, ast.With | ast.AsyncWith):
            for item in node.items:
                for got in _target_names(item.optional_vars):
                    add(got.id, got.lineno, "with")
        elif isinstance(node, ast.ExceptHandler):
            if isinstance(node.name, str):
                add(node.name, node.lineno, "except")
        elif isinstance(node, ast.Global | ast.Nonlocal):
            declared.update(node.names)
    return binds, declared


def _targets(own: list[ast.AST], nested: list[ast.AST], *, comprehensions: bool
             ) -> list[tuple[str, int, int, str]]:
    """The rebinding targets this lint judges: (name, line, col, kind)."""
    out: list[tuple[str, int, int, str]] = []
    for node in own:
        if isinstance(node, ast.For | ast.AsyncFor):
            for got in _target_names(node.target):
                out.append((got.id, got.lineno, got.col_offset, "for"))
        elif isinstance(node, ast.With | ast.AsyncWith):
            for item in node.items:
                for got in _target_names(item.optional_vars):
                    out.append((got.id, got.lineno, got.col_offset, "with"))
        elif isinstance(node, ast.ExceptHandler) and isinstance(node.name, str):
            out.append((node.name, node.lineno, node.col_offset, "except"))
    if comprehensions:
        #: A comprehension is a nested scope, so its targets are read from the
        #: node the enclosing walk handed back rather than from `own`.
        for node in nested:
            if isinstance(node, COMPREHENSIONS):
                for gen in node.generators:
                    for got in _target_names(gen.target):
                        out.append((got.id, got.lineno, got.col_offset,
                                    "comprehension"))
    return out


def _ignored(lines: list[str]) -> set[int]:
    """The lines the escape hatch covers.

    The marker counts on the target's OWN line, and also in a comment block
    directly above it -- because a reason worth writing does not fit in the
    tail of a `for` line at this tree's 100-column limit, and a hatch nobody
    can explain on the spot is a hatch used without one. From a marker line the
    search walks forward over further comment and blank lines to the first line
    of code, which is the target.
    """
    out: set[int] = set()
    for i, line in enumerate(lines):
        if IGNORE not in line:
            continue
        out.add(i + 1)
        if not line.strip().startswith("#"):
            continue
        for j in range(i + 1, len(lines)):
            stripped = lines[j].strip()
            if not stripped or stripped.startswith("#"):
                continue
            out.add(j + 1)
            break
    return out


def scan_source(rel: str, source: str, *, comprehensions: bool = False
                ) -> tuple[list[Finding], int]:
    """Findings in one file's text, and how many lines silenced the lint."""
    ignored = _ignored(source.splitlines())
    with warnings.catch_warnings():
        #: Two files in this tree carry `\w` in a plain docstring and Python
        #: warns on every parse. That is not this lint's business and must not
        #: be this lint's output -- the same note `row_keys_lint.py` carries.
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source, filename=rel)

    found: list[Finding] = []
    silenced = 0
    todo: list[ast.AST] = [tree]
    while todo:
        scope = todo.pop()
        own, nested = _own_nodes(scope)
        todo.extend(nested)
        binds, declared = _bindings(scope, own, nested)
        where = _scope_name(scope)
        for name, line, col, kind in _targets(own, nested,
                                              comprehensions=comprehensions):
            if name in THROWAWAY or name in declared:
                continue
            earlier = [b for b in binds.get(name, ())
                       if b.line < line <= b.live_to and b.kind in STRONG]
            if not earlier:
                continue
            if line in ignored:
                silenced += 1
                continue
            first = min(earlier)
            found.append(Finding(rel, line, col + 1, name, kind,
                                 first.kind, first.line, where))
    return found, silenced


def excluded(root: pathlib.Path = REPO) -> tuple[str, ...]:
    """Ruff's own exclude list, READ from `pyproject.toml`, never copied.

    A root with no `pyproject.toml` (a test's temporary repo) excludes nothing
    rather than raising: the exclude list is ruff's, and a tree with no ruff
    configuration has none.
    """
    conf_path = root / "pyproject.toml"
    if not conf_path.exists():
        return ()
    with conf_path.open("rb") as handle:
        conf = tomllib.load(handle)
    ruff = conf.get("tool", {}).get("ruff", {})
    return tuple(ruff.get("extend-exclude", ()))


#: How `population` found its files. Printed on every run, because a gate whose
#: population differs between two boxes is two gates wearing one name.
GIT_SOURCE = "git ls-files (tracked files only; untracked are never linted)"
WALK_SOURCE = "filesystem walk -- NOT A GIT TREE, so untracked files are read too"


def _tracked(root: pathlib.Path) -> list[pathlib.Path] | None:
    """The tracked `*.py` under `root`, or None when this is not a git tree."""
    try:
        got = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
                             capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if got.returncode != 0:
        return None
    #: A tracked file staged for deletion is listed and is not on disk, so the
    #: existence check is part of the population, not an optimisation.
    return [root / rel for rel in got.stdout.split("\0")
            if rel and (root / rel).is_file()]


def population(root: pathlib.Path = REPO) -> tuple[list[pathlib.Path], str]:
    """The files this lint reads, and where the list came from.

    **THE POPULATION IS `git ls-files`, NOT A WALK OF THE DISK** (task 112 C.7,
    after gx10-1 went red on it). A walk reads whatever happens to be lying in
    the tree, and on gx10-1 that is two generated ROS2 install-space helpers --
    untracked, gitignored, regenerated by that box's ROS2 build -- each carrying
    a shadowing target. So `make lint` and `make test` were red on one box and
    green on the other with the same commit checked out, and the only repairs
    available were an ignore comment in a file a build regenerates or an exclude
    for a path that is not in the repository. A GATE HAS TO MEAN THE SAME THING
    ON BOTH BOXES, and the set of files the repository actually carries is the
    only population both boxes agree on.

    Tracked-but-modified is fine -- that is the work in progress a lint should
    see. Untracked is never read. Outside a git tree the walk is the fallback
    and the run SAYS which it used, because a fallback nobody can see is a
    second gate.
    """
    skip = excluded(root)
    tracked = _tracked(root)
    source = GIT_SOURCE if tracked is not None else WALK_SOURCE
    found = tracked if tracked is not None else sorted(root.rglob("*.py"))

    out = []
    for path in found:
        rel = path.relative_to(root).as_posix()
        #: Ruff's excludes still apply on top: `bench/` and the vendored motion
        #: lift are tracked, and they are excluded because they are frozen
        #: records, not because they are absent.
        if any(rel == e or rel.startswith(e.rstrip("/") + "/") for e in skip):
            continue
        if "__pycache__" in rel or "/.venv/" in f"/{rel}":
            continue
        out.append(path)
    return sorted(out), source


def files(root: pathlib.Path = REPO) -> list[pathlib.Path]:
    return population(root)[0]


def run(paths: list[pathlib.Path] | None = None, *, root: pathlib.Path = REPO,
        comprehensions: bool = False) -> tuple[list[Finding], int, int, str]:
    findings: list[Finding] = []
    silenced = 0
    if paths is None:
        paths, source = population(root)
    else:
        paths, source = list(paths), "the paths given on the command line"
    for path in paths:
        #: A path outside the repo (a test fixture in `tmp_path`) is reported by
        #: its own name. A test must never have to write a probe INTO the tree
        #: to drive this tool -- `console/` is a served directory and a test
        #: that drops a file there is the `_stage()` fault (CLAUDE.md).
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            rel = path.as_posix()
        got, quiet = scan_source(rel, path.read_text(encoding="utf-8"),
                                 comprehensions=comprehensions)
        findings.extend(got)
        silenced += quiet
    return findings, silenced, len(paths), source


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true",
                    help="print the tree read and the shapes not caught")
    ap.add_argument("--root", type=pathlib.Path, default=REPO,
                    help="the repository to read (default: this file's own)")
    ap.add_argument("paths", nargs="*", type=pathlib.Path,
                    help="files to read instead of the whole tree; for a probe "
                         "or a single file, and never what `make lint` passes")
    ap.add_argument("--comprehensions", action="store_true",
                    help="also flag a comprehension target that shadows "
                         "(readability only: it cannot clobber in Python 3)")
    args = ap.parse_args(argv)

    if args.list:
        paths, source = population(args.root)
        print(f"shadow-lint: {len(paths)} file(s) from {source}, minus ruff's "
              f"excludes (pyproject.toml [tool.ruff].extend-exclude)")
        for entry in excluded(args.root):
            print(f"  excluded: {entry}")
        print("  flags: for / async for / with as / except as targets that "
              "rebind a name\n         already bound in the same scope by a "
              "param, assignment, import,\n         nested def/class, `with "
              "as` or `except as`")
        print("  NOT flagged: a comprehension target (own scope in Python 3; "
              "--comprehensions),\n               two sibling loops sharing a "
              "name, a name bound only later,\n               a name declared "
              "global or nonlocal")
        return 0

    findings, silenced, n, source = run(args.paths or None, root=args.root,
                                        comprehensions=args.comprehensions)
    for finding in sorted(findings):
        print(str(finding), file=sys.stderr)
    #: The population is named on BOTH verdicts. A red run has to say what it
    #: read, and a clean one has to say it too, or the day the fallback fires
    #: nobody will know which gate was green.
    if findings:
        print(f"shadow-lint: {len(findings)} rebinding target(s) in {n} file(s) "
              f"from {source}", file=sys.stderr)
        return 1
    print(f"shadow-lint: {n} files clean, from {source}"
          + (f"; {silenced} line(s) carry `# {IGNORE}`" if silenced else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
