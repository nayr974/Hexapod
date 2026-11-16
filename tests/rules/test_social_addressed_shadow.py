"""TASK 255 step 1: `addressed` is ASKED on every voice turn and consumes nothing.

RYAN-DECISIONS 61, his words: *"sounds good, we can start without 'is he
talking to me' until we do some baseline measurements"*.

**THIS STEP DISCHARGES 61 RATHER THAN CROSSING IT.** The measurement he gated
the question on is the thing that did not exist: `addressed` has never been
asked on either box, so its distribution is unknown and the floor standing
against it -- 0.9 -- was not set from one. Results 253 section 7.1 (corrected)
names where 0.9 came from: results 157's single labelled arm, whose median
margin on correct answers was 0.9953 **on a BINARY question**. `addressed` has
four options. A two-option head puts its mass in two places; a four-option head
reaching 0.9 needs the other three to share 0.1. So the number travelled
between two different quantities unchanged, which is the subject mismatch
results 253 section 7.6 names, committed in the floor itself.

Nothing here consumes an answer. `consumed` is a literal `False` at the row
builder, not a variable, so the day a consumer lands it is a line somebody had
to change rather than a flag that quietly flipped.
"""

from __future__ import annotations

import asyncio
import dataclasses

import brain.row_keys as bk
import pytest
from brain.decision import questions as q
from brain.decision.client import REASON_NOT_CONFIGURED, Decision
from brain.social import addressing as addr
from brain.social import decide as decide_mod
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

T0 = 1_000.0
WALL = 1_761_000_000.0


@pytest.fixture
def store(tmp_path):
    """A `tmp_path` DB WITH A FRESH ROOM ROW IN IT.

    gx10-2 carries no `hexapod.db` and must never grow one (CLAUDE.md), so
    every store here is a `tmp_path` one. The room row is seeded because
    without it `room_age` reads `no-row`, the state machine answers
    `cannot_tell` and admits, and the gate has then NOT judged -- which is a
    third no-answer case beside mode-off and fail-open, and the one this
    file's live-answer assertions would otherwise have been silently taken
    under. Found by a test that expected a suppression and got an admission.
    """
    with Store.open(tmp_path / "hexapod.db") as s:
        s.set("state", bk.ROOM_STATE_KEY,
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        yield s


def decision(chosen: str, p: float) -> Decision:
    other = [o for o in q.ADDRESSED.options if o != chosen]
    rest = (1.0 - p) / len(other)
    return Decision(kind=q.ADDRESSED.kind, chosen=chosen,
                    probs={chosen: p, **{o: rest for o in other}},
                    latency_ms=7, state_chars=11)


def stack_for(store, *, ask=None, shadow=True, **knobs) -> GateStack:
    knobs.setdefault("presence_mode", MODE_OFF)
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    knobs.setdefault("addressed_shadow", shadow)
    stack = GateStack(config=dataclasses.replace(GateConfig(), **knobs),
                      store=store, clock=ManualClock(T0), wall_clock=lambda: WALL)
    stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
    if ask is not None:
        stack.bind(ask_addressed=ask)
    return stack


def addressed_rows(store):
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get(bk.DECISION_EVENT_KEY) == bk.DECISION_EVENT
            and r["json"].get("kind") == bk.DECISION_KIND_ADDRESSED]


async def drive(stack, text, **kw):
    """One voice turn, THEN the shadow ask this file reads the rows of.

    **TASK 335: THE ROW IS WRITTEN BY A BACKGROUND TASK NOW.** The turn no
    longer waits for the ask -- that was its whole cost, p50 85 ms on every
    turn of his (results 334) -- so a test that reads the row waits for the
    TASK. Not for a duration: a sleep here would be a race somebody else
    inherits. Every assertion in this file is about what the row says and none
    is about when it is written, so the wait belongs in this helper and the
    arms are unchanged; 335's own file is where the timing is asserted.
    """
    out = await stack.decide(Turn(text=text, trigger="voice",
                                  speaker="id:Ryan", **kw))
    for _ in range(4):
        pending = tuple(stack.addressed_asks)
        if not pending:
            return out
        #: A done callback runs through `call_soon`, so the set can still
        #: hold a finished task when `gather` returns -- hence the second
        #: pass rather than one `gather` and a hope.
        await asyncio.gather(*pending, return_exceptions=True)
        #: A gather over tasks already done returns without yielding, so the
        #: done callbacks never get their turn; one yield lets them run (the
        #: same race 335's own `settle` met, 37f5d54c).
        await asyncio.sleep(0)
    raise AssertionError(f"shadow asks never drained: {stack.addressed_asks}")


