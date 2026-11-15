"""TASK 131 B1: the scene task — drain, coalesce, compute, write on change.

The `room_now` fixtures are built by calling **perception's own room writer**
rather than hand-written, so a reader's invented spelling cannot make these green
(task 112, eleven invented keys). The process-wide `speaking_state` and
`speech_onset` singletons are swapped and restored by this file's own fixture,
because a state left behind outlives the file and fails an unrelated test in
another order (task 110 B.5).
"""

from __future__ import annotations

import asyncio

import pytest
from brain.row_keys import ROOM_STATE_KEY
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

from brain import speaking_state, speech_onset

PERCEPTION = "perception.room"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture(autouse=True)
def _singletons(tmp_path):
    """Swap and restore BOTH process-wide readers this task consults.

    Each through its OWN swap API, because the two modules do not share a
    shape: `speaking_state` holds a module-level `WRITER` that `writer()`
    returns, and `speech_onset` builds its `_WRITER` lazily from the
    environment and swaps it with `set_writer`. Assigning `WRITER` on the
    second would leave `writer()` building a third one from `os.environ`.
    """
    speaking_before = speaking_state.WRITER
    speaking_state.WRITER = speaking_state.SpeakingWriter()
    onset_before = speech_onset.set_writer(
        speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json")))
    yield
    speaking_state.WRITER = speaking_before
    speech_onset.set_writer(onset_before)


def write_room(store, *, roster=(), ts="2026-10-02T06:00:00.000Z"):
    """`state.room_now` as perception writes it, through the store."""
    store.set("state", ROOM_STATE_KEY, {"json": {
        "ts": ts, "camera_ok": True, "camera": "ok",
        "people": sum(1 for r in roster if r.get("identity")),
        "unknowns": sum(1 for r in roster if not r.get("identity")),
        "n_present": len(roster), "names": [r["identity"] for r in roster if r.get("identity")],
        "roster": list(roster), "events": [], "gist": None,
        "roster_frame": "head_camera", "writer": PERCEPTION,
    }}, writer=PERCEPTION)


def roster_entry(*, key="id:Ryan", identity="Ryan", pid=None, attentive=False,
                 present_s=30.0, bearing_deg=-5.9):
    return {"key": key, "identity": identity, "pid": pid, "status": "known",
            "attentive": attentive, "last_seen": "2026-10-02T06:00:00.000Z",
            "last_seen_age_s": 0.2, "present_s": present_s, "in_view": True,
            "entered": True, "confidence": 0.7, "persistence": 1.0,
            "bearing_rad": -0.103, "bearing_deg": bearing_deg,
            "frame": "head_camera"}


def _task(store, clock=None):
    feed = scene_mod.SceneFeed()
    t = scene_mod.SceneTask(store, feed, clock=clock or (lambda: 100.0))
    return t, feed


# ------------------------------------------------------------ the empty store


def test_an_unseen_room_computes_NOTHING_and_an_empty_room_computes_a_SCENE(store):
    """The brief's rule, and the two are different facts. No `room_now` at all
    means we have never seen the room; a `room_now` with nobody in it means the
    room is empty, and a reader must be able to tell them apart."""
    t, _ = _task(store)
    assert t.compute() is None                       # never seen
    write_room(store, roster=())
    scene = t.compute()
    assert scene is not None and scene["people"] == []
    assert set(scene) == rows.SCENE_KEYS


# ------------------------------------------------------- the identity classes


@pytest.mark.parametrize("entry,expected", [
    (roster_entry(identity="Ryan"), rows.IDENTITY_NAMED),
    (roster_entry(key="anon:450ed9", identity=None, pid="450ed9"), rows.IDENTITY_ANON),
    (roster_entry(key="tr:6c1d52", identity=None, pid=None), rows.IDENTITY_STRANGER),
])
def test_each_identity_class_comes_from_the_rosters_own_fields(store, entry, expected):
    t, _ = _task(store)
    write_room(store, roster=[entry])
    assert t.compute()["people"][0]["identity"] == expected


def test_the_scene_carries_no_name_beyond_the_rosters_own_key(store):
    """`who` is the roster key `room_now` already publishes. The CLASS is what
    the scene adds, and `identity` must never be the name itself."""
    t, _ = _task(store)
    write_room(store, roster=[roster_entry(identity="Ryan")])
    person = t.compute()["people"][0]
    assert person["identity"] == rows.IDENTITY_NAMED
    assert person["identity"] != "Ryan"
    assert person["who"] == "id:Ryan"


# ------------------------------------------------------- write on change only


def test_the_scene_is_written_on_CHANGE_and_not_on_every_room_write(store):
    """Perception writes `room_now` every tick. A scene row per tick would make
    a `state` row into a log, which is what `state` rows exist not to be."""
    t, _ = _task(store)
    write_room(store, roster=[roster_entry()])
    assert t.tick() is not None                      # first scene
    assert t.tick() is None                          # nothing moved
    assert t.tick() is None
    write_room(store, roster=[roster_entry(attentive=True)])
    assert t.tick() is not None                      # attention moved
    assert t.describe()["scene_writes"] == 2


def test_a_sub_second_drift_in_since_is_not_a_change(store):
    """`since` and `attentive_since` move continuously, so an exact comparison
    would call every tick a change and the row would be a log again."""
    clock = [100.0]
    t, _ = _task(store, clock=lambda: clock[0])
    write_room(store, roster=[roster_entry(present_s=30.0)])
    assert t.tick() is not None
    write_room(store, roster=[roster_entry(present_s=30.4)])
    assert t.tick() is None, "a 0.4 s drift wrote a new scene"
    write_room(store, roster=[roster_entry(present_s=34.0)])
    assert t.tick() is not None, "four seconds is a change"


# ---------------------------------------------------------- the drain and loop


def test_the_loop_coalesces_a_backlog_into_one_computation(store):
    """The hook cannot know how many notifications are behind it, so coalescing
    is the drainer's job — the reason the hook must not decide anything."""
    async def run():
        t, feed = _task(store)
        feed.bind_loop(asyncio.get_running_loop())
        scene_mod.register(store, feed)
        for i in range(10):
            write_room(store, roster=[roster_entry(present_s=30.0 + i)])
        await asyncio.sleep(0)
        task = asyncio.create_task(t.run())
        await asyncio.sleep(0.1)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        d = t.describe()
        assert d["coalesced"] >= 8, d
        assert d["scene_writes"] == 1, d
    asyncio.run(run())


def test_a_bad_tick_does_not_end_the_task(store):
    """The task outlives one failed computation: a scene that stops updating
    because of one unreadable row is a silent stop."""
    async def run():
        t, feed = _task(store)
        feed.bind_loop(asyncio.get_running_loop())
        boom = {"n": 0}

        def failing(*_reads):                       # BRIEF 490 (3): `tick(reads)`
            boom["n"] += 1
            raise RuntimeError("a bad tick")

        t.tick = failing                             # type: ignore[method-assign]
        task = asyncio.create_task(t.run())
        feed.queue.put_nowait(("state", ROOM_STATE_KEY))
        feed.queue.put_nowait(("state", ROOM_STATE_KEY))
        await asyncio.sleep(0.05)
        assert boom["n"] >= 1
        assert not task.done(), "one bad tick ended the task"
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    asyncio.run(run())


# ------------------------------------------------------- the attentive opening


def test_a_held_look_after_an_absence_writes_ONE_opening_not_one_per_tick(store):
    """The hold's other half: armed once per episode. Without the disarm a held
    look writes an opening every tick for as long as it is held, which is the
    100-an-hour problem with extra steps."""
    clock = [1000.0]
    t, _ = _task(store, clock=lambda: clock[0])

    write_room(store, roster=[roster_entry(attentive=False)])
    t.tick()                                          # not attentive: away stamp
    clock[0] += 12.0                                  # away 12 s
    write_room(store, roster=[roster_entry(attentive=True)])
    t.tick()                                          # episode begins
    clock[0] += 6.0                                   # held 6 s
    write_room(store, roster=[roster_entry(attentive=True, present_s=48.0)])
    t.tick()
    assert t.describe()["openings"] == 1, t.describe()

    clock[0] += 6.0
    write_room(store, roster=[roster_entry(attentive=True, present_s=54.0)])
    t.tick()
    assert t.describe()["openings"] == 1, "the same look fired twice"


def test_a_brief_look_writes_no_opening(store):
    """3 s is inside s1's p25 dwell of 6.6 s: this is the jitter the hold
    exists to refuse."""
    clock = [1000.0]
    t, _ = _task(store, clock=lambda: clock[0])
    write_room(store, roster=[roster_entry(attentive=False)])
    t.tick()
    clock[0] += 12.0
    write_room(store, roster=[roster_entry(attentive=True)])
    t.tick()
    clock[0] += 3.0
    write_room(store, roster=[roster_entry(attentive=True, present_s=45.0)])
    t.tick()
    assert t.describe()["openings"] == 0


def test_the_opening_row_lands_in_the_ledger_under_the_social_source(store):
    clock = [1000.0]
    t, _ = _task(store, clock=lambda: clock[0])
    write_room(store, roster=[roster_entry(attentive=False)])
    t.tick()
    clock[0] += 12.0
    write_room(store, roster=[roster_entry(attentive=True)])
    t.tick()
    clock[0] += 6.0
    write_room(store, roster=[roster_entry(attentive=True, present_s=48.0)])
    t.tick()
    found = store.query("ledger", where={"source": rows.SOURCE}, order="id desc", limit=5)
    kinds = [r["json"]["kind"] for r in found if r["json"].get("event") == rows.OPENING]
    assert kinds == [rows.OPENING_ATTENTIVE], found
    assert set(found[0]["json"]) == rows.OPENING_KEYS


# ------------------------------------------------------------- the readings


def test_speaking_and_onset_come_from_the_process_wide_writers(store):
    """Both are swapped by this file's fixture; the task must read them rather
    than cache a value from startup."""
    t, _ = _task(store)
    write_room(store, roster=[roster_entry()])
    assert t.compute()["conversation"]["speaking"] is False
    # Through the writer's own call, not its private field: `note` returns
    # early while no store is bound, so a test that set `_busy` by hand would
    # pass over a writer the robot's own path could not have moved.
    speaking_state.writer().bind(store)
    speaking_state.writer().note(True, "clause", session_id="reachy")
    assert speaking_state.writer().describe()["busy"] is True
    assert t.compute()["conversation"]["speaking"] is True


def test_no_turn_row_reads_as_unknown_rather_than_a_long_quiet(store):
    """An empty `turns` table is no evidence the conversation ended."""
    t, _ = _task(store)
    write_room(store, roster=[roster_entry()])
    conv = t.compute()["conversation"]
    assert conv["since_last_turn_end_s"] is None
    assert conv["ended"] is False


# ------------------------------------------------- a restart mid-episode


def seed_scene_mid_episode(store, t):
    """Drive a task to a held attentive look and return its scene row."""
    write_room(store, roster=[roster_entry(attentive=False)])
    t.tick()
    return t


def test_a_RESTART_mid_episode_reloads_the_scene_and_fires_no_second_opening(store):
    """**The restart is a publish, and a scene task is restarted by it.**

    A fresh task with an empty memory sees a person who has been attentive for
    minutes as a NEW episode, because `attentive_since` lives in the process.
    Nothing in the room changed, so an opening written here is an opening caused
    by the restart -- and with `Restart=on-failure` on the unit that is one per
    crash, forever, exactly the noise the 10 s/5 s hold exists to refuse.

    So the task reloads `state.social.scene` and takes the episode as ALREADY
    RUNNING: the person's `attentive_since` comes back, and the arming stamp does
    not, so this episode cannot fire again in the new process. The cost is a real
    opening lost when a restart lands inside the 5 s hold; a lost opening is
    silence and a duplicate is the robot opening its mouth twice.
    """
    clock = [1000.0]
    first = scene_mod.SceneTask(store, scene_mod.SceneFeed(), clock=lambda: clock[0])
    write_room(store, roster=[roster_entry(attentive=False)])
    first.tick()
    clock[0] += 12.0
    write_room(store, roster=[roster_entry(attentive=True)])
    first.tick()
    clock[0] += 6.0
    write_room(store, roster=[roster_entry(attentive=True, present_s=48.0)])
    first.tick()
    assert first.describe()["openings"] == 1
    before = store.get("state", rows.SCENE_STATE)["json"]

    # the restart: a new process, the same store, the same room
    clock[0] += 30.0
    second = scene_mod.SceneTask(store, scene_mod.SceneFeed(), clock=lambda: clock[0])
    assert second.loaded is True, "the scene was not reloaded"
    person = before["people"][0]
    assert second._attentive_since.get(person["who"]) is not None, \
        "the episode was not taken as already running"

    write_room(store, roster=[roster_entry(attentive=True, present_s=78.0)])
    second.tick()
    assert second.describe()["openings"] == 0, \
        "the restart wrote an opening the room did not cause"


def test_the_reloaded_episode_keeps_its_AGE_rather_than_restarting_it(store):
    """`attentive_since` is a duration a reader acts on, so a restart must not
    reset it to zero: "they just looked up" and "they have been watching for a
    minute" are the two states this field exists to separate."""
    clock = [1000.0]
    #: The wall clock moves WITH the monotonic one, as it does on the box.
    #: Both are driven because the reload reads the gap from the row's wall
    #: stamp: a test that moved only the monotonic clock would be asking for
    #: a measurement the restarted process cannot make.
    wall = [1_760_000_000.0]

    def tick_both(dt):
        clock[0] += dt
        wall[0] += dt

    def task():
        return scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                                   clock=lambda: clock[0], wall=lambda: wall[0])

    first = task()
    write_room(store, roster=[roster_entry(attentive=True)])
    first.tick()
    tick_both(40.0)
    write_room(store, roster=[roster_entry(attentive=True, present_s=70.0)])
    row = first.tick()
    assert row["people"][0]["attentive_since"] == pytest.approx(40.0, abs=0.5)

    tick_both(5.0)                                # the restart's own gap
    second = task()
    write_room(store, roster=[roster_entry(attentive=True, present_s=75.0)])
    again = second.tick()
    assert again is not None
    assert again["people"][0]["attentive_since"] == pytest.approx(45.0, abs=1.0), \
        "the reloaded episode restarted its clock"


def test_an_unreadable_scene_row_leaves_a_task_that_still_works(store):
    """The reload is a convenience, never a dependency: a row from an older
    shape must not stop the scene from being computed at all."""
    store.set("state", rows.SCENE_STATE, {"json": {"event": "social.scene"}},
              writer="an.older.shape")
    t = scene_mod.SceneTask(store, scene_mod.SceneFeed(), clock=lambda: 100.0)
    assert t.loaded is False
    write_room(store, roster=[roster_entry()])
    assert t.tick() is not None


def test_a_RESTART_over_an_unchanged_room_writes_no_second_scene(store):
    """The other half of the reload: `_last_row` comes back too, so a restart
    over a room nobody moved in writes nothing. Without it every restart appends
    a scene identical to the one already there, which is a `state` row keeping a
    log of restarts."""
    clock = [1000.0]
    wall = [1_760_000_000.0]

    def task():
        return scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                                   clock=lambda: clock[0], wall=lambda: wall[0])

    write_room(store, roster=[roster_entry(attentive=False)])
    first = task()
    assert first.tick() is not None
    second = task()
    assert second.loaded is True
    assert second.tick() is None, "the restart rewrote a scene nothing had changed"
    assert second.describe()["scene_writes"] == 0
