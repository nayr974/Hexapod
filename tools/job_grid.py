#!/usr/bin/env python3
"""THE BRAIN'S JOB GRID, READ BEFORE A RECEIPT TAKES AN ENGINE OUTAGE (task 180).

A four-gate receipt on gx10-1 stops Tier A for about 58 minutes. The brain's
scheduler fires model calls on a published grid, and until this file existed the
receipt consulted NOTHING: twice on 2026-10-14 a fill was nearly killed by the
box's own receipt (the 13:17Z summary finished 94 s before the engine stopped,
by luck; at 18:26Z gx10-1 deferred 176's receipt by hand to clear the 19:17Z
fire; gates176b was placed by hand the same evening to clear 22:17Z). An
operator noticing three times in one day is not a mechanism.

This is not `tools/record_check.py`, whose value is being dull and fast inside
`make lint`. This runs once, before an outage, and REFUSES.

**THE BRIEF SAID "PARSES `jobs.yaml`'S CRON LINES" AND `jobs.yaml` IS NOT THE
GRID.** Its own header says so (`jobs.yaml:22-28`): "Not every job is here ...
`briefing_fetch` is added the same way, next to the integration it consults."
The file declares TWO jobs; the briefing -- the very job the brief was written
for -- is registered at runtime by `integrations/supervisor.py:296` with
`cron=briefing_module.FETCH_CRON`, and the nightly's cron is COMPUTED at
`scheduler/nightly.py:316` from its configured window. A helper that read only
`jobs.yaml` would have printed a confident CLEAR through every briefing fire
in the record: the blind-instrument fault, arriving as the subject's absence.

So the grid here has two halves, and the split is deliberate:

* what `jobs.yaml` DECLARES is PARSED from the file (the timezone, the 04:00
  boundary's cron, the two wall caps). A value this tool could read and did not
  is a value that can drift.
* what the brain registers at RUNTIME is a DECLARED TABLE below, each entry
  naming the module and constant it mirrors -- and
  `tests/test_job_grid.py::test_the_runtime_table_matches_the_brain` imports
  those constants and asserts equality, while
  `test_every_cron_bearing_spec_in_the_brain_is_accounted_for` asserts the
  table covers every `JobSpec` in the tree that carries a cron. A new cron job
  in the brain REDS the suite until somebody decides whether it can call a
  model. That is the pin pattern this repo already uses for `row_keys` and
  `HEALTH_WRITES`; it is the only shape that cannot go quietly stale, because
  the alternative -- importing `brain` from here -- is unavailable: this runs
  before the gates, under the system interpreter, with no `uv run` in the live
  tree (which is itself a small publish, CLAUDE.md).

**STDLIB ONLY, INCLUDING THE YAML.** `yaml` is not in the standard library and
this file must run under `/usr/bin/python3`, so `_read_jobs_yaml` is a STRICT
reader of the exact shape `jobs.yaml` has: a top-level `key: value`, a `jobs:`
list of `- key: value` items with indented continuations, `# comments`, and
flow lists `[a, b]`. It accepts nothing else. Every line it cannot classify
raises `UnreadableGrid`, which is a REFUSAL and never a clear -- a parser that
silently skips what it does not understand would read a moved cron as no cron
at all, which is the convincing zero this repo has paid for a dozen times.

EXIT CODES: 0 CLEAR, 95 REFUSED, 2 usage.

**TASK 187: THE GRID SEES A FIRE ALREADY IN FLIGHT.** As first written this
file answered "is a fire COMING" and was read as "is it safe to stop the
engine", and those are different questions for exactly as long as a long span
is running. `next_fire` is the first fire strictly after `now` and every span's
end was computed from that next fire alone, so a span that began before `now`
was in no list: five minutes into the nightly's 08:45Z to 11:55Z the tool
printed CLEAR, and 3 h 10 m of every 24 read safe with the engine loaded
(driven 2026-10-15, before the fix: `--at 08:30Z` rc 95, `--at 08:50Z` rc 0
naming the NEXT nightly a day away, `--at 11:50Z` rc 0 five minutes before the
nightly ENDS). `prev_fire` is the repair, and the `after=now - 1 minute` the old
caller passed to catch a fire exactly at `now` went with it: a sixty-second
grace guessed against spans of up to 11,400 s, one constant below a margin
derived from a measured nine-minute engine load.


**95 AND NOT THE BRIEF'S 97.** 97 is TAKEN: `tools/four_gates.sh:337-341`
documents it as a census VOID (the clause is on `:339`) and THREE statements
emit it -- `:1274`, `:1287` and `:1456` -- counted 2026-10-25. **The
denominator, because a grep is wider than the subject here:** `grep -c "exit
97"` over that file answers FIVE, and the other two (`:417`, `:557`) are the
string inside the VOID MESSAGE the two census helpers `echo` before returning
non-zero, not an exit. Three is the count of the statement. This cited
`:256` until 2026-10-25, and that was NOT a line that moved: `:256` was already five
lines short of its subject when it was written at e0f94657, where the
`EXIT CODES OF THIS SCRIPT` block began at `:261` and `:256` was mid-paragraph
about the census's own three denominators. Today `:256` is BLANK, which is the
reading that found it. Two different conditions
sharing one code would make a grid refusal indistinguishable from a void in
exactly the place a reader goes looking (a VOID says the measurement cannot be
read; a REFUSAL says the measurement must not be taken yet). 96 is the caller's
stale-pin refusal. 95 is free.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

#: `brain/src/brain/scheduler/jobs.yaml`, relative to the repo root this file
#: derives from its own location (never typed: the two boxes spell `~/Repos`
#: differently, and `check_live.py:25` had therefore never run on gx10-1).
JOBS_YAML = Path("brain/src/brain/scheduler/jobs.yaml")

#: The margin past the receipt's ceiling, in minutes. **IT IS NOT A ROUND
#: NUMBER FOR TIDINESS: Tier A takes MINUTES TO LOAD.** A fire landing just
#: after the ceiling meets an engine that is up as a container and still
#: loading 98.57 GiB of weights (about nine minutes on the record,
#: CLAUDE.md's restart-policy entry), and a model call into a loading engine
#: is `TierUnavailable`, which is the outage this tool exists to prevent
#: arriving one minute later. 15 minutes covers the load with room.
DEFAULT_MARGIN_MIN = 15.0

#: How far ahead a fire is searched for. Every cron in the grid today fires at
#: least daily, so 8 days is slack; a cron that finds nothing inside it (a
#: `29 2 * * *` leap-day line) is a REFUSAL naming the search bound, never a
#: clear -- the same direction as every other failure here.
SEARCH_DAYS = 8


class UnreadableGrid(Exception):
    """The grid could not be read. A refusal, never a clear."""


# ------------------------------------------------------------------ the table


@dataclass(frozen=True)
class GridJob:
    """One scheduled job, and whether its fire can reach a model."""

    name: str
    cron: str
    #: Seconds after the fire during which a model call can still be in
    #: flight. For a job that triggers another, it is BOTH wall caps: the
    #: scheduler fires the trigger on the first job's success
    #: (`scheduler.py:381`), so the model call lands at the end of the chain.
    span_s: float
    model: bool
    #: Where the cron comes from, printed so a reader can check it.
    source: str
    why: str


#: The briefing fetch's cron and caps (`integrations/briefing.py:117`,
#: `FETCH_WALL_CAP_S`, `SUMMARIZE_WALL_CAP_S`). Task 175 moved
#: `FETCH_WALL_CAP_S` from 120 to 300 for reddit's one-request-a-minute-a-host
#: limiter, which is why the span below is 480 s and not 300.
BRIEFING_CRON = "17 */3 * * *"
BRIEFING_FETCH_CAP_S = 300.0
BRIEFING_SUMMARIZE_CAP_S = 180.0

#: The nightly window (`mind/nightly.py:96-97`) and its cap margin
#: (`scheduler/nightly.py:76`). The cron is `cron_at(start)`.
NIGHTLY_WINDOW = ("01:45", "04:45")
NIGHTLY_CAP_MARGIN_S = 600.0

#: `mind_loop/loop.py:154` and `mind_loop/briefing_music.py:78`. Both are
#: EXCLUDED, with their reasons, because an excluded job that is not written
#: down is indistinguishable from a job nobody thought about.
TASTE_CRON = "*/15 6-22 * * *"
SCROBBLE_CRON = "*/10 6-23 * * *"


def runtime_jobs() -> tuple[GridJob, ...]:
    """The jobs the brain registers in code, not in `jobs.yaml`."""
    start, end = NIGHTLY_WINDOW
    return (
        GridJob(
            name="briefing_fetch",
            cron=BRIEFING_CRON,
            span_s=BRIEFING_FETCH_CAP_S + BRIEFING_SUMMARIZE_CAP_S,
            model=True,
            source="integrations/briefing.py FETCH_CRON, registered at "
            "integrations/supervisor.py's briefing_fetch",
            why="the fetch is network and the SUMMARY is the model call, armed "
            "by the fetch's success as a trigger, so the span is both caps",
        ),
        GridJob(
            name="nightly_window",
            cron=_cron_at(start),
            span_s=_window_span_s(start, end) + NIGHTLY_CAP_MARGIN_S,
            model=True,
            source="scheduler/nightly.py window_spec, cron_at(window start)",
            why="the faculties' model calls run the whole window",
        ),
        GridJob(
            name="mind_taste",
            cron=TASTE_CRON,
            span_s=60.0,
            model=False,
            source="mind_loop/loop.py TASTE_CRON, registered at "
            "mind_loop/loop.py's knob_jobs behind BRAIN_MIND_TASTE_VERDICTS",
            why="TASK 300 WIRED THE CLASSIFIER THIS ROW WAS WAITING FOR, AND "
            "THE ANSWER IS STILL `no model` -- FOR A DIFFERENT REASON, WHICH "
            "IS WHY THE ROW IS REWRITTEN RATHER THAN FLIPPED. "
            "`mind_loop/taste_verdict.py`'s VerdictClassifier asks the "
            "DECISION SERVICE (gx10-2's decision-d3-flash unit, "
            "BRAIN_DECISION_URL), not Tier A. This grid's question is "
            "literally `is it safe to stop the engine` -- the vLLM container "
            "whose weights take about nine minutes to load (DEFAULT_MARGIN_MIN "
            "above) -- and a receipt stops that engine and not the decision "
            "unit, so a fire inside the outage costs nothing. Answering "
            "`model=True` here would be true of the WORD and false of the "
            "QUESTION, and the cost is exact: this cron fires every 15 min "
            "from 06:00 to 22:00 local, so no daytime receipt could ever "
            "start on either box. The span is the job's wall cap (60 s, "
            "loop.py knob_jobs). THE DAY A TASTE PATH CALLS TIER A, THIS "
            "FLIPS.",
        ),
        GridJob(
            name="mind_music_scrobble",
            cron=SCROBBLE_CRON,
            span_s=45.0,
            model=False,
            source="mind_loop/briefing_music.py SCROBBLE_CRON",
            why="a Roon HTTP read and store writes; no model",
        ),
    )


# ------------------------------------------------------------- jobs.yaml


def _strip_comment(line: str) -> str:
    """Drop a trailing `#` comment. The file quotes every value that holds
    one, so a `#` outside quotes starts a comment -- asserted by the reader
    below refusing any line it cannot classify after this runs."""
    out: list[str] = []
    quote = ""
    for ch in line:
        if quote:
            out.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out).rstrip()


def _scalar(raw: str) -> object:
    """A YAML scalar in the subset this file uses: a quoted string, a flow
    list, an int, a float, or a bare word."""
    text = raw.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [str(_scalar(part)) for part in inner.split(",")]
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return text


def read_jobs_yaml(path: Path) -> dict:
    """`jobs.yaml`'s shape, strictly. Anything else is `UnreadableGrid`."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UnreadableGrid(f"cannot read {path}: {exc}") from exc
    top: dict[str, object] = {}
    jobs: list[dict[str, object]] = []
    in_jobs = False
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        body = line.strip()
        if indent == 0:
            if body == "jobs:":
                in_jobs = True
                continue
            if ":" not in body:
                raise UnreadableGrid(f"{path}:{lineno}: not a `key: value`: {body!r}")
            in_jobs = False
            key, _, value = body.partition(":")
            top[key.strip()] = _scalar(value)
            continue
        if not in_jobs:
            raise UnreadableGrid(
                f"{path}:{lineno}: indented line outside the jobs list: {body!r}"
            )
        if body.startswith("- "):
            item = body[2:].strip()
            if ":" not in item:
                raise UnreadableGrid(f"{path}:{lineno}: list item is not a mapping")
            key, _, value = item.partition(":")
            jobs.append({key.strip(): _scalar(value)})
            continue
        if not jobs:
            raise UnreadableGrid(f"{path}:{lineno}: a job key before any `- ` item")
        if ":" not in body:
            raise UnreadableGrid(f"{path}:{lineno}: not a `key: value`: {body!r}")
        key, _, value = body.partition(":")
        if not value.strip():
            raise UnreadableGrid(
                f"{path}:{lineno}: nested or block value for {key.strip()!r}; "
                "this reader takes scalars and flow lists only"
            )
        jobs[-1][key.strip()] = _scalar(value)
    if "timezone" not in top:
        raise UnreadableGrid(f"{path}: no `timezone:`")
    if not jobs:
        raise UnreadableGrid(f"{path}: no jobs")
    top["jobs"] = jobs
    return top


