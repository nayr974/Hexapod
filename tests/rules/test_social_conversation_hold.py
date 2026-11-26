"""TASK 146 ITEMS 1 AND 2: a conversation holds the head, and the idle releases it.

**RYAN, 2026-10-06 03:3xZ (RYAN-DECISIONS 46), verbatim:** *"regardless of any
bug in the intended logic my original direction was that the robot should track
me and do nothing else whenever there is active conversation, only after periods
of idle should it start looking around"* -- and, in the same breath, *"I would
soften that language from being a hard rule but it's the expected behavior
essentially"*. **So: not a hard gate. The expected behaviour, realised through
task 142's attention pressure, with the idle threshold DERIVED from the focus
bands.**

**A SEQUENCE, NOT A PREDICATE, AND THAT IS THE WHOLE POINT.** CLAUDE.md: "a test
per guard cannot see a fault in their composition, because each mutant removes
one guard from a harness that hands it the state it wants." A test per writer is
four green tests and a head that still stares at the wall -- and the night of
2026-10-06 proves it twice over: **every brain-side writer behaved correctly and
the head still left his face.** The `social.gaze_policy` census of the staring
window carries ONE distinct non-null `who` across all fifteen rows and it is his
own key, with zero `person.key_migrated` rows, so there was no phantom and no
stale key; a per-writer suite would have been entirely green.

**WHAT THIS FILE DOES NOT COVER, said plainly rather than left as an xfail:** the
emotion specs' head pulls, which are what actually moved the head that night.
They are applied on the Pi through `motion/bus.pull` as competing WEIGHTED pulls
on the same channel (`happy`'s chin-up at weight 2.0, comment "to dominate gaze
tracking"; `thinking`'s 0.30 rad "look off-axis"; `curious`'s 0.85 rad at
0.2 Hz) and they **do not pass through `set_policy` at all**. That is brief 146
item 3, it is gated on 145 section 5a's commanded-goal instrument ("NO HAND-BACK
FIX BEFORE THE INSTRUMENT"), and the emotion arm of the brief's acceptance
sequence lands with 145 item 4 rather than here.

**EVERY ACCEPTANCE WINDOW CONTAINS ITS TRIGGER** (brief 146's own build
requirement, out of the night's most expensive instrument fault: the animations
were "refuted" on a window in which Ryan had barely spoken). So each arm below
asserts the offer REACHED the bound -- the orient arm reads
`OrientReflex.counts` to prove the reading passed every one of the reflex's own
gates first, and the relay's `hold_offers` is asserted as the denominator of
`hold_refused` rather than left implicit.

The fixtures are built BY CALLING THE WRITERS, and the helpers are imported from
`test_social_focus_raise.py` rather than copied a fourth time -- a hand-written
dict shaped like `state.room_now` is the fault CLAUDE.md names, and three copies
of these helpers already exist.

**THE KEY-SPACE TRAP** (gx10-2, brief 146): the person key is `id:Ryan` and the
LABEL is "Ryan Rondeau", so a resolver that did `key.split(":")[1].lower()` or
`slug(key)` would be caught. A fixture whose label IS the key's suffix
discriminates nothing.
"""

from __future__ import annotations

import ast
import inspect
import math
import textwrap

import pytest
from brain.body import orient
from brain.body.gaze_policy import Away, Explore, Follow, Glance, Orient
from brain.body.gaze_relay import (
    HOLD_BUDGETED,
    HOLD_GLANCE_BUDGET,
    HOLD_KEEPS,
    HOLD_REFUSAL_COUNTERS,
    HOLD_REFUSES,
    HOLD_UNTARGETED,
    ConversationHold,
    GazeRelay,
    RelayCounters,
)
from brain.body.hub import Hub
from brain.body.orient import AGREE_DEG, MIN_OFF_DEG, OrientReflex
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.social.bid import Answerer
from brain.store import Store

