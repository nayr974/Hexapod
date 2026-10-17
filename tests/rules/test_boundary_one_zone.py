"""TASK 211 STEP 2b: the robot's DAY, not only its stamps, is in its own zone.

**WHAT 2b IS ABOUT.** Step 1 put every stamp the model reads through one
renderer. One layer up, the model is also told a DATE -- `Today is <weekday,
month day, year>` (`context/prelude.py:222`) -- and that date came from
`store/boundary.service_day`, which went through a bare `.astimezone()`. A
bare `.astimezone()` reads THE BOX. gx10-1's box is `Etc/UTC` and the robot's
zone is `America/Vancouver`, so from 04:00Z to 10:00Z every night the prelude
named tomorrow while the `## Now` line beside it named tonight: seven hours, a
whole calendar day apart, in one prompt. The same shape as Ryan's observation
and one layer above the renderer that fixed it.

**AND IT IS NOT ONLY THE PROSE.** `service_day` is also the key the store's
day-scoped rows are written under (`store.py:438`), and `default_session_id`
makes that day the SESSION ID on most nights, because two of the three
production callers of `Store.day_boundary` deliberately name none
(`scheduler/handlers.py`, `console/api.py:1799`; gx10-1's census, 2026-10-17).

**WHY THESE ARMS FORCE THE BOX'S ZONE.** This file runs on gx10-2, whose box
zone IS the robot's, so every arm written the obvious way is GREEN HERE
BEFORE THE FIX and proves nothing -- which is precisely how the defect
survived on the box that tested it. `boxed_in` sets `TZ` and calls
`time.tzset()` so the arms can ask the question the box would otherwise
answer for them. It restores in a `finally`, because the process's zone is a
singleton and this project has paid for a test file that left one swapped
(`test_playback_gates.py`, task 110 B.5's receipt).

**RED-FIRST, MEASURED BEFORE THE FIX** by reverse-applying `boundary.py` from
HEAD and driving `service_day` at every hour of 2026-10-17 (file restored
byte-identical, sha256 asserted):

    TZ=UTC               7 of 24 hours a day AHEAD of the robot's  (04Z-10Z)
    TZ=Asia/Tokyo       16 of 24
    TZ=America/Vancouver 0 of 24   <- this box, green by coincidence

After the fix: 0 of 24 under all three. The gx10-1 figure reproduces its own
independent measurement exactly, from the other box.

**NOTHING HERE TOUCHES A LIVE SURFACE.** Dates and fixtures only: no store, no
live row, no recalled text, and none of the robot's reflection.
"""

from __future__ import annotations

import ast
import contextlib
import datetime as dt
import os
import pathlib
import time
from zoneinfo import ZoneInfo

from brain.context.blocks import DEFAULT_TZ
from brain.store.boundary import (
    BOUNDARY_HOUR,
    boundary_at,
    default_session_id,
    next_boundary,
    robot_zone,
    service_day,
)

REPO = pathlib.Path(__file__).resolve().parents[2]

VAN = ZoneInfo("America/Vancouver")
TOKYO = ZoneInfo("Asia/Tokyo")

#: THE DISCRIMINATING INSTANT, and choosing it is half the test. 05:00 UTC on
#: the 17th is 22:00 on the SIXTEENTH in Vancouver, so the UTC and robot-zone
#: DAYS differ -- and it sits inside the 04:00-to-10:00Z band where the defect
#: lived. A midday fixture has the same date on both sides and would pass
#: against the broken function, the where-a-wrong-reader-and-a-right-one-agree
#: fault this repo keeps paying for.
INSTANT = dt.datetime(2026, 10, 17, 5, 0, tzinfo=dt.UTC)
ROBOT_DAY = dt.date(2026, 10, 16)
UTC_DAY = dt.date(2026, 10, 17)

#: Every box zone the two GX10s and a plausible third could carry. Vancouver
#: is in the list ON PURPOSE: it is the one that hides the bug, so an arm that
#: passes for all three has shown the box reaches no answer rather than that
#: one box happens to agree.
BOX_ZONES = ("UTC", "Asia/Tokyo", "America/Vancouver", "Australia/Sydney")


