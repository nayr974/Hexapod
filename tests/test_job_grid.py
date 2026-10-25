"""TASK 180: `tools/job_grid.py` is driven against KNOWN FIRES before it is trusted.

Three of the grid's fires are already in the record, from three different
sessions and three different instruments, so this file does not get to invent
its own ground truth:

* the briefing's `17 */3` fired at **13:17Z** and **19:17Z** on 2026-10-14
  (results 175: 18 of 18 sources, 86 items; the 19:17Z fill is the audit row
  in `personality.md` section 9);
* the nightly window is **01:45 Vancouver = 08:45Z** (CLAUDE.md, "seven days
  of rows say so");
* `boundary_0400` is **11:00Z**, not 04:00Z, and CLAUDE.md records that
  reading a job's hour off `date -u` was wrong twice before the zone was read.

A helper that agreed with none of those would be a new instrument inventing a
new world. Every clause is also driven RED on a planted input, because a check
that has never been seen to fail is a check that measures nothing.

**AND AN UNREADABLE GRID IS A REFUSAL IN EVERY ARM BELOW.** The direction is
the whole safety property: a parser that skipped what it did not understand
would read a MOVED cron as no cron at all and print CLEAR over it.
"""

from __future__ import annotations

import ast
import datetime as dt
import pathlib
import subprocess
import sys
from zoneinfo import ZoneInfo

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import job_grid as jg  # noqa: E402

VANCOUVER = ZoneInfo("America/Vancouver")


def at(stamp: str) -> dt.datetime:
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def fires(stamp: str, *, ceiling=70.0, margin=jg.DEFAULT_MARGIN_MIN, repo=REPO,
          store=None):
    #: `store` defaults to None and NOT to the live path, so every arm in
    #: this file is hermetic on both boxes (245; see
    #: `test_REPORT_READS_NO_STORE_UNLESS_IT_IS_GIVEN_ONE`).
    rc, lines = jg.report(repo=repo, now=at(stamp), ceiling_min=ceiling,
                          margin_min=margin, store=store)
    return rc, "\n".join(lines)


# --------------------------------------------------------------- known fires


def test_THE_BRIEFING_FIRES_AT_1317Z_1617Z_1917Z_AND_2217Z_as_the_record_says():
    """`17 */3` in `America/Vancouver`, which is UTC-7 today: 06:17, 09:17,
    12:17, 15:17, 18:17 and 21:17 local. Two of those six are in the record as
    fills that happened (13:17Z and 19:17Z), which is what makes this an
    agreement and not a restatement of the code."""
    cron = jg.parse_cron(jg.BRIEFING_CRON)
    seen = []
    #: STARTING FROM THE UTC MIDNIGHT, WHICH IS 17:00 THE PREVIOUS DAY IN THE
    #: ROOM -- so the first fire is 18:17 local, 01:17Z, and the UTC day's
    #: fires are NOT the local day's. The first version of this list was
    #: written as the six fires of the UTC day and the tool refused it; that
    #: wrong expectation is the evidence this walk does something a person
    #: gets wrong, and it is CLAUDE.md's jobs.yaml-zone entry arriving in a
    #: test rather than in a watcher armed at the wrong hour.
    cursor = at("2026-10-14T00:00:00Z")
    for _ in range(8):
        cursor = jg.next_fire(cron, cursor, VANCOUVER, where="briefing")
        seen.append(cursor.strftime("%FT%TZ"))
    assert seen == [
        "2026-10-14T01:17:00Z", "2026-10-14T04:17:00Z", "2026-10-14T07:17:00Z",
        "2026-10-14T10:17:00Z", "2026-10-14T13:17:00Z", "2026-10-14T16:17:00Z",
        "2026-10-14T19:17:00Z", "2026-10-14T22:17:00Z",
    ], seen
    #: The two in the record: results 175's 13:17Z fetch and the 19:17Z fill
    #: that `personality.md` section 9's audit row stands on.
    assert "2026-10-14T13:17:00Z" in seen and "2026-10-14T19:17:00Z" in seen


def test_THE_NIGHTLY_IS_0145_LOCAL_WHICH_IS_0845Z_AND_NOT_0145Z():
    """CLAUDE.md: a watcher armed at 04:00Z would have concluded the nightly
    did not run. The zone is the whole content of this assertion."""
    cron = jg.parse_cron(jg._cron_at(jg.NIGHTLY_WINDOW[0]))
    first = jg.next_fire(cron, at("2026-10-14T20:45:00Z"), VANCOUVER, where="nightly")
    assert first.strftime("%FT%TZ") == "2026-10-15T08:45:00Z"


def test_THE_0400_BOUNDARY_IS_1100Z():
    """results 53:3006 observed `boundary_0400` firing at 11:00:03Z."""
    grid = jg.read_jobs_yaml(REPO / jg.JOBS_YAML)
    boundary = next(j for j in jg.declared_jobs(grid) if j.name == "boundary_0400")
    first = jg.next_fire(jg.parse_cron(boundary.cron), at("2026-10-14T20:45:00Z"),
                         VANCOUVER, where="boundary")
    assert first.strftime("%FT%TZ") == "2026-10-15T11:00:00Z"


def test_THE_BOUNDARYS_MODEL_SPAN_IS_BOTH_WALL_CAPS_because_it_TRIGGERS_the_rewarm():
    """Its own handler is two store writes. It is a MODEL fire because
    `triggers: [prefix_rewarm]`, and the re-warm is one Tier A /tokenize plus
    an 8-token generation -- a reader of the handler alone clears it."""
    grid = jg.read_jobs_yaml(REPO / jg.JOBS_YAML)
    boundary = next(j for j in jg.declared_jobs(grid) if j.name == "boundary_0400")
    assert boundary.model is True
    assert boundary.span_s == 60.0 + 120.0, boundary
    assert "prefix_rewarm" in boundary.why