from tests.rules.test_social_focus_raise import (  # noqa: F401 - the fixtures
    _publish,
    _singletons,
    roster_entry,
    run_row,
    write_room,
)

SESSION = "reachy"
KEY = "id:Ryan"
#: NOT the key's suffix. See the module docstring's key-space note.
LABEL = "Ryan Rondeau"


@pytest.fixture()
def store(tmp_path):
    """The real `Store`, as `test_social_focus_raise.py`'s own fixture builds it.

    Defined here rather than imported with the four helpers: a module-level name
    `store` and a parameter `store` on three functions in this file is `F811`,
    and silencing six lint errors to save two lines would be the wrong trade.
    """
    return Store.open(tmp_path / "hexapod.db")


class Clock:
    """One dial for the relay, the moment, the task and the reflex.

    They are the same box's `time.monotonic` in production (`app.py` hands one
    clock to all four), and a rig that gave them separate dials would be the
    clock-domain crossing this project keeps paying for -- the hold's expiry is
    compared on the relay's clock against a window computed on the social
    layer's, so a rig with two clocks tests its own arithmetic.
    """

    def __init__(self, at: float = 1000.0) -> None:
        self.at = float(at)

    def __call__(self) -> float:
        return self.at

    def advance(self, dt: float) -> float:
        self.at += float(dt)
        return self.at


class Rig:
    """The scene task, the moment task, a REAL `GazeRelay`, and a real hub.

    **THE RELAY IS REAL AND THAT IS NOT A DETAIL.** The hold lives on
    `GazeRelay.set_policy`, so a hand-written `_Relay` stub with a `set_policy`
    that appends to a list -- the stub three other test files use, correctly,
    for questions about the moment -- cannot see this bound at all and would
    pass whatever `set_policy` did. A test of a component's caller drives the
    caller (CLAUDE.md); here the caller is the production chokepoint.

    No gaze document is written, so the relay's poll finds `absent` on every
    pass; that is today's live state (`PERCEPTION_GAZE_PATH` unset) and none of
    these assertions is about a frame.
    """

    def __init__(self, store, tmp_path, *, clock: Clock | None = None) -> None:
        self.clock = clock or Clock()
        self.store = store
        self.hub = Hub()
        self.client = self.hub.register(SESSION, "robot")
        self.relay = GazeRelay(self.hub, session_id=SESSION,
                               path=tmp_path / "gaze.json", clock=self.clock)
        self.feed = scene_mod.SceneFeed()
        self.scene_task = scene_mod.SceneTask(store, self.feed, clock=self.clock)
        self.moment = moment_mod.Moment(store, relay=self.relay, clock=self.clock)
        self.answerer = Answerer(store, self.moment, hub=self.hub,
                                 relay=self.relay, session_id=SESSION,
                                 clock=self.clock)
        self.task = moment_mod.MomentTask(store, self.moment,
                                          answerer=self.answerer,
                                          clock=self.clock)

    # ---- what the robot's head is actually on ------------------------

    @property
    def policy(self):
        return self.relay.policy.policy

    def tick(self) -> None:
        _publish(self.scene_task, self.store)
        self.task.tick()

    def counters(self) -> dict:
        return self.relay.counters.as_dict()

    def denominator(self) -> str:
        """The trigger count beside the refusal count, as one printable line."""
        c = self.counters()
        return (f"hold_offers={c['hold_offers']} "
                f"(kept {c['hold_kept']}, glanced {c['hold_glanced']}, "
                f"refused {c['hold_refused']}: "
                f"explore {c['hold_refused_explore']}, "
                f"orient {c['hold_refused_orient']}, "
                f"glance {c['hold_refused_glance']})")


@pytest.fixture()
def rig(store, tmp_path):
    write_room(store, roster=[roster_entry(key=KEY, identity=LABEL,
                                           attentive=False)])
    return Rig(store, tmp_path)


