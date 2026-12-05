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
    #: 661b: the offset is a CELL read on every call, so the edge arm can move it
    #: at `pytest_collection_finish` without a second install (the guard above).
    cell = [shift]

    class _Shifted(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.fromtimestamp(base() + cell[0], tz)

        @classmethod
        def utcnow(cls):
            return real_datetime.utcfromtimestamp(base() + cell[0])

        @classmethod
        def today(cls):
            return real_datetime.fromtimestamp(base() + cell[0])

    class _ShiftedD(datetime_mod.date):
        @classmethod
        def today(cls):
            return real_datetime.fromtimestamp(base() + cell[0]).date()

    time_mod.time = lambda: base() + cell[0]
    datetime_mod.datetime = _Shifted
    datetime_mod.date = _ShiftedD
    setattr(time_mod, _SENTINEL, True)
    setattr(time_mod, _SENTINEL + "_cell", (cell, base))
    return True


#: installed below, after the night arm's target (804) is defined


#: ============ BRIEF 661b (D): THE EDGE ARM -- a run that steps across 04:00
#:
#: The robot-day turns over at 04:00 local (`brain/store/boundary.py`
#: BOUNDARY_HOUR; `mind.common.DEFAULT_TZ`, America/Vancouver). A test that
#: computes its day at IMPORT and again at RUN time disagrees with itself by one
#: when a turnover falls between the two: `tests/rules/test_535_timers.py`'s
#: module-level `T0`, red on gx10-1 at 04:00 on 2026-11-28 (fixed 71f832ad).
#: A whole-suite shift cannot find that unless the turnover happens to fall in
#: the run, so this arm PUTS it there:
#:
#:   * collection runs at +`PYTEST_CLOCK_SHIFT_DAYS` (30 in `make test-clock`),
#:     as every arm's does;
#:   * at `pytest_collection_finish` -- the instant collection is over, so no
#:     collection time is estimated -- "now" is moved FORWARD to one second
#:     before the next 04:00 local after the shifted collection clock;
#:   * the run then steps across 04:00 one second in, by the real clock.
#:
#: So an import-time day is the robot-day BEFORE the turnover and a run-time day
#: (after the first second) the one after: exactly the incident. It is NARROWED
#: to the files `edge_select` finds, not the suite: a test that does not touch a
#: day cannot meet this.
EDGE_ENV = "PYTEST_CLOCK_EDGE"
EDGE_TZ = "America/Vancouver"
EDGE_HOUR = 4
EDGE_BEFORE_S = 1.0
#: What the selector looks for in a test file, resolved when the arm runs: the
#: day helpers the code has (`service_day`, `robot_day`, `day_bounds`,
#: `boundary_at`, `next_boundary`, `BOUNDARY_HOUR`, `local_date`), a test's own
#: robot-day helper (`def _day(`, `timedelta(hours=4)`), and the 04:00 boundary
#: written as a time.
EDGE_PATTERN = (r"\b(service_day|robot_day|day_bounds|boundary_at|next_boundary|"
                r"BOUNDARY_HOUR|local_date)\b|def _day\(|timedelta\(hours=4\)|\b04:00\b")


def edge_target(collected_at: float, *, tz: str = EDGE_TZ, hour: int = EDGE_HOUR,
                before_s: float = EDGE_BEFORE_S) -> float:
    """The epoch `before_s` before the first `hour`:00 local strictly after
    `collected_at`. Built from the calendar date, so a DST day is handled by
    `zoneinfo` (04:00 exists on both of Vancouver's transition days)."""
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz)
    #: `fromtimestamp` and the constructor are not shifted (only `now`,
    #: `utcnow` and `today` are), so this is calendar arithmetic only.
    local = _dt.datetime.fromtimestamp(collected_at, zone)
    day = local.date()
    edge = _dt.datetime(day.year, day.month, day.day, hour, tzinfo=zone)
    if edge.timestamp() <= collected_at:
        nxt = day + _dt.timedelta(days=1)
        edge = _dt.datetime(nxt.year, nxt.month, nxt.day, hour, tzinfo=zone)
    return edge.timestamp() - before_s


#: ============ BRIEF 804: THE NIGHT ARM -- the run held inside local 00:00-04:00
#:
#: 803's `test_a_goal_citing_a_cut_turn...` took its day as the CALENDAR date in
#: America/Vancouver while `goals.his_turns` selects by the NOTE day (04:00 to
#: 04:00, `mind.daynotes.NOTE_DAY_START_HOUR`), so it was red only from local
#: 00:00 to 04:00: green through its own land, a FULL receipt and three shifted
#: arms, caught when the wall clock passed midnight. A whole-day offset keeps
#: the wall clock's hour of day, and the edge arm starts at 03:59:59 and runs
#: only the day-helper files, so no arm sat in that window unless the wall
#: clock did. With `PYTEST_CLOCK_NIGHT=1` the offset is chosen AT INSTALL (before
#: any test or product module is imported) so that "now" is `NIGHT_AT` local on
#: the date `PYTEST_CLOCK_SHIFT_DAYS` ahead; the run then walks forward by the
#: real clock, two and a half hours from the note-day boundary, and each shard
#: says where it ended (`clock-night:`), which the arm requires inside.
NIGHT_ENV = "PYTEST_CLOCK_NIGHT"
NIGHT_AT = (1, 30)