def test_A_TRIGGERED_JOB_HAS_NO_WINDOW_OF_ITS_OWN():
    """`prefix_rewarm` carries no cron: it fires when the boundary arms it, so
    it is folded into the boundary's span and is not a row of its own. A grid
    that listed it separately would refuse twice for one fire."""
    grid = jg.read_jobs_yaml(REPO / jg.JOBS_YAML)
    assert [j.name for j in jg.declared_jobs(grid)] == ["boundary_0400"]


# ------------------------------------------------------------------ the zone


def test_THE_ZONE_HAS_NO_FALL_BACK_AFTER_2026_03_08_so_no_fire_ever_repeats():
    """British Columbia's permanent DST (tzdata on this host, the premise
    `test_rest_circadian` was corrected for on 2026-10-01). Stated as a
    MEASUREMENT of the host's zone data rather than as a belief, because if it
    ever stops being true the fall-back hour fires some crons twice and this
    file should go red rather than quietly become wrong."""
    offsets = set()
    day = dt.datetime(2026, 3, 9, tzinfo=dt.UTC)
    while day < dt.datetime(2027, 3, 1, tzinfo=dt.UTC):
        offsets.add(day.astimezone(VANCOUVER).utcoffset())
        day += dt.timedelta(days=1)
    assert offsets == {dt.timedelta(hours=-7)}, sorted(str(o) for o in offsets)


def test_A_WALL_MINUTE_THAT_DOES_NOT_EXIST_IS_SKIPPED_not_invented():
    """The spring-forward gap, driven where the zone still has one: on
    2026-03-08 Vancouver jumps 02:00 -> 03:00, so a `30 2 * * *` job has NO
    fire that day and the next one is 2026-03-09.

    **THIS ARM FOUND THE GUARD IT WAS WRITTEN TO CONFIRM.** The first version
    of `next_fire` detected the gap with `candidate.astimezone(zone)`, and an
    aware datetime converted to the zone it is already in RETURNS SELF -- so
    the comparison was a value against itself and the branch could never be
    taken. It returned 10:30Z, the nonexistent 02:30 resolved as PST, an hour
    the scheduler never fires at. The round trip now goes through UTC."""
    cron = jg.parse_cron("30 2 * * *")
    got = jg.next_fire(cron, at("2026-03-07T23:00:00Z"), VANCOUVER, where="gap")
    assert got.astimezone(VANCOUVER).date() == dt.date(2026, 3, 9), got
    #: And the control: the day BEFORE the transition has its 02:30 fire.
    before = jg.next_fire(cron, at("2026-03-06T23:00:00Z"), VANCOUVER, where="gap")
    assert before.astimezone(VANCOUVER).strftime("%F %H:%M") == "2026-03-07 02:30"


# ------------------------------------------------- the refusal, and its shape


def test_THE_WINDOW_IS_THE_RECEIPTS_OWN_CEILING_so_a_longer_one_waits_longer():
    """Brief 180 step 3. Same instant, two ceilings, two verdicts -- which is
    the only way to show the ceiling is read and not a literal."""
    short, _ = fires("2026-10-14T21:30:00Z", ceiling=20.0)
    long_, text = fires("2026-10-14T21:30:00Z", ceiling=70.0)
    assert short == 0
    assert long_ == 95
    assert "briefing_fetch fires at 2026-10-14T22:17:00Z" in text


def test_THE_MARGIN_IS_PART_OF_THE_WINDOW():
    """A fire 5 minutes past the ceiling is still refused, because Tier A
    takes minutes to load and a call into a loading engine is the outage this
    tool exists to prevent, one minute later."""
    with_margin, _ = fires("2026-10-14T21:15:00Z", ceiling=60.0, margin=15.0)
    without, _ = fires("2026-10-14T21:15:00Z", ceiling=60.0, margin=0.0)
    assert (with_margin, without) == (95, 0)


def test_THE_REFUSAL_NAMES_THE_JOB_ITS_FIRE_AND_THE_EARLIEST_CLEAN_START():
    rc, text = fires("2026-10-14T21:30:00Z")
    assert rc == 95
    assert "earliest clean start 2026-10-14T22:25:00Z" in text, text


def test_THE_1826Z_DEFERRAL_gx10_1_TOOK_BY_HAND_IS_WHAT_THE_TOOL_SAYS():
    """The tool's whole justification, replayed. At 18:26Z on 2026-10-14
    gx10-1 was about to start a 58-minute receipt and deferred it by hand to
    clear the 19:17Z fire. The tool refuses at that instant -- and names
    19:25Z, five minutes LATER than the ~19:20Z gx10-1 chose, because the
    summary can still be in flight for 180 s after a 300 s fetch."""
    rc, text = fires("2026-10-14T18:26:00Z")
    assert rc == 95
    assert "briefing_fetch fires at 2026-10-14T19:17:00Z" in text
    assert "earliest clean start 2026-10-14T19:25:00Z" in text, text


def test_THE_EARLIEST_CLEAN_START_CLEARS_THE_NEXT_FIRE_TOO_not_only_the_first():
    """A window that steps past one fire onto another has not cleared. From
    08:00Z the nightly runs to 11:55Z, and a 70-minute window opened there
    would take in the 13:17Z briefing, so the answer is 13:25Z."""
    rc, text = fires("2026-10-15T08:00:00Z")
    assert rc == 95
    assert "earliest clean start 2026-10-15T13:25:00Z" in text, text


def test_A_NON_MODEL_JOB_NEVER_REFUSES():
    """`mind_taste` fires every 15 minutes between 06:00 and 22:00 local, so
    if it counted, no daytime receipt could ever start. It is in the table
    with its reason precisely so that is a decision somebody took."""
    rc, text = fires("2026-10-14T20:45:00Z")
    assert rc == 0
    assert "mind_taste" in text and "[no model]" in text
    assert "no model" in next(row for row in text.splitlines() if "mind_taste" in row)


# ----------------------------------------------------- every clause goes red


@pytest.mark.parametrize("line", [
    "0 4 * *",            # four fields
    "0 4 * * * *",        # six
    "@daily",             # a macro
    "0 4 * * MON",        # a name
    "*/0 4 * * *",        # a zero step
    "99 4 * * *",         # out of range
    "0-99 4 * * *",       # a range out of range
    "5-1 4 * * *",        # an inverted range
    "0 4 ? * *",          # quartz
    "0 4 L * *",          # quartz
    "",                   # nothing at all
])
def test_AN_UNPARSEABLE_CRON_IS_A_REFUSAL_AND_NEVER_A_CLEAR(line):
    with pytest.raises(jg.UnreadableGrid):
        jg.parse_cron(line, where="planted")