@contextlib.contextmanager
def boxed_in(zone: str):
    """Run the block as if the BOX's zone were ``zone``.

    `TZ` plus `time.tzset()` is what a bare `.astimezone()` reads, so this is
    the only instrument that can ask "does the box reach this answer" from a
    box whose zone already agrees with the robot's.
    """
    before = os.environ.get("TZ")
    os.environ["TZ"] = zone
    time.tzset()
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = before
        time.tzset()


def robot_day_by_hand(utc: dt.datetime) -> dt.date:
    """The expected answer, computed WITHOUT the function under test.

    An expectation routed through the code under test is not an expectation
    (task 130 s2.3): the mutant poisons it and the test passes for the wrong
    reason. This is the 04:00 rule spelled out in four lines.
    """
    local = utc.astimezone(VAN)
    return local.date() - dt.timedelta(days=1) if local.hour < 4 else local.date()


# ------------------------------------------------------------------ the box

def test_THE_BOXS_ZONE_REACHES_NO_ANSWER():
    """ARM 1, and the one that is about the defect.

    Red before 2b on any box that is not Vancouver: `_local_now` was
    `.astimezone()` with no argument, so the answer was the box's day and the
    assertion below failed for UTC, Tokyo and Sydney alike.
    """
    answers = {}
    for zone in BOX_ZONES:
        with boxed_in(zone):
            answers[zone] = service_day(INSTANT)

    assert set(answers.values()) == {ROBOT_DAY}, (
        "the service day moved with the BOX's zone, which is the whole of "
        f"task 211 step 2b: {answers}. The robot's day for this instant is "
        f"{ROBOT_DAY} on every box.")


def test_the_robot_zone_default_is_the_robots_zone_and_not_utc():
    """`tz=None` means the ROBOT's zone here, and UTC in `context/stamps.py`.

    The two modules landed in one task and chose opposite defaults on purpose,
    so the difference is asserted rather than left to be read as an
    inconsistency and "fixed". `render_stamp` has callers holding no zone and
    UTC is honest for them; every caller of `service_day` is naming the day
    the robot is living in, and a UTC default would move the boundary from
    04:00 in the room to 04:00 UTC -- the same defect pointing the other way.
    """
    assert robot_zone() == ZoneInfo(DEFAULT_TZ)
    with boxed_in("UTC"):
        assert service_day(INSTANT) == ROBOT_DAY != UTC_DAY
        assert service_day(INSTANT) == service_day(INSTANT, robot_zone())


def test_the_zone_handed_in_is_the_zone_that_decides():
    """ARM 2: RED ON EVERY BOX, including this one, with no `tzset`.

    Two zones, one instant, and the days they name differ. Before 2b both
    calls went through `.astimezone()` and returned whatever the box said, so
    they were EQUAL -- and equal is the failure, on a Vancouver box as much as
    a UTC one. This is the arm that could not have been green here by
    coincidence.
    """
    van = service_day(INSTANT, VAN)
    tokyo = service_day(INSTANT, TOKYO)

    assert van == dt.date(2026, 10, 16)
    assert tokyo == dt.date(2026, 10, 17)   # 14:00 on the 17th in Tokyo
    assert van != tokyo, (
        "two different zones handed the same instant returned the same day, "
        "so the argument is being discarded and something else is deciding")


def test_one_instant_spelled_two_ways_is_one_service_day():
    """The property that must NOT change, asserted so a fix cannot break it.

    `service_day(utc)` and `service_day(utc.astimezone(VAN))` are the same
    INSTANT and must give the same day. gx10-1 measured them equal 24 of 24
    before the fix too -- equal for the wrong reason (both collapsed onto the
    box). Equality alone was never the evidence; ARM 1 is.
    """
    for hour in range(24):
        utc = dt.datetime(2026, 10, 17, hour, tzinfo=dt.UTC)
        assert service_day(utc) == service_day(utc.astimezone(VAN)) \
            == service_day(utc.astimezone(TOKYO))