def _in_conversation(rig) -> None:
    """His turn, through the production path: a run in flight on his session.

    `conversation_block` reads `runs_in_flight` and that is what makes the state
    `to_robot`; `_raise_focus` then pins `F` at 1.0 on his KEY, and `Moment.tick`
    renders `Follow(id:Ryan)`. Nothing here sets a policy by hand.
    """
    run_row(rig.store, state="STREAMING")
    rig.tick()


def _offer_orient(rig, *, bearing: float = MIN_OFF_DEG * 1.5):
    """A DoA reading past every one of the reflex's own gates, twice.

    Two consecutive samples `MIN_OFF_DEG` or more off the head's yaw, agreeing
    within `AGREE_DEG` and inside `PAIR_WINDOW_S` -- the pairing the reflex
    requires because the body sends `doa_confidence` null on every frame
    (`orient.py:22-27`). Thresholds read from the module, never typed.
    """
    reflex = OrientReflex(rig.relay)
    # BRIEF 652b: the body reads 0..180 with 90 ahead and the side unproven, so
    # a side is named (`low`: 90 - reading is left) and the head-frame bearing
    # is written as the body's reading. `bearing` capped so it stays in 0..180.
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(orient, "DOA_LEFT_END", "low")
        reading = orient.DOA_AHEAD_DEG - min(bearing, orient.DOA_AHEAD_DEG - AGREE_DEG / 4.0)
        reflex.feed(reading, None, 0.0, rig.clock.at)
        rig.clock.advance(0.5)
        took = reflex.feed(reading - AGREE_DEG / 4.0, None, 0.0, rig.clock.at)
    return took, reflex


# =========================================================== THE ACCEPTANCE