@pytest.mark.parametrize("body,why", [
    ("jobs:\n  - name: a\n    cron: \"0 4 * * *\"\n", "no timezone"),
    ("timezone: America/Vancouver\n", "no jobs"),
    ("timezone: America/Vancouver\njobs:\n  - name: a\n    cron:\n      nested: 1\n",
     "a nested value"),
    ("timezone: America/Vancouver\njobs:\n  - name: a\n    this line has no colon\n",
     "a line that is not a mapping"),
    ("timezone: Mars/Olympus\njobs:\n  - name: a\n    cron: \"0 4 * * *\"\n",
     "an unknown zone"),
    ("timezone: America/Vancouver\njobs:\n  - name: a\n    cron: \"0 4 * * *\"\n"
     "    triggers: [nobody]\n", "a trigger the file does not declare"),
])
def test_AN_UNREADABLE_GRID_IS_A_REFUSAL(tmp_path, body, why):
    planted = tmp_path / jg.JOBS_YAML
    planted.parent.mkdir(parents=True, exist_ok=True)
    planted.write_text(body)
    with pytest.raises(jg.UnreadableGrid):
        jg.report(repo=tmp_path, now=at("2026-10-14T20:45:00Z"),
                  ceiling_min=70.0, margin_min=15.0)


def test_THE_READER_TAKES_THE_REAL_FILE_so_the_red_arms_are_not_red_for_free():
    """The control for the six arms above: the real `jobs.yaml` reads."""
    grid = jg.read_jobs_yaml(REPO / jg.JOBS_YAML)
    assert grid["timezone"] == "America/Vancouver"
    assert [j["name"] for j in grid["jobs"]] == ["boundary_0400", "prefix_rewarm"]
    assert grid["jobs"][0]["cron"] == "0 4 * * *"
    assert grid["jobs"][0]["triggers"] == ["prefix_rewarm"]
    assert grid["jobs"][0]["wall_cap_s"] == 60


# ------------------------------------------------------------------ the pins


def test_THE_RUNTIME_TABLE_MATCHES_THE_BRAIN():
    """`jobs.yaml` IS NOT THE GRID -- its own header says so -- so the runtime
    half is a declared table here, and this is the pin that keeps it honest.
    A constant moving in the brain reds this, which is the only reason the
    table is allowed to exist."""
    from brain.integrations import briefing
    from brain.mind_loop import briefing_music, loop
    from brain.scheduler import nightly
    from mind.nightly import WINDOW_END, WINDOW_START, cron_at

    assert jg.BRIEFING_CRON == briefing.FETCH_CRON
    assert jg.BRIEFING_FETCH_CAP_S == briefing.FETCH_WALL_CAP_S
    assert jg.BRIEFING_SUMMARIZE_CAP_S == briefing.SUMMARIZE_WALL_CAP_S
    assert jg.TASTE_CRON == loop.TASTE_CRON
    assert jg.SCROBBLE_CRON == briefing_music.SCROBBLE_CRON
    assert jg.NIGHTLY_WINDOW == (WINDOW_START, WINDOW_END)
    assert jg.NIGHTLY_CAP_MARGIN_S == nightly.WINDOW_CAP_MARGIN_S
    assert jg._cron_at(WINDOW_START) == cron_at(WINDOW_START)
    nightly_row = next(j for j in jg.runtime_jobs() if j.name == "nightly_window")
    assert nightly_row.span_s == 3 * 3600 + nightly.WINDOW_CAP_MARGIN_S


def _cron_bearing_sites() -> set[tuple[str, str]]:
    """Every `JobSpec(... cron=...)` in the brain, by file and `name=` source."""
    out: set[tuple[str, str]] = set()
    for path in sorted((REPO / "brain/src/brain").rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (isinstance(func, ast.Name) and func.id == "JobSpec"):
                continue
            kw = {k.arg: k.value for k in node.keywords}
            if "cron" not in kw or kw["cron"] is None:
                continue
            name = kw.get("name")
            if isinstance(name, ast.Constant):
                spelled = str(name.value)
            elif isinstance(name, ast.Name):
                spelled = name.id
            else:
                spelled = ast.dump(name) if name is not None else "<no name=>"
            out.add((str(path.relative_to(REPO)), spelled))
    return out


def test_EVERY_CRON_BEARING_SPEC_IN_THE_BRAIN_IS_ACCOUNTED_FOR():
    """THE CLAUSE THAT CATCHES THE NEXT ONE. A new scheduled job is a
    decision about whether its handler can reach a model, and a grid that
    silently did not know about it would print CLEAR through its fire -- the
    exact fault that made this helper necessary (the brief said "parse
    jobs.yaml" and the briefing is not in jobs.yaml).

    The equality is against SITES, not against the table's names, because a
    site is what an author adds; `jobs.py:148`'s `cron=raw.get("cron")` is the
    loader reading the file and is excluded by name."""
    assert _cron_bearing_sites() == {
        ("brain/src/brain/integrations/supervisor.py", "briefing_fetch"),
        ("brain/src/brain/mind_loop/briefing_music.py", "SCROBBLE_JOB"),
        ("brain/src/brain/mind_loop/loop.py", "TASTE_JOB"),
        #: THE YAML LOADER, not a job: `jobs.py:146-148` builds a `JobSpec` from
        #: whatever the file says, with `name=name` taken from the row. It is the
        #: file half of this grid and is READ, never declared.
        ("brain/src/brain/scheduler/jobs.py", "name"),
        ("brain/src/brain/scheduler/nightly.py", "WINDOW_JOB"),
    }
    #: And each live one has a row in the table, under the name the brain gives
    #: it (`jobs.py`'s loader is the file half and is read, not declared).
    table = {j.name for j in jg.runtime_jobs()}
    assert table == {"briefing_fetch", "nightly_window", "mind_taste",
                     "mind_music_scrobble"}


def test_THE_HELPER_IS_STDLIB_ONLY_because_it_runs_under_the_system_python():
    """It runs BEFORE the gates, so no `uv run` and no venv: a third-party
    import here is an ImportError at the one moment nothing is watching."""
    tree = ast.parse((REPO / "tools" / "job_grid.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= set(sys.stdlib_module_names), sorted(
        imported - set(sys.stdlib_module_names))


# ------------------------------------------------------- the entry point


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(REPO / "tools" / "job_grid.py"), *args],
                          capture_output=True, text=True)


