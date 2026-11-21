"""The pose row says what the head was being told to look at. TASK 210 ruling 2.

**THE QUESTION THIS EXISTS TO MAKE ANSWERABLE.** Ryan reported the robot slow
to look at him. Results 210 §6.1 censused every gaze-shaped row in the store
and found that **no row family records a gaze TARGET as executed**: `body.pose`
carries a direction and no who, `social.gaze_policy` is a policy transition,
`body.gaze_drop` is an alarm written on an edge (4 rows in 18.75 h). So
arrival-to-first-look was not large, not zero: UNMEASURABLE. Ruling 2 puts
`who` and the policy kind on the pose row at command cadence so the latency is
one join.

**WHAT EACH ARM IS FOR**, because an instrument built for a latency has to be
shown measuring one:

1. The writer's own keys, built BY CALLING IT (`test_row_keys.py` asserts the
   declared set against the real thing; here it is the VALUES).
2. The join, end to end: an arrival row, then pose rows, and a latency read out
   of the store by the query a results file would carry. Its seen-to-fail is
   the pre-210 row shape, which cannot answer it at all.
3. The target-change edge. A moving-only edge misses the case the question is
   about -- a head already in motion when the relay retargets it -- and the arm
   drives exactly that.
4. The guards, each asserting BOTH the refusal and that the thing refused did
   not happen: a post-condition that checks the attempt is a detector wearing a
   guard's name (the `write_token` lesson, results 215).
5. The absent-versus-broken pair. Three blanks from no relay and three blanks
   from a relay that raised are the same row; `gaze_target_errors` beside them
   is what tells them apart, and an arm drives the raising case.
"""

from __future__ import annotations

import asyncio

import brain.row_keys as bk
import perception.row_keys as pk
import pytest
from brain.body import BodyTelemetry
from brain.body.telemetry import LEDGER_SOURCE, body_pose_row
from brain.store import Store

from tests.rules.telemetry_harness import dispatch

NOW = 1_792_200_000.0
RYAN = "id:Ryan"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def pose_frame(yaw=-8.0, pitch=2.5, moving=True, ts="2026-10-17T06:00:00.100Z"):
    return {"type": "pose", "ts": ts, "yaw_deg": yaw, "pitch_deg": pitch,
            "moving": moving}


def feed(sink, frames, *, session_id="reachy"):
    for frame in frames:
        asyncio.run(dispatch(None, session_id, frame, telemetry=sink))


def pose_rows(store):
    return [r["json"] for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                           order="id asc")
            if r["json"].get(bk.EVENT) == bk.BODY_POSE_EVENT]


class Relay:
    """`GazeRelay.gaze_target`'s shape and nothing else.

    A hand-written stand-in is the fixture fault this repo keeps paying for, so
    `test_THE_RELAYS_OWN_METHOD_HAS_THIS_SHAPE` below drives the REAL
    `GazeRelay.gaze_target` and asserts the tuple matches what this double
    returns. The double exists so the pose arms can choose a target; it does
    not get to define the contract.
    """

    def __init__(self, target=(None, None, None)):
        self.target = target
        self.asked = 0

    def __call__(self):
        self.asked += 1
        return self.target


def test_THE_RELAYS_OWN_METHOD_HAS_THE_SHAPE_THE_DOUBLE_ABOVE_RETURNS(tmp_path):
    """The real `GazeRelay`, driven, so the double cannot define the contract.

    A hand-written stand-in that drifts from its subject is this repo's most
    expensive fixture fault (the `Match` stub in seven files, task 112 C.13),
    and the double above exists only so the pose arms can CHOOSE a target.
    This arm pushes a real frame through a real relay and asserts the tuple
    the telemetry will receive -- its length, its types and the fact that the
    frame's `who` wins over the policy's.
    """
    from brain.body.gaze_policy import Follow, GazePolicyDriver
    from brain.body.gaze_relay import GazeRelay
    from brain.body.hub import Hub

    now = NOW
    relay = GazeRelay(Hub(), session_id="reachy", path=tmp_path / "gaze.json",
                      clock=lambda: now,
                      policy=GazePolicyDriver(Follow(who=RYAN)))
    #: BEFORE ANY COMMAND, TASK 224 STEP 6: the POLICY in force and a null
    #: instant. This used to assert three Nones, which said "nothing has been
    #: aimed" and also, wrongly, "no policy is in force" -- the two collapsed
    #: into one blank. The null is now carried by the INSTANT alone, which is
    #: its own field on the row (`who_at`), so a reader joining a latency
    #: still finds nothing to join on while the row can say what the head has
    #: been told to do.
    assert relay.gaze_target() == (RYAN, "follow", None)

    frame = {"type": "gaze", "label": "Ryan", "track_id": 7,
             "target": {"yaw_deg": -4.0, "pitch_deg": 1.0}}
    relay._push(frame, now + 0.4)

    who, kind, at = relay.gaze_target()
    assert who == RYAN, "the frame's roster key is what the head was sent to"
    assert kind == "follow"
    assert at == now + 0.4
    assert relay.target_errors == 0
    #: THE SHAPE THE DOUBLE PROMISES, asserted against the real thing.
    assert len(relay.gaze_target()) == len(Relay().target) == 3