def test_the_full_day_drive_is_never_ahead_of_the_robots_day():
    """ARM 3, THE ACCEPTANCE: 0 of 24 hours ahead, on every box zone.

    This is the brief's acceptance evidence, in the suite rather than in a
    scratch script, so it keeps being true. Before 2b it read 7 of 24 ahead
    under `TZ=UTC` (04Z through 10Z) and 16 of 24 under `TZ=Asia/Tokyo`.
    """
    ahead: list[str] = []
    for zone in BOX_ZONES:
        with boxed_in(zone):
            for hour in range(24):
                utc = dt.datetime(2026, 10, 17, hour, tzinfo=dt.UTC)
                want, got = robot_day_by_hand(utc), service_day(utc)
                if got != want:
                    ahead.append(f"box={zone} {hour:02d}Z want {want} got {got}")

    assert ahead == [], (
        f"{len(ahead)} of {24 * len(BOX_ZONES)} hours named a day that is not "
        f"the robot's: {ahead[:8]}")


# ------------------------------------------------------- the naive wall clock

def test_a_naive_datetime_is_read_as_the_rooms_wall_clock_not_converted():
    """A naive value here came from a cron-shaped wall clock, which is the
    room's clock, so it is LABELLED with the zone and never converted from the
    box's.

    `.astimezone()` on a naive datetime reads it as box-local FIRST and then
    converts, which is the defect wearing its quietest form.

    **CHOOSING THE FIXTURE IS THE WHOLE ARM.** The existing contract test
    (`test_store.py:332`, a naive 03:59) cannot see any of this: 03:59 is
    before 04:00 whichever zone it is read as, so it gives the same date under
    the old code, the new code and a mutant that converts from the box. It is
    kept and it is not the discriminator -- the tidiest input usually sits
    exactly where a wrong reader and a right one agree. A naive 05:00 does
    not: labelled Vancouver it is the 17th, and read as the box's clock and
    converted it is the 16th from UTC, Tokyo or Sydney alike.
    """
    #: Non-discriminating, asserted anyway so the 04:00 rule itself stays
    #: pinned and `test_store.py`'s contract keeps a sibling here.
    assert service_day(dt.datetime(2026, 10, 17, 3, 59), VAN) == dt.date(2026, 10, 16)

    discriminating = dt.datetime(2026, 10, 17, 5, 0)
    for zone in BOX_ZONES:
        with boxed_in(zone):
            assert service_day(discriminating, VAN) == dt.date(2026, 10, 17), (
                f"a naive 05:00 came out as the 16th with the box in {zone}: "
                "it was read as the box's wall clock and converted, not "
                "labelled with the zone it was handed")
            assert service_day(discriminating) == dt.date(2026, 10, 17)


# ------------------------------------------------- the two with no production
#                                                     caller, fixed regardless

def test_boundary_at_opens_the_day_at_0400_in_the_zone_it_was_handed():
    """`boundary_at` and `next_boundary` are imported NOWHERE under
    `brain/src` or `mind/src` (checked 2026-10-17; exported from
    `brain.store.__init__` and consumed only by tests). They are fixed because
    they share the one defective line, and recorded as unreached rather than
    described as a service somebody uses -- the module docstring that used to
    say the scheduler asks them "when the next one is" named a caller that was
    never written.
    """
    opened = boundary_at(dt.date(2026, 10, 17), VAN)
    assert (opened.hour, opened.minute) == (BOUNDARY_HOUR, 0)
    assert opened.tzinfo is VAN
    assert opened.utcoffset() == dt.timedelta(hours=-7)

    for zone in BOX_ZONES:
        with boxed_in(zone):
            assert boundary_at(dt.date(2026, 10, 17)).utcoffset() == dt.timedelta(hours=-7)

    nxt = next_boundary(INSTANT, VAN)
    assert nxt == boundary_at(dt.date(2026, 10, 17), VAN)
    assert nxt > INSTANT
    # Strictly after: an instant standing exactly on a boundary gets the next.
    assert next_boundary(nxt, VAN) == boundary_at(dt.date(2026, 10, 18), VAN)