def test_THE_ENTRY_POINT_IS_DRIVEN_through_all_three_exits():
    clear = run("--window-minutes", "70", "--at", "2026-10-14T20:45:00Z")
    assert clear.returncode == 0, clear.stdout + clear.stderr
    assert clear.stdout.rstrip().endswith("grid: CLEAR")

    refused = run("--window-minutes", "70", "--at", "2026-10-14T21:30:00Z")
    assert refused.returncode == 95, refused.stdout
    assert "grid: REFUSED" in refused.stdout

    usage = run("--at", "2026-10-14T21:30:00Z")
    assert usage.returncode == 2, usage.stdout + usage.stderr

    bad_stamp = run("--window-minutes", "70", "--at", "not-a-stamp")
    assert bad_stamp.returncode == 2, bad_stamp.stdout + bad_stamp.stderr

    #: AND THE UNREADABLE GRID REACHES THE EXIT AS A REFUSAL, not as a traceback
    #: somebody's `|| true` swallows.
    missing = run("--window-minutes", "70", "--repo", "/nonexistent",
                  "--at", "2026-10-14T20:45:00Z")
    assert missing.returncode == 95, missing.stdout + missing.stderr
    assert "unreadable grid" in missing.stdout


def test_THE_READ_IS_PRINTED_WHOLE_so_a_later_reader_sees_why_it_ran_when_it_did():
    """Brief 180 step 4: every job, its cron, its span and whether it can call
    a model -- on a CLEAR as well as a refusal."""
    rc, text = fires("2026-10-14T20:45:00Z")
    assert rc == 0
    for name in ("boundary_0400", "briefing_fetch", "nightly_window", "mind_taste",
                 "mind_music_scrobble"):
        assert name in text, name
    assert "America/Vancouver (UTC-7.00" in text
    assert "5 cron job(s), 3 that can call a model" in text
    assert "receipt window 2026-10-14T20:45:00Z -> 2026-10-14T22:10:00Z" in text


# ===========================================================================
# TASK 187: THE GRID SEES A FIRE ALREADY IN FLIGHT
# ===========================================================================
#
# Everything above this line was written against "is a fire COMING". The tool
# is READ as "is it safe to stop the engine", and the two answers differ for
# exactly as long as a long span is running: `next_fire` is the first fire
# strictly after `now`, each span's end was computed from that next fire
# alone, and a span that began before `now` was therefore in no list.
#
# The numbers gx10-1 drove on 2026-10-15, BEFORE the fix, are the reason the
# arms below exist and are pinned as the before-table in results 187:
#
#     --at 08:30:00Z  rc 95  REFUSED, earliest clean start 11:55:00Z
#     --at 08:50:00Z  rc 0   CLEAR   "next fire nightly_window 2026-10-16"
#     --at 11:50:00Z  rc 0   CLEAR   (five minutes before the nightly ENDS)
#
# 3 h 10 m of every 24, and the only job whose span is long enough for the
# blind interval to matter -- which is also why nothing caught it: a briefing
# is 480 s and a reader would have to ask inside eight minutes of a fire.

#: The nightly's real span today, from the grid itself: `45 1 * * *` in
#: America/Vancouver is 08:45Z, and 11400 s later is 11:55Z. Written out
#: because every arm below is a position relative to those two instants.
NIGHTLY_AT = "2026-10-15T08:45:00Z"
NIGHTLY_UNTIL = "2026-10-15T11:55:00Z"


def test_FIVE_MINUTES_INTO_THE_NIGHTLY_IS_REFUSED_AND_WAS_CLEAR_BEFORE_187():
    """**THE DEFECT, DRIVEN.** 08:50Z is five minutes into the nightly's
    08:45Z-11:55Z span. Before 187 this read `rc 0` and named the nightly's
    NEXT fire, 2026-10-16T08:45:00Z, a day away -- a CLEAR with the engine
    loaded, which is the one answer the tool must never give.

    The arm asserts the refusal NAMES the running job (brief 187 step 2), not
    merely that the exit moved: an exit alone would pass on a tool that
    refused for the wrong reason, and the reason is the whole of what a reader
    at 08:50Z needs."""
    rc, text = fires("2026-10-15T08:50:00Z", ceiling=2.0)
    assert rc == 95, text
    assert f"grid: IN FLIGHT -- nightly_window fired at {NIGHTLY_AT}" in text, text
    assert f"in flight to {NIGHTLY_UNTIL}" in text, text
    assert "CAN BE IN FLIGHT RIGHT NOW" in text, text
    assert f"earliest clean start {NIGHTLY_UNTIL}" in text, text
    #: AND THE DAY-AWAY FIRE IS STILL LISTED, as the thing it is: a coming
    #: fire outside the window. Before 187 it was the ONLY nightly line and
    #: it carried the verdict.
    assert ("grid: next model fire nightly_window at 2026-10-16T08:45:00Z, "
            "model call in flight to 2026-10-16T11:55:00Z (outside the window)") in text


def test_FIVE_MINUTES_BEFORE_THE_NIGHTLY_ENDS_IS_REFUSED_TOO():
    """11:50Z, the other end of the blind interval and the uglier one: the
    span has 5 minutes left, so a receipt started here kills a call that has
    been running for three hours. Before 187 it read CLEAR."""
    rc, text = fires("2026-10-15T11:50:00Z", ceiling=2.0)
    assert rc == 95, text
    assert f"grid: IN FLIGHT -- nightly_window fired at {NIGHTLY_AT}" in text, text
    assert f"earliest clean start {NIGHTLY_UNTIL}" in text, text


