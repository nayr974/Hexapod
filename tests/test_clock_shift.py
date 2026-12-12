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
    """**280 STEP 7 ADDED THE SECOND HALF OF "OK".** The ids being exactly the
    allowlist was the whole verdict; it is now the ids AND each entry's
    property re-derived from the run's own output, so the log this arm drives
    carries the `--tb=line` evidence a real sweep writes (`_all_five_aged()`,
    the shape measured on gx10-1 at +30 on 2026-10-26). The ids-only log is
    still driven, by
    `test_280_A_LOG_WITH_NO_TB_BLOCK_RE_DERIVES_NOTHING_AND_SAYS_SO`, where it
    is the instrument's own absence rather than a pass."""
    code, lines = SHIFT.check(_log_with_tb(_all_five_aged(),
                                           sorted(SHIFT.ARTEFACTS)))
    assert code == 0, lines
    assert any("known artefacts" in line for line in lines)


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
    """`make test-clock` runs `--tb=line`. The flag must not reach the verdict
    as a PARSER input -- a `path:lineno:` line is not a test id.

    **280 STEP 7 MADE THAT BLOCK AN INPUT ON PURPOSE**, so this arm now drives
    the real +30 shape (measured on gx10-1, 2026-10-26) rather than the
    2026-10-03 capture below, which predates the age evidence and is kept for
    the injection arm it was written for. The two properties are still
    separate: the tb lines feed the DERIVATION and never the id parser, which
    the next arm pins on the adversarial fixture.
    """
    code, lines = SHIFT.check(_log_with_tb(_all_five_aged(),
                                           sorted(SHIFT.ARTEFACTS)))
    assert code == 0, lines
    assert len(lines) == 1, lines
    assert lines[0].startswith(f"  OK: the {len(SHIFT.ARTEFACTS)} known artefacts")


def test_a_test_id_quoted_inside_a_traceback_is_not_read_as_a_failure():
    """The injected `FAILED tests/injected.py::test_injected` in the fixture's
    third traceback is indented by pytest and must stay out of the verdict. If
    this ever fails, `--tb=line` has become a parser input and `check()` needs an
    anchor that is not `startswith`."""
    code, lines = SHIFT.check(_tb_line_log(*sorted(SHIFT.ARTEFACTS)))
    joined = "\n".join(lines)
    #: **THE ASSERTION IS THE INJECTION'S ABSENCE, NOT THE EXIT CODE** (280
    #: step 7). This 2026-10-03 capture predates the age evidence, so the
    #: verdict is now 1 -- not for a phantom id, which is this arm's subject,
    #: but because an artefact whose property no line shows is a finding. Both
    #: halves are asserted: no injected id anywhere, and the one reason named.
    assert "injected" not in joined, joined
    assert "tests/injected.py::test_injected" not in joined, joined
    assert code == 1, lines
    assert "CALENDAR FINDING(S): a literal the clock has walked past" not in joined, (
        "a traceback line was read as a failing test id", joined)
    assert "did NOT re-derive their exemption" in joined, joined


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


# ================ BRIEF 280 STEP 7: THE EXEMPTION IS RE-DERIVED, NOT ASSERTED
#
# The id allowlist catches a literal in a NEW file (an unknown failing id is a
# finding) and a rewritten artefact (a missing one is its own red). The hole is
# the mirror: a test that KEEPS its id while acquiring a genuine calendar
# literal stays inside the list and the gate reads OK. Nothing tied an entry to
# the property that earned it -- an age of a file the test itself made.

#: A `--tb=line` entry carrying the age, in the spelling all five artefacts
#: print since 280. The paths are the real ones because the re-derivation is
#: keyed per FILE and three of the five share one file.
VIEWS = "tests/contract/test_console_perception_views.py"
SNAPSHOT = "tests/rules/test_perception_frame_snapshot.py"
SEV = "tests/rules/test_perception_part_d_sev.py"


def _aged(path: str, lineno: int) -> str:
    return (f"/home/ryan/b280/wt/{path}:{lineno}: AssertionError: "
            '{"error":{"code":503,"message":"the camera thumbnail is stale",'
            '"detail":{"age_s":2592000.005,"stale_s":30.0}}}')


def _literal(path: str, lineno: int) -> str:
    """The failure a PLANTED CALENDAR LITERAL produces: a date the clock walked
    past, and not one word about a file age."""
    return (f"/home/ryan/b280/wt/{path}:{lineno}: AssertionError: "
            "assert '2026-11-01' > '2026-11-30'")


