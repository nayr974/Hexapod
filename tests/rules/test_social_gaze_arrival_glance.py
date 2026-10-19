"""A new person gets a look. TASK 210 ruling 3, `personality.md` section 3.1.

Ryan reported the robot slow to look at him. Results 210 §1 measured HIS look
and found it fine (the policy named him at a median 1,463 ms over 24
arrivals), so 210 is about the two cases that were not measured: the robot
ASLEEP (ruling 1, landed) and a STRANGER (this).

**WHAT A STRANGER GOT BEFORE THIS.** Under `Explore` a face frame passes only
inside a check-in window, and the next check-in is `CHECKIN_S` = 30 to 90 s
out. So a person could walk in, be detected, be minted, and watch a robot that
had plainly seen them not turn its head for up to a minute and a half. Under
`Away` they got nothing at all.

**THE GATE IS THE MINT, NOT A TIMER**, and that is ruling 1's lesson reused:
perception mints `anon:<pid>` once a track has earned it, and gx10-1's replay
arm caught the arrival WAKE firing on a bare `track:` handle 19 s before the
person behind it minted. So "a ghost that never reaches the age gate is
glanced zero times" is true BY CONSTRUCTION here rather than by a 2 s timer
somebody has to keep correct -- which is why the ghost arm below drives a
`track:` key and not a clock.

Each arm is one case ruling 3 names, plus the two it implies: asleep, and the
counters that keep a zero readable.
"""

from __future__ import annotations

import random

from brain.body.gaze_policy import (
    CHECKIN_S,
    GLANCE_HISTORY_S,
    GLANCE_KEY_SPACES,
    Away,
    Explore,
    Follow,
    GazePolicyDriver,
)

SEED = 1210


def face(*, label=None, track=None, yaw=12.0):
    """A perception face frame. `frame_who` turns these into a roster key."""
    frame = {"target": {"yaw_deg": yaw, "pitch_deg": 1.0}}
    if label is not None:
        frame["label"] = label
    if track is not None:
        frame["track_id"] = track
    return frame


def built_face(*, who, label=None, track=None, yaw=12.0):
    """A REAL 4.10.1 frame from perception's own builder, carrying `who`.

    TASK 224. `face` above is a hand dict, which is fine for the arms that
    only need a target and a label, and NOT fine for the key-space arm: with
    no `who` the only way to reach the `anon:` rung was to put the literal
    `"anon:450ed9"` in `label`, where `frame_who` prefixed it into
    `id:anon:450ed9` -- a string that starts with `id:` and so cleared the
    allowlist through the WRONG member. The arm passed with
    `GLANCE_KEY_SPACES == ("id:",)` and could never have failed for the
    reason it exists.
    """
    import perception.gaze as pgaze_mod

    return pgaze_mod.build_target(
        yaw_deg=yaw, pitch_deg=1.0, frame_ts="a", ts="b", ttl_ms=400,
        track_id=track, label=label, who=who)


def driver(policy, *, resting=False, depth=0.0):
    return GazePolicyDriver(policy, rng=random.Random(SEED), at=0.0,
                            rest=lambda: (depth, resting))


# ---------------------------------------------------- the ruling's own cases


def test_A_NEW_PERSON_UNDER_EXPLORE_IS_GLANCED_AT_ON_THE_FIRST_FRAME():
    """"within about one second" -- the first frame, at perception's rate.

    The check-in is drawn 30 to 90 s out and is NOT armed here, so under the
    pre-210 driver this frame is dropped and the stranger waits. The arm
    asserts the frame is RETURNED, which is what reaches the body.
    """
    d = driver(Explore())
    assert d._checkin_until is None, "the fixture must not lean on a check-in"
    frame = face(label="stranger")
    assert d.on_frame(frame, 1.0) is frame
    assert d.glances == 1
    #: AND THE LATENCY IS THE FRAME'S OWN. Perception delivers at ~20 Hz, so
    #: "within a second" is a property of there being no WAIT, not of a timer
    #: this driver runs; the arm pins the absence of the wait by driving one
    #: frame at t=1.0 with no tick in between.
    assert d.counts.passed == 1 and d.counts.dropped == 0


def test_A_NEW_PERSON_UNDER_AWAY_IS_GLANCED_AT_AND_AWAY_IS_NOT_TAKEN_OVER():
    """`Away` never passes a face -- except this one frame.

    The policy is unchanged afterwards and the NEXT frame from the same person
    is refused again: a glance, not a takeover. The second half is the arm
    that would catch a one-line fix that simply stopped `Away` refusing.
    """
    d = driver(Away(who="id:Ryan"))
    frame = face(label="stranger")
    assert d.on_frame(frame, 1.0) is frame
    assert d.glances == 1
    assert isinstance(d.policy, Away), "the glance changed the policy"
    assert d.on_frame(face(label="stranger"), 1.2) is None
    assert d.glances == 1


