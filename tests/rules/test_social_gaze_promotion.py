"""TASK 168: the gaze policy's held `who` must follow a roster PROMOTION.

**THE FAULT, IN RYAN'S WORDS (2026-10-13 23:40Z):** the robot greeted him, then
"wildly looked down and right and stopped tracking my face for about 15 seconds
(even though the console showed it detected, it did not center it to my track)
and stayed frozen in place with only its antenna moving".

**AND IN THE ROWS** (gx10-1's measurement; the head was motionless 23:40:12.420
to 23:40:39.869Z, 27.449 s by `body.pose` edges):

    23:39:31.959  person.enter        anon:4d3e23
    23:39:33.345  social.gaze_policy  follow who=anon:4d3e23 from=explore
    23:40:03.383  person.enter        id:Ryan      (the same man, now identified)
    23:40:03.409  social.focus        who=id:Ryan
    23:40:39.808  person.leave        anon:4d3e23
    23:40:39.810  social.gaze_policy  follow who=id:Ryan from=follow  (36.401 s)

Perception held TWO CONCURRENT KEYS FOR ONE MAN and **no `person.key_migrated`
row was ever written for the transition** (1,323 such rows all-time, 48 in 24 h,
0 in a fifteen-minute window around the event), so `MomentTask._apply_migrations`
never ran on those keys, the 31.4 s of focus accumulated under `anon:4d3e23`
stayed where it was, `best_focus` went on correctly returning the highest-focus
present person -- the anon key -- and `gaze_policy.on_frame` went on correctly
refusing every frame of the person its `Follow` is not about. With no frames the
shell's face-lost machine decayed `waiting_weight` to 0.0 at
`attention.FACE_LOST_DELAY_S`, `voices.py`'s AttentionVoice returned early on
`weight <= 0`, and the head sat on its 0.04 rest spring until the retired key
LEFT and the policy re-targeted 2 ms later.

**THREE PIECES OF CORRECT CODE SIT NEXT TO THE DEFECT AND THIS FILE EXISTS
PARTLY TO STOP THE NEXT READER REPAIRING THEM:**

  `gaze_policy.py:704`/`:706`   `passes = policy.who is None or who ==
                                policy.who`. Refusing another key's frames is
                                the ONLY thing a targeted policy does; letting
                                an unmatched frame pass would take `Away` and
                                `Glance` away with it. Pinned by
                                `test_a_follow_refuses_the_other_keys_frames_
                                and_that_is_the_whole_point` below and by
                                `test_social_gaze_policy.py`'s own pair.
  `Moment.best_focus`           returned the highest-focus PRESENT person, which
                                is its contract, on a level nothing had moved.
  `MomentTask._apply_migrations` never ran, because there was no row to drain.
                                Had it run it WOULD have moved the level
                                (`moment.py:904-917`: `anon` carried 31.4 s of
                                accumulated focus against `id:Ryan`'s fresh one,
                                so `decay(leaving) > decay(staying)`), which pops
                                the retiring key and hands `best_focus` the new
                                one -- so the fault could not have occurred.

**SO THE SOCIAL SIDE NEEDS NO PRODUCTION CHANGE AND THIS FILE IS THE WHOLE OF
ITEM 1.** What was missing was a test that REDS WHEN THE ROW IS GONE. Every
existing migration test in `test_social_focus_raise.py` re-keys the roster so
that the promoted key is the ONLY person present, and on that fixture the tick
raises `id:Ryan` directly and renders `Follow('id:Ryan')` with no migration row
at all (`test_A_LEVEL_UNDER_A_RETIRED_KEY_MOVES_TO_THE_SURVIVING_ONE` asserts
`migrated == 0` and `migrations_stale >= 1` and says so in its own text). That is
the where-a-wrong-rule-and-a-right-one-agree fixture: the tidiest input.

**THE DISCRIMINATING FIXTURE IS THE LIVE ONE: BOTH KEYS PRESENT AT ONCE, the
retired one holding the accumulated level.** It is the only shape in which the
row is load-bearing, and it is what the rows above show. Driven in BOTH
directions -- the promotion `anon: -> id:` and RYAN-DECISIONS 60's demotion
`id: -> anon:` -- so a fix in one direction cannot silently break the other.

**AND IT IS DRIVEN THROUGH THE FOLLOWER, not through the policy's name.** A
`social.gaze_policy` row reading `follow` is exactly what this fault looked like
from outside, twice now (2026-10-09's `passed` 22 against `dropped` 8,429 and
this one), so the assertion is the frames: `passed` moving, `dropped` flat, and
his label on the body's own `state.target`. The chain is
`test_body_gaze_relay.py`'s -- perception's real `GazeStage` writing its real
`GazeDocument`, the real `GazeRelay` polling it, the real hub, the real body
applier and consumer, every frame validated against the frozen v2 schema on the
way in -- with the social layer bolted on at the SAME clock, because the relay's
staleness horizon and the moment's decay are the same box's clock in production
and a rig with two dials tests its own arithmetic.

Every fixture is built by calling a writer: the room through the store as
perception's room writer publishes it, the scene by the real `SceneTask.compute`,
the migration row in perception's own live shape, and the face by the real
`Detection`/`Face`/`Match` classes so the producer names the track itself.
"""