def test_A_COMMANDED_FRAME_THE_HUB_DROPPED_IS_STILL_A_COMMAND(tmp_path):
    """`who` answers "what was the head told", not "what reached the body".

    With no client attached the hub takes nothing, and the target is recorded
    anyway: conflating the two would make a dropped frame read as a head that
    was never aimed, and `delivered` one field over is the reading that says
    it arrived.
    """
    from brain.body.gaze_policy import Follow, GazePolicyDriver
    from brain.body.gaze_relay import GazeRelay
    from brain.body.hub import Hub

    relay = GazeRelay(Hub(), session_id="reachy", path=tmp_path / "gaze.json",
                      clock=lambda: NOW, policy=GazePolicyDriver(Follow(who=RYAN)))
    queued = relay._push({"type": "gaze", "label": "Ryan",
                          "target": {"yaw_deg": 0.0, "pitch_deg": 0.0}}, NOW)
    assert queued == 0, "the fixture wants a hub with nobody listening"
    assert relay.gaze_target()[0] == RYAN


def test_A_POLICY_THAT_HAS_PUSHED_NOTHING_DOES_NOT_REPORT_THE_LAST_ONES_STAMP(
        tmp_path):
    """TASK 224 STEP 6, the measured fault: a latch outliving its policy.

    `last_target` is written ONLY in `_push`. Before this, a `Follow` or a
    `Glance` that matched no frame left the previous `explore` stamp standing
    on the pose row -- 166 of 195 `explore` rows outside the windows explore
    was in force, mean age 154.5 s, max 336.9 s -- and a latency joined on it
    read as "the head was aimed at him then".

    Two arms, because there are two ways a latch outlives its policy, and the
    second survives a fix that only compares the kind.
    """
    from brain.body.gaze_policy import Explore, Follow, GazePolicyDriver
    from brain.body.gaze_relay import GazeRelay
    from brain.body.hub import Hub

    now = NOW
    relay = GazeRelay(Hub(), session_id="reachy", path=tmp_path / "gaze.json",
                      clock=lambda: now, policy=GazePolicyDriver(Explore()))
    relay._push({"type": "gaze", "label": "Ryan", "track_id": 7,
                 "target": {"yaw_deg": -4.0, "pitch_deg": 1.0}}, now + 0.4)
    assert relay.gaze_target() == (RYAN, "explore", now + 0.4), (
        "the good latch must survive: under Explore the policy names nobody "
        "and the FRAME's who is the one thing the row can say")

    # (a) a different KIND now in force, nothing pushed under it
    assert relay.set_policy(Follow(who="anon:1b7ef7"), now=now + 1.0)
    who, kind, at = relay.gaze_target()
    assert kind == "follow", "the row reported a policy that is not in force"
    assert at is None, (
        at, "the previous policy's instant was reported under this one")
    assert who == "anon:1b7ef7"

    # (b) the SAME kind, a different person, nothing pushed since
    relay._push({"type": "gaze", "who": "anon:1b7ef7",
                 "target": {"yaw_deg": 0.0, "pitch_deg": 0.0}}, now + 1.5)
    assert relay.gaze_target() == ("anon:1b7ef7", "follow", now + 1.5)
    assert relay.set_policy(Follow(who="anon:cccccc"), now=now + 2.0)
    who, kind, at = relay.gaze_target()
    assert at is None, (
        at, "a Follow on a SECOND person reported the first one's stamp: a "
        "kind-only check cannot see this and the row stays wrong")
    assert who == "anon:cccccc"
    assert relay.target_errors == 0