def test_AWAY_NEVER_GLANCES_AT_THE_PERSON_IT_IS_AVOIDING():
    """The case the `Away` arm above would have shipped broken.

    `Away(who=X)` is "explore, avoiding X's bearing; never pass X's frames".
    X is also the who most likely to have NO focus history on a fresh
    process -- the robot has been avoiding them, so it has never sent the head
    to them -- which is precisely the condition the glance fires on. The first
    cut glanced at X on their next frame, which is the policy doing the one
    thing it exists to refuse.
    """
    d = driver(Away(who="id:Ryan"))
    assert d.on_frame(face(label="Ryan"), 1.0) is None
    assert d.glances == 0
    #: And a DIFFERENT person still is glanced, so the fix is not "Away never
    #: glances", which would be the other way to make this arm pass.
    other = face(label="stranger")
    assert d.on_frame(other, 1.1) is other
    assert d.glances == 1


def test_NO_GLANCE_UNDER_FOLLOW_OF_SOMEBODY_ELSE():
    """His caveat, and the one case where a glance would be rude.

    The robot is in conversation with Ryan; somebody walks past. `Follow` is
    the policy that means "stay on this person", so the stranger gets nothing
    until the conversation's own layer decides otherwise.
    """
    d = driver(Follow(who="id:Ryan"))
    assert d.on_frame(face(label="stranger"), 1.0) is None
    assert d.glances == 0
    assert d.glances_refused == 0, "a Follow refusal is not a refused glance"
    #: AND THE PERSON BEING FOLLOWED STILL PASSES, so the arm cannot pass by
    #: the policy having stopped working altogether.
    his = face(label="Ryan")
    assert d.on_frame(his, 1.1) is his


def test_A_TRACK_FLICKERING_THREE_TIMES_IN_TEN_SECONDS_DRAWS_ONE_GLANCE():
    """"one per arrival". The first glance writes the history the rest read."""
    d = driver(Explore())
    for at in (1.0, 4.0, 10.0):
        d.on_frame(face(label="stranger"), at)
    assert d.glances == 1
    assert d.counts.passed == 1, "the second and third frames reached the head"


def test_A_GHOST_THAT_NEVER_MINTS_IS_GLANCED_ZERO_TIMES():
    """BY CONSTRUCTION, not by a timer: a `track:` key is not a person.

    Perception keys a candidate `track:<id>` until it has earned a mint. A coat
    on a chair can hold a track for a long time, and gx10-1's replay arm caught
    the arrival WAKE firing on exactly such a handle 19 s before the person
    behind it minted -- two wakes for one arrival. The glance refuses the same
    way, so no age gate has to be kept correct here.
    """
    d = driver(Explore())
    for at in (1.0, 2.0, 5.0, 30.0):
        assert d.on_frame(face(track=7), at) is None
    assert d.glances == 0
    #: AND THE SAME PERSON, ONCE MINTED, IS GLANCED. Without this the arm
    #: passes on a driver that glances at nobody at all.
    minted = face(label=None, track=7)
    minted["label"] = None
    anon = {"target": {"yaw_deg": 3.0, "pitch_deg": 0.0}, "label": "anon:450ed9"}
    assert d.on_frame(anon, 31.0) is anon
    assert d.glances == 1


def test_BOTH_MINTED_SPACES_COUNT_AND_NOTHING_ELSE_DOES():
    """`id:` and `anon:` are the person spaces; the set is asserted, not read.

    An allowlist written as data is checked as data (the `ADDRESSED_
    SUPPRESSING` precedent): a sixth key space added to perception must not
    quietly start drawing glances.
    """
    assert GLANCE_KEY_SPACES == ("id:", "anon:")
    #: TASK 224: DRIVEN THROUGH `who`, SO THE `anon:` MEMBER IS LOAD-BEARING.
    #: Before 224 this loop passed `"anon:450ed9"` as the LABEL, which
    #: `frame_who` turned into `id:anon:450ed9`: both cases cleared the
    #: allowlist through `id:`, so the arm named for the two spaces was
    #: exercising one and would have stayed green with `("id:",)`. The frames
    #: now come from perception's real builder with a real roster key, and
    #: `tr:` is driven as the member that must NOT glance -- a bare track is
    #: ruling 1's coat on a chair, glanced zero times BY CONSTRUCTION.
    for who, glanced in (("id:Ryan", True),
                         ("anon:450ed9", True),
                         ("tr:450ed9", False)):
        d = driver(Explore())
        frame = built_face(who=who)
        assert (d.on_frame(frame, 1.0) is frame) is glanced, who
        assert d.glances == (1 if glanced else 0), who


def test_THE_ANON_MEMBER_IS_SEEN_TO_BE_LOAD_BEARING(monkeypatch):
    """The arm above is DRIVEN against the allowlist it is about.

    A check is seen to fail before it is trusted, and this is the failure:
    with `GLANCE_KEY_SPACES` narrowed to `("id:",)` the `anon:` frame must
    stop drawing a glance. Until task 224 that narrowing changed nothing,
    because the fixture reached `anon:` through a label the `id:` prefix
    already accepted -- the allowlist had a member no test could remove.

    Narrowing is done on the MODULE attribute, which is what
    `_arrival_glance` reads, not on this file's import of the name.
    """
    import brain.body.gaze_policy as gp

    anon = built_face(who="anon:450ed9")
    assert driver(Explore()).on_frame(anon, 1.0) is anon

    monkeypatch.setattr(gp, "GLANCE_KEY_SPACES", ("id:",))
    d = driver(Explore())
    assert d.on_frame(built_face(who="anon:450ed9"), 1.0) is None, (
        "removing `anon:` from the allowlist did not stop the glance, so "
        "the member is decorative and the arm above proves nothing")
    assert d.glances == 0
    #: and `id:` still works under the narrowed set, so the arm above failed
    #: for the member removed and not because the frame stopped being read.
    assert driver(Explore()).on_frame(
        built_face(who="id:Ryan"), 1.0) is not None