from __future__ import annotations

import pathlib

import pytest
from brain.body import gaze_relay
from brain.body.gaze_policy import (
    SLEEP_PITCH_DEG,
    Explore,
    Follow,
    GazePolicyDriver,
)
from brain.row_keys import BODY_GAZE_DROP_EVENT, GAZE_DROP_WRITES
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

#: The helpers are IMPORTED rather than copied a fifth time, which is
#: `test_social_conversation_hold.py`'s choice and its reason: a hand-written
#: dict shaped like `state.room_now` is the fixture fault CLAUDE.md names, and
#: four copies of these already exist.
from tests.rules.test_body_gaze_relay import Rig as ChainRig
from tests.rules.test_social_focus_raise import (
    _publish,
    arm_migrations,
    migration_row,
    roster_entry,
    run_row,
    write_room,
)
from tests.rules.test_social_gaze_policy import (
    RYAN_KEY,
    RYAN_LABEL,
    acquire_named,
    is_face,
    named_face,
)

#: The two keys perception held for one man at 23:39:31.959 and 23:40:03.383Z.
ANON_KEY = "anon:4d3e23"
#: His pid on the `id:` row, from the same event ("`pid='450ed9'`").
PID = "450ed9"
#: The pid the anon row carried, which is the anon key's own suffix.
ANON_PID = "4d3e23"
#: RYAN-DECISIONS 60's demotion target: the key perception re-inserts him under
#: when the gallery vote lets go (`anon:<pid>`, `people.entity_key`).
DEMOTED_KEY = f"anon:{PID}"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


class Rig:
    """The full chain, plus the social layer, on ONE clock.

    **THE RELAY AND THE PRODUCER ARE REAL AND THAT IS NOT A DETAIL.** The two
    halves of this fault live on either side of `GazeRelay._poll_document` --
    the policy's held key is set by `Moment.tick` and the frame's key is written
    by `perception/gaze.py:build_target` -- so a rig with a `_Relay` stub that
    appends policies to a list (the right stub for a question about the moment,
    and what three other files use) cannot see the seam at all and would pass
    whatever `on_frame` did. A test of a component's caller drives the caller.
    """

    def __init__(self, store, tmp_path: pathlib.Path, rest=None) -> None:
        self.chain = ChainRig(tmp_path)
        self.store = store
        #: TASK 171's FOLLOW-UP, agreed by both boxes: `None` is what every
        #: test in this file passed before, and it reads AWAKE -- which is the
        #: problem, because a `Moment` built with the WRONG object read awake
        #: too (`app.py` handed it the `RestWatcher`, which has no `depth`, and
        #: `rest_factor()` was 1.0 for four weeks). A rig that can take a real
        #: scalar is what lets ONE test assert the reading EVER changes
        #: instead of six pinning the awake path.
        self.rest = rest
        #: **AND THE SAME SCALAR GOES TO THE RELAY'S DRIVER, which is a
        #: BLINDNESS THIS RIG HAD UNTIL TASK 176.** `app.py:2485-2488` builds
        #: ONE driver with `rest=lambda: (self.gates.rest.depth,
        #: self.gates.rest.resting)`; `ChainRig` builds the relay with no
        #: `policy=` at all, so `gaze_relay.py:1297` made a default
        #: `GazePolicyDriver(FOLLOW_ANY)` whose `rest_read` is None -- WIDE
        #: AWAKE BY DESIGN. So this rig's `Moment` read asleep while the head's
        #: own driver read awake, and the decision-68 test below measured an
        #: AWAKE driver's frames and called them a sleeping robot's. Attached
        #: here and not by changing `ChainRig`, for the reason the `ledger`
        #: line below gives: that rig's tests are about frames, not rest.
        if rest is not None:
            self.chain.relay.policy = GazePolicyDriver(
                self.chain.relay.policy.policy,
                rest=lambda: (rest.depth, rest.resting))
        #: TASK 168 ITEM 2's SINK, wired as `app.py` wires it, so the rows this
        #: sequence writes are findable by the same census a reader would run
        #: against the live store. `ChainRig` builds the relay without one
        #: (every test in that file is about frames, not rows), so it is
        #: attached here rather than by changing that rig for every caller.
        self.chain.relay.ledger = lambda row: store.append(
            "ledger", {"source": gaze_relay.LEDGER_SOURCE, "json": dict(row)},
            writer=gaze_relay.WRITER)
        #: `app.py` hands one clock to the relay, the scene and the moment. The
        #: chain's wall clock is that one dial here; it advances only in
        #: `chain.tick`, so every social tick below is taken at a stated instant.
        self.clock = lambda: self.chain.wall[0]
        self.feed = scene_mod.SceneFeed()
        self.scene_task = scene_mod.SceneTask(store, self.feed, clock=self.clock)
        self.moment = moment_mod.Moment(store, relay=self.chain.relay,
                                        clock=self.clock, rest=self.rest)
        self.task = moment_mod.MomentTask(store, self.moment, clock=self.clock)

    # ---- what the robot's head is actually on ------------------------

    @property
    def policy(self):
        return self.chain.relay.policy.policy

    @property
    def counts(self) -> tuple[int, int]:
        """`(passed, dropped)` -- THE PAIR, never one of them.

        `/health` read `policy: follow` while `passed` sat frozen at 22 and
        `dropped` climbed to 8,429 (2026-10-09), so a reading of either alone
        is the reading that made this fault invisible for 36 seconds twice.
        """
        counts = self.chain.relay.policy.counts
        return counts.passed, counts.dropped

    def social_tick(self) -> None:
        """One scene reading and one moment tick, as `app.py`'s loop takes them."""
        _publish(self.scene_task, self.store)
        self.task.tick()

    def one_frame(self, faces) -> list[dict]:
        """ONE producer tick, ONE relay poll, ONE body delivery.

        Separate from `frames` below because "from the FIRST frame" is the
        assertion the brief asks for and a loop cannot make it.
        """
        self.chain.tick(list(faces))
        self.chain.poll()
        return [f for f in self.chain.deliver() if is_face(f)]

    def frames(self, faces, *, ticks: int) -> list[dict]:
        out: list[dict] = []
        for _ in range(int(ticks)):
            out.extend(self.one_frame(faces))
        return out