def test_THE_0830Z_ARM_IS_REFUSED_BY_THE_COMING_FIRE_and_says_so():
    """The control for the two above, and the arm that already passed before
    187: at 08:30Z the nightly has NOT started, so the refusal is in the
    present tense and there is NO in-flight line at all.

    Both stamps refuse. Only the WORDING tells a reader whether to wait for a
    call to finish or simply not to start one, which is why the arm asserts
    the absence of the other half rather than only the exit."""
    rc, text = fires("2026-10-15T08:30:00Z", ceiling=2.0)
    assert rc == 95, text
    assert "grid: IN FLIGHT" not in text, text
    assert (f"grid: REFUSED -- nightly_window fires at {NIGHTLY_AT} and its "
            f"model call can be in flight to {NIGHTLY_UNTIL}") in text, text
    assert f"earliest clean start {NIGHTLY_UNTIL}" in text, text


def test_1200Z_IS_CLEAR_WITH_NO_IN_FLIGHT_LINE_at_all():
    """Brief 187 step 2's third arm. The nightly ended at 11:55Z and the
    briefing is at 13:17Z, so a 2-minute window at 12:00Z clears -- and the
    previous fire, whose span is over, is NOT listed. A span that cannot clash
    with any window starting at `now` is noise in a header somebody has to
    scan, and a line that always appears teaches a reader to skip it."""
    rc, text = fires("2026-10-15T12:00:00Z", ceiling=2.0)
    assert rc == 0, text
    assert "grid: IN FLIGHT" not in text, text
    assert "grid: CLEAR" in text


def test_NOW_EXACTLY_AT_A_FIRE_IS_COUNTED_ONCE_AND_BY_THE_IN_FLIGHT_HALF():
    """**THE BOUNDARY WHERE BOTH HALVES HAVE A CLAIM**, and the arm the brief
    does not name. `prev_fire` is "at or before `now`" and `next_fire` is
    "strictly after", so at an instant that IS a fire minute exactly one of
    them returns it, and it must be the one that puts the span AHEAD of the
    caller.

    Driven in all three directions, because the interesting failure is not a
    wrong verdict but a DOUBLE COUNT or a GAP of one minute:

      08:44:59Z  the fire is coming      -> one `next model fire` line, today
      08:45:00Z  the fire has started    -> one `IN FLIGHT` line + tomorrow's
      08:45:01Z  still running           -> the same as 08:45:00Z

    The old caller's `after=now - 1 minute` existed to paper over exactly this
    instant: a sixty-second grace guessed against spans of up to 11,400 s."""
    def nightly_lines(stamp):
        #: THE TWO LISTING PREFIXES, EXACTLY. A looser filter ("nightly_window"
        #: anywhere, "IN FLIGHT" anywhere) also matches the REFUSED line, whose
        #: wording carries both -- and it matched it on two of the three stamps
        #: and not the third, so the counts came out 1, 3, 3 and the arm read as
        #: a double count that was not there. A test that counts lines states the
        #: shape of the line it counts.
        _, text = fires(stamp, ceiling=2.0)
        return [row for row in text.splitlines()
                if (row.startswith("grid: IN FLIGHT -- nightly_window")
                    or row.startswith("grid: next model fire nightly_window"))]

    before = nightly_lines("2026-10-15T08:44:59Z")
    assert len(before) == 1, before
    assert before[0].startswith("grid: next model fire nightly_window at "
                                "2026-10-15T08:45:00Z"), before

    for stamp in (NIGHTLY_AT, "2026-10-15T08:45:01Z"):
        rows = nightly_lines(stamp)
        #: EXACTLY TWO, never three: today's run in flight and tomorrow's to
        #: come. A third would be the double count.
        assert len(rows) == 2, (stamp, rows)
        assert rows[0].startswith(f"grid: IN FLIGHT -- nightly_window fired at {NIGHTLY_AT}"), rows
        assert rows[1].startswith("grid: next model fire nightly_window at "
                                  "2026-10-16T08:45:00Z"), rows


def test_THE_SPANS_END_IS_THE_FIRST_CLEAN_INSTANT_to_the_second():
    """`earliest_clean_start` offers the span's end, so that instant had
    better clear. One second before it refuses and at it clears: the half-open
    interval `[at, until)` stated as a pair of readings rather than as a
    comment, because an off-by-one here would make the tool's own advice
    refuse when taken."""
    early, early_text = fires("2026-10-15T11:54:59Z", ceiling=2.0)
    exact, exact_text = fires(NIGHTLY_UNTIL, ceiling=2.0)
    assert early == 95, early_text
    assert exact == 0, exact_text
    assert "grid: IN FLIGHT" in early_text
    assert "grid: IN FLIGHT" not in exact_text


def test_A_SPAN_THAT_CROSSES_MIDNIGHT_IN_THE_ZONE_IS_STILL_IN_FLIGHT():
    """Brief 187 step 2's last edge. No job in the real grid crosses local
    midnight (the nightly is 01:45 to 04:45 local), so this is driven against
    a planted job rather than not driven at all -- the walk back is minute by
    minute in the SCHEDULER'S ZONE, and a reader could reasonably fear it
    stops at the local day boundary.

    23:50 local on the 15th with a 3600 s span runs to 00:50 local on the
    16th. Asked at 00:20 local on the 16th, the previous fire is on the
    PREVIOUS DATE in the zone and the span is in flight."""
    job = jg.GridJob(name="planted_midnight", cron="50 23 * * *", span_s=3600.0,
                     model=True, source="tests/test_job_grid.py", why="the midnight edge")
    now = at("2026-10-16T07:20:00Z")  # 00:20 local on the 16th
    got = jg.model_fires((job,), now=now, zone=VANCOUVER)
    flight = [f for f in got if f.in_flight]
    assert len(flight) == 1, got
    started = flight[0].at.astimezone(VANCOUVER)
    assert started.strftime("%F %H:%M") == "2026-10-15 23:50", started
    assert flight[0].until.astimezone(VANCOUVER).strftime("%F %H:%M") == "2026-10-16 00:50"
    #: AND THE DATES DIFFER, which is the whole point: a walk that stopped at
    #: local midnight would have found nothing and reported CLEAR.
    assert started.date() != now.astimezone(VANCOUVER).date()


