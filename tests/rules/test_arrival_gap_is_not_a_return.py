"""Task 219 step 4(c): a perception GAP is an arrival with no return clause.

THE ROW THIS FILE EXISTS FOR is turns 9667/9668 on gx10-1 at
2026-10-17T19:39:37Z: "It has been about 13 minutes since you last saw them",
said to a man who had not left the room. Perception had been ticking into a
log-only sink since 19:26:41.681Z and a human restart at 19:39:09Z ended it; the
new process seeded `identity_last_seen` from the last `entities` row it had
managed to write, so `away_s` came out at about 780 s and the brain read that as
an absence.

THE MEASURED CORRECTION THE RULING MADE, which this is built on: `away_s` is NOT
the brain's arithmetic. `brain/mind_loop/presence._arrival` takes it straight off
the wake row payload, and PERCEPTION computes it in its own process from its own
in-memory maps -- maps `people.seed_identity_last_seen` re-seeds from
`entities.last_seen` on EVERY start. So `away_s` says nothing whatever about
whether anybody was watching, and no amount of reading it can be made to.
`observed_s` -- how long the process that minted the wake had been watching, at
the same instant and on the same clock -- is the only quantity that can, and
only perception has it.

EVERY WAKE ROW HERE IS BUILT BY CALLING THE WRITER. The real `TrackManager` and
the real `PeopleModel`, faces built from the real types, identity reached
through rules 2's own vote. A fixture that writes a row "as the writer writes
one" while omitting a field has cost this project three reds this week, and
`observed_s` is precisely such a field.

WHAT MAKES EACH TEST FAIL is stated on the test.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest
from brain.mind_loop.presence import ARRIVAL_RETURN_FLOOR_S, vocabulary
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face
from perception.gallery import Match
from perception.people import REGREET_AFTER_SECONDS, PeopleModel
from perception.track import TrackManager

#: 8 Hz, the pull rate the existing arrival-wake file drives the model at.
TICK = 0.125

#: The gap, to the second: 19:26:41.681Z to 19:39:09Z on 2026-10-17.
LIVE_GAP_S = 747.3

#: `away_s` on the 19:39:37Z wake, as the row carried it.
LIVE_AWAY_S = 780.0


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


RYAN = unit(1, 0, 0, 0, 0, 0, 0, 0)


def _match(label: str, score: float) -> Match:
    """THE REAL `Match`. A hand-written stand-in of the same name is how seven
    test files went stale at once in task 112 C.13."""
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=None)


def face(x: float = 100.0, *, emb=RYAN, label: str = "Ryan",
         cos: float = 0.62) -> Face:
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb, match=_match(label, cos))


class Room:
    """A tracker and a room model driven together on one injected clock.

    The same harness `tests/rules/test_perception_arrival_wake.py` uses, for
    its stated reason: the defect is about the tick a track BECOMES known, so
    that transition has to be real.
    """

    def __init__(self, t0: float = 1000.0) -> None:
        self.mgr = TrackManager()
        self.model = PeopleModel()
        self.t = t0

    def step(self, faces: list[Face], *, dt_s: float = TICK) -> None:
        self.t += dt_s
        result = self.mgr.assign(list(faces), self.t)
        self.mgr.update(self.t, result)
        self.model.tick(self.mgr.live(), self.t)

    def run(self, seconds: float, faces_for, *, dt_s: float = TICK) -> None:
        end = self.t + seconds
        while self.t < end:
            self.step(faces_for(), dt_s=dt_s)

    def take_wakes(self) -> list[dict]:
        out, self.model.wakes = list(self.model.wakes), []
        return out


def present(*faces: Face):
    return lambda: list(faces)


def empty():
    return []


def _iso(wall: float) -> str:
    return dt.datetime.fromtimestamp(wall, dt.UTC).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def arrival_text(wake: dict) -> str:
    """The sentence the robot would be handed, from THIS wake row's payload.

    Through `vocabulary`, the consumer's own entry point, so the kind is parsed
    the way the live path parses it and nothing is interpolated by this test.
    """
    said = vocabulary(wake["kind"], wake)
    assert said is not None, wake["kind"]
    return said[0]


RETURN_CLAUSE = "since you last saw them"


# ======================================================================
# 1. an interval perception DID watch -> the return clause
# ======================================================================


def test_an_absence_watched_end_to_end_keeps_its_return_clause():
    """FAILS IF: step 4(c) swallowed the clause for everybody. A bound that
    refuses every row is indistinguishable from a feature switched off, and
    this is the arm that tells the two apart.

    One process, one clock, no restart: he arrives, leaves, the room is empty
    past every linger, and he comes back. The whole absence happened under this
    model's own eyes, so `observed_s >= away_s` and the robot may say how long
    it was.
    """
    room = Room()
    ryan = face()

    room.run(10.0, present(ryan))
    first = room.take_wakes()
    assert [w["kind"] for w in first] == ["arrival:Ryan"]
    #: the first visit is a first meeting: nothing seen, nothing to say about it
    assert first[0]["away_s"] is None
    assert RETURN_CLAUSE not in arrival_text(first[0])

    room.run(60.0, empty)
    room.run(700.0, empty, dt_s=5.0)
    assert room.take_wakes() == []

    room.run(10.0, present(ryan))
    back = room.take_wakes()
    assert [w["kind"] for w in back] == ["arrival:Ryan"]

    wake = back[0]
    assert wake["away_s"] >= REGREET_AFTER_SECONDS
    #: THE FIELD, AND THE COMPARISON THE CONSUMER MAKES
    assert wake["observed_s"] is not None
    assert wake["observed_s"] >= wake["away_s"], (
        "this process watched the whole absence, so it may vouch for it")
    text = arrival_text(wake)
    assert text.startswith("[camera-presence] Ryan just arrived.")
    assert RETURN_CLAUSE in text
    assert f"about {round(wake['away_s'] / 60)} minutes" in text


# ======================================================================
# 2. an interval perception did NOT watch -> no return clause
# ======================================================================


def test_a_restart_gap_is_an_arrival_with_no_return_clause():
    """THE 19:39:37Z GREETING, REPRODUCED AND REFUSED.

    FAILS IF: `observed_s` stops being written, stops being read, or stops
    bounding the clause -- any of which puts "it has been about 13 minutes"
    back in the robot's mouth about a man who never moved.

    The sequence is the live one. A fresh `PeopleModel` -- a NEW PROCESS, which
    is the whole point -- seeds `identity_last_seen` from `entities.last_seen`
    exactly as `tick.py` does at start, with a stamp 12.5 minutes old because
    that is the last row the dying process managed to write. Ryan is in frame a
    few seconds later. Perception has been watching for those few seconds and
    for nothing before them.
    """
    room = Room()
    wall_now = 1_760_000_000.0
    #: `seed_identity_last_seen` as `tick.py` calls it: the wall stamp off the
    #: `id:Ryan` entities row, converted against the tick's own monotonic clock
    seeded = room.model.seed_identity_last_seen(
        {"Ryan": _iso(wall_now - LIVE_GAP_S)}, now=room.t, wall_now=wall_now)
    assert seeded["Ryan"] == pytest.approx(room.t - LIVE_GAP_S, abs=0.01)
    assert room.model.seed_skipped == {"unparseable": 0, "in_the_future": 0}
    #: and watching has not begun: no tick has run
    assert room.model.watching_since is None

    room.run(10.0, present(face()))
    wakes = room.take_wakes()
    assert [w["kind"] for w in wakes] == ["arrival:Ryan"]

    wake = wakes[0]
    #: perception's own `away_s` spans the outage, exactly as the live row did
    assert wake["away_s"] == pytest.approx(LIVE_GAP_S, abs=15.0)
    assert wake["away_s"] > LIVE_AWAY_S - 60
    #: and `observed_s` is the few seconds this process has actually been here
    assert wake["observed_s"] is not None
    assert wake["observed_s"] < 15.0
    assert wake["observed_s"] < wake["away_s"]

    text = arrival_text(wake)
    #: AN ARRIVAL. He is greeted -- the wake is not suppressed, the robot is not
    #: made mute, and this is not read as a first meeting either.
    assert text.startswith("[camera-presence] Ryan just arrived.")
    #: WITH NO RETURN CLAUSE. Not one word about how long it has been.
    assert RETURN_CLAUSE not in text
    assert "minutes" not in text
    assert text == "[camera-presence] Ryan just arrived."
    #: and the directive is unchanged -- he is still someone the robot knows
    said = vocabulary(wake["kind"], wake)
    assert said is not None and "Greet Ryan" in said[1]


def test_watching_since_is_the_first_tick_and_is_stamped_once():
    """FAILS IF: `watching_since` is re-stamped on a later tick, which would
    make `observed_s` grow from zero on every pass and shrink the window the
    gap test relies on; or if it is set at construction, which would count the
    gallery load and the seed as time spent watching.
    """
    room = Room()
    assert room.model.watching_since is None
    room.step([])
    first = room.model.watching_since
    assert first == pytest.approx(room.t)
    room.run(5.0, empty)
    assert room.model.watching_since == first
    #: and `observed_s` on a wake is the elapsed watching AT THE MINT -- not 0,
    #: and not the clock at the end of the run: he becomes known about two
    #: seconds into the visit and the row is stamped there.
    idle_for = room.t - first
    room.run(10.0, present(face()))
    wake = room.take_wakes()[0]
    assert wake["observed_s"] > idle_for, "the idle ticks were watching too"
    assert wake["observed_s"] < room.t - first, "stamped at the mint, not at the end"
    assert wake["observed_s"] == pytest.approx(idle_for + 2.0, abs=1.0)


# ======================================================================
# 3. the field's absence, and the floor
# ======================================================================


def test_a_row_written_before_the_field_existed_reads_as_a_gap():
    """FAILS IF: an absent `observed_s` is read optimistically -- the shape a
    `getattr`-style default produces, which cannot report ABSENT.

    Every wake row minted before step 4(c) landed has no such field. `MAX_AGE_S`
    is 120 s, so the exposure is the two minutes of rows minted before the
    restart that carries this code, and the loss is one missing clause rather
    than one false one.
    """
    row = {"kind": "arrival:Ryan", "identity": "Ryan", "key": "id:Ryan",
           "away_s": LIVE_AWAY_S}
    assert "observed_s" not in row
    assert RETURN_CLAUSE not in arrival_text(row)
    #: and an explicit null reads the same way as absent
    assert RETURN_CLAUSE not in arrival_text({**row, "observed_s": None})


def test_the_minute_floor_still_governs_a_watched_absence():
    """FAILS IF: the new comparison replaced the old floor instead of joining
    it. Under a minute away is still not worth a sentence about time, however
    thoroughly it was watched.
    """
    watched = {"kind": "arrival:Ryan", "away_s": ARRIVAL_RETURN_FLOOR_S - 1,
               "observed_s": 9_999.0}
    assert RETURN_CLAUSE not in arrival_text(watched)
    at_floor = {**watched, "away_s": ARRIVAL_RETURN_FLOOR_S}
    assert RETURN_CLAUSE in arrival_text(at_floor)
    #: the boundary of the NEW comparison, to the second: equal is watched
    assert RETURN_CLAUSE in arrival_text(
        {"kind": "arrival:Ryan", "away_s": 600.0, "observed_s": 600.0})
    assert RETURN_CLAUSE not in arrival_text(
        {"kind": "arrival:Ryan", "away_s": 600.0, "observed_s": 599.9})