@pytest.fixture()
def rig(store, tmp_path):
    return Rig(store, tmp_path)


# --------------------------------------------------------------- the sequence


def _anon_entry():
    """Him as perception first saw him: a track with no name on it."""
    return roster_entry(key=ANON_KEY, identity=None, pid=ANON_PID)


def _named_entry():
    """Him once the gallery named him. `id:Ryan` -- the ROSTER key."""
    return roster_entry(key=RYAN_KEY, identity=RYAN_LABEL, pid=PID)


def _he_arrives_unnamed(rig: Rig) -> None:
    """23:39:31.959 `person.enter anon:4d3e23`, then the turn that follows him.

    The level is raised through the PRODUCTION path -- a run in flight on his
    session is what `scene.conversation_block` reads as `to_robot`, which is
    what `MomentTask._raise_focus` raises on -- and never by calling
    `Moment.note` by hand, so the 31.4 s of accumulated focus the live anon key
    held is a level this fixture really earned.
    """
    write_room(rig.store, roster=[_anon_entry()])
    run_row(rig.store, state="STREAMING")
    rig.social_tick()
    assert rig.policy == Follow(ANON_KEY), (
        rig.policy, "the fixture never reached the state the fault starts from")
    assert rig.moment.focus_of(ANON_KEY) == 1.0


def _the_turn_ends(rig: Rig) -> None:
    """The run reaches a terminal state, so the scene goes `idle`.

    DELIBERATE, and it is what makes the fixture discriminate: in a conversation
    `_raise_focus` pins EVERY present key at 1.0, both of them, and
    `best_focus`'s strict `f > best[1]` would then be decided by the order the
    scene lists people in rather than by whether a level moved. Idle, only the
    retired key holds a level, and the migration row is the ONLY thing that can
    put one on the survivor.
    """
    run_row(rig.store, run_id="r1", state="FINAL")


def _perception_names_the_track(rig: Rig) -> None:
    """The producer emits frames carrying `label='Ryan'`.

    Ticked until the LABEL is on the frame and not until a target is built: a
    target built before the track reaches `known` carries `label: null` and
    would measure the unnamed case under a named test's name
    (`acquire_named`'s own reason, imported rather than restated).
    """
    acquire_named(rig.chain)
    assert rig.chain.stage.last_frame is not None
    assert rig.chain.stage.last_frame.get("label") == RYAN_LABEL


def _both_keys_present(rig: Rig) -> None:
    """23:40:03.383: `id:Ryan` enters and `anon:4d3e23` has NOT left.

    The live shape, and the reason this file exists: the retired key is present
    for another 36.401 s, holding the level, so `best_focus` answers it.
    """
    write_room(rig.store, roster=[_anon_entry(), _named_entry()])
    scene = rig.scene_task.compute()
    assert scene is not None
    assert [p["who"] for p in scene["people"]] == [ANON_KEY, RYAN_KEY], (
        "the fixture does not hold two concurrent keys, which is the fault")


# ------------------------------------------------- 1. THE PROMOTION, GREEN


