"""Social-autonomy A4: `person.attentive_flip`, one ledger row per TRANSITION of
a person's head-pose attention flag, with the prior state's length.

Driven through the room test's `Rig` -- the real `PersonsStage` (tracker,
anonymous ledger, people model) and the real `RoomStage` writing into a
`LogLedger` -- so the rows asserted on are the rows `RoomStage._ledger_event`
writes, not events read off the model. The face fixture is the one the gaze
test at `test_perception_room.py:691` uses (`moving_face(emb=A, yaw=...)`);
yaw ratio `0.1` is attentive and `0.8` is not (rules 3: `<= 0.35` to enter,
`> 0.47` to leave, median over 1.5 s).

The decisions under test, each at the input where a wrong emitter and a right
one disagree:
  * one row per transition, none while the state holds (a per-tick emitter
    passes every "a flip exists" assertion);
  * a person's FIRST reading is not a flip, whichever way it reads -- the
    discriminating case is arriving ATTENTIVE, because the tracker's own
    `attentive_flip` and the entity's published `attentive` both start at the
    dataclass default False and would report a flip out of nothing;
  * a departure emits none;
  * `prior_s` is the time since the previous transition (or the first reading).
"""

from __future__ import annotations

import pytest
from perception.people import ROOM_EVENT_TYPES
from perception.row_keys import (
    ATTENTIVE_FLIP_ATTENTIVE,
    ATTENTIVE_FLIP_PRIOR_S,
    EVENT,
    LINTED_EVENTS,
    PERCEPTION_EVENTS,
    PERSON_ATTENTIVE_FLIP,
    PERSON_LEAVE,
)

from tests.rules.test_perception_room import A, Rig, moving_face

ATTENTIVE_YAW = 0.1
AWAY_YAW = 0.8


class _Drive:
    """The rig plus the tick clock of each tick and the first tick the person
    had a row, so `prior_s` is checked against the clock and not against
    itself."""

    def __init__(self) -> None:
        self.rig = Rig(entities=False)
        self.n = 0
        self.first_row_at: float | None = None

    def run(self, seconds: float, yaw: float | None) -> None:
        end = self.rig.mono[0] + seconds
        while self.rig.mono[0] < end:
            now = self.rig.mono[0]
            faces = [] if yaw is None else [moving_face(emb=A, yaw=yaw, tick_n=self.n)]
            self.rig.tick(faces)
            self.n += 1
            if self.first_row_at is None and self.rig.persons.people.entities:
                self.first_row_at = now

    def rows(self, event: str = PERSON_ATTENTIVE_FLIP) -> list[dict]:
        return [r for r in self.rig.store.rows if r.get(EVENT) == event]

    def model_events(self) -> list:
        return [e for e in self.rig.persons.people.events
                if e.type == PERSON_ATTENTIVE_FLIP]


def test_one_row_per_transition_with_the_prior_states_length():
    d = _Drive()
    d.run(6.0, AWAY_YAW)                      # admitted, not attentive
    assert d.first_row_at is not None, "the fixture never produced a person"
    assert d.rows() == [], "a first reading is not a transition"

    turned_at = d.rig.mono[0]
    d.run(4.0, ATTENTIVE_YAW)                 # turns to the robot
    rows = d.rows()
    assert len(rows) == 1, rows
    first = rows[0]
    assert first[ATTENTIVE_FLIP_ATTENTIVE] is True
    #: The median over 1.5 s crosses within the window of the turn.
    events = d.model_events()
    assert len(events) == 1
    flip_at = events[0].at
    assert turned_at <= flip_at <= turned_at + 1.5
    #: Measured from the first reading, which is at or after the row's birth.
    assert first[ATTENTIVE_FLIP_PRIOR_S] == pytest.approx(
        flip_at - d.first_row_at, abs=0.5)
    assert first[ATTENTIVE_FLIP_PRIOR_S] <= flip_at - d.first_row_at + 1e-6
    assert first["key"] == d.rig.payload["roster"][0]["key"]
    assert {"key", "identity", "pid", ATTENTIVE_FLIP_ATTENTIVE,
            ATTENTIVE_FLIP_PRIOR_S} <= set(first)

    d.run(8.0, ATTENTIVE_YAW)                 # holds: sixty-odd ticks, no row
    assert len(d.rows()) == 1, d.rows()

    looked_away_at = d.rig.mono[0]
    d.run(4.0, AWAY_YAW)                      # looks away again
    rows = d.rows()
    assert len(rows) == 2, rows
    second = rows[1]
    assert second[ATTENTIVE_FLIP_ATTENTIVE] is False
    second_at = d.model_events()[1].at
    assert looked_away_at <= second_at <= looked_away_at + 1.5
    #: The attentive episode's length, flip to flip.
    assert second[ATTENTIVE_FLIP_PRIOR_S] == pytest.approx(second_at - flip_at, abs=1e-3)
    assert second["key"] == first["key"]


