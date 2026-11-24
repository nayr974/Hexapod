"""The scrobble job: consult Roon's status, then read, then record.

`REWRITE-PLAN.md` 6.4, the sentence this module is:

> Music scrobbling and the briefing fetch are scheduler jobs that consult the
> integration's reachability first and record "skipped, unreachable" in the
> ledger instead of failing.

The briefing's half of that sentence was built in task 12 Part D and lives with
its integration (`brain/integrations/briefing.py`, `briefing_fetch` on
`17 */3 * * *`); task 18 Part D only widened its cache. This is the other half.

**The job table.**

| job | `mind_music_scrobble` |
|---|---|
| cadence | `*/10 6-23 * * *`, misfire `skip`, `quiet`, not ambient |
| consults | `state.integration.roon` |
| writes | `state.mind.music`; one `ledger` row per track |
| model | none |

The cadence is `docs/rules/mind-faculties.md` s1.1 verbatim -- job
`music-scrobble`, `*/10 6-23`, misfire `skip`, `model: false`
(`jobs.yaml:46-50`) -- and the hours are the rule's own: nobody scrobbles the
night, and the port did not widen them the way `presence-log` was widened in
June, because a scrobble is about the household's day rather than the room's
occupancy.

**Why it is a `mind_loop` job and not an integration job.** The briefing fetch
is a network call whose only consumer is its own cache; the scrobble is a
*reading of the world that the mind keeps*, in the mind's store rows, read by
becoming's corpus (s4.2 §4), by the daily digest's Music row (s20), by
predict's digest ("music (scrobble within 45 min)", s9) and by rhythm's
music-on window. Task 14 put every such tick on the mind's loop, and task 18
Part C's `reflective.py` registers its own the same way, from the same
`MindLoop.attach`.

**What "quiet" costs and buys.** `JobSpec.quiet` keeps the `jobs` row -- what
the job is, when it last ran, how it ended -- and writes no `ledger` history
(task 12 Part D). The job fires 103 times a day and, on a box with no Roon
core, refuses 103 times; `ledger` is never pruned (`docs/contracts/store.md`
rule 2). So the refusal is recorded in **`state.mind.music.last_check`** every
time, and in the `ledger` only when the reason *changes* -- which is exactly
the shape task 12 chose for the integration status itself ("one row per
transition, because rule 2 never prunes it"). D11 asked for the skip to be
recorded, not for it to be recorded a hundred times a day.

**The stub is the tested path.** There is no Roon transport in this port
(`brain/integrations/roon.py`, `NOT_BUILT`), so the shipped reader answers
`None` and the job records "skipped, no transport". The tests inject a stub
core in its place -- the way task 12 Part D tested Home Assistant against an
`httpx.MockTransport` -- and that injected path is the one every scrobble rule
is asserted on.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from mind.common import append_ledger

from mind import music as music_engine

from ..integrations import roon as roon_module
from ..scheduler.jobs import JobSpec

log = logging.getLogger("brain.mind_loop.briefing_music")

WRITER = "brain.mind_loop.music"

SCROBBLE_JOB = "mind_music_scrobble"

#: s1.1 / `jobs.yaml:46-50`: job `music-scrobble`, `*/10 6-23`, misfire skip.
SCROBBLE_CRON = "*/10 6-23 * * *"

#: The read's own cap (`roon.NOW_TIMEOUT_S`, s22's 30 s) plus the store writes.
SCROBBLE_WALL_CAP_S = roon_module.NOW_TIMEOUT_S + 15.0

#: `state.integration.roon` (`docs/contracts/store.md`, task 12 Part D). Read,
#: never written, by this module: `brain.integrations` is its sole writer.
ROON_STATE = "integration." + roon_module.NAME

#: `mind/music.py`'s: the scrobble ledger rows and the briefing fetch's rows
#: share `integration`, the `ledger.source` the schema already allows for an
#: integration's reading of the world.
LEDGER_SOURCE = music_engine.LEDGER_SOURCE


@dataclass
class MusicConfig:
    """`BRAIN_MIND_SCROBBLE`, and the zone the reading is taken from."""

    scrobble: bool = True
    zone: str = roon_module.ZONE_DEFAULT

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> MusicConfig:
        import os

        get = (env if env is not None else dict(os.environ)).get
        raw = get("BRAIN_MIND_SCROBBLE")
        enabled = cls.scrobble if raw in (None, "") else str(raw).strip().lower() in (
            "1", "true", "yes", "on"
        )
        # The zone knob lives in `integrations.env` beside `ROON_CORE` (s22's
        # `MUSIC_ZONE`); the environment is the fallback for a process that has
        # no integrations file, which is every test.
        return cls(scrobble=enabled,
                   zone=get(roon_module.MUSIC_ZONE_KEY) or cls.zone)


class MusicJobs:
    """The scrobbler, over one `MindLoop`'s store and clock."""

    def __init__(self, mind: Any, config: MusicConfig | None = None,
                 *, source: Any = None) -> None:
        self.mind = mind
        self.store = mind.store
        self.config = config or MusicConfig.from_env()
        #: The reader. `source` is the test's stub core; the shipped default is
        #: `roon.stub_now_playing`, which answers nothing and says why.
        self.reader = roon_module.RoonNowPlaying(
            self.config.zone,
            source=source if source is not None
            else getattr(mind, "roon_now_playing", None),
        )
        self.counters: dict[str, int] = {}
        #: BRIEF 510: the source's link and its zone events. `_source` keeps
        #: the object whose `link()` and `listen()` 510's source carries; a
        #: stub or a test's core has neither, and reads as before.
        self._source = self.reader._source
        #: The loop the zone events are handed to, captured at the first
        #: tick (the client, and so its events, exist only after one).
        self._loop: Any = None
        listen = getattr(self._source, "listen", None)
        if callable(listen):
            listen(self._on_track)

    # ------------------------------------------------------------ helpers

    def now(self) -> float:
        return float(self.mind.now())

    def _bump(self, name: str) -> None:
        self.counters[name] = self.counters.get(name, 0) + 1

    def roon_status(self) -> dict[str, Any]:
        """`state.integration.roon`, or `{}` when nothing has probed yet."""
        try:
            row = self.store.get("state", ROON_STATE)
        except Exception:  # noqa: BLE001 - a reader never kills a tick
            log.warning("music: %s could not be read", ROON_STATE, exc_info=True)
            return {}
        payload = (row or {}).get("json")
        return dict(payload) if isinstance(payload, Mapping) else {}

    def _skip(self, reason: str, detail: str = "") -> dict[str, Any]:
        """Record "skipped, <reason>" and, on a change of reason, one row.

        The transition rule is the module docstring's: `state` every time,
        `ledger` when the reason changes, because rule 2 never prunes.
        """
        before = (music_engine.state_row(self.store).get("last_skip") or {})
        outcome = music_engine.skipped(
            self.store, reason, self.now(), detail=detail, writer=WRITER
        )
        self._bump(f"skipped:{reason}")
        if str(before.get("reason") or "") != reason:
            append_ledger(self.store, LEDGER_SOURCE, {
                "event": "scrobble_skipped", "job": SCROBBLE_JOB,
                "reason": reason, "detail": detail, "was": before.get("reason"),
            }, writer=WRITER)
            log.info("music scrobble: skipped, %s%s", reason,
                     f" ({detail})" if detail else "")
        return {"job": SCROBBLE_JOB, "status": "skipped", **outcome}

    def link(self) -> dict[str, Any] | None:
        """BRIEF 510: `{state, why, since}` off the source, or None if it has
        no link (the stub, a test's core)."""
        reader = getattr(self._source, "link", None)
        if not callable(reader):
            return None
        try:
            return dict(reader())
        except Exception:  # noqa: BLE001 - a reader never kills a tick
            log.warning("music: the link could not be read", exc_info=True)
            return None

    # ------------------------------------------------------- 510: the events

    def _on_track(self, reading: Mapping[str, Any]) -> None:
        """A zone change, on the Roon client's socket thread. Handed to the
        loop: the store is written there, as every tick writes it."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(self.record_change, dict(reading))

    def record_change(self, reading: Mapping[str, Any]) -> dict[str, Any]:
        """One zone change: s22's rule, applied the moment it happens.

        The same `music.scrobble` the tick calls, so a track is one row
        whichever saw it first, and a stop is the `last_check` that ends
        `music.playing` (brief 509's label) at once rather than at the next
        tick. Never raises.
        """
        if not self.config.scrobble:
            return {"status": "off"}
        try:
            outcome = music_engine.scrobble(self.store, reading, self.now(),
                                            writer=WRITER)
        except Exception:  # noqa: BLE001 - an event never kills the loop
            log.warning("music: a zone change could not be recorded", exc_info=True)
            return {"status": "error"}
        self._bump("event:scrobbled" if outcome.get("logged") else "event:no change")
        if outcome.get("logged"):
            row = outcome.get("row") or {}
            log.info("music scrobble: %s — %s", row.get("title"), row.get("artist"))
        return outcome

    # -------------------------------------------------------------- the job

    async def tick_scrobble(self) -> dict[str, Any]:
        """One fire: consult, read, record. Never raises out of the handler."""
        if not self.config.scrobble:
            return {"job": SCROBBLE_JOB, "status": "off"}
        with contextlib.suppress(RuntimeError):
            self._loop = asyncio.get_running_loop()
        status = self.roon_status()
        if not status:
            return self._skip("unreachable", "roon has not been probed")
        if not status.get("reachable"):
            # D11's correction, and the plan's exact words. The detail is the
            # integration's own sentence, already sanitised on the way into the
            # row (`brain/integrations/base.py`, `sanitize_error`).
            return self._skip("unreachable", str(status.get("detail") or ""))
        reading = await self._read()
        if reading.get("aborted"):
            #: Nothing was read: not a skip of the core's, so no row.
            self._bump("deferred")
            return {"job": SCROBBLE_JOB, "status": "deferred"}
        if not reading.get("ok"):
            #: BRIEF 510: the link says which failure it was -- unlinked or
            #: unauthorised -- where it knows; "no transport" otherwise.
            link = self.link() or {}
            state = str(link.get("state") or "")
            if state and state != roon_module.LINK_LINKED:
                return self._skip(state, str(link.get("why") or reading.get("reason") or ""))
            return self._skip("no transport", str(reading.get("reason") or ""))
        outcome = music_engine.scrobble(
            self.store, reading.get("track"), self.now(), writer=WRITER
        )
        self._bump("scrobbled" if outcome.get("logged") else "no change")
        if outcome.get("logged"):
            row = outcome.get("row") or {}
            log.info("music scrobble: %s — %s", row.get("title"), row.get("artist"))
        return {"job": SCROBBLE_JOB,
                "status": "scrobbled" if outcome.get("logged") else "no change",
                **outcome}

    async def _read(self) -> dict[str, Any]:
        """BRIEF 609 (decision 216): the core's reading, as deferrable work.

        The read runs on a worker thread (`adapter_now_playing`), never on the
        loop; it is not started while a reply is coming, and one under way
        when a reply becomes certain is cancelled (`gateway.abort_deferrable`
        reaches it through its scope, `web.deferrable_read`). A read so lost
        waits out the hold by 598's wait and is asked again; with no hold to
        wait on, the tick ends as a skip rather than asking again at once."""
        from types import SimpleNamespace

        from ..gateway import deferrable
        from ..scheduler.hold import wait_to_start
        from ..tools.web import deferrable_read

        gateway = getattr(self.mind, "gateway", None)
        ctx = SimpleNamespace(gateway=gateway)
        while True:
            with deferrable.deferrable(SCROBBLE_JOB, nested=True) as scope:
                reading = await deferrable_read(
                    SCROBBLE_JOB, ctx, self.reader,
                    {"track": None, "reason": "a reply is coming"})
            if not scope.lost:
                return reading
            log.info("music scrobble: the reading gave way to a reply coming; it is "
                     "asked again after the reply")
            if not await wait_to_start(getattr(gateway, "ambient_hold", None)):
                return {"ok": False, "track": None, "aborted": True,
                        "reason": str(reading.get("error") or "a reply is coming")}

    # ------------------------------------------------------------- wiring

    def handlers(self) -> dict[str, Any]:
        return {SCROBBLE_JOB: self.tick_scrobble}

    def health(self) -> dict[str, Any]:
        row = music_engine.state_row(self.store)
        link = self.link()
        return {
            #: BRIEF 510: `linked`, `unlinked` or `unauthorised`, and why.
            #: With no Roon core configured there is no link to have.
            "link": (link or {}).get("state") or roon_module.LINK_UNLINKED,
            "link_why": ((link or {}).get("why") if link
                         else "no Roon core is configured (ROON_CORE)"),
            "link_since": (link or {}).get("since"),
            "events": (link or {}).get("events", 0),
            "enabled": self.config.scrobble,
            "zone": self.config.zone,
            "stubbed": self.reader.stubbed,
            "last_check": row.get("last_check"),
            "last": row.get("last"),
            "counters": dict(self.counters),
        }


#: One spec, `quiet` for the reason the module docstring gives.
JOB_SPECS: tuple[JobSpec, ...] = (
    JobSpec(
        name=SCROBBLE_JOB, cron=SCROBBLE_CRON, handler=SCROBBLE_JOB,
        misfire="skip", wall_cap_s=SCROBBLE_WALL_CAP_S, quiet=True,
    ),
)


def register_jobs(scheduler: Any, brain: Any, *, source: Any = None) -> list[str]:
    """Register the scrobble job on `scheduler`. `brain` is the `MindLoop`.

    Called from `MindLoop.attach`, the one additive call site Part D has in
    `loop.py`, for the reason `attach` already gives: which jobs exist depends
    on what this process was built with, and a job in `jobs.yaml` whose handler
    is missing records an error row on every fire.

    The `MusicJobs` object is left on the loop as `.music` so `/health` can
    read it and a test can drive the handler directly.
    """
    jobs = getattr(brain, "music", None)
    if not isinstance(jobs, MusicJobs):
        jobs = MusicJobs(brain, source=source)
        with contextlib.suppress(Exception):
            brain.music = jobs
    handlers = jobs.handlers()
    registered: list[str] = []
    for spec in JOB_SPECS:
        try:
            scheduler.add_job(spec, handlers[spec.name])
        except Exception:  # noqa: BLE001 - one bad job is not a dead brain
            log.warning("music: job %s could not be registered", spec.name, exc_info=True)
            continue
        registered.append(spec.name)
    # Deliberately NOT `mark_ambient`. The scrobble makes no model call and
    # touches only the store, so 6.1's yield rule has nothing to protect here;
    # holding it would only lose readings while the robot talks.
    log.info("music: %d job(s) registered: %s", len(registered), ", ".join(registered))
    return registered


__all__ = [
    "JOB_SPECS",
    "LEDGER_SOURCE",
    "ROON_STATE",
    "SCROBBLE_CRON",
    "SCROBBLE_JOB",
    "SCROBBLE_WALL_CAP_S",
    "WRITER",
    "MusicConfig",
    "MusicJobs",
    "register_jobs",
]
