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

AND SINCE BRIEF 280 EACH ENTRY CARRIES THE PROPERTY THAT EARNED IT, re-derived
from the run's own output: an id allowlist cannot see a test that KEEPS its id
while acquiring a genuine calendar literal. Every entry's failure must print the
age of a file the test made (`age_s <big number>`), counted PER FILE so one
aged entry cannot exempt its two neighbours. See `AGE_EVIDENCE`.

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


#: ============ BRIEF 280 STEP 7: THE EXEMPTION IS RE-DERIVED, NOT DECLARED ONCE
#:
#: **THE LIST WAS AN EXACT-ID ALLOWLIST AND THE IDS WERE THE WHOLE TEST.** An
#: unknown failing id is a finding and a missing artefact is its own red, so the
#: filter cannot miss a literal in a NEW file. The hole is the mirror: a test
#: that KEEPS its id while acquiring a genuine calendar literal stays inside the
#: list and the gate reads OK. Nothing tied an entry to the PROPERTY that earned
#: it -- an age of a file the test itself made.
#:
#: So each entry carries that property AND the EVIDENCE the run's own output
#: must show for the exemption to stand. The evidence is `age_s <big number>`,
#: and all five print it in the same spelling on purpose: one pattern, not five.
#: Three of the five were made to print it by 280 (measured 2026-10-26 on this
#: box at +30: two already carried the route's `"age_s":2592000.005` through
#: `, r.text`; one printed `assert 503 == 200` alone; one printed two bare
#: floats; one printed "got []"). A property no output names is a property no
#: gate can check, which is how the allowlist came to be checked by id alone.
#:
#: **SIX DIGITS IS THE FLOOR AND IT IS NOT ARBITRARY.** The smallest offset
#: `make test-clock` runs is +30 days = 2,592,000 s, seven digits; six digits is
#: 11.6 days, which is an order of magnitude beyond any age a test's own file
#: can genuinely reach inside a run. So the pattern cannot be satisfied by a
#: real, unshifted age -- and the gate runs ONLY under a shift.
AGE_EVIDENCE = r"age_s\D{0,3}\d{6,}"

#: `{id: (property, evidence regex)}`. A dict and not a set: `sorted()`,
#: `len()` and `in` read the same, and the table is what makes the exemption
#: re-derivable instead of asserted.
ARTEFACTS = {
    "tests/contract/test_console_perception_views.py::"
    "test_the_thumbnail_is_served_with_its_size_and_age":
        ("the route ages the thumbnail this test wrote, by its mtime",
         AGE_EVIDENCE),
    "tests/contract/test_console_perception_views.py::"
    "test_the_thumbnail_is_refused_when_it_is_larger_than_the_faces_frame":
        ("the same route, over a frame this test wrote", AGE_EVIDENCE),
    "tests/contract/test_console_perception_views.py::"
    "test_the_bound_falls_back_and_says_so_when_the_faces_feed_is_gone":
        ("the same route's staleness refusal, over a frame this test wrote",
         AGE_EVIDENCE),
    "tests/rules/test_perception_frame_snapshot.py::"
    "test_the_mtime_is_the_freshness_the_route_reads":
        ("the mtime of a file this test wrote, against its own `before`",
         AGE_EVIDENCE),
    "tests/rules/test_perception_part_d_sev.py::"
    "test_an_emitting_describe_writes_its_keyframe_under_tmp_path":
        ("`write_keyframe` prunes by mtime, so the shift deletes the keyframe "
         "the production path just wrote", AGE_EVIDENCE),
}


#: 280 step 7: the one-line-per-failure block `--tb=line` writes, keyed by the
#: FILE it names. `<path>:<lineno>: <message>`, where the path is absolute in a
#: real run and relative in a fixture, so the test file's repo-root spelling is
#: matched as a path SUFFIX and never as a bare basename (four `replay.py`, two
#: `row_keys.py`: a bare name resolves against the wrong one -- CLAUDE.md).
def _tb_lines(log_text: str, path: str) -> list[str]:
    import re

    want = re.compile(r"(?:^|/)" + re.escape(path) + r":\d+: ")
    return [line for line in log_text.splitlines() if want.search(line)]


