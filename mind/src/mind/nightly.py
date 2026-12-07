"""The nightly window: the `Faculty` registry and the pool that runs it.

`REWRITE-PLAN.md` 6.4 and `docs/rules/mind-faculties.md` s1.2 give the night a
shape this module is the whole of: a window from 01:45 to 04:45 local, the
reflective faculties inside it as *processes* with a per-faculty timeout, one
target date computed once and handed to every faculty, and a stamp per
(faculty, target date) so a brain that restarts mid-window resumes only what
is missing.

This module is deliberately the FIRST thing task 18 writes, because it is the
interface the four parallel parts build against. Everything an engine module
needs is here:

    from mind.nightly import Digest, Faculty, register

    def _becoming(store, digest, target_date) -> dict: ...

    def register_faculties() -> None:
        register(Faculty(name="becoming", run=_becoming, timeout_s=900.0,
                         deps=("digest", "opinions"), order=3))

`mind/faculties.py` imports every engine module and calls its
`register_faculties()`; nothing here imports an engine, so a module that does
not exist yet costs the registry nothing.

Why a process per faculty and not a `ProcessPoolExecutor`
---------------------------------------------------------
The rules' timeout is a *kill*: "1800 s, then SIGTERM the process group, 5 s
grace, SIGKILL, 10 s wait; exit 124 recorded" (`scheduler.py:34,255-258,
262-281`), and becoming's children carry the same shape at 900 s
(`becoming.py:307-322`), with the reason recorded: "launchd won't start a
second copy while one is still running, so an infinite hang would block EVERY
future nightly run".

`concurrent.futures.ProcessPoolExecutor` cannot express that. `future.result
(timeout=)` gives up *waiting*; it does not stop the work. The worker keeps
the CPU and the pool slot, `shutdown(cancel_futures=True)` cancels only
futures that have not started, and killing the worker process by hand poisons
the executor -- every other pending future raises `BrokenProcessPool`. A
per-faculty timeout that killed the pool would be exactly the tree kill D1
says to stop doing.

So: one `multiprocessing.Process` per faculty, started with the **spawn**
context, a `Pipe` for the outcome, and `join(timeout)` / `terminate()` /
`join(5)` / `kill()` / `join(10)` as the two-stage kill. That kills that
faculty and nothing else; the others keep running; the brain's own process
tree is never signalled. Spawn rather than fork because the brain is an
asyncio process with threads (the gateway's client, the store's writer), and
forking one of those inherits locks held by threads that do not exist in the
child.

Pool size is a semaphore over how many of those children may be alive at
once, not an executor's worker count, so a faculty that is killed frees its
slot the moment it dies.

The store in a worker
---------------------
The store is SQLite on a path, so a worker opens its own connection: the pool
is given a *store factory* -- a picklable zero-argument callable that returns
a `StoreLike` -- and calls it once inside each child. `mind` never imports
`brain`, so the factory comes from the wiring (`brain/app.py`).

The target date
---------------
Computed once at window start, never inside a faculty, and never from
wall-clock "today": D2 and D3 record both bugs ("a coalesce catch-up that
fires after noon of the following day ... summarizes the wrong day"; "at 03:15
every visitor from the digested day is 'not seen today' and their familiarity
decays instead of growing"). `target_date_for` is the one place the rule
lives.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import logging
import multiprocessing as _mp
import os
import threading
import time
import traceback
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from .common import DEFAULT_TZ, StoreLike, iso

log = logging.getLogger("mind.nightly")

# --------------------------------------------------------------- the window

#: `docs/rules/mind-faculties.md` s1.2: the nightly engines run 01:45 (opinions)
#: to 04:45 (rhythm-fold). The brief's Part A names the same pair.
WINDOW_START = "01:45"
WINDOW_END = "04:45"

#: Task 11's day boundary, `docs/rules/brain-core.md` s9 D9 and `jobs.yaml`'s
#: `boundary_0400` (`cron: "0 4 * * *"`). The service day runs 04:00 to 04:00.
DAY_BOUNDARY_HOUR = 4

#: The fallback per-faculty timeout. becoming's children carry 900 s
#: (`becoming.py:307-322`); the scheduler's own cap is 1800 s
#: (`scheduler.py:34`) and stays the ceiling for the window as a whole.
DEFAULT_TIMEOUT_S = 900.0

#: The two-stage kill, verbatim from the rules' per-job hard timeout row:
#: "SIGTERM the process group, 5 s grace, SIGKILL, 10 s wait; exit 124".
TERM_GRACE_S = 5.0
KILL_WAIT_S = 10.0

#: `ledger.TIMEOUT_EXIT_CODE` in the brain; repeated (not imported) because
#: `mind` depends on nothing.
TIMEOUT_EXIT_CODE = 124

#: How often the parent looks at a child it is waiting on, in seconds. Small
#: enough that a faculty's finish is not sat on, large enough that a 900 s
#: timeout is not a busy loop.
POLL_S = 0.2

#: States a faculty run can end in. `done` is the only one that stamps.
PENDING = "pending"
RUNNING = "running"
DONE = "done"
FAILED = "failed"
TIMEOUT = "timeout"
SKIPPED = "skipped"
DEFERRED = "deferred"
ABANDONED = "abandoned"

#: BRIEF 570: an outcome carrying this (truthy) is a leg that YIELDED after a
#: turn with work still due: it is not stamped, and while the window is open
#: the pool offers it again after every other pending leg has had its turn,
#: handing it its own last outcome on `Digest.upstream[<its name>]`. No count
#: caps the re-offers; the window's end does (the leg yields only while the
#: window is open, so the last pass is always a whole one).
YIELD_KEY = "yielded"


# ------------------------------------------------------------- the context


@dataclass
class Digest:
    """What a faculty is handed besides the store and the date.

    Named `Digest` because becoming's digest is its payload and the rules
    write every consumer's signature as `nightly(store, digest)`
    (`REWRITE-PLAN.md` 6.4). It is also the context object the brief asks for:
    it carries the gateway handle, so a faculty's model call goes out with the
    window's `tier` and `priority` and is held by the yield rule like any
    other priority >= 1 call.

    `data` is the digest itself -- the eight fields of s4.3 -- or `{}` before
    becoming has written one. `gaps` is how a faculty says "my dependency did
    not run, here is what I did without it" (D1: "a failed dependency means
    run with what exists and record the gap", not "skip the night").
    """

    #: The target date every faculty grounds on. Never `date.today()`.
    target_date: date
    #: becoming's digest payload, `{}` when there is none yet.
    data: dict[str, Any] = field(default_factory=dict)
    #: The model gateway, or None when the window runs model-free. Duck-typed
    #: on purpose: `mind` does not import `brain.gateway`.
    gateway: Any = None
    #: The tier and priority the *current* faculty's calls carry. The pool
    #: rewrites these per faculty before handing the context over.
    tier: str = "a"
    priority: int = 2
    #: Outcomes of the faculties that already ran this window, by name.
    upstream: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: `{faculty: reason}` for every dependency that failed, timed out or was
    #: never registered. A faculty runs anyway and records what it missed.
    gaps: dict[str, str] = field(default_factory=dict)
    #: BRIEF 451: the live conversation's session id, HANDED IN by the brain
    #: (`brain.app.Config.session_id`, through `NightlyWindow` and the pool),
    #: so a faculty that reads his turns never spells or env-reads it. "" is
    #: a window that was handed none, and such a faculty reads no turns.
    session_id: str = ""
    #: BRIEF 570: the open window's end (epoch seconds, `NightlyPool.window_end`),
    #: None outside a window. A leg with more than one turn of work stops
    #: starting it here, and yields (`YIELD_KEY`) only while it is open.
    window_end: float | None = None

    def get(self, key: str, default: Any = None) -> Any:
        """Read one digest field. `digest.get("events", [])`."""
        return self.data.get(key, default)

    @property
    def empty(self) -> bool:
        return not self.data


# ------------------------------------------------------------- the faculty


@dataclass(frozen=True)
class Faculty:
    """One unit of the night: a name, a callable, a timeout, its place.

    `run(store, digest, target_date) -> dict` is the whole contract. The
    return is a JSON-serialisable outcome dict -- it crosses a process
    boundary and lands in the `jobs` row's detail and in `/health.nightly`,
    so no objects, no datetimes, no sets.

    `run` must be importable by name in a fresh interpreter (a module-level
    function, not a closure or a lambda): the pool spawns.
    """

    name: str
    run: Callable[[StoreLike, Digest | None, date], dict]
    timeout_s: float = DEFAULT_TIMEOUT_S
    deps: tuple[str, ...] = ()
    #: "a" for Tier A (the window's default, priority 2); "b" for Tier B
    #: (priority 1: taste verdicts and predict -- the brief's Part A.3).
    tier: str = "a"
    #: Task 20 Part C. "nightly" stamps per target date; "weekly" stamps per
    #: the Sunday its target date belongs to, so a weekly faculty runs once a
    #: week and catches up if the brain was down on the night it was due. The
    #: run signature is unchanged -- a weekly faculty is handed the same target
    #: date as everything else; only its stamp is coarser.
    cadence: str = "nightly"
    priority: int = 2
    #: Position in the rules' s1.2 table. Ties break on registration order;
    #: the default sorts an unplaced faculty after every placed one. It has a
    #: default only because a dataclass field after defaulted fields must.
    order: int = 100


#: The registry. `mind/faculties.py` fills it; the pool reads it.
FACULTIES: list[Faculty] = []


def register(f: Faculty) -> None:
    """Append `f` to `FACULTIES`. Idempotent by name: a re-import replaces.

    Idempotent rather than raising because `faculties.assemble()` may be
    called on every window (a knob changed a timeout, a module was reloaded)
    and a second call must leave one registry, not two entries per faculty.
    """
    for i, existing in enumerate(FACULTIES):
        if existing.name == f.name:
            FACULTIES[i] = f
            return
    FACULTIES.append(f)


def unregister(name: str) -> bool:
    """Drop one faculty. The tests' undo; nothing in the brain calls it."""
    for i, existing in enumerate(FACULTIES):
        if existing.name == name:
            del FACULTIES[i]
            return True
    return False