def test_THE_SEQUENCE_a_conversation_holds_the_head_and_only_the_idle_releases_it(rig):
    """**BRIEF 146'S ACCEPTANCE, non-emotion arms.** Red on the pre-fix tree.

    A turn, then an explore goal, a glance and an orient all offered DURING the
    conversation with the commanded goal staying on him (at most one brief
    glance, item 2) -- and then, after the idle period, the same offers moving
    it.

    **THE IDLE PERIOD IS 814 s, NOT 300**, and the difference is the point.
    `render`'s trailing arm returns Follow ("follow, with a look aside every
    6-12 s", design 3.1), so at five minutes of silence the head is STILL on him
    by design and explore arrives only when `F` crosses `FOCUS_TRAILING_F`.
    Brief 142 Part 2 and brief 146's first draft both said 300; a test that
    waits 300 s and expects explore finds Follow and fails for the right reason,
    or gets "fixed" by loosening the assertion until it passes. The wait is
    `hold_window_s`, derived.
    """
    #: BEFORE: the room is seen, nobody has spoken. No hold, and the moment's
    #: own render is Explore -- which is the state every offer below is measured
    #: against, so the test can tell "held" from "nothing ever moved".
    rig.tick()
    assert isinstance(rig.policy, Explore)
    assert rig.relay.hold.in_force(rig.clock.at) is False
    assert rig.task.hold_ticks == 0

    #: HIS TURN. `F` is pinned at 1.0 on the KEY (not on the label), the policy
    #: is Follow, and the hold is in force for one episode.
    _in_conversation(rig)
    assert rig.moment.best_focus([KEY]) == (KEY, 1.0)
    assert rig.policy == Follow(who=KEY)

    #: ---- ARM 1: AN EXPLORE GOAL, REFUSED -------------------------------
    #: **THIS IS THE FIRST ASSERTION ON PURPOSE, and the order is the whole
    #: value of the reverse-apply.** On the pre-change tree the offer SUCCEEDS
    #: and the commanded goal leaves his face -- which is the defect, in one
    #: line, in the units Ryan complained in. An earlier draft asserted
    #: `hold.in_force` here instead, and went red on the pre-change tree with
    #: "the hold is not armed": true, and a statement about the fix's own
    #: bookkeeping rather than about the robot. A test's first red should name
    #: the behaviour, not the mechanism.
    #: Offered at the chokepoint, and the reason is a finding rather than a
    #: convenience: NO production writer offers Explore during an engaged
    #: conversation today, because `render` cannot produce one while the band is
    #: high, and `Explore`'s own cadence (`gaze_policy.py:753`'s
    #: `_next_goal_at`) picks GOALS without passing through `set_policy` at all.
    #: The hold exists so that a writer which does offer one cannot move the
    #: head, which is exactly what is asserted.
    assert rig.relay.set_policy(Explore(), now=rig.clock.at) is False
    assert rig.policy == Follow(who=KEY), rig.denominator()
    assert rig.relay.counters.hold_refused_explore == 1
    assert rig.relay.last_hold_refusal == "explore (explore)"
    #: ... and only NOW the bookkeeping, as corroboration of the behaviour
    #: above rather than as a substitute for it.
    assert rig.relay.hold.in_force(rig.clock.at) is True
    assert (rig.task.hold_ticks, rig.task.hold_episodes) == (1, 1)

    #: ---- ARM 2: AN ORIENT, REFUSED, AND THE TRIGGER IS PROVED ----------
    #: **THE EXERCISED NEGATIVE.** The reflex's counters prove the reading got
    #: past every gate it owns -- it was not `near`, not `unpaired` on the
    #: second sample, no face was on the slot and no refractory was running --
    #: so the refusal below is the HOLD's and not the reflex declining for its
    #: own reasons. A refusal count with no trigger count is not a reading.
    took, reflex = _offer_orient(rig)
    assert took is False
    assert reflex.counts["samples"] == 2
    assert reflex.counts["near"] == 0
    assert reflex.counts["unpaired"] == 1          # the first sample, by design
    assert reflex.counts["face_on_slot"] == 0
    assert reflex.counts["busy"] == 0
    assert reflex.counts["refractory"] == 0
    assert reflex.counts["orients"] == 0
    assert rig.policy == Follow(who=KEY), rig.denominator()
    assert rig.relay.counters.hold_refused_orient == 1
    #: AND THE REFLEX DID NOT ARM ITS REFRACTORY on a turn it never took, so a
    #: sound after the idle is still answerable.
    assert reflex.last_orient_at is None

    #: ---- ARM 3: ONE GLANCE PASSES, THE SECOND DOES NOT -----------------
    #: Through `Answerer.initiate` at rung 2, which is the production path that
    #: reaches `_glance` while the policy is `follow`: the ANSWER path cannot,
    #: because `rung_for` already declines rung 0 under `follow`
    #: (`bid.py:118`, `:123-124`) -- an upstream narrowing, not a second bound.
    assert rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=KEY,
                                 why="first") is not None
    assert rig.policy.kind == "glance"
    assert rig.relay.counters.hold_glanced == 1
    assert rig.relay.hold.glances == HOLD_GLANCE_BUDGET

    #: The glance ends on its own dwell and the head returns to him.
    rig.clock.advance(sum(rows.GLANCE_ASIDE_DWELL_S))
    rig.relay.poll(now=rig.clock.at)
    assert rig.policy == Follow(who=KEY)

    rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=KEY, why="second")
    assert rig.policy == Follow(who=KEY), rig.denominator()
    assert rig.relay.counters.hold_refused_glance == 1
    assert rig.relay.last_hold_refusal == "glance_budget (glance)"

    #: ---- THE DENOMINATOR, BEFORE THE VERDICT ---------------------------
    c = rig.counters()
    assert c["hold_offers"] == c["hold_kept"] + c["hold_refused"], rig.denominator()
    assert c["hold_refused"] == 3                  # explore, orient, glance 2
    assert c["hold_offers"] > c["hold_refused"], rig.denominator()

    #: ---- AND THEN THE IDLE RELEASES IT ---------------------------------
    #: The conversation ends (the run reaches a terminal state, which is what
    #: `_runs_in_flight` reads), and the clock advances by the DERIVED window.
    run_row(rig.store, state="FINAL")
    rig.clock.advance(moment_mod.hold_window_s(1.0) + 1.0)
    rig.tick()

    assert moment_mod.band(rig.moment.focus_of(KEY)) == rows.FOCUS_BAND_SILENT
    assert rig.relay.hold.in_force(rig.clock.at) is False
    assert rig.task.hold_releases >= 1
    #: THE MOMENT'S OWN RENDER MOVES IT, which is the plainest form of "it
    #: starts looking around": the band is silent, so `render` returns Explore.
    assert isinstance(rig.policy, Explore)

    #: ... and the two refused writers move it too, now that nothing holds it.
    refused_before = rig.relay.counters.hold_refused
    took, reflex = _offer_orient(rig)
    assert took is True
    assert isinstance(rig.policy, Orient)
    assert rig.relay.counters.hold_refused == refused_before, rig.denominator()


