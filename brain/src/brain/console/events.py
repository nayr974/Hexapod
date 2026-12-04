"""The console event bus: one in-process ring, many SSE subscribers.

`docs/contracts/console-api.md`, Event stream: "`GET /api/events` is one SSE
stream ... The stream sends a `heartbeat` event every 15 s. Clients reconnect
with `Last-Event-ID`; the brain replays from an in-memory ring of the last
1,000 events, not from the store."

There was no event bus in the brain before this module. What existed was the
**hub** (`brain/body/hub.py`): one bounded queue per connected socket, a pump
per queue, and the body-protocol frames the turn engine emits going out over
`/robot`. The hub is not a bus -- it fans out to sockets, it drops frames on a
full robot queue and aborts the run for it, and it has no history at all, so a
console that reconnects has missed everything. This module is the small
in-process bus the contract needs, and it is deliberately *beside* the hub
rather than inside it:

* **It never blocks the turn path** (contract rule 1). `publish` is a `deque`
  append plus an `Event.set` per subscriber. It catches everything, because a
  console with a broken subscriber must not be able to cost a turn.
* **It never drops the frame the robot needs.** Nothing here can make the hub
  drop, abort or reorder: the tap in `frame_tap` calls the hub FIRST and the
  bus second, so a bus that raised or blocked (it cannot) would already have
  delivered the frame to the robot.
* **Its ring is the replay window and nothing else.** 1,000 events, ids
  monotonic from 1 for the life of the process. Replay is from the ring, never
  from the store, exactly as the contract says: `runs`, `turns` and `ledger`
  are readable through their own routes.

**TASK 191 STEP 0: THE STREAM IS SCOPED BY SESSION, ON THIS SIDE OF THE
WIRE.** 188 found the console rendering every session's turns and fixed the
READS; the stream stayed open, so `store_tap` below published the newest
`turns` row whole -- `session_id` AND `text` -- and `/events` handed it to any
authorised client, which then dropped what did not match in JavaScript. The
text had already crossed the wire. Every event now carries the session its
payload names (`event_session`, derived from the payload so no producer can
forget), each subscriber carries the set of sessions it asked for, and
`Subscriber.offer` refuses an event outside that set before it enters the
queue. The browser's own filter stays as a belt. The DEFAULT is at the route
(`api.py`'s `/events`: the conversation), because that is the one place the
wire reaches this module.

Two taps feed it, and between them they cover every event name in the
contract's table that has a producer in this phase:

`frame_tap(bus, downstream)`
    wraps the engine's `broadcast` (`RunEngine(broadcast=...)`, which is
    `Hub.broadcast`). Every body-protocol frame the engine emits for a session
    passes through, and the three the contract names -- `run_state`,
    `assistant_delta`, `mood` -- are published under their own names with the
    frame as the payload, which is what "the body-protocol `run_state` frame"
    means. The rest of the frames (`user_message`, `user_message_ack`,
    `tool_call`, `rest`, `mute`, `beeps`, `speaker_relabel`, `session_reset`,
    `wake`) are published under `frame`, an addition recorded in the results:
    the transcript and the gate/tool views of Part B need `user_message` and
    `tool_call`, and inventing a contract name for each would have been the
    larger change. A reader that only knows the contract's names sees exactly
    the contract's stream and ignores `frame`.

`store_tap(bus, store)`
    a `Store.register_view_hook` over `turns`, `jobs`, `knobs` and `state` --
    the hook
    the store already fires after a write, outside its lock (`store.py`,
    `_fire_view_hooks`), whose exceptions it logs and swallows. `turns` gives
    the contract's `turn` (the new row), `jobs` its `job`, and `knobs` its
    `knob` (`{name, value, writer}`). This is one indexed `SELECT` per write of
    those three tables, and only those three.

`health` is published by `brain.console.health.HealthMonitor` when a
component's one-word state changes.

**BRIEF 649 SLICE 7 (the plan's 7.11): `perception` AND `mood` HAVE PRODUCERS,
and five names join them** (`gate`, `pass`, `act`, `recall`, `expression`), so
a dot on the console's map is drawn from the row it stands for and not from
the difference between two polls. `dots_tap` below is `noticed_tap`'s pattern
over more rows; `store_tap` gains the mood row. What each carries, and the
rule that none carries a word, is `brain.console.dot_events`.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime
import json
import logging
import threading
from collections import deque
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from typing import Any

from ..row_keys import MOOD_STATE_KEY, TURN_SUPERSEDED_BY, is_superseded
from ..turn import binder as _binder

log = logging.getLogger("brain.console.events")

#: Contract: "an in-memory ring of the last 1,000 events".
RING_MAX = 1000
#: Contract: "The stream sends a `heartbeat` event every 15 s."
HEARTBEAT_S = 15.0

#: The event names the contract's table declares, in its order. `frame` and
#: `hello` are this module's additions and are listed apart, so the difference
#: is readable from the code and not only from the results file.
CONTRACT_EVENTS = (
    "run_state",
    "assistant_delta",
    "turn",
    "job",
    "knob",
    "health",
    "perception",
    "integration",
    "mood",
)
#: Not in the contract's table. `heartbeat` is in its prose; `frame` carries
#: the body-protocol frames the table has no name for; `hello` opens a stream
#: and tells the client where the ring starts, which is how a client detects
#: that its `Last-Event-ID` fell off the back of the ring.
#: `noticed` (BRIEF 593) is one subconscious entry, as it is written.
#: SLICE 7: and the five of `dot_events.NEW_EVENTS`, each one ledger row as it
#: is written. Spelled out here because this tuple is the stream's register
#: of names; `tests/contract/test_console_dots.py` holds the two equal.
#: BRIEF 691: and the chat log's three quiet lines (`asides.ASIDE_EVENTS`),
#: each scoped to the session of the turn it is drawn under.
EXTRA_EVENTS = ("heartbeat", "frame", "hello", "noticed",
                "gate", "pass", "act", "recall", "expression",
                "liveliness", "afterthought", "remark")

#: The three frame types the contract's table maps to an event of their own.
FRAME_EVENTS = {"run_state": "run_state", "assistant_delta": "assistant_delta", "mood": "mood"}


def _utcnow() -> str:
    """UTC ISO 8601 with milliseconds -- the contract's timestamp everywhere."""
    now = datetime.datetime.now(datetime.UTC)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