def registry() -> list[Faculty]:
    """The registry in run order: the rules' table, then registration order."""
    return [f for _, _, f in sorted(
        ((f.order, i, f) for i, f in enumerate(FACULTIES)), key=lambda t: (t[0], t[1])
    )]


def get(name: str) -> Faculty | None:
    for f in FACULTIES:
        if f.name == name:
            return f
    return None


# ---------------------------------------------------------- the target date


def target_date_for(
    at: _dt.datetime, *, boundary_hour: int = DAY_BOUNDARY_HOUR
) -> date:
    """The service day that just ended, at local time `at`.

    The rule, and its citation: task 11's `boundary_0400` (`jobs.yaml`,
    `cron: "0 4 * * *"`, `docs/rules/brain-core.md` s9 D9) makes 04:00 local
    the day boundary, so the service day runs [04:00, 04:00). A window that
    starts at 01:45 on the 8th is still inside the service day that began at
    04:00 on the 7th, and that day is the one being summarised -- "a
    3am-the-next-morning run summarizes the day that just ENDED, not the empty
    new one" (`becoming.py:62-77`, 2026-06-10). So:

        local hour < 4  ->  yesterday's calendar date
        local hour >= 4 ->  today's calendar date

    01:45 on the 8th targets the 7th. 04:45 on the 8th -- past the boundary --
    targets the 8th, which is why the date is computed ONCE at window start
    and passed down, not recomputed by a faculty that happens to run at 04:05.

    A catch-up that fires at 14:00 on the 8th (D2's "summarizes the wrong
    day") is the scheduler's problem, not this function's: the pool is armed
    with the target date of the window it is catching up for.
    """
    if at.tzinfo is None:
        raise ValueError("target_date_for needs an aware local datetime")
    day = at.date()
    if at.hour < boundary_hour:
        return day - _dt.timedelta(days=1)
    return day


def window_bounds(
    day: date, *, start: str = WINDOW_START, end: str = WINDOW_END, tz: str = DEFAULT_TZ
) -> tuple[_dt.datetime, _dt.datetime]:
    """The `[start, end)` of the window *whose date is `day`*, local.

    `day` here is the calendar date the window runs on (the 8th for a window
    that starts 01:45 on the 8th), not the target date.
    """
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz)
    sh, sm = (int(p) for p in start.split(":"))
    eh, em = (int(p) for p in end.split(":"))
    begin = _dt.datetime(day.year, day.month, day.day, sh, sm, tzinfo=zone)
    finish = _dt.datetime(day.year, day.month, day.day, eh, em, tzinfo=zone)
    if finish <= begin:
        finish += _dt.timedelta(days=1)
    return begin, finish


def parse_window(text: str) -> tuple[str, str]:
    """`"01:45-04:45"` -> `("01:45", "04:45")`. The knob's parser."""
    raw = (text or "").strip()
    if "-" not in raw:
        raise ValueError(f"window {text!r}: expected HH:MM-HH:MM")
    start, _, end = raw.partition("-")
    out = []
    for part in (start.strip(), end.strip()):
        h, _, m = part.partition(":")
        hour, minute = int(h), int(m or 0)
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError(f"window {text!r}: {part!r} is not a local HH:MM")
        out.append(f"{hour:02d}:{minute:02d}")
    return out[0], out[1]


def cron_at(hhmm: str) -> str:
    """`"01:45"` -> `"45 1 * * *"`, the cron line the scheduler parses."""
    h, _, m = hhmm.partition(":")
    return f"{int(m or 0)} {int(h)} * * *"


# ------------------------------------------------------------- the outcome


@dataclass
class FacultyRun:
    """One faculty's row in the window: what `/health.nightly` renders."""

    name: str
    state: str = PENDING
    started: float | None = None
    ended: float | None = None
    ms: float = 0.0
    outcome: dict[str, Any] = field(default_factory=dict)
    tier: str = "a"
    priority: int = 2
    exit_code: int | None = None
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state,
            "started": self.started,
            "ended": self.ended,
            "ms": round(self.ms, 1),
            "outcome": self.outcome,
            "tier": self.tier,
            "priority": self.priority,
            "exit_code": self.exit_code,
            "detail": self.detail,
        }


# ------------------------------------------------------------ the stamping
#
# The shape, and why this one. `docs/contracts/store.md` gives `jobs` a keyed
# table with a TEXT `key` and the scheduler's own columns -- `schedule`,
# `misfire_policy`, `after_guards` (json), `last_start`, `last_end`,
# `last_status`, `running_pid`, `wall_cap_s`. The brief offers two shapes for
# the per-target-date stamp: additive columns, or a per-faculty row. The row
# wins on three counts:
#
#   * it needs no migration (migration 0008 belongs to task 18 Part B, and two
#     agents editing one migration is how a slice loses a night);
#   * a *row* is what "did this faculty finish this date" already is -- the
#     scheduler's own resume question, asked of the table that answers it for
#     every other job; and
#   * the columns already carry every field the stamp needs. A column per
#     faculty per date is not expressible at all; a `target_date` column would
#     make the key non-unique, which the schema forbids (`key TEXT NOT NULL
#     UNIQUE`).
#
# So: one row per (faculty, target date), keyed `nightly:<faculty>@<date>`,
# with `last_status` the resume guard reads and `after_guards` (the row's json
# column) carrying the outcome. `docs/contracts/store.md` records it.

#: `jobs.last_status` values a stamp writes. `success` is the only one that
#: satisfies the resume guard; the rest are the gap the next night sees.
#: TASK 232 adds two. `deferred` is "the engine was not there, this date is
#: still owed"; `abandoned` is "it was owed for RETRY_MAX_ATTEMPTS and is now a gap
#: its dependants can see". Both are distinct from `error`, which keeps its
#: meaning: the leg ran, reached a model, and did not do its job.
#:
#: **TASK 305 WIDENS `abandoned` IN WORDS, NOT IN ROWS.** The sentence above
#: is the NARROWER ORIGINAL CASE and is kept rather than replaced: it is what
#: the walk writes, and it is the reason the second case below was visible as
#: a difference at all. `abandoned` is TERMINAL AND NOT SUCCESS, and a leg
#: reaches it two ways: EXHAUSTED BY ATTEMPTS (`abandon_exhausted`'s own
#: walk; `abandoned_after` is a count) or RETIRED BY A ONE-OFF REPAIR that
#: names its reason in a per-leg `abandoned_reason`. 249's repair did the
#: second on 2026-10-29T20:30:28.583Z to two legs that predate 232 and were
#: never offered once -- `nightly:becoming@2026-09-28` and
#: `nightly:people@2026-09-12` -- so each carries `abandoned_after: 0`,
#: `attempts_of`'s own reading written as an integer with the `attempts` key
#: still ABSENT. A reader meeting `abandoned_after: 0` is not meeting a bug;
#: the row's `abandoned_reason` says which repair retired it.
#:
#: **THERE IS NO `retired` STATE AND THIS DICT STAYS AT SIX WORDS.** The
#: amendment that proposed a seventh was withdrawn (origin `f048d2d27`); the
#: rows stay `abandoned` and `abandoned_reason` carries the difference. Of
#: the 1,016 `nightly:%` legs read at the repair, 1,014 are `success` and
#: these 2 are the whole of `abandoned`; the walk itself has never fired.
STATUS = {DONE: "success", FAILED: "error", TIMEOUT: "timeout", SKIPPED: "skipped",
          DEFERRED: "deferred", ABANDONED: "abandoned"}

#: The key a faculty says "I ran and did not do my job" with. Task 18 Part F,
#: finding F2, and the planning session's ruling of 2026-09-07 on it, verbatim:
#: "`ok: false` is a gap, not a success. The stamp records the outcome,
#: downstream faculties see it in `digest.gaps`, and the resume guard retries
#: it on the next window for that target date."
#:
#: This is a **correction to A.4's stamping shape**: `last_status` was "the
#: run, not the result", so becoming's failed comprehension on the night of
#: 2026-09-06 was stamped `success`, `digest.gaps` was empty for all seven
#: faculties downstream of it, and the resume guard would have skipped it for
#: ever. A faculty that returns `{"ok": False, ...}` is now `failed`: the
#: outcome still rides `after_guards` whole, `last_status` is `error`, and
#: `_gaps` gives every dependant the line D1 asks for.
OK_KEY = "ok"


#: Re-exported from the seam that sets it so this module has ONE spelling of
#: the mark and not a copy. `becoming` imports nothing from here at module
#: scope, so the direction is safe.
from .becoming import UNREACHABLE_PREFIX  # noqa: E402

