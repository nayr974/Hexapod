"""TASK 142 PART 2: the attention-pressure inputs Ryan named that the level lacked.

**HIS WORDS (RYAN-DECISIONS 43, 2026-10-05, unprompted, verbatim):** "there should be
'attention pressure' that a conversation spikes, but other things also influence, such
as noticing attention from a person (looking at the robot), hearing sound from a person,
or it's own thoughts about a present person."

Three inputs. **TWO ARE BUILT HERE AND THE THIRD IS BLOCKED, not substituted.** Sound
from a person needs a SIGNED bearing to compare against the person's own, and `doa_deg`
has 0 negatives in 101,387 rows with min 0.0 and max 180.0 (task 146 item 5): the array
returns a half-plane MAGNITUDE and carries no left/right information at all. An unsigned
comparison would match a person at +30 deg to a sound at -30 deg -- raising the level of
the person on the WRONG SIDE, undetectably, in exactly the multi-person case the input
exists to serve. 146 item 5 gates the measurement on physical access and says in terms
"propose no patch". So the sound input is recorded blocked in results 142 and nothing
here pretends to it; `FOCUS_RAISED_REASONS` is asserted EQUAL at five names so the day
it lands goes red here.

**THE FIXTURES ARE THE SIBLING FILE'S**, imported rather than copied: one spelling of
perception's room writer, the real `SceneTask.compute`, the real process-wide
`speaking_state` and `speech_onset` writers, and `runs` rows in the engine's own shape.
`test_social_focus_raise.py`'s module docstring carries the argument for each, and the
three-key-spaces note that makes a naive fix write a level nothing matches.
"""

from __future__ import annotations

import math

import pytest
from brain.body.gaze_policy import Explore, Follow
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.candidates import Candidate