#: TASK 191 STEP 0. The payload keys that NAME an event's session, in the
#: order they are read. `turn` is the `turns` row itself, so it carries
#: `session_id`; the three frame events and `frame` carry `session`
#: (`frame_tap` puts it there). An event whose payload has neither is not
#: session-scoped at all -- `job`, `knob`, `health`, `integration` -- and
#: reaches every subscriber.
SESSION_KEYS = ("session_id", "session")


def event_session(data: Any) -> str | None:
    """The session an event belongs to, or `None` when it belongs to none.

    **DERIVED HERE AND NOWHERE ELSE, FROM THE PAYLOAD, so a producer cannot
    forget to tag.** 188 scoped the console's reads and left the stream open;
    the first draft of this fix added a `session=` argument to `publish`,
    which is the same defect one layer down -- four call sites that must each
    remember, and a fifth arriving later that does not. The session is already
    IN the payload of every session-scoped event (it is why the browser could
    filter at all), so reading it is a fact and not a convention.
    """
    if not isinstance(data, Mapping):
        return None
    for key in SESSION_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    return None


class Event:
    """One published event: a monotonic id, a name, a JSON payload, a time."""

    __slots__ = ("id", "name", "data", "ts", "session")

    def __init__(self, id: int, name: str, data: Any, ts: str) -> None:
        self.id = id
        self.name = name
        self.data = data
        self.ts = ts
        #: The session this event is about, or `None` for one that is about
        #: none. Routing metadata: it is NOT added to the wire payload, which
        #: already carries it under its own key where it exists.
        self.session = event_session(data)

    def for_sessions(self, sessions: frozenset[str] | None) -> bool:
        """Whether a subscriber scoped to `sessions` may see this event.

        `None` is `all`. An event with no session is about the brain and not
        about a conversation, so every subscriber gets it.
        """
        if sessions is None or self.session is None:
            return True
        return self.session in sessions

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "event": self.name, "ts": self.ts,
                "session": self.session, "data": self.data}

    def sse(self) -> str:
        """The wire form. `id:` is what a client echoes back as `Last-Event-ID`."""
        payload = json.dumps({"ts": self.ts, "data": self.data}, default=str)
        return f"id: {self.id}\nevent: {self.name}\ndata: {payload}\n\n"

    def __repr__(self) -> str:  # pragma: no cover - debugging only
        return f"<Event {self.id} {self.name}>"