#: TASK 232: how many nights a date may be re-offered before it is abandoned.
#:
#: THREE, and the reason is the digest's inputs rather than a round number. A
#: faculty's corpus is `ledger` rows for its target date, which do not expire,
#: so a digest produced three days late is still THAT DAY'S digest and not a
#: worse one -- the lateness costs the briefing a surface for three mornings,
#: not the digest its content. The bound exists at all because an unbounded
#: retry of a date nobody will ever serve is how a window fills with corpses:
#: at N dates owed, every night runs N times the legs.
#:
#: Three also covers the observed failure mode with room. Both recorded errors
#: were single bad minutes -- `@2026-09-28` at the scheduled grid into an
#: ordinary bad minute of Tier A, `@2026-10-17` at a boot catch-up 4.6 min into
#: a weight load.
#:
#: **THE CLAUSE THAT USED TO END THAT SENTENCE -- "and either would have been
#: caught by the NEXT night" -- IS A COUNTERFACTUAL THE RECORD CANNOT SUPPORT
#: FOR EITHER LEG** (gx10-1's reading against the live table, 2026-10-22).
#: `@2026-09-28` was never retried by any night and is still frozen at `error`;
#: `@2026-10-17` was caught on the THIRD night (`2026-10-20T08:47:34.676Z`),
#: with no attempt made on the first two, so whether the next night would have
#: served it was never tested. It reads as a statement about what happened and
#: is a guess about what would have.
#:
#: **AND THIS CONSTANT IS TWO QUANTITIES IN DIFFERENT UNITS, which is the
#: reason that clause mattered.** Everything argued above is about DAYS -- the
#: corpus not expiring, `N` dates owed costing `N` times the legs -- and the
#: same name is also the ATTEMPT CEILING in `retryable` and
#: `abandon_exhausted`. **No sentence anywhere argues that three is the right
#: number of ATTEMPTS**, and the one that looked like evidence for it is the
#: untested counterfactual above. So the ceiling is UNMEASURED: it inherited a
#: value justified for a different quantity.
#:
#: A named task splits it into `RETRY_MAX_ATTEMPTS`, `RETRY_LOOKBACK_DAYS` and
#: a DERIVED `ABANDON_LOOKBACK_DAYS = RETRY_LOOKBACK_DAYS + 1` -- derived and
#: not a third independent constant, because two independent day bounds make
#: "abandon narrower than retry" reachable by editing one of them, and that
#: state is a leg that spent its last offer and is never retired: the frozen
#: row this whole mechanism exists to remove. Until then, a reader moving this
#: number is moving three things, two of them silently.
#: **THE SPLIT (249). THREE QUANTITIES, AND THE THIRD IS DERIVED.** Everything
#: above this line is the argument for it, written when the conflation was
#: found and left standing because it is the evidence.
#:
#: The ceiling is a CHOICE AND NOT A MEASUREMENT, and says so until a leg has
#: actually been retried three times: it inherited its value from a quantity
#: measured in DAYS, and no sentence anywhere argued that three is the right
#: number of ATTEMPTS. The sentence that read as evidence was a counterfactual
#: the record refutes for both frozen legs.
RETRY_MAX_ATTEMPTS = 3

#: How far back a leg may still be OFFERED its date (`owed_dates`).
RETRY_LOOKBACK_DAYS = 3

#: **DERIVED, NEVER A THIRD INDEPENDENT CONSTANT.** The abandon walk must
#: reach one day FURTHER back than the retry walk, because a leg's last offer
#: falls on the oldest retryable day and the retirement has to happen after
#: it. Two independent day bounds make "abandon narrower than retry" reachable
#: by editing one of them, and that state is a leg that spent its last offer
#: and is never retired -- the frozen row this whole mechanism exists to
#: remove. Derived, that state is unreachable rather than reviewed.
ABANDON_LOOKBACK_DAYS = RETRY_LOOKBACK_DAYS + 1

#: **GONE, NOT ALIASED.** An alias would let a reader keep moving one number
#: and still move three things, which is the fault. `tests/rules/
#: test_nightly_retry.py` names `RETRY_MAX_ATTEMPTS` where it meant attempts.


#: The gateway's own word for "I did not send this call", unchanged since
#: before 232 and NOT re-spelled by it: `tests/rules/test_mind_briefing.py:233`
#: asserts a faculty's outcome carries exactly `"held"`, so the seam keeps its
#: vocabulary and the CLASSIFICATION happens here instead.
HELD_WHY = "held"


def deferrable_why(outcome: Mapping[str, Any] | None) -> str:
    """The reason, when a faculty failed WITHOUT A MODEL EVER ANSWERING.

    Task 232. Two classes, and the record says both are real:

    * **the engine was not there** -- `becoming.call_json` marks it with
      `UNREACHABLE_PREFIX`. `nightly:becoming@2026-10-17` died this way in
      0.546 s on a `ConnectError` at a boot catch-up, 4.6 min into a weight
      load.
    * **the gateway held the call** -- `why` is exactly `"held"`.
      `nightly:becoming@2026-09-28` died this way in 0.369 s at the scheduled
      08:45Z grid, its own `after_guards.outcome` reading
      `{"action": "comprehend", "error": "held", "ok": false}`.

    **BOTH, BECAUSE HELD IS HALF THE POPULATION.** 232's first cut deferred
    only the connection class, on the reasoning that `held` is the gateway
    working as designed and had no observed occurrences. gx10-1's census of
    its `jobs` table refuted the second half: of the two recorded `becoming`
    failures in 39 nights, ONE IS A HELD CALL, and a `deferred` class that
    covered only connection failures would have saved the 10-17 digest and
    not the 09-28 one. What the two share is the thing that matters -- no
    model ever saw the work, so nothing about the night argues against
    offering the date again.

    `becoming.call_json` is the one seam every nightly model call goes through
    (verified, not taken from its docstring: no faculty reaches
    `complete_json` or `stream_json` by any other route), so both marks arrive
    here without a second channel.

    Returns "" when the outcome is neither, so the caller branches on a string
    it can also log.
    """
    if not isinstance(outcome, Mapping):
        return ""
    for key in ("why", "reason", "error"):
        text = outcome.get(key)
        if not isinstance(text, str):
            continue
        if text.startswith(UNREACHABLE_PREFIX) or text == HELD_WHY:
            return text
    return ""


def failed_outcome(state: str, outcome: Mapping[str, Any] | None) -> str:
    """`done` becomes `failed` when the outcome says `ok: false` (F2), or
    `deferred` when NO MODEL EVER ANSWERED -- the engine was
    not there, or the gateway held the call (task 232).

    Only an explicit `False` counts. A faculty that returns no `ok` key at all
    (predict, loom, the reflective nightlies) is unchanged, and so is one that
    returns `ok: True` with a `skipped` reason -- "I ran, there was nothing to
    do" is a success and always was.

    THE SPLIT IS THE POINT. `error` means the leg reached a model and did not
    do its job, which is a fact about the night that will not change on a
    retry. `deferred` means nothing answered, which says nothing at all about
    the work and is the one case where offering the same date again is honest.
    Before 232 both were `error`, both were stamped on a dated one-shot that
    never fires twice, and `becoming`'s 2026-10-17 digest was lost to a 0.546 s
    `ConnectError` 4.6 minutes into an engine's weight load.
    """
    if state != DONE or not isinstance(outcome, Mapping):
        return state
    if outcome.get(OK_KEY) is not False:
        return state
    return DEFERRED if deferrable_why(outcome) else FAILED


#: BRIEF 564: on a row's `after_guards`, True once a night ended its leg on a
#: hold. A mark, not a counter: it lets the date be offered past
#: `RETRY_LOOKBACK_DAYS` (and retired past `ABANDON_LOOKBACK_DAYS`), since a
#: held night spends no attempt and must not spend the date's lookback either.
CARRIED_KEY = "carried_by_hold"


def held_over(state: str, outcome: Mapping[str, Any] | None) -> bool:
    """BRIEF 564: did this leg end because the window closed (or no wait was
    possible) while it waited on a hold? `deferred` with the gateway's own
    "held". Such a night is the gateway giving his turn the model, not the
    date's work failing, so `stamp` leaves the attempt count as it was.
    An unreachable engine is NOT this: it stays an attempt (232's bound)."""
    return state == DEFERRED and deferrable_why(outcome) == HELD_WHY


def held_names(payload: Mapping[str, Any] | None) -> list[str]:
    """BRIEF 564: the legs of one pool run that a hold carried over."""
    rows = (payload or {}).get("faculties") or []
    return [str(f.get("name")) for f in rows if isinstance(f, Mapping)
            and held_over(str(f.get("state")), f.get("outcome"))]


def week_of(day: date) -> date:
    """The Sunday that ends `day`'s week -- the week a weekly faculty is for.

    Task 20 Part C. `jobs.yaml` puts both weekly jobs late on Sunday (eras
    23:40, reflect 23:50), so the week they summarise is the one ENDING that
    Sunday. Keying on that Sunday's date rather than an ISO week number makes
    the catch-up fall out for free: a Sunday the brain was down leaves the key
    unstamped, and Monday's window -- whose target date still belongs to that
    same Sunday-ended week -- runs it. The following Sunday is a new key.

    `date.weekday()` is Monday 0 .. Sunday 6, so a Sunday maps to itself.
    """
    if day.weekday() == 6:  # already a Sunday: the week it ends is its own
        return day
    return day - _dt.timedelta(days=day.weekday() + 1)