def _log_with_tb(tb: list[str], ids: list[str]) -> str:
    return ("=================================== FAILURES ====================\n"
            + "\n".join(tb) + "\n"
            + "=========================== short test summary info ============\n"
            + "\n".join(f"FAILED {name}" for name in ids) + "\n")


def _all_five_aged() -> list[str]:
    return [_aged(VIEWS, 1094), _aged(VIEWS, 1121), _aged(VIEWS, 1154),
            f"/home/ryan/b280/wt/{SNAPSHOT}:249: AssertionError: age_s 2592000 "
            "of a file this test just wrote",
            f"/home/ryan/b280/wt/{SEV}:1294: AssertionError: expected one "
            "keyframe under tmp_path, got []; a file written now reads age_s "
            "2592000 to the clock write_keyframe prunes by"]


def pre_280_check(tmp_path) -> object:
    """A COPY of the plugin with step 7's re-derivation reverse-applied.

    The real file is never written (CLAUDE.md: a harness that mutates in place
    and restores can un-write work landed since its snapshot), and the anchors
    are asserted unique before the mutant is written (task 134).
    """
    text = TOOL_PATH.read_text(encoding="utf-8")
    start = "    #: ---- the property, re-derived for every artefact that DID fail\n"
    end = "    if not unexpected and not missing and not not_derived:\n"
    assert text.count(start) == 1, text.count(start)
    assert text.count(end) == 1, text.count(end)
    head, rest = text.split(start, 1)
    _block, tail = rest.split(end, 1)
    out = tmp_path / "pytest_clock_shift_pre280.py"
    out.write_text(head + "    not_derived = []\n" + end + tail,
                   encoding="utf-8")
    #: 647: the check reads its sibling `network_failure.py` by path.
    (tmp_path / "network_failure.py").write_text(
        (TOOL_PATH.parent / "network_failure.py").read_text(encoding="utf-8"),
        encoding="utf-8")
    spec = importlib.util.spec_from_file_location("clock_shift_pre_280", out)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_280_EVERY_ENTRY_CARRIES_ITS_PROPERTY_AND_ITS_EVIDENCE():
    """The table is the fix: an id alone cannot be re-derived."""
    assert len(SHIFT.ARTEFACTS) == 5
    for name, entry in SHIFT.ARTEFACTS.items():
        prop, evidence = entry
        assert len(prop) > 20, (name, prop)
        assert evidence == SHIFT.AGE_EVIDENCE, (name, evidence)
    #: SIX DIGITS IS THE FLOOR: the smallest offset the make target runs is
    #: +30 days = 2,592,000 s, so the pattern cannot be met by a real age.
    import re
    assert re.search(SHIFT.AGE_EVIDENCE, '"age_s":2592000.005')
    assert re.search(SHIFT.AGE_EVIDENCE, "age_s 2592000 of a file")
    assert not re.search(SHIFT.AGE_EVIDENCE, "age_s 4.2 seconds"), (
        "a genuine, unshifted age satisfies the evidence pattern")


def test_280_THE_FIVE_CURRENT_ENTRIES_ARE_DRIVEN_THROUGH_THE_DERIVATION():
    """The brief's own acceptance: the five entries pass the new filter, in the
    shape a real run produces (measured on this box 2026-10-26 at +30)."""
    code, lines = SHIFT.check(_log_with_tb(_all_five_aged(),
                                           sorted(SHIFT.ARTEFACTS)))
    assert code == 0, lines
    assert any("property re-derived from this run" in ln for ln in lines), lines


def test_280_A_LITERAL_PLANTED_IN_AN_ARTEFACT_NAMED_TEST_IS_A_FINDING(tmp_path):
    """**THE HOLE, DRIVEN: the pre-fix check PASSES and the post-fix check REDS.**

    One of the three artefacts in `test_console_perception_views.py` keeps its
    id and fails on a date comparison instead of a file age -- which is exactly
    what acquiring a calendar literal looks like. The id set is unchanged, so
    the id allowlist is satisfied; the per-file COUNT is not (two of three
    entries carry the age).
    """
    tb = [_aged(VIEWS, 1094), _aged(VIEWS, 1121), _literal(VIEWS, 1154)] \
        + _all_five_aged()[3:]
    log = _log_with_tb(tb, sorted(SHIFT.ARTEFACTS))

    pre = pre_280_check(tmp_path)
    pre_code, pre_lines = pre.check(log)
    assert pre_code == 0, (
        "the reverted copy is broken, not lenient -- the pre-fix check must "
        "read this log as a clean sweep", pre_lines)

    code, lines = SHIFT.check(log)
    assert code == 1, lines
    joined = "\n".join(lines)
    assert "1 of 3 artefact(s) in " + VIEWS in joined, joined
    assert "did NOT re-derive their exemption" in joined, joined
    assert "2 of the 3 `--tb=line` entries" in joined, joined
    assert "AN ARTEFACT WITHOUT ITS PROPERTY IS A CALENDAR FINDING" in joined, joined
    #: THE OTHER TWO FILES ARE NOT DRAGGED IN: a finding names its own subject.
    assert SNAPSHOT not in joined, joined
    assert SEV not in joined, joined

    #: AND THE REAL FILE IS UNTOUCHED.
    assert "not_derived.append(" in TOOL_PATH.read_text(encoding="utf-8")