# --------------------------------------------------------------------------
# the question, and the two vocabularies
# --------------------------------------------------------------------------


def test_THE_LIVE_PATHS_WORD_IS_NOT_ONE_OF_THE_ENGINES_FOUR():
    """**THE SUBJECT-MISMATCH CURE, AS DATA.**

    The engine answers with one of four; the live path either replies or
    stores the turn as overheard and has NO word for which of `room`,
    `other_person` or `self` it meant when it overheard. Writing `room` there
    would be a real reading, correctly populated, whose subject is not the
    question's -- results 253 section 7.6's shape (c), which is caught at the
    FIELD'S DEFINITION or not at all. So the live word is outside the
    question's options and outside the suppressing set, and `consume` can
    therefore never return it.
    """
    assert q.ADDRESSED_LIVE_NOT_ROBOT not in q.ADDRESSED.options
    assert q.ADDRESSED_LIVE_NOT_ROBOT not in q.ADDRESSED_SUPPRESSING
    assert q.ADDRESSED.kind == bk.DECISION_KIND_ADDRESSED
    assert len(q.ADDRESSED.options) == 4, "four, which is why 0.9 is the wrong floor"
    #: The two vocabularies are different SIZES, which is the fact a reader of
    #: the rows needs: `options` carries four and `live_answer` ranges over two.
    assert len({q.ADDRESSED_ROBOT, q.ADDRESSED_LIVE_NOT_ROBOT}) == 2


def test_THE_KNOB_IS_158S_DECLARED_NAME_AND_NOT_A_SECOND_SPELLING():
    """One name for the setting across both boxes' `brain.env` and the results.

    `decide.py` declared these two so there would be one spelling before there
    was a reader; this asserts the reader uses it rather than retyping it.
    """
    assert decide_mod.KNOB_ADDRESSED == "BRAIN_DECIDE_ADDRESSED"
    on = GateConfig.from_env({decide_mod.KNOB_ADDRESSED: "on"})
    assert on.addressed_shadow is True
    #: The ALLOWLIST form: a typo leaves the ask OFF, which is the safe
    #: direction here because the ask costs a model call per TURN.
    for off in ("", "0", "false", "no", "off", "yse"):
        assert GateConfig.from_env(
            {decide_mod.KNOB_ADDRESSED: off}).addressed_shadow is False, off


def test_THE_FLOOR_ON_THE_ROW_IS_RECORDED_AND_NOT_APPLIED():
    """255 step 3 re-reads a night of rows against the floor in force.

    The default still comes from `DEFAULT_MIN_P` so there is no third
    spelling, and it is 0.9 today -- the number step 3 exists to replace.
    """
    assert GateConfig().addressed_min_p == q.DEFAULT_MIN_P[q.ADDRESSED.kind]
    env = GateConfig.from_env({decide_mod.KNOB_ADDRESSED_MIN_P: "0.55"})
    assert env.addressed_min_p == 0.55


# --------------------------------------------------------------------------
# the ask
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_THE_KNOB_OFF_ASKS_NOTHING_AND_WRITES_NOTHING(store):
    """A question nobody asked is not a sample, and a row for it would make
    the distribution unreadable (158's rule, in `decide.py`'s own words)."""
    asked: list[str] = []
    stack = stack_for(store, ask=lambda t: asked.append(t), shadow=False)

    await drive(stack, "what do you make of that")

    assert asked == []
    assert addressed_rows(store) == []


@pytest.mark.asyncio
async def test_EVERY_VOICE_TURN_IS_ASKED_WITH_THE_PROBABILITY_MAP_ON_THE_ROW(store):
    """The whole point of step 1: a distribution exists before a floor is set.

    The map travels WITH the option vocabulary it was computed over, because
    a later reader cannot otherwise tell a four-option question from a
    two-option one -- which is exactly the confusion that put 0.9 here.
    """
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.61))

    await drive(stack, "did you see the game last night")
    await drive(stack, "I think it finished late")

    rows = addressed_rows(store)
    assert len(rows) == 2, "one row per voice turn, not per candidate"
    for row in rows:
        assert row["options"] == list(q.ADDRESSED.options)
        assert row["probs"][q.ADDRESSED_ROOM] == 0.61
        assert sum(row["probs"].values()) == pytest.approx(1.0)
        assert row["chosen"] == q.ADDRESSED_ROOM
        assert row["min_p"] == 0.9
        assert row["latency_ms"] is not None