from brain import speaking_state, speech_onset
from tests.rules.test_social_focus_raise import (
    _publish,
    _wired,
    roster_entry,
    run_row,
    write_room,
)


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture(autouse=True)
def _singletons(tmp_path):
    """THIS FILE'S OWN SWAP, not the sibling's.

    A process-wide singleton a test file touches is swapped and restored by that file's
    own fixture, or the state outlives the file and fails an unrelated test in another
    order (task 110 B.5). Importing the sibling's helpers does NOT import its autouse
    fixture, and relying on it to would be exactly that fault with an import in front
    of it.
    """
    speaking_before = speaking_state.WRITER
    speaking_state.WRITER = speaking_state.SpeakingWriter()
    onset_before = speech_onset.set_writer(
        speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json")))
    yield
    speaking_state.WRITER = speaking_before
    speech_onset.set_writer(onset_before)


def want(*, target, why="q", source="curiosity", value=8.0, rung=2):
    """One of the robot's own thoughts, built by the REAL `Candidate`.

    Never a stand-in with the fields this reader happens to touch: one field added to
    `Match` raised AttributeError in seven test files and a bench harness, each carrying
    its own stub (task 112 C.13), so every double here is the real class.
    """
    return Candidate(source=source, target=target, value=value,
                     lowest_rung=rung, why=why)


# ------------------------------------------------- the amounts and their derivation


def test_THE_AMOUNTS_ARE_DERIVED_FROM_THE_BANDS_not_chosen():
    """Each amount is a consequence of a band edge, so moving an edge moves them.

    A constant nothing asserts is a number somebody will round, and these two decide
    how readily the robot's head is captured -- which is the thing Ryan has now
    complained about twice.
    """
    #: A LOOK: `FOLLOW_F / 3`, so three looks in one decay window reach follow.
    assert rows.FOCUS_LOOK_REACHES == 3
    assert rows.FOCUS_LOOK == pytest.approx(
        rows.FOCUS_FOLLOW_F / rows.FOCUS_LOOK_REACHES, abs=1e-12)
    #: **STRICTLY greater, which is the machine-checkable form of "there is margin".**
    #: The property is about repeated ADDITION, and `FOLLOW_F / 3` summed three times
    #: can land one float step BELOW the edge; at today's 0.6 it happens not to, which
    #: is luck a change to the band edge would spend in silence.
    assert rows.FOCUS_LOOK * rows.FOCUS_LOOK_REACHES > rows.FOCUS_FOLLOW_F
    #: ONE look leaves the band SILENT: a passer-by's single glance does not even start
    #: the head trailing toward them.
    assert rows.FOCUS_LOOK < rows.FOCUS_TRAILING_F
    #: TWO do not reach follow either, which is what "also influence" rather than "as
    #: much as" means in arithmetic.
    assert 2.0 * rows.FOCUS_LOOK < rows.FOCUS_FOLLOW_F

    #: A THOUGHT: half a look, and the smallest input, because it is the only one that
    #: can feed back on itself (a thought raises the level, the level affords an act,
    #: the act is a thing to have thoughts about).
    assert rows.FOCUS_OWN_THOUGHT == pytest.approx(rows.FOCUS_LOOK / 2.0, abs=1e-12)
    assert rows.FOCUS_OWN_THOUGHT < rows.FOCUS_TRAILING_F

    #: THE ADDS TABLE IS THE ONE SPELLING of which reasons add and by how much.
    assert rows.FOCUS_RAISE_ADDS == {
        rows.FOCUS_RAISED_ANSWERED_BID: rows.FOCUS_ANSWERED_BID,
        rows.FOCUS_RAISED_LOOK: rows.FOCUS_LOOK,
        rows.FOCUS_RAISED_OWN_THOUGHT: rows.FOCUS_OWN_THOUGHT,
    }
    #: And the two that SET are not in it, so the asymmetry cannot be edited away by
    #: adding a row to a dict.
    for sets in (rows.FOCUS_RAISED_ADDRESSED, rows.FOCUS_RAISED_REPLY):
        assert sets not in rows.FOCUS_RAISE_ADDS


def test_THE_SOUND_INPUT_IS_ABSENT_AND_THAT_IS_RECORDED_not_forgotten():
    """**RYAN NAMED THREE INPUTS AND THIS BUILDS TWO.** The reason is the instrument:
    `doa_deg` is a half-plane magnitude (0 negatives in 101,387 rows, min 0.0, max
    180.0; task 146 item 5), so there is no left/right information to compare against a
    person's bearing, and 146 gates the measurement on physical access and says
    "propose no patch in this brief".

    Asserted EQUAL rather than as a membership test, so the day a `sound` reason lands
    this goes red and whoever lands it reads the sentence above.
    """
    assert set(rows.FOCUS_RAISED_REASONS) == {
        rows.FOCUS_RAISED_ADDRESSED, rows.FOCUS_RAISED_REPLY,
        rows.FOCUS_RAISED_ANSWERED_BID, rows.FOCUS_RAISED_LOOK,
        rows.FOCUS_RAISED_OWN_THOUGHT,
    }
    assert "sound" not in rows.FOCUS_RAISED_REASONS
    with pytest.raises(ValueError):
        moment_mod.raise_to(0.0, "sound")


# ------------------------------------------------------- a look, through the scene


def test_A_LOOK_RAISES_THE_LEVEL_THROUGH_THE_PRODUCTION_PATH(store):
    """The scene's own `attentive` reaches the level, with no new reader of the ledger.

    Red on the pre-change tree, where `MomentTask.tick` raised only on a conversation
    state: the level stays 0.0 with the person staring at the robot.
    """
    write_room(store, roster=[roster_entry(attentive=True)])
    scene_task, task, moment, relay = _wired(store)
    scene = _publish(scene_task, store)
    assert scene["people"][0]["attentive"] is True
    assert scene["conversation"]["state"] == rows.CONVERSATION_IDLE, "no turn"

    task.tick()
    assert task.looks_raised == 1
    assert moment.focus_of("id:Ryan") == pytest.approx(rows.FOCUS_LOOK)
    #: AND THE POLICY IS STILL EXPLORE, because one look is below the follow band.
    #: This is the assertion that keeps the input from becoming a capture.
    assert isinstance(relay.policies[-1], Explore)


def test_A_HELD_LOOK_RAISES_ONCE_AND_NOT_PER_TICK(store):
    """**THE FAULT THIS CLOSES IS THE ONE THE LEVEL INVITES.** The scene publishes
    attention as a LEVEL with a duration beside it, so raising on the level would add
    `FOCUS_LOOK` every tick: a person holding one look would cross the follow band in
    three ticks and reach 1.0 in five, making a stare stronger than being spoken to.
    The edge is a DROP in `attentive_since` (or its first appearance), because the
    duration grows within an episode and resets at a new one.

    Driven over five ticks with the duration GROWING, which is what a held look
    publishes -- a fixture with a constant duration would pass under a wrong rule too,
    because an unchanged value is not an increase either.
    """
    scene_task, task, moment, _relay = _wired(store)
    for held in (0.5, 1.5, 2.5, 3.5, 4.5):
        write_room(store, roster=[roster_entry(attentive=True, present_s=held)])
        scene_task._attentive_since["id:Ryan"] = 1000.0 - held
        _publish(scene_task, store)
        task.tick()
    assert task.looks_raised == 1, "one episode, one raise"
    assert moment.focus_of("id:Ryan") == pytest.approx(rows.FOCUS_LOOK)


def test_LOOK_AWAY_LOOK_IS_TWO_RAISES(store):
    """Two episodes are two looks. The stamp is FORGOTTEN when the episode ends, which
    is what makes the second look an edge rather than a continuation."""
    scene_task, task, moment, _relay = _wired(store)

    write_room(store, roster=[roster_entry(attentive=True)])
    scene_task._attentive_since["id:Ryan"] = 999.0
    _publish(scene_task, store)
    task.tick()
    assert task.looks_raised == 1

    #: Away: the episode ends and the cursor is dropped.
    write_room(store, roster=[roster_entry(attentive=False)])
    _publish(scene_task, store)
    task.tick()
    assert task.looks_raised == 1
    assert "id:Ryan" not in task._attentive_seen

    #: And back: a NEW episode, whose duration starts over.
    write_room(store, roster=[roster_entry(attentive=True)])
    scene_task._attentive_since["id:Ryan"] = 999.5
    _publish(scene_task, store)
    task.tick()
    assert task.looks_raised == 2
    assert moment.focus_of("id:Ryan") == pytest.approx(2.0 * rows.FOCUS_LOOK)


def test_THREE_LOOKS_REACH_THE_FOLLOW_BAND_AND_RENDER_FOLLOW(store):
    """His "noticing attention from a person" at full strength: somebody who keeps
    looking gets the head, and it takes three looks rather than one."""
    scene_task, task, moment, relay = _wired(store)
    for i in range(rows.FOCUS_LOOK_REACHES):
        write_room(store, roster=[roster_entry(attentive=False)])
        _publish(scene_task, store)
        task.tick()
        write_room(store, roster=[roster_entry(attentive=True)])
        scene_task._attentive_since["id:Ryan"] = 1000.0 - (0.5 + i)
        _publish(scene_task, store)
        task.tick()
    assert task.looks_raised == rows.FOCUS_LOOK_REACHES
    who, level = moment.best_focus(["id:Ryan"])
    assert who == "id:Ryan" and level >= rows.FOCUS_FOLLOW_F
    assert isinstance(relay.policies[-1], Follow)
    assert relay.policies[-1].who == "id:Ryan"


def test_AN_ABSENT_PERSON_AND_AN_UNSTAMPED_LOOK_RAISE_NOTHING(store):
    """Two refusals, each for its own reason.

    A key not in `present` cannot be looked at: a stale scene row must not raise the
    level of somebody who has gone. And `attentive_since` of `None` means "the scene
    did not say", which is not zero seconds and is not an edge -- the null-is-not-zero
    rule the scene's own builder states for `absence_before_s`.
    """
    scene_task, task, moment, _relay = _wired(store)

    #: Attentive, stamped, but NOT present: the roster is empty, so `present` is empty.
    write_room(store, roster=[])
    _publish(scene_task, store)
    task._raise_for_looks([{"who": "id:Ghost", "attentive": True,
                            "attentive_since": 1.0}], present=[])
    assert task.looks_raised == 0
    assert moment.focus_of("id:Ghost") == 0.0

    #: Present and attentive, but the scene did not say since when.
    task._raise_for_looks([{"who": "id:Ryan", "attentive": True,
                            "attentive_since": None}], present=["id:Ryan"])
    assert task.looks_raised == 0
    assert moment.focus_of("id:Ryan") == 0.0

    #: And a non-numeric duration is skipped rather than crashing a tick.
    task._raise_for_looks([{"who": "id:Ryan", "attentive": True,
                            "attentive_since": "soon"}], present=["id:Ryan"])
    assert task.looks_raised == 0


# --------------------------------------------- the robot's own thoughts, and lag


def test_A_THOUGHT_ABOUT_A_PRESENT_PERSON_RAISES_THE_LEVEL(store):
    """His third input: "or it's own thoughts about a present person". A drained
    candidate IS one of the robot's own thoughts, and the ones aimed at somebody in the
    room are the ones he means."""
    scene_task, task, moment, _relay = _wired(store)
    write_room(store, roster=[roster_entry(attentive=False)])
    _publish(scene_task, store)

    assert task._raise_for_thoughts(
        queued_and_fresh=[want(target="id:Ryan")], present=["id:Ryan"]) == 1
    assert task.thoughts_raised == 1
    assert moment.focus_of("id:Ryan") == pytest.approx(rows.FOCUS_OWN_THOUGHT)


def test_ONE_RAISE_PER_PERSON_AND_WANT_however_many_ticks_reoffer_it(store):
    """A candidate sits in the held queue and is re-offered on EVERY tick until it acts
    or expires, so one raise per offer would ramp a single standing thought to 1.0 in
    ten ticks and make the robot's own agenda louder than being spoken to. Keyed as the
    gate's `_acted` is, for the same reason.

    AND A DIFFERENT WANT ABOUT THE SAME PERSON IS A SECOND RAISE: the key is the pair,
    not the person, so the robot thinking two things about somebody counts twice.
    """
    scene_task, task, moment, _relay = _wired(store)
    write_room(store, roster=[roster_entry(attentive=False)])
    _publish(scene_task, store)

    one = want(target="id:Ryan", why="who-is-ryan")
    for _ in range(10):
        task._raise_for_thoughts(queued_and_fresh=[one], present=["id:Ryan"])
    assert task.thoughts_raised == 1
    assert moment.focus_of("id:Ryan") == pytest.approx(rows.FOCUS_OWN_THOUGHT)

    task._raise_for_thoughts(
        queued_and_fresh=[want(target="id:Ryan", why="what-does-he-want")],
        present=["id:Ryan"])
    assert task.thoughts_raised == 2
    assert moment.focus_of("id:Ryan") == pytest.approx(2.0 * rows.FOCUS_OWN_THOUGHT)


def test_AN_UNTARGETED_WANT_AND_A_NAME_INSTEAD_OF_A_KEY_RAISE_NOTHING(store):
    """**THE MEMBERSHIP TEST IS THE WHOLE SAFETY PROPERTY.** A candidate's `target` is a
    roster key where its producer resolved one (`rituals.py:569` through
    `people.roster_key_for`; curiosity takes it off the scene's `who`) and `None` for
    the untargeted. A producer that stored a NAME matches nothing here, so the failure
    mode is a MISSED raise and never a raise on the wrong person -- the only acceptable
    direction, because inventing `"id:" + slug` is the join this repo has paid for
    twice (eleven invented keys; a suffix join that read 0 of 521 rows).

    THE FIXTURES ARE THE THREE SHAPES A TARGET REALLY TAKES, not one: `None`, the bare
    name, and a key for somebody who has left.
    """
    scene_task, task, moment, _relay = _wired(store)
    write_room(store, roster=[roster_entry(attentive=False)])
    _publish(scene_task, store)

    for target in (None, "Ryan", "ryan", "id:Someone-Else"):
        assert task._raise_for_thoughts(
            queued_and_fresh=[want(target=target, why=str(target))],
            present=["id:Ryan"]) == 0
    assert task.thoughts_raised == 0
    assert moment.focus_of("id:Ryan") == 0.0


def test_THE_THOUGHT_RAISE_LANDS_IN_THE_TICK_AND_ITS_LAG_IS_ONE_TICK(store):
    """**THE COST IS NAMED RATHER THAN HIDDEN.** The drain happens inside `_initiate`,
    which runs AFTER `Moment.tick` has rendered this tick's policy, so a thought's
    raise reaches the policy on the NEXT tick. Acceptable on the weakest of the inputs
    and the one that is about the robot rather than the room; moving the drain above the
    tick would disturb the migrations-then-raise-then-tick order Part 0 established.

    Driven through `tick()` with a real curiosity row, so the lag is a measured property
    of the production path and not a claim in a comment.
    """
    scene_task, task, moment, _relay = _wired(store)
    write_room(store, roster=[roster_entry(attentive=False)])
    _publish(scene_task, store)
    #: A curiosity about the one present person: `curiosity.candidates` takes the
    #: target off the scene when exactly one person is there.
    store.set("state", "curiosity.who-is-ryan", {"json": {
        "question": "who is ryan, really?", "salience": 1.0, "status": "open",
        "kind": "observe", "asked_count": 0,
        "created": "2026-10-05T06:00:00.000Z",
        "last_raised": "2026-10-05T06:00:00.000Z"}}, writer="mind.residents")

    #: An opening is needed for the gate to be asked at all, and the gate must exist
    #: for `_initiate` to drain -- the drain is inside the gate's own guard.
    task._gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0,
                                 wall=lambda: 1_760_000_000.0, rng=None)
    store.append("ledger", {"source": rows.SOURCE, "json": scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="test", window_s=5.0,
        who="id:Ryan", ts="2026-10-05T06:00:00.000Z")}, writer="test")

    before = task.thoughts_raised
    task.tick()
    assert task.thoughts_raised > before, "the drain raised for a present target"
    #: THE LEVEL IS NOW SET, and the row this tick published was written BEFORE it --
    #: which is the lag, asserted rather than described.
    assert moment.focus_of("id:Ryan") >= rows.FOCUS_OWN_THOUGHT
    published = store.get("state", rows.MOMENT_STATE)["json"]
    assert published["focus"] == [], "the policy this tick saw no thought yet"

    #: The NEXT tick sees it.
    _publish(scene_task, store)
    task.tick()
    published = store.get("state", rows.MOMENT_STATE)["json"]
    assert [e["who"] for e in published["focus"]] == ["id:Ryan"]
    assert published["focus"][0]["raised_by"] == rows.FOCUS_RAISED_OWN_THOUGHT