# ------------------------------------------------------------------ 1. values


def test_THE_WRITER_PUTS_THE_COMMAND_ON_THE_ROW_AND_NULLS_IT_WHEN_THERE_IS_NONE():
    """The fixture is the writer, called. Both directions of the pair."""
    aimed = body_pose_row(yaw_deg=1.0, pitch_deg=2.0, moving=True, ts="t",
                          received_at=NOW, seq=3,
                          who=RYAN, policy="follow", who_at=NOW - 0.25)
    assert aimed[bk.POSE_WHO] == RYAN
    assert aimed[bk.POSE_POLICY] == "follow"
    assert aimed[bk.POSE_WHO_AT] == NOW - 0.25

    blank = body_pose_row(yaw_deg=1.0, pitch_deg=2.0, moving=True, ts="t",
                          received_at=NOW, seq=4)
    #: PRESENT AND NULL, never absent: a reader's `.get()` cannot tell "no
    #: target" from "this writer does not publish one", and the three keys
    #: travel together so a row is never half-stamped.
    for key in (bk.POSE_WHO, bk.POSE_POLICY, bk.POSE_WHO_AT):
        assert key in blank and blank[key] is None

    #: An empty string is not a who. It would join to nothing and read as a
    #: target on a `if row["who"]`-shaped reader.
    empty = body_pose_row(yaw_deg=0.0, pitch_deg=0.0, moving=False, ts="t",
                          received_at=NOW, seq=5, who="", policy="")
    assert empty[bk.POSE_WHO] is None and empty[bk.POSE_POLICY] is None


def test_THE_TWO_KEY_MODULES_AGREE_ON_THE_NEW_KEYS():
    """`brain/row_keys.py` and `perception/row_keys.py` are deliberate twins.

    `test_row_keys.py` asserts the modules agree wholesale; this names the
    three keys, so a half-landed edit reds HERE with the task's name on it
    rather than in a file the change never touched.
    """
    for name in ("POSE_WHO", "POSE_POLICY", "POSE_WHO_AT"):
        assert getattr(bk, name) == getattr(pk, name)
    assert {bk.POSE_WHO, bk.POSE_POLICY, bk.POSE_WHO_AT} <= bk.BODY_POSE_WRITES
    assert {pk.POSE_WHO, pk.POSE_POLICY, pk.POSE_WHO_AT} <= pk.BODY_POSE_WRITES
    #: NOT in the READ set: that set is what perception's camera-motion
    #: compensation needs, and the look's reader is a query, not perception.
    #: Declaring them there would claim a reader that does not exist.
    assert not ({bk.POSE_WHO, bk.POSE_POLICY} & bk.BODY_POSE_READS)


# -------------------------------------------------------------------- 2. join


