"""BRIEF 538 (decision 200): a task owed to him that comes due while he is in
the room is raised THEN, by the robot speaking up of its own accord.

Ryan, 2026-11-17: "when a scheduled task passes AND I am already in the room I
do think the robot should act on it as there's no trigger. I might say "remind
me at 2:00" but then if I don't say anyting to the robot hours may go by
without it reminding me". 513 made a due task wait for an opening (an arrival,
a conversation ending); a man already sitting at his desk makes none. His
being present is the opening.

THE PATH IS 535's, NOT THE SOCIAL OPENING'S. Every `TICK_S` this job reads the
due tasks (`intentions.room_tasks_due`; `refresh_tasks` on the residents spin
makes them due) and, for one whose time came while he was here, stamps 513's
done (`intentions.mark_raised_in_room`, before the act, as `perform` does) and
submits ONE `trigger="timer"` turn carrying `intentions.room_task_note`. Why
that path and not the social layer's:

* the social path wants an opening and an attentive episode (`MOMENT_ATTENTIVE`)
  -- the very thing a man at his desk does not make -- and its doors all shut
  under "be quiet", which must not hold a task he asked for;
* under the social path a raise during his voice run is dropped BUSY by 530's
  guard and put back (`intentions.unfired`); 538 (6) wants it to WAIT for the
  reply to end, and `RunEngine.submit` already holds a `timer` turn in
  `_Session.timers` and starts it when the reply ends;
* the timer's turn writes an ordinary `turns` row with `speech_outcome`, so
  532's shared record of whom the robot spoke to covers it and his next words
  are his turn.

IN THE ROOM is `person.enter` without a later leave: the newest
`person.enter` naming him (`presence.sighted_name`), and no `person.leave`
naming him in a later ledger row. A lost camera track writes no leave -- it is
"cannot see", never "left" -- so a task due in that state is raised as if he
were there. The task must have come due AFTER that enter (he was in the room
at its time); one that came due before he walked in is 513's, unchanged: it
stays due, its want grows, and it is done at his arrival's opening.

THE FIRST PAUSE is `scene.speech_paused` over the scene row's conversation
block -- the reading `pause_after_speech` (`turn_end_quiet`) fires on: nobody
speaking, the robot silent, no run in flight, `PAUSE_AFTER_SPEECH_S` since his
turn ended. No new clock.

"BE QUIET" is the dismissal's withdrawal from him (`Moment.withdrawn_from`,
the mind loop's `withdrawn` door). A task HE asked for is raised under it (he
set it; "be quiet" stops the robot volunteering, not what he asked for). One
the robot set itself keeps to it, and to the rest scalar's quiet line (the
loop's `asleep` door: its own impulse never wakes it), and waits.

SPENT ONCE. A submit the engine refuses (BUSY, a gate) is put back by
`intentions.unfired`; a run that ends with no words is put back the same way
(at most `intentions.TIMER_TRIES` times a due occurrence, then 513's opening
has it). "Later" eases it (`change_task`), and an eased task is left to 513.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from mind import intentions

from ..turn.states import TIMER_TRIGGER
from .timers import outcome_of

log = logging.getLogger(__name__)

JOB = "mind_room_tasks"
TICK_S = 1
WRITER = "brain.mind_loop.room_tasks"
#: The newest `person.enter` and `person.leave` rows read per tick: bounds a
#: burst of other people's events, never the answer for him.
SCAN_ROWS = 32


def _epoch(value: Any) -> float | None:
    from mind.common import epoch

    return epoch(value)


def _events(store: Any, event: str) -> list[dict[str, Any]]:
    from ..social.rows import PERCEPTION_SOURCE

    return list(store.query("ledger", where={"source": PERCEPTION_SOURCE, "event": event},
                            order="id desc", limit=SCAN_ROWS) or ())


def _names_him(store: Any, payload: Any) -> str | None:
    from mind import people as mind_people

    from .presence import sighted_name

    if not isinstance(payload, dict):
        return None
    name = sighted_name(store, payload)
    return name if name and str(name).strip().lower() == mind_people.PRIMARY else None


def his_presence(store: Any) -> dict[str, Any] | None:
    """`{name, key, enter_id, enter_at}` of the `person.enter` that says he is
    in the room, or None: no enter naming him, or a `person.leave` naming him
    written after it. Raises what the store raises."""
    from ..row_keys import PERSON_ENTER, PERSON_LEAVE

    enter = None
    for row in _events(store, PERSON_ENTER):
        name = _names_him(store, row.get("json"))
        if name:
            enter = (row, name)
            break
    if enter is None:
        return None
    row, name = enter
    enter_id = int(row.get("id") or 0)
    for leave in _events(store, PERSON_LEAVE):
        if int(leave.get("id") or 0) <= enter_id:
            break
        if _names_him(store, leave.get("json")):
            return None
    payload = row.get("json") or {}
    key = str(payload.get("key") or "")
    return {"name": name, "key": key if key.startswith("id:") else f"id:{name}",
            "enter_id": enter_id,
            "enter_at": _epoch(payload.get("at")) or _epoch(row.get("ts")) or 0.0}


def paused(store: Any, *, now: float, session_id: str) -> bool:
    """The first pause in speech, from the scene row (`scene.speech_paused`, aged
    by the row's own stamp). No scene row (the social layer off): no run in
    flight on his session. Raises what the store raises."""
    from ..social import rows as social_rows
    from ..social.scene import speech_paused
    from ..social.submit import runs_in_flight

    stored = store.get("state", social_rows.SCENE_STATE)
    payload = (stored or {}).get("json")
    if isinstance(payload, dict) and isinstance(payload.get("conversation"), dict):
        written = _epoch(payload.get("ts"))
        aged = max(0.0, now - written) if written is not None else 0.0
        return speech_paused(payload["conversation"], aged_s=aged)
    return not runs_in_flight(store, session_id=session_id, now=now)


class RoomTaskRaiser:
    """The job's one object. `engine_of` is read at every tick, because the mind
    loop is built before the engine is bound to it; `withdrawn(key)` and
    `asleep()` are the mind loop's doors (None reads not withdrawn, awake)."""

    def __init__(self, store: Any, engine_of: Callable[[], Any], *, session_id: str,
                 clock: Callable[[], float] = time.time,
                 withdrawn: Callable[[str], bool] | None = None,
                 asleep: Callable[[], bool] | None = None) -> None:
        self.store = store
        self.engine_of = engine_of
        self.session_id = session_id
        self.clock = clock
        self.withdrawn = withdrawn
        self.asleep = asleep
        #: ident -> (run_id, the row as read before the stamp, the stamp).
        self.pending: dict[str, tuple[str, dict[str, Any], float]] = {}
        #: (ident, due since) -> unspoken or refused tries.
        self.tries: dict[tuple[str, float], int] = {}
        self.raised = 0
        self.put_back = 0

    def _door(self, door: Callable[..., bool] | None, *args: Any) -> bool:
        if door is None:
            return False
        try:
            return bool(door(*args))
        except Exception:  # noqa: BLE001 - an unreadable door reads open
            log.warning("room tasks: a door could not be read", exc_info=True)
            return False

    def _put_back(self, prior: dict[str, Any], *, now: float, why: str) -> None:
        ident = str(prior.get("id"))
        since = intentions.as_float((prior.get(intentions.DUE_FIELD) or {}).get("since"))
        self.tries[(ident, since)] = self.tries.get((ident, since), 0) + 1
        intentions.unfired(self.store, prior, now=now, why=why)
        self.put_back += 1

    def _settle(self, now: float) -> list[dict[str, Any]]:
        out = []
        for ident, (run_id, prior, stamp) in list(self.pending.items()):
            got, _ts = outcome_of(self.store, run_id)
            if got == "pending":
                continue
            del self.pending[ident]
            if got == "unspoken":
                row = next((r for r in intentions.load(self.store).get("intentions") or ()
                            if str(r.get("id")) == ident), None)
                #: Only the row as this raise left it: a change since (his
                #: "later", a removal) is his and is kept.
                if row is not None and row.get("done_ts") == stamp:
                    self._put_back(prior, now=now, why="unspoken")
            out.append({"id": ident, "run_id": run_id, "outcome": got})
        return out

    def _choose(self, now: float) -> tuple[dict[str, Any], dict[str, Any], bool] | None:
        """The one task to raise now, his presence, and whether "be quiet"
        stands; or None. Runs on a worker thread."""
        due = [r for r in intentions.room_tasks_due(self.store)
               if str(r.get("id")) not in self.pending]
        if not due:
            return None
        here = his_presence(self.store)
        if here is None:
            return None
        quiet = self._door(self.withdrawn, here["key"])
        for row in due:
            since = intentions.as_float((row.get(intentions.DUE_FIELD) or {}).get("since"))
            #: Due before he walked in: 513's, at his arrival's opening.
            if since < float(here["enter_at"]):
                continue
            if self.tries.get((str(row["id"]), since), 0) >= intentions.TIMER_TRIES:
                continue
            his = intentions.his_task(row)
            if not his and (quiet or self._door(self.asleep)):
                continue
            if not paused(self.store, now=now, session_id=self.session_id):
                return None
            return row, here, quiet and his
        return None

    def turn_for(self, row: dict[str, Any], *, now: float, run_id: str, quiet: bool) -> Any:
        from ..turn.turns import Turn

        note = intentions.room_task_note(row, now=now, quiet=quiet)
        return Turn(text=note, session_id=self.session_id, trigger=TIMER_TRIGGER, via=None,
                    system_context=note, run_id=run_id,
                    client_msg_id=f"task:{row.get('id')}:{run_id}")

    async def tick(self) -> dict[str, Any]:
        now = float(self.clock())
        settled = await asyncio.to_thread(self._settle, now)
        engine = self.engine_of()
        if engine is None:
            return {"settled": settled, "submitted": [], "engine": False}
        chosen = await asyncio.to_thread(self._choose, now)
        if chosen is None:
            return {"settled": settled, "submitted": [], "engine": True}
        row, here, quiet = chosen
        ident = str(row["id"])
        prior = copy.deepcopy(row)
        run_id = f"k{uuid.uuid4().hex[:12]}"
        stamped = await asyncio.to_thread(
            intentions.mark_raised_in_room, self.store, ident, now=now, run_id=run_id,
            present_by="person.enter", enter_id=here["enter_id"],
            enter_at=round(float(here["enter_at"]), 3), quiet=quiet or None)
        if stamped is None:
            return {"settled": settled, "submitted": [], "engine": True}
        turn = self.turn_for(row, now=now, run_id=run_id, quiet=quiet)
        try:
            got, admission = await engine.submit(turn)
        except Exception:  # noqa: BLE001 - the stamp is put back, it is raised again
            log.warning("room tasks: the submit raised; %s is put back", ident, exc_info=True)
            got, admission = None, "raised"
        verdict = getattr(admission, "value", str(admission))
        if got is None:
            #: 530: a refused raise spends nothing.
            await asyncio.to_thread(self._put_back, prior, now=now,
                                    why=f"not admitted:{verdict}")
        else:
            self.pending[ident] = (str(got), prior, float(stamped.get("done_ts") or now))
            self.raised += 1
        log.info("room tasks: %s raised as run %s (%s)", ident, got, verdict)
        return {"settled": settled, "engine": True,
                "submitted": [{"id": ident, "run_id": got, "admission": verdict,
                               "enter_id": here["enter_id"]}]}


def register_jobs(scheduler: Any, mind: Any) -> list[str]:
    """The raiser's one job. No knob: a task he asked for is raised."""
    from ..scheduler.jobs import JobSpec

    raiser = RoomTaskRaiser(
        mind.store, lambda: getattr(mind, "engine", None),
        session_id=mind.config.session_id,
        withdrawn=lambda key: bool(getattr(mind, "withdrawn", None)
                                   and mind.withdrawn(key)),
        asleep=lambda: bool(mind.asleep()) if callable(getattr(mind, "asleep", None))
        else False)
    mind.room_task_raiser = raiser
    spec = JobSpec(name=JOB, every_s=TICK_S, handler=JOB, misfire="skip", wall_cap_s=15,
                   #: QUIET: one-second ticks that almost always find nothing.
                   quiet=True)
    scheduler.add_job(spec, raiser.tick)
    log.info("room tasks: registered, ticking every %ds", TICK_S)
    return [JOB]


__all__ = ["JOB", "TICK_S", "RoomTaskRaiser", "his_presence", "paused", "register_jobs"]