# ------------------------------------------------------- asleep, and the pair


def test_A_SLEEPING_ROBOT_DOES_NOT_GLANCE_AND_SAYS_SO():
    """RYAN-DECISIONS 68: asleep every policy stops and the head drifts centred.

    A glance is a push like any other, so it waits for the robot to be awake.
    The stranger is not ignored: ruling 1's rest wake ends the sleep on the
    arrival EVENT, and the glance follows once the eyes are on. The refusal is
    COUNTED, because a `glances: 0` on a sleeping robot and a `glances: 0` on
    a broken glance are the same number.
    """
    d = driver(Explore(), resting=True, depth=1.0)
    assert d.on_frame(face(label="stranger"), 1.0) is None
    assert d.glances == 0
    assert d.glances_refused == 1


def test_THE_HISTORY_EXPIRES_SO_A_RETURN_AFTER_TEN_MINUTES_IS_A_NEW_ARRIVAL():
    """`GLANCE_HISTORY_S` is the reappear refractory's 600 s, not a new number.

    Task 36's `person.reappear` window is 600 s and 210 ruling 1(c) kept it:
    a return inside ten minutes is the same visit to the roster. This makes it
    the same visit to the head. The constant is declared in `gaze_policy.py`
    rather than imported because `brain` must not import `perception`, so this
    arm is where the two are held together.
    """
    assert GLANCE_HISTORY_S == 600.0
    d = driver(Explore())
    assert d.on_frame(face(label="stranger"), 1.0) is not None
    assert d.on_frame(face(label="stranger"), 1.0 + GLANCE_HISTORY_S - 1) is None
    assert d.on_frame(face(label="stranger"), 1.0 + GLANCE_HISTORY_S + 1) is not None
    assert d.glances == 2


def test_THE_FOCUS_HISTORY_IS_WRITTEN_WHERE_THE_FACE_IS_SENT_NOT_WHERE_IT_IS_SEEN():
    """A who the head was never aimed at has no history with this robot.

    Under `Follow(other)` the stranger's frames are DROPPED, so they must not
    write a history that would then suppress the glance they never got. This
    is the arm that catches a history written in the wrong place: it would
    pass every other arm in this file.
    """
    d = driver(Follow(who="id:Ryan"))
    for at in (1.0, 2.0, 3.0):
        assert d.on_frame(face(label="stranger"), at) is None
    assert d._focus_history == {} or "id:stranger" not in d._focus_history

    d.set(Explore(), 4.0)
    frame = face(label="stranger")
    assert d.on_frame(frame, 4.1) is frame, "the dropped frames ate the glance"
    assert d.glances == 1


def test_THE_CHECKIN_PATH_IS_UNTOUCHED():
    """The glance is OR'd in beside the check-in, never instead of it.

    A person already glanced at still gets their check-ins, which is the
    behaviour `Explore` is for; a fix that replaced the clause would pass
    every arm above and quietly retire the room-watching policy.
    """
    assert CHECKIN_S == (30.0, 90.0)
    d = driver(Explore(checkin_s=(0.1, 0.2), checkin_dwell_s=60.0))
    frame = face(label="stranger")
    assert d.on_frame(frame, 1.0) is frame          # the glance
    assert d.on_frame(face(label="stranger"), 1.5) is None   # glanced already
    d.tick(2.0)
    assert d._checkin_until is not None, "the check-in never armed"
    again = face(label="stranger")
    assert d.on_frame(again, 2.1) is again, "the check-in stopped passing faces"
    assert d.glances == 1, "the check-in pass was counted as a glance"


def test_THE_SNAPSHOT_CARRIES_THE_PAIR_AND_THE_DENOMINATOR():
    """`glances` alone cannot tell an empty house from a broken glance."""
    d = driver(Explore())
    snap = d.snapshot(at=1.0)
    assert snap["glances"] == 0 and snap["glances_refused"] == 0
    assert snap["focus_known"] == 0
    d.on_frame(face(label="stranger"), 1.0)
    snap = d.snapshot(at=1.1)
    assert snap["glances"] == 1 and snap["focus_known"] == 1


def test_A_SYNTHETIC_TARGET_IS_NOT_A_GLANCE():
    """A glance is a look at somebody. The driver's own tick is not one."""
    d = driver(Explore())
    d.tick(1.0)
    assert d.glances == 0
    assert d.on_frame({"type": "gaze"}, 1.1) is None
    assert d.glances == 0