def test_AN_ARRIVAL_JOINS_TO_THE_FIRST_POSE_ROW_AIMED_AT_HIM_AND_YIELDS_A_LATENCY(store):
    """The whole point: one join, in the shape a results file would carry.

    The arrival row is written the way perception writes one; the pose rows
    are fed through the real dispatcher. The latency falls out of the two
    stamps, and the arm asserts the NUMBER, not merely that a row exists --
    a join that returns a row with no usable stamp would pass an existence
    check and answer nothing.
    """
    clock = iter([NOW + 0.5, NOW + 1.0, NOW + 1.4, NOW + 2.0])
    relay = Relay((None, "explore", NOW))
    sink = BodyTelemetry(store, clock=lambda: next(clock), gaze_target=relay)

    #: THE ARRIVAL, as an append-only ledger row in perception's own spelling
    #: (`PERSON_ENTER`, read from perception's module rather than typed here:
    #: one constant, two readers). This is the left side of the join.
    arrival_at = NOW
    store.append("ledger", {"source": "perception", "json": {
        bk.EVENT: pk.PERSON_ENTER, "key": RYAN, "at": arrival_at}},
        writer="perception.room")

    # Two frames while the head is elsewhere, then the relay is retargeted.
    feed(sink, [pose_frame(moving=False)])
    feed(sink, [pose_frame(moving=True)])
    relay.target = (RYAN, "follow", NOW + 1.2)
    feed(sink, [pose_frame(moving=True, yaw=-20.0)])

    #: THE JOIN, out of the store and not out of the test's variables: find
    #: his arrival, then the first pose row that names the same key. Both
    #: sides are read back through `query`, because a latency computed from
    #: what the test passed IN would pass against a writer that stored
    #: nothing -- the expectation-through-the-code-under-test fault.
    ledger = [r["json"] for r in store.query("ledger", order="id asc")]
    arrivals = [r for r in ledger if r.get(bk.EVENT) == pk.PERSON_ENTER]
    assert len(arrivals) == 1, "the fixture's own arrival row is missing"
    his_key = arrivals[0]["key"]
    arrived_at = arrivals[0]["at"]

    rows = pose_rows(store)
    aimed = [r for r in rows if r[bk.POSE_WHO] == his_key]
    assert aimed, f"no pose row names him; rows carried {[r[bk.POSE_WHO] for r in rows]}"
    first = aimed[0]
    #: THE LATENCY, from his arrival to the command the head executed under.
    #: `who_at` is why this is readable at all: without it the row says who,
    #: and not when the head was told -- and the row's own `received_at`
    #: would measure when the BODY answered, which is a different question
    #: and the one §6.1 says the store could already half-answer.
    latency_s = first[bk.POSE_WHO_AT] - arrived_at
    assert latency_s == pytest.approx(1.2, abs=1e-6)
    assert first[bk.POSE_POLICY] == "follow"
    assert first["edge"] == "who"
    #: And the body's own answer to the same question, which is LATER than
    #: the command and is the pair a results file reports together.
    assert first[bk.POSE_SEQ] == 3

    #: THE SEEN-TO-FAIL, which is the pre-210 row: strip the three keys and
    #: the same join answers nothing at all -- results 210 §6.1's
    #: UNMEASURABLE, reproduced rather than asserted in prose.
    pre210 = [{k: v for k, v in r.items()
               if k not in (bk.POSE_WHO, bk.POSE_POLICY, bk.POSE_WHO_AT)}
              for r in rows]
    assert not [r for r in pre210 if r.get(bk.POSE_WHO) == RYAN]


def test_THE_STATE_ROW_CARRIES_IT_TOO_BUT_CANNOT_ANSWER_A_LATENCY(store):
    """Both rows are stamped; only one can be joined, and the file says why."""
    relay = Relay((RYAN, "follow", NOW))
    sink = BodyTelemetry(store, clock=lambda: NOW, gaze_target=relay)
    feed(sink, [pose_frame(moving=True), pose_frame(moving=False, yaw=1.0)])
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert row[bk.POSE_WHO] == RYAN and row[bk.POSE_POLICY] == "follow"
    #: OVERWRITTEN EVERY FRAME. The second frame's yaw is what is there, so a
    #: reader asking this row "when did he first get looked at" is asking a
    #: row that remembers one instant: the last one.
    assert row[bk.POSE_YAW_DEG] == 1.0
    assert row[bk.POSE_SEQ] == 2


# -------------------------------------------------------------------- 3. edge


def test_A_RETARGET_WHILE_THE_HEAD_IS_ALREADY_MOVING_WRITES_ITS_OWN_ROW(store):
    """The case a moving-only edge misses, which is the case 210 is about.

    Pre-210 the ledger row fired on `moving` alone. A head already in motion
    that the relay retargets produces NO edge, so the first row naming him
    would be whenever the head next happened to stop -- a latency measuring
    the end of an unrelated movement.
    """
    relay = Relay((None, "explore", NOW))
    sink = BodyTelemetry(store, clock=lambda: NOW, gaze_target=relay)
    feed(sink, [pose_frame(moving=True)])          # the first pose: an edge
    feed(sink, [pose_frame(moving=True, yaw=-9.0)])  # same target, no edge
    before = len(pose_rows(store))
    relay.target = (RYAN, "follow", NOW + 0.1)
    feed(sink, [pose_frame(moving=True, yaw=-18.0)])  # STILL MOVING, new who

    rows = pose_rows(store)
    assert len(rows) == before + 1, "the retarget wrote no row"
    last = rows[-1]
    assert last[bk.POSE_WHO] == RYAN and last["was_who"] is None
    assert last["edge"] == "who"
    #: AND `moving` DID NOT CHANGE, which is what makes the row's own `edge`
    #: field load-bearing: a reader comparing `moving` against `was_moving`
    #: would see them equal and have to guess why the row exists.
    assert last[bk.POSE_MOVING] is True and last["was_moving"] is True
    assert sink.pose_who_edges == 1


