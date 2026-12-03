"""364: `mind_say` -- when the robot is asked what it wants to say, and the write.

`docs/architecture/personality.md` 3.4 with 4.1. The question and its schema
are `mind.say`'s (pure); this module is everything around them that needs the
brain: WHEN it is asked, what it is shown, the duplicate rules, the ONE
`agenda.add`, the row, and `/health.mind.say`.

**WHEN IT IS ASKED.** On a known person's ARRIVAL (`arrival:<name>`, noted by
`MindLoop.tick_presence` through `note_arrival`) and while a known person is
PRESENT (the room roster's `id:<Name>` key, admitted by the roster's own
freshness rule) -- and in both cases only when ALL of these hold, each a
not-asked reason of its own on `/health.mind.say.not_asked`:

  * not asleep: the rest gate's one predicate, through `MindLoop.asleep`
    (`app.py` binds `gates.rest.asleep`);
  * not resting: `state.rest`'s `resting`, the row the rest watcher's tick has
    the gate save, while it is fresh (`brief.REST_FRESH_S`). Live at night
    `rest_watch.resting` is true for hours, and this is the reading of it;
  * no conversation open: the GATE STACK's addressing state through
    `MindLoop.addressing_in_conversation` (`GateStack.arrival_in_conversation`:
    open, opening, or his voice within the greet grace). Since decision 138 a
    wordless bid opens no window, so this is what "a conversation" means;
  * not inside a voice turn: the reflective lane's existing yield
    (`MindLoop.held`, and `_ask`'s own check at the tier call);
  * no item that could IN FACT be raised with that person now
    (`agenda.raisable_now`, BRIEF 375): `agenda.due` at the moments the one
    raiser asks it with (`agenda.RAISE_MOMENTS`), never a superseded item, a
    held-down family, a cooled want or a topic not worked now. The refusal
    names the item (`/health.mind.say.due_item`); the items set aside are
    counted by reason (`/health.mind.say.passed_over`), never as a refusal.
    Until 375 this asked `due` over all five openings and counted cooled and
    unworked items, so a want the robot could not raise refused the question
    (793 times on the evening read of 2026-11-06);
  * outside the refractory (`BRAIN_MIND_SAY_REFRACTORY_S`, default 1800) and
    the retry floor after an unreachable tier (`ReflectiveJobs.asked_due`).

"The person" is NEVER a diarisation label: the target is the roster key, and
an arrival names the person by perception's identity, never by voice.

**ON BY DEFAULT, NO KNOB TO CLOSE IT** (decision 83). The refractory is the
one number an operator may move.

**THE FOUR STATES, NEVER COLLAPSED.** Not asked (counted by reason, no row);
asked and the tier unreachable or out of budget (`unreachable`, a row, the
refractory NOT started); asked and it answered NOTHING (`nothing`, a row, the
refractory started); asked and it answered ONE item (`items`, a row naming the
want, the moment, the sources and the `agenda_ref`). An answer that cannot be
used is `refused` (a row with the reason; a source id that was not offered is
`unknown_source` among them) and a want the agenda already holds or raised
today is `duplicate` (a row, nothing written).

**IT ONLY WRITES.** One `agenda.offer` of origin `deliberation`, and the
`agenda.created` lifecycle row every writer logs. No act, no gate, no
`turns` row, no speech: the moment alone spends the item, so sleep, quiet and
decision 138 hold over it by construction. Pinned by an import boundary
(`tests/rules/test_364_what_it_wants_to_say_is_deliberated.py`).
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Mapping
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    append_ledger,
    epoch,
    iso,
    local_date,
    local_dt,
    read_room,
    read_state,
    truncate,
)
from mind.vitals import ROOM_UNKNOWN_AFTER_S

from mind import agenda as agenda_engine
from mind import residents as mind_residents
from mind import say as say_engine
from mind import topics as topics_engine

from ..context.blocks import ROOM_PRESENT_S, _roster_admits
from ..row_keys import ROOM_ROSTER, ROSTER_KEY
from . import residents
from .brief import REST_FRESH_S

log = logging.getLogger("brain.mind_loop.say")

WRITER = "brain.mind_loop.say"
JOB = "mind_say"
#: The tick. `TICK_S`, the cadence presence and the residents run at: every
#: reading here is a row or a door, so a tick that does not ask is cheap.
TICK_S = 10
#: A known person's arrival stays a trigger this long after its wake, so an
#: arrival whose greeting opened a conversation is still the reason when that
#: conversation has closed.
ARRIVAL_FRESH_S = 600.0
#: The agenda's ledger source: the row is the agenda's writer's.
LEDGER_SOURCE = agenda_engine.LEDGER_SOURCE
#: The person prefix on the roster.
KNOWN_PREFIX = "id:"

#: The not-asked reasons, one spelling each.
NOT_ASLEEP = "asleep"
NOT_RESTING = "resting"
NOT_CONVERSATION = "conversation open"
NOT_VOICE = "voice turn"
NOT_NOBODY = "no known person"
NOT_DUE = "item due"
NOT_REFRACTORY = "refractory"
NOT_RETRY = "retry floor"
NOT_UNWIRED = "no reflective faculties"
NOT_ASKED: tuple[str, ...] = (NOT_ASLEEP, NOT_RESTING, NOT_CONVERSATION, NOT_VOICE,
                              NOT_NOBODY, NOT_DUE, NOT_REFRACTORY, NOT_RETRY,
                              NOT_UNWIRED)

#: The asked outcomes, one spelling each: the row's `outcome` and the counter.
ITEM = "item"
NOTHING = "nothing"
REFUSED = "refused"
DUPLICATE = "duplicate"
UNREACHABLE = "unreachable"
HELD = "held"
OUTCOMES: tuple[str, ...] = (ITEM, NOTHING, REFUSED, DUPLICATE, UNREACHABLE, HELD)


#: **BRIEF 484 (9): AN ARRIVAL CLEARS THE FACULTY'S PRESSURE AT ANY TIME.**
#: `mind_say`'s 1800 s (`BRAIN_MIND_SAY_REFRACTORY_S`) is now its pressure's
#: half-life (`residents.due`, weight 2.0): a presence waits it out, as
#: before, and somebody arriving is a want over the weight, so the robot
#: deliberates what to say to him whenever he comes in (the arrival itself
#: is once per key per perception's re-greet window).
ARRIVAL_WANT = 2.5


def refractory_from_env(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_MIND_SAY_REFRACTORY_S`, or `say.REFRACTORY_S`. A bad value is the
    default, never zero: a refractory of nothing would ask the shared Tier B
    every ten seconds."""
    raw = (os.environ if env is None else env).get(say_engine.REFRACTORY_ENV, "")
    try:
        value = float(str(raw).strip()) if str(raw).strip() else say_engine.REFRACTORY_S
    except ValueError:
        return say_engine.REFRACTORY_S
    return value if value > 0 else say_engine.REFRACTORY_S