def test_PREV_FIRE_SKIPS_A_NONEXISTENT_WALL_MINUTE_WALKING_BACKWARDS():
    """`next_fire`'s DST guard, in the other direction. The 2026-03-08 gap
    (Vancouver jumps 02:00 -> 03:00) means a `30 2 * * *` job has no fire that
    day, so the last fire before the afternoon of the 8th is on the 7th.

    **COPIED WITHOUT ITS ROUND TRIP THIS WOULD BE THE SAME CHECK THAT CANNOT
    FAIL** that 180 found in `next_fire`: `aware.astimezone(same_zone)` returns
    self. A guard that is correct forwards is not thereby correct backwards,
    and the only thing that settles it is driving it at the transition."""
    cron = jg.parse_cron("30 2 * * *")
    got = jg.prev_fire(cron, at("2026-03-08T22:00:00Z"), VANCOUVER, where="gap")
    assert got is not None
    assert got.astimezone(VANCOUVER).strftime("%F %H:%M") == "2026-03-07 02:30", got
    #: THE CONTROL: a day with no gap returns ITS OWN 02:30, so the arm above
    #: is a skip and not a tool that always walks back a day.
    ordinary = jg.prev_fire(cron, at("2026-03-10T22:00:00Z"), VANCOUVER, where="gap")
    assert ordinary.astimezone(VANCOUVER).strftime("%F %H:%M") == "2026-03-10 02:30"


def test_PREV_FIRE_RETURNS_NONE_rather_than_inventing_one():
    """A cron with no fire inside the search bound answers None, and the
    caller treats that as "nothing is running" -- which is the correct
    direction here, unlike `next_fire`, whose silence would be a CLEAR and so
    is a refusal instead. The asymmetry is deliberate and this arm is where it
    is written down: an absent PREVIOUS fire means no span can be in flight;
    an absent NEXT fire means the tool could not see far enough."""
    newyear = jg.parse_cron("0 0 1 1 *")
    assert jg.prev_fire(newyear, at("2026-10-15T12:00:00Z"), VANCOUVER, where="ny") is None
    #: AND ITS MIRROR, the refusal, so the two directions are shown together.
    with pytest.raises(jg.UnreadableGrid) as exc:
        jg.next_fire(newyear, at("2026-10-15T12:00:00Z"), VANCOUVER, where="ny")
    assert f"no fire within {jg.SEARCH_DAYS} days" in str(exc.value)


def test_THE_IN_FLIGHT_LINE_IS_MACHINE_READABLE_for_the_receipts_force_header():
    """The prefix is a contract between two files, not a sentence somebody
    may tidy. Asserted here, at the writer, because a prefix pinned only at
    the reader is pinned nowhere.

    **THE READER NAMED IN THIS DOCSTRING NO LONGER EXISTS, and the arm is
    kept anyway (245, gx10-2, 2026-10-25).** It said `four_gates.sh` lifts
    these lines into its `--force-window` header with
    `sed -n 's/^grid: IN FLIGHT -- //p'`. There is no such sed in
    `four_gates.sh` today: `--force-window` has been ACCEPTED AND IGNORED
    since RYAN-DECISIONS 77 (`four_gates.sh:617`, task 189 removed the
    hold), and the only line the gate lifts by prefix is `KILLED --`
    (`:1055`). What keeps this arm honest is `:1008`, which echoes the WHOLE
    grid block into the receipt, so the prefix is still what a reader of a
    receipt scans for -- a weaker contract than the docstring claimed, and
    the real one."""
    _, text = fires("2026-10-15T08:50:00Z", ceiling=2.0)
    rows = [row for row in text.splitlines() if row.startswith("grid: IN FLIGHT -- ")]
    assert len(rows) == 1, text
    #: The remainder after the prefix is what lands on the forced header line,
    #: so it names the job, its start and its end on its own.
    rest = rows[0][len("grid: IN FLIGHT -- "):]
    assert rest.startswith("nightly_window fired at ")
    assert NIGHTLY_AT in rest and NIGHTLY_UNTIL in rest


def test_THE_KILLED_LINE_NAMES_THE_JOB_AND_ITS_RECOVERY():
    """**189 step 0b: the grid PRINTS and never HOLDS** (RYAN-DECISIONS 77).

    With the hold gone, the only thing the grid can still do for its reader is
    say precisely what the window costs -- and a cost with no recovery beside
    it reads as permanent, which is the reading that made the hold look
    reasonable in the first place. The nightly's recovery is the NEXT NIGHT and
    the briefing's is three hours out; that asymmetry is the whole of why one
    is expensive and the other is not, and it is now in the line rather than in
    an operator's head.

    `KILLED -- ` is the second machine-readable prefix in this file, lifted by
    `four_gates.sh` onto its verdict line, and it is pinned here at the WRITER
    for the same reason the in-flight prefix is: a prefix pinned only at the
    reader is pinned nowhere."""
    _, text = fires("2026-10-15T08:50:00Z", ceiling=2.0)
    rows = [row for row in text.splitlines() if row.startswith("grid: KILLED -- ")]
    assert len(rows) == 1, text
    rest = rows[0][len("grid: KILLED -- "):]
    #: THE JOB, THE SPAN, AND WHAT BRINGS IT BACK -- the three a reader of the
    #: receipt alone needs, with no access to the grid or the conversation.
    assert rest.startswith("nightly_window in flight from "), rest
    assert NIGHTLY_AT in rest and NIGHTLY_UNTIL in rest, rest
    assert "recovers at its next fire 2026-10-16T08:45:00Z" in rest, rest