class Subscriber:
    """One live SSE connection's queue, seeded with its replay under the lock.

    The queue is its own bounded `deque`: a console on a slow link cannot make
    `publish` wait, and if it falls a full ring behind it loses the oldest
    events and counts them in `dropped` rather than stalling the bus. That is
    the same trade the hub makes for a web client ("web overflow is
    drop-and-count"), for the same reason.
    """

    __slots__ = ("_queue", "_wake", "_loop", "dropped", "closed", "sessions", "withheld")

    def __init__(
        self,
        seed: Iterable[Event],
        maxlen: int,
        *,
        sessions: frozenset[str] | None = None,
    ) -> None:
        #: TASK 191 STEP 0: THE SESSIONS THIS CONNECTION MAY SEE. `None` is
        #: `all`. The filter is HERE, in `offer`, and not in the generator
        #: that writes the bytes, because an event that is not for this
        #: subscriber must never enter its queue: a queue holding another
        #: session's text is already a copy of that text, it can be read by
        #: anything holding the subscriber, and it would spend this
        #: connection's `maxlen` on rows it will drop.
        self.sessions = sessions
        #: Events this scope refused, counted, so "quiet" and "filtered" are
        #: different readings. `dropped` above is overflow and means the
        #: opposite thing; conflating them would make a working filter look
        #: like a slow link.
        self.withheld = 0
        self._queue: deque[Event] = deque(seed, maxlen=maxlen)
        self._wake = asyncio.Event()
        if self._queue:
            self._wake.set()
        try:
            self._loop: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:  # subscribed outside a loop; woken inline
            self._loop = None
        self.dropped = 0
        self.closed = False

    def offer(self, event: Event) -> None:
        """Called from `publish`. Never raises, never awaits, never blocks."""
        if not event.for_sessions(self.sessions):
            self.withheld += 1
            return
        if len(self._queue) == self._queue.maxlen:
            self.dropped += 1
        self._queue.append(event)
        self._notify()

    def _notify(self) -> None:
        loop = self._loop
        if loop is None:
            self._wake.set()
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            self._wake.set()
        else:
            # A write from another thread -- the store socket server's, say.
            # `Event.set` is not thread-safe; `call_soon_threadsafe` is.
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._wake.set)

    def close(self) -> None:
        self.closed = True
        self._notify()

    async def get(self, timeout: float | None) -> list[Event]:
        """Everything queued, waiting up to `timeout` for the first of it.

        Returns `[]` on the timeout, which is the heartbeat's cue.
        """
        if not self._queue:
            # Clear first, then re-check: an `offer` that lands between the
            # two sets the flag again and the wait returns immediately.
            self._wake.clear()
            #: BRIEF 390: and a CLOSED subscriber never waits. `close` sets
            #: the flag this just cleared, so a close that landed while the
            #: stream was writing (not waiting) would otherwise be slept
            #: through for a whole heartbeat -- past uvicorn's drain.
            if self.closed:
                return []
            if not self._queue:
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout)
                except TimeoutError:
                    return []
        out = list(self._queue)
        self._queue.clear()
        self._wake.clear()
        return out


