"""The console event bus, off the HTTP path.

`docs/contracts/console-api.md`, Event stream, and the rule the bus exists
under: "The API never blocks the turn path" (rule 1). The routes that carry
these events are covered in `tests/contract/test_console_api.py`; what is here
is the bus itself -- the ring, the ids, the replay window, the per-subscriber
queues, and the two properties that make it safe to call from inside a turn:
`publish` never raises, and `publish` never waits for a reader.

`sse_stream` is driven here as a plain async generator. The same behaviour is
checked over a real socket in the contract file; this is the version that runs
with no server at all, so a failure here points at the bus and not at uvicorn.
"""

from __future__ import annotations

import asyncio
import json
import threading

import pytest
from brain.console.events import (
    CONTRACT_EVENTS,
    EXTRA_EVENTS,
    HEARTBEAT_S,
    RING_MAX,
    EventBus,
    frame_tap,
    parse_last_event_id,
    sse_stream,
    store_tap,
)


def test_the_contract_names_the_events_the_module_declares() -> None:
    assert CONTRACT_EVENTS == (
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
    #: BRIEF 649 SLICE 7: and the five dot events (`console/dot_events.py`).
    #: BRIEF 691: and the chat log's three quiet lines (`console/asides.py`).
    assert set(EXTRA_EVENTS) == {"heartbeat", "frame", "hello", "noticed",
                                 "gate", "pass", "act", "recall", "expression",
                                 "liveliness", "afterthought", "remark"}
    assert RING_MAX == 1000 and HEARTBEAT_S == 15.0


def test_ids_are_monotonic_and_the_ring_holds_the_last_thousand() -> None:
    bus = EventBus()
    for index in range(RING_MAX + 250):
        event = bus.publish("turn", {"n": index})
        assert event is not None and event.id == index + 1
    assert bus.size == RING_MAX
    assert (bus.first_id, bus.last_id) == (251, 1250)
    assert [e.id for e in bus.since(1248)] == [1249, 1250]
    assert bus.since(1250) == []
    # An id from before the window replays what is left, never nothing.
    assert len(bus.since(1)) == RING_MAX


def test_the_timestamp_is_utc_iso_with_milliseconds() -> None:
    """"All timestamps UTC ISO 8601 with milliseconds." (Transport and auth.)"""
    import re

    event = EventBus().publish("turn", {"n": 1})
    assert event is not None
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", event.ts)


def test_the_sse_wire_form_carries_id_event_and_json_data() -> None:
    bus = EventBus()
    event = bus.publish("run_state", {"run_id": "r", "state": "final"})
    assert event is not None
    text = event.sse()
    assert text.startswith("id: 1\nevent: run_state\ndata: ")
    assert text.endswith("\n\n")
    payload = json.loads(text.split("data: ", 1)[1])
    assert payload["data"] == {"run_id": "r", "state": "final"}
    assert payload["ts"] == event.ts


def test_publish_never_raises_however_broken_the_subscriber_is() -> None:
    """Rule 1: a console cannot cost a turn."""
    bus = EventBus()

    class Exploding:
        def offer(self, event):
            raise RuntimeError("boom")

    bus._subscribers.add(Exploding())
    assert bus.publish("turn", {"n": 1}) is not None
    assert bus.last_id == 1
    assert bus.counts == {"turn": 1}


@pytest.mark.asyncio
async def test_a_subscriber_that_never_reads_is_dropped_and_counted_not_waited_for() -> None:
    bus = EventBus(ring=4)
    subscriber = bus.subscribe()
    for index in range(10):
        bus.publish("turn", {"n": index})
    assert subscriber.dropped == 6
    events = await subscriber.get(0.1)
    assert [event.data["n"] for event in events] == [6, 7, 8, 9]
    bus.unsubscribe(subscriber)
    assert bus.subscribers == 0


@pytest.mark.asyncio
async def test_subscribing_seeds_the_replay_under_the_same_lock_as_the_append() -> None:
    """No hole and no duplicate across the seam between replay and live."""
    bus = EventBus()
    for index in range(5):
        bus.publish("turn", {"n": index})
    subscriber = bus.subscribe(last_event_id=2)
    bus.publish("turn", {"n": 5})
    events = await subscriber.get(0.1)
    assert [event.id for event in events] == [3, 4, 5, 6]
    bus.unsubscribe(subscriber)


@pytest.mark.asyncio
async def test_two_subscribers_each_get_every_event() -> None:
    bus = EventBus()
    a, b = bus.subscribe(), bus.subscribe()
    bus.publish("turn", {"n": 1})
    assert [e.id for e in await a.get(0.1)] == [1]
    assert [e.id for e in await b.get(0.1)] == [1]
    bus.unsubscribe(a)
    bus.publish("turn", {"n": 2})
    assert await a.get(0.01) == []
    assert [e.id for e in await b.get(0.1)] == [2]
    bus.unsubscribe(b)


@pytest.mark.asyncio
async def test_a_publish_from_another_thread_wakes_the_reader() -> None:
    """The store tap can run on the store socket server's thread."""
    bus = EventBus()
    subscriber = bus.subscribe()
    thread = threading.Thread(target=bus.publish, args=("turn", {"n": 1}))
    thread.start()
    events = await asyncio.wait_for(subscriber.get(2.0), 3.0)
    thread.join()
    assert [event.name for event in events] == ["turn"]
    bus.unsubscribe(subscriber)


def test_parse_last_event_id_never_refuses_a_reconnect() -> None:
    assert parse_last_event_id(None) is None
    assert parse_last_event_id("") is None
    assert parse_last_event_id("nonsense") is None
    assert parse_last_event_id("-4") is None
    assert parse_last_event_id(" 12 ") == 12
    assert parse_last_event_id("0") == 0


@pytest.mark.asyncio
async def test_the_stream_opens_with_hello_then_replays_then_heartbeats() -> None:
    bus = EventBus(ring=4)
    for index in range(6):
        bus.publish("turn", {"n": index})
    stream = sse_stream(bus, last_event_id=1, heartbeat_s=0.05)
    hello = json.loads((await anext(stream)).decode().split("data: ", 1)[1])
    assert hello["gap"] is True and hello["replayed_from"] == 2
    assert hello["first_id"] == 3 and hello["last_id"] == 6
    replay = (await anext(stream)).decode()
    assert [line for line in replay.splitlines() if line.startswith("id:")] == [
        "id: 3",
        "id: 4",
        "id: 5",
        "id: 6",
    ]
    beat = (await anext(stream)).decode()
    assert beat.startswith("event: heartbeat")
    assert "id:" not in beat
    await stream.aclose()
    assert bus.subscribers == 0


@pytest.mark.asyncio
async def test_the_stream_unsubscribes_when_the_client_goes_away() -> None:
    bus = EventBus()
    gone = False

    async def is_disconnected() -> bool:
        return gone

    stream = sse_stream(bus, heartbeat_s=0.01, is_disconnected=is_disconnected)
    assert (await anext(stream)).startswith(b"event: hello")
    gone = True
    with pytest.raises(StopAsyncIteration):
        await anext(stream)
    assert bus.subscribers == 0


def test_the_frame_tap_serves_the_robot_first_and_the_bus_second() -> None:
    """Nothing the bus does can delay or drop the frame the robot needs."""
    bus = EventBus()
    order: list[str] = []

    def downstream(session_id: str, frame: dict) -> None:
        order.append("hub")

    tap = frame_tap(bus, downstream)
    tap("reachy", {"type": "run_state", "run_id": "r", "state": "final"})
    order.append("after")
    assert order == ["hub", "after"]
    assert bus.last_id == 1


def test_the_frame_tap_still_publishes_when_the_hub_raises() -> None:
    """And still lets the hub's exception out: it is the robot's path, not ours."""
    bus = EventBus()

    def downstream(session_id: str, frame: dict) -> None:
        raise RuntimeError("the hub broke")

    tap = frame_tap(bus, downstream)
    with pytest.raises(RuntimeError):
        tap("reachy", {"type": "run_state", "run_id": "r", "state": "final"})
    assert bus.last_id == 1
    assert bus.since(0)[0].name == "run_state"


def test_the_store_tap_swallows_a_broken_store() -> None:
    bus = EventBus()

    class Broken:
        def query(self, *a, **k):
            raise RuntimeError("no")

        def get(self, *a, **k):
            raise RuntimeError("no")

    hook = store_tap(bus, Broken())
    hook("turns", None)
    hook("knobs", "gate.floor")
    hook("state", "integration.roon")
    #: SLICE 7: the mood row's write asks for `last_set`, which this has not.
    hook("state", "mind.mood")
    assert bus.last_id == 0  # nothing published, and nothing raised