class SayTask:
    """The faculty's tick over one `MindLoop`. Every door is the loop's."""

    def __init__(self, mind: Any, *, env: Mapping[str, str] | None = None,
                 budget_s: float | None = None) -> None:
        self.mind = mind
        self.store = mind.store
        self.refractory_s = refractory_from_env(env)
        self.budget_s = float(say_engine.TIMEOUT_S if budget_s is None else budget_s)
        #: name -> the arrival wake's instant, consumed by the ask it causes.
        self._arrivals: dict[str, float] = {}
        self.counters: dict[str, Any] = {
            "asked": 0, **{o: 0 for o in OUTCOMES},
            "refused_by": {}, "not_asked": {r: 0 for r in NOT_ASKED},
            "arrivals_noted": 0,
            #: BRIEF 375: the agenda items set aside as not raisable now, by
            #: `agenda.due_refusal`'s reason, on the ticks that reached the read.
            "passed_over": {},
        }
        #: BRIEF 375: the item that last refused the ask, named.
        self.due_item: dict[str, Any] | None = None
        self.last_ask_at: float | None = None
        self.last: dict[str, Any] | None = None

    # ------------------------------------------------------------- doors

    @property
    def phase(self) -> tuple[float, float]:
        return (self.refractory_s, say_engine.OFFSET_S)

    def now(self) -> float:
        return float(self.mind.now())

    def _tz(self) -> str:
        return str(getattr(getattr(self.mind, "config", None), "tz", DEFAULT_TZ)
                   or DEFAULT_TZ)

    def _door(self, name: str) -> Any:
        door = getattr(self.mind, name, None)
        if door is None:
            return None
        try:
            return door()
        except Exception:  # noqa: BLE001 - a bad read is not a dead tick
            log.warning("say: the %s read raised", name, exc_info=True)
            return None

    def note_arrival(self, name: str, at: float) -> None:
        """A NAMED arrival wake (`arrival:<name>`), from `tick_presence`."""
        who = str(name or "").strip()
        if who:
            self._arrivals[who] = float(at)
            self.counters["arrivals_noted"] += 1

    def _rest_row(self) -> Any:
        """`state.rest`, read from the store. Called on a worker thread."""
        try:
            got = self.store.get("state", "rest")
        except Exception:  # noqa: BLE001 - unreadable is not resting
            return None
        return (got or {}).get("json")

    async def _rest_row_now(self) -> Any:
        """BRIEF 618: `state.rest` from its sole writer's memory (the loop's
        `rest_row` door, `RestScalar.rest_row`, refreshed by `RestScalar.save`),
        or, on a loop built without one, read off the loop."""
        door = getattr(self.mind, "rest_row", None)
        if door is None:
            return await asyncio.to_thread(self._rest_row)
        try:
            return door()
        except Exception:  # noqa: BLE001 - unreadable is not resting
            log.warning("say: the rest_row read raised", exc_info=True)
            return None

    @staticmethod
    def _resting_row(row: Any, now: float) -> bool:
        if not isinstance(row, Mapping) or row.get("resting") is not True:
            return False
        ts = epoch(row.get("ts"))
        return ts is not None and now - ts <= REST_FRESH_S

    def _resting(self, now: float) -> bool:
        return self._resting_row(self._rest_row(), now)

    def known_present(self, now: float) -> list[str]:
        """The roster keys `id:<Name>` admitted now, in roster order.

        The room row must say somebody is there (`residents.present_now`, the
        roster's freshness word) and each entry passes the roster's own admit
        rule (`blocks._roster_admits`, the prompt's): merged rows out, a
        `last_seen` older than `ROOM_PRESENT_S` out.
        """
        #: BRIEF 745 (4): a row older than room-sense's bound is unknown, not
        #: presence -- nobody is known present to raise the agenda to.
        presence = residents.present_now(self.store, now,
                                         fresh_s=ROOM_UNKNOWN_AFTER_S)
        if not presence.present or presence.people <= 0:
            return []
        room = read_room(self.store) or {}
        roster = room.get(ROOM_ROSTER)
        out: list[str] = []
        for entry in roster if isinstance(roster, list) else ():
            if not isinstance(entry, Mapping):
                continue
            key = str(entry.get(ROSTER_KEY) or "")
            if (key.startswith(KNOWN_PREFIX) and len(key) > len(KNOWN_PREFIX)
                    and key not in out
                    and _roster_admits(entry, now=now, present_s=ROOM_PRESENT_S)):
                out.append(key)
        return out

    def _choose(self, present: list[str], now: float) -> tuple[str, str] | None:
        """`(target, trigger)`: a fresh arrival among those present first."""
        for name, at in sorted(self._arrivals.items(), key=lambda kv: -kv[1]):
            if now - at > ARRIVAL_FRESH_S:
                continue
            key = f"{KNOWN_PREFIX}{name}"
            if key in present:
                return key, f"arrival:{name}"
        return (present[0], "present") if present else None

    def due_for(self, state: Mapping[str, Any], target: str, now: float, tz: str
                ) -> list[dict[str, Any]]:
        """What the agenda could IN FACT raise with them here now (BRIEF 375).

        `agenda.raisable_now`: the agenda's own `due` at the raiser's moments,
        less a cooled want and a topic not worked now -- the topic's worked
        state read here, through `mind.topics`, because `mind.agenda` has no
        store. An untargeted want counts as something it already has to say
        to whoever is here. The set-aside counts land on `passed_over`.
        """
        rows, passed = self._raisable(state, target, now, tz)
        by = self.counters["passed_over"]
        for reason, n in passed.items():
            by[reason] = by.get(reason, 0) + n
        return rows

    def _raisable(self, state: Mapping[str, Any], target: str, now: float, tz: str
                  ) -> tuple[list[dict[str, Any]], Mapping[str, int]]:
        """`agenda.raisable_now` with the topics' worked state read here."""
        worked: set[str] | None = None

        def topic_worked(key: str) -> bool:
            nonlocal worked
            if worked is None:
                try:
                    worked = {k for k, row in topics_engine.live(self.store, now)
                              if topics_engine.raisable(row)}
                except Exception:  # noqa: BLE001 - unreadable topics are unworked
                    log.warning("say: the topics read failed", exc_info=True)
                    worked = set()
            return key in worked or topics_engine.follow(self.store, key) in worked

        rows, passed = agenda_engine.raisable_now(state, now=now, present=[target],
                                                  tz=tz, topic_worked=topic_worked)
        return rows, passed

    def _due_reads(self, target: str, now: float, tz: str
                   ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, int]]:
        """BRIEF 618: the agenda's row and `due_for`'s reads (the live topics,
        `topics.follow`), ON A WORKER THREAD; the set-aside counts are handed
        back for the loop to add, so no counter moves off it."""
        state = agenda_engine.load(self.store)
        rows, passed = self._raisable(state, target, now, tz)
        return state, rows, dict(passed)

    # -------------------------------------------------------------- tick

    def _not(self, reason: str, **extra: Any) -> dict[str, Any]:
        self.counters["not_asked"][reason] = self.counters["not_asked"].get(reason, 0) + 1
        return {"status": "not asked", "why": reason, **extra}

    async def tick(self) -> dict[str, Any]:
        now = self.now()
        tz = self._tz()
        #: BRIEF 618: THIS TICK READS NOTHING ON THE LOOP. It decides whether
        #: the robot speaks up, so it runs exactly when a reply may be about to
        #: start (live 2026-11-24 16:13:59Z: 257 ms in `read_curiosities` under
        #: `due_for`). Every store read below is awaited on a worker thread
        #: through the store's read connections, or answered from the rest
        #: scalar's own memory; the doors and the counters stay on the loop.
        if self._door("asleep"):
            return self._not(NOT_ASLEEP)
        if self._resting_row(await self._rest_row_now(), now):
            return self._not(NOT_RESTING)
        busy = self._door("addressing_in_conversation")
        if busy:
            return self._not(NOT_CONVERSATION, clause=str(busy))
        if self._door("held"):
            return self._not(NOT_VOICE)
        present = await asyncio.to_thread(self.known_present, now)
        chosen = self._choose(present, now)
        if chosen is None:
            return self._not(NOT_NOBODY)
        target, trigger = chosen
        state, due, passed = await asyncio.to_thread(self._due_reads, target, now, tz)
        by = self.counters["passed_over"]
        for reason, n in passed.items():
            by[reason] = by.get(reason, 0) + n
        if due:
            first = due[0]
            self.due_item = {"item": str(first.get("id") or ""),
                             "origin": str(first.get("origin") or ""),
                             "best_moment": str(first.get("best_moment") or ""),
                             "target": first.get("target"), "at": round(now, 3)}
            return self._not(NOT_DUE, items=len(due), item=self.due_item["item"],
                             origin=self.due_item["origin"])
        jobs = getattr(self.mind, "reflective", None)
        if jobs is None or getattr(jobs, "gateway", None) is None:
            return self._not(NOT_UNWIRED)
        #: BRIEF 484 (9): an arrival is a strong want against the faculty's
        #: own pressure (`ARRIVAL_WANT`); presence a plain one.
        want = ARRIVAL_WANT if trigger.startswith("arrival:") else 1.0
        ok, why, left = await asyncio.to_thread(jobs.asked_due, say_engine.NAME,
                                                self.phase, now, want=want)
        if not ok:
            reason = NOT_RETRY if why == "model unreachable" else NOT_REFRACTORY
            return self._not(reason, in_s=round(left, 1))
        context = await asyncio.to_thread(self.context, target, trigger, state, now, tz)
        self.counters["asked"] += 1
        self.last_ask_at = now
        if trigger.startswith("arrival:"):
            self._arrivals.pop(trigger.split(":", 1)[1], None)
        t0 = time.monotonic()
        got = await jobs.run_asked(
            say_engine.NAME,
            lambda store, at: say_engine.prepare(store, at, context=context),
            say_engine.apply, phase=self.phase, enabled=True,
            budget_s=self.budget_s, unparsed_is_answer=True, want=want)
        return await self._land(got, target, trigger, now,
                                latency_s=round(time.monotonic() - t0, 3))

    async def _land(self, got: Mapping[str, Any], target: str, trigger: str,
                    now: float, *, latency_s: float) -> dict[str, Any]:
        """BRIEF 618: `_landed`, with an item's filing -- the duplicate read
        and the agenda's offer (its load, add and save) -- awaited on a worker
        thread first; the outcome and its counters are decided on the loop."""
        filed: tuple[str | None, str | None, str | None] | None = None
        if got.get("outcome") == "ran" and got.get("decided") == say_engine.ONE:
            item = say_engine.agenda_item({**got, "target": target})
            filed = await asyncio.to_thread(self._file, item, now)
        return self._landed(got, target, trigger, now, latency_s=latency_s, filed=filed)

    def _file(self, item: agenda_engine.Item, now: float
              ) -> tuple[str | None, str | None, str | None]:
        """`(duplicate_of, agenda_ref, error)` for one item: the duplicate
        rules, then (when it is none) the ONE `agenda.offer`."""
        dup = self.duplicate_of(item, now)
        if dup:
            return dup, None, None
        try:
            ref, _created = agenda_engine.offer(self.store, item, now=now)
        except Exception as exc:  # noqa: BLE001 - the write never costs the tick
            log.warning("say: the agenda item was not written", exc_info=True)
            return None, None, f"{type(exc).__name__}: {exc}"
        return None, ref, None

    def _landed(self, got: Mapping[str, Any], target: str, trigger: str,
                now: float, *, latency_s: float,
                filed: tuple[str | None, str | None, str | None] | None = None,
                ) -> dict[str, Any]:
        outcome = str(got.get("outcome") or "")
        row: dict[str, Any] = {"event": say_engine.EVENT, "at": round(now, 3),
                               "ts": iso(now), "trigger": trigger, "target": target,
                               "latency_s": latency_s}
        if outcome == "held":
            #: The valve shut at the tier call: not an ask, so no row and the
            #: `asked` it was counted as is given back.
            self.counters["asked"] -= 1
            self.counters[HELD] += 1
            return {"status": "not asked", "why": NOT_VOICE}
        if outcome != "ran":
            #: UNREACHABLE (a refused socket, an error, the budget) -- and the
            #: harness's REFRACTORY race. Never a NOTHING: the refractory is
            #: not started (`_pass_once` stamps only the attempt).
            row.update(outcome=UNREACHABLE, why_not=str(got.get("why_not") or outcome))
            return self._write(UNREACHABLE, row)
        decided = got.get("decided")
        row.update(thought=got.get("thought") or None, why=got.get("why") or None,
                   offered=got.get("offered") or [])
        if decided == say_engine.NOTHING:
            row["outcome"] = NOTHING
            return self._write(NOTHING, row)
        if decided != say_engine.ONE:
            reason = str(got.get("refused") or "refused")
            by = self.counters["refused_by"]
            by[reason] = by.get(reason, 0) + 1
            row.update(outcome=REFUSED, refused=reason, detail=got.get("detail"),
                       unknown_sources=got.get("unknown_sources"))
            return self._write(REFUSED, row)
        item = say_engine.agenda_item({**got, "target": target})
        row.update(want=item.subject, moment=item.best_moment,
                   shelf_life_s=item.shelf, sources=got.get("sources") or [])
        dup, ref, error = self._file(item, now) if filed is None else filed
        if dup:
            row.update(outcome=DUPLICATE, duplicate_of=dup)
            return self._write(DUPLICATE, row)
        if error is not None:
            row["error"] = error
        if ref is None:
            row.update(outcome=REFUSED, refused="agenda write failed")
            by = self.counters["refused_by"]
            by["agenda write failed"] = by.get("agenda write failed", 0) + 1
            return self._write(REFUSED, row)
        row.update(outcome=ITEM, agenda_ref=ref)
        return self._write(ITEM, row)

    def duplicate_of(self, item: agenda_engine.Item, now: float) -> str | None:
        """Why this want is already the agenda's, or None (`duplicate_of`)."""
        return duplicate_of(self.store, item, now, tz=self._tz())

    def _write(self, outcome: str, row: dict[str, Any]) -> dict[str, Any]:
        self.counters[outcome] = self.counters.get(outcome, 0) + 1
        self.last = {k: row.get(k) for k in ("outcome", "trigger", "target", "at",
                                              "refused", "want", "agenda_ref",
                                              "why_not")}
        try:
            append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs the tick
            log.warning("say: the %s row was not written", say_engine.EVENT,
                        exc_info=True)
        log.info("say: asked (%s, %s) -> %s", row.get("trigger"), row.get("target"),
                 outcome)
        return {"status": "asked", "outcome": outcome, **row}

    # ----------------------------------------------------------- context

    def context(self, target: str, trigger: str, state: Mapping[str, Any],
                now: float, tz: str) -> dict[str, Any]:
        """What the robot deliberates over. Every list is `[{key, text}]` of
        rows READ HERE, so every id the prompt offers names a row that exists."""
        def safe(read: Any, default: Any) -> Any:
            try:
                return read()
            except Exception:  # noqa: BLE001 - a missing fact is an absent line
                log.warning("say: a context read failed", exc_info=True)
                return default

        today = local_date(now, tz)
        mood = safe(lambda: read_state(self.store, "mind.mood") or {}, {})
        return {
            "trigger": ("they just arrived" if trigger.startswith("arrival:")
                        else "they are here and nothing is on your list for them"),
            "target": target,
            "name": target[len(KNOWN_PREFIX):],
            "hour": local_dt(now, tz).strftime("%H:%M"),
            "mood": str(mood.get("label") or ""),
            "last_close": safe(lambda: self._last_close(now, tz), ""),
            "moments": safe(lambda: self._moments(now, tz, today), []),
            #: BRIEF 369 (3): WORKED TOPICS FIRST, each with what was found on
            #: it, then the rest by salience (`mind.topics.for_prompt`).
            "curiosities": safe(lambda: topics_engine.for_prompt(
                self.store, now, limit=say_engine.CURIOSITY_OFFER), []),
            "made": safe(lambda: self._ledger_today("social", "mind.made", "text",
                                                    now, tz, today), []),
            "read": safe(lambda: self._ledger_today("route", "mind.inner_life", "gist",
                                                    now, tz, today), []),
            #: BRIEF 589: BY WANT. The prompt shows `say.AGENDA_SHOWN` of these
            #: and the list is kept in the order its items were made and cut by
            #: no count, so the first six in list order were its OLDEST -- live
            #: 2026-11-22T14:33Z, six goal findings worth 3.5 to 5.3 while
            #: fourteen items at 9.0 sat further down. The highest wants first
            #: (`agenda.by_want`, `due`'s order).
            "agenda": [str(r.get("subject") or "") for r in agenda_engine.by_want(
                state, [r for r in state.get("items") or ()
                        if r.get("target") in (None, target)], now=now)],
        }

    def _last_close(self, now: float, tz: str) -> str:
        """The last two turns of the robot's session, and how long ago.

        Read here, from `turns`, rather than through `deliver.conversation_lines`
        -- that module is the proposal DELIVERY path, and this faculty imports
        nothing that can speak (the import boundary its test pins).
        """
        session = str(getattr(getattr(self.mind, "config", None), "session_id",
                              "reachy") or "reachy")
        rows = self.store.query("turns", where={"session_id": session},
                                order="id desc", limit=2)
        said: list[str] = []
        newest: float | None = None
        for row in reversed(rows):
            text = str(row.get("text") or "").strip().replace("\n", " ")
            if row.get("role") not in ("user", "assistant") or not text:
                continue
            newest = epoch(row.get("ts")) or newest
            who = "you" if row.get("role") == "assistant" else "them"
            said.append(f"{who}: {truncate(text, 140)}")
        if not said:
            return ""
        ago = "" if newest is None else f" ({max(0, int((now - newest) // 60))} min ago)"
        return " / ".join(said) + ago

    def _moments(self, now: float, tz: str, today: str) -> list[dict[str, str]]:
        beats = mind_residents.substrate(self.store, now, moments_s=agenda_engine.DAY_S,
                                         lived_s=agenda_engine.DAY_S)
        out = [{"key": f"ledger:{b.id}", "text": b.text} for b in reversed(beats)
               if local_date(b.ts, tz) == today and str(b.text or "").strip()]
        return out[:say_engine.MOMENT_OFFER]

    def _ledger_today(self, source: str, event: str, field: str,
                      now: float, tz: str, today: str) -> list[dict[str, str]]:
        rows = self.store.query("ledger", where={"source": source},
                                order="id desc", limit=200)
        out: list[dict[str, str]] = []
        for row in rows:
            payload = row.get("json")
            if not isinstance(payload, Mapping) or payload.get("event") != event:
                continue
            at = epoch(payload.get("at")) or epoch(row.get("ts"))
            text = str(payload.get(field) or "").strip()
            if at is None or local_date(at, tz) != today or now < at or not text:
                continue
            out.append({"key": f"ledger:{row.get('id')}", "text": text})
        return out

    # ------------------------------------------------------------ health

    def health(self) -> dict[str, Any]:
        """`/health.mind.say`. In memory, so it counts THIS process's asks."""
        now = self.now()
        c = self.counters
        return {
            "refractory_s": self.refractory_s,
            "asked": c["asked"],
            "items": c[ITEM],
            "nothing": c[NOTHING],
            "refused": c[REFUSED],
            "refused_by": dict(c["refused_by"]),
            "duplicate": c[DUPLICATE],
            "unreachable": c[UNREACHABLE],
            "held": c[HELD],
            "not_asked": dict(c["not_asked"]),
            "arrivals_noted": c["arrivals_noted"],
            "passed_over": dict(c["passed_over"]),
            "due_item": dict(self.due_item) if self.due_item else None,
            "last_ask_age_s": (None if self.last_ask_at is None
                               else round(now - self.last_ask_at, 1)),
            "last": dict(self.last) if self.last else None,
        }


