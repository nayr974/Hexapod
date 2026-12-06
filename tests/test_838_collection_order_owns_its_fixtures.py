"""838: the order pytest is handed its paths cannot change a test's result.

THE FAULT. `test_269_every_list_route_says_returned_and_total.py` collected
after the 780 and 802 files and `tests/test_787_bakeoff.py` gave 11 "fixture
'client' not found" and passed alone. None of those files touched `client`.
The six console fixtures reached 27 contract modules through
`tests/contract/conftest.py`'s re-exports, and pytest 9.1 binds a conftest's
fixtures to the Dir NODE that first collected its directory, matched by
identity (`_pytest/fixtures.py`, `_matchfactories`: `fixturedef.node in
parent_nodes`). A path DIRECTLY in `tests/` is a file argument, so the session
re-collects the `tests` Dir without dedup (`_pytest/main.py`, `handle_dupes`)
and builds a NEW `tests/contract` Dir; every contract file after it hangs off
the new node, and the conftest's fixtures, bound to the old one, are gone.
`tests/rules/` between two contract files is harmless (its arg has two parts,
so the `tests` Dir is deduped) -- which is why only a root-level file fires it,
and why the sharded `make test`, which hands each shard a file list, can.

THE FIX: each module owns what it uses (module-level fixtures are bound to the
module itself), and no conftest below `tests/` holds a fixture.
"""

from __future__ import annotations

import ast
import json
import os
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import test_orders  # noqa: E402

CASE = "838-root-file-between-contract-files"


def _case_paths() -> list[str]:
    return dict(test_orders.load_cases())[CASE]


def test_the_838_order_is_green_as_one_run(tmp_path: pathlib.Path) -> None:
    """The case's files, in its order, in ONE pytest: the order that was red."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("PYTEST_", "TEST_SHARDS_"))}
    got = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         f"--basetemp={tmp_path / 'bt'}", *test_orders.CASE_MARKS, *_case_paths()],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=900,
    )
    tail = got.stdout[-3000:]
    assert got.returncode == 0, tail


def _fixtures_in(path: pathlib.Path) -> list[str]:
    """Names a conftest makes fixtures of: a decorated def, or an imported name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any("fixture" in ast.unparse(d) for d in node.decorator_list):
                names.append(node.name)
        elif isinstance(node, ast.ImportFrom):
            names.extend(a.asname or a.name for a in node.names
                         if node.module != "__future__")
    return names


def test_no_conftest_below_tests_holds_a_fixture() -> None:
    """A sub-directory conftest's fixtures vanish on a collection round trip
    (the module docstring). `tests/conftest.py` itself is safe: its Dir comes
    from the session's path cache, so it is one node whatever the order."""
    found = {
        str(p.relative_to(REPO)): _fixtures_in(p)
        for p in sorted((REPO / "tests").rglob("conftest.py"))
        if p.parent != REPO / "tests" and "__pycache__" not in p.parts
    }
    assert {k: v for k, v in found.items() if v} == {}


# ---- the machinery: the case list and the driver (no nested pytest) -----


def test_the_case_list_holds_the_838_order_and_its_shape() -> None:
    paths = _case_paths()
    assert paths[-1] == "tests/contract/test_269_every_list_route_says_returned_and_total.py"
    where = ["contract" if p.startswith("tests/contract/") else
             "root" if p.count("/") == 1 else "other" for p in paths]
    first_root = where.index("root")
    assert "contract" in where[:first_root] and where[-1] == "contract", where


@pytest.mark.parametrize("body, says", [
    ("tests/test_census.py\n", r"before any \[case\]"),
    ("[a]\n", "names no file"),
    ("[a]\ntests/test_census.py\n[a]\ntests/test_census.py\n", "repeats"),
    ("[a]\ntests/no_such_file.py\n", "not a file under tests/"),
    ("[a]\ntools/test_orders.py\n", "not a file under tests/"),
])
def test_a_bad_case_list_is_refused_whole(tmp_path, body, says) -> None:
    f = tmp_path / "cases.txt"
    f.write_text("# header\n" + body)
    with pytest.raises(test_orders.CaseFileError, match=says):
        test_orders.load_cases(f, REPO)


def _fake_run(calls: list, case_rc: int, files: int | None = None):
    """Stand in for pytest: record the argv and env, write the count file."""
    def run(cmd, env):
        calls.append((cmd, dict(env)))
        is_case = test_orders.CASE_MARKS[1] in cmd
        n_files = sum(a.startswith("tests/") for a in cmd)
        pathlib.Path(env[test_orders.COUNT_ENV]).write_text(json.dumps(
            {"seed": None, "tests": 5, "files": files if files is not None else n_files,
             "dropped": 0, "first": "-", "last": "-"}))
        return case_rc if is_case else 0
    return run


def _cases_file(tmp_path: pathlib.Path) -> pathlib.Path:
    f = tmp_path / "cases.txt"
    f.write_text("[one]\ntests/test_census.py\ntests/contract/test_console_api.py\n")
    return f


def test_a_red_case_makes_the_target_red_after_every_order_ran(tmp_path, monkeypatch, capsys):
    calls: list = []
    monkeypatch.setattr(test_orders, "_run", _fake_run(calls, case_rc=1))
    rc = test_orders.main(["--orders", "2", "--seeds", "7 8",
                           "--cases-file", str(_cases_file(tmp_path)), "--", "-m", "x"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "FAILED case one" in out and "case one: exit 1, tests failed" in out, out
    # case first, then the baseline, then BOTH orders: a red case stops nothing.
    seeds = [env[test_orders.SEED_ENV] for _cmd, env in calls]
    assert seeds == ["off", "off", "7", "8"], seeds


def test_a_case_runs_its_files_in_the_order_written_unshuffled(tmp_path, monkeypatch, capsys):
    calls: list = []
    monkeypatch.setattr(test_orders, "_run", _fake_run(calls, case_rc=0))
    rc = test_orders.main(["--cases-only", "--cases-file", str(_cases_file(tmp_path)),
                           "--", "tests/contract"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert len(calls) == 1, calls
    cmd, env = calls[0]
    assert env[test_orders.SEED_ENV] == "off"
    assert cmd[-2:] == ["tests/test_census.py", "tests/contract/test_console_api.py"], cmd
    assert "tests/contract" not in cmd[:-2], cmd  # the caller's ARGS never reach a case
    assert "OK: 1 of 1 fixed-order case(s) green" in out, out


def test_a_case_that_collected_fewer_files_is_red_though_pytest_exited_0(
        tmp_path, monkeypatch, capsys):
    calls: list = []
    monkeypatch.setattr(test_orders, "_run", _fake_run(calls, case_rc=0, files=1))
    rc = test_orders.main(["--cases-only", "--cases-file", str(_cases_file(tmp_path))])
    out = capsys.readouterr().out
    assert rc == 1 and "COUNT MISMATCH" in out, out