def test_A_KILLED_LINE_IS_PRINTED_FOR_EVERY_FIRE_THE_WINDOW_TOUCHES():
    """One line per casualty, not one line for the first one found.

    A window wide enough to span an in-flight call AND a coming fire kills
    both, and a verdict naming only the first understates the cost by exactly
    the thing a reader would most want to know. The control is the clear
    window: no casualties, no lines, so an empty list cannot be produced by a
    window that killed something.

    The wording differs by tense on purpose -- `in flight from` for a call that
    was cut off, `fires at` for one that will not happen -- because the two ask
    different things of whoever reads the window's cost afterwards."""
    #: A 190-minute window from inside the nightly. THE EXPECTATION IS THE
    #: MEASURED SET AND NOT THE ONE I FIRST WROTE: this arm was drafted
    #: expecting two casualties (the nightly and the briefing) and the grid
    #: named THREE, because `boundary_0400` fires at 11:00Z inside the same
    #: window. The third is the one that makes the point -- a verdict naming
    #: only what its author remembered to look for is the understatement this
    #: line exists to prevent.
    _, text = fires("2026-10-15T08:50:00Z", ceiling=190.0)
    rows = [row[len("grid: KILLED -- "):] for row in text.splitlines()
            if row.startswith("grid: KILLED -- ")]
    named = sorted(row.split()[0] for row in rows)
    assert named == ["boundary_0400", "briefing_fetch", "nightly_window"], rows
    flight = [row for row in rows if row.startswith("nightly_window")]
    coming = [row for row in rows if row.startswith("briefing_fetch")]
    assert "in flight from" in flight[0] and "fires at" not in flight[0], flight
    assert "fires at" in coming[0] and "in flight from" not in coming[0], coming
    #: and each carries its OWN recovery, which is the asymmetry that matters:
    #: the briefing is back in three hours, the nightly not until tomorrow
    #: night. Both are recoverable, which is exactly why ruling 77 is right
    #: that neither is worth holding a window for -- but they are not
    #: recoverable on the same scale, and only the line says so.
    assert "recovers at its next fire 2026-10-16T08:45:00Z" in flight[0], flight
    assert "recovers at its next fire 2026-10-15T13:17:00Z" in coming[0], coming
    boundary = [row for row in rows if row.startswith("boundary_0400")]
    assert "recovers at its next fire 2026-10-16T11:00:00Z" in boundary[0], boundary

    #: THE CONTROL. A clear window names nothing, so the empty list above is
    #: a property of the window and not of the reader.
    rc, clear = fires(NIGHTLY_UNTIL, ceiling=2.0)
    assert rc == 0 and "grid: KILLED" not in clear, clear


def test_THE_WHOLE_BLIND_INTERVAL_IS_CLOSED_minute_by_minute():
    """**THE DEFECT WAS AN INTERVAL, NOT AN INSTANT**, so the arm is an
    interval too: every ten minutes from the nightly's fire to its end must
    refuse, and the two minutes either side of the span must behave. Three
    stamps would pass on a fix that closed only the ends.

    190 readings, all from the same pure function, so it costs milliseconds;
    the alternative is trusting that two sampled points imply the 188 between
    them, which is the sampling fault this repo pays for in other forms."""
    start = at(NIGHTLY_AT)
    inside = [start + dt.timedelta(minutes=m) for m in range(0, 190)]
    bad = [_iso_min(w) for w in inside if fires(_iso_s(w), ceiling=2.0)[0] != 95]
    assert bad == [], bad
    #: The bookends, in the opposite direction: a minute before the fire is
    #: refused by the COMING fire (not in flight), and the end is clear.
    _, before_text = fires("2026-10-15T08:44:00Z", ceiling=2.0)
    assert "grid: IN FLIGHT" not in before_text
    assert fires(NIGHTLY_UNTIL, ceiling=2.0)[0] == 0