def test_280_ONE_AGED_ENTRY_CANNOT_EXEMPT_THREE_IN_ONE_FILE(tmp_path):
    """**THE COUNT IS THE INSTRUMENT.** Three of the five artefacts live in one
    file, so "does the log contain the pattern anywhere in this file" would let
    one of the three satisfy the exemption for all three -- a denominator read
    as a verdict, which is this repo's oldest fault family."""
    tb = [_aged(VIEWS, 1094), _literal(VIEWS, 1121), _literal(VIEWS, 1154)] \
        + _all_five_aged()[3:]
    code, lines = SHIFT.check(_log_with_tb(tb, sorted(SHIFT.ARTEFACTS)))
    assert code == 1
    joined = "\n".join(lines)
    assert "2 of 3 artefact(s) in " + VIEWS in joined, joined
    assert "1 of the 3 `--tb=line` entries" in joined, joined


def test_280_A_LOG_WITH_NO_TB_BLOCK_RE_DERIVES_NOTHING_AND_SAYS_SO(tmp_path):
    """**AN EMPTY INSTRUMENT MUST NOT EXIT 0** (CLAUDE.md). A sweep run without
    `--tb=line` has no evidence in it at all, so NOTHING can be re-derived --
    and the verdict says the finding is about the instrument, not the tree.
    `make test-clock` always passes `--tb=line`, which is asserted in
    `tests/test_four_gates.py`'s recipe arms and here on the Makefile."""
    code, lines = SHIFT.check(_log(*sorted(SHIFT.ARTEFACTS)))
    assert code == 1, lines
    joined = "\n".join(lines)
    assert "did NOT re-derive their exemption" in joined, joined
    assert "the sweep was run without `--tb=line`" in joined, joined
    #: THE RECIPE STILL CARRIES THE FLAG, so the gate's own input has evidence.
    recipes = (TOOL_PATH.parents[1] / "Makefile").read_text(encoding="utf-8")
    i = recipes.index("\ntest-clock:")
    assert "--tb=line" in recipes[i:recipes.index("\n\n", i)]


# --------------------------- 348: the shift over a LIGHT span's own test files

VIEWS_FILE = "tests/contract/test_console_perception_views.py"


def test_348_A_SPAN_RUN_EXPECTS_ONLY_ITS_OWN_FILES_ARTEFACTS():
    """**A SPAN RUN THAT EXPECTED ALL FIVE WOULD ALWAYS BE RED.** `push_gate.sh
    --land` runs the shift over the span's test files alone, so an artefact in
    a file it never collected cannot fail; against the whole list every span
    run reads "stale". The expectation narrows to the run's files -- exactly,
    so a finding in them is still a finding and their artefacts still owe
    their evidence."""
    views = sorted(n for n in SHIFT.ARTEFACTS if n.startswith(VIEWS_FILE + "::"))
    assert len(views) == 3, views
    tb = [_aged(VIEWS_FILE, 10 + i) for i in range(3)]

    code, lines = SHIFT.check(_log_with_tb(tb, views), ["tests/test_other.py",
                                                        VIEWS_FILE])
    assert code == 0, lines
    assert "OK: the 3 known artefacts in this run's 2 file(s), of 5" in lines[-1]

    #: A RUN OVER A FILE WITH NO ARTEFACT, failing nothing, is OK.
    code, lines = SHIFT.check("", ["tests/test_wait_on.py"])
    assert code == 0, lines
    #: AND A FINDING IN IT IS STILL A FINDING.
    code, lines = SHIFT.check(_log("tests/test_wait_on.py::test_x"),
                              ["tests/test_wait_on.py"])
    assert code == 1, lines
    assert any("CALENDAR FINDING" in ln for ln in lines), lines
    #: AND THE WHOLE-TREE RUN IS UNCHANGED: no files means all five expected.
    code, lines = SHIFT.check("")
    assert code == 1 and any("5 artefact(s) no longer fail" in ln
                             for ln in lines), lines