def declared_jobs(grid: dict) -> tuple[GridJob, ...]:
    """The `jobs.yaml` half of the grid, with its triggers folded in.

    `boundary_0400 triggers: [prefix_rewarm]` and the re-warm is "one Tier A
    /tokenize plus one 8-token generation" (`jobs.yaml:66`), so the 04:00
    boundary IS a model fire even though its own handler is two store writes.
    A reader of the handler alone would have cleared it.
    """
    by_name = {str(j.get("name")): j for j in grid["jobs"]}
    out: list[GridJob] = []
    for name, job in by_name.items():
        cron = job.get("cron")
        if cron is None:
            continue  # triggered or armed; it has no window of its own
        span = float(job.get("wall_cap_s", 1800.0))
        model = False
        why = "two store writes on a local sqlite file; no model"
        triggered = [str(t) for t in (job.get("triggers") or [])]
        for trigger in triggered:
            dep = by_name.get(trigger)
            if dep is None:
                raise UnreadableGrid(
                    f"{JOBS_YAML}: {name} triggers {trigger!r}, which the file "
                    "does not declare"
                )
            span += float(dep.get("wall_cap_s", 1800.0))
        if triggered:
            model = True
            why = (
                "its own handler makes no model call; it TRIGGERS "
                + ", ".join(triggered)
                + ", and prefix_rewarm is one Tier A /tokenize plus an "
                "8-token generation, so the span is both caps"
            )
        out.append(
            GridJob(
                name=str(name),
                cron=str(cron),
                span_s=span,
                model=model,
                source=f"{JOBS_YAML} (parsed)",
                why=why,
            )
        )
    return tuple(out)


