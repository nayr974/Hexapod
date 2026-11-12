"""TASK 131 B1.1: the scene reads the gist's fold, and the activity-change opening.

**THE FOLD FIXTURES ARE BUILT BY CALLING PERCEPTION'S OWN WRITER.** Every
`room_now.gist` below comes out of `perception.gist.GistStage.fold()`, driven
through `_do` with a scripted Tier B reply, so the keys, the confirm's two-gist
rule and the `unknown` fallbacks are the ones production produces. A hand-written
fold would share this reader's spelling and pass over a shape no writer makes --
the eleven invented keys of task 112, which is the fault this file exists not to
repeat across a package boundary.
"""

from __future__ import annotations

import numpy as np
import pytest
from brain.context.blocks import GIST_MAX_AGE_S
from brain.row_keys import ROOM_GIST, ROOM_STATE_KEY
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

from perception import gist as gist_mod

PERCEPTION = "perception.room"


# ---------------------------------------------- perception's own fold writer


class _Client:
    """Tier B's triple. One scripted answer per call, as the real client returns."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        answer = self.answers[min(self.calls - 1, len(self.answers) - 1)]
        return (answer, {"prompt_tokens": 300, "completion_tokens": 20}, "stop")

    def describe(self):
        return {"url": "http://example:8004", "model": "tier-b"}


class _Faces:
    def __init__(self, frame):
        self._frame = frame
        self.last = type("L", (), {"fresh": True, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


#: ONE BASE FOR EVERY STAMP IN THIS FILE, and nothing is a literal.
#:
#: The first version of the staleness test below went green against a stale fold
#: because its two stamps came from different places: the fixture's wall clock
#: was an epoch float and the frame's `ts` was a 2026 literal a YEAR apart from
#: it, so `now - seen` was NEGATIVE and every fold read fresh whatever the
#: offset. That is CLAUDE.md's literal-stamp trap in its quietest form -- the
#: test did not fail on the calendar, it just stopped measuring -- and the fix is
#: that every stamp here is derived from `BASE_WALL`.
BASE_WALL = 1_760_000_000.0


def iso(wall: float) -> str:
    import datetime as dt
    return (dt.datetime.fromtimestamp(wall, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def fold_from_perception(*answers: str, calls: int = 2, wall: float = BASE_WALL):
    """A real `room_now.gist`, out of perception's own stage and fold.

    `calls` defaults to 2 because the confirm needs two consecutive gists to
    agree before the fold publishes a changed activity -- so a one-call fixture
    would silently test the UNCONFIRMED path and read `unknown`.

    The frame's `ts` is DERIVED from the same `wall` the stage is given, so the
    fold's own stamp and the clock a reader measures it against cannot drift
    apart.
    """
    frame = np.zeros((64, 64, 3), dtype=np.uint8)
    frame[:, :, 1] = 200
    stage = gist_mod.GistStage(_Faces(frame), client=_Client(*answers),
                               clock=lambda: 0.0, wall=lambda: wall, start=False)
    for _ in range(calls):
        stage._do((frame, iso(wall), "e1"))
    return stage.fold()


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def write_room(store, *, gist, ts=None, attentive=False):
    ts = ts or iso(BASE_WALL)
    store.set("state", ROOM_STATE_KEY, {"json": {
        "ts": ts, "camera_ok": True, "camera": "ok", "people": 1, "unknowns": 0,
        "n_present": 1, "names": ["Ryan"], "roster": [{
            "key": "id:Ryan", "identity": "Ryan", "pid": None, "status": "known",
            "attentive": attentive, "last_seen": ts, "last_seen_age_s": 0.2,
            "present_s": 40.0, "in_view": True, "entered": True,
            "confidence": 0.7, "persistence": 1.0, "bearing_rad": -0.1,
            "bearing_deg": -5.9, "frame": "head_camera"}],
        "events": [], ROOM_GIST: gist, "roster_frame": "head_camera",
        "writer": PERCEPTION,
    }}, writer=PERCEPTION)


def _task(store, *, clock=None, wall=None):
    return scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=clock or (lambda: 100.0),
                               wall=wall or (lambda: BASE_WALL))


# -------------------------------------------------------- the fold is read


def test_the_scene_carries_the_CONFIRMED_activity_and_the_number(store):
    fold = fold_from_perception("A man sits at a desk.\nactivity: desk\n"
                                "interruptible: 0.3")
    assert fold[rows.SCENE_ACTIVITY] == "desk", "the fixture's own writer disagrees"
    write_room(store, gist=fold)
    scene = _task(store).compute()
    assert scene[rows.SCENE_ACTIVITY] == "desk"
    assert scene[rows.SCENE_INTERRUPTIBLE] == 0.3


def test_an_UNCONFIRMED_activity_does_not_reach_the_scene(store):
    """One gist is not a confirmation, and the confirm lives in PERCEPTION: the
    scene reading the fold inherits it rather than re-implementing it."""
    fold = fold_from_perception("A man sits at a desk.\nactivity: desk",
                               calls=1)
    assert fold[rows.SCENE_ACTIVITY] == rows.UNKNOWN
    write_room(store, gist=fold)
    assert _task(store).compute()[rows.SCENE_ACTIVITY] == rows.UNKNOWN


def test_the_value_is_PASSED_THROUGH_whatever_its_type(store):
    """Brief 132's open question may turn `interruptible` into a three-level
    word. The scene is not the place that decides what it means, so a word must
    land without a change here -- asserted by driving a word through the real
    writer's own row shape."""
    fold = fold_from_perception("A man sits at a desk.\nactivity: desk\n"
                                "interruptible: 0.3")
    fold[rows.SCENE_INTERRUPTIBLE] = "low"      # what the second patch would write
    write_room(store, gist=fold)
    assert _task(store).compute()[rows.SCENE_INTERRUPTIBLE] == "low"