def stamp_name(faculty: str, day: date, *, cadence: str = "nightly") -> str:
    """The `jobs.key` of one faculty's completion on one target date or week."""
    if cadence == "weekly":
        return f"weekly:{faculty}@{week_of(day).isoformat()}"
    return f"nightly:{faculty}@{day.isoformat()}"


def stamp_row(store: StoreLike, faculty: str, day: date, *,
              cadence: str = "nightly") -> dict[str, Any] | None:
    try:
        row = store.get("jobs", stamp_name(faculty, day, cadence=cadence))
    except Exception:  # noqa: BLE001 - a read must never kill the window
        log.warning("nightly: stamp read failed for %s", faculty, exc_info=True)
        return None
    return dict(row) if row else None


def stamped(store: StoreLike, faculty: str, day: date, *,
            cadence: str = "nightly") -> bool:
    """Has `faculty` completed for `day`? The resume-only-missing guard.

    s4.4's re-run guard, generalised across dates the way D4 records it is
    not today: "the next night targets a new date and comprehends fresh;
    yesterday's unstamped faculties are never resumed unless someone runs
    `--date`". Here the stamp is per target date, so a window armed for the
    7th resumes the 7th's missing faculties whatever night it runs on, and a
    restart mid-window does not re-apply the integrators that already ran
    ("integrations are NOT idempotent ... interest deltas re-apply, mood
    re-nudges", 2026-06-11).
    """
    row = stamp_row(store, faculty, day, cadence=cadence)
    return bool(row) and row.get("last_status") == STATUS[DONE]


def stamp(store: StoreLike, run: FacultyRun, day: date, *, writer: str,
          deps: Sequence[str] = (), timeout_s: float = DEFAULT_TIMEOUT_S,
          window: tuple[str, str] = (WINDOW_START, WINDOW_END),
          cadence: str = "nightly") -> None:
    """Write one faculty's row for one target date.

    Every terminal state is written, not just `done`: a timeout that left no
    row is indistinguishable from a faculty that never started, and the gap
    is exactly what the next night and `/health.nightly` have to see.
    """
    detail = {
        **run.as_dict(),
        "faculty": run.name,
        "target_date": day.isoformat(),
        "cadence": cadence,
        **({"target_week": week_of(day).isoformat()} if cadence == "weekly" else {}),
        "window": f"{window[0]}-{window[1]}",
        "deps": list(deps),
    }
    #: TASK 232: how many times this (faculty, date) has been attempted,
    #: carried on the row rather than counted from the ledger, because the
    #: ledger cannot distinguish a leg re-offered after a deferral from the
    #: same leg run twice by a hand `--date`. Read from the row being
    #: replaced, so the count survives the rewrite that a one-shot stamp
    #: otherwise erases -- the whole reason the two lost digests looked like
    #: single events rather than a leg that had used up its only chance.
    prior = stamp_row(store, run.name, day, cadence=cadence) or {}
    #: BRIEF 564: THE ONE PLACE THE ATTEMPT COUNT ADVANCES. Every leg that
    #: ran and ended (`NightlyPool.run.work`) is stamped here: success, an
    #: `error` (ok False from a model error or bad output after 553's retry,
    #: an exception, a dead child), a timeout, an unreachable engine. A leg
    #: the window's end overtook while held (`held_over`) leaves it as it was.
    held = held_over(run.state, run.outcome)
    detail["attempts"] = attempts_of(prior) + (0 if held else 1)
    if held or carried(prior):
        detail[CARRIED_KEY] = True
    value: dict[str, Any] = {
        "schedule": f"{window[0]}-{window[1]}",
        "after_guards": detail,
        "last_status": STATUS.get(run.state, run.state),
        "wall_cap_s": float(timeout_s),
        "running_pid": None,
    }
    if run.started is not None:
        value["last_start"] = iso(run.started)
    if run.ended is not None:
        value["last_end"] = iso(run.ended)
    try:
        store.set("jobs", stamp_name(run.name, day, cadence=cadence), value, writer=writer)
    except Exception:  # noqa: BLE001
        log.warning("nightly: stamp write failed for %s", run.name, exc_info=True)


