"""BRIEF 661b (F), 661b-2: `make seams` runs every test that reads the product's source.

The set is `tools/seams.py`'s, FOUND by a search at run time over
`tests/**/test_*.py`, never listed. These arms hold that today's known censuses
are found, that the set 661b-2 listed is a subset of the found one, that a new
file reading src by `ast.parse` is picked up, that the replay set never is, and
that the conduct rule says a build is BUILT only after it.

A red land on a test the selector missed is fixed by widening the selector's
pattern (`tools/seams.py` READS / PATHS / CENSUS_NAME), and an arm goes here that
a file read that way is found.
"""

from __future__ import annotations

import ast
import importlib.util
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
LISTED = REPO / "tests/fixtures/seams_661b/listed_at_661b2.txt"


def _seams():
    spec = importlib.util.spec_from_file_location("seams_661b", REPO / "tools" / "seams.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _all(got):
    return [x for kind in got for x in got[kind]]


def _covered(got) -> set[str]:
    return set(_all(got))


def test_todays_known_censuses_are_found():
    got = _seams().select()
    files = set(got["files"])
    for rel in ("tests/rules/test_613_a_stated_number_is_the_engines.py",
                "tests/rules/test_social_decide_bind.py",
                "tests/rules/test_398_an_inner_directive_is_never_spoken.py",
                "tests/rules/test_yield.py",
                "tests/rules/test_mind_room_seam.py"):
        assert rel in files, rel
    assert [f for f in files if f.startswith("tests/rules/test_571_")]
    #: the contract files that read source are found by what they read, not their dir
    mod = _seams()
    reading = {p.relative_to(REPO).as_posix() for p in (REPO / "tests/contract").rglob("test_*.py")
               if mod.reads(p.read_text(encoding="utf-8"))}
    assert "tests/contract/test_console_api.py" in reading
    assert reading and reading <= files


def test_the_found_set_is_a_superset_of_the_set_661b2_listed():
    """Every file or id the listed set ran is run: a file whole, or an id
    itself or inside a file taken whole. An entry whose file or test has since
    gone is skipped (most must remain)."""
    got = _seams().select()
    covered = _covered(got)
    listed = [line.strip() for line in LISTED.read_text(encoding="utf-8").splitlines()
              if line.strip()]
    assert len(listed) == 122
    alive, missed = 0, []
    for entry in listed:
        path, _, name = entry.partition("::")
        if not (REPO / path).exists():
            continue
        if name:
            tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
            defs = {n.name for n in ast.walk(tree)
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            if name.split("::")[-1] not in defs:
                continue
        alive += 1
        if entry not in covered and path not in covered:
            missed.append(entry)
    assert not missed, missed
    assert alive >= 100, alive


def test_a_new_file_reading_src_by_ast_parse_is_picked_up(tmp_path, monkeypatch):
    """RED-FIRST: on 661b-2's listed selector this file is not in the set (its
    name says neither census nor seam, nor does its test's)."""
    mod = _seams()
    tests = tmp_path / "tests" / "rules"
    tests.mkdir(parents=True)
    (tmp_path / "tests" / "test_push_gate.py").write_text("", encoding="utf-8")
    (tests / "test_new_reader.py").write_text(
        "import ast, pathlib\n"
        "REPO = pathlib.Path(__file__).resolve().parents[2]\n\n"
        "def test_the_moment_holds():\n"
        "    tree = ast.parse((REPO / 'brain/src/brain/social/moment.py').read_text())\n"
        "    assert tree\n", encoding="utf-8")
    (tests / "test_plain.py").write_text("def test_one():\n    assert 1\n", encoding="utf-8")
    monkeypatch.setattr(mod, "REPO", tmp_path)
    monkeypatch.setattr(mod, "TESTS", tmp_path / "tests")
    got = mod.select()
    flat = _all(got)
    assert "tests/rules/test_new_reader.py" in flat
    assert not [x for x in flat if x.startswith("tests/rules/test_plain.py")]


def test_a_census_is_found_by_its_name_and_the_replay_set_never_is():
    got = _seams().select()
    flat = _all(got)
    assert "tests/test_census.py" in got["files"]
    assert not [x for x in flat if x.startswith("tests/replay/")]
    #: no id is listed twice, and none sits inside a file taken whole
    assert len(flat) == len(set(flat))
    whole = set(got["files"])
    assert not [i for i in flat if "::" in i and i.split("::", 1)[0] in whole]


def test_every_selected_id_names_a_test_that_exists():
    for node_id in [i for i in _all(_seams().select()) if "::" in i]:
        path, name = node_id.split("::", 1)
        tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
        names = {n.name for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert name.split("::")[-1] in names, node_id


def test_the_selector_says_it_is_found_and_how_a_miss_is_fixed():
    src = (REPO / "tools/seams.py").read_text(encoding="utf-8")
    assert "FOUND, NOT LISTED" in src and "WIDENING THE PATTERN" in src
    mod = _seams()
    assert not hasattr(mod, "NAMED_IDS") and not hasattr(mod, "NAMED_GLOBS")


def test_make_seams_runs_the_set_and_the_rule_says_when():
    make = (REPO / "Makefile").read_text(encoding="utf-8")
    target = make.split("\nseams:", 1)[1].split("\n\n", 1)[0]
    assert "tools/seams.py --count" in target and '-m "not replay and not live"' in target
    assert "seams: wall" in target
    rule = (REPO / "docs/rules/worker-conduct.md").read_text(encoding="utf-8")
    five = rule.split("\n5. ", 1)[1].split("\n6. ", 1)[0]
    assert "make seams" in five and "BUILT" in five
    assert "found, not listed" in five


def test_gate_tooling_is_never_taken_whole_and_its_shape_ids_still_run():
    """661b-2 ruling (a), (b): a test of a `tools/` gate script is tooling (rule
    6) and runs only by id; `vars(m)` / `dir(m)` takes no file."""
    mod = _seams()
    got = mod.select()
    files = set(got["files"])
    for rel in ("tests/test_push_gate.py", "tests/test_four_gates.py",
                "tests/test_window_receipt.py", "tests/test_receipt_mode.py",
                "tests/test_span_tests.py"):
        assert rel not in files, rel
    assert len(got["shape"]) >= 5
    assert all(i.startswith("tests/test_push_gate.py::") for i in got["shape"])
    assert any("TWO_OF_FOUR" in i for i in got["shape"])
    assert "enumerate" not in mod.READS
    assert not mod.reads("names = dir(row_keys)\n")