@pytest.mark.parametrize(("mutate", "why"), [
    (lambda f: None, "no fold at all: perception withheld it"),
    (lambda f: {}, "a fold with nothing in it"),
    (lambda f: {k: v for k, v in f.items()
                if k not in (rows.SCENE_ACTIVITY, rows.SCENE_INTERRUPTIBLE)},
     "a row written before task 132 -- every row in the store today"),
    (lambda f: {**f, "ts": "not a stamp"}, "a fold whose ts cannot be read"),
    (lambda f: {**f, rows.SCENE_ACTIVITY: None}, "an explicit null"),
])
def test_every_withheld_state_reads_UNKNOWN_and_never_None(store, mutate, why):
    """Four silences and one null, all `unknown`, because a consumer's decision
    is the same for every one of them -- and `None` beside `"unknown"` would be
    two spellings for one state, which is the `.get("muted")` fault."""
    fold = fold_from_perception("A man sits at a desk.\nactivity: desk\n"
                                "interruptible: 0.3")
    write_room(store, gist=mutate(fold))
    scene = _task(store).compute()
    assert scene[rows.SCENE_ACTIVITY] == rows.UNKNOWN, why
    assert scene[rows.SCENE_ACTIVITY] is not None
    assert set(scene) == rows.SCENE_KEYS


def test_a_STALE_fold_is_withheld_at_the_SAME_bound_as_the_scene_line(store):
    """`blocks.GIST_MAX_AGE_S`, re-derived from the fold's own `ts` against this
    clock -- not taken from its `age_s`, which is perception's age at publish.
    The two readers must not be able to disagree about whether the gist is
    current: one rendering a sentence to the model while the other publishes an
    activity from the same row would be the worst kind of split."""
    wall = BASE_WALL
    fold = fold_from_perception("A man sits at a desk.\nactivity: desk\n"
                                "interruptible: 0.3", wall=wall)
    write_room(store, gist=fold)
    inside = _task(store, wall=lambda: wall + GIST_MAX_AGE_S - 1.0).compute()
    assert inside[rows.SCENE_ACTIVITY] == "desk"
    outside = _task(store, wall=lambda: wall + GIST_MAX_AGE_S + 1.0).compute()
    assert outside[rows.SCENE_ACTIVITY] == rows.UNKNOWN
    assert outside[rows.SCENE_INTERRUPTIBLE] == rows.UNKNOWN


# ------------------------------------------- the activity-change opening


@pytest.mark.parametrize(("before", "after", "expected", "why"), [
    ("desk", "eating", True, "a confirmed change is the opening"),
    ("desk", "desk", False, "the same word is not a change"),
    (rows.UNKNOWN, "desk", False, "the first reading of a session is not a change"),
    ("desk", rows.UNKNOWN, False, "losing the reading is not a change"),
    (rows.UNKNOWN, rows.UNKNOWN, False, "two silences are not a change"),
    (None, "desk", False, "a null is not a value"),
    ("desk", None, False, "and neither is losing one"),
])
def test_the_detector_is_driven_both_ways_on_every_pair(before, after, expected, why):
    assert scene_mod.activity_change_opening(before=before, after=after) is expected, why


