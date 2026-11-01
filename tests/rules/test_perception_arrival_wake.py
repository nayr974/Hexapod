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
    ARRIVAL_ID_GRACE_S_DEFAULT,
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
    assert [w["kind"] for w in first] == ["arrival:Ryan"]
    assert first[0]["away_s"] is None                 # never seen before
    assert first[0]["key"] == "id:Ryan"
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
    assert [w["kind"] for w in back] == ["arrival:Ryan"], (
        "the return after the linger minted no wake: this is the ordering "
        "defect of results 34 -- the sighting that makes him known is the "
        "sighting the 300 s clause is asking about")
    assert back[0]["away_s"] >= REGREET_AFTER_SECONDS
    assert back[0]["away_s"] == pytest.approx(away, abs=15.0)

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
    assert room.kinds() == ["arrival:Ryan"]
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
    assert room.take_wakes() == []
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
    assert room.kinds() == ["arrival:Ryan"]
    room.take_wakes()

    room.run(20.0, present(ryan, sam))
    second = room.take_wakes()
    assert [w["kind"] for w in second] == ["arrival:Sam"]
    assert second[0]["key"] == "id:Sam"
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
# 4. TASK 210 RULING 1: the wake fires on the DETECTION, named or not --
#    and a BARE TRACK is not yet a detection of a PERSON
# =====================================================================
#
# gx10-1's census (results 210 section 1) found the wake unreachable from both
# `_maybe_enter` branches: the enter branch sat behind `if entity.identity:`
# and `person.enter` carried a non-NULL identity on 0 of 98 rows in a day (71
# redirected onto the `id:` rung from `anon:` by rewrite, so unnamed when they
# were emitted), while `person.reappear` carried one on 16 of 16 and sits in
# the branch that never asked. The row with the name was in the branch that did
# not ask, and the wake fired zero times.
#
# THE FIRST CUT OF THIS FIX KEYED THE UNNAMED WAKE ON `entity.key` AND WAS
# WRONG, and gx10-1's replay gate caught it: `arrival:tr:df0a8a` fired at
# 1.126 s into `34-c3-one-person` against a person whose pid (`7c32c7`) did not
# exist until the dwell wake nineteen seconds later. The claim it rested on --
# "floored by the mint rule, so one wake per newly minted anonymous person" --
# was false, because the mint floor guards the PID and `tr:` is the rung below
# it. A track lost and re-acquired takes a fresh `tr:` key, so that shape was
# one wake per TRACK.
#
# So an unnamed subject must be at least `anon:<pid>`: the robot does not wake
# for a face the room has not yet decided is a person, which is Ryan's own
# caveat ("even if we are being conservative with reacting to camera tracks
# because of the ghosts"). The promotion `tr: -> anon:` asks again, through
# `_rekeyed`, one rung later -- 468 such migrations in fifteen days on gx10-1.
#
# EVERY TEST IN SECTIONS 1 TO 3 ABOVE PASSES UNCHANGED under this fix, which is
# the evidence that it restores rather than redefines: the first cut had turned
# four of them red.


def stranger(x: float = 100.0) -> Face:
    """A detected face the gallery does not know: no match, so no label ever."""
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=unit(0, 0, 1, 0, 0, 0, 0, 0), match=None)


def test_a_bare_track_does_not_wake_the_robot():
    """**THE REPLAY GATE'S FINDING, AS AN ARM.** The shape that fired at 1.126 s
    on `tr:df0a8a` must not fire at all.

    This is the arm the first cut lacked, and the reason it lacked it is worth
    keeping: the fixture that would have caught it is the one this harness
    makes EASIEST -- a face with no gallery match -- and the first cut asserted
    that it wakes. The replays disagreed with the unit tests because the
    replays carry the ladder and the harness does not.
    """
    room = Room()
    room.run(10.0, present(stranger()))

    assert room.take_wakes() == [], (
        "a bare `tr:` track woke the robot: the room has not decided this is a "
        "person yet, and a re-acquired track takes a fresh key")
    keys = {k for _, t, k in room.events if t == "person.enter"}
    assert keys and all(k.startswith("tr:") for k in keys), (
        f"the fixture did not produce a bare-track entry; it made {keys}")