def test_arriving_attentive_is_not_a_flip():
    """THE DISCRIMINATING FIXTURE. The published flag and the tracker's flag
    both begin at False, so an emitter measured against either reports this
    person turning to the robot the moment they arrive."""
    d = _Drive()
    d.run(10.0, ATTENTIVE_YAW)
    assert d.first_row_at is not None
    assert d.rig.payload["roster"][0]["attentive"] is True
    assert d.rows() == []
    assert d.model_events() == []


def test_arriving_not_attentive_is_not_a_flip_either():
    d = _Drive()
    d.run(10.0, AWAY_YAW)
    assert d.first_row_at is not None
    assert d.rig.payload["roster"][0]["attentive"] is False
    assert d.rows() == []


def test_a_departure_emits_no_flip():
    d = _Drive()
    d.run(6.0, ATTENTIVE_YAW)
    d.run(60.0, None)                         # gone: TTL 30 s + 12 s hold
    assert len(d.rows(PERSON_LEAVE)) == 1, "the fixture must reach the leave"
    assert d.rows() == []


def test_a_new_track_taking_over_a_live_row_is_not_a_reading_until_it_has_one():
    """Gone past `TRACK_TTL_S` (4 s) but inside `PERSON_TTL_S`, so a NEW track
    with the same pid reaches the SAME row. On its first tick it holds one yaw
    and its flag is the dataclass default False; the published roster copies
    that False (unchanged behaviour), and the emitter must not: a person who
    comes back still facing the robot has not looked away and back."""
    d = _Drive()
    d.run(8.0, ATTENTIVE_YAW)
    key = d.rig.payload["roster"][0]["key"]
    track_before = d.rig.persons.people.entities[key].track_id
    d.run(8.0, None)
    d.run(4.0, ATTENTIVE_YAW)
    assert d.rig.persons.people.entities[key].track_id != track_before, (
        "the fixture must hand the row to a new track")
    assert d.rows() == []

    #: And a return LOOKING AWAY is one real transition, which lands.
    d.run(8.0, None)
    d.run(4.0, AWAY_YAW)
    rows = d.rows()
    assert [r[ATTENTIVE_FLIP_ATTENTIVE] for r in rows] == [False], rows
    assert rows[0]["key"] == key
    assert len(d.model_events()) == len(rows)


def test_the_name_is_registered_and_kept_out_of_room_md():
    assert PERSON_ATTENTIVE_FLIP == "person.attentive_flip"
    assert PERSON_ATTENTIVE_FLIP in PERCEPTION_EVENTS
    assert PERSON_ATTENTIVE_FLIP in LINTED_EVENTS
    #: rules 3: ROOM.md omits the flag because it flips several times a minute
    #: on a static person; five of those would push every enter out of the
    #: five-in-sixty-seconds queue.
    assert PERSON_ATTENTIVE_FLIP not in ROOM_EVENT_TYPES