def duplicate_of(store: Any, item: agenda_engine.Item, now: float, *,
                 tz: str = DEFAULT_TZ) -> str | None:
    """Why this want is already the agenda's, or None. The AGENDA'S rules:

      * `identity`: the same `Item.ident()` is on the agenda now;
      * `raise pressure` (BRIEF 485 (3); was `raised today`): the item's last
        raise presses harder than its want (`agenda.raise_pressure` against
        `agenda.item_want`, the mark outliving a swept item); a reaction once
        raised is `said`;
      * `topic`: an item for the same person (or for anyone) whose
        `agenda.key_for` -- the cooling's topic identity, word order not
        part of it -- equals this one's, on the agenda or spent today.

    A module function since BRIEF 380, so the reaction writer below and the
    ask share the one set of rules.
    """
    state = agenda_engine.load(store)
    ident = item.ident()
    rows = list(state.get("items") or ())
    if any(str(r.get("id")) == ident for r in rows):
        return "identity"
    if agenda_engine.is_reaction(item):
        if agenda_engine.was_raised(state, ident):
            return agenda_engine.DUE_SAID
    else:
        row = {**item.as_row(now=now), "id": ident}
        if not item.obligation and agenda_engine.raise_pressure(state, row, now=now) > \
                agenda_engine.item_want(state, row, now=now):
            return agenda_engine.DUE_RAISE_PRESSURE
    key = agenda_engine.key_for(item)
    if not key:
        return None
    for r in rows:
        other = agenda_engine.from_row(r)
        if other is None or other.target not in (None, item.target):
            continue
        if agenda_engine.key_for(other) == key:
            return "topic"
    return None