def test_the_promotion_to_a_minted_person_is_what_wakes():
    """THE OTHER HALF: `tr: -> anon:` is the instant a stranger becomes somebody
    to wake for, and `_rekeyed` is where that is asked.

    The pid is set on the live track to stand in for the ledger's mint, which
    is the one thing this model-free harness has no copy of (`PersonsStage`
    holds the tracker and the ledger; `PeopleModel` holds neither). Named as a
    stand-in rather than passed off as the real mint.
    """
    room = Room()
    room.run(10.0, present(stranger()))
    assert room.take_wakes() == []

    live = [t for t in room.mgr.live() if t.misses == 0]
    assert len(live) == 1, "one stranger, one track"
    live[0].pid = "7c32c7"                      # the ledger's answer, stood in
    live[0].pid_minted = True
    # TASK 358: the unnamed arrival is held for the identity grace, so the
    # run covers it.
    room.run(ARRIVAL_ID_GRACE_S_DEFAULT + 1.0, present(stranger()))

    wakes = room.take_wakes()
    assert len(wakes) == 1, [w["kind"] for w in wakes]
    assert wakes[0]["kind"] == "arrival:anon:7c32c7"
    assert wakes[0]["named"] is False
    assert wakes[0]["identity"] is None


def test_a_reappear_inside_the_refractory_wakes_nothing():
    """**THE REFRACTORY IS A SECOND GATE AND 210'S FIRST CUT BROKE IT.**

    `_maybe_enter`'s reappear branch deliberately does NOT call the wake. The
    first cut of 210 put the call below the if/else so both branches reached
    it, reading gx10-1's census -- `person.reappear` carries an identity on
    16 of 16 rows and never asked -- as an oversight. It is not: a reappear is
    a person the room knows came back, which is what the event MEANS, and
    `tests/rules/test_perception_identity_linger.py` has said so since task 36
    ("301 s away ... produces `person.reappear` and NO greeting ... this is a
    second gate in front of it").

    THE WINDOW IS WHY NOTHING CAUGHT IT SOONER, and it is worth stating: the
    fault fires only between `REGREET_AFTER_SECONDS` (300) and
    `PERSON_ENTER_REFRACTORY_S` (600). Inside 300 s the re-greet clause
    refuses anyway; past 600 s it is an enter and SHOULD wake. A fixture at
    60 s or at 700 s passes either way. My own reappear arm sat at 400 s --
    chosen deliberately because both bounds held -- and asserted that a wake
    appears there, which is the defect written down as an expectation.
    """
    room = Room()
    ryan = face(emb=RYAN, label="Ryan")
    room.run(20.0, present(ryan))
    room.take_wakes()

    left_at = room.t
    room.run(60.0, empty)
    assert "id:Ryan" not in room.model.entities
    room.run(260.0, empty, dt=5.0)
    away = room.t - left_at
    assert REGREET_AFTER_SECONDS < away < PERSON_ENTER_REFRACTORY_S, away
    room.run(20.0, present(ryan))

    kinds = [t for _, t, _ in room.events]
    assert kinds.count("person.reappear") >= 1, "the branch was not reached"
    assert room.take_wakes() == [], (
        "a reappear inside the refractory minted a wake: the room knows this "
        "person came back, and the refractory is a gate in front of the "
        "re-greet clause rather than an oversight in it")


def test_the_minted_strangers_wake_does_not_speak():
    """It ends sleep and says nothing. `unknown:<pid>:dwell` stays the only
    speaker for a person the robot cannot name, so results 35 W.4's pair --
    greeted by name, then asked who he is -- cannot recur through this path."""
    from brain.mind_loop.presence import arrival_key, vocabulary

    kind = "arrival:anon:7c32c7"
    assert arrival_key(kind) == "anon:7c32c7", "a deliberate non-speaking kind"
    assert vocabulary(kind, {"away_s": None}) is None, "and it must not speak"
    # The control, so the assertion above is not vacuous on every string.
    assert vocabulary("arrival:Ryan", {"away_s": 900.0}) is not None


def test_the_same_tick_sighting_is_still_refused_for_a_minted_stranger():
    """`prior_seen` is task 35 Part A's fix and 210 extended it to a subject
    with no name. Without `key_last_seen` the clause would ask a NAME-keyed map
    for `""`, find nothing, and pass VACUOUSLY on every unnamed arrival."""
    room = Room()
    room.run(10.0, present(stranger()))
    live = [t for t in room.mgr.live() if t.misses == 0]
    live[0].pid = "7c32c7"
    live[0].pid_minted = True
    room.run(ARRIVAL_ID_GRACE_S_DEFAULT + 1.0, present(stranger()))   # task 358's hold
    first = room.take_wakes()
    assert len(first) == 1

    # Standing still is not arriving, for a stranger as for a name.
    room.run(30.0, present(stranger()))
    assert room.take_wakes() == []
    assert room.model.key_last_seen["anon:7c32c7"] == pytest.approx(room.t, abs=TICK * 2)


