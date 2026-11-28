"""BRIEF 661b (F): `make seams` runs every census and single-seam test.

The set is `tools/seams.py`'s, resolved when it runs. These arms hold that the
named seams are in it, that a census found by name is in it, that the replay set
never is, and that the conduct rule says a build is BUILT only after it.
"""

from __future__ import annotations

import importlib.util
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]


def _seams():
    spec = importlib.util.spec_from_file_location("seams_661b", REPO / "tools" / "seams.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _all(got):
    return [x for kind in ("files", "named", "shape", "found") for x in got[kind]]


def test_the_named_seams_are_in_the_set():
    got = _seams().select()
    flat = _all(got)
    assert ("tests/rules/test_yield.py::"
            "test_every_site_that_can_stamp_a_run_id_tag_is_declared") in flat
    assert "tests/rules/test_mind_room_seam.py" in got["files"]
    assert [f for f in got["files"] if f.startswith("tests/rules/test_571_")]
    contract = {p.relative_to(REPO).as_posix()
                for p in (REPO / "tests/contract").rglob("test_*.py")}
    assert contract and contract <= set(got["files"])
    assert len(got["shape"]) >= 5
    assert all(i.startswith("tests/test_push_gate.py::") for i in got["shape"])
    assert any("TWO_OF_FOUR" in i for i in got["shape"])


def test_a_census_is_found_by_its_name_and_the_replay_set_never_is():
    got = _seams().select()
    flat = _all(got)
    assert "tests/test_census.py" in got["files"]
    assert any(i.endswith("::test_every_writer_of_the_rows_is_a_guarded_writer") for i in flat)
    assert not [x for x in flat if x.startswith("tests/replay/")]
    #: no id is listed twice, and none sits inside a file taken whole
    assert len(flat) == len(set(flat))
    whole = set(got["files"])
    assert not [i for i in flat if "::" in i and i.split("::", 1)[0] in whole]


def test_every_listed_id_names_a_test_that_exists():
    import ast

    for node_id in [i for i in _all(_seams().select()) if "::" in i]:
        path, name = node_id.split("::", 1)
        tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
        names = {n.name for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert name.split("::")[-1] in names, node_id


def test_make_seams_runs_the_set_and_the_rule_says_when():
    make = (REPO / "Makefile").read_text(encoding="utf-8")
    target = make.split("\nseams:", 1)[1].split("\n\n", 1)[0]
    assert "tools/seams.py" in target and '-m "not replay and not live"' in target
    rule = (REPO / "docs/rules/worker-conduct.md").read_text(encoding="utf-8")
    assert "make seams" in rule and "BUILT" in rule