def test_AT_FIVE_MINUTES_OF_SILENCE_THE_HEAD_IS_STILL_HIS(rig):
    """**300 s IS NOT THE IDLE PERIOD AND THIS IS THE TEST THAT SAYS SO.**

    At `FOCUS_FOLLOW_CROSS_S` the level leaves the HIGH band, so the openness
    stops being `engaged` -- and `render`'s trailing arm still returns Follow,
    because design 3.1's trailing row is "follow, with a look aside every
    6-12 s". Both brief 142 Part 2 and brief 146 named this instant where they
    meant 814 s; the eight-and-a-half-minute gap is what this asserts.
    """
    _in_conversation(rig)
    run_row(rig.store, state="FINAL")
    rig.clock.advance(rows.FOCUS_FOLLOW_CROSS_S + 1.0)
    rig.tick()

    level = rig.moment.focus_of(KEY)
    assert level < rows.FOCUS_FOLLOW_F
    assert moment_mod.band(level) == rows.FOCUS_BAND_TRAILING
    assert rig.moment.openness != rows.OPENNESS_ENGAGED
    #: THE HEAD IS STILL ON HIM, and the hold is still in force.
    assert rig.policy == Follow(who=KEY)
    assert rig.relay.hold.in_force(rig.clock.at) is True
    assert rig.relay.set_policy(Explore(), now=rig.clock.at) is False
    assert rig.policy == Follow(who=KEY)


# ====================================================== ITEM 2: THE BUDGET


@pytest.mark.parametrize("offers", [1, 2, 5, 14])
def test_THE_EXCEPTION_BUDGET_is_one_glance_per_episode_however_many_are_offered(
        rig, offers):
    """**ITEM 2: N offers in one episode, exactly ONE glance reaches the relay.**

    `offers` is a parameter because the brief asks for one: 142 Part 4's fault
    was fourteen untargeted curiosities in one tick being fourteen acts, and a
    test fixed at two offers cannot see a budget that leaks per offer.

    Driven through `Answerer.initiate` at rung 2 (the production path to
    `_glance` while the policy is `follow`), with the dwell elapsed between
    offers so each one is a real policy CHANGE and not `GazePolicyDriver.set`
    answering False for a policy already in force -- which would make the
    budget look like it held when nothing had asked.
    """
    _in_conversation(rig)
    dwell = sum(rows.GLANCE_ASIDE_DWELL_S)

    for n in range(offers):
        rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=KEY, why=f"offer{n}")
        rig.clock.advance(dwell)
        rig.relay.poll(now=rig.clock.at)

    assert rig.relay.counters.hold_glanced == HOLD_GLANCE_BUDGET
    assert rig.relay.counters.hold_refused_glance == offers - HOLD_GLANCE_BUDGET
    #: THE TRIGGER COUNT BESIDE THE REFUSAL COUNT. Every offer reached the
    #: bound, so a zero here would mean the arm never fired.
    assert rig.relay.counters.hold_offers >= offers, rig.denominator()
    assert rig.policy == Follow(who=KEY)