#: BRIEF 380 (3): the `mind.say` row's `trigger` for a reaction -- the inner
#: life's scene pass, not an arrival or a presence.
TRIGGER_REACTION = "reaction"
#: BRIEF 382: why a reaction the inner life judged immediate was written as
#: 380 built it instead. BRIEF 485 (1): the last immediate one's pressure was
#: more than this event's want (was "gap", a one-a-minute hold); the row names
#: both (`immediate_pressure`, `immediate_want`). BRIEF 484 (8): no day's cap.
IMMEDIATE_REFUSED_PRESSURE = "pressure"


def immediate_pressure(store: Any, *, now: float, weight: float,
                       half_life: float) -> float:
    """BRIEF 485 (1): what the last immediate reaction leaves on the next, now.

    `mind.common.pressure` on the agenda's own record (`agenda.IMMEDIATE_KEY`
    `last_at`), continuous, no day boundary. The terms are the inner life's
    (`IMMEDIATE_W`, `IMMEDIATE_HL_S`), handed in on the judgment because this
    faculty imports nothing that can speak. Never raises (0.0 unreadable)."""
    from mind.common import pressure

    try:
        _count, last_at = agenda_engine.immediate_today(
            agenda_engine.load(store, now=now), now=now)
    except Exception:  # noqa: BLE001 - a reading never costs the pass
        log.warning("say: the immediate record could not be read", exc_info=True)
        return 0.0
    return pressure(last_at, now=now, weight=float(weight), half_life=float(half_life))


