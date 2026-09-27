"""Task 112 C.7: `tools/shadow_lint.py`'s own tests.

Every fixture is a short module the lint MUST flag or MUST NOT flag, and both
halves are here for the reason the tree keeps relearning: a checker that reads a
shape nothing produces passes for ever. The must-fail fixtures come first, and
the first of them is the defect this lint was written for -- task 113 C.2's mint
story, reconstructed from `perception_views.py`'s own comment.

`tools/` is NOT importable under `uv run pytest`, so the module is loaded BY
PATH from `parents[1]/tools/`, which is also what makes a run in a worktree
exercise that worktree's copy rather than the live tree's.
"""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import textwrap

import pytest

TOOL_PATH = pathlib.Path(__file__).resolve().parents[1] / "tools" / "shadow_lint.py"


def _load() -> object:
    spec = importlib.util.spec_from_file_location("shadow_lint_under_test", TOOL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LINT = _load()


def scan(source: str, **kw: object) -> list:
    found, _silenced = LINT.scan_source("fixture.py", textwrap.dedent(source), **kw)
    return found


def silenced(source: str) -> int:
    _found, quiet = LINT.scan_source("fixture.py", textwrap.dedent(source))
    return quiet


# ------------------------------------------------------- MUST FAIL: the defect

def test_the_mint_story_shape_is_flagged():
    """THE FAULT THIS LINT EXISTS FOR, from task 113 C.2. `row` is the person's
    `entities` row and every field of the answer reads it; the loop rebinds it to
    the last ledger row and the page serves a person made of an event."""
    found = scan('''
        def person(store, key):
            row = store.get("entities", key)
            rows = store.query("ledger")
            minted = None
            for row in rows:
                if row.get("event") == "person.minted":
                    minted = row
            return {"label": (row or {}).get("label"), "minted": minted}
    ''')
    assert len(found) == 1, [str(f) for f in found]
    one = found[0]
    assert one.name == "row" and one.kind == "for"
    assert one.bound_kind == "assign" and one.scope == "person()"
    assert "rebinds it" in str(one)


def test_a_parameter_rebound_by_a_loop_is_flagged():
    """The severest case and the one the lint found live: the name is bound at
    the `def` line, so it is earlier than every statement in the body, and a
    caller's argument is what the loop destroys. `gateway.abort_ambient`'s
    `consumer` parameter, rebound by `for consumer in stopped:`, then read as
    `consumer is None` on the next line."""
    found = scan('''
        def abort_ambient(self, *, consumer=None):
            stopped = self.stop()
            for consumer in stopped:
                self.note(consumer)
            return self.drop() if consumer is None else []
    ''')
    assert len(found) == 1
    assert found[0].bound_kind == "param"
    assert found[0].bound_line == 2, "the `def` line, not the first statement"


def test_a_with_target_inside_its_own_open_block_is_flagged():
    """A `with ... as` name is live for its block, so a loop INSIDE that block
    that reuses the name clobbers something still in use."""
    found = scan('''
        def read(paths):
            with open(paths[0]) as handle:
                for handle in paths:
                    pass
                return handle.read()
    ''')
    assert len(found) == 1
    assert found[0].bound_kind == "with" and found[0].kind == "for"


def test_an_except_target_that_takes_an_assigned_name_away_is_flagged():
    """`except ... as` is the worst of the four: it rebinds the name AND Python
    deletes it at the end of the handler, so the outer value is not overwritten,
    it is gone. The message says so rather than saying "rebinds"."""
    found = scan('''
        def load(store, key):
            row = store.get(key)
            try:
                parse(row)
            except ValueError as row:
                log(row)
            return row
    ''')
    assert len(found) == 1
    assert found[0].kind == "except"
    assert "deletes the name" in str(found[0])


def test_a_nested_def_is_a_binding_a_loop_can_clobber():
    found = scan('''
        def build():
            def person(key):
                return key
            for person in ("a", "b"):
                pass
            return person
    ''')
    assert len(found) == 1 and found[0].bound_kind == "def"


def test_an_import_is_a_binding_a_loop_can_clobber():
    found = scan('''
        def go(paths):
            import json
            for json in paths:
                pass
            return json
    ''')
    assert len(found) == 1 and found[0].bound_kind == "import"


def test_a_tuple_target_is_unpacked_and_each_name_judged():
    found = scan('''
        def go(pairs):
            key = "k"
            value = "v"
            for key, (value, _extra) in pairs:
                pass
            return key, value
    ''')
    assert sorted(f.name for f in found) == ["key", "value"]


# ------------------------------------- MUST PASS: the cuts, each one exercised

def test_two_sibling_loops_sharing_a_name_are_not_flagged():
    """Cut (2): the ordinary idiom. Flagging it would fire on hundreds of sites
    and the lint would be switched off within a week."""
    assert scan('''
        def go(a, b):
            for row in a:
                pass
            for row in b:
                pass
    ''') == []


def test_two_sibling_except_handlers_sharing_a_name_are_not_flagged():
    """Same cut, stronger reason: Python DELETES an `except` target at the end
    of its handler, so after the first one the name is unbound."""
    assert scan('''
        def go():
            try:
                a()
            except ValueError as exc:
                log(exc)
            try:
                b()
            except OSError as exc:
                log(exc)
    ''') == []


def test_two_sibling_with_blocks_sharing_a_name_are_not_flagged():
    """Thirteen of the first pass's findings were this: two sequential
    `with Store.open(...) as store:` in one test. The first block has closed, so
    its value is dead."""
    assert scan('''
        def go(a, b):
            with open(a) as handle:
                handle.read()
            with open(b) as handle:
                handle.read()
    ''') == []


def test_a_name_assigned_inside_one_loop_and_reused_by_the_next_is_not_flagged():
    """Thirty-three of the first pass's findings, and the sibling-loop idiom one
    level down: the assignment's value dies with the loop that made it."""
    assert scan('''
        def go(a, b):
            for item in a:
                tid = item.id
                use(tid)
            for tid, track in b:
                use(tid, track)
    ''') == []


def test_a_name_bound_only_later_is_not_flagged():
    """Cut (3): ordering is by line. A loop followed by an assignment is reuse,
    not a clobber -- the defect is a value that was already there."""
    assert scan('''
        def go(rows):
            for row in rows:
                pass
            row = rows[0] if rows else None
            return row
    ''') == []


def test_a_global_or_nonlocal_name_is_not_flagged():
    """Cut (4): rebinding from a loop is the declared intent."""
    assert scan('''
        total = 0

        def go(rows):
            global total
            total = 0
            for total in rows:
                pass
    ''') == []


def test_an_underscore_target_is_not_flagged():
    assert scan('''
        def go(rows):
            _ = 1
            for _ in rows:
                pass
    ''') == []


def test_an_attribute_or_subscript_target_binds_no_name():
    """`self.row = x` and `d["row"] = x` bind nothing in this scope, so a loop
    over `row` clobbers neither."""
    assert scan('''
        def go(self, rows, d):
            self.row = 1
            d["row"] = 2
            for row in rows:
                pass
    ''') == []


def test_a_name_in_an_inner_function_is_its_own_scope():
    """The outer `row` is not touched by a loop inside a nested function, and
    the inner one has no earlier binding of its own."""
    assert scan('''
        def outer(rows):
            row = rows[0]

            def inner(other):
                for row in other:
                    pass
            return inner, row
    ''') == []


def test_a_lambda_is_its_own_scope_too():
    assert scan('''
        def go(rows):
            row = rows[0]
            pick = lambda xs: [r for r in xs]
            return pick, row
    ''') == []


# --------------------------------------------- cut (1), checked and not assumed

def test_a_comprehension_target_cannot_reach_the_enclosing_scope():
    """**THE ONE PLACE THIS LINT DECLINES WHAT THE BRIEF ASKED FOR, and the
    reason is run rather than asserted in prose.**

    The brief named a comprehension target among the four shapes. In Python 3 a
    comprehension has its own scope, so it cannot cause this fault: the code
    below binds `row`, runs a comprehension over the same name, and reads `row`
    back unchanged. A lint that flagged it would fire on a shape that cannot
    produce the defect, which is how a lint gets switched off.
    """
    row = {"label": "the outer value"}
    doubled = [row for row in range(3)]  # noqa: B020 - the point of the test
    assert doubled == [0, 1, 2]
    assert row == {"label": "the outer value"}, \
        "Python 3 comprehension scoping changed under this lint's premise"


def test_a_shadowing_comprehension_target_is_not_flagged_by_default():
    assert scan('''
        def go(rows):
            row = rows[0]
            return [row for row in rows], row
    ''') == []


def test_it_is_flagged_with_comprehensions_on_as_a_readability_check():
    """Available behind `--comprehensions`, so that if the shape is ruled a
    readability fault the switch is one word rather than a rewrite. `make lint`
    does not pass it."""
    found = scan('''
        def go(rows):
            row = rows[0]
            return [row for row in rows], row
    ''', comprehensions=True)
    assert len(found) == 1
    assert found[0].kind == "comprehension"
    assert "nothing is clobbered" in str(found[0])


# ------------------------------------------------------------- the escape hatch

def test_the_marker_on_the_targets_own_line_silences_and_is_counted():
    source = '''
        def person(store, key):
            row = store.get(key)
            for row in store.rows():  # shadow-lint: ignore -- consumed above
                pass
    '''
    assert scan(source) == []
    assert silenced(source) == 1, "a silenced line is COUNTED, not forgotten"


def test_the_marker_in_a_comment_block_above_the_target_also_silences():
    """A reason worth writing does not fit in the tail of a `for` line at 100
    columns, and a hatch nobody can explain on the spot is one used without a
    reason."""
    source = '''
        def person(store, key):
            row = store.get(key)
            # shadow-lint: ignore -- the row above is consumed on the next line
            # and nothing below reads it; this loop's subject is a ledger row.
            for row in store.rows():
                pass
    '''
    assert scan(source) == []
    assert silenced(source) == 1


def test_a_marker_somewhere_else_does_not_silence():
    """The hatch is per target, not per file."""
    found = scan('''
        def person(store, key):
            # shadow-lint: ignore
            row = store.get(key)

            for row in store.rows():
                pass
    ''')
    assert len(found) == 1, "a marker above an unrelated line silenced a target"


# -------------------------------------------------------- the tree and the exit

def test_the_exclude_list_is_read_from_pyproject_and_not_copied():
    """One home for the list, so ruff's tree and this lint's cannot drift."""
    assert "bench" in LINT.excluded()
    assert "body/src/body/motion/bus.py" in LINT.excluded()
    paths = [p.as_posix() for p in LINT.files()]
    assert paths, "the lint reads no files"
    assert not any("/bench/" in p for p in paths)
    assert not any("__pycache__" in p for p in paths)


def test_the_whole_tree_is_clean_through_the_entry_point():
    """Driven through `main`, like the quiet gate, because a check called around
    its own argument parsing is a check with an untested front door."""
    assert LINT.main([]) == 0


def test_the_entry_point_exits_non_zero_on_a_finding(tmp_path):
    """**THE CHECK SEEN TO FAIL.** A lint that has never returned 1 is a lint
    nobody knows is wired up; this drives the real command, as a subprocess,
    against a file holding the mint shape and reads the exit code and stderr.

    The probe lives in `tmp_path` and the tool is given its path, because the
    first draft wrote it into the repo's `console/` directory -- a SERVED
    directory -- and a test that drops a file into a live path is the `_stage()`
    fault this tree already paid for (CLAUDE.md, twelve one-byte keyframes in
    the running unit's directory). Every path a tool under test writes or reads
    is a parameter the test supplies.
    """
    probe = tmp_path / "mint_shape.py"
    probe.write_text(textwrap.dedent('''
        def person(store, key):
            row = store.get(key)
            for row in store.rows():
                pass
            return row
    '''), encoding="utf-8")

    got = subprocess.run([sys.executable, str(TOOL_PATH), str(probe)],
                         capture_output=True, text=True)
    assert got.returncode == 1, got.stdout + got.stderr
    assert "mint_shape.py:4" in got.stderr
    assert "rebinding target(s)" in got.stderr

    clean = tmp_path / "fixed.py"
    clean.write_text(probe.read_text().replace("for row in", "for mint_row in"),
                     encoding="utf-8")
    ok = subprocess.run([sys.executable, str(TOOL_PATH), str(clean)],
                        capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "1 files clean" in ok.stdout


def test_the_list_flag_names_the_shapes_it_does_not_catch(capsys):
    assert LINT.main(["--list"]) == 0
    printed = capsys.readouterr().out
    assert "NOT flagged" in printed
    for shape in ("comprehension", "sibling loops", "only later", "nonlocal"):
        assert shape in printed, shape


@pytest.mark.parametrize("kind", ["for", "with", "except", "comprehension"])
def test_every_kind_the_lint_can_emit_says_something_different(kind):
    """Each `kind` gets its own reason in the message, and the reasons differ:
    `except` says the name is DELETED, a comprehension says nothing is
    clobbered, and the two others say the read gets the loop's value. The first
    draft of this test asserted the docstring's own spelling of the shapes and
    failed on `with as` against `with ... as` -- the grep-for-one-spelling fault
    at its smallest -- so it asserts the message the lint actually emits."""
    one = LINT.Finding("f.py", 9, 1, "row", kind, "assign", 3, "person()")
    text = str(one)
    assert f"`{kind}` target 'row'" in text
    assert "already bound at line 3 (assign)" in text
    assert f"# {LINT.IGNORE}" in text, "the message does not name its own hatch"
    if kind == "except":
        assert "deletes the name" in text
    elif kind == "comprehension":
        assert "nothing is clobbered" in text
    else:
        assert "every later read gets this one" in text


# ------------------------------------------- the population: git, never a walk

def _repo(tmp_path: pathlib.Path) -> pathlib.Path:
    """A throwaway git tree with a pyproject carrying one ruff exclude."""
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / "frozen").mkdir()
    (root / "pyproject.toml").write_text(
        '[tool.ruff]\nextend-exclude = ["frozen"]\n', encoding="utf-8")
    got = subprocess.run(["git", "init", "-q", str(root)],
                         capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    return root


SHADOWING = textwrap.dedent('''
    def person(store, key):
        row = store.get(key)
        for row in store.rows():
            pass
        return row
''')


def test_an_untracked_shadowing_file_is_not_linted(tmp_path):
    """**gx10-1's RED, reconstructed.** Its ROS2 build generates two untracked,
    gitignored install-space helpers, each with a shadowing target, so `make
    lint` and `make test` were red on that box and green on this one with the
    same commit checked out -- and the only repairs available were an ignore
    comment in a file a build regenerates, or an exclude for a path that is not
    in the repository at all. A gate has to mean the same thing on both boxes,
    and the files the repository carries are the only population both agree on.
    """
    root = _repo(tmp_path)
    (root / ".gitignore").write_text("generated/\n", encoding="utf-8")
    (root / "generated").mkdir()
    (root / "generated" / "_local_setup_util_sh.py").write_text(
        SHADOWING, encoding="utf-8")
    #: ...and one untracked file that is NOT ignored either, because "untracked"
    #: is the rule and "gitignored" is only how gx10-1's two got there.
    (root / "pkg" / "scratch.py").write_text(SHADOWING, encoding="utf-8")

    paths, source = LINT.population(root)
    assert paths == [], "an untracked file reached the population"
    assert "tracked files only" in source

    findings, _silenced, n, _source = LINT.run(root=root)
    assert findings == [] and n == 0


def test_the_same_file_once_git_added_is_linted(tmp_path):
    """The other side, or the test above passes on a lint that reads nothing."""
    root = _repo(tmp_path)
    target = root / "pkg" / "views.py"
    target.write_text(SHADOWING, encoding="utf-8")
    assert LINT.population(root)[0] == [], "precondition: untracked"

    got = subprocess.run(["git", "-C", str(root), "add", "pkg/views.py"],
                         capture_output=True, text=True)
    assert got.returncode == 0, got.stderr

    paths, _source = LINT.population(root)
    assert paths == [target]
    findings, _silenced, n, _source = LINT.run(root=root)
    assert n == 1
    assert len(findings) == 1 and findings[0].name == "row"


def test_a_tracked_file_modified_in_the_worktree_is_still_linted(tmp_path):
    """Tracked-but-modified is the work in progress a lint exists to see."""
    root = _repo(tmp_path)
    target = root / "pkg" / "views.py"
    target.write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "pkg/views.py"], check=True,
                   capture_output=True)
    target.write_text(SHADOWING, encoding="utf-8")

    findings, _silenced, _n, _source = LINT.run(root=root)
    assert len(findings) == 1, "a modified tracked file was skipped"