# ------------------------------------------------------------------- cron


def _cron_at(hhmm: str) -> str:
    """`"01:45"` -> `"45 1 * * *"`. `mind/nightly.py:325`'s own body."""
    hour, _, minute = hhmm.partition(":")
    return f"{int(minute or 0)} {int(hour)} * * *"


def _window_span_s(start: str, end: str) -> float:
    def mins(hhmm: str) -> int:
        h, _, m = hhmm.partition(":")
        return int(h) * 60 + int(m or 0)

    span = mins(end) - mins(start)
    if span <= 0:
        span += 24 * 60
    return float(span * 60)


_FIELD_BOUNDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))


def _field(spec: str, lo: int, hi: int, where: str) -> frozenset[int]:
    """One cron field, strictly. No names, no `?`, no `L`, no `#`."""
    allowed: set[int] = set()
    for element in spec.split(","):
        part = element.strip()
        if not part:
            raise UnreadableGrid(f"{where}: empty element in {spec!r}")
        step = 1
        if "/" in part:
            head, _, raw_step = part.partition("/")
            part = head
            if not raw_step.isdigit() or int(raw_step) < 1:
                raise UnreadableGrid(f"{where}: bad step in {spec!r}")
            step = int(raw_step)
        if part == "*":
            first, last = lo, hi
        elif "-" in part.lstrip("-"):
            a, _, b = part.partition("-")
            if not (a.isdigit() and b.isdigit()):
                raise UnreadableGrid(f"{where}: bad range in {spec!r}")
            first, last = int(a), int(b)
        elif part.isdigit():
            first = last = int(part)
        else:
            raise UnreadableGrid(f"{where}: cannot read {part!r} in {spec!r}")
        if first > last or first < lo or last > hi:
            raise UnreadableGrid(
                f"{where}: {part!r} is outside [{lo},{hi}] in {spec!r}"
            )
        allowed.update(range(first, last + 1, step))
    if not allowed:
        raise UnreadableGrid(f"{where}: {spec!r} matches nothing")
    return frozenset(allowed)