def test_THE_PRE_210_SOURCE_MINTS_NO_WAKE_FOR_THE_MINTED_STRANGER(monkeypatch):
    """**THE REVERSE-APPLY: the defect reproduced, not only a mutant killed.**

    The pre-210 source is `_maybe_arrival_wake` behind `if entity.identity:`,
    the one condition 210 removed. Restored on the live class, driven on the
    same fixture as the arm above.

    THE DENOMINATOR, so "no wake" is not a sequence that never ran: the wrapper
    records every call the enter and rekey passes made, and the identity each
    one saw -- all None, which is exactly why the guard refused them.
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
    live = [t for t in room.mgr.live() if t.misses == 0]
    live[0].pid = "7c32c7"
    live[0].pid_minted = True
    room.run(2.0, present(stranger()))

    assert room.take_wakes() == [], "the pre-210 source minted a wake"
    assert reached, "the fixture never reached the wake at all"
    assert set(reached) == {None}, reached

    monkeypatch.undo()
    assert PeopleModel._maybe_arrival_wake is real, "the harness left the class patched"


def test_the_arrival_counters_reach_a_surface_and_are_a_PAIR():
    """**THE GAP gx10-1 FOUND AT 210's PUBLISH, PINNED SO IT CANNOT RETURN.**

    `arrival_wakes_latched` was written under this project's own rule — a
    fail-open path moves a counter a census can read — and then reached NO
    surface: four references in the whole tree, two of them its own init and
    increment, two of them prose in results 210. It is an attribute of a
    `PersonsStage` in the PERCEPTION process while `/health` is served by the
    BRAIN, so the step line results 210 specified could not be carried out
    from anywhere. The counter written to prevent an unreadable absence was
    itself unreadable.

    **AND THE PAIR IS THE INSTRUMENT.** `latched` alone cannot tell a house
    with no strangers in it from a latch that never fired; `minted` is the
    denominator that separates them. Asserted together here for that reason,
    not for symmetry.

    Driven through `describe()` rather than by reading the attributes,
    because the attributes were never the thing that was missing.

    **THAT SENTENCE WAS FALSE WHEN IT WAS WRITTEN (corrected 2026-10-17).**
    The first cut of this test asserted the two names were present in
    `inspect.getsource(PersonsStage.describe)` -- a claim about the FILE,
    not about the dict -- under a docstring saying it drove the call: the
    comment-asserts-a-property-the-line-does-not-implement fault, in the
    test written to close a gap of exactly that shape, hours after writing
    it up. A source grep cannot see the publish fail, and it did not see
    the collision these two keys caused in the stage's counters-block
    membership pin (test_perception_entity_key_rung.py), which is what went
    red in three gates of the 211 receipt instead.

    So: the call is DRIVEN for the values, and the source is read for the
    SITES, which is this project's own division (sites by AST, values by
    import). Either alone is the instrument that cannot fail.
    """
    room = Room()
    room.run(10.0, present(stranger()))
    live = [t for t in room.mgr.live() if t.misses == 0]
    live[0].pid = "7c32c7"
    live[0].pid_minted = True
    room.run(2.0, present(stranger()))

    # The model's own wakes are what the stage drains; this file drives the
    # model directly, so the stage's counters are exercised through a stage.
    import inspect

    from perception.people import PersonsStage

    # THE VALUES, BY DRIVING THE CALL. A bare stage publishes the pair at
    # zero; the ladder file drives the same block after a real arrival and
    # reads minted 1. Both halves are needed: a key present and a key
    # carrying its attribute are different claims, and only the call can
    # tell them apart.
    published = PersonsStage(None).describe()["counters"]
    assert published.get("arrival_wakes_minted") == 0, published
    assert published.get("arrival_wakes_latched") == 0, published
    assert "arrival_wakes_minted" in published and \
           "arrival_wakes_latched" in published, (
        "the pair does not reach the published counters block at all -- "
        "the gap of 2026-10-16, which is what this test exists for")

    # THE SITES, BY SOURCE. Both names are in the counters block
    # `describe()` builds, which is what reaches
    # `tick_summary.stage_counters['persons']` -- a value read off a bare
    # stage cannot say WHICH block of the dict it came from.
    src = inspect.getsource(PersonsStage.describe)
    assert '"arrival_wakes_minted": self.arrival_wakes_minted,' in src, (
        "the minted counter does not reach describe(); `latched` alone cannot "
        "tell an empty house from a latch that never fired")
    assert '"arrival_wakes_latched": self.arrival_wakes_latched,' in src, (
        "the latch counter reaches no surface -- the gap of 2026-10-16")
    # And they are in the `counters` block, which is the part that travels to
    # `stage_counters`, not merely somewhere in the dict.
    counters_block = src.split('"counters": {', 1)
    assert len(counters_block) == 2, "describe() no longer has a counters block"
    assert "arrival_wakes_latched" in counters_block[1].split("},", 1)[0]