@pytest.mark.asyncio
async def test_AN_ANSWER_OVER_THE_FLOOR_STILL_CHANGES_NOTHING(store):
    """**SHADOW MEANS THE ANSWER IS UNCONSUMED, AND IT IS ASSERTED AT 0.99.**

    `room` at 0.99 is `ADDRESSED_SUPPRESSING` well clear of the floor -- the
    exact answer a consumer would spend to silence the robot. The turn is
    admitted anyway and the row says `consumed: false`, so "built but not
    armed" is a fact the rows carry and not a claim in a comment.
    """
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.99))

    out = await drive(stack, "anyway, where did we put the tickets")

    assert out.admit is True, "the engine cannot suppress in step 1"
    row = addressed_rows(store)[0]
    assert row["consumed"] is False
    assert row["chosen"] == q.ADDRESSED_ROOM
    assert row["live_answer"] == q.ADDRESSED_ROBOT


@pytest.mark.asyncio
async def test_THE_ROW_CARRIES_THE_LENGTH_AND_NEVER_THE_SENTENCE(store):
    """CLAUDE.md's privacy rule, enforced at the builder and checked here.

    `decision_row` raises by name on a text-bearing key; this asserts the
    caller passes none and that the one number kept is the length.
    """
    text = "that's between me and him, not for the robot"
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_OTHER_PERSON, 0.7))

    await drive(stack, text)

    row = addressed_rows(store)[0]
    assert row["state_chars"] == len(text)
    blob = repr(row)
    for fragment in ("between me and him", "robot", text):
        if fragment == "robot":
            continue  # an OPTION's name, not his words
        assert fragment not in blob
    assert not {"state", "text", "transcript", "utterance", "reply"} & set(row)


# --------------------------------------------------------------------------
# the three ways there is no answer, kept apart
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_NOT_BOUND_IS_A_ROW_BECAUSE_THIS_BOX_IS_THAT_CASE(store):
    """gx10-2 has no decision service at all, and "asked and unanswerable"
    must not read as "never asked" -- 158's rule, which `_ask_dismissal`'s
    docstring states and which this box is the proof of."""
    stack = stack_for(store)  # nothing bound

    await drive(stack, "are you listening")

    row = addressed_rows(store)[0]
    assert row["fallback"] is True
    assert row["fallback_reason"] == REASON_NOT_CONFIGURED
    assert row["probs"] is None and row["chosen"] is None
    assert row["consumed"] is False


@pytest.mark.asyncio
async def test_AN_ASK_THAT_RAISES_IS_COUNTED_UNDER_ITS_OWN_SLUG(store):
    """**ITS OWN SLUG AND NOT THE DISMISSAL'S**, for a reason of SIZE.

    This ask fires at the TURN rate and the dismissal's at the phrase rate,
    so one slug would hide an ask raising on every turn behind a count that
    looks like a trickle. 253 separated the dismissal from the gate for the
    same reason, one step smaller.
    """
    seen: list[tuple[str, BaseException]] = []

    def boom(text: str):
        raise RuntimeError("the engine refused the connection")

    stack = stack_for(store, ask=boom)
    stack._swallowed = lambda site, exc: seen.append((site, exc))

    out = await drive(stack, "say that again")

    assert out.admit is True, "an opinion is never an outage"
    assert [site for site, _ in seen] == [bk.SWALLOWED_SITE_GATE_ADDRESSED]
    assert bk.SWALLOWED_SITE_GATE_ADDRESSED in bk.SWALLOWED_SITES
    assert bk.SWALLOWED_SITE_GATE_ADDRESSED != bk.SWALLOWED_SITE_GATE_DISMISSAL
    row = addressed_rows(store)[0]
    assert row["fallback_reason"] == "RuntimeError"


@pytest.mark.asyncio
async def test_A_BOUND_CLIENT_THAT_RETURNS_NOTHING_IS_NO_ANSWER_NOT_NOT_CONFIGURED(store):
    """The third state. `None` from a bound client is the service declining
    to speak; `not_configured` is it never having been asked. One word for
    both would make the fallback count unreadable, which is 158's whole
    argument for the reason vocabulary being closed."""
    stack = stack_for(store, ask=lambda t: None)

    await drive(stack, "hm")

    assert addressed_rows(store)[0]["fallback_reason"] == "no_answer"