def _iso_s(when: dt.datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_min(when: dt.datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%MZ")


# ------------------------------------------- 245: the completion row closes it


#: The 2026-10-22 shape the brief is written from, as gx10-1 measured it:
#: `nightly_window` fired 08:45:00.000Z and finished 08:46:08.089Z, 68.1 s of
#: an 11,400 s spec cap, and the grid was asked at 10:04Z -- three hours and
#: twenty minutes inside a span that had been over for an hour and eighteen.
N245_FIRED = "2026-10-22T08:45:00.000Z"
N245_ENDED = "2026-10-22T08:46:08.089Z"
N245_ASKED = "2026-10-22T10:04:00Z"


def jobs_store(tmp_path, rows, *, name="jobs-fixture.sqlite3"):
    """A store holding `jobs` and nothing else, in the schema's own columns.

    **NEVER NAMED `hexapod.db`.** gx10-2 has no store and must never have
    one; a fixture that borrowed the name would be the file the rule is
    about. The columns are copied from `brain/src/brain/store/schema.sql`
    (`jobs`, `key TEXT NOT NULL UNIQUE`) so an arm cannot pass against a
    shape the brain does not write.
    """
    import sqlite3

    path = tmp_path / name
    db = sqlite3.connect(path)
    db.execute(
        "create table jobs (id integer primary key, key text not null unique,"
        " ts text not null, updated_at text not null, writer text not null,"
        " schedule text, misfire_policy text, after_guards text,"
        " last_start text, last_end text, last_status text,"
        " running_pid integer, wall_cap_s real)")
    for key, start, end, status in rows:
        db.execute(
            "insert into jobs (key, ts, updated_at, writer, last_start,"
            " last_end, last_status) values (?,?,?,?,?,?,?)",
            (key, "x", "x", "brain.scheduler", start, end, status))
    db.commit()
    db.close()
    return path


def test_THE_20261022_SHAPE_READS_CLEAR_OF_THE_NIGHTLY_AND_NAMES_THE_BRIEFING(tmp_path):
    """Brief 245's acceptance, as the measurement that produced it.

    The pre-fix grid named TWO kills at 10:04Z and only one was real: the
    briefing fires 10:17Z inside the window (true), and the nightly was
    reported in flight to 11:55Z (false -- it had run 68.1 s and finished at
    08:46:08Z). With the completion row read, the nightly is not a casualty
    and is not even listed as in flight, because its span ended before `now`.
    """
    store = jobs_store(tmp_path, [
        ("nightly_window", N245_FIRED, N245_ENDED, "success")])
    _, text = fires(N245_ASKED, store=store)
    killed = [r for r in text.splitlines() if r.startswith("grid: KILLED -- ")]
    assert not any("nightly_window" in r for r in killed), text
    assert any("briefing_fetch" in r for r in killed), text
    assert "nightly_window ran" not in text or "(completed)" in text, text


def test_A_FIRE_WITH_NO_COMPLETION_ROW_STILL_READS_ITS_SPEC_SPAN(tmp_path):
    """187's arm, unchanged by 245.

    A store that holds no row for the job -- a brain that has never run it,
    or a store from before it existed -- leaves the span exactly where the
    spec puts it. The refinement is allowed to shorten a span it has
    evidence about and nothing else.
    """
    store = jobs_store(tmp_path, [("mind_taste", N245_FIRED, N245_ENDED, "success")])
    _, text = fires(N245_ASKED, store=store)
    row = [r for r in text.splitlines() if r.startswith("grid: IN FLIGHT -- ")]
    assert len(row) == 1, text
    assert "nightly_window" in row[0] and "(spec)" in row[0], row
    assert "2026-10-22T11:55:00Z" in row[0], row


def test_A_COMPLETION_OLDER_THAN_THE_FIRE_DOES_NOT_CLOSE_IT(tmp_path):
    """The row is overwritten in place, so a stale `last_end` is the PREVIOUS
    run's and says nothing about this fire. Yesterday's nightly finished at
    08:46Z on the 21st; today's fired at 08:45Z on the 22nd and is still
    running, and a grid that closed the span on yesterday's stamp would
    declare a running model call finished -- the opposite fault to 245's, and
    the dangerous direction, since 245's only costs a reader a false line
    while this one would take an outage over a live call.
    """
    store = jobs_store(tmp_path, [
        ("nightly_window", "2026-10-21T08:45:00.000Z",
         "2026-10-21T08:46:08.089Z", "success")])
    _, text = fires(N245_ASKED, store=store)
    row = [r for r in text.splitlines() if r.startswith("grid: IN FLIGHT -- ")]
    assert len(row) == 1 and "(spec)" in row[0], text
    assert "2026-10-22T11:55:00Z" in row[0], row


def test_A_RUNNING_ROW_CARRIES_THE_PREVIOUS_RUNS_END_AND_SO_CANNOT_CLOSE_IT(tmp_path):
    """`last_status` is one of seven (`ledger.py:48-80`) and `running` is the
    only non-terminal one. A job still running carries the previous run's
    `last_end`, so the at-or-after-the-fire test already refuses it -- but
    that is load-bearing enough to be driven rather than reasoned about.
    """
    store = jobs_store(tmp_path, [
        ("nightly_window", N245_FIRED, "2026-10-21T08:46:08.089Z", "running")])
    _, text = fires(N245_ASKED, store=store)
    assert "(spec)" in text and "2026-10-22T11:55:00Z" in text, text


def test_A_COMPLETION_IN_THE_FUTURE_IS_REFUSED_rather_than_extending_a_span(tmp_path):
    """A `last_end` after `now` is a clock disagreement or a bad row. The one
    thing the refinement must never do is LENGTHEN a span: that would be a
    new way to refuse a window that is clean, which is the fault 245 removes
    rather than a new one to add.
    """
    store = jobs_store(tmp_path, [
        ("nightly_window", N245_FIRED, "2026-10-22T23:00:00.000Z", "success")])
    _, text = fires(N245_ASKED, store=store)
    assert "(spec)" in text and "2026-10-22T11:55:00Z" in text, text


@pytest.mark.parametrize("status", ["error", "unavailable", "held", "skipped",
                                    "misfire", "success"])
def test_EVERY_TERMINAL_STATUS_CLOSES_THE_SPAN_because_the_call_is_over(status, tmp_path):
    """`last_status` is deliberately NOT consulted. The grid's question is
    whether a model call is still in flight, and a job that ended with
    `error` or `unavailable` is as finished as one that ended with `success`.
    Holding the span open over a failed job for the rest of its cap would be
    245's own false refusal wearing a different word.

    `held` and `skipped` move `last_end` without moving `last_start`
    (`ledger.py:56-57`); they are in this sweep because nothing ran at all
    under them, which is the clearest case for closing.
    """
    store = jobs_store(tmp_path, [
        ("nightly_window", N245_FIRED, N245_ENDED, status)])
    _, text = fires(N245_ASKED, store=store)
    killed = [r for r in text.splitlines() if r.startswith("grid: KILLED -- ")]
    assert not any("nightly_window" in r for r in killed), (status, text)


def test_NO_STORE_IS_NOT_A_REFUSAL_AND_LEAVES_TODAYS_VERDICT(tmp_path):
    """The argued asymmetry. An unreadable GRID is exit 95 (brief 180 step 2)
    because without it the tool cannot say what runs. A missing STORE can
    only cost the refinement, and the refinement can only ever shorten a
    span, so its absence leaves exactly the conservative verdict the tool
    gave before 245. gx10-2 has no store by rule, so this is its normal path
    and not an edge.
    """
    rc, text = fires(N245_ASKED, store=tmp_path / "no-store-here.sqlite3")
    assert "not present -- every span is its spec" in text, text
    assert rc != 95 or "unreadable grid" not in text, text
    assert "(spec)" in text, text


def test_REPORT_READS_NO_STORE_UNLESS_IT_IS_GIVEN_ONE():
    """**The live default lives in `main`, not in `report`.** If `report`
    defaulted to `~/.local/share/hexapod/hexapod.db`, every arm in this file
    would read whatever rows the box happens to hold and the suite would pass
    or fail by which box ran it -- 269 step 7's fault exactly (a contract test
    must not depend on which producers a box happens to run). Pinned at the
    writer, because the two boxes differ precisely here: gx10-1 has a store
    and gx10-2 must never have one.
    """
    _, text = fires(N245_ASKED)
    assert "grid: no store given -- every span is its spec" in text, text
    assert jg.DEFAULT_STORE not in text, text
