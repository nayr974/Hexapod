"""Task 171: asleep, the robot initiates nothing and bids for nothing.

RYAN, 2026-10-14 08:1xZ (RYAN-DECISIONS 67), verbatim: *"there's a bit of a
conflict with the autonomy pressure, I asked the robot to sleep and it put
itself to sleep, but then it woke up and asked me a question a few minutes
later. While asleep, it shouldn't wake up to act, besides when a new person is
detected or if woken up through it's wake up logic (by noise or speech)."*
And 08:3xZ: *"it also shouldn't make bids for attention (brightening its eyes
or moving) while asleep, sleep should supress those things"*.

**THE ROOT CAUSE WAS ONE WRONG ARGUMENT, AND THE REASON IT WAS INVISIBLE IS
WHAT THESE ARMS ARE FOR** (gx10-1's step 0, measured on the store):
`app.py` built `Moment(..., rest=self.rest_watch)`, the WATCHER, which has no
`depth`; `moment.py`'s `getattr(self._rest, "depth", 0.0)` returned the
fail-open default on every call; so `rest_factor()` was 1.0 at every depth,
`submit.py`'s resting door (`factor >= 1.0`) was permanently open, and every
social decision this box ever took was taken by a robot that believed it was
awake. 0 of 1,951 `social.submit` rows carry `resting` in `shut`; 0 of 403
`social.openness` rows ever read `OPENNESS_RESTING`; `rest_factor` appeared on
0 of 1,618,285 ledger rows. It spoke 2,890 ms at depth 1.0 at 08:17:57Z, 88.5 s
after he asked it to sleep, and again at 08:28:50Z after a restart.

A `getattr` with a safe default over a duck-typed argument **cannot report
ABSENT**: the fail-open value and the mis-wiring are spelled identically, and
the policy (a missing instrument reads AWAKE, so an absent gate stack cannot
silence a robot nobody put to bed) is right and is kept. What changed is that
the check moved to the CONSTRUCTOR, where the two cases are still different.
"""

from __future__ import annotations

import dataclasses
import json

import pytest
from brain.body.mood_push import MoodPusher
from brain.body.rest_watch import RestWatcher
from brain.social import moment as moment_mod
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import (
    LEDGER_SOURCE,
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    GateConfig,
    GateStack,
)
from brain.turn.states import PRIORITY, ROBOT_TRIGGERS, WAKE_TRIGGERS

from tests.conftest import rest_scalar_at, rest_sink_to

pytestmark = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def make_stack(store, **knobs) -> GateStack:
    clock = ManualClock()
    #: TASK 228: THIS HARNESS IS ABOUT ANOTHER GATE, so it pins the
    #: addressing gate OFF rather than inheriting the live default, which is
    #: `enforce`. 195's lesson in one line: an arm that drives a
    #: mode-selected feature pins its mode, or its coverage is a property of
    #: whatever the tree currently defaults to.
    knobs.setdefault("addressing_mode", MODE_OFF)
    return GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store, clock=clock, wall_clock=lambda: 1_760_000_000.0,
    )