def stamps_for(store: StoreLike, day: date, names: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Every stamp that exists for `day`, by faculty name."""
    out: dict[str, dict[str, Any]] = {}
    for name in names:
        row = stamp_row(store, name, day)
        if row:
            out[name] = row
    return out


def missing_for(
    store: StoreLike, day: date, faculties: Sequence[Faculty] | None = None
) -> list[str]:
    """Which faculties still owe `day` a run. The resume set."""
    chosen = faculties if faculties is not None else registry()
    return [f.name for f in chosen if not stamped(store, f.name, day, cadence=f.cadence)]


def attempts_of(row: Mapping[str, Any] | None) -> int:
    """How many times this (faculty, date) has been attempted. Task 232.

    **IT LIVES IN `after_guards`, NOT IN A COLUMN**, and that is a reading of
    the schema rather than a preference: `jobs` has a fixed column set
    (`id, key, ts, updated_at, writer, schedule, misfire_policy, after_guards,
    last_start, last_end, last_status, running_pid, wall_cap_s`) and the store
    REFUSES an unknown key rather than silently dropping it -- the first cut of
    232 put `attempts` at the top level and `Store.set` raised `ColumnError`.
    `after_guards` is already the detail blob the row carries for exactly this
    kind of thing, so the count needs no migration and rides where
    `/health.nightly` already renders it.

    **ABSENT READS AS 0, AND THE DIRECTION IS OVER-OFFERING, NOT
    UNDER-RETRYING.** This paragraph said the opposite of its own code until
    2026-10-22, in both halves, and gx10-1 found it by sizing the bound FROM
    this sentence while answering results 232 section 6.2: a reader deciding
    the attempt ceiling reads here first.

    What actually happens: a stamp written before 232 carries no `attempts`
    key, so this returns 0, and `after_guards`' rewrite at `:589` is
    `attempts_of(prior) + 1` = **1**. The pre-232 failure is therefore NOT
    counted, and the leg gets `RETRY_MAX_ATTEMPTS` post-232 offers rather than one
    fewer -- it over-offers by one. Behaviour is unaffected and arguably right
    (over-offering an owed date is the harmless direction), which is exactly
    why nothing else caught it.

    **AND `ABSENT` IS NOT `0` TO A READER, only to this function.** A repair or
    a census that prints `attempts: 0` for such a leg is printing this
    function's DEFAULT and not a reading, so anything that reasons about the
    count prints the key's PRESENCE beside its value.
    """
    if not isinstance(row, Mapping):
        return 0
    guards = row.get("after_guards")
    if isinstance(guards, Mapping):
        return int(guards.get("attempts") or 0)
    return 0


def carried(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 564: has a hold ever carried this (faculty, date) over a night?"""
    guards = row.get("after_guards") if isinstance(row, Mapping) else None
    return isinstance(guards, Mapping) and guards.get(CARRIED_KEY) is True


def carried_days(store: StoreLike, faculties: Sequence[Faculty],
                 before: date) -> dict[date, list[Faculty]]:
    """BRIEF 564: the dates BEFORE `before` a hold has carried, by leg, for
    the legs still open (not success, not abandoned). One `jobs` query on
    the open statuses; a store that cannot answer it gives none (the
    lookback walks still run)."""
    by_key = {stamp_name(f.name, before, cadence=f.cadence).rsplit("@", 1)[0]: f
              for f in faculties}
    try:
        rows = store.query("jobs", where={"last_status": [
            STATUS[DEFERRED], STATUS[FAILED], STATUS[TIMEOUT]]})
    except Exception:  # noqa: BLE001 - a read must never kill the window
        log.warning("nightly: the carried-date read failed", exc_info=True)
        return {}
    out: dict[date, list[Faculty]] = {}
    for r in rows or []:
        prefix, _, when = str(r.get("key") or "").rpartition("@")
        f = by_key.get(prefix)
        if f is None or not carried(r):
            continue
        try:
            day = date.fromisoformat(when)
        except ValueError:
            continue
        if day < before and f not in out.setdefault(day, []):
            out[day].append(f)
    return {d: fs for d, fs in out.items() if fs}


def retryable(store: StoreLike, faculty: str, day: date, *,
              cadence: str = "nightly",
              max_attempts: int = RETRY_MAX_ATTEMPTS) -> bool:
    """May `day` be offered to `faculty` again? Task 232 step 2.

    True when the leg has a stamp that is NOT success and has been attempted
    fewer than `max_attempts` times. False for a leg that never ran at all on that
    date -- a date with no stamp is not a retry, it is a night that did not
    happen.

    **WHAT THIS DOCSTRING USED TO ARGUE, AND WHY IT WAS WRONG.** It ended
    "and offering every such date would re-run the whole history", and on
    2026-10-22 I quoted that to gx10-1 as the reason `RETRY_MAX_DAYS`' lookback
    must stay narrow. It cannot be that reason: **the `if not row` on the line
    below already refuses every unstamped date**, so a wider lookback can only
    reach dates that HAVE a stamp, and gx10-1 measured what those are -- two
    rows (`nightly:becoming@2026-09-28`, `nightly:people@2026-09-12`) against
    869 `nightly:%` legs, every other one `success`. Not the history; two rows.

    So the sentence described a hazard this function was already closed
    against, and it was read later as evidence FOR a bound. The bound does stay
    -- widening a nightly constant permanently to repair two frozen September
    rows is the wrong instrument -- but it stays for that reason and not for
    this one.

    **THE SECOND REASON THIS PARAGRAPH GAVE IS NOW GONE (249).** It also said
    "`RETRY_MAX_DAYS` is also an ATTEMPT count, so the lookback cannot move
    without moving the ceiling". That was true, and it was a property of the
    conflation rather than of the design: the lookback and the ceiling are
    `RETRY_LOOKBACK_DAYS` and `RETRY_MAX_ATTEMPTS` now and move
    independently. Kept rather than deleted because a justification that
    stops holding is worth a reader seeing retired, and because this is the
    second time in one docstring that a sentence outlived its reason.
    """
    row = stamp_row(store, faculty, day, cadence=cadence)
    if not row or row.get("last_status") == STATUS[DONE]:
        return False
    if row.get("last_status") == STATUS[ABANDONED]:
        return False
    return attempts_of(row) < max_attempts


def abandon_exhausted(store: StoreLike, today: date, *, writer: str,
                      faculties: Sequence[Faculty] | None = None,
                      max_attempts: int = RETRY_MAX_ATTEMPTS,
                      lookback_days: int = ABANDON_LOOKBACK_DAYS,
                      ) -> dict[str, list[str]]:
    """Stamp `abandoned` on every leg that used its last offer. Task 232 step 2.

    A GAP ITS DEPENDANTS CAN SEE, which is the whole point of the bound: a
    date that stops being retried must say so, or it reverts to the state 232
    exists to fix -- a dated row frozen at `error` that nobody reads and
    nothing will ever touch again. `abandoned` is terminal, `retryable`
    refuses it, and `stamped` still reads it as not-success so the gap stays
    visible to `/health.nightly` and to `digest.gaps`.

    Run BEFORE the owed pass, so a leg promoted here is not also offered this
    night: the promotion and the offer read the same `attempts`, and doing
    them in the other order would spend a fourth attempt on a leg the bound
    had already retired.

    **`abandoned` IS WIDER THAN THIS FUNCTION'S OWN PATH (305).** The first
    line of this docstring -- "every leg that used its last offer" -- is the
    NARROWER ORIGINAL CASE, kept and not replaced: it describes what this
    walk writes, and keeping it is what makes the second case legible as a
    widening rather than as the definition having always been loose. The
    state as a whole is terminal and not success, reached either way:

    * **EXHAUSTED BY ATTEMPTS** -- this walk. `abandoned_after` is a genuine
      count (`attempts_of(row)`, at or above `max_attempts`) and
      `abandoned_reason` reads "owed for N attempts and never completed".
    * **RETIRED BY A ONE-OFF REPAIR** that names its reason in
      `abandoned_reason`. 249's repair retired two legs this way on
      2026-10-29T20:30:28.583Z -- `nightly:becoming@2026-09-28` (held call,
      nothing answered) and `nightly:people@2026-09-12` (a real 904.6 s
      timeout) -- both of which predate 232 and were NEVER OFFERED, 31 and 47
      days outside both walks. `abandoned_after` is whatever `attempts_of`
      returns, which for them is **0**: that function's DEFAULT for an absent
      `attempts` key, written as an integer with the key still absent. So
      `abandoned_after: 0` is not a count of spent offers and not a defect;
      it is the reading, and the row's own `abandoned_reason` names the
      repair, the ruling behind it and that leg's reading.

    **THE ROWS STAY AND NO `retired` STATE EXISTS.** An amendment proposing
    one landed twenty seconds after the write and was withdrawn (origin
    `f048d2d27`): the definition moved, the rows did not, and nothing was
    migrated. This function is unchanged by 305 -- it still retires only the
    first case, and nothing in the tree writes the second (the repair is a
    one-off under `bench/249/`). What changed is that `retryable`, `stamped`
    and the dependants' gap view now have a definition that is true of every
    row they will meet. (Planning's ruling of 2026-10-29; results 232's 6.2
    note, results 249's 5.1, 5.2 and 9.2, brief 305.)

    Returns `{date: [faculty, ...]}` for what it retired, for the caller's log.
    """
    chosen = faculties if faculties is not None else registry()
    out: dict[str, list[str]] = {}
    #: 249: the `+ 1` is IN THE DERIVED CONSTANT now, not here. It read as
    #: part of the walk, which is how one parameter came to mean two things
    #: inside one function -- a conflation no caller could undo by passing
    #: an argument, because there was only one to pass.
    #: BRIEF 564: and a date a hold carried past the lookback, oldest first.
    walk: dict[date, list[Faculty]] = carried_days(
        store, chosen, today - _dt.timedelta(days=lookback_days))
    for back in range(lookback_days, 0, -1):
        walk[today - _dt.timedelta(days=back)] = list(chosen)
    for day in sorted(walk):
        retired: list[str] = []
        for f in walk[day]:
            row = stamp_row(store, f.name, day, cadence=f.cadence)
            if not row:
                continue
            status = row.get("last_status")
            if status in (STATUS[DONE], STATUS[ABANDONED]):
                continue
            if attempts_of(row) < max_attempts:
                continue
            value = dict(row)
            guards = dict(value.get("after_guards") or {})
            guards["abandoned_after"] = attempts_of(row)
            guards["abandoned_reason"] = (
                f"owed for {max_attempts} attempts and never completed; "
                f"last status {status}")
            value["after_guards"] = guards
            value["last_status"] = STATUS[ABANDONED]
            for column in ("id", "key", "ts", "updated_at", "writer"):
                value.pop(column, None)
            try:
                store.set("jobs", stamp_name(f.name, day, cadence=f.cadence),
                          value, writer=writer)
                retired.append(f.name)
            except Exception:  # noqa: BLE001 - a stamp write must not kill the window
                log.warning("nightly: abandon stamp failed for %s @ %s",
                            f.name, day, exc_info=True)
        if retired:
            out[day.isoformat()] = retired
    return out


def owed_dates(store: StoreLike, today: date, *,
               faculties: Sequence[Faculty] | None = None,
               lookback_days: int = RETRY_LOOKBACK_DAYS,
               max_attempts: int = RETRY_MAX_ATTEMPTS) -> dict[str, list[str]]:
    """Dates BEFORE `today` that legs still owe and may still be offered.

    **THE DEFECT THIS EXISTS FOR.** `arm_resume` only ever targets the date of
    the window it is standing in (`brain/scheduler/nightly.py`, the
    `if not (begin <= now < finish): return None` guard), so a leg that failed
    at the window's end, or at a boot catch-up outside any window, is never
    offered its date again -- the next window targets the next date, and the
    dated one-shot row `nightly:<leg>@<date>` keeps its `error` for ever.
    Twenty green legs beside one red is the shape nobody reads.

    Returns `{date.isoformat(): [faculty, ...]}` for the `lookback_days` days
    before `today`, oldest first, so the caller runs the oldest owed date
    first and a backlog drains in order rather than by luck.
    """
    chosen = faculties if faculties is not None else registry()
    out: dict[str, list[str]] = {}
    #: BRIEF 564: a date a hold carried stays due past the lookback: a held
    #: night spends neither an attempt nor a day of it. Oldest first still.
    walk: dict[date, list[Faculty]] = carried_days(
        store, chosen, today - _dt.timedelta(days=lookback_days))
    for back in range(lookback_days, 0, -1):
        walk[today - _dt.timedelta(days=back)] = list(chosen)
    for day in sorted(walk):
        names = [f.name for f in walk[day]
                 #: **249: THIS PASSED THE LOOKBACK AS THE ATTEMPT CEILING.**
                 #: One name meant two things, so the single argument this
                 #: function had was handed to a parameter that wanted the
                 #: other one. The two happened to be equal at 3, which is
                 #: why it never showed: moving the lookback alone would
                 #: have silently moved every leg's attempt ceiling with it.
                 if retryable(store, f.name, day, cadence=f.cadence,
                              max_attempts=max_attempts)]
        names += _unrun_dependants(store, chosen, day, names)
        if names:
            out[day.isoformat()] = names
    return out


def _unrun_dependants(store: StoreLike, chosen: Sequence[Faculty], day: date,
                      offered: Sequence[str]) -> list[str]:
    """BRIEF 564: the legs after an offered one that never ran for `day`.

    A leg deferred by a hold leaves the legs that read it unrun and unstamped
    (the pool's loop ends them as not run), and an unstamped date is not a
    retry, so the next night offered the held leg alone and its integrators
    never ran for that date. Offered with it, in registry order; a leg with
    any stamp for the date is `retryable`'s to judge, not this."""
    if not offered:
        return []
    reach, extra = set(offered), []
    for f in sorted(chosen, key=lambda g: g.order):
        if f.name in reach or not any(d in reach for d in f.deps):
            continue
        if stamp_row(store, f.name, day, cadence=f.cadence) is None:
            reach.add(f.name)
            extra.append(f.name)
    return extra


# ------------------------------------------------- the gateway, from a child


#: BRIEF 561: the one request down a child's pipe that is not a model call:
#: wait for the gateway's hold to lift (`GatewayProxy.wait_free`).
WAIT_FREE = "wait_free"


class GatewayProxy:
    """A faculty's model gateway, from inside its own process.

    A spawned child cannot hold the brain's `ModelGateway`: the gateway is an
    async httpx client on the brain's event loop, and -- more to the point --
    the yield rule lives on that object. `ModelGateway._check_ambient_hold`
    refuses a Tier A request at priority >= 1 while the robot speaks
    (`brain/gateway/gateway.py`, task 14 Part D.10), and a child with its own
    client would be exactly the second ambient consumer that defect D-D1
    caught running under the robot's own audio.

    So the call is an RPC: the child sends the request down its pipe, the
    parent issues it on the real gateway with the faculty's `tier` and
    `priority` **forced by the pool**, and the reply comes back. A hold on the
    parent raises there and arrives here as `GatewayHeld`. BRIEF 562: every
    faculty takes it through the one wait (`becoming.through_holds`: one
    sleeping `wait_free`, bounded by the window's end, then the call again);
    only a hold the window outlasts writes "held" into its outcome.
    """

    def __init__(self, send: Callable[[dict], dict], tier: str, priority: int) -> None:
        self._send = send
        self.tier = tier
        self.priority = priority

    def complete_json(
        self,
        messages: Sequence[Mapping[str, Any]],
        schema: Mapping[str, Any],
        *,
        schema_name: str = "response",
        max_tokens: int | None = None,
        deadline_s: float | None = None,
        consumer: str = "nightly",
    ) -> dict[str, Any]:
        return self._call({
            "method": "complete_json",
            "messages": [dict(m) for m in messages],
            "schema": dict(schema),
            "schema_name": schema_name,
            "max_tokens": max_tokens,
            "deadline_s": deadline_s,
            "consumer": consumer,
        })

    def stream_json(
        self,
        messages: Sequence[Mapping[str, Any]],
        schema: Mapping[str, Any],
        *,
        schema_name: str = "response",
        max_tokens: int | None = None,
        deadline_s: float | None = None,
        consumer: str = "nightly",
    ) -> dict[str, Any]:
        """`complete_json`, streamed. Same request, same schema, same reply.

        Task 18 Part F.7, finding F3. The only difference a faculty can see is
        that nothing comes back until the object is parsed -- the deltas are
        consumed in the parent, which is where the gateway lives. What the
        stream buys is the parent's: the first delta flags the call **past its
        prefill**, and a call past its prefill that asked for the
        `past_prefill` exemption is not aborted when someone starts speaking
        (Part E). A `complete_json` has no such moment, so a 90 s call that had
        been decoding for 50 s still reported `past_prefill: false` on the
        night of 2026-09-06 (F.3).

        The pool's parent falls back to `complete_json` if its gateway has no
        streaming JSON path, so a faculty that asks for this always gets an
        answer of the same shape.
        """
        return self._call({
            "method": "stream_json",
            "messages": [dict(m) for m in messages],
            "schema": dict(schema),
            "schema_name": schema_name,
            "max_tokens": max_tokens,
            "deadline_s": deadline_s,
            "consumer": consumer,
        })

    def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        max_tokens: int | None = None,
        deadline_s: float | None = None,
        consumer: str = "nightly",
    ) -> str:
        out = self._call({
            "method": "complete",
            "messages": [dict(m) for m in messages],
            "max_tokens": max_tokens,
            "deadline_s": deadline_s,
            "consumer": consumer,
        })
        return str(out.get("text") or "")

    def wait_free(self) -> bool:
        """BRIEF 561: ONE sleeping wait, in the parent, for the gateway's hold
        to lift (`SpeechHold.on_release`), bounded by the window's end. True
        when it lifted; False when the window ended first or the pool has no
        such signal (the caller then yields). Never a model call."""
        reply = self._send({"method": WAIT_FREE, "tier": self.tier,
                            "priority": self.priority})
        return bool(reply.get("ok") and reply.get("free"))

    def _call(self, req: dict[str, Any]) -> dict[str, Any]:
        req["tier"] = self.tier
        req["priority"] = self.priority
        reply = self._send(req)
        if reply.get("ok"):
            return ModelReply(reply.get("value") or {},
                              finish_reason=reply.get("finish_reason"))
        if reply.get("held"):
            raise GatewayHeld(str(reply.get("error") or "the robot is speaking"))
        raise GatewayFailed(str(reply.get("error") or "gateway call failed"),
                            kind=str(reply.get("kind") or ""),
                            finish_reason=reply.get("finish_reason"),
                            reply_chars=reply.get("reply_chars"))