def test_THE_PROMOTION_ROW_MOVES_THE_POLICY_AND_HIS_FRAMES_PASS_FROM_THE_FIRST_ONE(
        rig) -> None:
    """**THE WHOLE FAULT, as one sequence through the production chain.**

    `person.key_migrated` is the row the live event never had, and it is the
    only thing that differs between this test and the one below it. With it the
    level moves off the retiring key, `best_focus` answers `id:Ryan`,
    `Moment.tick` renders `Follow('id:Ryan')` IN THE SAME TICK, and the very
    next frame perception writes reaches the body with his name on it.

    RED BY REMOVING THE ROW, never by touching a comparison: delete the
    `migration_row` call and this fails at `passed` 0 / `dropped` 1 with
    `Follow('anon:4d3e23')` still in force, which is the live fault to the
    letter.
    """
    rig_arm = rig
    arm_migrations(rig_arm.task, rig_arm.store)
    _he_arrives_unnamed(rig)
    _perception_names_the_track(rig)
    _the_turn_ends(rig)
    _both_keys_present(rig)

    #: THE ROW. Perception's own shape, `key` the key migrated TO and
    #: `retired_from` the one the room's redirect table retired.
    migration_row(rig.store, key=RYAN_KEY, retired_from=ANON_KEY)

    before = rig.counts
    rig.social_tick()

    #: 1. THE DRAIN READ IT AND MOVED A LEVEL. Both numbers, because `migrated`
    #: alone cannot tell a follower that moved nothing from one no row has
    #: reached -- the pair is 2026-10-13's own correction.
    assert rig.task.migration_rows == 1
    assert rig.task.migrated == 1
    assert rig.moment.focus_of(ANON_KEY) == 0.0, "the level stayed on the dead key"
    assert rig.moment.focus_of(RYAN_KEY) >= rows.FOCUS_FOLLOW_F

    #: 2. AND `best_focus` ANSWERS THE SURVIVOR WITH BOTH KEYS STILL PRESENT,
    #: which is the step the live event never took.
    who, level = rig.moment.best_focus([ANON_KEY, RYAN_KEY])
    assert who == RYAN_KEY, (who, level)

    #: 3. THE POLICY IN FORCE ON THE REAL RELAY, through `set_policy` and its
    #: hold, not a recorded offer.
    assert rig.policy == Follow(RYAN_KEY), rig.policy

    #: 4. **THE FRAMES, FROM THE FIRST ONE.** This is the assertion the policy's
    #: name cannot make and the one both namespace faults needed.
    faces = rig.one_frame([named_face()])
    assert faces, (
        f"the first frame after the promotion was refused: {rig.counts} "
        f"(passed, dropped) under {rig.policy}")
    assert [f["label"] for f in faces] == [RYAN_LABEL], faces
    passed, dropped = rig.counts
    assert passed == before[0] + 1, (before, rig.counts)
    assert dropped == before[1], (before, rig.counts, "a frame was dropped")

    #: 5. AND THE BODY'S OWN STATE, which is what "the head follows him" means:
    #: delivered, validated against the frozen v2 schema, applied by
    #: `body/frames.py:_apply_gaze`.
    assert rig.chain.state.target is not None, "nothing reached the body's state"
    assert rig.chain.state.target.label == RYAN_LABEL, rig.chain.state.target

    #: 6. AND IT KEEPS PASSING. One frame proves the edge; a window proves there
    #: is no second gate behind it.
    rig.frames([named_face()], ticks=8)
    passed, dropped = rig.counts
    assert passed == before[0] + 9, (before, rig.counts)
    assert dropped == before[1], (before, rig.counts)


def test_WITHOUT_THE_ROW_THE_POLICY_HOLDS_THE_RETIRED_KEY_AND_EVERY_FRAME_DROPS(
        rig) -> None:
    """**THE CONTROL, AND THE LIVE FAULT PINNED.** The same sequence, no row.

    This is the test above with one call deleted, and it is here for two
    reasons. First, the pair is what discriminates: a change that made the
    follower key-agnostic would turn the test above green for the wrong reason
    and only this one would notice. Second, THIS IS THE READING A READER WILL
    COME HERE TO "FIX" -- `gaze_policy.py:704` refusing a frame whose
    `frame_who()` is not the policy's `who`. It is correct. The defect is the
    MISSING ROW, which is perception's side, and the repair at the root is
    RYAN-DECISIONS 60's (`entity_key` asking the status word where
    `carried_identity(now)` is what it means).

    The numbers here are the live ones in miniature: `policy: follow` on
    `/health`, a healthy 8/s feed, and nothing reaching the body for as long as
    the retired key stays present.
    """
    arm_migrations(rig.task, rig.store)
    _he_arrives_unnamed(rig)
    _perception_names_the_track(rig)
    _the_turn_ends(rig)
    _both_keys_present(rig)
    # NO `migration_row` CALL. That is the whole difference.

    before = rig.counts
    rig.social_tick()

    assert rig.task.migration_rows == 0, "a row arrived; the arm is not the control"
    assert rig.moment.focus_of(ANON_KEY) >= rows.FOCUS_FOLLOW_F
    assert rig.moment.focus_of(RYAN_KEY) == 0.0
    #: `best_focus` IS CORRECT HERE and that is the point: the highest-focus
    #: present person really is the retired key.
    assert rig.moment.best_focus([ANON_KEY, RYAN_KEY])[0] == ANON_KEY
    assert rig.policy == Follow(ANON_KEY), rig.policy

    faces = rig.frames([named_face()], ticks=8)
    assert faces == [], "a frame reached the body; the policy stopped refusing"
    passed, dropped = rig.counts
    assert passed == before[0], (before, rig.counts)
    assert dropped == before[1] + 8, (
        before, rig.counts, "the feed was not healthy, so the zero above is a "
        "dead producer and not a refusal")
    assert rig.chain.state.target is None, rig.chain.state.target