class EventBus:
    """The ring, the ids, and the live subscribers. One per brain process."""

    def __init__(self, *, ring: int = RING_MAX, clock: Callable[[], str] = _utcnow) -> None:
        self.ring_max = int(ring)
        self._ring: deque[Event] = deque(maxlen=self.ring_max)
        self._subscribers: set[Subscriber] = set()
        self._lock = threading.Lock()
        self._next_id = 1
        self._clock = clock
        #: Every name ever published, with a count. `/api/health` reports it,
        #: which is how a view can tell "no `perception` events yet" from
        #: "perception is broken".
        self.counts: dict[str, int] = {}
        #: BRIEF 390: set by `close_streams` when the server begins to stop, so
        #: a stream that subscribes after it ends at once rather than holding
        #: a connection the shutdown must then cancel.
        self.closing = False
        #: Streams ended by `close_streams`, for the outgoing child's own line.
        self.streams_closed = 0
        #: SLICE 7: the dot events a tap on this bus can publish
        #: (`dots_tap`, `store_tap`), said on `hello` as `dots`. A page drew
        #: these dots from its polls and its cards' reads because the stream
        #: had no such event; with the names in hand it stops the moment it
        #: connects, and a brain from before this slice says nothing and the
        #: page goes on inferring. Empty until a tap is built.
        self.produces: set[str] = set()

    # ----------------------------------------------------------- stopping

    def close_streams(self) -> int:
        """BRIEF 390: end every live SSE stream, before uvicorn drains.

        uvicorn's shutdown waits `timeout_graceful_shutdown` for connections to
        close and then CANCELS what is left, writing `Cancel 1 running
        task(s)` and `Exception in ASGI application` (the CancelledError in
        starlette's `listen_for_disconnect`) at ERROR. A console stream never
        ends on its own, so every restart with a console open wrote both.
        Closing each subscriber wakes its `sse_stream`, which returns; the
        response completes and the connection closes inside the drain.
        Returns how many were closed. Never raises.
        """
        with self._lock:
            self.closing = True
            subscribers = tuple(self._subscribers)
        for subscriber in subscribers:
            with contextlib.suppress(Exception):
                subscriber.close()
        self.streams_closed += len(subscribers)
        return len(subscribers)

    # ----------------------------------------------------------- publishing

    def publish(self, name: str, data: Any) -> Event | None:
        """Add one event. Returns it, or `None` if publishing failed.

        Contract rule 1 in one method: this is called from the turn path (the
        frame tap) and from inside a store write (the store tap), so it takes
        a lock held for a `deque` append, wakes each subscriber, and swallows
        everything. A console cannot cost a turn.
        """
        try:
            with self._lock:
                event = Event(self._next_id, name, data, self._clock())
                self._next_id += 1
                self._ring.append(event)
                self.counts[name] = self.counts.get(name, 0) + 1
                subscribers = tuple(self._subscribers)
            for subscriber in subscribers:
                try:
                    subscriber.offer(event)
                except Exception:  # pragma: no cover - a dead subscriber
                    log.debug("console: a subscriber refused an event", exc_info=True)
            return event
        except Exception:
            log.exception("console: publishing a %r event failed", name)
            return None

    # ----------------------------------------------------------- subscribing

    def subscribe(
        self,
        last_event_id: int | None = None,
        *,
        sessions: frozenset[str] | None = None,
    ) -> Subscriber:
        """A new subscriber, seeded with the ring's events after `last_event_id`.

        Seeding happens under the same lock that appends, so the replay and the
        live stream cannot overlap or leave a hole: an event is either in the
        seed or delivered by `offer`, never both and never neither.

        `sessions` scopes the connection (task 191 step 0); `None` is every
        session, which is what the LIBRARY's default has to be -- the ring is
        the brain's own history and a caller inside the process is not a
        client. **The POLICY lives at the one route that serves the wire**
        (`api.py`'s `/events`, which defaults to the conversation), and
        `test_the_only_sse_stream_in_the_brain_names_its_scope_task_191`
        asserts there is exactly one such caller and that it names a scope.
        THE REPLAY IS FILTERED BY THE SAME PREDICATE as the live half: 188's
        fix scoped the history read and left the live one open, and a seed
        that was not filtered would be that fault again, inside the fix.
        """
        with self._lock:
            if last_event_id is None:
                seed: list[Event] = []
            else:
                seed = [e for e in self._ring
                        if e.id > last_event_id and e.for_sessions(sessions)]
            subscriber = Subscriber(seed, self.ring_max, sessions=sessions)
            self._subscribers.add(subscriber)
            closing = self.closing
        if closing:
            subscriber.close()
        return subscriber

    def unsubscribe(self, subscriber: Subscriber) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)
        subscriber.close()

    # ------------------------------------------------------------- readback

    def since(self, last_event_id: int | None) -> list[Event]:
        """The ring's events after `last_event_id`, oldest first."""
        with self._lock:
            if last_event_id is None:
                return list(self._ring)
            return [e for e in self._ring if e.id > last_event_id]

    @property
    def last_id(self) -> int:
        with self._lock:
            return self._ring[-1].id if self._ring else 0

    @property
    def first_id(self) -> int:
        """The oldest id still replayable. 0 when the ring is empty."""
        with self._lock:
            return self._ring[0].id if self._ring else 0

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._ring)

    @property
    def subscribers(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def health(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ring": self.ring_max,
                "buffered": len(self._ring),
                "first_id": self._ring[0].id if self._ring else 0,
                "last_id": self._ring[-1].id if self._ring else 0,
                "subscribers": len(self._subscribers),
                "counts": dict(self.counts),
            }


def parse_last_event_id(raw: str | None) -> int | None:
    """`Last-Event-ID`, as a positive int, or `None` for anything else.

    A junk header is a fresh stream and never a 400: the header comes from the
    browser's own reconnect machinery, and refusing it would leave a console
    unable to reconnect at all.
    """
    if raw is None:
        return None
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


async def sse_stream(
    bus: EventBus,
    *,
    last_event_id: int | None = None,
    heartbeat_s: float = HEARTBEAT_S,
    is_disconnected: Callable[[], Any] | None = None,
    sessions: frozenset[str] | None = None,
) -> AsyncIterator[bytes]:
    """The `GET /api/events` body: replay, then live, with a heartbeat.

    The first event of every stream is `hello`, which carries the ring's window
    (`first_id`, `last_id`) and whether the requested `Last-Event-ID` was still
    inside it. **Replay past the ring is not an error**: the client is given
    everything the ring still holds and `replayed_from`/`gap` say what it
    missed. There is nowhere else to get those events from -- the contract is
    explicit that replay is "not from the store" -- so a 409 would only mean
    "reconnect and lose them anyway".

    `hello` and `heartbeat` carry no `id:` field, so neither advances a
    client's `Last-Event-ID` and a heartbeat cannot push a real event out of
    the replay window.
    """
    subscriber = bus.subscribe(last_event_id, sessions=sessions)
    try:
        first_id, last_id = bus.first_id, bus.last_id
        inside = last_event_id is None or first_id == 0 or last_event_id >= first_id - 1
        hello = {
            "ts": _utcnow(),
            "data": {
                "ring": bus.ring_max,
                "first_id": first_id,
                "last_id": last_id,
                "last_event_id": last_event_id,
                "replayed_from": last_event_id if inside else max(first_id - 1, 0),
                "gap": not inside,
                "heartbeat_s": heartbeat_s,
                #: TASK 191 STEP 0: WHICH SESSIONS THIS STREAM CARRIES, said
                #: by the server on the first event. Not decoration: a page
                #: that cannot see its own scope cannot tell "no inner-life
                #: pass has happened" from "this stream was never scoped to
                #: carry one", and a client holding a second copy of the
                #: policy is how 188's browser filter came to be the only
                #: one. `["all"]` is the widened stream said out loud.
                "sessions": ["all"] if sessions is None else sorted(sessions),
                #: SLICE 7: the dot events this brain's taps publish
                #: (`EventBus.produces`), so a page knows which of the map's
                #: dots it need not infer. `[]` is a bus with no tap.
                "dots": sorted(getattr(bus, "produces", ())),
            },
        }
        yield f"event: hello\ndata: {json.dumps(hello['data'])}\n\n".encode()
        while True:
            if is_disconnected is not None:
                with contextlib.suppress(Exception):
                    if await is_disconnected():
                        return
            events = await subscriber.get(heartbeat_s)
            if subscriber.closed:
                return
            if not events:
                beat = json.dumps({"ts": _utcnow(), "last_id": bus.last_id})
                yield f"event: heartbeat\ndata: {beat}\n\n".encode()
                continue
            yield "".join(event.sse() for event in events).encode()
    finally:
        bus.unsubscribe(subscriber)


# --------------------------------------------------------------------- taps


def frame_tap(bus: EventBus, downstream: Callable[[str, dict[str, Any]], None]):
    """Wrap the engine's `broadcast`: the robot first, then the bus.

    Returned rather than installed, so `brain.app` can pass it straight to
    `RunEngine(broadcast=...)` and the engine's own reference is the wrapper.
    Wrapping the hub object after the fact would not have worked: the engine
    binds `Hub.broadcast` at construction.
    """

    def broadcast(session_id: str, frame: dict[str, Any]) -> None:
        try:
            downstream(session_id, frame)
        finally:
            try:
                kind = frame.get("type") if isinstance(frame, dict) else None
                name = FRAME_EVENTS.get(str(kind), "frame")
                bus.publish(name, {"session": session_id, **(frame or {})})
            except Exception:  # pragma: no cover - publish already swallows
                log.debug("console: a frame could not be published", exc_info=True)

    return broadcast


def _says_it_sends(bus: Any, names: Iterable[str]) -> None:
    """SLICE 7: record on the bus the dot events a tap publishes, for `hello`.

    Never raises. `mount_console` registers each tap under
    `contextlib.suppress`, so a raise while one is being BUILT would leave the
    console without that tap and with nothing in the log: a bus that cannot
    hold the names still gets its tap, and its `hello` names fewer dots,
    which costs a page nothing but the old inference.
    """
    with contextlib.suppress(Exception):
        bus.produces.update(names)


def with_speaker_label(store: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """TASK 303: a `turns` row plus the NAME the brain bound to its voice.

    **Why the console could not show it.** `turns.speaker` holds the raw
    diarizer tag by contract (`schema.sql`); the resolution into a person's
    name lives in `speaker_bindings`, keyed `<epoch>:<turn_seq>:<speaker_N>`,
    and until this landing only `RunEngine` read it -- for the model's user
    line and for contract 4.2's `label`. The chat panel rendered the raw
    column, so on 2026-10-29 `speaker_bindings` held `Ryan` at 0.982 for turn
    10274 and the console showed `speaker_1` (results 301).

    `speaker_label` is **present on every user row**, `None` when the row
    carries no tag, so the page never branches on a row's vintage -- the rule
    `MARKS_MIC` states. The resolution is `binder.label_for`, the one owner
    `RunEngine.label_for` now delegates to, so the transcript, the live event
    and the model cannot disagree about who spoke.

    THE ROW IS COPIED, never mutated: `store_tap` is handed the store's own
    dict and a write here would reach every other reader of it.
    """
    out = dict(row)
    if out.get("role") != "user":
        return out
    out["speaker_label"] = _binder.label_for(
        store, out.get("speaker"), out.get("speaker_epoch"),
        out.get("turn_seq"))
    if is_superseded(out):
        out[REPLACED_BY_TEXT] = replaced_by_text(store, out)
    return out


#: BRIEF 687: on a superseded user row only, the words of the row that
#: replaced it, so the transcript can strike the line and say what took its
#: place. Absent on every other row (the page reads `superseded_by`).
REPLACED_BY_TEXT = "replaced_by_text"


def replaced_by_text(store: Any, row: Mapping[str, Any]) -> str | None:
    """BRIEF 687: the replacement row's text, by its id (one primary-key read
    on a marked row only). None when it cannot be read: the mark still
    strikes the line."""
    try:
        found = store.query("turns", where={"id": int(row[TURN_SUPERSEDED_BY])})
    except Exception:  # noqa: BLE001 - a label never costs the transcript
        log.debug("console: the replacement of turn %s was not read", row.get("id"),
                  exc_info=True)
        return None
    return str(found[0].get("text") or "") if found else None


def _written(store: Any, table: str, key: str) -> Any:
    """BRIEF 793 (2): the row this thread's `set` of `(table, key)` just left
    (`Store.last_set`, the upsert's own `RETURNING`: no read), or a `get`
    where the store keeps none."""
    last = getattr(store, "last_set", None)
    row = last(table, key) if callable(last) else None
    return row if row is not None else store.get(table, key)


def store_tap(bus: EventBus, store: Any) -> Callable[[str, str | None], None]:
    """A `Store` view hook publishing `turn`, `job` and `knob`.

    Registered by `mount_console` with `tables=("turns", "jobs", "knobs")`, so
    it costs one indexed `SELECT` on a write to one of those three and nothing
    at all on any other write. The store fires hooks after the statement and
    logs and swallows their exceptions, so this cannot fail a write either.

    SLICE 7 (the plan's 7.11): AND `mood`, WHEN THE MOOD ROW MOVES. The mood
    reaches the body by `body/mood_push.py`'s own hook on this same write,
    through `hub.broadcast_robot`, which the frame tap does not see; so the
    contract's `mood` event had no producer and Feel moved from the poll. The
    row is `store.last_set`, what this thread's upsert returned, so a write of
    the mood row reads nothing here, and `dot_events.mood_moved` decides
    whether it moved far enough to be a message (the row is rewritten on
    every tick). A write of any other `state` key costs one string compare
    more than it did.
    """
    from .dot_events import MOOD_DOT, mood_moved

    _says_it_sends(bus, (MOOD_DOT,))
    #: The reading the last `mood` event carried, or the first one seen.
    held: dict[str, Any] = {"last": None}

    def hook(table: str, key: str | None) -> None:
        try:
            if table == "turns":
                #: BRIEF 687: a KEYED write to `turns` is `Store.mark_superseded`
                #: marking one row, and that row is re-published so a
                #: transcript that drew it strikes it. Every other write to
                #: `turns` is unkeyed and publishes the newest row, as before.
                rows = (store.query("turns", where={"id": int(key)}) if key
                        else store.query("turns", order="id desc", limit=1))
                if rows:
                    # TASK 303: the live half of the transcript's label. The
                    # history route resolves the same field through the same
                    # function, so a turn drawn live and the same turn drawn
                    # after a reload cannot carry different names.
                    bus.publish("turn", with_speaker_label(store, rows[0]))
            elif table == "jobs" and key:
                #: BRIEF 793 (2): the row this write left (`last_set`), not a
                #: read: live 12-04 17:41:53Z this `get` held the loop 401 ms
                #: under `ledger.start`. A store without it reads, as before.
                row = _written(store, "jobs", key)
                if row is not None:
                    bus.publish("job", row)
            elif table == "knobs" and key:
                row = _written(store, "knobs", key) or {}
                bus.publish(
                    "knob",
                    {"name": key, "value": row.get("value"), "writer": row.get("writer")},
                )
            elif table == "state" and key and key.startswith("integration."):
                # The contract's `integration` event: "emitted on a
                # transition, not on every probe". That is exactly when this
                # row is written -- `IntegrationRunner.apply` calls
                # `_write_state()` only inside its `if changed:` branch -- so
                # the store hook already has the transition semantics and no
                # de-duplication is needed here.
                row = (store.get("state", key) or {}).get("json") or {}
                bus.publish(
                    "integration",
                    {
                        "name": key.split(".", 1)[1],
                        "reachable": row.get("reachable"),
                        "detail": row.get("detail"),
                        "since": row.get("since"),
                        "last_error": row.get("last_error"),
                    },
                )
            elif table == "state" and key == MOOD_STATE_KEY:
                payload, held["last"] = mood_moved(store.last_set("state", key), held["last"])
                if payload is not None:
                    bus.publish(MOOD_DOT, payload)
        except Exception:
            log.debug("console: the store tap failed on %s/%s", table, key, exc_info=True)

    return hook


def noticed_tap(bus: EventBus, store: Any) -> Callable[[str, Any], None]:
    """BRIEF 593: a `Store` APPEND hook publishing `noticed`, one per entry.

    The subconscious writes ONE `ledger` row per entry (`Subconscious.apply`);
    this hook sees that append and publishes the chip, so an open console gets
    it as it is made, once (an append fires its hooks once). It READS NOTHING:
    `source` arrives with the call and the row is `store.last_append`, this
    thread's own write, so the `ledger`'s tens of rows a turn cost one string
    compare each and no `SELECT`. No session: it reaches every stream.
    """
    from .mind_views import NOTICED_SOURCE, noticed_entry

    def hook(table: str, source: Any) -> None:
        if table != "ledger" or source != NOTICED_SOURCE:
            return
        try:
            row = store.last_append("ledger")
            #: BRIEF 635: `nothing` is None here, so it is never pushed.
            entry = noticed_entry(row) if row is not None else None
            if entry is not None:
                bus.publish("noticed", entry)
        except Exception:
            log.debug("console: the noticed tap failed", exc_info=True)

    return hook


def dots_tap(bus: EventBus, store: Any) -> Callable[[str, Any], None]:
    """SLICE 7 (the plan's 7.11): a `Store` APPEND hook publishing the map's
    dots, one per row that is one: `perception`, `gate`, `recall`,
    `expression`, `pass`, `act`, and `mood` for an exchange that moved it.

    `noticed_tap`'s pattern, line for line. The store calls this ON THE
    WRITER'S THREAD, after the row has committed and outside its lock, and
    logs and swallows a raise: so it cannot fail a write, and what it adds to
    the `append` call is this function's own time and nothing it waits for
    (`publish` is a `deque` append). A row of a source no dot is drawn from
    (most of them) costs the one dict lookup below; a row of the five that
    are costs `last_append`, this thread's own write decoded once, and no
    `SELECT`. TWO OF THE ROWS ARE WRITTEN INSIDE A VOICE TURN (the gate's
    decision and the recall's), so those two appends each return some
    microseconds later than they did; measured with the row's INSERT beside
    it in the slice's DONE. Perception's rows arrive here too: it writes
    through the store's socket, which is `Store.append` in this process.
    """
    from .dot_events import DOT_EVENTS, LEDGER_DOTS, ledger_dots

    _says_it_sends(bus, DOT_EVENTS)

    def hook(table: str, source: Any) -> None:
        if table != "ledger" or source not in LEDGER_DOTS:
            return
        try:
            found = ledger_dots(source, store.last_append("ledger"))
            if found is not None:
                bus.publish(*found)
        except Exception:
            log.debug("console: the dots tap failed", exc_info=True)

    return hook


class _Worker:
    """BRIEF 691: one daemon thread that builds the chat log's lines OFF the
    writer's thread. The tap hands it the row the writer just appended (read
    there, `last_append`, no `SELECT`); the reads that place the line (its
    turn, its session, what became of a check) run here, so no writer -- two
    of them append on the loop -- waits on them. FIFO, so lines are published
    in the order their rows were written; the page places them by row id."""

    def __init__(self) -> None:
        import queue

        self._queue: Any = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def __call__(self, job: Callable[[], None]) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="console-asides",
                                                daemon=True)
                self._thread.start()
        self._queue.put(job)

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                job()
            except Exception:  # noqa: BLE001 - a line not drawn costs nothing else
                log.debug("console: an aside failed", exc_info=True)
            finally:
                self._queue.task_done()

    def join(self) -> None:
        """Wait until every handed row is published (tests)."""
        self._queue.join()


def asides_tap(bus: EventBus, store: Any, *,
               run: Callable[[Callable[[], None]], None] | None = None
               ) -> Callable[[str, Any], None]:
    """BRIEF 691: a `Store` APPEND hook publishing the chat log's three quiet
    lines -- `liveliness`, `afterthought`, `remark` -- one per row that draws
    or redraws one (`asides.entry_for`). `noticed_tap`'s pattern: an append
    hook, no writer edited. On the writer's thread it costs one source compare
    for most rows and, for a `social` or `gateway` row, `last_append` (this
    thread's own write) and one event compare; the line itself is built on
    `run` (a daemon worker by default), because placing it reads its turn.
    Each entry carries the session of the turn it is under, so the stream's
    own scope applies; one with no session is not published."""
    from . import asides as _asides

    worker = run if run is not None else _Worker()

    def publish(row: Mapping[str, Any]) -> None:
        entry = _asides.entry_for(store, row)
        if entry is not None:
            bus.publish(entry["event"], entry)

    def hook(table: str, source: Any) -> None:
        if table != "ledger" or source not in ("social", "gateway"):
            return
        try:
            row = store.last_append("ledger")
            body = (row or {}).get("json")
            if not isinstance(body, Mapping) or not _asides.wanted(source, body):
                return
            worker(lambda: publish(row))
        except Exception:
            log.debug("console: the asides tap failed", exc_info=True)

    hook.worker = worker  # type: ignore[attr-defined]
    return hook


__all__ = [
    "CONTRACT_EVENTS",
    "EXTRA_EVENTS",
    "FRAME_EVENTS",
    "HEARTBEAT_S",
    "RING_MAX",
    "SESSION_KEYS",
    "Event",
    "EventBus",
    "Subscriber",
    "asides_tap",
    "dots_tap",
    "event_session",
    "frame_tap",
    "noticed_tap",
    "parse_last_event_id",
    "sse_stream",
    "store_tap",
    "with_speaker_label",
]
