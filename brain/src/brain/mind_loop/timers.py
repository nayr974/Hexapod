"""BRIEF 535 (decision 198): the timer's firing. At its time the robot wakes and
does what was asked, whoever is or is not there.

Ryan, 2026-11-17: "can we also add a "timer" feature? In this case, the robot
will actively wake and do what it was asked even if nobody is around". A timer
is a kind of 513's task (`mind.intentions.schedule_timer`, the `task` tool's
`kind: timer`), and the ONE thing a clock may make the robot do aloud; a task
("remind me") still only becomes due and waits for him.

THE PATH. Every `TICK_S` this job reads `state.mind.intentions` and, for each
open timer whose time has come, STAMPS THE CLAIM (`claim_timer`: the due
instant, the run id it is about to submit, this process's boot) and then
submits ONE `trigger="timer"` turn to the robot's session through the normal
engine -- so its line takes the ordinary speech path and writes a `turns` row
with `speech_outcome` like any reply (532's shared record included). Nothing
here reads presence, attention, the rest scalar or "be quiet":

* the gate stack admits it (`timer` is in `states.WAKE_TRIGGERS`, never in the
  asleep refusal's `ROBOT_TRIGGERS`) and its early wake brings the robot up
  from a nap or a doze before the first word;
* "be quiet" stops the robot VOLUNTEERING -- the social layer's doors -- and
  a timer does not pass through them;
* while a reply of his is in flight, `RunEngine.submit` holds the turn in
  `_Session.timers` and `_promote_locked` starts it the moment that reply
  ends: never merged into his words, never coalesced, never dropped BUSY by
  530's guard.

EXACTLY ONCE. The claim is on the row before the submit. A later tick settles
it from the store: an assistant row for the run with words in it is the firing
(`fired_timer`: time asked, time fired, the difference; a one-time timer ends
there). A run that ended with no words, a submit the engine refused, or a claim
left by a brain that died holding it (another `boot`, no terminal row) is
released and fires again -- saying how late -- at most `TIMER_TRIES` times. A
timer whose time passed while the brain was down fires at its first tick.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from mind import intentions

from ..turn.states import TIMER_TRIGGER

log = logging.getLogger(__name__)

JOB = "mind_timers"
TICK_S = 1
WRITER = "brain.mind_loop.timers"
#: `runs.state` spellings (`RunState.stored`) of a terminal.
TERMINAL_STORED = ("FINAL", "SILENT", "ABORTED", "ERROR")


def _epoch(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    from mind.common import epoch

    return epoch(value)


def outcome_of(store: Any, run_id: str) -> tuple[str, float | None]:
    """What became of a firing run: `("spoken", ts)` when its assistant row has
    words (the row's `speech_outcome` is its own business), `("unspoken", None)`
    when the run ended without any, `("pending", None)` while neither is known."""
    rows = store.query("turns", where={"run_id": run_id}, order="id asc")
    for row in rows:
        if row.get("role") == "assistant" and str(row.get("text") or "").strip():
            return str(row.get("speech_outcome") or "spoken"), _epoch(row.get("ts"))
    runs = store.query("runs", where={"run_id": run_id}, order="id asc")
    if any(str(r.get("state")) in TERMINAL_STORED for r in runs):
        return "unspoken", None
    return "pending", None


class TimerFirer:
    """The job's one object. `engine_of` is read at every tick, because the mind
    loop is built before the engine is bound to it."""

    def __init__(self, store: Any, engine_of: Callable[[], Any], *, session_id: str,
                 clock: Callable[[], float] = time.time, boot: str | None = None) -> None:
        self.store = store
        self.engine_of = engine_of
        self.session_id = session_id
        self.clock = clock
        self.boot = boot or uuid.uuid4().hex[:12]
        self.fired = 0
        self.released = 0

    def turn_for(self, row: dict[str, Any], *, now: float, run_id: str) -> Any:
        from ..turn.turns import Turn

        note = intentions.timer_note(row, now=now)
        return Turn(text=note, session_id=self.session_id, trigger=TIMER_TRIGGER, via=None,
                    system_context=note, run_id=run_id,
                    client_msg_id=f"timer:{row.get('id')}:{run_id}")

    async def tick(self) -> dict[str, Any]:
        now = float(self.clock())
        settled = await asyncio.to_thread(self._settle, now)
        engine = self.engine_of()
        submitted: list[dict[str, Any]] = []
        if engine is None:
            return {"settled": settled, "submitted": submitted, "engine": False}
        for row in await asyncio.to_thread(intentions.timers_due, self.store, now=now):
            run_id = f"t{uuid.uuid4().hex[:12]}"
            claimed = await asyncio.to_thread(
                intentions.claim_timer, self.store, str(row["id"]), now=now, run_id=run_id,
                boot=self.boot)
            if claimed is None:
                continue
            turn = self.turn_for(claimed, now=now, run_id=run_id)
            try:
                got, admission = await engine.submit(turn)
            except Exception:  # noqa: BLE001 - the claim is let go, it fires again
                log.warning("timers: the submit raised; %s fires again", row["id"],
                            exc_info=True)
                got, admission = None, "raised"
            verdict = getattr(admission, "value", str(admission))
            if got is None:
                await asyncio.to_thread(intentions.release_timer, self.store, str(row["id"]),
                                        now=now, why=f"not admitted:{verdict}")
                self.released += 1
            submitted.append({"id": row["id"], "run_id": got, "admission": verdict})
            log.info("timers: %s fired as run %s (%s)", row["id"], got, verdict)
        return {"settled": settled, "submitted": submitted, "engine": True}

    def _settle(self, now: float) -> list[dict[str, Any]]:
        out = []
        for row in intentions.timers_firing(self.store):
            firing = row[intentions.FIRING_FIELD]
            run_id = str(firing.get("run_id") or "")
            ident = str(row["id"])
            got, ts = outcome_of(self.store, run_id) if run_id else ("unspoken", None)
            if got == "pending":
                if firing.get("boot") == self.boot:
                    continue  # held behind his reply, or speaking now
                got = "lost"  # a brain that died holding it
            if got in ("unspoken", "lost"):
                intentions.release_timer(self.store, ident, now=now, why=got)
                self.released += 1
            else:
                intentions.fired_timer(self.store, ident, now=now, outcome=got, fired_ts=ts)
                self.fired += 1
            out.append({"id": ident, "run_id": run_id, "outcome": got})
        return out


def register_jobs(scheduler: Any, mind: Any) -> list[str]:
    """The firer's one job. Always: no knob closes a timer he set."""
    from ..scheduler.jobs import JobSpec

    firer = TimerFirer(mind.store, lambda: getattr(mind, "engine", None),
                       session_id=mind.config.session_id)
    mind.timer_firer = firer
    spec = JobSpec(name=JOB, every_s=TICK_S, handler=JOB, misfire="skip", wall_cap_s=15,
                   #: QUIET: one-second ticks that almost always find nothing.
                   quiet=True)
    scheduler.add_job(spec, firer.tick)
    log.info("timers: registered, ticking every %ds", TICK_S)
    return [JOB]


__all__ = ["JOB", "TICK_S", "TimerFirer", "outcome_of", "register_jobs"]