def test_a_follow_refuses_the_other_keys_frames_and_that_is_the_whole_point(
        rig) -> None:
    """**DO NOT 'FIX' `gaze_policy.py:704`/`:706`.** This is what they do.

    Stated here, in the file a reader arrives at from the 27.449 s freeze,
    rather than only in `test_social_gaze_policy.py` where the namespace repair
    lives: a targeted policy that passed an unmatched frame would have no way to
    refuse the frames of the person it is not about, which is the whole of
    `Away`, `Glance` and a named `Follow`. The repair for the freeze is a row,
    not a comparison.
    """
    _perception_names_the_track(rig)
    assert rig.chain.relay.set_policy(Follow("id:Somebody-Else"),
                                      now=rig.clock()), "the relay refused the offer"
    before = rig.counts
    assert rig.frames([named_face()], ticks=4) == []
    assert rig.counts == (before[0], before[1] + 4), (before, rig.counts)

    #: And the SAME frames pass the moment the policy names him, so the zero
    #: above is a refusal and not a broken producer.
    assert rig.chain.relay.set_policy(Follow(RYAN_KEY), now=rig.clock())
    before = rig.counts
    assert len(rig.frames([named_face()], ticks=4)) == 4
    assert rig.counts == (before[0] + 4, before[1]), (before, rig.counts)


# --------------------------------------- 2. THE DEMOTION, THE OTHER DIRECTION


def _he_arrives_named(rig: Rig) -> None:
    """The mirror of `_he_arrives_unnamed`: the level is raised on `id:Ryan`."""
    write_room(rig.store, roster=[_named_entry()])
    run_row(rig.store, state="STREAMING")
    rig.social_tick()
    assert rig.policy == Follow(RYAN_KEY), rig.policy
    assert rig.moment.focus_of(RYAN_KEY) == 1.0


def _the_gallery_lets_go(rig: Rig) -> None:
    """RYAN-DECISIONS 60: the roster re-inserts him under `anon:<pid>`.

    `track.py`'s identity-linger clause sets `status, label = UNCERTAIN, None`
    the instant the gallery vote lets go, `people.entity_key` spells the key
    from the status word, and `sight` blanks `entity.identity` -- so the roster
    carries the SAME MAN under a lower rung with no name on him, and the wire
    stops carrying a label too.
    """
    write_room(rig.store, roster=[roster_entry(key=DEMOTED_KEY, identity=None,
                                               pid=PID)])


def test_THE_DEMOTION_ROW_MOVES_THE_POLICY_TOO_so_the_two_halves_are_one_rule(
        rig) -> None:
    """Decision 60's direction, driven so a fix in one cannot break the other.

    `id: -> anon:` is 252 of gx10-1's 1,311 migration rows and `anon: -> tr:`
    another 429, so DOWN is 52.0 percent of them against a `people.py` docstring
    asserting an entity "only ever migrates up the list". The row driven here is
    the CLEAN shape, with `was_key` and no `retired_from`: the inverted shape
    `room.py:_ledger_event` produces for a demotion moves nothing by
    construction and is pinned as moving nothing by
    `test_social_focus_raise.py::test_THE_INVERTED_DEMOTION_ROW_MOVES_NOTHING_AND_THE_COUNTER_SAYS_SO`.

    **WHAT THIS DIRECTION CANNOT ASSERT, SAID PLAINLY RATHER THAN LEFT AS A
    GREEN TEST'S SILENCE.** A demoted person has no name on the wire, so
    `frame_who()` answers `track:<int>` and a `Follow('anon:…')` refuses his
    frames however correctly the level followed the key. That is the half of the
    2026-10-09 repair that was deliberately left undone and is pinned by
    `test_social_gaze_policy.py::test_an_unnamed_person_still_cannot_be_followed`;
    the counter pair is asserted below so this file states it rather than
    implying the demotion is whole.
    """
    arm_migrations(rig.task, rig.store)
    _he_arrives_named(rig)
    _the_turn_ends(rig)
    _the_gallery_lets_go(rig)

    migration_row(rig.store, key=DEMOTED_KEY, was_key=RYAN_KEY)
    rig.social_tick()

    assert rig.task.migration_rows == 1
    assert rig.task.migrated == 1
    assert rig.moment.focus_of(RYAN_KEY) == 0.0
    assert rig.moment.focus_of(DEMOTED_KEY) >= rows.FOCUS_FOLLOW_F
    #: THE POLICY FOLLOWS THE SURVIVING KEY, which is this item's property in
    #: this direction.
    assert rig.policy == Follow(DEMOTED_KEY), rig.policy

    #: AND HIS FRAMES ARE STILL REFUSED, for the documented reason. The anon
    #: face the producer builds carries no label.
    rig.chain.acquire()
    before = rig.counts
    assert rig.frames([], ticks=4) == []
    passed, dropped = rig.counts
    assert passed == before[0], (before, rig.counts)
    assert dropped > before[1], (
        before, rig.counts, "nothing was offered, so the refusal above is "
        "unmeasured rather than observed")