def asleep_rows(store) -> list[dict]:
    rows = []
    #: `LEDGER_SOURCE`, not the writer: the gate rows have always gone to
    #: `source='gateway'` and this row is beside them.
    for row in store.query("ledger", where={"source": LEDGER_SOURCE}, order="id"):
        payload = row["json"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        if payload.get("kind") == "rest_asleep_refusal":
            rows.append(payload)
    return rows


# ==========================================================================
# 1. The wake set is DATA and the partition has no remainder [step 1]
# ==========================================================================


async def test_THE_TRIGGERS_PARTITION_WITH_NO_REMAINDER():
    """A sixth trigger reds HERE rather than picking a side by default.

    `turn/gates.py`'s wake set was the literal `("voice", "web", "presence")`,
    and the literal is why `proactive` was never considered: task 43 Part B.1
    added `presence` to it for the arrival wake and nobody asked what the other
    four triggers did there. Declared rather than derived -- `ROBOT_TRIGGERS`
    computed as `PRIORITY - WAKE_TRIGGERS` would absorb a new trigger
    silently, which is the opposite of what this asserts.
    """
    assert set(WAKE_TRIGGERS) & set(ROBOT_TRIGGERS) == set(), "a trigger is in both"
    assert set(WAKE_TRIGGERS) | set(ROBOT_TRIGGERS) == set(PRIORITY), (
        "every trigger in PRIORITY is wake-capable or the robot's own, with no "
        "remainder: a new one must be placed by hand"
    )
    #: The three he named, and BRIEF 535's timer (decision 198: "the robot will
    #: actively wake and do what it was asked even if nobody is around").
    assert set(WAKE_TRIGGERS) == {"voice", "web", "presence", "timer"}
    #: The social submitter's trigger is the robot's own. This is the one that
    #: spoke at depth 1.0 on 2026-10-14.
    assert "proactive" in ROBOT_TRIGGERS
    #: BRIEF 432: the inner life's pass is a robot-internal pass, not a wake.
    assert "inner_life" in ROBOT_TRIGGERS


# ==========================================================================
# 2. The predicate [step 2]
# ==========================================================================


async def test_the_one_predicate_is_FULL_SLEEP_and_the_doze_is_awake():
    """**DECISION 69, and the first cut of this arm asserted the opposite.**

    It read "asleep at ANY depth not only at full sleep" and pinned 0.25 and
    0.5 as asleep, which is what brief 171 step 2 asked for. The ruling
    reversed it on gx10-1's reading: `submit.py`'s any-depth door had NEVER
    ONCE SHUT (`rest_factor()` was 1.0 at every depth for the life of the box,
    so `>= 1.0` was always open; 0 of 1,951 rows shut on `resting`), so it was
    a comment and not a precedent, and three doors switching on across the
    20.2-minute dozing band would be a behaviour he has never seen. His words
    reach sleep, not drowsiness.

    So `asleep` is the rest gate's own boolean -- which is ALSO what the gaze
    side reads, leaving one notion of asleep in the tree instead of two 20.2
    minutes apart, with the continuous scaling doing the work below it.
    """
    assert rest_scalar_at(0.0).asleep is False
    #: THE DOZE IS AWAKE, and 0.99 is the arm that would have to move if the
    #: line were ever put back at any depth.
    assert rest_scalar_at(0.25).asleep is False
    assert rest_scalar_at(0.5).asleep is False
    assert rest_scalar_at(0.99).asleep is False
    #: ASLEEP, and `resting` is set by the scalar's OWN `_recompute` in the
    #: fixture, never assigned: `w` must be strictly BELOW `rest_at`, because
    #: solving the depth formula for 1.0 lands exactly ON it, where `resting`
    #: is still False (`gaze_policy.py:229-234`'s measure-zero point).
    deep = rest_scalar_at(1.0)
    assert deep.resting is True and deep.depth == 1.0 and deep.asleep is True
    #: "knob off => held awake (flipping off wakes it)", as `enabled` reads
    #: everywhere else.
    assert rest_scalar_at(1.0, mode=MODE_OFF).asleep is False


async def test_the_moment_FORWARDS_the_predicate_and_never_recomputes_it(store):
    scalar = rest_scalar_at(1.0)
    moment = moment_mod.Moment(store, rest=scalar)
    assert moment.asleep() is True
    assert moment.rest_factor() == 0.0
    rest_sink_to(scalar, 0.5)
    #: THE DOZE: a factor the idle motion still scales by, and no refusal.
    assert moment.asleep() is False
    assert moment.rest_factor() == pytest.approx(0.5)
    rest_sink_to(scalar, 0.0)
    assert moment.asleep() is False
    #: An absent scalar reads AWAKE, the policy that is right and was not the
    #: fault.
    assert moment_mod.Moment(store).asleep() is False


async def test_AN_OBJECT_WITHOUT_DEPTH_IS_REFUSED_AT_THE_CONSTRUCTOR(store):
    """**THE REVERSE-APPLY THAT MATTERS.** Restoring `rest=self.rest_watch`
    is now a `TypeError` at boot instead of a factor of 1.0 at every depth for
    four weeks. `None` is still accepted, because that is the fail-open case
    the author imagined and it is a different case."""
    with pytest.raises(TypeError, match="depth"):
        moment_mod.Moment(store, rest=RestWatcher(
            rest_scalar_at(0.0), push=lambda *a, **k: 0, store=store))
    assert not hasattr(RestWatcher, "depth"), (
        "the watcher gained a `depth`; if it is the same quantity, the "
        "constructor check should take it and this arm should say so"
    )
    moment_mod.Moment(store, rest=None)  # still fine, still awake


async def test_THE_APP_PASSES_THE_SCALAR_AND_THE_SOURCE_SAYS_SO():
    """An AST read of the one construction site, so a future re-wiring to any
    other object is caught by a test and not by Ryan."""
    import ast
    import pathlib

    src = pathlib.Path(moment_mod.__file__).parents[1] / "app.py"
    tree = ast.parse(src.read_text())
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "Moment":
            for kw in node.keywords:
                if kw.arg == "rest":
                    found.append(ast.unparse(kw.value))
    assert found == ["self.gates.rest"], (
        f"app.py builds Moment(rest=...) as {found}; it must be the RestScalar "
        "`self.gates.rest` -- `self.rest_watch` has no `depth`"
    )


# ==========================================================================
# 3. The asleep refusal, per robot trigger [step 1]
# ==========================================================================


@pytest.mark.parametrize("trigger", list(ROBOT_TRIGGERS))
async def test_a_robot_origin_turn_while_asleep_is_REFUSED_and_counted(store, trigger):
    """No sound, no frame, a named ruling, a counter and a row.

    Today such a turn met NO gate clause at all: `_decide` returns at
    `gates:not-voice` before the three gates, which is why `runs.gate` read
    that for the 08:17:57Z turn and the gate's own trigger census is `voice`
    3,977 of 3,977. The refusal goes ABOVE that return, because a backstop
    below it is not one.
    """
    stack = make_stack(store, rest_mode=MODE_ENFORCE)
    rest_sink_to(stack.rest, 1.0)

    decision = await stack.decide(Turn(text="", trigger=trigger))

    assert decision.admit is False
    assert decision.which == f"rest:asleep:{trigger}"
    #: NO FRAME: a refusal is silent, and an awake frame here would be the
    #: robot waking itself up to say no.
    assert decision.frames == ()
    assert stack.asleep_refusals == {trigger: 1}
    rows = asleep_rows(store)
    assert len(rows) == 1 and rows[0]["trigger"] == trigger
    assert rows[0]["depth"] == 1.0 and rows[0]["mode"] == MODE_ENFORCE


async def test_THE_REFUSAL_DOES_NOT_FIRE_IN_THE_DOZE(store):
    """**DECISION 69's boundary, and this arm asserted the opposite first.**

    Dozing is AWAKE: the robot keeps bidding through the 20.2-minute band and
    stops when it is actually asleep. The band is where the continuous scaling
    works, not where the doors shut.
    """
    stack = make_stack(store, rest_mode=MODE_ENFORCE)
    #: BRIEF 459 (decision 176) MOVED THE LINE to the first heavy blink
    #: (`QUIET_DEPTH` 0.3): the doze above it is quiet, so the awake doze
    #: this arm keeps is 0.29.
    rest_sink_to(stack.rest, 0.29)
    decision = await stack.decide(Turn(text="", trigger="proactive"))
    assert decision.admit is True
    assert stack.asleep_refusals == {} and asleep_rows(store) == []


async def test_an_AWAKE_robot_has_no_refusal_and_leaves_no_token(store):
    """`None` rather than an open `Ruling`, so the trace carries a token only
    when this clause had something to say -- a token on every non-voice turn
    would move the `gates:not-voice` population the census is built on."""
    stack = make_stack(store, rest_mode=MODE_ENFORCE)
    decision = await stack.decide(Turn(text="", trigger="proactive"))
    assert decision.admit is True
    assert "asleep" not in decision.which
    assert stack.asleep_refusals == {} and asleep_rows(store) == []


async def test_SHADOW_MODE_RECORDS_AND_ADMITS_like_every_other_clause(store):
    stack = make_stack(store, rest_mode=MODE_SHADOW)
    rest_sink_to(stack.rest, 1.0)
    decision = await stack.decide(Turn(text="", trigger="proactive"))
    assert decision.admit is True, "shadow never refuses"
    #: But it is COUNTED and it leaves its row, which is what shadow is for.
    assert stack.asleep_refusals == {"proactive": 1}
    assert asleep_rows(store)[0]["mode"] == MODE_SHADOW


async def test_the_knob_off_refuses_nothing(store):
    stack = make_stack(store, rest_mode=MODE_OFF)
    rest_sink_to(stack.rest, 1.0)
    decision = await stack.decide(Turn(text="", trigger="proactive"))
    assert decision.admit is True and stack.asleep_refusals == {}


# ==========================================================================
# 4. Sleep's own exits are untouched [step 4]
# ==========================================================================


async def test_a_WEB_turn_still_wakes_the_robot(store):
    """One of the three he named ("woken up through it's wake up logic"), and
    the arm that would red if the refusal ever caught a wake trigger."""
    stack = make_stack(store, rest_mode=MODE_ENFORCE)
    rest_sink_to(stack.rest, 1.0)

    decision = await stack.decide(Turn(text="hello", trigger="web", via="web"))

    assert decision.admit is True
    assert stack.rest.w == 1.0, "the early wake did not fire"
    assert stack.asleep_refusals == {}
    #: The awake frame precedes any speech (`engine.py:765-768`).
    assert any(f.get("type") == "rest" for f in decision.frames), decision.frames


async def test_a_PRESENCE_turn_still_wakes_the_robot(store):
    """"besides when a new person is detected" -- task 43 Part B.1's arrival
    wake, which is why `presence` is in `WAKE_TRIGGERS` at all."""
    stack = make_stack(store, rest_mode=MODE_ENFORCE)
    rest_sink_to(stack.rest, 1.0)

    decision = await stack.decide(Turn(text="", trigger="presence"))

    assert decision.admit is True and stack.rest.w == 1.0
    assert stack.asleep_refusals == {}


async def test_a_VOICE_turn_is_the_rest_gates_own_business_and_not_this_clause(store):
    """His voice goes to the name-gate and the stir, which are gate 2's --
    unchanged by 171. The refusal must not reach it."""
    stack = make_stack(store, rest_mode=MODE_ENFORCE, presence_mode=MODE_OFF,
                       floor_mode=MODE_OFF)
    rest_sink_to(stack.rest, 1.0)
    stack.rest.resting = True

    decision = await stack.decide(Turn(text="hey reachy", trigger="voice"))

    assert stack.asleep_refusals == {}, "the asleep clause took a voice turn"
    assert "rest:asleep" not in decision.which
    assert decision.admit is True and stack.rest.w == 1.0  # the name woke it


# ==========================================================================
# 5. Every producer is silent and still at depth 0.5 [step 2]
# ==========================================================================


async def test_the_mood_push_is_held_while_asleep_and_counted_separately():
    """A mood frame changes the eyes and the posture, which is a bid for
    attention in his own words ("brightening its eyes or moving")."""
    class Hub:
        def __init__(self) -> None:
            self.sent: list = []

        def broadcast_robot(self, session_id, frame):
            self.sent.append(frame)
            return 1, 0

    class Converge:
        def _mood_frame(self):
            return {"type": "mood", "valence": 0.4}

    hub = Hub()
    scalar = rest_scalar_at(1.0)
    pusher = MoodPusher(hub, Converge(), session_id="reachy",
                       asleep=lambda: scalar.asleep)

    pusher.changed()
    assert hub.sent == [], "the robot brightened its eyes in its sleep"
    #: ITS OWN COUNTER: a deferral is the 2 s window and comes back, a sleep
    #: refusal does not, and one counter covering both answers neither.
    assert pusher.counts["asleep"] == 1
    assert pusher.counts["pushed"] == 0 and pusher.counts["deferred"] == 0

    rest_sink_to(scalar, 0.0)
    pusher.changed()
    assert len(hub.sent) == 1 and pusher.counts["pushed"] == 1


async def test_a_pusher_with_no_asleep_reader_still_pushes():
    """The fail-open direction, the same as every other rest reader: a brain
    with no gate stack must not be silently expressionless."""
    class Hub:
        def __init__(self) -> None:
            self.sent: list = []

        def broadcast_robot(self, session_id, frame):
            self.sent.append(frame)
            return 1, 0

    class Converge:
        def _mood_frame(self):
            return {"type": "mood", "valence": 0.4}

    hub = Hub()
    pusher = MoodPusher(hub, Converge(), session_id="reachy")
    pusher.changed()
    assert len(hub.sent) == 1 and pusher.counts["asleep"] == 0


async def test_the_s2_3_SLEEP_FADE_IS_THE_ONE_MOTION_THAT_REMAINS():
    """The brief's exception, and it is a scaling and not a bid: the glance
    cadence stretches as the robot sinks (`rest_factor` divides), and at depth
    1 `render` returns None so nothing is pushed at all -- not an Explore with
    a long period, which would still be a moving head."""
    awake = moment_mod.glance_aside_period_s(f=1.0, robot_speaking=False)
    dozing = moment_mod.glance_aside_period_s(f=1.0, robot_speaking=False,
                                              rest_factor=0.5)
    assert dozing[0] > awake[0] and dozing[1] > awake[1]
    assert moment_mod.render(openness="resting", who="id:Ryan", best_f=1.0,
                             robot_speaking=False, rest_factor=0.0) is None


# ==========================================================================
# 6. The social producers at depth 0.5 [step 2 and step 3]
# ==========================================================================


class _Hub:
    def __init__(self) -> None:
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (1, 0)

    def robot_clients(self, session_id):
        return ["c"]


class _Relay:
    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


def social_at(store, depth: float):
    """A `Moment` and an `Answerer` over the REAL scalar at `depth`."""
    from brain.social import bid as bid_mod
    from brain.social import scene as scene_mod

    now = [1000.0]
    wall = 1_760_000_000.0
    scalar = rest_scalar_at(depth)
    hub, relay = _Hub(), _Relay()
    moment = moment_mod.Moment(store, relay=relay, rest=scalar,
                              clock=lambda: now[0], wall=lambda: wall)
    answerer = bid_mod.Answerer(store, moment, hub=hub, relay=relay,
                                session_id="reachy", clock=lambda: now[0],
                                wall=lambda: wall)
    opening = scene_mod.opening_row(
        kind="attentive_episode", strength=1.0, detector="test", window_s=5.0,
        who="id:Ryan", ts="2026-10-14T08:17:57.000Z")
    return moment, answerer, hub, relay, opening, scalar


async def test_THE_ANSWER_PATH_IS_SILENT_AND_STILL_WHILE_ASLEEP(store):
    """`bid.py`'s door read `rest_factor() <= 0.0` and now reads the one
    predicate. Same W on this arm, different route: the point is that all
    three doors consult ONE reading, and the awake half below is at depth 0.5,
    which decision 69 keeps bidding."""
    moment, answerer, hub, relay, opening, scalar = social_at(store, 1.0)
    moment.tick(present=["id:Ryan"])
    #: The tick's own policy push is the s2.3 FADE and is allowed; what must
    #: not happen is a new one from the ANSWER, so the baseline is taken here.
    pushed = len(relay.policies)

    assert answerer.answer(opening) is None, "it glanced in its sleep"
    assert hub.frames == [], "a frame reached the body at depth 0.5"
    assert len(relay.policies) == pushed, "a gaze policy was pushed by the answer"

    #: AWAKE, the same opening, through the same objects: the arm that proves
    #: the refusal is the depth and not the fixture. A rung-0 glance is a
    #: RELAY policy, not a hub frame, which is why both are asserted.
    #: AWAKE AT DEPTH 0.29 (brief 459: quiet from 0.3, latched until a wake).
    scalar.wake("voice")
    rest_sink_to(scalar, 0.29)
    assert answerer.answer(opening) is not None
    assert len(relay.policies) > pushed


async def test_THE_ACT_DOOR_REFUSES_EVERY_RUNG_WHILE_ASLEEP(store):
    """`initiate` is the funnel every rung 0 to 3 reaches
    (`perform.py:108`), so this is "no bid for attention of any kind" (Ryan,
    08:3xZ): no beep, no expression, no composed move."""
    from brain.social import rows as social_rows

    moment, answerer, hub, relay, _opening, scalar = social_at(store, 1.0)
    moment.tick(present=["id:Ryan"])
    #: AFTER the tick: the tick's own push is the s2.3 fade, which is the one
    #: motion that remains. What must not happen is a push from an ACT.
    pushed_before = len(relay.policies)

    for rung in sorted(social_rows.BUILT_RUNGS):
        if rung in (social_rows.RUNG_WORDS, social_rows.RUNG_OPEN):
            continue  # rungs 4 and 5 are `l4.words`', gated by submit's door
        assert answerer.initiate(rung=rung, who="id:Ryan", why="test") is None, rung
    assert hub.frames == []
    assert len(relay.policies) == pushed_before

    scalar.wake("voice")       # brief 459: only a wake unlatches quiet
    rest_sink_to(scalar, 0.29)  # under the first heavy blink, the doze acts
    assert answerer.initiate(rung=social_rows.RUNG_GLANCE, who="id:Ryan",
                             why="test") is not None


async def test_THE_SUBMIT_DOOR_TAKES_THE_PREDICATE_AND_ITS_ROW_CARRIES_THE_FACTOR(store):
    """**The door no longer does arithmetic over the factor** (decision 69):
    it takes `asleep`, and `rest_factor` travels for the row. Its old form,
    `float(rest_factor) >= 1.0`, was documented as any-depth and had never
    shut -- and the row that would have shown that did not exist either:
    `rest_factor` was on 0 of 1,618,285 ledger rows, published only through
    `/health`, which reads NOW and cannot be bound to an instant."""
    from brain.social import rows as social_rows
    from brain.social import submit as submit_mod

    class Engine:
        async def submit(self, turn):
            raise AssertionError("the engine was asked while the robot slept")

    row = await submit_mod.submit(Engine(), store, enabled=True,
                                  rest_factor=0.0, asleep=True,
                                  session_id="reachy")
    assert row["delivered"] is False and row["reason"] == "resting"
    assert row["row"]["shut"] == ["resting"]
    assert row["row"]["rest_factor"] == 0.0
    assert set(row["row"]) == social_rows.SUBMIT_ROW_KEYS


async def test_the_initiate_row_carries_the_factor_the_occasion_SAW(store):
    """A row per occasion whether or not anything was performed (139.6), and
    now with the quantity the decision depended on beside it."""
    from brain.social import rows as social_rows

    assert "rest_factor" in social_rows.INITIATE_KEYS
    row = moment_mod.initiate_row(
        ts="2026-10-14T08:17:57.000Z", occasion="ep", opening=None, who=None,
        skipped_answered=0, drained={}, decided=0, refused={}, held=0,
        rest_factor=0.5)
    assert row["rest_factor"] == 0.5
    assert set(row) == social_rows.INITIATE_KEYS
    #: `None`, NEVER 1.0, when nobody supplied one: "not recorded" must not be
    #: spelled the same as "awake", which is the whole fault behind this field.
    assert moment_mod.initiate_row(
        ts="t", occasion="ep", opening=None, who=None, skipped_answered=0,
        drained={}, decided=0, refused={}, held=0)["rest_factor"] is None