# --------------------------------------------------------------------------
# the live answer, and the absence that is not filled with a guess
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_A_SUPPRESSED_TURN_RECORDS_THE_LIVE_PATHS_OWN_TWO_VALUED_WORD(store):
    """The only turns where the two answers can differ are the ones the gate
    suppresses, so the row is written BEFORE `_apply` can return."""
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROBOT, 0.95))
    #: A closed conversation and an utterance with no name in it: the state
    #: machine overhears, which is the live path saying "not to the robot".
    stack.addressing = addr.closed(T0)

    out = await drive(stack, "pass me the salt")

    assert out.admit is False, "the live path suppressed this one"
    row = addressed_rows(store)[0]
    assert row["live_answer"] == q.ADDRESSED_LIVE_NOT_ROBOT
    assert row["chosen"] == q.ADDRESSED_ROBOT, "and the engine disagreed"


@pytest.mark.asyncio
async def test_THE_GATE_OFF_LEAVES_THE_LIVE_ANSWER_EMPTY_RATHER_THAN_ROBOT(store):
    """**THE VACUOUS-CLAUSE CURE, AT THE ONE FIELD THAT INVITES IT.**

    With `BRAIN_GATE_ADDRESSING=off` the live path admits every turn, so
    `robot` could be written on every row and every one of them would be a
    reading with no subject behind it -- results 253 section 7.6's shape (a),
    and it would corrupt the step 3 join silently because it is indis-
    tinguishable from a gate that judged and agreed. The absence is surfaced
    instead, which is the cure for shape (b).
    """
    stack = stack_for(store, addressing_mode=MODE_OFF,
                      ask=lambda t: decision(q.ADDRESSED_SELF, 0.8))

    out = await drive(stack, "right, where was I")

    assert out.admit is True
    row = addressed_rows(store)[0]
    assert row["live_answer"] is None, "the gate did not judge, so it said nothing"
    assert row["chosen"] == q.ADDRESSED_SELF, "and the engine was still asked"


@pytest.mark.asyncio
async def test_A_ROSTER_THE_GATE_CANNOT_READ_IS_ALSO_NO_LIVE_ANSWER(tmp_path):
    """**THE THIRD NO-JUDGEMENT CASE, AND IT WAS FOUND BY A FAILING TEST.**

    With no `room_now` row the state machine answers `cannot_tell:no-row` and
    ADMITS -- same `ruling.drop` as a gate that judged and agreed, same
    populated `detail`. Reading `live_answer` off the admission alone would
    have written `robot` on every row of a box whose camera was down, and
    step 3 would have set a floor against a population half of which was the
    gate failing open. The discriminator is the state machine's OWN set.
    """
    with Store.open(tmp_path / "hexapod.db") as bare:  # no room row at all
        stack = stack_for(bare, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.88))
        #: Closed, so the state machine reaches the roster at all: an OPEN
        #: conversation never consults it, which is the asymmetry that made
        #: the roster word the wrong discriminator for `live_answer`.
        stack.addressing = addr.closed(T0)

        out = await drive(stack, "is anyone there")

        assert out.admit is True
        assert out.which.startswith("addressing:cannot_tell")
        row = addressed_rows(bare)[0]
        assert row["live_answer"] is None, "the gate admitted without judging"
        assert row["chosen"] == q.ADDRESSED_ROOM, "and the engine was still asked"


@pytest.mark.asyncio
async def test_AN_OPEN_CONVERSATION_ON_A_BLIND_BOX_STILL_ANSWERS_ROBOT(tmp_path):
    """The complement of the test above, and the reason the discriminator is
    `why` and not the roster word.

    An OPEN conversation is admitted WITHOUT the roster being consulted, so
    the detail carries `roster: no-row` on a box with no camera while the
    live path has genuinely answered "to the robot". Reading the absence off
    the roster would have blanked every continuation on such a box. A fix
    that narrows a behaviour to one branch names the other branch in the same
    diff -- results 253 section 7.8's fourth shape, applied to its own cure.
    """
    with Store.open(tmp_path / "hexapod.db") as bare:
        stack = stack_for(bare, ask=lambda t: decision(q.ADDRESSED_SELF, 0.7))
        #: Woken, i.e. mid-conversation: `stack_for`'s default.
        out = await drive(stack, "and the other one")

        assert out.admit is True
        row = addressed_rows(bare)[0]
        assert row["live_answer"] == q.ADDRESSED_ROBOT
        assert row["chosen"] == q.ADDRESSED_SELF, "and the engine disagreed"