def test_WITHOUT_THE_ROW_A_DEMOTION_FALLS_TO_EXPLORE_WITH_HIM_IN_FRAME(
        rig) -> None:
    """The control for the demotion, and decision 60's recorded symptom exactly.

    "`best_focus` iterates a present key with no focus history and `render`
    falls to Explore with his face on the wire" -- 12 of 12 real instances
    0.1 to 2.7 s after a `was_key='id:Ryan'` demotion (gx10-1, 2026-10-13). With
    no row the level is stranded on a key nobody is present under, `best_focus`
    answers `(None, 0.0)`, and the head starts sweeping the room.
    """
    arm_migrations(rig.task, rig.store)
    _he_arrives_named(rig)
    _the_turn_ends(rig)
    _the_gallery_lets_go(rig)
    # NO `migration_row` CALL.
    rig.social_tick()

    assert rig.task.migration_rows == 0
    assert rig.moment.focus_of(RYAN_KEY) >= rows.FOCUS_FOLLOW_F, "the stranded level"
    assert rig.moment.focus_of(DEMOTED_KEY) == 0.0
    assert rig.moment.best_focus([DEMOTED_KEY]) == (None, 0.0)
    assert isinstance(rig.policy, Explore), rig.policy


# ------------------------------- 3. THE ROW, FOUND BY A CENSUS (ITEM 2)


def test_THE_DROP_IS_TWO_ROWS_A_CENSUS_FINDS_over_the_whole_driven_sequence(
        rig) -> None:
    """**BRIEF 168 ITEM 2's ACCEPTANCE: the row written, and found by a census.**

    The 27.449 s freeze left NO ROW. `ReachWindow` has carried `passed` against
    `policy_dropped` since task 149 item 3 and publishes them to `/health` only;
    the all-time ledger census for any event matching `%gaze%` or `%relay%`
    returns exactly one event, `social.gaze_policy`, and nothing carrying either
    counter -- so seventy minutes after the event the pair was unrecoverable and
    the chain had to be reconstructed by inference.

    Driven here as the live sequence end to end, and read back with THE QUERY a
    reader would run against the live store -- the indexed read
    `_apply_migrations` uses, because `query`'s `where` cannot reach inside the
    json.
    """
    arm_migrations(rig.task, rig.store)
    _he_arrives_unnamed(rig)
    _perception_names_the_track(rig)
    _the_turn_ends(rig)
    _both_keys_present(rig)
    rig.social_tick()

    #: THE FREEZE: the policy holds the retired key, his frames all refused.
    assert rig.policy == Follow(ANON_KEY)
    rig.frames([named_face()], ticks=12)
    assert rig.counts[0] == 0 and rig.counts[1] >= 12, rig.counts

    #: THE PROMOTION ARRIVES LATE, which is what ended the live event too (the
    #: retired key LEFT and the policy re-targeted 2 ms later).
    migration_row(rig.store, key=RYAN_KEY, retired_from=ANON_KEY)
    rig.social_tick()
    assert rig.policy == Follow(RYAN_KEY)
    rig.frames([named_face()], ticks=6)
    assert rig.counts[0] >= 6, rig.counts

    #: **THE CENSUS.** By `source` and `$.event`, both as constants.
    found = rig.store._conn.execute(
        "SELECT json FROM ledger WHERE source = ? "
        "AND json_extract(json, '$.event') = ? ORDER BY id ASC",
        (gaze_relay.LEDGER_SOURCE, BODY_GAZE_DROP_EVENT)).fetchall()
    import json as _json
    rows_found = [_json.loads(r[0]) if isinstance(r[0], str) else r[0]
                  for r in found]

    #: TWO ROWS FOR A 12-POLL DROP, which is the whole of "on change, not per
    #: tick": the same sequence per tick would be eighteen.
    assert [r["dropping"] for r in rows_found] == [True, False], rows_found
    opened, closed = rows_found
    #: 1. THE ROW THAT OPENS IT NAMES BOTH KEYS, and they are the two different
    #: strings for one man that are the whole fault.
    assert opened["policy_who"] == ANON_KEY
    assert opened["frame_who"] == RYAN_KEY
    assert opened["policy"] == "follow"
    assert opened["passed"] == 0 and opened["policy_dropped"] >= 1
    #: 2. AND THE ROW THAT CLOSES IT CARRIES THE COST AND THE DURATION, so
    #: "how long was the head unfed, and how many frames did it cost" is one
    #: row and not a reconstruction.
    assert closed["policy_who"] == RYAN_KEY and closed["frame_who"] == RYAN_KEY
    #: THE SUM OF THE TWO SPANS IS THE DROP'S WHOLE COST, and the split is
    #: stated rather than guessed: the frame that OPENED the state is counted on
    #: the opening row, so twelve refusals are 1 + 11 and not 0 + 12. An
    #: assertion of 12 on one row was this test's first version and was wrong by
    #: exactly the edge frame.
    assert opened["policy_dropped"] + closed["policy_dropped"] >= 12, (
        opened, closed)
    assert closed["policy_dropped"] >= 11, closed
    assert closed["for_s"] > 0.0
    assert closed["offered"] == closed["passed"] + closed["policy_dropped"]
    #: 3. EVERY DECLARED KEY, equality, on every row.
    for row in rows_found:
        assert set(row) == GAZE_DROP_WRITES, set(row) ^ GAZE_DROP_WRITES
    assert rig.chain.relay.drop.rows == 2
    assert rig.chain.relay.drop.errors == 0