#: THE REAL SEAM, PLANTED: 345's shape exactly. An instant computed from THIS
#: process's clock -- shifted under the plugin -- is handed to a subprocess
#: that reads the REAL clock. The second arm is the TRAP `873e216e5` found: an
#: instant an hour ahead stays ahead under any shift, so it sits on the same
#: seam and passes shifted and unshifted alike.
PLANTED_SEAM = '''
import subprocess, sys, time

READ = ("import sys, time; "
        "sys.exit(0 if float(sys.argv[1]) <= time.time() else 1)")


def test_a_lapsed_ref_reads_lapsed_in_the_subprocess():
    expiry = time.time() - 60
    lapsed = subprocess.run([sys.executable, "-c", READ, repr(expiry)])
    assert lapsed.returncode == 0, "the subprocess read a lapsed ref as live"


def test_a_live_ref_reads_live_in_the_subprocess():
    expiry = time.time() + 3600
    lapsed = subprocess.run([sys.executable, "-c", READ, repr(expiry)])
    assert lapsed.returncode == 1, "the subprocess read a live ref as lapsed"
'''


def _uv_shim(tmp_path: pathlib.Path) -> pathlib.Path:
    """`$(UV)` for the Makefile, running THIS interpreter: `run pytest ...`
    and `run python ...` are the two forms the `test-clock` recipe uses."""
    import sys

    shim = tmp_path / "uv"
    shim.write_text(
        "#!/bin/sh\n"
        '[ "$1" = run ] && shift\n'
        'p=$1; shift\n'
        'case "$p" in\n'
        f'  pytest) exec "{sys.executable}" -m pytest "$@" ;;\n'
        f'  python) exec "{sys.executable}" "$@" ;;\n'
        "esac\n"
        "exit 97\n")
    shim.chmod(0o755)
    return shim


def test_348_A_REAL_SEAM_IS_GREEN_TO_MAKE_TEST_AND_RED_TO_THE_SPAN_CLOCK_RUN(
        tmp_path):
    """**THE SUBJECT OF THE READING IS A REAL SEAM, NOT THE SHIFT'S INVOCATION.**

    The planted file is 345's defect in miniature. Run plainly -- what a LIGHT
    land ran before 348 -- both arms pass. Run through the REAL `make
    test-clock` recipe narrowed by `CLOCK_TESTS` -- the exact call `push_gate.sh
    --land` makes -- the lapsed-ref arm is a CALENDAR FINDING at every offset.
    The live-ref arm is NOT, and that is asserted too: it sits on the same
    seam and the shift cannot see it, which is the limit 348 does not close.
    """
    import json
    import os
    import subprocess
    import sys

    repo = TOOL_PATH.parents[1]
    planted = tmp_path / "test_planted_seam.py"
    planted.write_text(PLANTED_SEAM)
    #: BRIEF 966, THE LOAD FLAKE'S CAUSE (965's land gate, 12-12): `make
    #: test-clock` runs `tools/clock_arms.py`, whose never-two-runs guard
    #: (`test_shards.wait_for_a_quiet_box`) read the BOX'S REAL process table.
    #: Any pytest outside this gate's tree -- a sibling worktree's run, an
    #: orphaned nested pytest re-parented out of the tree -- made it WAIT 600 s
    #: and REFUSE (exit 4) with no arm launched, so `clk.30.log` was never
    #: written (shard 3 ran 844 s; the read below raised FileNotFoundError).
    #: The guard's own seams are handed instead, as every other arm of it is:
    #: a process table holding only this run, and a fixed MemAvailable so the
    #: shard count is not the box's load either. The gate's own knobs
    #: (`TEST_SHARDS_*`) are dropped so the outer run's choices never reach it.
    quiet = tmp_path / "ps.json"
    quiet.write_text(json.dumps({"self": 1000, "procs": [[1000, 1, ["python3"]]]}))
    meminfo = tmp_path / "meminfo"
    meminfo.write_text(f"MemAvailable: {64 * 1024 * 1024} kB\n")
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTEST_CLOCK_SHIFT_DAYS", "PYTEST_ADDOPTS")
           and not k.startswith("TEST_SHARDS_")}
    env.update({"TEST_SHARDS_PS": str(quiet), "TEST_SHARDS_MEMINFO": str(meminfo),
                "TEST_SHARDS_HOST": "gx10-2"})

    #: PRE-348: the plain run is GREEN, both arms.
    plain = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p",
                            "no:cacheprovider", str(planted)],
                           capture_output=True, text=True, cwd=tmp_path, env=env)
    assert plain.returncode == 0, plain.stdout + plain.stderr
    assert "2 passed" in plain.stdout, plain.stdout

    #: 348: the span clock run is RED, on the lapsed arm only.
    got = subprocess.run(
        ["make", "-s", "-C", str(repo), "test-clock", f"UV={_uv_shim(tmp_path)}",
         f"CLOCK_TESTS={planted}", f"CLOCK_LOG={tmp_path / 'clk'}"],
        capture_output=True, text=True, env=env)
    out = got.stdout + got.stderr
    assert got.returncode != 0, out
    for d in (30, 180, 400):
        log = (tmp_path / f"clk.{d}.log").read_text()
        assert "test_a_lapsed_ref_reads_lapsed_in_the_subprocess" in log, (d, log)
        assert "test_a_live_ref_reads_live_in_the_subprocess" not in log, (d, log)
    #: three offsets and, since 804, the night arm (the same +30-day date at 01:30)
    assert out.count("1 CALENDAR FINDING(S)") == 4, out
    #: AND NOTHING WAS EXPECTED OF A FILE THE RUN DID NOT COLLECT.
    assert "no longer fail" not in out, out