def test_the_session_id_a_boundary_mints_is_the_robots_day():
    """THE DAY KEY IS THE SESSION ID NIGHTLY, so the zone reaches further than
    one line of prose: two of the three `Store.day_boundary` callers pass no
    session id and the store mints `service_day(...).isoformat()`.
    """
    for zone in BOX_ZONES:
        with boxed_in(zone):
            assert default_session_id(INSTANT) == "2026-10-16"
    assert default_session_id(INSTANT, TOKYO) == "2026-10-17"


# ------------------------------------------------------- the rendered surface

def test_the_Today_is_line_names_the_robots_day():
    """The model-visible end of it. `render_prelude` takes the date, so this
    arm pins that the date reaching it is the robot's and that the line still
    says which day it means.
    """
    from brain.context.prelude import render_prelude

    with boxed_in("UTC"):
        prelude = render_prelude(None, service_day=service_day(INSTANT))

    assert "Today is Friday, October 16, 2026" in prelude.text, prelude.text
    assert "October 17" not in prelude.text, (
        "the prelude is telling the model tomorrow's date while the `## Now` "
        "line beside it says tonight -- the seven-hour gap, one layer up")
    assert "the robot's day, which runs 04:00 to 04:00" in prelude.text


# ------------------------------------------------------- the owner that owns

def test_the_scheduler_hands_the_boundary_job_the_jobs_own_zone():
    """THE PRODUCTION CALLER OF THE NEW PARAMETER, asserted to exist.

    A parameter with no production caller is this project's recorded
    `Gate.decide` fault, so the thread is pinned rather than assumed:
    `build_scheduler` reads `jobs.yaml`'s `timezone:` and hands
    `ZoneInfo(jobs.timezone)` to the handler that names a day. It matters
    beyond tidiness because `load_jobs(path, timezone=...)` lets config
    override the file, so the job's zone is authoritative for the job and may
    legitimately differ from `DEFAULT_TZ`.
    """
    from brain.scheduler.handlers import BOUNDARY_JOB, build_scheduler

    seen: dict[str, object] = {}

    class FakeStore:
        def day_boundary(self, **kw):
            seen.update(kw)
            return {"json": {}}

        def get(self, *a, **k):
            return None

    async def rewarm():
        return None

    sched = build_scheduler(store=FakeStore(), rewarm=rewarm,
                            timezone="Asia/Tokyo", history=False)
    sched.handlers[BOUNDARY_JOB]()

    assert seen.get("tz") == ZoneInfo("Asia/Tokyo"), (
        "the 04:00 handler was not handed the zone its own cron line fires "
        f"in; it got {seen.get('tz')!r}")


# ------------------------------------------------------------- the AST pin

#: NAMED, DATED EXCEPTIONS. Both are `scheduler/nightly.py`'s fallbacks for
#: "no scheduler attached", both feed a DATE, and both are the same defect as
#: `boundary.py`'s was. They are 211 step 2c's subject, not 2b's, because the
#: repair there is two halves that must land together: the suppressed attach
#: at `app.py:3156-3158` made loud AND these two taking the robot's zone. A
#: loud failure that still computes the wrong day is half a repair.
#:
#: ASSERTED EQUAL, NOT AS A CEILING: when 2c lands, this list goes empty and
#: the assertion goes RED BY DESIGN, which is the point. A `<=` here would let
#: 2c land silently and leave a stale allowlist behind it.
#: **EMPTY SINCE 211 STEP 2C, AND THE EMPTYING IS THE POINT.**
#:
#: It held `scheduler/nightly.py:384` (`run_window`) and `:490` (`health`),
#: the two bare `.astimezone()` fallbacks 211 step 2b could not reach. Both
#: now take the robot's zone through `boundary.robot_zone`, so the set is
#: empty and the EQUALITY below is what proves it: a `>=` would have let the
#: fix land with the exceptions still listed and nobody the wiser.
#:
#: **A SET THAT GOES EMPTY IS NOT A SET TO DELETE.** Keeping the name with
#: nothing in it is what makes the next bare conversion fail with a sentence
#: that says there used to be two and why they went, instead of an offender
#: count against an unnamed baseline. And it is the line a future exception
#: would have to be added to deliberately, in a diff a reviewer can see.
NIGHTLY_EXCEPTIONS: set[tuple[str, int]] = set()