# --------------------------------------------------------------------------
# TASK 171's FOLLOW-UP: the one test that asserts the READING EVER CHANGES
#
# gx10-1's words, and both boxes agree: the `Moment(` constructions in this file
# and its siblings pass no `rest=`, so `Moment.asleep()` reads False in every
# one of them -- WHICH IS THE SAME SHAPE AS THE DEFECT TASK 171 FIXED. `app.py`
# handed `Moment` the `RestWatcher` (no `depth`) for four weeks, `rest_factor()`
# read 1.0 at every depth, and every test agreed with it, because an omitted
# constructor argument and a legitimately awake robot are spelled identically.
#
# So: one test with a REAL `RestScalar` driven to full sleep by the production
# path, asserting both halves -- that the reading changes, and what the robot's
# head does about it.
#
# **AND THE SECOND HALF CAME OUT SHARPER THAN EITHER BOX EXPECTED**, which is
# the whole reason for driving it rather than reasoning from the carve-out:
# asleep, the social layer raises his focus to 1.0 exactly as it does awake,
# but the policy in force is `Follow(None)` and not `Follow('id:Ryan')`. The
# robot asleep tracks WHOEVER IS IN FRAME rather than HIM; awake, the same
# sequence names him. Nobody had read that, and it is decision 68's real
# subject.
# --------------------------------------------------------------------------


def _he_is_in_front_of_a(rig: Rig) -> None:
    """One named arrival, driven WITHOUT asserting what the policy becomes.

    `_he_arrives_named` above asserts `Follow(RYAN_KEY)`, which is the awake
    answer; this helper is the same three lines with the assertion left to the
    caller, because the whole point below is that the answer differs.
    """
    _perception_names_the_track(rig)
    write_room(rig.store, roster=[_named_entry()])
    run_row(rig.store, state="STREAMING")
    rig.social_tick()