def test_A_NEW_EPISODE_GETS_A_NEW_GLANCE_and_the_same_one_does_not(rig):
    """The budget is per EPISODE, and an episode is the hold's own span.

    A conversation that ended and began again is a second episode and gets its
    own glance; the same unbroken conversation does not, however long it runs.
    """
    _in_conversation(rig)
    rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=KEY, why="episode1")
    assert rig.relay.counters.hold_glanced == 1
    assert rig.relay.hold.episodes == 1

    #: The idle releases the hold ...
    run_row(rig.store, state="FINAL")
    rig.clock.advance(moment_mod.hold_window_s(1.0) + 1.0)
    rig.tick()
    assert rig.relay.hold.in_force(rig.clock.at) is False

    #: ... and he speaks again. A second episode, a second glance.
    _in_conversation(rig)
    assert rig.relay.hold.episodes == 2
    assert rig.relay.hold.glances == 0
    rig.clock.advance(sum(rows.GLANCE_ASIDE_DWELL_S))
    rig.relay.poll(now=rig.clock.at)
    rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=KEY, why="episode2")
    assert rig.relay.counters.hold_glanced == 2


def test_AN_UNTARGETED_GLANCE_SPENDS_THE_SAME_BUDGET_142_part_4s_keying(rig):
    """**142 PART 4'S KEYING, and its fault.** An offer with no person key.

    The guards it fixed were `isinstance(who, str)`, so an untargeted want
    walked past both of them; here an untargeted glance moves the head exactly
    as far as a targeted one, so it spends the same one. The subject it is
    charged to is `HOLD_UNTARGETED` -- "the person when there is one and the
    faculty's origin when there is not".
    """
    _in_conversation(rig)
    assert rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=None,
                                 why="untargeted") is not None
    assert rig.policy == Glance(who=None, dwell_s=sum(rows.GLANCE_ASIDE_DWELL_S) / 2.0)
    assert rig.relay.hold.glances == HOLD_GLANCE_BUDGET
    assert rig.relay.hold.last_subject == HOLD_UNTARGETED
    assert rig.relay.snapshot(now=rig.clock.at)["hold"]["subject_untargeted"] is True

    rig.clock.advance(sum(rows.GLANCE_ASIDE_DWELL_S))
    rig.relay.poll(now=rig.clock.at)
    rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who=KEY, why="then targeted")
    assert rig.relay.counters.hold_refused_glance == 1


# ============================================ THE DERIVATION AND THE PINS


def test_THE_IDLE_PERIOD_IS_DERIVED_FROM_THE_BANDS_and_never_typed():
    """**`hold_window_s` is the ONE derivation, and 814 appears in no source.**

    This repo has the scars: `FOCUS_HALF_LIFE_S` went 20.0 -> 407.07 and
    `EXPLORE_PERIOD_S` went (8,20) -> (16,40) within four days, two tests went
    red on exactly that, and 142's own prose still quotes 20.0. A test that
    types 300, or 407, or 814 is a test that lies the next time Ryan changes his
    mind about five minutes.
    """
    assert moment_mod.hold_window_s(1.0) == pytest.approx(
        rows.FOCUS_HALF_LIFE_S * math.log2(1.0 / rows.FOCUS_TRAILING_F))
    #: The half-life is itself derived from the 300 s crossing, so the window
    #: moves with the band edge and with nothing else.
    assert rows.FOCUS_HALF_LIFE_S == pytest.approx(
        rows.FOCUS_FOLLOW_CROSS_S / math.log2(1.0 / rows.FOCUS_FOLLOW_F))

    #: AT the window the band has not yet gone silent and just past it, it has.
    #: Asserted as the pair, because an off-by-one-step expiry is the shape that
    #: would release the head a tick early for ever.
    w = moment_mod.hold_window_s(1.0)
    assert moment_mod.band(moment_mod.decay(1.0, w)) == rows.FOCUS_BAND_TRAILING
    assert moment_mod.band(moment_mod.decay(1.0, w + 0.01)) \
        == rows.FOCUS_BAND_SILENT
    #: A level at or under the edge has no window left, and never a negative one.
    assert moment_mod.hold_window_s(rows.FOCUS_TRAILING_F) == 0.0
    assert moment_mod.hold_window_s(0.0) == 0.0

    #: **NO NUMBER IS TYPED IN THE IMPLEMENTATION**, asserted over the real
    #: numeric LITERALS of the two functions and not over their text: `814`
    #: appears in both docstrings on purpose, as the figure a reader needs, and
    #: a text scan cannot tell prose that explains a derivation from code that
    #: short-circuits it. The AST can.
    literals = set()
    for func in (moment_mod.hold_window_s, moment_mod.MomentTask._hold_head):
        tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                    and not isinstance(node.value, bool):
                literals.add(float(node.value))
    forbidden = {rows.FOCUS_HALF_LIFE_S, rows.FOCUS_FOLLOW_CROSS_S,
                 rows.FOCUS_FOLLOW_F, rows.FOCUS_TRAILING_F,
                 moment_mod.hold_window_s(1.0)}
    assert literals & forbidden == set(), (
        f"typed where it should be derived: {sorted(literals & forbidden)}")
    #: And the only literals they do carry are the trivial ones.
    assert literals <= {0.0, 1.0, 2.0, 0.5}, sorted(literals)


