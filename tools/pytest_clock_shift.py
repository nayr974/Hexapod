"""Run the suite as if it were N days from now, to find tests that fail on the
CALENDAR rather than on the code.

    PYTEST_CLOCK_SHIFT_DAYS=30 PYTHONPATH=<this dir> \
        uv run pytest -p pytest_clock_shift

A test that hard-codes a stamp and lets the code under test compare it to the
wall clock passes until the clock walks past it. `tests/rules/test_task35_repair.
py` did exactly that: every prototype stamped 2026-09-13T06:30:00.000Z against
persons_store's 14-day TTL, green for fourteen days and red at 06:30:00Z on the
fourteenth with nothing on disk changed.

    make test-clock            # 30, 180 and 400 days, three whole suites

RUN IT BEFORE ANY PUBLISH THAT TOUCHES A TTL, A LINGER OR A WINDOW, and on a
quiet stretch otherwise. Not per push: it is three whole suites.

NO NEW DEPENDENCY, the `pytest_order_shuffle` rule: stdlib only, loaded with
`-p` off PYTHONPATH, no conftest change and nothing installed.

--------------------------------------------------------------------------
WHAT IT FOUND, AND WHY THREE OFFSETS
--------------------------------------------------------------------------

One offset only probes windows SHORTER THAN THAT OFFSET, which is why the make
target runs three:

  * +30 found `test_console_mind_views.py` seeding a mood series at
    `1788000000.0` (2026-08-29) against `/api/mind/affect?days=30`: 28.8 days
    into a 30-day window, about 29 hours from red on both boxes.
  * +180 found `test_perception_persist.py`'s eight `1_800_000_000.0` wall bases
    against `persons_store`'s 14-day TTL -- due 2027-01-29, four months out --
    and six gaze/relay tests whose rigs ticked the body's consumer with the
    REAL clock while every frame carried the rig's own stamps.
  * +400 found nothing +180 had not.

THE GAZE ONE IS THE CASE FOR RUNNING THIS AT ALL, because those tests were not
merely about to break: they were passing FOR THE WRONG REASON. Their wall base
was 2027-01-15, in the FUTURE, so every frame read as not-yet-stale and the
clock-domain crossing in the rig was invisible. Measured both ways: with the
real-clock tick and a base one day in the PAST, the three tests fail TODAY; with
the future literal they pass. The sign of the gap was doing the work, not its
size, and no amount of waiting would have surfaced it before 2027-01-15.

--------------------------------------------------------------------------
THE ARTEFACT CLASS: FIVE FAILURES AT EVERY OFFSET ARE NOT FINDINGS
--------------------------------------------------------------------------

A test that asserts the age of a file IT CREATED is not calendar-dependent: in
reality the file's mtime and the clock move together, so it passes on any date.
This plugin moves only the clock, so those tests read an age of +N days and
fail. They are artefacts of the instrument and must not be filed as findings:

They are listed by exact test id in `ARTEFACTS` below, and `--check` uses that
list as the verdict: a run is OK when the failures are EXACTLY the artefacts, and
it fails on anything else. It ALSO fails when an artefact stops failing, because
that means the class has changed and the list is stale -- an allowlist nobody
re-derives is how a real regression hides inside an expected failure.

That matters because the first version of `make test-clock` exited 1 on every
run, artefacts and all. A gate that always fails trains the push past it, which
is this repo's own rule about a test that fails on the clock, one level up.

The rule: THIS SWEEP IS SOUND WHERE THE REFERENCE IS A LITERAL and misleading
where the test made the reference itself.

--------------------------------------------------------------------------
WHY THIS IS AN EMPIRICAL SWEEP AND NOT A STATIC ONE
--------------------------------------------------------------------------

A static pass was tried first and produced a WRONG FINDING that reached a
ruling before it was withdrawn (task 112 C.11). It looked for functions taking
an injectable `now` that also call a clock, and flagged
`perception/ingest_head.py`'s `_recompute` and `_issue`. Both are DURATION
conversions: `:988` is `_iso(time.time() - (now - since))`, where `now` is the
injected MONOTONIC clock, so it renders a monotonic age as a wall stamp -- the
only correct way to do that, and the one place in the file where the two clocks
meet, which is exactly why a wall-shifted rig surfaces there without the line
being wrong.

**The predicate a static pass would need is "`time.time()` compared against a
literal or a stored stamp", never "`time.time()` present."** A clock call is not
a fault; a clock call meeting a value the test does not control is. Running the
suite forward answers that question directly and cannot be fooled by the shape
of the expression.

The shift is installed at plugin load, which is BEFORE the test and product
modules are imported, so a module doing `from datetime import datetime` picks up
the shifted class like one doing `import datetime as _dt`. `time.monotonic` is
NOT shifted: it is not a calendar and nothing compares a stored stamp to it.
"""
from __future__ import annotations

import datetime as _dt
import os
import pathlib
import time

DAYS = float(os.environ.get("PYTEST_CLOCK_SHIFT_DAYS", "0") or 0)
_OFFSET = DAYS * 86400.0