def test_A_MOMENT_WITH_A_REAL_SCALAR_READS_ASLEEP_AND_STOPS_TRACKING_ALTOGETHER(
        store, tmp_path) -> None:
    """THE READING CHANGES, AND SO DOES THE TRACKING. **DECISION 68 IS RULED.**

    Half one: at full sleep a `Moment` built with the real scalar answers
    `asleep()` True and `rest_factor()` 0.0 (the gain, `1 - depth`), and the
    same sequence awake answers False and 1.0. Tests that pin only the awake
    path cannot tell that apart from a `Moment` wired to an object with no
    `depth` at all, which is what the live brain had for four weeks.

    Half two, MEASURED HERE AND NOT DERIVED FROM THE CARVE-OUT:

    * asleep -- `openness` is `resting`, his focus is still raised to 1.0, and
      the policy in force is still **`Follow(None)`** (the ruling did not touch
      which policy L3 renders asleep), but **NOT ONE OF HIS FRAMES REACHES THE
      BODY**: the relay drops them and nothing lands in the body's state;
    * awake -- the identical sequence gives **`Follow('id:Ryan')`**, the named
      follow the promotion tests above are about, and his frames pass.

    **THIS TEST ASSERTED THE OPPOSITE UNTIL 2026-10-14 AND SAID SO.** It held
    the carve-out at `body/gaze_policy.py` (`Follow` and `Glance` "NOT scaled
    and not silenced"), named DECISION 68 as its subject, and said: "If the
    ruling is the sleep pose, this test goes red and its replacement asserts
    the pose." **Ryan ruled, RYAN-DECISIONS 68, verbatim: "no, it should drift
    into a sleep pose with head centered."** So the carve-out is gone, the stop
    is `resting` alone, and this is the replacement.

    **AND THE RIG WAS BLIND WHILE IT ASSERTED THAT.** The `Moment` got the real
    scalar; the gaze relay's own `GazePolicyDriver` got none, so it read wide
    awake (`gaze_relay.py:1297`'s default) and "his frames still reach the body
    while the robot sleeps" was measured off an AWAKE driver. The rig now hands
    the one scalar to both, as `app.py:2485-2488` does -- without that this
    test passes either way and proves nothing.

    The DRIFT itself is not measured here, and deliberately: the head in this
    rig has never left centre, so the drift has nowhere to go and a drift and a
    freeze give the same answer. It is measured in
    `test_social_gaze_rest.py::test_asleep_the_head_drifts_to_centre_and_stops_
    following_the_face`, which puts the head on an off-centre face first.
    """
    from tests.conftest import rest_scalar_at

    asleep_scalar = rest_scalar_at(1.0)
    awake_scalar = rest_scalar_at(0.0)
    #: THE FIXTURES REACH THEIR STATES BY THE PRODUCTION PATH, asserted rather
    #: than assumed: a depth solved straight from the formula lands ON the
    #: boundary, where `depth` is 1.0 and `resting` is still False, and every
    #: "asleep" fixture in the suite was awake for exactly that reason
    #: (CLAUDE.md, task 171).
    assert (asleep_scalar.asleep, awake_scalar.asleep) == (True, False)

    rig = Rig(store, tmp_path, rest=asleep_scalar)

    #: HALF ONE: the reading, off the real object.
    assert rig.moment.asleep() is True
    #: `rest_factor` is the GAIN (`1 - depth`, `moment.py:844`): 0.0 at full
    #: sleep, 1.0 awake. Written out because the author of this test had it
    #: backwards first -- and the number that reads 1.0 for ever when the
    #: scalar is MISSING is the same 1.0 that means wide awake, which is task
    #: 171's whole defect in one float.
    assert rig.moment.rest_factor() == 0.0

    #: HALF TWO: the head, driven through the real chain.
    _he_is_in_front_of_a(rig)

    assert rig.moment.describe().get("openness") == "resting"
    assert rig.moment.focus_of(RYAN_KEY) == 1.0, (
        "sleep does not stop the focus being raised; it stops the bid")
    assert rig.policy == Follow(None), (
        f"a sleeping robot still holds an UNTARGETED follow -- decision 68 "
        f"ruled on the HEAD, not on which policy L3 renders; got {rig.policy}")

    #: THE RELAY'S DRIVER READS THE SAME SLEEP THE MOMENT DOES. Asserted, not
    #: assumed: this is the wiring that was missing, and with it missing every
    #: assertion below passes against a wide-awake head.
    assert rig.chain.relay.policy._rest() == (1.0, True), (  # noqa: SLF001
        rig.chain.relay.policy._rest(),  # noqa: SLF001
        "the relay's driver is not reading the scalar the Moment is")

    before = rig.counts
    faces = rig.one_frame([named_face()])
    assert faces == [], (
        f"a face reached the body while the robot was asleep -- decision 68: "
        f"{rig.counts} (passed, dropped) under {rig.policy}")
    assert rig.counts == (before[0], before[1] + 1), (
        before, rig.counts,
        "the frame was neither passed nor counted as dropped")
    assert rig.chain.state.target is None, (
        "a target reached the body's state while the robot was asleep: "
        f"{rig.chain.state.target}")
    #: AND THE HEAD IS AT THE CENTRED SLEEP POSE -- it never left it in this
    #: rig, so this is the ARRIVED arm of the drift and not the drift.
    driver = rig.chain.relay.policy
    assert (driver.yaw, driver.pitch) == (0.0, SLEEP_PITCH_DEG), (
        driver.yaw, driver.pitch)
    assert driver.counts.asleep > 0, "no tick was recorded as held asleep"
    #: **AND THIS IS WHY IT NEVER LEFT CENTRE, pinned because the first cut of
    #: task 176 got it wrong HERE and nowhere else.** This rig is a driver BORN
    #: RESTING -- a brain restart while the robot sleeps -- so a face was SEEN
    #: off centre (`last_face_yaw`, recorded by `on_frame` before the policy
    #: check) and never SENT (`last_sent_face_at` is None, because every frame
    #: was dropped). The drift's starting point must read the second, not the
    #: first: adopting a seen-but-never-sent bearing pushed a synthetic target
    #: 22 deg off centre to the body here, which is a snap AWAY from the sleep
    #: pose followed by a slow return.
    assert driver.last_sent_face_at is None, (
        "the body was sent a face in a sequence where every frame was dropped")
    assert driver.last_face_yaw is not None and abs(driver.last_face_yaw) > 1.0, (
        driver.last_face_yaw,
        "the fixture's face is at centre, so a drift that started from the "
        "wrong bearing would look identical to one that started from the right "
        "one -- this assertion is what makes the one above mean anything")

    #: THE CONTROL, the same sequence on a second rig: awake, the promotion
    #: NAMES him. Without this arm the assertion above reads as "the promotion
    #: is broken" rather than "sleep changes the target", which is the
    #: difference between a finding and a bug report.
    awake_rig = Rig(store, tmp_path / "awake", rest=awake_scalar)
    assert awake_rig.moment.asleep() is False
    assert awake_rig.moment.rest_factor() == 1.0
    _he_is_in_front_of_a(awake_rig)
    assert awake_rig.moment.describe().get("openness") == "engaged"
    assert awake_rig.policy == Follow(RYAN_KEY), awake_rig.policy
    #: AND HIS FRAMES PASS -- the arm that makes the drop above a reading about
    #: SLEEP rather than a reading about this rig.
    awake_faces = awake_rig.one_frame([named_face()])
    assert [f["label"] for f in awake_faces] == [RYAN_LABEL], (
        f"awake, his frames must reach the body: {awake_rig.counts}")
    assert awake_rig.chain.state.target is not None
    assert awake_rig.chain.state.target.label == RYAN_LABEL