def test_THE_HOLDS_VOCABULARY_IS_CLOSED_over_every_policy_kind():
    """**Three sets, EQUAL to `Policy`'s kinds, so a sixth policy goes RED.**

    `FOCUS_RAISED_REASONS`'s arrangement, for its reason: a new policy kind must
    land a reader here to decide whether a conversation may be interrupted by
    it, rather than falling into whichever default the code happens to have.

    `follow` and `away` KEEP the hold because they are the moment's own two
    renderings of the openness table, and that table's order is the design's --
    `withdrawn` outranks `engaged` deliberately ("a person's focus must not
    cancel it"), so a hold that refused the moment's own `Away` would overrule
    design 3.3 from underneath.
    """
    kinds = {Follow(None).kind, Glance(None, 1.0).kind, Explore().kind,
             Away(None).kind, Orient(0.0).kind}
    assert kinds == {"follow", "glance", "explore", "away", "orient"}
    assert HOLD_KEEPS | HOLD_BUDGETED | HOLD_REFUSES == kinds
    #: Disjoint, or a kind would be both kept and refused and the order of the
    #: tests in `refuse` would be the behaviour.
    assert len(HOLD_KEEPS) + len(HOLD_BUDGETED) + len(HOLD_REFUSES) == len(kinds)
    assert HOLD_KEEPS == {"follow", "away"}
    assert HOLD_BUDGETED == {"glance"}
    assert HOLD_REFUSES == {"explore", "orient"}


def test_EVERY_REFUSAL_REASON_HAS_A_COUNTER_and_the_map_is_a_lookup():
    """The refusal counters cover every reason `refuse` can return.

    A `setattr` built from the reason's own text would spell
    `hold_refused_glance_budget`, which is not a field; guarded by `hasattr` it
    would have counted the total and dropped the split in silence -- a counter
    reading 0 because nobody could name it. So the map is a lookup, and this is
    what holds it complete.
    """
    hold = ConversationHold()
    hold.arm(KEY, until=100.0, at=0.0)

    class _Sideways:
        kind = "sideways"

    reasons = set()
    for policy in (Follow(KEY), Away(KEY), Explore(), Orient(30.0),
                   Glance(KEY, 1.05), _Sideways()):
        reason = hold.refuse(policy, 1.0)
        if reason is not None:
            reasons.add(reason)
    hold.spend(Glance(KEY, 1.05), 1.0)
    reasons.add(hold.refuse(Glance(KEY, 1.05), 1.0))

    assert reasons == set(HOLD_REFUSAL_COUNTERS)
    counters = RelayCounters()
    for field in HOLD_REFUSAL_COUNTERS.values():
        assert hasattr(counters, field), field
    #: An UNKNOWN kind is refused and not passed: the hold exists to stop
    #: writers nobody enumerated.
    assert hold.refuse(_Sideways(), 1.0) == "unknown_kind"