class ModelReply(dict):
    """BRIEF 555: a faculty's successful reply, with the engine's
    `finish_reason` that crossed the pipe beside it (None from a gateway
    that sent none). A `dict` to every faculty."""

    def __init__(self, value: Mapping[str, Any] = (), *,
                 finish_reason: str | None = None) -> None:
        super().__init__(value)
        self.finish_reason = finish_reason


def served_reply(value: Any) -> dict[str, Any]:
    """BRIEF 555: a parent-side call's success as the pipe carries it: the
    reply as a plain object, and beside it the finish reason the brain's
    gateway put on it (`JsonReply.finish_reason`; None for anything else)."""
    finish = getattr(value, "finish_reason", None)
    return {"ok": True, "value": dict(value) if isinstance(value, Mapping) else value,
            "finish_reason": finish if isinstance(finish, str) else None}


class GatewayFailed(RuntimeError):
    """The parent's gateway refused or errored on a faculty's call.

    BRIEF 553: what the parent's exception said of the reply crosses with
    it (`failure_reply`): `kind` is its class name (`BadJson`), and for a
    reply that did not parse, the engine's `finish_reason` (`"length"` is a
    reply its `max_tokens` cut) and the reply's length in characters. The
    live night of 2026-11-18 lost both at the pipe, so a cut reply could not
    be told from a malformed one."""

    def __init__(self, message: str = "", *, kind: str = "",
                 finish_reason: str | None = None, reply_chars: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.finish_reason = finish_reason
        self.reply_chars = reply_chars


def failure_reply(exc: BaseException) -> dict[str, Any]:
    """BRIEF 553: a parent-side call's failure as the pipe carries it: the
    error's words as before, and its class, `finish_reason` and reply length
    (a `BadJson` carries `raw` and `finish_reason`; anything else, None)."""
    name = type(exc).__name__
    raw = getattr(exc, "raw", None)
    #: BRIEF 599 (decision 216): a call aborted because a reply was coming
    #: (or his voice admitted) is the gateway giving his turn the model, as a
    #: hold is: the child waits it out and asks again, and a window that ends
    #: first is a held leg, never an attempt (564).
    held = name in ("AmbientHeld", "AmbientAborted")
    return {"ok": False, "held": held, "error": f"{name}: {exc}",
            "kind": name, "finish_reason": getattr(exc, "finish_reason", None),
            "reply_chars": len(raw) if isinstance(raw, str) else None}


class GatewayHeld(GatewayFailed):
    """`AmbientHeld` from the parent: the robot is speaking (6.1's yield rule)."""


# --------------------------------------------------------------- the child


def _child(conn: Any, factory: Callable[[], StoreLike], f: Faculty,
           digest_data: dict, gaps: dict, upstream: dict,
           day: date, session_id: str = "",
           window_end: float | None = None) -> None:  # pragma: no cover - runs in the spawned child
    """The spawned process' whole life: open a store, run one faculty, send.

    Nothing is raised out of here: the pipe carries `("done", ok, ...)` and
    the parent turns a `False` into the `failed` state.
    """
    def send(req: dict) -> dict:
        conn.send(("call", req))
        kind, payload = conn.recv()
        if kind != "reply":  # pragma: no cover - the parent never reorders
            raise GatewayFailed(f"unexpected {kind!r} from the pool")
        return payload

    try:
        store = factory()
        digest = Digest(
            target_date=day,
            data=dict(digest_data or {}),
            gateway=GatewayProxy(send, f.tier, f.priority),
            tier=f.tier,
            priority=f.priority,
            upstream=dict(upstream or {}),
            gaps=dict(gaps or {}),
            session_id=str(session_id or ""),
            window_end=window_end,
        )
        result = f.run(store, digest, day)
        outcome = dict(result) if isinstance(result, Mapping) else {"result": result}
        conn.send(("done", True, outcome, dict(digest.data)))
    except BaseException as exc:  # noqa: BLE001 - the failure is the row
        with contextlib.suppress(Exception):
            conn.send(("done", False, {
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc()[-1000:],
            }, None))
    finally:
        with contextlib.suppress(Exception):
            conn.close()


def _terminate(proc: Any) -> int | None:  # pragma: no cover - timing
    """SIGTERM, 5 s grace, SIGKILL, 10 s wait. The rules' two-stage kill.

    Verbatim from the per-job hard timeout row: "SIGTERM the process group,
    5 s grace, SIGKILL, 10 s wait; exit 124 recorded"
    (`scheduler.py:34,255-258,262-281`), with the reason -- SIGTERM first
    "lets an engine flush partial state". It signals ONE child; the pool, the
    brain and the other faculties are untouched, which is the whole reason
    this is a process per faculty and not a `ProcessPoolExecutor`.
    """
    if proc.is_alive():
        proc.terminate()
        proc.join(TERM_GRACE_S)
    if proc.is_alive():
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            with contextlib.suppress(Exception):
                os.kill(proc.pid, 9)
        proc.join(KILL_WAIT_S)
    return proc.exitcode


# ---------------------------------------------------------------- the pool


#: What a runner returns: state, outcome, the digest it wrote (or None), exit code.
RunnerResult = tuple[str, dict, "dict | None", "int | None"]


def inline_runner(
    gateway_call: Callable[[dict], dict] | None = None,
    *,
    timeout: bool = True,
) -> Callable[[Faculty, StoreLike, Digest, date], RunnerResult]:
    """Run a faculty without spawning, honouring its timeout as far as a thread can.

    Two uses: the tests' seam (a fake store and a fake clock need no pickling),
    and the fallback for a box where spawning is not available.

    THE TIMEOUT IS AN ABANDONMENT, NOT A KILL, and the difference matters.
    Task 18 A.10 item 8 recorded that this runner had no timeout at all, so a
    faculty that hung hung the whole window. It now runs the faculty on a
    daemon thread and stops waiting at `f.timeout_s`, which frees the window --
    but Python cannot kill a thread, so a hung faculty keeps running, keeps its
    store handle, and dies only with the process. The spawned runner really
    does kill its child; this one only stops waiting for it.

    That is worth having anyway: a window that records a timeout and moves on is
    strictly better than one that never ends, and the daemon flag means a leaked
    thread cannot keep the process alive. But it is why the shipped path spawns,
    and `timeout=False` restores the old blocking behaviour for a caller that
    would rather hang than leak.
    """
    import threading

    def run(f: Faculty, store: StoreLike, digest: Digest, day: date) -> RunnerResult:
        proxy = None
        if gateway_call is not None:
            def send(req: dict) -> dict:
                try:
                    return served_reply(gateway_call(req))
                except Exception as exc:  # noqa: BLE001
                    return failure_reply(exc)

            proxy = GatewayProxy(send, f.tier, f.priority)
        ctx = replace(digest, tier=f.tier, priority=f.priority, gateway=proxy,
                      data=dict(digest.data), gaps=dict(digest.gaps),
                      upstream=dict(digest.upstream))
        if not timeout or not f.timeout_s or f.timeout_s <= 0:
            try:
                result = f.run(store, ctx, day)
            except Exception as exc:  # noqa: BLE001 - the failure is the row
                return (FAILED, {"error": f"{type(exc).__name__}: {exc}"}, None, None)
            outcome = dict(result) if isinstance(result, Mapping) else {"result": result}
            return (DONE, outcome, dict(ctx.data), 0)

        box: dict[str, Any] = {}

        def call() -> None:
            try:
                box["result"] = f.run(store, ctx, day)
            except BaseException as exc:  # noqa: BLE001 - the failure is the row
                box["error"] = f"{type(exc).__name__}: {exc}"

        worker = threading.Thread(target=call, name=f"nightly:{f.name}", daemon=True)
        worker.start()
        worker.join(float(f.timeout_s))
        if worker.is_alive():
            # Still running, and it will keep running -- see the docstring. The
            # window stops waiting; the thread is a daemon so it cannot outlive
            # the process.
            log.warning("nightly: %s did not finish in %.0f s under the inline "
                        "runner; abandoning the wait (the thread keeps running)",
                        f.name, f.timeout_s)
            return (TIMEOUT, {"error": f"no result in {f.timeout_s:.0f} s "
                                       f"(inline runner: abandoned, not killed)"}, None, None)
        if "error" in box:
            return (FAILED, {"error": box["error"]}, None, None)
        result = box.get("result")
        outcome = dict(result) if isinstance(result, Mapping) else {"result": result}
        return (DONE, outcome, dict(ctx.data), 0)

    return run


class NightlyPool:
    """One window: the registry, in order, each faculty in its own process.

    `run(store, target_date=...)` is synchronous and blocking on purpose --
    the scheduler calls it through `asyncio.to_thread`, so the brain's loop
    keeps answering the robot while the night runs, and everything
    time-shaped inside is a `poll(deadline)` on a child rather than an await.
    """

    def __init__(
        self,
        *,
        store_factory: Callable[[], StoreLike] | None = None,
        gateway_call: Callable[[dict], dict] | None = None,
        faculties: Sequence[Faculty] | None = None,
        size: int = 2,
        timeouts: Mapping[str, float] | None = None,
        writer: str = "mind.nightly",
        window: tuple[str, str] = (WINDOW_START, WINDOW_END),
        runner: Callable[[Faculty, StoreLike, Digest, date], RunnerResult] | None = None,
        start_method: str = "spawn",
        session_id: str = "",
    ) -> None:
        self.store_factory = store_factory
        #: BRIEF 451: handed to every faculty on `Digest.session_id`.
        self.session_id = str(session_id or "")
        #: Parent-side, thread-safe, blocking. The wiring in `brain/app.py`
        #: submits it to the brain's loop; a test passes a fake. `None` means
        #: the window runs model-free and a faculty's call fails on its row.
        self.gateway_call = gateway_call
        self._faculties = list(faculties) if faculties is not None else None
        self.size = max(1, int(size))
        self.timeouts = dict(timeouts or {})
        self.writer = writer
        self.window = window
        #: `spawn` on the box: the brain is an asyncio process with threads
        #: (the gateway's client, the store's writer), and forking one of
        #: those inherits locks held by threads the child does not have. The
        #: tests use `fork`, where a faculty defined in the test module needs
        #: no pickling and the two-stage kill is still a real signal to a real
        #: process.
        self.start_method = start_method
        #: The test seam. The default spawns a process; a test passes an
        #: in-process runner so a fake store and a fake clock need no pickling.
        self._runner = runner or self._spawn_one
        #: BRIEF 867 (rider): a leg ending after the brain closed the pool
        #: (its shutdown, before `stop.store`) is not stamped: its stamp
        #: would be written to a closed store. The lock makes `close` wait
        #: for a stamp in flight, so none is written after it returns.
        self._stamp_lock = threading.Lock()
        self._closed = False
        self.last: dict[str, Any] = {}
        #: BRIEF 561: the gateway's own wait for a hold to lift, parent-side,
        #: blocking: `hold_wait(timeout_s) -> lifted` (the brain's
        #: `hold_waiter`). None: no signal, and a held leg yields.
        self.hold_wait: Callable[[float], bool] | None = None
        #: BRIEF 561: the open window's end (epoch seconds), set by the
        #: window that runs this pool; None outside a window, where a wait
        #: ends at once. The wait's bound: no counter caps it, this does.
        self.window_end: float | None = None

    # -------------------------------------------------------------- pieces

    def close(self) -> None:
        """BRIEF 867 (rider): no leg is stamped from now on; a stamp being
        written finishes first. The brain calls it before closing its store."""
        with self._stamp_lock:
            self._closed = True

    def faculties(self) -> list[Faculty]:
        """The registry (or this pool's own list) in run order, timeouts applied."""
        chosen = self._faculties if self._faculties is not None else registry()
        placed = sorted(enumerate(chosen), key=lambda t: (t[1].order, t[0]))
        out = []
        for _, f in placed:
            override = self.timeouts.get(f.name)
            out.append(replace(f, timeout_s=float(override)) if override else f)
        return out

    # ------------------------------------------------------- the spawn path

    def _serve(self, req: dict) -> dict:
        """One faculty's model call, issued by the parent. Tier and priority
        are the pool's, never the request's: a faculty cannot promote itself
        out of the yield rule."""
        if req.get("method") == WAIT_FREE:
            return self._wait_free()
        call = self.gateway_call
        if call is None:
            return {"ok": False, "error": "no gateway on this pool"}
        try:
            return served_reply(call(req))
        except Exception as exc:  # noqa: BLE001 - the failure is the faculty's
            return failure_reply(exc)

    def _wait_free(self) -> dict[str, Any]:
        """BRIEF 561: one sleeping wait on the gateway's hold, until the
        window's end. Never raises."""
        wait, end = self.hold_wait, self.window_end
        if wait is None:
            return {"ok": True, "free": False, "why": "no hold signal on this pool"}
        left = (end - time.time()) if end is not None else 0.0
        if left <= 0:
            return {"ok": True, "free": False, "why": "the window has closed"}
        t0 = time.monotonic()
        try:
            free = bool(wait(left))
        except Exception as exc:  # noqa: BLE001 - a broken wait is a yield
            log.warning("nightly: the wait for the gateway's hold failed (%s)", exc)
            free = False
        return {"ok": True, "free": free, "waited_s": round(time.monotonic() - t0, 3)}

    def _spawn_one(
        self, f: Faculty, store: StoreLike, digest: Digest, day: date
    ) -> RunnerResult:  # pragma: no cover - spawns a process
        if self.store_factory is None:
            raise RuntimeError("NightlyPool needs a store_factory to spawn")
        ctx = _mp.get_context(self.start_method)
        parent, child = ctx.Pipe(duplex=True)
        proc = ctx.Process(
            target=_child,
            args=(child, self.store_factory, f, digest.data, digest.gaps,
                  digest.upstream, day, digest.session_id, digest.window_end),
            name=f"nightly:{f.name}",
            daemon=False,
        )
        proc.start()
        child.close()
        deadline = time.monotonic() + f.timeout_s
        result: RunnerResult | None = None
        holds, waited = 0, 0.0
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                if not parent.poll(min(left, POLL_S)):
                    if not proc.is_alive() and not parent.poll(0):
                        result = (FAILED, {"error": f"child died (exit {proc.exitcode})"},
                                  None, proc.exitcode)
                        break
                    continue
                try:
                    message = parent.recv()
                except EOFError:
                    result = (FAILED, {"error": "child closed the pipe"}, None, proc.exitcode)
                    break
                kind = message[0]
                if kind == "call":
                    t0 = time.monotonic()
                    reply = self._serve(message[1])
                    parent.send(("reply", reply))
                    if message[1].get("method") == WAIT_FREE:
                        #: BRIEF 561: a wait for the gateway's hold is not
                        #: the leg's work: its wall moves by what it took
                        #: (the wait itself ends at the window's end).
                        waited += time.monotonic() - t0
                        deadline += time.monotonic() - t0
                    elif reply.get("held"):
                        holds += 1
                    continue
                _, ok, outcome, digest_out = message
                result = ((DONE if ok else FAILED), outcome, digest_out, proc.exitcode)
                break
        finally:
            with contextlib.suppress(Exception):
                parent.close()
        if holds:
            #: BRIEF 561: a hold is no failed call (no WARNING); one INFO line
            #: a leg, here in the brain, where INFO reaches the log.
            log.info("nightly: %s: %d held call(s), %.1f s waited for the gateway",
                     f.name, holds, waited)
        if result is None:
            code = _terminate(proc)
            return (TIMEOUT,
                    {"error": f"timed out after {f.timeout_s:g}s", "exit": code},
                    None, TIMEOUT_EXIT_CODE)
        proc.join(TERM_GRACE_S)
        if proc.is_alive():
            _terminate(proc)
        state, outcome, digest_out, _code = result
        return (state, outcome, digest_out, proc.exitcode)

    # ---------------------------------------------------------------- run

    def run(
        self,
        store: StoreLike,
        *,
        target_date: date,
        digest: dict[str, Any] | None = None,
        resume: bool = True,
        only: Iterable[str] | None = None,
        now: Callable[[], float] = time.time,
    ) -> dict[str, Any]:
        """Run the window for `target_date`. Returns the `/health.nightly` payload.

        Order is the registry's (`faculties.ORDER`, the rules' s1.2 table).
        `size` faculties may be in flight at once, and one starts only when
        every faculty it names in `deps` has reached a terminal state -- so
        becoming waits on the digest and opinions the way s4.4 says, and the
        integrators wait on becoming.

        A dependency that failed, timed out or was never registered does not
        skip the night: it puts a line in `digest.gaps`, the faculty runs with
        what exists, and the gap lands in the outcome and on the row (D1).

        A faculty already stamped `success` for this target date is `skipped`
        when `resume` is on. That is what makes a restart mid-window finish
        the night rather than repeat it.
        """
        chosen = self.faculties()
        wanted = set(only) if only is not None else None
        ctx = Digest(target_date=target_date, data=dict(digest or {}),
                     session_id=self.session_id)
        runs: dict[str, FacultyRun] = {
            f.name: FacultyRun(name=f.name, tier=f.tier, priority=f.priority) for f in chosen
        }
        by_name = {f.name: f for f in chosen}
        started_at = now()
        pending = [f.name for f in chosen]
        in_flight: dict[str, Any] = {}
        lock = threading.Lock()
        #: BRIEF 570: the legs that yielded and go to the back of `pending`.
        again: set[str] = set()
        passes: dict[str, int] = {}

        def terminal(name: str) -> bool:
            return runs[name].state in (DONE, FAILED, TIMEOUT, SKIPPED)

        def ready(name: str) -> bool:
            return all(dep not in runs or terminal(dep) for dep in by_name[name].deps)

        def work(f: Faculty, run: FacultyRun, ctx_snapshot: Digest) -> None:
            t0 = time.monotonic()
            try:
                state, outcome, digest_out, code = self._runner(f, store, ctx_snapshot, target_date)
            except Exception as exc:  # noqa: BLE001 - the failure is the row
                state, outcome, digest_out, code = (
                    FAILED, {"error": f"{type(exc).__name__}: {exc}"}, None, None)
            with lock:
                run.ms = (time.monotonic() - t0) * 1000.0
                run.ended = now()
                run.state, run.exit_code = failed_outcome(state, outcome), code
                state = run.state
                run.outcome = dict(outcome or {})
                if ctx_snapshot.gaps:
                    run.outcome = {**run.outcome, "gaps": dict(ctx_snapshot.gaps)}
                if state in (FAILED, TIMEOUT):
                    run.detail = str(run.outcome.get("error") or state)
                if digest_out:
                    ctx.data = dict(digest_out)
                ctx.upstream[f.name] = run.outcome
                passes[f.name] = passes.get(f.name, 0) + 1
                if state == DONE and run.outcome.get(YIELD_KEY) and self.window_end is not None:
                    #: BRIEF 570: a turn ended with work due and the window
                    #: open: not stamped, offered again after the others.
                    run.state = PENDING
                    again.add(f.name)
                    log.info("nightly: %s yields after pass %d with work due; offered "
                             "again after the other legs", f.name, passes[f.name])
                    return
            with self._stamp_lock:
                if self._closed:
                    #: The leg stays unstamped: the next start resumes it.
                    log.info("nightly: %s ended after the pool closed; not stamped",
                             f.name)
                    return
                stamp(store, run, target_date, writer=self.writer,
                      deps=f.deps, timeout_s=f.timeout_s, window=self.window,
                      cadence=f.cadence)

        while pending or in_flight:
            progressed = False
            for name in list(pending):
                if len(in_flight) >= self.size:
                    break
                run, f = runs[name], by_name[name]
                if wanted is not None and name not in wanted:
                    run.state, run.detail = SKIPPED, "not in this run's set"
                    #: BRIEF 471: a leg left out of the set that already ran
                    #: for this date hands on its stamped outcome, as the
                    #: resume guard below does, so a dependant run alone
                    #: (`only=`) does not record a finished leg as a gap.
                    prior = stamp_row(store, name, target_date, cadence=f.cadence) \
                        if stamped(store, name, target_date, cadence=f.cadence) else None
                    detail = (prior or {}).get("after_guards") or {}
                    if isinstance(detail, Mapping) and detail.get("outcome"):
                        run.outcome = dict(detail["outcome"])
                        ctx.upstream[name] = run.outcome
                    pending.remove(name)
                    progressed = True
                    continue
                if resume and name not in passes and stamped(store, name, target_date,
                                                             cadence=f.cadence):
                    prior = stamp_row(store, name, target_date, cadence=f.cadence) or {}
                    detail = prior.get("after_guards") or {}
                    run.state = SKIPPED
                    run.detail = ("already done for this target week"
                                  if f.cadence == "weekly"
                                  else "already done for this target date")
                    run.outcome = dict(detail.get("outcome") or {}) if isinstance(
                        detail, Mapping) else {}
                    ctx.upstream[name] = run.outcome
                    pending.remove(name)
                    progressed = True
                    continue
                if not ready(name):
                    continue
                snapshot = replace(
                    ctx, gaps=self._gaps(f, runs), tier=f.tier, priority=f.priority,
                    upstream=dict(ctx.upstream), data=dict(ctx.data),
                    window_end=self.window_end)
                run.started = now()
                run.state = RUNNING
                thread = threading.Thread(
                    target=work, args=(f, run, snapshot), name=f"nightly:{name}", daemon=True)
                in_flight[name] = thread
                pending.remove(name)
                progressed = True
                thread.start()
            for name, thread in list(in_flight.items()):
                if not thread.is_alive():
                    thread.join()
                    del in_flight[name]
                    progressed = True
                    if name in again:
                        #: BRIEF 570: at the BACK, so every leg still pending
                        #: is started before its next pass.
                        again.discard(name)
                        pending.append(name)
            if not progressed:
                if not in_flight:  # pragma: no cover - a dependency cycle
                    for name in pending:
                        runs[name].state = SKIPPED
                        runs[name].detail = "dependency cycle; not run"
                    pending.clear()
                    break
                time.sleep(POLL_S)

        payload = {
            "window": f"{self.window[0]}-{self.window[1]}",
            "target_date": target_date.isoformat(),
            "started": started_at,
            "ended": now(),
            "size": self.size,
            "digest": bool(ctx.data),
            "faculties": [runs[f.name].as_dict() for f in chosen],
        }
        self.last = payload
        return payload

    @staticmethod
    def _gaps(f: Faculty, runs: Mapping[str, FacultyRun]) -> dict[str, str]:
        """D1's explicit dep policy: run with what exists, record the gap."""
        gaps: dict[str, str] = {}
        for dep in f.deps:
            prior = runs.get(dep)
            if prior is None:
                gaps[dep] = "not registered"
            elif prior.state in (FAILED, TIMEOUT):
                gaps[dep] = f"{prior.state}: {prior.detail or 'no detail'}"
            elif prior.state == SKIPPED and not prior.outcome:
                gaps[dep] = f"skipped: {prior.detail or 'no detail'}"
            elif prior.state == PENDING:
                gaps[dep] = "did not run"
        return gaps


__all__ = [
    "CARRIED_KEY",
    "carried",
    "carried_days",
    "held_names",
    "held_over",
    "DAY_BOUNDARY_HOUR",
    "DEFAULT_TIMEOUT_S",
    "DONE",
    "FACULTIES",
    "FAILED",
    "Digest",
    "Faculty",
    "FacultyRun",
    "GatewayFailed",
    "GatewayHeld",
    "WAIT_FREE",
    "YIELD_KEY",
    "GatewayProxy",
    "NightlyPool",
    "OK_KEY",
    "failed_outcome",
    "failure_reply",
    "ModelReply",
    "served_reply",
    "inline_runner",
    "PENDING",
    "RUNNING",
    "SKIPPED",
    "STATUS",
    "TIMEOUT",
    "TIMEOUT_EXIT_CODE",
    "WINDOW_END",
    "WINDOW_START",
    "cron_at",
    "get",
    "missing_for",
    "parse_window",
    "register",
    "registry",
    "stamp",
    "stamp_name",
    "week_of",
    "stamp_row",
    "stamped",
    "stamps_for",
    "target_date_for",
    "unregister",
    "window_bounds",
]