def _network():
    """`tools/network_failure.py`, loaded by path: this module is itself loaded
    by path (`tests/test_clock_shift.py`) and as a plugin off `PYTHONPATH=tools`,
    so a bare import would resolve in one of those and not the other."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "network_failure", pathlib.Path(__file__).with_name("network_failure.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expected_artefacts(files: list[str] | None = None) -> dict:
    """The artefacts a run over `files` must show, or all of them for None.

    **348: A SPAN RUN EXPECTS ONLY ITS OWN FILES' ARTEFACTS.** `tools/push_gate.sh
    --land` runs the shift over the span's test files alone, and an artefact in a
    file that run never collected cannot fail in it -- so against the whole list
    every span run would read "stale" and the gate would always be red, which is
    the first `make test-clock`'s fault again. The restriction is by the
    artefact's FILE, matched exactly against the run's own paths; a whole-tree
    run (`files` None) keeps all five.
    """
    if files is None:
        return dict(ARTEFACTS)
    want = {f.rstrip("/") for f in files}
    return {k: v for k, v in ARTEFACTS.items() if k.split("::", 1)[0] in want}


def check(log_text: str, files: list[str] | None = None) -> tuple[int, list[str]]:
    """The verdict for one offset's pytest log: (exit code, lines to print).

    `files` is the run's own test files when it was not the whole tree (348);
    only those files' artefacts are then expected.

    OK is "the failures are EXACTLY the artefacts AND each one's exemption was
    re-derived from this run's own output". Anything else is a calendar
    finding, and an artefact that STOPPED failing is a stale list -- an
    allowlist nobody re-derives is how a real regression hides inside an
    expected failure.

    **THE RE-DERIVATION IS COUNTED PER FILE, which is what makes it an
    instrument rather than a search** (280 step 7). Three of the five artefacts
    live in one file, and asking "does this log contain the age pattern
    anywhere" would let one of the three satisfy the exemption for all three.
    So the failing artefacts are grouped by (file, evidence) and the group's
    SIZE is the denominator: three failing artefacts in one file need three
    evidence-bearing `--tb=line` entries in that file. A test that keeps its id
    and acquires a calendar literal fails with a different message, the count
    comes up short, and the group is reported as a finding.
    """
    import re

    expected = expected_artefacts(files)
    failed = {line.split(" ", 1)[1].split(" ")[0].strip()
              for line in log_text.splitlines()
              if line.startswith(("FAILED ", "ERROR "))}
    unexpected = sorted(failed - set(expected))
    missing = sorted(set(expected) - failed)
    #: 647: A TEST THAT DIED ON THE NETWORK IS NOT A CALENDAR FINDING. gates638c2
    #: called the body-wheel test "1 CALENDAR FINDING(S)" at every offset while
    #: its own failure section said `dns error ... Temporary failure in name
    #: resolution`. Each unexpected failure is attributed by its OWN section
    #: (`tools/network_failure.py`), and only those are relabelled; it is still
    #: a non-zero verdict.
    network = set(_network().classify(log_text)[1]) & set(unexpected)
    calendar = [name for name in unexpected if name not in network]
    out = [f"  {name}" for name in calendar]
    if calendar:
        out.append(f"  {len(calendar)} CALENDAR FINDING(S): a literal the "
                   f"clock has walked past")
    if network:
        out += [f"  {name}" for name in sorted(network)]
        out.append(f"  {len(network)} NETWORK FAILURE(S): died on name "
                   f"resolution or an unreachable index, NOT a calendar finding "
                   f"(the failure section carries the evidence)")
    if missing:
        out.append(f"  {len(missing)} artefact(s) no longer fail, so the list "
                   f"in tools/pytest_clock_shift.py is stale:")
        out += [f"    {name}" for name in missing]

    #: ---- the property, re-derived for every artefact that DID fail
    groups: dict[tuple[str, str], list[str]] = {}
    for name in sorted(expected):
        if name not in failed:
            continue
        path = name.split("::", 1)[0]
        groups.setdefault((path, ARTEFACTS[name][1]), []).append(name)
    not_derived = []
    for (path, evidence), names in sorted(groups.items()):
        lines = _tb_lines(log_text, path)
        shown = [line for line in lines if re.search(evidence, line)]
        if len(shown) >= len(names):
            continue
        not_derived.append(
            f"  {len(names) - len(shown)} of {len(names)} artefact(s) in {path} "
            f"did NOT re-derive their exemption: {len(shown)} of the "
            f"{len(lines)} `--tb=line` entries for that file match "
            f"/{evidence}/, the age of a file the test itself made")
        not_derived += [f"    {n}  ({ARTEFACTS[n][0]})" for n in names]
    if not_derived:
        out += not_derived
        out.append("  AN ARTEFACT WITHOUT ITS PROPERTY IS A CALENDAR FINDING: "
                   "the entry is allowed because the reference is a file the "
                   "test made, and this run does not show that. If the log has "
                   "no `--tb=line` block at all, the sweep was run without "
                   "`--tb=line` and NOTHING was re-derived -- that is the "
                   "instrument, not the tree.")

    if not unexpected and not missing and not not_derived:
        scope = ("" if files is None else
                 f" in this run's {len(files)} file(s), of {len(ARTEFACTS)} "
                 f"tree-wide")
        out.append(f"  OK: the {len(expected)} known artefacts{scope}, each with "
                   f"its property re-derived from this run, and nothing else")
    return (1 if unexpected or missing or not_derived else 0), out


def _main() -> int:
    import sys

    #: 348: `--files <test file>...` after the log names a SPAN run's own
    #: files, so only their artefacts are expected. Absent, the run was the
    #: whole tree and all of them are.
    args = sys.argv[1:]
    files = None
    if len(args) > 3 and args[2] == "--files":
        files = args[3:]
        args = args[:2]
    if len(args) != 2 or args[0] != "--check":
        print("usage: pytest_clock_shift.py --check <pytest-log> "
              "[--files <test file>...]", file=sys.stderr)
        return 2
    code, lines = check(pathlib.Path(args[1]).read_text(encoding="utf-8"), files)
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