def test_ruffs_excludes_still_apply_on_top_of_the_tracked_list(tmp_path):
    """`bench/` and the vendored motion lift ARE tracked; they are excluded
    because they are frozen records, not because they are absent."""
    root = _repo(tmp_path)
    (root / "frozen" / "old.py").write_text(SHADOWING, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "frozen/old.py"], check=True,
                   capture_output=True)
    assert LINT.excluded(root) == ("frozen",)
    assert LINT.population(root)[0] == []


def test_a_tracked_file_staged_for_deletion_is_not_read(tmp_path):
    """`git ls-files` lists it and it is not on disk, so the existence check is
    part of the population rather than an optimisation -- without it the lint
    raises instead of reporting."""
    root = _repo(tmp_path)
    target = root / "pkg" / "views.py"
    target.write_text(SHADOWING, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "pkg/views.py"], check=True,
                   capture_output=True)
    target.unlink()
    assert LINT.population(root)[0] == []
    assert LINT.run(root=root)[0] == []


def test_outside_a_git_tree_it_walks_and_says_so(tmp_path):
    """The fallback exists so the tool still works on a copied-out tree, and it
    NAMES itself on both verdicts -- a fallback nobody can see is a second gate.
    """
    root = tmp_path / "loose"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "views.py").write_text(SHADOWING, encoding="utf-8")
    inside = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-dir"],
                            capture_output=True, text=True)
    if inside.returncode == 0:
        pytest.skip(f"{root} is inside a git tree: {inside.stdout.strip()}")

    paths, source = LINT.population(root)
    assert paths and "NOT A GIT TREE" in source
    findings, _silenced, _n, got = LINT.run(root=root)
    assert len(findings) == 1 and "NOT A GIT TREE" in got


def test_both_verdicts_name_the_population(tmp_path, capsys):
    """Green and red alike, or the day the fallback fires nobody will know which
    gate was green."""
    root = _repo(tmp_path)
    assert LINT.main(["--root", str(root)]) == 0
    assert "files clean, from git ls-files" in capsys.readouterr().out

    target = root / "pkg" / "views.py"
    target.write_text(SHADOWING, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "pkg/views.py"], check=True,
                   capture_output=True)
    assert LINT.main(["--root", str(root)]) == 1
    assert "from git ls-files" in capsys.readouterr().err


def test_this_repos_own_population_comes_from_git(tmp_path):
    """The gate this tree runs reads the tracked list, not the disk."""
    _paths, source = LINT.population()
    assert source == LINT.GIT_SOURCE, "make lint is walking the disk again"