@dataclass(frozen=True)
class Cron:
    minute: frozenset[int]
    hour: frozenset[int]
    dom: frozenset[int]
    month: frozenset[int]
    dow: frozenset[int]
    dom_restricted: bool
    dow_restricted: bool

    def matches(self, when: dt.datetime) -> bool:
        if when.minute not in self.minute or when.hour not in self.hour:
            return False
        if when.month not in self.month:
            return False
        #: Standard cron: with BOTH day fields restricted a fire needs EITHER,
        #: not both. Nothing in this grid restricts them, and a reader who
        #: assumed `and` would be wrong about the first job that does.
        dom_ok = when.day in self.dom
        dow_ok = (when.weekday() + 1) % 7 in self.dow
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        return dom_ok and dow_ok


def parse_cron(line: str, *, where: str = "cron") -> Cron:
    fields = line.split()
    if len(fields) != 5:
        raise UnreadableGrid(
            f"{where}: {line!r} has {len(fields)} field(s), not 5 "
            "(this reader takes no seconds field and no macros)"
        )
    minute, hour, dom, month, dow = (
        _field(spec, lo, hi, where)
        for spec, (lo, hi) in zip(fields, _FIELD_BOUNDS, strict=True)
    )
    return Cron(
        minute=minute,
        hour=hour,
        dom=dom,
        month=month,
        dow=dow,
        dom_restricted=fields[2] != "*",
        dow_restricted=fields[4] != "*",
    )


def next_fire(cron: Cron, after: dt.datetime, zone: ZoneInfo, *, where: str) -> dt.datetime:
    """The first fire STRICTLY after `after`, as an aware UTC datetime.

    The walk is in the scheduler's own zone, one minute at a time, because
    that is where a cron line means what it says: `17 */3` is 17 past every
    third hour IN THE ROOM, which is 7 hours from UTC today and was 8 before
    2026-03-08. A `date -u` walk would have put every fire an hour out for
    part of the year, which is CLAUDE.md's jobs.yaml-zone entry verbatim.

    A wall-clock minute that DOES NOT EXIST (a spring-forward gap) is skipped:
    `astimezone` would silently invent a real instant for it. Vancouver has no
    such gap after 2026-03-08 (British Columbia's permanent DST, tzdata 2026c),
    so the branch is exercised only by a pre-2026-03-08 date in the tests --
    which is why the test drives it there rather than trusting it.
    """
    local = after.astimezone(zone).replace(second=0, microsecond=0)
    for _ in range(SEARCH_DAYS * 24 * 60 + 1):
        local += dt.timedelta(minutes=1)
        naive = local.replace(tzinfo=None)
        candidate = naive.replace(tzinfo=zone)
        #: **THE ROUND TRIP GOES THROUGH UTC, AND THE FIRST VERSION DID NOT.**
        #: `aware.astimezone(same_zone)` RETURNS SELF, so `candidate.astimezone(zone)`
        #: compared a value with itself and the branch could never be taken -- a check
        #: that cannot fail, in the file whose whole subject is checks that cannot
        #: fail. Found by `test_A_WALL_MINUTE_THAT_DOES_NOT_EXIST_IS_SKIPPED`, which
        #: drove a `30 2 * * *` at the 2026-03-08 gap and got a fire at an hour the
        #: scheduler never fires at (10:30Z, the nonexistent 02:30 resolved as PST).
        if candidate.astimezone(dt.UTC).astimezone(zone).replace(tzinfo=None) != naive:
            continue  # the wall clock skipped this minute
        if cron.matches(naive):
            return candidate.astimezone(dt.UTC)
    raise UnreadableGrid(
        f"{where}: no fire within {SEARCH_DAYS} days of "
        f"{after.astimezone(dt.UTC).strftime('%FT%TZ')}"
    )