# ------------------------------------------- the sequence the brief asks for


def test_A_TURN_THEN_FOUR_MINUTES_STILL_FOLLOWS_SIX_TRAILS_AND_A_LOOK_RETURNS(store):
    """**THE BRIEF'S OWN SEQUENCE, WITH ITS MIDDLE LINE CORRECTED AGAINST THE DESIGN.**

    Brief 142 asks for: a turn, then 4 min still following; **"6 min of nothing:
    explore"**; a look at minute 6 raises it back. The middle line is wrong, and it is
    wrong against the constant the SAME brief's Part 1 derived. At six minutes the level
    is `0.5 ** (360 / 407.07)` = 0.542, which is the TRAILING band, and design 3.1
    renders trailing as "`follow`, with a look aside every 6-12 s" -- still Follow
    (`render`'s own fourth arm). Explore arrives when `F` crosses
    `FOCUS_TRAILING_F` = 0.25, at **814 s, about 13.6 minutes**, which `rows.py`'s own
    half-life comment states in those words.

    So this drives FOUR stages rather than three and asserts the design's: follow,
    still follow with glances, THEN the room. Writing the brief's version would have
    been a test that disagreed with the constant beside it and a results file that
    recorded his five minutes as thirteen.

    Every wait is DERIVED, never typed: 300 s is `FOCUS_FOLLOW_CROSS_S` and the marks
    are fractions of it, so moving his five minutes moves the test with it. A typed 240
    would pass today and silently stop testing his ask the first time it changed.
    """
    now = [1000.0]
    write_room(store, roster=[roster_entry(attentive=False)])
    scene_task, task, moment, relay = _wired(store, clock=lambda: now[0])

    #: HIS TURN.
    run_row(store, state="STREAMING")
    _publish(scene_task, store)
    task.tick()
    assert moment.focus_of("id:Ryan") == 1.0
    assert isinstance(relay.policies[-1], Follow)

    #: FOUR MINUTES of silence: 240 s is 0.8 of his crossing, so still following.
    run_row(store, run_id="r1", state="FINAL")
    now[0] += 0.8 * rows.FOCUS_FOLLOW_CROSS_S
    _publish(scene_task, store)
    task.tick()
    level = moment.focus_of("id:Ryan")
    assert level >= rows.FOCUS_FOLLOW_F, level
    assert isinstance(relay.policies[-1], Follow)

    #: SIX MINUTES: past his crossing, so out of the ENGAGED openness -- and STILL
    #: Follow, because the trailing band is "follow, with a look aside every 6-12 s".
    now[0] += 0.4 * rows.FOCUS_FOLLOW_CROSS_S
    _publish(scene_task, store)
    task.tick()
    trailing = moment.focus_of("id:Ryan")
    assert rows.FOCUS_TRAILING_F <= trailing < rows.FOCUS_FOLLOW_F, trailing
    assert moment_mod.band(trailing) == rows.FOCUS_BAND_TRAILING
    assert moment.openness == rows.OPENNESS_AVAILABLE, "no longer engaged"
    assert isinstance(relay.policies[-1], Follow), "trailing still follows"

    #: AND THE ROOM COMES BACK only below `FOCUS_TRAILING_F`. The instant is derived
    #: from the half-life rather than typed: 1.0 decays to 0.25 at
    #: `HALF_LIFE * log2(1 / 0.25)`, which is 814 s, and a margin past it so the
    #: assertion is not about the boundary tick.
    silent_at = rows.FOCUS_HALF_LIFE_S * math.log2(1.0 / rows.FOCUS_TRAILING_F)
    assert silent_at == pytest.approx(814.1, abs=0.5), silent_at
    now[0] = 1000.0 + silent_at + 5.0
    _publish(scene_task, store)
    task.tick()
    assert moment_mod.band(moment.focus_of("id:Ryan")) == rows.FOCUS_BAND_SILENT
    assert isinstance(relay.policies[-1], Explore)
    #: BACK TO MINUTE SIX for his last line, because that is the instant he named and
    #: the point is that a look lands on a TRAILING level rather than a dead one.
    now[0] = 1000.0 + 1.2 * rows.FOCUS_FOLLOW_CROSS_S

    #: AND A LOOK AT MINUTE SIX RAISES IT BACK -- which before 142 Part 2 it could not,
    #: because a look was not an input at all.
    raised_from = moment.focus_of("id:Ryan")
    write_room(store, roster=[roster_entry(attentive=True)])
    scene_task._attentive_since["id:Ryan"] = now[0] - 0.5
    _publish(scene_task, store)
    task.tick()
    assert task.looks_raised == 1
    assert moment.focus_of("id:Ryan") == pytest.approx(raised_from + rows.FOCUS_LOOK,
                                                       abs=1e-6)


def test_THE_CENSUS_SAYS_WHICH_INPUT_DID_THE_WORK(store):
    """`looks_raised` 0 with people attentive is the edge detector broken, not a quiet
    room -- which is exactly the reading 142 Part 0 did not have when `focus_raised` was
    structurally 0 and nobody could tell that from nobody looking."""
    scene_task, task, _moment, _relay = _wired(store)
    write_room(store, roster=[roster_entry(attentive=True)])
    scene_task._attentive_since["id:Ryan"] = 999.0
    _publish(scene_task, store)
    task.tick()
    got = task.describe()
    assert got["looks_raised"] == 1
    assert got["thoughts_raised"] == 0
    assert got["focus_raised"] >= got["looks_raised"] + got["thoughts_raised"]