#: THE PATCH IS INSTALLED ONCE PER PROCESS, and the guard is not decoration.
#:
#: `tests/test_clock_shift.py` loads this module BY PATH -- the idiom every
#: `tools/` test here uses, because `tools/` is not importable under `uv run
#: pytest` -- which runs this module body a SECOND time inside a run that has
#: already patched the clock. Without the guard the second import captures the
#: already-shifted `time.time` as `_real_time` and subclasses the already-shifted
#: `datetime`, so the offset DOUBLES for everything collected after that file:
#: `make test-clock` at +30 silently became +60, the artefact list stopped
#: matching, and four unrelated tests failed instead. The output changing between
#: two runs of the same target is what caught it (task 112 C.10).
_SENTINEL = "_hexapod_clock_shift_installed"


def install(time_mod=time, datetime_mod=_dt, *, offset_s: float | None = None,
            clock=None) -> bool:
    """Shift `time_mod` and `datetime_mod` by `offset_s`. True if it installed.

    The modules are PARAMETERS so the idempotence guard can be driven by a test
    without touching the process's own clock -- a test that patched `time.time`
    to prove this would be the singleton fault this file exists beside (a
    process-wide singleton a test file touches is swapped and restored by that
    file's own fixture, or it outlives the file).
    """
    shift = _OFFSET if offset_s is None else offset_s
    if not shift or getattr(time_mod, _SENTINEL, False):
        return False
    base = clock or time_mod.time
    real_datetime = datetime_mod.datetime

    class _Shifted(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.fromtimestamp(base() + shift, tz)

        @classmethod
        def utcnow(cls):
            return real_datetime.utcfromtimestamp(base() + shift)

        @classmethod
        def today(cls):
            return real_datetime.fromtimestamp(base() + shift)

    class _ShiftedD(datetime_mod.date):
        @classmethod
        def today(cls):
            return real_datetime.fromtimestamp(base() + shift).date()

    time_mod.time = lambda: base() + shift
    datetime_mod.datetime = _Shifted
    datetime_mod.date = _ShiftedD
    setattr(time_mod, _SENTINEL, True)
    return True


install()


#: The artefact failures, by exact test id. Each asserts the age of a file the
#: test itself created, so the shift moves the clock out from under a reference
#: that would have moved with it in reality.
ARTEFACTS = frozenset({
    "tests/contract/test_console_perception_views.py::"
    "test_the_thumbnail_is_served_with_its_size_and_age",
    "tests/contract/test_console_perception_views.py::"
    "test_the_thumbnail_is_refused_when_it_is_larger_than_the_faces_frame",
    "tests/contract/test_console_perception_views.py::"
    "test_the_bound_falls_back_and_says_so_when_the_faces_feed_is_gone",
    "tests/rules/test_perception_frame_snapshot.py::"
    "test_the_mtime_is_the_freshness_the_route_reads",
    "tests/rules/test_perception_part_d_sev.py::"
    "test_an_emitting_describe_writes_its_keyframe_under_tmp_path",
})


def check(log_text: str) -> tuple[int, list[str]]:
    """The verdict for one offset's pytest log: (exit code, lines to print).

    OK is "the failures are EXACTLY the artefacts". Anything else is a calendar
    finding, and an artefact that STOPPED failing is a stale list -- an
    allowlist nobody re-derives is how a real regression hides inside an
    expected failure.
    """
    failed = {line.split(" ", 1)[1].split(" ")[0].strip()
              for line in log_text.splitlines()
              if line.startswith(("FAILED ", "ERROR "))}
    unexpected = sorted(failed - ARTEFACTS)
    missing = sorted(ARTEFACTS - failed)
    out = [f"  {name}" for name in unexpected]
    if unexpected:
        out.append(f"  {len(unexpected)} CALENDAR FINDING(S): a literal the "
                   f"clock has walked past")
    if missing:
        out.append(f"  {len(missing)} artefact(s) no longer fail, so the list "
                   f"in tools/pytest_clock_shift.py is stale:")
        out += [f"    {name}" for name in missing]
    if not unexpected and not missing:
        out.append(f"  OK: the {len(ARTEFACTS)} known artefacts and nothing else")
    return (1 if unexpected or missing else 0), out


def _main() -> int:
    import sys

    if len(sys.argv) != 3 or sys.argv[1] != "--check":
        print("usage: pytest_clock_shift.py --check <pytest-log>", file=sys.stderr)
        return 2
    code, lines = check(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
    for line in lines:
        print(line)
    return code


def pytest_report_header(config):
    if not _OFFSET:
        return "clock-shift: OFF (PYTEST_CLOCK_SHIFT_DAYS unset or 0)"
    at = _dt.datetime.now(_dt.UTC)
    return (f"clock-shift: +{DAYS:g} day(s); the suite runs as if it were "
            f"{at.isoformat(timespec='seconds')}")


if __name__ == "__main__":
    raise SystemExit(_main())