# ================================================== THE WAY BACK AND PRIVACY


def test_WITH_NO_HOLD_EVERY_OFFER_PASSES_EXACTLY_AS_BEFORE(store, tmp_path):
    """**THE WAY BACK, which is today's live state.** `BRAIN_SOCIAL_MOMENT=0`
    builds no `MomentTask` (`app.py:2363`), so nothing ever arms the hold and
    `set_policy` behaves byte for byte as it did before this existed.

    Driven without the task at all rather than with a knob, because the knob's
    effect IS the absence of the constructor -- a knob declared and read is not
    a knob consulted, and this is the state the relay ships in.
    """
    rig = Rig(store, tmp_path)
    assert rig.relay.hold.in_force(rig.clock.at) is False
    for policy in (Explore(), Orient(40.0), Glance(KEY, 1.05), Follow(KEY),
                   Away(KEY)):
        assert rig.relay.set_policy(policy, now=rig.clock.at) is True
        assert rig.relay.policy.policy == policy
    c = rig.counters()
    assert c["hold_offers"] == 0 and c["hold_refused"] == 0
    assert rig.relay.last_hold_refusal is None


def test_THE_HOLD_IS_RELEASED_WHEN_HE_LEAVES_rather_than_held_on_an_empty_chair(rig):
    """A person who left the roster has no level to wait out.

    The expiry alone would keep the head pointed where he was standing for the
    whole 814 s, so the release is explicit as well as timed -- which is also
    the stuck-state hazard brief 146 names as the price of its option (A).
    """
    _in_conversation(rig)
    assert rig.relay.hold.in_force(rig.clock.at) is True

    write_room(rig.store, roster=[])             # he leaves; the level is intact
    run_row(rig.store, state="FINAL")
    rig.clock.advance(1.0)
    rig.tick()

    assert rig.moment.focus_of(KEY) > rows.FOCUS_FOLLOW_F   # NOT decayed away
    assert rig.relay.hold.in_force(rig.clock.at) is False
    assert rig.task.hold_releases >= 1
    #: And the head has ALREADY moved, by the moment's own render: with nobody
    #: present the openness is `available` and `render` returns Explore. So the
    #: assertion is on the policy in force and not on a second offer -- offering
    #: Explore again would read False for "already in force", which is the
    #: `GazePolicyDriver.set` answer that looks exactly like a refusal.
    assert isinstance(rig.relay.policy.policy, Explore)
    assert rig.relay.counters.hold_refused == 0, rig.denominator()


def test_NO_PERSON_KEY_REACHES_health_FROM_THE_HOLD(rig):
    """`/health` is embedded WHOLE into `GET /api/health` and printed in the
    console's Raw card (results 146 section 1.1), so a key put on the hold's
    snapshot is a key on a page. The hold holds `who` only to tell one episode
    from the next.
    """
    _in_conversation(rig)
    snap = rig.relay.snapshot(now=rig.clock.at)
    assert snap["hold"]["in_force"] is True
    assert set(snap["hold"]) == {"in_force", "episodes", "glances", "budget",
                                 "left_s", "subject_untargeted"}
    #: Asserted over the WHOLE block's text, not key by key: a nested key added
    #: later would escape a key-set check on one level.
    assert KEY not in repr(snap["hold"])
    assert LABEL not in repr(snap["hold"])
    assert rig.relay.hold.who == KEY              # ... it IS held, internally

    #: And the left_s is the derived window, counting down.
    assert snap["hold"]["left_s"] == pytest.approx(moment_mod.hold_window_s(1.0),
                                                   abs=0.01)
    assert snap["hold"]["budget"] == HOLD_GLANCE_BUDGET
