"""Social autonomy A3: `mood` pushed when the mind's mood row changes.

`brain/body/mood_push.py`. Every mood row here is written by the MIND'S OWN
writer path (`mind.common.write_state` under `mind.mood.STATE` and `WRITER`,
the shape `test_body_mood_converge.py` pins against `mood.py:1252`), so the
view hook fires exactly as the store fires it for the live mind, and the frame
is built by the converge push's own method against the real store. The window
is shrunk to a fraction of a second so a sequence runs on a real loop in real
time; the arithmetic is the same at 2 s (BRIEF 629; A3's was 30 s).
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from brain.body.hub import Hub
from brain.body.mood_push import HOOK_NAME, MIN_INTERVAL_S, MoodPusher
from brain.body.server import ConvergeState
from brain.store import Store
from mind.common import write_state
from mind.mood import STATE as MOOD_STATE
from mind.mood import WRITER as MOOD_WRITER

SESSION = "reachy"
WINDOW = 0.2


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def write_mood(store, *, emotion: str = "curious", valence: float = 0.31,
               arousal: float = 0.44, intensity: float = 0.62) -> None:
    now = time.time()
    write_state(store, MOOD_STATE, {
        "valence": valence, "arousal": arousal, "suggested_emotion": emotion,
        "episodes": {emotion: {"intensity": intensity, "nuance": "", "at": now}},
        "updated_at": now, "version": 1,
    }, writer=MOOD_WRITER)


class Rig:
    def __init__(self, store) -> None:
        self.store = store
        self.hub = Hub()
        self.client = self.hub.register(SESSION, "robot")
        self.converge = ConvergeState(store)
        self.pusher = MoodPusher(self.hub, self.converge, session_id=SESSION,
                                 min_interval_s=WINDOW)

    def moods(self) -> list[dict]:
        out = []
        while self.client.queue:
            frame = self.client.queue.popleft()
            if frame.get("type") == "mood":
                out.append(frame)
        return out


async def settle(seconds: float = 0.02) -> None:
    await asyncio.sleep(seconds)


def test_there_is_no_knob_and_the_window_is_short() -> None:
    """BRIEF 629 (decision 220): no knob; the window is 2 s, not A3's 30 s,
    because the body now holds a posture from every frame."""
    import dataclasses

    from brain.app import Config

    assert "mood_on_change" not in {f.name for f in dataclasses.fields(Config)}
    assert MIN_INTERVAL_S == 2.0


def test_a_change_pushes_one_frame_equal_to_what_a_reconnect_would_push(store) -> None:
    async def go():
        rig = Rig(store)
        rig.pusher.attach(store, asyncio.get_running_loop())
        assert HOOK_NAME in store.view_hooks
        write_mood(store)
        await settle()
        pushed = rig.moods()
        assert len(pushed) == 1
        converge = [f for f in rig.converge.frames() if f["type"] == "mood"][0]
        strip = lambda f: {k: v for k, v in f.items() if k != "ts"}  # noqa: E731
        assert strip(pushed[0]) == strip(converge)

    asyncio.run(go())


def test_a_second_change_inside_the_window_waits_and_the_latest_is_pushed_at_its_end(
    store,
) -> None:
    async def go():
        rig = Rig(store)
        rig.pusher.attach(store, asyncio.get_running_loop())
        write_mood(store, emotion="curious")
        await settle()
        assert [f["dominant"] for f in rig.moods()] == ["curious"]
        write_mood(store, emotion="happy")
        write_mood(store, emotion="affectionate")
        await settle()
        assert rig.moods() == [], "a change inside the window pushed at once"
        await asyncio.sleep(WINDOW + 0.05)
        assert [f["dominant"] for f in rig.moods()] == ["affectionate"]
        assert rig.pusher.counts["deferred"] == 2

    asyncio.run(go())


def test_the_same_values_rewritten_push_nothing(store) -> None:
    async def go():
        rig = Rig(store)
        rig.pusher.attach(store, asyncio.get_running_loop())
        write_mood(store)
        await settle()
        rig.moods()
        await asyncio.sleep(WINDOW + 0.05)
        write_mood(store)
        await settle()
        assert rig.moods() == []
        assert rig.pusher.counts["unchanged"] == 1

    asyncio.run(go())


def test_other_state_writes_do_not_fire(store) -> None:
    async def go():
        rig = Rig(store)
        rig.pusher.attach(store, asyncio.get_running_loop())
        store.set("state", "mute", {"json": True}, writer="brain.test")
        await settle()
        assert rig.pusher.counts["changes"] == 0

    asyncio.run(go())


def test_a_write_from_another_thread_is_pushed_on_the_loop(store) -> None:
    """The hub is the loop's; a mind job writing from an executor must not
    broadcast from its own thread. The broadcast's thread is recorded."""
    async def go():
        rig = Rig(store)
        threads: list[int] = []
        real = rig.hub.broadcast_robot

        def recording(session, frame):
            threads.append(threading.get_ident())
            return real(session, frame)

        rig.hub.broadcast_robot = recording
        rig.pusher.attach(store, asyncio.get_running_loop())
        await asyncio.to_thread(write_mood, store)
        await settle(0.05)
        assert len(rig.moods()) == 1
        assert threads == [threading.get_ident()]

    asyncio.run(go())


def test_mood_push_disabled_by_reachyd_pushes_nothing(store) -> None:
    """`REACHYD_MOODPUSH=0` lives inside the converge method; it applies here too."""
    async def go():
        rig = Rig(store)
        rig.converge.mood_push_enabled = False
        rig.pusher.attach(store, asyncio.get_running_loop())
        write_mood(store)
        await settle()
        assert rig.moods() == []
        assert rig.pusher.counts["no_frame"] == 1

    asyncio.run(go())