def test_the_sequence_the_design_names_desk_then_eating(store):
    """Design 3.2's "a finished activity", end to end through the real writer:
    two gists agreeing on `desk`, then two agreeing on `eating`, and ONE opening
    at the second pair -- not at the first reading and not at every tick after."""
    t = _task(store)
    write_room(store, gist=fold_from_perception(
        "A man sits at a desk.\nactivity: desk\ninterruptible: 0.3"))
    assert t.tick() is not None
    assert t.describe()["openings"] == 0, "the first reading fired an opening"

    write_room(store, gist=fold_from_perception(
        "A man eats at the table.\nactivity: eating\ninterruptible: 0.8"))
    assert t.tick() is not None
    found = store.query("ledger", where={"source": rows.SOURCE},
                        order="id desc", limit=5)
    kinds = [r["json"]["kind"] for r in found if r["json"].get("event") == rows.OPENING]
    assert kinds == [rows.OPENING_ACTIVITY_CHANGE], found
    row = found[0]["json"]
    assert set(row) == rows.OPENING_KEYS
    #: BRIEF 452: the enum is the room's -- and the room here is ONE named
    #: person, which is the SEV actor's fail-closed rule for naming whose it is.
    assert row["who"] == "id:Ryan", row
    assert row["window_s"] == rows.ACTIVITY_CADENCE_S
    assert row["detector"] == "activity_confirmed_change"

    # and it does not fire again while the activity holds
    write_room(store, gist=fold_from_perception(
        "A man eats at the table.\nactivity: eating\ninterruptible: 0.8"))
    t.tick()
    assert t.describe()["openings"] == 1, "the held activity fired twice"


def test_a_stale_patch_between_two_readings_does_not_fire_twice(store):
    """`unknown` in the middle must not produce two openings: desk -> unknown is
    refused, and unknown -> eating is refused, so the pair costs ONE opening when
    the reading comes back changed and none when it comes back the same."""
    t = _task(store)
    write_room(store, gist=fold_from_perception(
        "A desk.\nactivity: desk\ninterruptible: 0.3"))
    t.tick()
    write_room(store, gist=None)                      # the fold goes away
    t.tick()
    assert t.describe()["openings"] == 0
    write_room(store, gist=fold_from_perception(
        "A desk.\nactivity: desk\ninterruptible: 0.3"))
    t.tick()
    assert t.describe()["openings"] == 0, "the same activity returning fired"


def test_a_RESTART_mid_activity_does_not_fire_an_opening(store):
    """The restart is a publish, and this is the attentive episode's lesson in
    the field task 132 added: a fresh process reads `unknown` -> `desk` as a
    change unless it takes the previous scene's activity up."""
    fold = fold_from_perception("A desk.\nactivity: desk\ninterruptible: 0.3")
    write_room(store, gist=fold)
    first = _task(store)
    assert first.tick() is not None
    assert first.describe()["openings"] == 0

    second = _task(store)                             # the restart
    assert second.loaded is True
    assert second._activity == "desk", "the activity was not taken up"
    write_room(store, gist=fold, attentive=False)
    second.tick()
    assert second.describe()["openings"] == 0, \
        "the restart wrote an opening the room did not cause"


def test_the_fifth_kind_is_in_the_closed_vocabulary():
    assert rows.OPENING_ACTIVITY_CHANGE in rows.OPENING_KINDS
    #: BRIEF 455 added the sixth, `quiet_settled`; BRIEF 458 the seventh, `noticed`.
    assert len(rows.OPENING_KINDS) == 7
    assert len(set(rows.OPENING_KINDS)) == 7


def test_the_scenes_activity_is_always_in_PERCEPTIONS_vocabulary(store):
    """The assertion is on the VOCABULARY, not on a Python type (planning's
    ruling): the scene passes the fold's value through, so what keeps it a closed
    set is that perception's confirm only ever publishes one of its own words,
    and the two boxes share those constants. A reader of the scene can therefore
    switch on `activity` -- which is the whole reason it is an enum.

    `interruptible` deliberately gets no such assertion: brief 132's open
    question may turn it from a float into a word, and a test pinning its type
    here would go red on a change this row is designed to absorb.
    """
    allowed = set(gist_mod.ACTIVITIES) | {rows.UNKNOWN}
    for answer, expected in (
        ("A desk.\nactivity: desk\ninterruptible: 0.3", "desk"),
        ("A man eats.\nactivity: eating\ninterruptible: 0.9", "eating"),
        ("A man moves.\nactivity: dancing", rows.UNKNOWN),      # outside the enum
        ("A quiet room.", rows.UNKNOWN),                       # no lines at all
    ):
        write_room(store, gist=fold_from_perception(answer))
        got = _task(store).compute()[rows.SCENE_ACTIVITY]
        assert got in allowed, got
        assert got == expected, answer
