"""Task 112 C.10/C.11: `tools/pytest_clock_shift.py`'s verdict.

The plugin itself is exercised by `make test-clock` running whole suites; what is
tested here is `check()`, the thing that turns three pytest logs into a verdict,
because that is the part with an opinion. It is driven BOTH ways:

  * a failure that is not an artefact is a CALENDAR FINDING and exits 1
  * an artefact that stopped failing means the list is STALE and also exits 1

The second half is the one worth having. An allowlist nobody re-derives is how a
real regression hides inside an expected failure, and the artefacts are expected
only because of a property of those tests (they assert the age of a file they
created) that somebody may change.

`tools/` is not importable under `uv run pytest`, so the module is loaded BY PATH
from `parents[1]/tools/`, which also makes a run in a worktree exercise that
worktree's copy.
"""

from __future__ import annotations

import importlib.util
import pathlib

TOOL_PATH = (pathlib.Path(__file__).resolve().parents[1] / "tools"
             / "pytest_clock_shift.py")


def _load() -> object:
    spec = importlib.util.spec_from_file_location("clock_shift_under_test", TOOL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SHIFT = _load()
FINDING = ("tests/rules/test_task35_repair.py::"
           "test_the_unrepaired_store_is_the_defect_this_measures_against")


def _log(*ids: str) -> str:
    return "\n".join(f"FAILED {name} - AssertionError: x" for name in ids) + "\n"


def test_exactly_the_artefacts_is_ok():
    code, lines = SHIFT.check(_log(*sorted(SHIFT.ARTEFACTS)))
    assert code == 0, lines
    assert any("known artefacts and nothing else" in line for line in lines)


def test_an_extra_failure_is_a_calendar_finding():
    code, lines = SHIFT.check(_log(*sorted(SHIFT.ARTEFACTS), FINDING))
    assert code == 1
    assert any(FINDING in line for line in lines)
    assert any("CALENDAR FINDING" in line for line in lines)


def test_an_artefact_that_stopped_failing_makes_the_list_stale():
    """The half that keeps the allowlist honest: if one of those tests is
    rewritten so the shift no longer breaks it, the list has to shrink, and the
    sweep says so instead of quietly allowing a name nothing produces -- the
    reader-with-no-writer fault in an allowlist."""
    kept = sorted(SHIFT.ARTEFACTS)[1:]
    code, lines = SHIFT.check(_log(*kept))
    assert code == 1
    assert any("stale" in line for line in lines)
    assert any(sorted(SHIFT.ARTEFACTS)[0] in line for line in lines)


def test_an_empty_log_is_stale_and_not_ok():
    """A sweep that produced no failures at all is not a pass: every artefact
    stopped failing, which is either a rewrite or a sweep that never ran. The
    first version of `make test-clock` printed NOTHING on a clean `-q` run and
    read exactly like a sweep that never ran, which is why this case is here."""
    code, lines = SHIFT.check("")
    assert code == 1
    assert any("stale" in line for line in lines)


def test_an_error_line_counts_like_a_failure():
    code, _lines = SHIFT.check(
        _log(*sorted(SHIFT.ARTEFACTS))
        + f"ERROR {FINDING} - collection error\n")
    assert code == 1, "an ERROR at collection is not a pass"


def test_the_artefact_list_names_only_tests_that_exist():
    """A name in the list that no longer names a test would sit there for ever
    being allowed. Checked against the files on disk rather than against a
    listing of what failed."""
    for name in SHIFT.ARTEFACTS:
        path, _, test = name.partition("::")
        source = (TOOL_PATH.parents[1] / path)
        assert source.exists(), path
        assert f"def {test}(" in source.read_text(encoding="utf-8"), name


def test_install_shifts_once_and_the_second_call_is_a_no_op():
    """**THE INSTRUMENT'S OWN DEFECT, and the reason `install()` takes its modules
    as parameters.**

    This file loads the plugin BY PATH -- the idiom every `tools/` test here uses,
    since `tools/` is not importable under `uv run pytest` -- which runs the
    module body a second time inside a run that may already have patched the
    clock. The first version captured the already-shifted `time.time` as its
    "real" one and subclassed the already-shifted `datetime`, so the offset
    DOUBLED for everything collected after this file: `make test-clock` at +30
    silently became +60, its artefact list stopped matching, and four unrelated
    tests failed instead of the five artefacts. What caught it was the same
    target's output changing between two runs -- nothing in the output said the
    shift was doubled; it simply looked like different findings, which is how a
    broken instrument reads as a discovery.

    The modules are parameters so this can be driven WITHOUT touching the
    process's clock. A test that patched `time.time` to prove idempotence would
    be the singleton fault in the same breath (`test_playback_gates.py`'s: a
    process-wide singleton a test file touches outlives the file), and under
    `make test-clock` it would also have had to fight the run's own installed
    shift -- which is exactly how the first version of this test failed.
    """
    import datetime as _dt
    import types

    base = 1_000_000.0
    fake_time = types.SimpleNamespace(time=lambda: base)
    fake_dt = types.SimpleNamespace(datetime=_dt.datetime, date=_dt.date,
                                    UTC=_dt.UTC)

    assert SHIFT.install(fake_time, fake_dt, offset_s=10 * 86400.0) is True
    after_one = fake_time.time()
    assert after_one - base == 10 * 86400.0, "the first install did not shift"

    #: The second call finds the sentinel and does nothing. Without the guard it
    #: would wrap the already-wrapped clock and read 20 days.
    assert SHIFT.install(fake_time, fake_dt, offset_s=10 * 86400.0) is False
    assert fake_time.time() == after_one, "the second install shifted again"
    assert getattr(fake_time, SHIFT._SENTINEL) is True

    #: And the shifted `datetime` agrees with the shifted `time`, since a reader
    #: of one and a writer of the other is the crossing this whole task is about.
    assert abs(fake_dt.datetime.now(_dt.UTC).timestamp() - after_one) < 1.0
    assert fake_dt.date.today() == fake_dt.datetime.now(_dt.UTC).date()


def test_a_zero_offset_installs_nothing():
    """`make test` runs without the plugin and `make test-clock` runs it at three
    offsets; a zero offset must be inert rather than a no-op wrapper, so that
    importing the module can never cost the suite a clock."""
    import datetime as _dt
    import types

    fake_time = types.SimpleNamespace(time=lambda: 5.0)
    fake_dt = types.SimpleNamespace(datetime=_dt.datetime, date=_dt.date)
    assert SHIFT.install(fake_time, fake_dt, offset_s=0.0) is False
    assert fake_time.time() == 5.0
    assert not hasattr(fake_time, SHIFT._SENTINEL)


# --------------------------------------------------------------- `--tb=line`

#: A `make test-clock` per-offset log in the shape `--tb=line` really produces,
#: captured from this box on 2026-10-03 (pytest 9.1.1, `addopts`'s `-q` plus the
#: target's own `-q`, so verbosity is -2 and there is NO stats line).
#:
#: THE ADVERSARIAL PART is the third failure: its assertion message contains a
#: literal `FAILED tests/injected.py::test_injected` and an `ERROR ` line.
#: `check()` reads test ids off lines that START with those two words, so a
#: traceback that reproduced an assertion message at column 0 would inject
#: phantom test ids into the verdict and turn a green sweep into a calendar
#: finding -- or, worse, satisfy a missing artefact. pytest indents the
#: continuation lines by six spaces, which is why it does not; this fixture is
#: what keeps that true after a pytest upgrade.
TB_LINE_LOG = """\
........................................................................ [ 99%]
..................                                                       [100%]
=================================== FAILURES ===================================
E   assert 1788000000.0 > 1791331200.0
tests/contract/test_console_perception_views.py:412: assert 1788000000.0 > 1791331200.0
E   AssertionError: thumbnail is 2592000.0 s old
tests/contract/test_console_perception_views.py:466: AssertionError: 2592000.0 s old
E   AssertionError: first line
      second line
      FAILED tests/injected.py::test_injected
      ERROR tests/injected.py::test_injected_error
    assert False
tests/contract/test_console_perception_views.py:501: AssertionError: first line
E   AssertionError: mtime is the freshness
tests/rules/test_perception_frame_snapshot.py:88: AssertionError: mtime is the freshness
E   AssertionError: no keyframe under tmp_path
tests/rules/test_perception_part_d_sev.py:1204: AssertionError: no keyframe
=========================== short test summary info ============================
{summary}
"""


def _tb_line_log(*ids: str) -> str:
    return TB_LINE_LOG.format(summary="\n".join(f"FAILED {name}" for name in ids))


def test_a_tb_line_log_still_reads_as_exactly_the_artefacts():
    """`make test-clock` runs `--tb=line` (legibility only; the gate is green and
    five failures per offset are expected). The flag must not reach the verdict."""
    code, lines = SHIFT.check(_tb_line_log(*sorted(SHIFT.ARTEFACTS)))
    assert code == 0, lines
    assert lines == [f"  OK: the {len(SHIFT.ARTEFACTS)} known artefacts and nothing else"]


def test_a_test_id_quoted_inside_a_traceback_is_not_read_as_a_failure():
    """The injected `FAILED tests/injected.py::test_injected` in the fixture's
    third traceback is indented by pytest and must stay out of the verdict. If
    this ever fails, `--tb=line` has become a parser input and `check()` needs an
    anchor that is not `startswith`."""
    code, lines = SHIFT.check(_tb_line_log(*sorted(SHIFT.ARTEFACTS)))
    assert code == 0
    assert "injected" not in "\n".join(lines)
    assert "tests/injected.py::test_injected" not in "\n".join(lines)


def test_a_real_finding_still_surfaces_through_a_tb_line_log():
    """The other direction: `--tb=line` must not swallow a calendar finding."""
    code, lines = SHIFT.check(_tb_line_log(*sorted(SHIFT.ARTEFACTS), FINDING))
    assert code == 1
    assert any(FINDING in line for line in lines)
    assert any("CALENDAR FINDING" in line for line in lines)


def test_the_path_lineno_lines_tb_line_adds_are_not_test_ids():
    """Driven on the traceback section ALONE, with no summary at all: every line
    `--tb=line` contributes must be invisible to the parser, so the verdict is
    the empty-log verdict (all five artefacts missing) and never a finding."""
    code, lines = SHIFT.check(TB_LINE_LOG.format(summary=""))
    assert code == 1
    joined = "\n".join(lines)
    assert "CALENDAR FINDING" not in joined, \
        "a traceback line was read as a failing test id"
    assert f"{len(SHIFT.ARTEFACTS)} artefact(s) no longer fail" in joined


def test_THE_SHELL_TOOLS_CLOCK_HAS_EXACTLY_ONE_OWNER():
    """**THE LIFT, PINNED, or the twin comes back a third time.**

    `gate_now` was written twice -- `tests/test_push_gate.py` 2026-10-18 after
    five arms went red at every offset, `tests/test_arm_watcher.py` 2026-10-23
    after the same crossing turned the 240 take-ref arm red at -29.998 days --
    with identical bodies and two docstrings. The second exists because the
    first was not reachable from the file that needed it, which is an argument
    a third file can make just as well.

    So the owner is a fixture in `tests/conftest.py` and this counts the
    definitions. **AST, not a grep**: the string `def gate_now` appears in
    prose in this repo's docstrings (including the one above), and a test that
    a comment can turn red is a test nobody keeps.

    `gate_iso` is caught the same way and for the same reason: it carries the
    epoch-arithmetic rule ("never `date -d`, which parses `+15` as a
    TIMEZONE") and a second copy is a second chance to get that wrong.

    **THE NAME `iso` IS DELIBERATELY NOT IN THIS SET, and the reason is the
    first run of this pin**, which named ten offenders: `test_mind_people.py`,
    `test_social_moment.py` and eight more all define a module-level `iso`.
    Every one of them is a FORMATTER over a timestamp its caller passes in,
    with no clock read in it -- a real function with a real subject, and not
    this one. The gate's version reads the shell's clock and adds a delta, so
    it is `gate_iso` and the ten are left alone. Pinning by the bare name
    would have been the subject-mismatch family (results 253 §7.6, shape (c)):
    the right reading of the right name about the wrong question, and
    "fixing" the ten by routing them here would have put a bash clock under
    assertions about SQLite stamps.

    **THE REMEDY IS NAMED IN THE FAILURE**, because a refusal that does not say
    what to do instead is how the next person reaches for a local copy.
    """
    import ast

    tests_dir = pathlib.Path(__file__).resolve().parents[0]
    owned = {"gate_now", "gate_iso"}
    offenders = []
    for path in sorted(tests_dir.rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:  # MODULE LEVEL only: a local is not a second owner
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name in owned:
                offenders.append(f"{path.relative_to(tests_dir.parent)}:"
                                 f"{node.lineno} defines {node.name}")

    assert not offenders, (
        "the shell tools' clock has more than one owner again: "
        f"{offenders}. Take the `gate_now` (or `gate_iso`) FIXTURE from "
        "tests/conftest.py as a test argument instead of defining a local "
        "one -- `--import-mode=importlib` means conftest cannot be imported, "
        "and a fixture parameter is how one owner reaches two files here.")

    #: AND THE OWNER EXISTS, so this cannot pass by everything being deleted.
    #: Read off the conftest by PATH, the way `test_four_gates.py` does, since
    #: `import conftest` is `ModuleNotFoundError` under this import mode.
    conf = ast.parse((tests_dir / "conftest.py").read_text(encoding="utf-8"))
    defined = {n.name for n in conf.body
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert owned <= defined, (
        f"tests/conftest.py no longer defines {sorted(owned - defined)}; "
        "the pin above would then be green over a clock nobody reads")