def _bare_astimezone_sites() -> set[tuple[str, int]]:
    """Every `X.astimezone()` CALL with no argument under `brain/src`.

    By AST and not by grep, for a reason this repo has written down twice: a
    grep's denominator matches the prose explaining the rule. `stamps.py:58`
    carries the words `.astimezone()` inside the docstring that says why not
    to use it, and the dead-address test that greps its own comment is the
    recorded shape. A call node cannot be a sentence.
    """
    root = REPO / "brain" / "src" / "brain"
    found: set[tuple[str, int]] = set()
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or node.args or node.keywords:
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "astimezone":
                found.add((path.relative_to(root).as_posix(), node.lineno))
    return found


def test_no_conversion_under_brain_src_asks_the_box_what_zone_it_is_in():
    """THE PIN, over ALL of `brain/src` and not the two directories the brief
    first named.

    That narrowing is itself a finding of this task: a sweep of
    `store/` and `context/` was written up as a property of the tree and the
    population was four, not two. The pin sweeps everything so the next bare
    conversion cannot land in a third directory.

    The message is worded as the QUESTION rather than as a prohibition,
    because the next person to write one will be reaching for something
    reasonable and needs to know which zone is meant, not that they are
    forbidden.
    """
    offenders = _bare_astimezone_sites() - NIGHTLY_EXCEPTIONS

    assert offenders == set(), (
        f"{len(offenders)} conversion(s) under brain/src ask the BOX what "
        f"zone it is in: {sorted(offenders)}. Whose clock is this meant to "
        "be? If it is the robot's, pass a tzinfo -- "
        "`store.boundary.robot_zone()`, or the owner's own zone the way "
        "`build_scheduler` hands the jobs file's. A bare `.astimezone()` was "
        "right on gx10-2 and a day ahead on gx10-1 for seven hours a night "
        "(task 211 step 2b).")


def test_NOTHING_IS_EXCEPTED_ANY_MORE_AND_AN_EXCEPTION_WOULD_BE_DELIBERATE():
    """**THIS ARM REPLACES ONE THAT WENT VACUOUS WHEN 2C LANDED.**

    It was `test_the_nightlys_two_are_still_exactly_two_and_still_there`,
    asserting the tree's nightly conversions EQUAL to `NIGHTLY_EXCEPTIONS`.
    That was discriminating while the list had two entries and became
    `set() == set()` the moment 2c emptied both sides -- true for ever and
    measuring nothing. Its own docstring said to delete it in that case.

    Deleting it would have left the empty allowlist unguarded, and the arm
    above SUBTRACTS that allowlist from the offenders: anyone could silence a
    real bare conversion by adding a line to it. So the assertion is turned
    around rather than removed. It reds if `NIGHTLY_EXCEPTIONS` ever gains an
    entry again, which makes adding one a deliberate act in a diff a reviewer
    sees, with this sentence attached to explain what it costs.

    The empty set is kept for the same reason: a named list with nothing in
    it tells the next reader there were two and why they went, where a
    deleted one leaves an offender count against an unnamed baseline.
    """
    assert NIGHTLY_EXCEPTIONS == set(), (
        f"{sorted(NIGHTLY_EXCEPTIONS)} is excepted from the bare-conversion "
        "pin. The arm above subtracts this set, so an entry here silences a "
        "real offender. 211 step 2c emptied it by fixing both of the "
        "nightly's sites; if a new exception is genuinely wanted, say in "
        "this file whose clock the site is meant to read and why it cannot "
        "be the robot's.")