def prev_fire(
    cron: Cron, at_or_before: dt.datetime, zone: ZoneInfo, *, where: str
) -> dt.datetime | None:
    """The last fire AT OR BEFORE `at_or_before`, or None within the search bound.

    `next_fire`'s mirror, and the whole of task 187. Until this existed the grid
    computed every span's END from the NEXT fire only, so a span that began
    before `now` was in no list and five minutes into the nightly's 08:45Z to
    11:55Z the tool printed CLEAR: `--at 08:30Z` refused and `--at 08:50Z`
    cleared, 3 h 10 m of every 24 reading safe while the engine was loaded. The
    tool answers "is a fire coming" and is read as "is it safe to stop the
    engine", and those two differ exactly while a long span is in flight.

    AT OR BEFORE, not strictly before, and that is the boundary the tests drive:
    with `now` exactly ON a fire minute this returns `now` (the fire has just
    started, its span is ahead of us) and `next_fire(after=now)` returns the one
    after it, so the instant is counted once and by the right half. The old
    caller's `after=now - 1 minute` existed to catch that fire and is gone with
    it -- a sixty-second grace guessed against spans of up to 11,400 s.

    ONLY THE LAST FIRE IS CONSIDERED. No job in this grid fires again inside its
    own span (the briefing is 480 s every 3 h, the nightly 11,400 s a day), so
    an earlier fire cannot still be running when a later one has started. A job
    that overlapped itself would need a list here, and the day one is added the
    runtime table's test is what reds.
    """
    local = at_or_before.astimezone(zone).replace(second=0, microsecond=0)
    for _ in range(SEARCH_DAYS * 24 * 60 + 1):
        naive = local.replace(tzinfo=None)
        candidate = naive.replace(tzinfo=zone)
        #: The UTC round trip, for the reason `next_fire` carries at length: a
        #: wall minute inside a spring-forward gap does not exist, and
        #: `astimezone` would invent a real instant for it. Walking BACKWARDS
        #: does not change that; a guard written once and copied without its
        #: round trip would be the same check-that-cannot-fail in a new
        #: direction.
        if candidate.astimezone(dt.UTC).astimezone(zone).replace(tzinfo=None) == naive:
            if cron.matches(naive):
                return candidate.astimezone(dt.UTC)
        local -= dt.timedelta(minutes=1)
    return None


# --------------------------------------------------------------- the verdict


def _iso(when: dt.datetime) -> str:
    return when.astimezone(dt.UTC).strftime("%FT%TZ")


#: The brain's store, where the `jobs` row lives. Spelled as a DEFAULT and
#: overridable (`--store`), never derived from the repo: the store is not in
#: the tree and the two boxes do not both have one. gx10-2 has no
#: `hexapod.db` and must never have one, so this file has to be correct with
#: no store at all.
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"


@dataclass(frozen=True)
class Completion:
    """One `jobs` row's terminal stamps, as the grid needs them.

    **`jobs` IS KEYED, ONE ROW PER JOB, AND IS NOT A RUN HISTORY** --
    `brain/src/brain/store/schema.sql:210` (`key TEXT NOT NULL UNIQUE`) and
    `brain/src/brain/scheduler/ledger.py:1-16`, which says it in those words.
    So brief 245's "the job's newest completion" is the only one there is:
    the row is overwritten in place by every start, end, skip and misfire.
    Nothing here can look further back than the last run, and nothing should
    read as though it could.
    """
    last_start: dt.datetime | None
    last_end: dt.datetime | None
    last_status: str | None