@pytest.mark.asyncio
async def test_A_TURN_THAT_IS_NOT_VOICE_IS_NEVER_ASKED(store):
    """The three gates are voice-only (`engine.py:777`), so the shadow ask
    sits below that return by construction. A population that included
    robot-origin turns would be a different one from the one a consumer at
    this site would govern -- the fault results 253 section 7.1 found IN the
    floor this task is replacing."""
    asked: list[str] = []
    stack = stack_for(store, ask=lambda t: asked.append(t) or decision(
        q.ADDRESSED_ROBOT, 0.9))

    await stack.decide(Turn(text="a remark of its own", trigger="proactive"))

    assert asked == []
    assert addressed_rows(store) == []


@pytest.mark.asyncio
async def test_THE_SHADOW_ASK_FEEDS_THE_INERT_WATCH_FROM_A_REAL_VOICE_TURN(store):
    """255 step 4's second source, driven through the gate rather than stubbed.

    **`addressed` NEVER REACHES `questions.consume`**, because step 1 built no
    consumer (ruling 61). `consume` is where every other question feeds the
    inert-floor watch, so without this site `addressed` would publish as
    `never_asked` for as long as the shadow knob is on -- a question being
    asked on every voice turn, reading as one nobody has asked. That is the
    absent-versus-zero fault one level up, and the only cure is a second
    feeder at the one place this question does reach.

    The watch singleton is swapped and restored here, as its own file's
    fixture does.
    """
    from brain.decision import inert as inert_mod

    before = inert_mod.WATCH
    inert_mod.WATCH = inert_mod.FloorWatch()
    try:
        stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.61))

        await drive(stack, "did you see the game last night")
        await drive(stack, "I think it finished late")

        entry = inert_mod.WATCH.describe()["questions"][q.ADDRESSED.kind]
        assert entry["asked"] == 2, "one observation per voice turn"
        assert entry["max_top_p"] == 0.61
        assert entry["floor"] == 0.9
        #: NEVER cleared, and `cleared=False` is a literal at the call site
        #: for the same reason the row's `consumed` is: there is nothing to
        #: clear into until a consumer exists.
        assert entry["cleared"] == 0
        #: And it stays OFF the alarm list, because its silence is declared
        #: in `questions.NOT_USABLE` with its own reason.
        assert inert_mod.WATCH.describe()["inert"] == []
        assert entry["state"] == inert_mod.STATE_NOT_USABLE
    finally:
        inert_mod.WATCH = before


@pytest.mark.asyncio
async def test_THE_ASK_IS_COUNTED_EVEN_WHEN_THE_LEDGER_WRITE_FAILS(store):
    """255 step 4: a process-local counter must not depend on a store write.

    **THIS ARM REDS THE FIRST VERSION OF THE FIX.** That one observed AFTER
    the row's append and returned early when the append raised, so a store
    hiccup silently undercounted asks -- and an undercount of asks is exactly
    what keeps a floor looking un-judged, which is the fault the inert watch
    exists to surface. Building an instrument against invisible absences and
    then making one of its inputs conditional on a ledger write is the same
    mistake one layer down.

    The fact being counted is that the question was asked and answered. That
    is true whatever the ledger then does with the row.
    """
    from brain.decision import inert as inert_mod

    before = inert_mod.WATCH
    inert_mod.WATCH = inert_mod.FloorWatch()
    try:
        stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.61))

        #: The append raises for every row from here on, the way a locked or
        #: full store would.
        def boom(*a, **k):
            raise RuntimeError("the ledger is unavailable")

        store.append = boom

        out = await drive(stack, "did you see the game last night")

        assert out.admit is True, "a failed row never costs the turn"
        entry = inert_mod.WATCH.describe()["questions"][q.ADDRESSED.kind]
        assert entry["asked"] == 1, (
            "the ask was counted although the ledger write failed")
        assert entry["max_top_p"] == 0.61
    finally:
        inert_mod.WATCH = before