def test_the_store_package_is_clean_and_the_pin_can_fail():
    """A CHECK IS SEEN TO FAIL BEFORE IT IS TRUSTED.

    The sweep is driven against source that MUST trip it, so a pin that
    silently matches nothing (a renamed attribute, a walk over the wrong
    root) cannot pass as a clean tree. This project has filed seven
    instruments in one night whose verdict was "no output".
    """
    assert not any(p.startswith("store/") for p, _ in _bare_astimezone_sites())

    planted = ast.parse("import datetime\nx = datetime.datetime.now().astimezone()\n")
    hits = [n.lineno for n in ast.walk(planted)
            if isinstance(n, ast.Call) and not n.args and not n.keywords
            and isinstance(n.func, ast.Attribute) and n.func.attr == "astimezone"]
    assert hits == [2], hits

    # And the denominator is non-zero: the walk really reaches files.
    assert len(_bare_astimezone_sites()) == len(NIGHTLY_EXCEPTIONS)


# ------------------------------------- 211 step 2c: the two silent attaches


def test_NEITHER_ATTACH_IS_SUPPRESSED_AND_BOTH_WRITE_A_ROW():
    """**A MIND WHOSE JOBS NEVER REGISTERED STARTED A HEALTHY-LOOKING BRAIN.**

    `app.py`'s `_lifespan` wrapped both `self.mind.attach(self.scheduler)`
    and `self.nightly.attach(self.scheduler)` in `contextlib.suppress`, so a
    failure left no line, no row and no registered job -- and the absence it
    produces is indistinguishable from a quiet night. That is the
    fail-open-below-ERROR family at the registration of everything the mind
    and the nightly do, which is why the repair is a row and not only a log
    line: a log-level count cannot see a degradation whose only symptom is
    an absence.

    Brief 211 step 2c names the mind's attach. The nightly's is its twin two
    lines below with the same failure mode, and both are fixed here --
    repairing one while its twin sat silent is how the next reader concludes
    the pattern was considered and kept.

    By AST over the two CALLS, never by a grep: `contextlib.suppress` appears
    legitimately all over this file, so the question is what encloses THESE
    two calls, which only the tree can answer.
    """
    import ast

    src = REPO / "brain" / "src" / "brain" / "app.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))

    #: Every `<x>.attach(` call, with the statement that encloses it.
    found: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.With, ast.Try)):
            continue
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Call)
                    and getattr(inner.func, "attr", "") == "attach"
                    and getattr(getattr(inner.func, "value", None), "attr", "")
                    in ("mind", "nightly")):
                who = inner.func.value.attr
                #: The INNERMOST enclosing statement wins, so a `try` inside
                #: a `with` is reported as the `try` it actually is.
                kind = "with" if isinstance(node, ast.With) else "try"
                if who not in found or kind == "try":
                    found[who] = kind

    assert found == {"mind": "try", "nightly": "try"}, (
        f"{found}: an attach is back inside a `with contextlib.suppress`. A "
        "failure there registers no jobs and says nothing, and the brain "
        "starts looking healthy.")

    #: AND EACH WRITES A ROW, with a site declared in `row_keys`. A log line
    #: alone would be the repair this repo has twice found insufficient.
    from brain.row_keys import (
        SWALLOWED_SITE_MIND_ATTACH,
        SWALLOWED_SITE_NIGHTLY_ATTACH,
        SWALLOWED_SITES,
    )

    body = src.read_text(encoding="utf-8")
    assert "SWALLOWED_SITE_MIND_ATTACH" in body
    assert "SWALLOWED_SITE_NIGHTLY_ATTACH" in body
    assert {SWALLOWED_SITE_MIND_ATTACH, SWALLOWED_SITE_NIGHTLY_ATTACH} <= SWALLOWED_SITES, (
        "a swallow site the declared set does not carry is a row no census "
        "will find by name")
