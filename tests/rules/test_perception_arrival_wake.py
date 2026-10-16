"""Task 35 Part A: `arrival:<name>` and the ordering that suppressed it.

WHAT THIS FILE EXISTS TO PIN. `docs/results/34-reverse-channel-and-the-speaker.md`,
"The arrival wake -- IT CAN NEVER FIRE": on 2026-09-13 at 07:36:59.109Z Ryan
walked back in after twenty-four minutes out of view -- four times
`IDENTITY_LINGER_S` -- `person.identity_resolved` and `person.enter` fired for
`id:Ryan` in the same millisecond, and **no wake followed**. The cause is an
ordering inside one `PeopleModel.tick`: the sighting loop stamps
`identity_last_seen[label] = now`, and `_maybe_arrival_wake`, called from the
enter pass a few lines later in the SAME tick, read the stamp it had just
written -- `now - last == 0.0` against `REGREET_AFTER_SECONDS` 300. **No
absence of any length could satisfy it.**

THE TESTS ARE WRITTEN TO FAIL AGAINST THE UNFIXED CODE, which is the only
interesting property they have. An ordering bug passes any test that does not
distinguish "stamped this tick" from "stamped before this tick", and that is
precisely how this one survived four slices: `_maybe_arrival_wake`'s own
docstring said it could never fire because the gallery was empty, so nothing
ever drove a named person through `tick()` at all.

MODEL-FREE, like `test_perception_tracker.py`'s: the real `TrackManager` and
the real `PeopleModel`, faces built by hand with the real types, 8-d unit
vectors, no GPU, no camera, no store. The identity comes through the REAL
state machine (rules 2's strict entry: 2.0 s of 70 %-agreeing votes at mean
cosine >= 0.40) rather than by setting `track.status` -- the defect is about
the tick on which a track BECOMES known, so that transition has to be real.

The seeded-gallery replay of `34-c3-enter-dwell-leave` -- the other half of
Part A.2, which needs the archive and the GPU -- is
`bench/35/gx10-1/arrival_replay.py`.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face
from perception.gallery import Match
from perception.people import (
    IDENTITY_LINGER_S,
    PERSON_ENTER_REFRACTORY_S,
    REGREET_AFTER_SECONDS,
    PeopleModel,
)
from perception.track import STATUS_KNOWN, TrackManager

TICK = 0.125  # 8 Hz, the pull rate the unit runs at


# ------------------------------------------------------------------ helpers


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


RYAN = unit(1, 0, 0, 0, 0, 0, 0, 0)
SAM = unit(0, 1, 0, 0, 0, 0, 0, 0)


#: TASK 112 C.13: THE REAL `Match`, NOT A STAND-IN OF THE SAME NAME.
#:
#: Seven test files carried their own hand-written `_Match` with the five fields
#: the tracker happened to read. `Match` gained `gap` and two of the seven raised
#: `AttributeError` while five sat latent, breaking only once their path reached
#: the new attribute. That is the hand-written-fixture fault multiplied by seven
#: -- and the tempting repair, `getattr(det.match, "gap", None)` in the tracker,
#: would have let every future divergence pass in silence. Built from the real
#: class, a field added to `Match` is a field this fixture has.
def _match(label: str, score: float, *, gap: float | None = None) -> Match:
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=gap)


def face(x: float = 100.0, *, emb, label: str, cos: float = 0.62) -> Face:
    """One detected, identifiable, gallery-matched face.

    `cos` is over rules 2's strict-entry bar (mean cosine >= 0.40) so the track
    reaches `known` on its own after `KNOWN_MIN_AGE_S`; nothing here sets
    `status` or `label` on the track by hand.
    """
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb, match=_match(label, cos))


class Room:
    """A tracker and a room model driven together on one injected clock."""

    def __init__(self, t0: float = 1000.0) -> None:
        self.mgr = TrackManager()
        self.model = PeopleModel()
        self.t = t0
        self.events: list[tuple[float, str, str]] = []

    def step(self, faces: list[Face], *, dt: float = TICK) -> None:
        self.t += dt
        result = self.mgr.assign(list(faces), self.t)
        self.mgr.update(self.t, result)
        for e in self.model.tick(self.mgr.live(), self.t):
            self.events.append((self.t, e.type, e.key))

    def run(self, seconds: float, faces_for, *, dt: float = TICK) -> None:
        end = self.t + seconds
        while self.t < end:
            self.step(faces_for(), dt=dt)

    def take_wakes(self) -> list[dict]:
        out, self.model.wakes = list(self.model.wakes), []
        return out

    def kinds(self) -> list[str]:
        return [w["kind"] for w in self.model.wakes]


def present(*faces: Face):
    return lambda: list(faces)


def empty():
    return []


# =====================================================================
# TASK 210 (2026-10-16): THE WAKE FIRES ON THE DETECTION, NAMED OR NOT
# =====================================================================
#
# Every assertion below that reads `== ["arrival:Ryan"]` was written when the
# call sat behind `if entity.identity:`, so the ONLY wake a visit could mint
# was the named one. 210 removed that guard from both `_maybe_enter` branches,
# because gx10-1's census (results 210 section 1) measured what it cost:
# `person.enter` carried a non-NULL identity on 0 of 98 rows in a day, so the
# wake fired zero times and a stranger -- or Ryan on the `anon:` rung -- never
# woke the robot at all.
#
# SO A VISIT NOW MINTS TWO WAKES AND THIS FILE'S OWN COMMENT ALREADY SAID IT
# WOULD: "a person is admitted on DETECTIONS about 0.9 s into a visit and named
# by section 2's vote at 2.0 s, so the room says 'somebody came in' under the
# anonymous key and then 'it is Ryan'". Before 210 the first of those minted
# nothing. Now it mints `arrival:tr:<id>` -- which ENDS SLEEP and says nothing,
# because `presence.arrival_key` makes it a deliberate non-speaking kind -- and
# the second still mints `arrival:Ryan`, which speaks.
#
# THE INVARIANT THAT MATTERED IS UNCHANGED AND IS ASSERTED AS ITSELF BELOW:
# **exactly one SPEAKING wake per arrival.** `speaking()` is the filter, and a
# second `arrival:<name>` would still be the double-greeting these tests were
# written to prevent.


def speaking(wakes):
    """The wakes that can become a sentence: a named `arrival:`, or a dwell.

    `presence.vocabulary` is the decider and this mirrors its answer rather
    than re-deriving it, because a test that invented its own spelling of
    "speaks" is how a reader and a writer come to disagree (the whole of
    `brain/row_keys.py`'s reason for existing).
    """
    from brain.mind_loop.presence import arrival_key, arrival_subject

    return [w for w in wakes
            if arrival_subject(w["kind"]) is not None and arrival_key(w["kind"]) is None]


def wake_only(wakes):
    """The wakes that end sleep and say nothing: an UNNAMED arrival."""
    from brain.mind_loop.presence import arrival_key

    return [w for w in wakes if arrival_key(w["kind"]) is not None]


# =====================================================================
# 1. the defect: a return after the linger wakes the robot, exactly once
# =====================================================================


def test_a_known_identity_returning_after_the_linger_wakes_exactly_once():
    """rules 7, "`arrival:<name>`": a known name's absent->present transition
    wakes the robot only if last seen `>= 300 s` ago.

    THE LIVE ROW THIS REPRODUCES: results 34, 07:36:59.109Z. The first visit is
    the enrolment case (nobody has been seen, `last is None`); the return, past
    `IDENTITY_LINGER_S` 600 and past `PERSON_ENTER_REFRACTORY_S` 600, is the
    one that minted nothing on the box.
    """
    room = Room()
    ryan = face(emb=RYAN, label="Ryan")

    # --- the first visit: ten seconds in frame ------------------------
    room.run(10.0, present(ryan))
    first = room.take_wakes()
    # TASK 210: the anonymous admission wakes first and says nothing; the name
    # arrives a second later and speaks. ONE SPEAKER, which is the invariant.
    assert [w["kind"] for w in speaking(first)] == ["arrival:Ryan"]
    assert [w["named"] for w in speaking(first)] == [True]
    assert len(wake_only(first)) == 1 and wake_only(first)[0]["named"] is False
    named = speaking(first)[0]
    assert named["away_s"] is None                    # never seen before
    assert named["key"] == "id:Ryan"
    # TASK 35 PART C AMENDED THIS LINE, AND THE AMENDMENT IS THE DEPLOYED
    # TRUTH RATHER THAN A WEAKENING. A person is admitted on DETECTIONS about
    # 0.9 s into a visit and named by section 2's vote at 2.0 s, so the room
    # says "somebody came in" under the anonymous key and then "it is Ryan".
    # That is already what the box does with a ledger attached: of the 372
    # `person.enter` rows from the store's first (2026-09-12T01:34:40.868Z)
    # through 2026-09-13T10:37:17.983Z on gx10-1, 329 are keyed `anon:<pid>`,
    # 34 `tr:<id>` and 9 `id:<name>`.
    # (The window read "today" until 2026-09-28; it is all-time as of the read,
    # ~33 h over two days, and "today" gives four different answers, none 372.
    # 4 of the 9 `id:` are restart rehydrations -- see `people.py`'s note -- so
    # 9 is the figure for wake REACHABILITY and 5 for recognition on sight.)
    # What must be true is that the pair arrives
    # and that the wake is keyed on the name -- both asserted.
    enters = [(t, k) for _, t, k in room.events if t == "person.enter"]
    assert len(enters) == 1 and not enters[0][1].startswith("id:")
    assert any(t == "person.identity_resolved" and k == "id:Ryan"
               for _, t, k in room.events)

    # --- he leaves. The entity dies at TTL + hold; the clock runs on --
    left_at = room.t
    room.run(60.0, empty)                             # past 30 + 12 s
    assert "id:Ryan" not in room.model.entities
    assert [t for _, t, _ in room.events].count("person.leave") == 1
    room.run(700.0, empty, dt=5.0)                    # well past 600 s
    assert room.take_wakes() == []                    # an empty room wakes nobody
    away = room.t - left_at
    assert away > max(IDENTITY_LINGER_S, PERSON_ENTER_REFRACTORY_S,
                      REGREET_AFTER_SECONDS)

    # --- he comes back ------------------------------------------------
    room.run(10.0, present(ryan))
    back = room.take_wakes()
    assert [w["kind"] for w in speaking(back)] == ["arrival:Ryan"], (
        "the return after the linger minted no wake: this is the ordering "
        "defect of results 34 -- the sighting that makes him known is the "
        "sighting the 300 s clause is asking about")
    assert speaking(back)[0]["away_s"] >= REGREET_AFTER_SECONDS
    assert speaking(back)[0]["away_s"] == pytest.approx(away, abs=15.0)

    # --- and staying is not arriving ----------------------------------
    room.run(30.0, present(ryan))
    assert room.take_wakes() == []


def test_the_stamp_is_still_current_when_the_publisher_reads_it():
    """THE ORDERING THIS FILE CHOSE, pinned. The fix hands the arrival check
    the pre-tick value and leaves `identity_last_seen` stamped in the sighting
    loop, because `identity_states` (rules 6's tri-state) and
    `room.py:791`'s lingering rows read that map in the tick's PUBLISH stage --
    one stage after `update`, same tick. On the very tick the wake is minted,
    the map must already say "seen now" or the tri-state would publish a name
    as `uncertain` on the tick the robot greets him.
    """
    room = Room()
    ryan = face(emb=RYAN, label="Ryan")
    room.run(10.0, present(ryan))
    assert [w["kind"] for w in speaking(room.model.wakes)] == ["arrival:Ryan"]
    assert room.model.identity_last_seen["Ryan"] == room.t
    states = room.model.identity_states(room.t, unresolved_in_frame=True)
    assert states == {"Ryan": "present"}
    assert room.model.snapshot(room.t)["identity_states"] == {"Ryan": "present"}


# =====================================================================
# 2. the clause still bites: a return inside 300 s wakes nobody
# =====================================================================


def test_a_return_inside_three_hundred_seconds_mints_no_wake():
    """The other side of the same rule, driven through the model.

    Which clause refuses it is worth saying: a same-key re-enter within
    `PERSON_ENTER_REFRACTORY_S` 600 s is a `person.reappear` (rules 5), and the
    reappear branch never reaches the arrival check at all. On this stack the
    two clauses cannot disagree -- an entity only leaves 42 s after its last
    sighting, so every return that is inside the 300 s re-greet horizon is also
    inside the 600 s refractory -- and the test asserts the outcome the brief
    names: **no wake**.
    """
    room = Room()
    ryan = face(emb=RYAN, label="Ryan")
    room.run(10.0, present(ryan))
    assert room.take_wakes()                          # the first arrival
    room.run(60.0, empty)                             # he leaves
    assert "id:Ryan" not in room.model.entities
    room.run(120.0, empty, dt=1.0)                    # 180 s away, inside 300
    room.run(20.0, present(ryan))                     # and back
    back = room.take_wakes()
    # THE NAMED WAKE IS STILL REFUSED, which is this test's subject and the
    # clause 210 did not touch: `arrival:Ryan` is asked against
    # `identity_last_seen["Ryan"]`, 180 s < 300, no wake, no greeting.
    assert speaking(back) == []

    # TASK 210, AND IT IS A REAL BEHAVIOUR CHANGE RATHER THAN A WEAKENING:
    # the robot DOES open its eyes, once, for the anonymous arrival.
    #
    # The test's own comment below already names the mechanism -- "the two
    # `person.enter` rows are the two anonymous arrivals" -- and before 210
    # neither of them minted anything, because the guard asked for a name they
    # did not have yet. The second one now mints a wake-only row.
    #
    # WHY THAT IS THE RIGHT ANSWER AND NOT A HOLE IN THE RE-GREET RULE. The
    # re-greet rule is about GREETING somebody by name, and nobody is greeted
    # here: `presence.arrival_key` makes this kind non-speaking, so the robot
    # looks up and says nothing. A person has walked back into the room and
    # the robot cannot yet know it is the same person -- it has a fresh track
    # under a fresh key, which is precisely what "a new person is detected"
    # means to a camera. Refusing the wake would mean the robot stays asleep
    # while somebody stands in front of it, which is the fault 210 exists for.
    #
    # AND THE COST IS FLOORED, not free: `_maybe_enter` fires once per ENTITY,
    # and an entity exists only after `persons.MINT_FRAMES` consistent
    # observations inside `persons.MINT_WINDOW_S`, so a flickering track does
    # not mint a wake per flicker. The exposure is one wake per newly minted
    # anonymous person, which is the honest reading of the ruling.
    assert len(wake_only(back)) == 1
    assert wake_only(back)[0]["named"] is False
    assert wake_only(back)[0]["identity"] is None
    kinds = [t for _, t, _ in room.events]
    # `person.reappear` is the load-bearing one and it is keyed on the NAME:
    # rules 5's "a same-key re-enter within 600 s". Task 35 Part C moved the
    # check to where the key changes (`PeopleModel._rekeyed`), because the row
    # is now born anonymous and is re-keyed `id:Ryan` a second later -- before
    # that, a person who stepped out and back in entered twice as a stranger
    # and never reappeared at all. The two `person.enter` rows are the two
    # anonymous arrivals; the name's own story is reappear, not enter.
    assert kinds.count("person.reappear") == 1
    assert [k for _, t, k in room.events if t == "person.reappear"] == ["id:Ryan"]
    assert kinds.count("person.enter") == 2
    assert not any(k.startswith("id:") for _, t, k in room.events
                   if t == "person.enter")


def test_the_three_hundred_second_clause_reads_the_pre_tick_sighting():
    """The clause itself, on the value it is supposed to read.

    `_maybe_arrival_wake` is called directly here with the map holding a
    sighting 100 s old -- the state the sighting loop leaves behind for a name
    it did NOT see this tick -- and must refuse. This is the half of the rule
    the fix must not break: the defect was reading the WRONG last-seen, not
    reading one at all.
    """
    model = PeopleModel()
    from perception.people import PersonEntity

    now = 5000.0
    ryan = PersonEntity(key="id:Ryan", track_id="t1", first_seen=now,
                        last_seen=now, identity="Ryan", status=STATUS_KNOWN)
    model.identity_last_seen["Ryan"] = now - 100.0
    model._maybe_arrival_wake(ryan, now)
    assert model.wakes == []                          # 100 s < 300 s

    model.identity_last_seen["Ryan"] = now - (REGREET_AFTER_SECONDS + 1.0)
    model._maybe_arrival_wake(ryan, now)
    assert [w["kind"] for w in model.wakes] == ["arrival:Ryan"]
    assert model.wakes[0]["away_s"] == pytest.approx(REGREET_AFTER_SECONDS + 1.0)

    # and the pre-tick value wins over a stamp written this tick -- the
    # defect, inverted: the map says "now", the tick says "601 s ago".
    model.wakes.clear()
    model.identity_last_seen["Ryan"] = now
    model._maybe_arrival_wake(ryan, now, {"Ryan": now - 601.0})
    assert [w["kind"] for w in model.wakes] == ["arrival:Ryan"]


# =====================================================================
# 3. two people, one wake each, for the one who arrived
# =====================================================================


def test_a_second_known_person_arriving_wakes_for_the_second_only():
    """A name already in the room is not an arrival. Ryan holds the room for
    twenty seconds -- `identity_last_seen["Ryan"]` re-stamped on every one of
    those 160 ticks -- and Sam walks in; the tick that mints `arrival:Sam`
    must mint nothing for Ryan.
    """
    room = Room()
    ryan = face(x=100.0, emb=RYAN, label="Ryan")
    sam = face(x=900.0, emb=SAM, label="Sam")

    room.run(20.0, present(ryan))
    assert [w["kind"] for w in speaking(room.model.wakes)] == ["arrival:Ryan"]
    room.take_wakes()

    room.run(20.0, present(ryan, sam))
    second = room.take_wakes()
    # TASK 210: Sam is admitted anonymously and named a second later, so his
    # visit mints a wake-only row and then the speaking one. RYAN MINTS
    # NEITHER, which is this test's subject: a name already in the room is not
    # an arrival, and the unnamed wake is Sam's alone -- its key is his fresh
    # track, never Ryan's `id:Ryan`.
    assert [w["kind"] for w in speaking(second)] == ["arrival:Sam"]
    assert speaking(second)[0]["key"] == "id:Sam"
    assert len(wake_only(second)) == 1
    assert wake_only(second)[0]["key"] != "id:Ryan"
    assert set(room.model.names(room.t)) == {"Ryan", "Sam"}
    assert room.model.snapshot(room.t)["n_present"] == 2

    # both are still there; neither arrives again
    room.run(20.0, present(ryan, sam))
    assert room.take_wakes() == []
    # Two people, two entries, each named a second later -- and the names
    # arrive in the order the people did. The enter keys are anonymous (see
    # the first test in this file); `person.identity_resolved` is where the
    # names land.
    keys = [k for _, t, k in room.events if t == "person.enter"]
    assert len(keys) == 2 and not any(k.startswith("id:") for k in keys)
    assert [k for _, t, k in room.events
            if t == "person.identity_resolved"] == ["id:Ryan", "id:Sam"]


def test_the_known_transition_is_the_real_state_machine_not_a_hand_set_flag():
    """Guard on the guard: if `face()` stopped clearing rules 2's strict entry
    these tests would pass on entities that never became known, and the defect
    would be invisible again. The track must reach `known` with a label.
    """
    room = Room()
    room.run(10.0, present(face(emb=RYAN, label="Ryan")))
    live = room.mgr.live()
    assert [t.status for t in live] == [STATUS_KNOWN]
    assert [t.label for t in live] == ["Ryan"]
    assert list(room.model.entities) == ["id:Ryan"]


# =====================================================================
# 4. TASK 210 RULING 1's own arms: the stranger, the reappear branch,
#    the same-tick guard, and the reverse-apply
# =====================================================================


def stranger(x: float = 100.0) -> Face:
    """A detected face the gallery does not know. No match, so no label ever.

    The whole population ruling 1 is about: gx10-1's census found
    `person.enter` carrying a non-NULL identity on 0 of 98 rows in a day, and
    this is what those rows are made of.
    """
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=unit(0, 0, 1, 0, 0, 0, 0, 0), match=None)


def test_a_stranger_arriving_mints_a_wake_and_it_does_not_speak():
    """**THE DEFECT OF 210 IN ONE TEST, perception side.** Nobody the robot can
    name has arrived, and before 2026-10-16 that minted nothing at all."""
    from brain.mind_loop.presence import arrival_key, vocabulary

    room = Room()
    room.run(10.0, present(stranger()))
    wakes = room.take_wakes()

    assert len(wakes) == 1, [w["kind"] for w in wakes]
    assert wakes[0]["named"] is False
    assert wakes[0]["identity"] is None
    # The kind names the ROSTER KEY, and the brain reads it as a deliberate
    # non-speaking kind rather than as an unknown one.
    assert arrival_key(wakes[0]["kind"]) == wakes[0]["key"]
    assert vocabulary(wakes[0]["kind"], wakes[0]) is None, "it must not speak"


def test_the_reappear_branch_wakes_too_which_is_the_branch_that_never_asked():
    """THE HALF THE CENSUS FOUND BY ITS ROWS RATHER THAN BY READING THE CODE:
    `person.reappear` carried an identity on 16 of 16 rows and sat in the
    branch that never called the wake. Both branches ask now.

    Driven through the model rather than by calling `_maybe_enter`: the
    reappear branch is reached only by a same-key re-enter inside
    `PERSON_ENTER_REFRACTORY_S`, which is a sequence and not a flag.
    """
    room = Room()
    ryan = face(emb=RYAN, label="Ryan")
    room.run(20.0, present(ryan))
    room.take_wakes()

    # THE WINDOW THIS ARM HAS TO SIT IN, and finding it is half the test.
    # A reappear is a same-key re-enter inside `PERSON_ENTER_REFRACTORY_S`
    # (600 s), and a wake needs the subject unseen for `REGREET_AFTER_SECONDS`
    # (300 s). Both hold only between 300 and 600 s, so an absence of 60 s --
    # the obvious fixture -- reaches the branch and is CORRECTLY refused by the
    # clause, which is a pass that would have proved nothing. 400 s is inside
    # both bounds and the arm is therefore discriminating.
    left_at = room.t
    room.run(60.0, empty)
    assert "id:Ryan" not in room.model.entities
    room.run(340.0, empty, dt=5.0)
    away = room.t - left_at
    assert REGREET_AFTER_SECONDS < away < PERSON_ENTER_REFRACTORY_S, away
    room.run(20.0, present(ryan))

    kinds = [t for _, t, _ in room.events]
    assert kinds.count("person.reappear") >= 1, "the branch was not reached"
    back = room.take_wakes()
    assert back, (
        "the reappear branch minted no wake: it is the branch the row with the "
        "name was in, and before 210 it never asked")


def test_the_same_tick_sighting_is_still_refused_for_an_unnamed_person():
    """`prior_seen` IS TASK 35 PART A's FIX AND 210 DID NOT WEAKEN IT -- it
    extended it to a subject that has no name.

    The fault it guards: the sighting that makes a person present is the same
    sighting the clause asks about, so `now - last == 0.0` and no absence of
    any length could satisfy it. For an unnamed person the pre-210 code asked
    a NAME-keyed map for `""`, found nothing, and the clause would have passed
    VACUOUSLY -- a guard that stops guarding without saying so. The unnamed
    subject now has its own pre-tick value.
    """
    room = Room()
    room.run(10.0, present(stranger()))
    first = room.take_wakes()
    assert len(first) == 1

    # Standing still is not arriving, for a stranger as for a name.
    room.run(30.0, present(stranger()))
    assert room.take_wakes() == []
    # And the map really is being read: the key is stamped and current.
    key = first[0]["key"]
    assert room.model.key_last_seen[key] == pytest.approx(room.t, abs=TICK * 2)


def test_THE_PRE_210_SOURCE_MINTS_NO_WAKE_FOR_THE_SAME_STRANGER(monkeypatch):
    """**THE REVERSE-APPLY: the defect reproduced, not only a mutant killed.**

    The pre-210 source is `_maybe_arrival_wake` behind `if entity.identity:`,
    which is the one condition 210 removed from `_maybe_enter`. Restored here
    on the live class, driven on the SAME fixture as the first arm.

    THE DENOMINATOR, so "no wake" is not a sequence that never ran: the
    wrapper counts every call the enter pass made, and the identity it saw.
    """
    reached: list[object] = []
    real = PeopleModel._maybe_arrival_wake

    def pre_210(self, entity, now, prior_seen=None):
        reached.append(entity.identity)
        if entity.identity:                      # the guard 210 removed
            real(self, entity, now, prior_seen)

    monkeypatch.setattr(PeopleModel, "_maybe_arrival_wake", pre_210)

    room = Room()
    room.run(10.0, present(stranger()))

    assert room.take_wakes() == [], "the pre-210 source minted a wake"
    # The denominator: the enter pass DID reach the wake, once, and the guard
    # refused it because the entity had no name -- which is the whole fault.
    assert len(reached) == 1, reached
    assert reached == [None], reached

    monkeypatch.undo()
    assert PeopleModel._maybe_arrival_wake is real, "the harness left the class patched"


def test_THE_SAME_STRANGER_ON_THE_REAL_SOURCE_MINTS_ONE():
    """The reverse-apply's other half, as its own arm so the pair reads as a
    comparison and does not share a `Room` with its own before."""
    room = Room()
    room.run(10.0, present(stranger()))
    wakes = room.take_wakes()
    assert len(wakes) == 1 and wakes[0]["named"] is False