# ====================================================================== 647
#: A TEST THAT DIED ON THE NETWORK IS NOT A CALENDAR FINDING. gates638c2's
#: `make test-clock` called the body-wheel test "1 CALENDAR FINDING(S): a literal
#: the clock has walked past" at every offset; its own failure section, in that
#: run's per-offset log, read (the shape copied from gx10-1's
#: `test-clock.30.log`, the path shortened):
WHEEL = ("tests/body/test_shell_packaging.py::"
         "test_the_tool_cues_pcm_is_inside_the_BUILT_wheel")
WHEEL_DNS_SECTION = [
    "E   AssertionError: Building wheel...",
    "      error: Failed to build `/home/ryan/build/wt/body`",
    "        Caused by: Failed to resolve requirements from `build-system.requires`",
    "        Caused by: Failed to fetch: `https://pypi.org/simple/hatchling/`",
    "        Caused by: dns error",
    "        Caused by: failed to lookup address information: Temporary "
    "failure in name resolution",
    "    assert 2 == 0",
    "/home/ryan/build/wt/tests/body/test_shell_packaging.py:521: "
    "AssertionError: Building wheel...",
]


def test_647_A_TEST_THAT_DIED_ON_DNS_IS_NETWORK_AND_NOT_A_CALENDAR_FINDING():
    log = _log_with_tb(WHEEL_DNS_SECTION + _all_five_aged(),
                       sorted(SHIFT.ARTEFACTS) + [WHEEL])
    code, lines = SHIFT.check(log)
    joined = "\n".join(lines)
    assert code == 1, lines  # still a failure
    assert "CALENDAR FINDING" not in joined, joined
    assert "1 NETWORK FAILURE(S)" in joined, joined
    assert any(WHEEL in line for line in lines), joined


def test_647_A_REAL_FINDING_BESIDE_A_NETWORK_ONE_IS_STILL_A_CALENDAR_FINDING():
    """The relabel is per failure: the dns section names the wheel test's file,
    so it cannot excuse a literal in another file."""
    log = _log_with_tb(WHEEL_DNS_SECTION + _all_five_aged(),
                       sorted(SHIFT.ARTEFACTS) + [WHEEL, FINDING])
    code, lines = SHIFT.check(log)
    joined = "\n".join(lines)
    assert code == 1
    assert "1 CALENDAR FINDING(S)" in joined and "1 NETWORK FAILURE(S)" in joined, joined
    calendar = joined.split("CALENDAR FINDING", 1)[0]
    assert FINDING in calendar and WHEEL not in calendar, joined


def test_647_THE_SAME_FAILURE_WITHOUT_THE_DNS_LINES_IS_A_CALENDAR_FINDING():
    """The control: the label comes from the evidence, not from the test's name."""
    quiet = [ln for ln in WHEEL_DNS_SECTION
             if "dns" not in ln and "name resolution" not in ln and "fetch" not in ln]
    code, lines = SHIFT.check(_log_with_tb(quiet + _all_five_aged(),
                                           sorted(SHIFT.ARTEFACTS) + [WHEEL]))
    joined = "\n".join(lines)
    assert "1 CALENDAR FINDING(S)" in joined and "NETWORK" not in joined, joined