def _store_stamp(raw: object) -> dt.datetime | None:
    """`ledger.py:98-101`'s form -- ISO, milliseconds, `Z` -- or nothing."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        when = dt.datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=dt.UTC)


def read_completions(store: Path) -> tuple[dict[str, Completion], str]:
    """Every `jobs` row, by key, and one line saying where it came from.

    **A MISSING OR UNREADABLE STORE IS NOT A REFUSAL, AND THAT IS AN ARGUED
    ASYMMETRY, NOT A SHRUG.** An unreadable GRID is a refusal (brief 180 step
    2) because without it the tool cannot say what runs at all. The store is
    a REFINEMENT on top of a grid that was already read: every use of it can
    only CLOSE a span early, never open or extend one, so losing it leaves
    exactly today's verdict -- the conservative one. A refusal here would
    turn a tool that works on both boxes into one that works only on the box
    with a store, and gx10-2 has none by rule.

    Read-only by URI, so this can never create the file it is looking for --
    on a box whose rule is that the file must not exist, a reader that
    creates an empty one is the whole fault.
    """
    path = Path(store).expanduser()
    if not path.is_file():
        return {}, f"grid: store {path} not present -- every span is its spec"
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        return {}, f"grid: store {path} unreadable ({exc}) -- every span is its spec"
    try:
        rows = db.execute(
            "select key, last_start, last_end, last_status from jobs").fetchall()
    except sqlite3.Error as exc:
        #: A store with no `jobs` table is a store from before the scheduler,
        #: or not this store at all. Same answer, named differently so a
        #: reader can tell the two apart.
        return {}, f"grid: store {path} has no readable jobs table ({exc}) -- spec spans"
    finally:
        db.close()
    out = {
        str(key): Completion(_store_stamp(start), _store_stamp(end),
                             str(status) if status is not None else None)
        for key, start, end, status in rows
    }
    return out, f"grid: store {path}, {len(out)} job row(s) read"


def completed_end(
    completion: Completion | None, *, fired_at: dt.datetime, now: dt.datetime
) -> dt.datetime | None:
    """When this fire actually finished, or None to keep the spec span.

    Three conditions, each with a fault it puts out (brief 245 step 2):

    * **`last_end` must be at or after the fire.** The row is overwritten in
      place, so a `last_end` older than this fire belongs to the PREVIOUS
      run and says nothing about this one. This is also what makes a
      `running` row safe without naming it: a job still running carries the
      previous run's `last_end`, which fails this test. `held` and `skipped`
      move `last_end` without moving `last_start` (`ledger.py:56-57`), and
      closing the span for them is right -- nothing ran.
    * **`last_end` must not be in the future.** A stamp after `now` is a
      clock disagreement or a bad row, and the one thing it must not do is
      extend a span past where the spec put it.
    * **`last_status` is NOT consulted.** Deliberate: the question the grid
      asks is "is a model call still in flight", and a job that ended with
      `error` or `unavailable` is just as finished as one that ended with
      `success`. Reading the status here would hold the span open over a
      failed job for the rest of its spec cap -- the same false refusal 245
      exists to remove, in a new costume.
    """
    if completion is None or completion.last_end is None:
        return None
    end = completion.last_end
    if end < fired_at or end > now:
        return None
    return end


@dataclass(frozen=True)
class Fire:
    job: GridJob
    at: dt.datetime
    until: dt.datetime
    #: True when the fire is ALREADY RUNNING as of the `now` it was computed
    #: for (`at <= now < until`), False when it is still to come. Task 187: the
    #: grid was blind to the first kind, which is the kind that matters most,
    #: because an outage taken inside one kills a call that is already loaded.
    in_flight: bool = False
    #: Which clock closed this span: the job's declared cap, or the `jobs`
    #: row saying it finished. On the line, so a reader of a cost line never
    #: has to guess which of the two they are being told (brief 245 step 1).
    ended_by: str = "spec"


def model_fires(
    jobs: tuple[GridJob, ...], *, now: dt.datetime, zone: ZoneInfo,
    completions: dict[str, Completion] | None = None,
) -> list[Fire]:
    """Every model-calling job's span that touches `now` or lies ahead of it.

    Two per job at most: the PREVIOUS fire when its span has not ended (task
    187), and the next one. A previous fire whose span is over is not listed,
    because it cannot clash with any window starting at `now` and a line about
    it would be noise in a header a reader has to scan.

    The argument is `now` and not the old `after`, deliberately: a caller that
    passed `after=now - 1 minute` to catch a fire exactly at `now` was buying a
    sixty-second lookback with no relation to the spans it was guarding, and
    `prev_fire`'s at-or-before is the honest form of the same intent.
    """
    out: list[Fire] = []
    for job in jobs:
        if not job.model:
            continue
        cron = parse_cron(job.cron, where=job.name)
        started = prev_fire(cron, now, zone, where=job.name)
        if started is not None:
            until = started + dt.timedelta(seconds=job.span_s)
            ended_by = "spec"
            #: **THE COMPLETION ROW CLOSES AN IN-FLIGHT SPAN, AND ONLY AN
            #: IN-FLIGHT ONE.** A fire still to come has no row that could
            #: speak for it; its span stays the prediction it is. For one
            #: already fired, the cap was always a ceiling on how long the
            #: call COULD run, and the row says how long it DID (brief 245).
            done = completed_end((completions or {}).get(job.name),
                                 fired_at=started, now=now)
            if done is not None:
                #: Provably a shortening, never an extension: the fire is
                #: listed only while `until > now`, and `completed_end`
                #: refuses a `last_end` after `now`, so `done < until`
                #: always. Said here because a grid that could LENGTHEN a
                #: span would be a new way to refuse a clean window.
                until, ended_by = done, "completed"
            if until > now:
                out.append(Fire(job=job, at=started, until=until,
                                in_flight=True, ended_by=ended_by))
        at = next_fire(cron, now, zone, where=job.name)
        out.append(Fire(job=job, at=at, until=at + dt.timedelta(seconds=job.span_s)))
    #: By START, and by NAME where two fires share one, so the header's order is
    #: a property of the grid and not of dict iteration. An in-flight fire has
    #: `at <= now` and so always sorts ahead of a coming one.
    return sorted(out, key=lambda f: (f.at, f.job.name))


def earliest_clean_start(
    jobs: tuple[GridJob, ...],
    *,
    now: dt.datetime,
    zone: ZoneInfo,
    window_s: float,
    completions: dict[str, Completion] | None = None,
) -> dt.datetime | None:
    """The first instant from which the whole window clears every fire."""
    candidate = now
    for _ in range(64):
        #: The SAME completions at every candidate, which is right: they are
        #: a reading of what has already happened, and walking the candidate
        #: forward does not make more of it true. A fire that has not yet
        #: happened at `now` has no row at any candidate either, so the walk
        #: cannot close a future span on a past job's stamps.
        fires = model_fires(jobs, now=candidate, zone=zone,
                            completions=completions)
        close = candidate + dt.timedelta(seconds=window_s)
        clash = [f for f in fires if f.at < close and f.until > candidate]
        if not clash:
            return candidate
        #: THE SPAN'S END, which is what brief 187 asks the refusal to offer: at
        #: a candidate equal to an in-flight span's end, `until > candidate` is
        #: False and that fire has stopped clashing, so the walk terminates
        #: rather than proposing the same instant for ever.
        candidate = max(f.until for f in clash)
    return None


def report(
    *,
    repo: Path,
    now: dt.datetime,
    ceiling_min: float,
    margin_min: float,
    store: Path | None = None,
) -> tuple[int, list[str]]:
    """The grid read, as the lines the receipt's header carries, and an exit."""
    lines: list[str] = []
    grid = read_jobs_yaml(repo / JOBS_YAML)
    zone_name = str(grid["timezone"])
    try:
        zone = ZoneInfo(zone_name)
    except Exception as exc:  # noqa: BLE001 -- any zone failure is a refusal
        raise UnreadableGrid(f"unknown timezone {zone_name!r}: {exc}") from exc
    jobs = declared_jobs(grid) + runtime_jobs()
    #: EVERY cron is parsed before any verdict, so an unreadable line in a job
    #: this window does not touch is still a refusal. A parser run only on the
    #: jobs that matter is a parser that reports CLEAR on a grid it could not
    #: read.
    for job in jobs:
        parse_cron(job.cron, where=f"{job.name} ({job.source})")
    offset = now.astimezone(zone).utcoffset() or dt.timedelta(0)
    hours = offset.total_seconds() / 3600.0
    modelling = [j for j in jobs if j.model]
    lines.append(
        f"grid: {zone_name} (UTC{hours:+.2f} at {_iso(now)}), "
        f"{len(jobs)} cron job(s), {len(modelling)} that can call a model"
    )
    for job in sorted(jobs, key=lambda j: j.name):
        mark = "MODEL" if job.model else "no model"
        lines.append(
            f"grid:   {job.name} {job.cron!r} span {job.span_s:.0f}s [{mark}] "
            f"-- {job.source}: {job.why}"
        )
    #: READ AFTER THE GRID AND BEFORE THE VERDICT. After, because an
    #: unreadable grid is a refusal and must not be delayed behind a store
    #: read that cannot change it; before, because every fire line below
    #: names which clock closed its span.
    #:
    #: **`store=None` READS NO STORE, AND `DEFAULT_STORE` IS APPLIED IN
    #: `main` ALONE.** If this defaulted to the live path, every caller that
    #: does not pass one -- which is every test in `tests/test_job_grid.py` --
    #: would read whatever `jobs` rows the box happens to hold, and the suite
    #: would pass or fail by which box ran it. That is 269 step 7's fault
    #: exactly: a contract test must not depend on which producers a box
    #: happens to run. The CLI is the one place a live default belongs,
    #: because the CLI is the one caller that means "this box, now".
    if store is None:
        completions, store_line = {}, "grid: no store given -- every span is its spec"
    else:
        completions, store_line = read_completions(Path(store))
    lines.append(store_line)
    window_s = (ceiling_min + margin_min) * 60.0
    close = now + dt.timedelta(seconds=window_s)
    lines.append(
        f"grid: receipt window {_iso(now)} -> {_iso(close)} "
        f"(ceiling {ceiling_min:g} min + margin {margin_min:g} min)"
    )
    fires = model_fires(jobs, now=now, zone=zone, completions=completions)
    for fire in fires:
        inside = fire.at < close and fire.until > now
        if fire.in_flight:
            #: `IN FLIGHT --` IS A MACHINE-READABLE PREFIX, not decoration:
            #: `four_gates.sh` lifts these lines into its `--force-window`
            #: header so an overridden refusal names what is running (brief 187
            #: step 3). An in-flight fire is INSIDE by construction -- it is
            #: listed only when `until > now` -- and the word is printed anyway
            #: so a reader comparing lines does not have to know that.
            #: **WHICH CLOCK, ON THE LINE** (brief 245 step 1). `ran ... to
            #: ... (completed)` and `can be in flight to ... (spec)` are
            #: different claims, and the whole fault 245 fixes is a reader
            #: being told the second while the first was true.
            if fire.ended_by == "completed":
                lines.append(
                    f"grid: IN FLIGHT -- {fire.job.name} ran {_iso(fire.at)} "
                    f"to {_iso(fire.until)} (completed) "
                    f"({'INSIDE' if inside else 'outside'} the window)"
                )
            else:
                lines.append(
                    f"grid: IN FLIGHT -- {fire.job.name} fired at {_iso(fire.at)}, "
                    f"model call can be in flight to {_iso(fire.until)} (spec) "
                    f"({'INSIDE' if inside else 'outside'} the window)"
                )
        else:
            lines.append(
                f"grid: next model fire {fire.job.name} at {_iso(fire.at)}, "
                f"model call in flight to {_iso(fire.until)} "
                f"({'INSIDE' if inside else 'outside'} the window)"
            )
    clash = [f for f in fires if f.at < close and f.until > now]
    if not clash:
        lines.append("grid: CLEAR")
        return 0, lines
    #: **WHAT THE WINDOW KILLS, AND WHAT BRINGS IT BACK** (task 189 step 0b,
    #: RYAN-DECISIONS 77). Since the receipt no longer HOLDS for a clash, the
    #: only thing the grid can do for its reader is say precisely what was lost
    #: and when it returns -- and a cost with no recovery beside it reads as
    #: permanent. The recovery is the job's OWN next fire after the one being
    #: killed, so the briefing's is three hours out and the nightly's is the
    #: next night, which is the clause that makes the nightly the expensive one
    #: and the briefing the cheap one. `KILLED --` is a machine-readable prefix:
    #: `four_gates.sh` lifts these onto its verdict line.
    for fire in [f for f in fires if f.at < close and f.until > now]:
        cron = parse_cron(fire.job.cron, where=fire.job.name)
        recovery = next_fire(cron, fire.at, zone, where=fire.job.name)
        lines.append(
            f"grid: KILLED -- {fire.job.name} "
            f"{'in flight from' if fire.in_flight else 'fires at'} {_iso(fire.at)} "
            f"(model call to {_iso(fire.until)}, {fire.ended_by}); recovers at "
            f"its next fire {_iso(recovery)}"
        )
    clean = earliest_clean_start(jobs, now=now, zone=zone, window_s=window_s,
                                 completions=completions)
    where = _iso(clean) if clean is not None else "none within 64 fires"
    #: THE IN-FLIGHT ONE LEADS. `fires` is sorted by start and an in-flight fire
    #: has `at <= now`, so it already sorts first; this says so rather than
    #: resting on it, because the whole point of 187 is that the reader must see
    #: the running call and not the coming one. The sentence is in the PAST tense
    #: for a fire that has started and the present for one that has not: the two
    #: ask different things of the caller (wait for it to end; do not start).
    in_flight = [f for f in clash if f.in_flight]
    first = in_flight[0] if in_flight else clash[0]
    if first.in_flight:
        lines.append(
            f"grid: REFUSED -- {first.job.name} fired at {_iso(first.at)} and its "
            f"model call CAN BE IN FLIGHT RIGHT NOW, to {_iso(first.until)}, "
            f"which is inside this receipt's window; earliest clean start {where}"
        )
    else:
        lines.append(
            f"grid: REFUSED -- {first.job.name} fires at {_iso(first.at)} and its "
            f"model call can be in flight to {_iso(first.until)}, inside this "
            f"receipt's window; earliest clean start {where}"
        )
    return 95, lines


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(
        prog="job_grid.py",
        description="read the brain's job grid and refuse a receipt that "
        "would start inside a scheduled model call's window",
    )
    #: REQUIRED, WITH NO DEFAULT. A ceiling this tool invented would be a
    #: window nobody chose, and a receipt with a longer ceiling must wait
    #: longer: brief 180 step 3. `BRAIN_VOICE_SECOND_PASS_URL`'s dead-host
    #: default is the rule's other end (CLAUDE.md, 147 B.2).
    ap.add_argument("--window-minutes", type=float, required=True,
                    help="the receipt's own ceiling, in minutes")
    ap.add_argument("--margin-minutes", type=float, default=DEFAULT_MARGIN_MIN,
                    help=f"margin past the ceiling (default {DEFAULT_MARGIN_MIN:g}, "
                         "which covers Tier A's load)")
    ap.add_argument("--at", default=None,
                    help="read the grid as of this UTC stamp (tests and dry runs)")
    ap.add_argument("--repo", default=str(here.parent),
                    help="repo root (default: the one holding this file)")
    #: NOT derived from --repo: the store is not in the tree, and a box may
    #: have no store at all, which is not an error here (see
    #: `read_completions`).
    ap.add_argument("--store", default=DEFAULT_STORE,
                    help=f"the brain's store, read-only (default {DEFAULT_STORE}; "
                         "absent or unreadable means every span is its spec)")
    args = ap.parse_args(argv)
    if args.window_minutes <= 0:
        print("job_grid: --window-minutes must be positive", file=sys.stderr)
        return 2
    if args.at:
        try:
            now = dt.datetime.fromisoformat(args.at.replace("Z", "+00:00"))
        except ValueError:
            print(f"job_grid: --at {args.at!r} is not an ISO stamp", file=sys.stderr)
            return 2
        if now.tzinfo is None:
            now = now.replace(tzinfo=dt.UTC)
    else:
        now = dt.datetime.now(dt.UTC)
    try:
        rc, lines = report(
            repo=Path(args.repo),
            now=now,
            ceiling_min=args.window_minutes,
            margin_min=args.margin_minutes,
            store=Path(args.store),
        )
    except UnreadableGrid as exc:
        #: AN UNREADABLE GRID IS A REFUSAL AND NEVER A CLEAR (brief 180 step 2).
        print(f"grid: REFUSED -- unreadable grid: {exc}")
        return 95
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