def night_target(at: float, *, tz: str = EDGE_TZ, hm: tuple[int, int] = NIGHT_AT) -> float:
    """The epoch of `hm` local on the local calendar date of `at`."""
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz)
    day = _dt.datetime.fromtimestamp(at, zone).date()
    return _dt.datetime(day.year, day.month, day.day, hm[0], hm[1], tzinfo=zone).timestamp()


if os.environ.get(NIGHT_ENV) and _OFFSET:
    #: 804: the night arm's offset, from the REAL clock (not yet installed)
    _real_now = time.time()
    _OFFSET = night_target(_real_now + _OFFSET) - _real_now
install()


def edge_select(roots: list[str] | None = None, *, repo: pathlib.Path | None = None) -> list[str]:
    """The test files the edge arm runs: every `test_*.py` under `roots`
    (default `tests/`) whose text matches `EDGE_PATTERN`, repo-relative and
    sorted. A root that is a file is kept only if it matches."""
    import re

    repo = repo or pathlib.Path(__file__).resolve().parents[1]
    want = re.compile(EDGE_PATTERN)
    found: set[str] = set()
    for root in roots or ["tests/"]:
        path = (repo / root) if not pathlib.Path(root).is_absolute() else pathlib.Path(root)
        files = [path] if path.is_file() else sorted(path.rglob("test_*.py"))
        for f in files:
            if f.name.startswith("test_") and f.suffix == ".py" and want.search(
                    f.read_text(encoding="utf-8", errors="replace")):
                found.add(str(f.resolve().relative_to(repo.resolve())))
    return sorted(found)


def pytest_collection_finish(session):
    """661b: the edge arm's move, the instant collection is over."""
    if not os.environ.get(EDGE_ENV) or not _OFFSET:
        return
    cell, base = getattr(time, _SENTINEL + "_cell")
    collected_at = base() + cell[0]
    target = edge_target(collected_at)
    cell[0] = target - base()
    #: Written whatever the verbosity (`make` runs at -q -q), so the log proves
    #: the move was made: `make test-clock-edge` refuses a log without it.
    at = _dt.datetime.fromtimestamp(target, _dt.UTC).isoformat(timespec="seconds")
    line = (f"clock-edge: collected at +{DAYS:g} day(s); now moved +"
            f"{target - collected_at:.0f} s to {at} ({EDGE_BEFORE_S:g} s before "
            f"{EDGE_HOUR:02d}:00 {EDGE_TZ}); the run steps across it")
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(line)


def pytest_terminal_summary(terminalreporter):
    """804: where each night-arm process ENDED, inside the window or not."""
    if not os.environ.get(NIGHT_ENV) or not _OFFSET:
        return
    from zoneinfo import ZoneInfo

    end = _dt.datetime.fromtimestamp(time.time(), ZoneInfo(EDGE_TZ))
    inside = end.hour < EDGE_HOUR
    terminalreporter.write_line(
        f"clock-night: the run ended at {end:%Y-%m-%d %H:%M:%S} {EDGE_TZ}, "
        f"{'inside' if inside else 'OUTSIDE'} 00:00-{EDGE_HOUR:02d}:00 local, where the "
        "calendar date is a day ahead of the note day")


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


def findings(log_text: str) -> list[str]:
    """BRIEF 804: the red ids an arm is red FOR, in log order, each once.

    A DECLARED ARTEFACT is skipped: it fails at every offset by design and was
    the first `FAILED` line of the 06:21Z 798b gate's log, so the land named the
    perception_views thumbnail test as its first red while the arm was red only
    on the gateway race. An artefact whose exemption was not re-derived is
    still red in `check()`'s own verdict lines; this names the tests, so an arm
    red on its artefacts alone names none (the land then says `no_test_id`).
    `tools/push_gate.sh` reads `--findings` for its GATE_END first_red and its
    IMPORTED RED lines."""
    out: list[str] = []
    for line in log_text.splitlines():
        if line.startswith(("FAILED ", "ERROR ")):
            name = line.split(" ", 1)[1].split(" ")[0].strip()
            if name and name not in ARTEFACTS and name not in out:
                out.append(name)
    return out


def _main() -> int:
    import sys

    #: 348: `--files <test file>...` after the log names a SPAN run's own
    #: files, so only their artefacts are expected. Absent, the run was the
    #: whole tree and all of them are.
    args = sys.argv[1:]
    #: 804: `--findings <log>...` prints `FAILED <id>` for each red the arms are
    #: red FOR (declared artefacts skipped), first log first, each id once.
    if args[:1] == ["--findings"]:
        seen: list[str] = []
        for path in args[1:]:
            for name in findings(pathlib.Path(path).read_text(encoding="utf-8",
                                                              errors="replace")):
                if name not in seen:
                    seen.append(name)
                    print(f"FAILED {name}")
        return 0
    #: 661b: `--edge-select [root...]` prints the edge arm's files, one a line,
    #: and the count on stderr.
    if args[:1] == ["--edge-select"]:
        picked = edge_select(args[1:] or None)
        for f in picked:
            print(f)
        print(f"clock-edge: {len(picked)} test file(s) touch a day helper or the "
              f"04:00 boundary", file=sys.stderr)
        return 0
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
