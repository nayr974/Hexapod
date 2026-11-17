"""TASK 142 PART 3: the explore cadence comes off the restless drive, and a view holds it.

**THE ACCEPTANCE LINES ARE THE BRIEF'S OWN, AND THEY ARE BOUNDS, NOT A SHAPE:**
"restlessness low: no new goal for longer than 40 s; restlessness high: sooner
than 16 s" with "(16, 40) s as the range at the drive's mid level so the doubled
cadence is the centre, and no fixed period anywhere". So the tests assert the
bounds at the extremes and the EQUALITY at the middle, and one of them asserts the
property that makes those three consistent -- the bands TILE, each extreme landing
exactly on the mid band's far end, which is what you get from deriving the base
from Ryan's own pair instead of typing one.

The curiosity test is a SEQUENCE and not a predicate for the reason the file next
door gives: "one curiosity noted, not one per tick" is a claim about what happens
over several ticks, and a per-tick assertion cannot see it.
"""

from __future__ import annotations

import datetime as dt

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.common import read_state

from mind import route as route_mod

BASE_WALL = 1_760_000_000.0


def iso(wall: float) -> str:
    return (dt.datetime.fromtimestamp(wall, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Relay:
    """`GazeRelay`'s two seams this part uses: `set_policy` and `snapshot`."""

    def __init__(self, yaw_deg: float | None = 0.0) -> None:
        self.policies: list = []
        self._yaw = yaw_deg

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True

    def snapshot(self) -> dict:
        return {} if self._yaw is None else {"yaw_deg": self._yaw}


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def make(store, *, clock, relay=None, rest=None):
    return moment_mod.Moment(
        store, relay=relay or _Relay(), rest=rest or _Rest(), clock=clock,
        wall=lambda: BASE_WALL + clock() - 1000.0)


def drives(store, *, restless: float) -> None:
    """`state.mind.drives` as `residents.drives_tick` writes it -- the writer's own
    shape, `{ts, levels, chronic}`, because `drives.tick` writes nothing itself
    (rule 97) and this is the row the level actually travels on."""
    store.set("state", "mind.drives",
              {"json": {"ts": BASE_WALL, "chronic": {},
                        "levels": {"social": 0.0, "restless": restless,
                                   "competence": 0.0}}},
              writer="mind.residents")


def room(store, *, activity=None, objects=()):
    """`state.room_now`, carrying only the keys this part reads."""
    store.set("state", "room_now",
              {"json": {"gist": {"activity": activity},
                        "objects": [dict(o) for o in objects]}},
              writer="perception.room")


# --------------------------------------------------- the three acceptance bounds

def test_the_mid_level_IS_his_doubled_cadence_exactly():
    """(16, 40) at the drive's mid level, equality and not approximately.

    The brief says the doubled cadence is "the centre", so the mid level has to
    return the constant it replaced -- otherwise this part silently re-tunes a
    number Ryan chose himself.
    """
    assert moment_mod.explore_period_s(restless=0.5) == moment_mod.EXPLORE_PERIOD_S


def test_low_restlessness_holds_a_goal_LONGER_than_forty_seconds():
    """"restlessness low: no new goal for longer than 40 s"."""
    low, high = moment_mod.explore_period_s(restless=0.0)
    assert low >= moment_mod.EXPLORE_PERIOD_S[1] == 40.0, (
        f"the shortest interval at rest is {low} s, which is not longer than 40")
    assert high > low


def test_high_restlessness_picks_a_new_goal_SOONER_than_sixteen_seconds():
    """"restlessness high: sooner than 16 s"."""
    low, high = moment_mod.explore_period_s(restless=1.0)
    assert high <= moment_mod.EXPLORE_PERIOD_S[0] == 16.0, (
        f"the longest interval at full restlessness is {high} s, not sooner than 16")
    assert low < high


def test_the_three_bands_TILE_which_is_why_the_bounds_are_met_at_equality():
    """**THE PROPERTY THAT MAKES THE THREE BOUNDS ONE MAPPING.**

    Each extreme lands exactly on the mid band's far end: at rest the shortest
    interval IS 40 s (the mid band's top) and at full restlessness the longest IS
    16 s (its floor). So the three bands touch and never overlap -- no
    restlessness produces a cadence another restlessness could also have
    produced. That falls out of `EXPLORE_SPAN` being Ryan's own 40/16 rather than
    a typed 2.0 or 3.0, either of which would leave a gap or an overlap with no
    reading to say which was meant. Asserted because it is the reason the bounds
    above are `>=` and `<=` rather than strict, and a reader otherwise reads
    equality as a fencepost bug.
    """
    assert moment_mod.EXPLORE_SPAN == pytest.approx(40.0 / 16.0)
    assert moment_mod.explore_period_s(restless=0.0)[0] == pytest.approx(40.0)
    assert moment_mod.explore_period_s(restless=1.0)[1] == pytest.approx(16.0)
    assert moment_mod.explore_period_s(restless=0.0)[1] == pytest.approx(100.0)
    assert moment_mod.explore_period_s(restless=1.0)[0] == pytest.approx(6.4)


def test_the_cadence_is_MONOTONE_in_the_drive():
    """More restless is never slower. Six levels, pairwise -- a single pair would
    pass on a mapping that folds back in the middle."""
    seen = [moment_mod.explore_period_s(restless=r / 5.0)[0] for r in range(6)]
    assert seen == sorted(seen, reverse=True), seen


def test_NO_FIXED_PERIOD_REMAINS_in_the_rendered_policy(store):
    """"and no fixed period anywhere": the policy's own period moves with the
    drive. Asserted through `render`, which is what builds the real `Explore`."""
    kwargs = dict(openness=rows.OPENNESS_AVAILABLE, who=None, best_f=0.0,
                  robot_speaking=False, rest_factor=1.0)
    calm = moment_mod.render(**kwargs, restless=0.0)
    busy = moment_mod.render(**kwargs, restless=1.0)
    assert calm.kind == busy.kind == "explore"
    assert calm.period_s != busy.period_s
    assert calm.period_s == (40.0, 100.0)
    assert busy.period_s == pytest.approx((6.4, 16.0))


# ------------------------------------------------------------- rest, unchanged

def test_rest_STRETCHES_the_cadence_and_render_still_silences_at_the_cliff():
    """s2.3 unchanged: `rest_factor` divides, and the silencing stays in `render`.

    Two different behaviours that must not be confused -- the scale is in this
    function, the cliff is in `render`, and `explore_period_s` never returns None
    so a caller cannot mistake a stretched cadence for a silenced one.
    """
    mid = moment_mod.explore_period_s(restless=0.5)
    sunk = moment_mod.explore_period_s(restless=0.5, rest_factor=0.5)
    assert sunk == (mid[0] * 2, mid[1] * 2), "rest must stretch, not shorten"
    assert moment_mod.render(
        openness=rows.OPENNESS_AVAILABLE, who=None, best_f=0.0,
        robot_speaking=False, rest_factor=0.0, restless=0.5) is None


# ------------------------------------------------------- the view that holds it

def test_an_interesting_view_extends_the_dwell_and_the_extension_is_BOUNDED():
    """"the dwell on that goal extends (bounded)".

    The bound is one `EXPLORE_SPAN` step -- exactly what one step down the
    restlessness scale is worth -- and it cannot compound, because `dwell` is a
    bool applied once. So the longest cadence any view can produce is the
    at-rest band's own top and never more.
    """
    held = moment_mod.explore_period_s(restless=0.5, dwell=True)
    #: The band's TOP is strictly longer; its floor lands exactly on the
    #: un-dwelled band's top, which is the tiling property again and the reason
    #: this is `>=` rather than `>`.
    assert held[1] > moment_mod.EXPLORE_PERIOD_S[1], "the dwell did not extend"
    assert held[0] >= moment_mod.EXPLORE_PERIOD_S[1]
    assert held == moment_mod.explore_period_s(restless=0.0), (
        "one view should be worth exactly one restlessness step")
    busiest = moment_mod.explore_period_s(restless=1.0, dwell=True)
    assert busiest[1] <= moment_mod.explore_period_s(restless=0.0)[1], (
        "the dwell escaped its bound")


def test_an_OBJECT_change_counts_only_in_the_direction_it_is_looking():
    """The direction filter, both ways, AND THE FRAME IT RESTS ON.

    `bearing_deg` is in `IDENTITY_TF` = `head_camera`, the camera's own optical
    frame (`perception/objects.py:69`), and the camera is on the head -- so the
    bearing is ALREADY measured from where the robot is looking and the test is
    `abs(bearing_deg) <= VIEW_NEAR_DEG`. No head pose enters it.
    `VIEW_NEAR_DEG` is half an explore bucket, from the policy's own grid.
    """
    was = {"gist": {"activity": "desk"}, "objects": []}
    near = {"gist": {"activity": "desk"},
            "objects": [{"key": "o1", "label": "a mug", "bearing_deg": 2.0}]}
    far = {"gist": {"activity": "desk"},
           "objects": [{"key": "o1", "label": "a mug", "bearing_deg": 80.0}]}
    unplaced = {"gist": {"activity": "desk"},
                "objects": [{"key": "o1", "label": "a mug", "bearing_deg": None}]}

    #: BRIEF 277: the reader now needs the label memory and a clock as well as
    #: the payload, so every call here supplies them. An EMPTY map is passed
    #: deliberately: "a mug" has never been seen, so it is new on any bound and
    #: the DIRECTION FILTER is the only thing these three arms can be testing,
    #: which is what this test is for.
    seen: dict[str, float] = {}
    now = 1_000_000.0

    def view(room):
        return moment_mod.interesting_view(
            room=room, previous=was, label_last_seen=seen, now=now)

    assert view(near) == (True, "object", "a mug")
    assert view(far)[0] is False
    #: An object perception could not place must not hold the head: a missing
    #: bearing is NOT in view, rather than defaulting to centre.
    assert view(unplaced)[0] is False
    assert moment_mod.VIEW_NEAR_DEG == 5.0


def test_the_view_filter_TAKES_NO_HEAD_POSE():
    """**A PIN AGAINST A COMPARISON I MADE ONCE AND HAD TO REMOVE.**

    My first version read a head yaw off `GazeRelay.snapshot()` and compared it
    against the object's bearing. It was wrong twice over:

    1. `snapshot()` publishes NO yaw key — verified at runtime by gx10-1 against
       the live `/health`, 19 keys under `body.gaze_relay` and none containing
       "yaw" at the top level or one nested (checked at both levels deliberately,
       because reading at the wrong level is how the morning's `label` claim went
       wrong). So the reading was always `None` and the object half of this
       feature was INERT — the `room_now` fault from the same commit. Its tests
       passed because the `_Relay` double here supplied `yaw_deg`: **a double is a
       second speller**, and a stub carrying a key the real object does not
       publish makes a feature's tests pass while the feature is dead.
    2. Had it worked it would have been worse: the object row's own `yaw_deg` is
       `head.yaw_deg - bearing` in `BODY_FRAME`, so subtracting a head pose from a
       `head_camera` bearing is two frames in one subtraction — the same shape as
       judging a DOCUMENT's age against a FRAME's ttl, which I had flagged in that
       very relay hours earlier and then committed anyway. Naming a family does
       not inoculate against it; only an assertion at the site does.

    **THIS ASSERTS ONLY MY OWN SIDE, DELIBERATELY.** An earlier version of this
    test also scanned `GazeRelay.snapshot`'s source for the three yaw spellings.
    gx10-1 asked for that half to be dropped and the reasons are better than the
    assertion was: a source scan greens if a key is nested, built rather than
    literal, or the method renamed, and REDS if they so much as write "yaw_deg" in
    a comment explaining why there is not one — neither direction tracks the
    invariant. And the invariant is about what their snapshot PUBLISHES, so it
    belongs to the publisher: a consumer asserting the producer's source text is a
    second speller of the producer's contract, which is this file's own rule
    pointed at a test. They own the forward guard as a two-sided key-set pin where
    the frame note can live beside it.
    """
    import inspect

    params = set(inspect.signature(moment_mod.interesting_view).parameters)
    #: BRIEF 277 WIDENED THIS SET, AND THE GUARD IS UNCHANGED IN SUBSTANCE.
    #: The reader gained the label memory, the clock and the bound so that a
    #: re-keyed object stops earning a question; none of the three is a head
    #: pose, and the invariant this test exists for is that no head pose is
    #: subtracted from a `head_camera` bearing. The set is pinned EXACTLY --
    #: not merely checked for yaw -- so the next parameter is argued for
    #: here too rather than slipped in.
    #: 284 STEP 2 ADDED `activity_last_seen`, and it is argued for here as
    #: this comment asks: the activity now meets the same "not seen lately"
    #: predicate as an object, against its OWN vocabulary, because one map
    #: holding both would let an object named `idle` answer the gist's
    #: question. It is not a head pose either.
    assert params == {"room", "previous", "label_last_seen",
                      "activity_last_seen", "now", "new_after_s"}, (
        f"interesting_view grew a parameter: {sorted(params)}. If a head pose is "
        "wanted here it must be reconciled with the head_camera frame first, not "
        "subtracted from a bearing already measured in it.")
    assert not [p for p in params if "yaw" in p or "pose" in p or "head" in p], (
        "no head pose enters this filter; see the docstring")


def test_an_ACTIVITY_change_is_room_wide_because_the_gist_carries_no_bearing():
    """The asymmetry is the data's, and it is asserted so nobody "fixes" it.

    `GIST_ACTIVITY` is one confirmed reading for the whole room with no bearing
    anywhere on it, so filtering it by a direction would be a reading invented at
    the consumer. An activity change therefore holds the head at ANY bearing,
    including none at all.
    """
    was = {"gist": {"activity": "desk"}, "objects": []}
    now = {"gist": {"activity": "cooking"}, "objects": []}
    #: 284: an EMPTY activity memory is passed, deliberately -- "cooking" has
    #: never been seen, so it is new on any bound and the DIRECTION of the
    #: filter is the only thing these two arms can be testing, which is what
    #: this test is for. Omitting it would make them pass for the new
    #: predicate's reason instead of this one's.
    assert moment_mod.interesting_view(
        room=now, previous=was, label_last_seen={}, activity_last_seen={},
        now=1_000_000.0) == (True, "activity", "cooking")
    #: And it holds even with every object out of view, which is the case that
    #: would have been lost to a direction filter applied to the activity.
    out_of_view = dict(now, objects=[{"key": "o9", "label": "a lamp",
                                      "bearing_deg": 85.0}])
    assert moment_mod.interesting_view(
        room=out_of_view, previous=was, activity_last_seen={},
        now=1_000_000.0) == (True, "activity", "cooking")


def test_the_FIRST_tick_has_no_edge_because_a_change_needs_a_before():
    """No previous room is not a change. Otherwise every boot stares at whatever
    happens to be in frame and notes a curiosity about it."""
    now = {"gist": {"activity": "cooking"},
           "objects": [{"key": "o1", "label": "a mug", "bearing_deg": 0.0}]}
    assert moment_mod.interesting_view(room=now, previous=None)[0] is False


# --------------------------------------------- one curiosity, not one per tick

def test_ONE_curiosity_is_noted_for_a_view_it_keeps_staring_at(store):
    """**THE BRIEF'S ACCEPTANCE LINE, AS A SEQUENCE.** "an interesting view: a
    dwell longer than the period, bounded, and one curiosity noted, not one per
    tick."

    Five ticks over one unchanging interesting view: one curiosity, one ledger
    row. Then the view goes dull and changes again: a second. A predicate on a
    single tick cannot tell those two apart, which is why this is driven.
    """
    now = [1000.0]
    m = make(store, clock=lambda: now[0], relay=_Relay(yaw_deg=0.0))
    drives(store, restless=0.5)
    room(store, activity="desk")
    m.tick(present=[])                                   # the before
    assert m.views_held == 0, "precondition: no edge on the first tick"

    room(store, activity="cooking")
    for _ in range(5):
        now[0] += 1.0
        m.tick(present=[])

    assert m.views_held == 5, "the view should hold for as long as it is new"
    assert m.curiosities_noted == 1, (
        f"{m.curiosities_noted} curiosities for one view -- one per tick is the "
        "failure this asserts against")
    armed = [k for k, _ in __import__("mind").residents.read_curiosities(store)]
    assert len(armed) == 1, armed

    #: The same activity is no longer a change, so the edge resets and the next
    #: one is notable again.
    for _ in range(3):
        now[0] += 1.0
        m.tick(present=[])
    room(store, activity="reading")
    now[0] += 1.0
    m.tick(present=[])
    assert m.curiosities_noted == 2, "a NEW change should be notable again"


def test_the_curiosity_carries_the_subject_and_a_stable_key(store):
    """A stable `arm_id` per subject, so a thing that comes back is the same
    curiosity with `times` climbing -- not a new row each time, which a
    timestamped id would give (`loom.py:201` uses one, for thoughts, correctly)."""
    now = [1000.0]
    m = make(store, clock=lambda: now[0], relay=_Relay(yaw_deg=0.0))
    drives(store, restless=0.5)
    room(store, activity="desk")
    m.tick(present=[])
    room(store, activity="cooking")
    now[0] += 1.0
    m.tick(present=[])

    from mind import residents
    armed = residents.read_curiosities(store)
    assert len(armed) == 1
    key, payload = armed[0]
    assert key.endswith("view.activity.cooking"), key
    assert "cooking" in payload["question"]
    assert payload["times"] == 1


# ------------------------------------------------------------- the F1 discharge

def test_looking_around_DISCHARGES_a_little_restlessness_once_per_episode(store):
    """"looking at something new discharges a little restlessness (the design's
    F1 discharge, brought forward for this one act)".

    Driven through the real `mind.route` state, and asserted on the ROW rather
    than the counter -- a counter that moved while the pressure did not would be
    the double's fault in another costume. One discharge per explore EPISODE:
    the relay publishes no goal count, so the observable act is the policy
    becoming explore, and a second tick still in explore must not discharge
    again.
    """
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    drives(store, restless=0.5)
    route_mod.tick(store, BASE_WALL)                      # a real route row
    state = read_state(store, route_mod.STATE) or {}
    state["pressure"] = {"restless": 1.0}
    state["last_tick_at"] = BASE_WALL
    from mind.common import write_state
    write_state(store, route_mod.STATE, state, writer=route_mod.WRITER)

    m.tick(present=[])                                    # -> explore, the edge
    assert m.discharges == 1, "the explore edge did not discharge"
    after = (read_state(store, route_mod.STATE) or {}).get("pressure", {})
    assert after["restless"] < 1.0, "the counter moved and the pressure did not"
    held = after["restless"]

    now[0] += 1.0
    m.tick(present=[])                                    # still explore
    assert m.discharges == 1, "a discharge per tick, not per episode"
    again = (read_state(store, route_mod.STATE) or {}).get("pressure", {})
    assert again["restless"] == pytest.approx(held, abs=1e-6), (
        "the pressure moved on a tick that should not have discharged")


def test_the_discharge_is_a_FRACTION_of_what_a_real_act_does_and_floors_at_zero(store):
    """`PARTIAL_DISCHARGE` is expressed against `apply_decision`'s full discharge
    to 0.0, so "a little" cannot drift away from "all of it"; and pressure never
    goes negative, because a negative pressure is not very-discharged, it is a
    quantity outside its own range."""
    route_mod.tick(store, BASE_WALL)
    from mind.common import write_state
    state = read_state(store, route_mod.STATE) or {}
    state["pressure"] = {"restless": 1.0}
    state["last_tick_at"] = BASE_WALL
    write_state(store, route_mod.STATE, state, writer=route_mod.WRITER)

    left = route_mod.discharge(store, drive="restless", now=BASE_WALL)
    assert left == pytest.approx(1.0 - route_mod.PARTIAL_DISCHARGE)
    for _ in range(40):
        left = route_mod.discharge(store, drive="restless", now=BASE_WALL)
    assert left >= 0.0
    assert route_mod.discharge(
        store, drive="restless", now=BASE_WALL, fraction=1.0) == 0.0


# --------------------------------------------------- the level's own fallbacks

def test_a_MISSING_drives_row_falls_back_to_the_MID_level_not_to_calm(store):
    """**THE DEFAULT IS THE OLD CONSTANT, WHICH IS THE ONLY HONEST DEFAULT HERE.**

    With no drives row, 0.0 would read as "perfectly settled" and hand the
    calmest cadence in the range to a robot nobody has measured. The mid level
    returns exactly `EXPLORE_PERIOD_S`, so a missing reading falls back to the
    behaviour Ryan already approved. `competence_level` records the same fix
    pointing the other way: "a MISSING growth ledger must not fake a mid need".
    """
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    assert read_state(store, "mind.drives") is None, "precondition"
    assert m._restless_level() == 0.5
    assert m.describe()["period_s"] == [16.0, 40.0]


def test_the_level_is_CLAMPED_so_a_bad_row_cannot_leave_the_range(store):
    """A level outside [0, 1] is somebody else's bug and must not become a
    nonsensical cadence here -- 2.0 unclamped would give a 2.56 s period."""
    now = [1000.0]
    m = make(store, clock=lambda: now[0])
    drives(store, restless=7.5)
    assert m._restless_level() == 1.0
    drives(store, restless=-3.0)
    assert m._restless_level() == 0.0


def test_the_counters_reach_health_through_the_moment_block(store):
    """This part is readable the same commit it is written, which the part before
    it was not. `/health.social.moment` carries all five."""
    now = [1000.0]
    #: BRIEF 522: before the moment is built -- `describe` publishes the level
    #: the constructor (or the last tick) read, never a store read of its own.
    drives(store, restless=1.0)
    m = make(store, clock=lambda: now[0], relay=_Relay(yaw_deg=0.0))
    got = m.describe()
    for key in ("views_held", "curiosities_noted", "discharges", "restless",
                "period_s"):
        assert key in got, f"{key} is not readable on /health"
    assert got["restless"] == 1.0
    assert got["period_s"] == [6.4, 16.0]


def test_the_dwell_window_CLOSES_on_its_own_bound_and_frees_the_next_note(store):
    """**THE DWELL IS BOUNDED IN TIME, AND THE BOUND IS THE CADENCE'S OWN TOP.**

    A one-tick dwell was the first version of this and it was wrong: the next
    tick re-rendered with the shorter period, and a changed `period_s` is a
    different `Explore`, so the relay could re-draw a goal and undo the dwell.
    The window is held instead. This drives it past its end and asserts BOTH
    halves -- the policy's period returns to the undwelled band, and the subject
    is forgotten so the same change is notable again later.
    """
    now = [1000.0]
    relay = _Relay(yaw_deg=0.0)
    m = make(store, clock=lambda: now[0], relay=relay)
    drives(store, restless=0.5)
    room(store, activity="desk")
    m.tick(present=[])
    room(store, activity="cooking")
    now[0] += 1.0
    m.tick(present=[])
    assert m.views_held == 1 and m.curiosities_noted == 1

    bound = moment_mod.explore_period_s(restless=0.5, dwell=True)[1]
    #: THE READING THAT MATTERS IS THE PUSHED POLICY, not `describe()`'s
    #: `period_s` -- which reports the DRIVE'S ASK and not what is in force. My
    #: first version of this test asserted `period_s` here and went red against
    #: the design two lines below it, which is why `describe()` now publishes
    #: `dwelling` beside it: a reader cannot derive one from the other.
    assert relay.policies[-1].period_s == (bound / moment_mod.EXPLORE_SPAN, bound)
    assert m.describe()["dwelling"] is True
    assert m.describe()["dwell_subject"] == "cooking"

    #: One tick past the bound. `describe()` reports the UNDWELLED band, because
    #: `describe` reads the level and not the window -- which is the honest
    #: reading of "what cadence is this drive asking for".
    now[0] += bound + 1.0
    m.tick(present=[])
    assert m._dwell_until is None, "the window outlived its bound"
    assert m.describe()["dwelling"] is False
    assert m.describe()["period_s"] == [16.0, 40.0]
    assert relay.policies[-1].period_s == (16.0, 40.0), (
        "the relay is still being pushed the dwelled band")

    #: **284 STEP 2 CHANGED THE SECOND HALF OF THIS ARM, AND THE COMMENT THAT
    #: STOOD HERE IS THE REASON IT HAD TO.** It read "Two further changes here
    #: (cooking -> desk, desk -> cooking), so two further notes ... the return
    #: to `desk` is itself a change" -- and it was, which is how `idle` armed
    #: 451 times and `desk` 332 on the live robot. An activity now meets the
    #: same predicate an object does: a CHANGE is still required, and the
    #: thing changed TO must also be something the room has not held inside
    #: `VIEW_NEW_AFTER_S`. Both of these flips are back to an activity seen
    #: seconds ago, so neither notes anything.
    room(store, activity="desk")
    now[0] += 1.0
    m.tick(present=[])
    assert m.curiosities_noted == 1, "the return to desk is a RETURN, not news"
    now[0] += bound + 1.0
    m.tick(present=[])
    room(store, activity="cooking")
    now[0] += 1.0
    m.tick(present=[])
    assert m.curiosities_noted == 1

    #: And the dwell still frees the SUBJECT: past the bound the same change
    #: is notable again once the room has genuinely been without it, which is
    #: the half of this test 284 does not touch.
    now[0] += moment_mod.VIEW_NEW_AFTER_S + 1.0
    room(store, activity="desk")
    m.tick(present=[])
    assert m.curiosities_noted == 2