def test_THE_TWO_EDGE_CAUSES_ARE_COUNTED_APART(store):
    relay = Relay((RYAN, "follow", NOW))
    sink = BodyTelemetry(store, clock=lambda: NOW, gaze_target=relay)
    feed(sink, [pose_frame(moving=True)])
    feed(sink, [pose_frame(moving=False)])
    moving_edges = sink.pose_edges
    relay.target = ("anon:beef", "follow", NOW + 1)
    feed(sink, [pose_frame(moving=False)])
    assert sink.pose_edges == moving_edges, "a who change moved the moving counter"
    assert sink.pose_who_edges == 1
    kinds = [r["edge"] for r in pose_rows(store)]
    assert kinds == ["moving", "moving", "who"]


def test_AN_UNCHANGED_TARGET_AND_AN_UNCHANGED_MOVING_WRITE_NOTHING(store):
    """The row-per-frame regression this edge detector exists to prevent."""
    relay = Relay((RYAN, "follow", NOW))
    sink = BodyTelemetry(store, clock=lambda: NOW, gaze_target=relay)
    feed(sink, [pose_frame(moving=True) for _ in range(12)])
    assert len(pose_rows(store)) == 1, "one edge, not twelve frames"
    assert sink.poses == 12


# ------------------------------------------------------------------ 4. guards


def test_A_NON_CALLABLE_TARGET_IS_REFUSED_AND_NOTHING_IS_STAMPED(store):
    """BOTH halves: it raised, AND the field it would have set did not change.

    A guard's arm that asserts only the raise is a detector wearing a guard's
    name (results 215's `write_token`, where the refusal fired with the token
    already on disk).
    """
    sink = BodyTelemetry(store, clock=lambda: NOW)
    assert sink.gaze_target is None
    with pytest.raises(TypeError, match="callable"):
        sink.set_gaze_target("id:Ryan")
    assert sink.gaze_target is None, "the refused value was installed anyway"

    with pytest.raises(TypeError):
        BodyTelemetry(store, gaze_target=object())

    #: AND THE ROW IS HONEST AFTERWARDS rather than carrying a half-applied
    #: setting: the pose still writes, with the three keys null.
    feed(sink, [pose_frame()])
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert row[bk.POSE_WHO] is None and row[bk.POSE_WHO_AT] is None


def test_NONE_IS_THE_EXPLICIT_NO_RELAY_CASE(store):
    sink = BodyTelemetry(store, clock=lambda: NOW)
    sink.set_gaze_target(None)
    feed(sink, [pose_frame()])
    assert sink.gaze_target_errors == 0
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert row[bk.POSE_WHO] is None


# ------------------------------------------------- 5. absent against broken


def test_A_RAISING_RELAY_IS_COUNTED_AND_DOES_NOT_STOP_THE_POSE(store):
    """Three blanks from no relay and three from a broken one are one row.

    `gaze_target_errors` is the discriminator, and it is on `/health` beside
    the counters for exactly this reason: a `who` that is always null would
    otherwise read as a robot nobody ever aimed.
    """
    def boom():
        raise RuntimeError("the relay is unhappy")

    sink = BodyTelemetry(store, clock=lambda: NOW, gaze_target=boom)
    feed(sink, [pose_frame()])
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert row[bk.POSE_WHO] is None
    assert sink.gaze_target_errors == 1, "a raising relay left no trace"
    assert sink.poses == 1, "the stamp cost the pose row"

    quiet = BodyTelemetry(store, clock=lambda: NOW)
    feed(quiet, [pose_frame()])
    assert quiet.gaze_target_errors == 0
    #: The two rows are identical; only the counter separates them.
    assert sink.snapshot()["gaze_target_errors"] != quiet.snapshot()["gaze_target_errors"]


def test_THE_SNAPSHOT_PUBLISHES_BOTH_NEW_READINGS(store):
    sink = BodyTelemetry(store, clock=lambda: NOW)
    snap = sink.snapshot()
    assert snap["pose_who_edges"] == 0 and snap["gaze_target_errors"] == 0
    assert "pose_edges" in snap, "the moving edges kept their own key"