def _immediate_bound(store: Any, immediate: Mapping[str, Any], *, now: float
                     ) -> tuple[str, float, float]:
    """BRIEF 485 (1): `("", pressure, want)` when this immediate reaction's want
    clears the last one's pressure now, else `(IMMEDIATE_REFUSED_PRESSURE, ...)`.
    The terms are the judgment's (`weight`, `half_life_s`, `want`), handed in
    because this faculty imports nothing that can speak. No count refuses."""
    want = float(immediate.get("want") or 1.0)
    weight = float(immediate.get("weight") or 0.0)
    half = float(immediate.get("half_life_s") or 0.0)
    pressed = immediate_pressure(store, now=now, weight=weight, half_life=half) \
        if weight > 0.0 and half > 0.0 else 0.0
    return ((IMMEDIATE_REFUSED_PRESSURE if pressed > want else ""),
            round(pressed, 4), round(want, 4))


def offer_reaction(store: Any, want: str, *, event: Mapping[str, Any], now: float,
                   tz: str = DEFAULT_TZ,
                   immediate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """BRIEF 380 (3): ONE reaction item, through THIS faculty's writer. Never raises.

    The inner life's scene pass found something to say about what he just
    did; this is the rest of `mind_say`'s path for it -- `say.reaction_item`
    (the item, bound to the event), the agenda's duplicate rules
    (`duplicate_of`), the one `agenda.offer` and its `agenda.created` row, and
    the `mind.say` row with `trigger: reaction`. No act, no gate, no turn: the
    moment alone spends it, at `any`, inside its 120 s shelf.

    `event` is the scene arming (`inner_life.SceneEvent.arming`): its
    `ledger_id` and `text` are what the item is bound to.

    BRIEF 382: `immediate` is the inner life's judgment
    (`inner_life.reaction_immediacy`: `{"by", "match", "want", "weight",
    "half_life_s"}`, or None). When its want clears the last immediate one's
    pressure (BRIEF 485 (1)) the item is written immediate (a `must_by`, spent
    at once); else as 380 built it, with the reason and the pressure on the
    row. The row always says which: `immediate` is the kind or None.
    """
    ledger_id = event.get("ledger_id")
    text = str(event.get("text") or "")
    row: dict[str, Any] = {"event": say_engine.EVENT, "at": round(now, 3),
                           "ts": iso(now), "trigger": TRIGGER_REACTION,
                           "target": None, "event_id": ledger_id,
                           "sev_id": str(event.get("id") or "")}
    #: BRIEF 740 (4): WHICH REACTIONS ARE VOICED (design 3.5): its class from
    #: 382's judgment and a person's arrival just before it; an incidental one
    #: (his own movement or routine) is priced under the remark's floor.
    from mind import worth as worth_engine

    entered = worth_engine.followed_arrival(store, now)
    voice = agenda_engine.voice_class(text, immediate=str((immediate or {}).get("by") or ""),
                                      entered=entered)
    row.update(voice=voice or None)
    try:
        item = say_engine.reaction_item(want, event_text=text, event_id=ledger_id,
                                        voice=voice)
    except (TypeError, ValueError) as exc:
        row.update(outcome=REFUSED, refused=say_engine.REFUSED_NO_WANT,
                   detail=f"{type(exc).__name__}: {exc}")
        return _append_row(store, row)
    by = str((immediate or {}).get("by") or "")
    row.update(immediate=None, immediate_match=None)
    if by:
        refused, pressed, wanted = _immediate_bound(store, immediate or {}, now=now)
        row.update(immediate_pressure=pressed, immediate_want=wanted)
        if refused:
            row["immediate_refused"] = refused
        else:
            match = str((immediate or {}).get("match") or "")
            item = say_engine.reaction_item(want, event_text=text, event_id=ledger_id,
                                            immediate=by, immediate_match=match, now=now,
                                            voice=voice)
            row.update(immediate=by, immediate_match=match or None)
    row.update(want=item.subject, moment=item.best_moment, shelf_life_s=item.shelf)
    dup = duplicate_of(store, item, now, tz=tz)
    if dup:
        row.update(outcome=DUPLICATE, duplicate_of=dup)
        return _append_row(store, row)
    try:
        ref, _created = agenda_engine.offer(store, item, now=now)
    except Exception as exc:  # noqa: BLE001 - the write never costs the pass
        log.warning("say: the reaction item was not written", exc_info=True)
        ref = None
        row["error"] = f"{type(exc).__name__}: {exc}"
    if ref is None:
        row.update(outcome=REFUSED, refused="agenda write failed")
        return _append_row(store, row)
    row.update(outcome=ITEM, agenda_ref=ref)
    return _append_row(store, row)


def _append_row(store: Any, row: dict[str, Any]) -> dict[str, Any]:
    try:
        append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the pass
        log.warning("say: the %s row was not written", say_engine.EVENT, exc_info=True)
    log.info("say: reaction -> %s", row.get("outcome"))
    return row


def register_jobs(scheduler: Any, mind: Any) -> list[str]:
    """The faculty's one job. Always: no knob closes it (decision 83)."""
    from ..scheduler.jobs import JobSpec

    task = mind.say_task
    spec = JobSpec(name=JOB, every_s=TICK_S, handler=JOB, misfire="skip",
                   #: The budget plus the reads and the one write; a cap below
                   #: the budget would cancel the ask mid-call and lose its row.
                   wall_cap_s=int(task.budget_s) + 20,
                   #: QUIET: ten-second ticks that almost always decline, and
                   #: `ledger` is never pruned (contract rule 2).
                   quiet=True)
    scheduler.add_job(spec, task.tick)
    log.info("say: registered, ticking every %ds, refractory %gs", TICK_S,
             task.refractory_s)
    return [JOB]


__all__ = [
    "TRIGGER_REACTION",
    "IMMEDIATE_REFUSED_PRESSURE",
    "duplicate_of",
    "immediate_pressure",
    "offer_reaction",
    "ARRIVAL_FRESH_S",
    "JOB",
    "NOT_ASKED",
    "OUTCOMES",
    "SayTask",
    "TICK_S",
    "WRITER",
    "refractory_from_env",
    "register_jobs",
]
