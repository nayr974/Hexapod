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


def window_slack() -> float:
    """What `FOCUS_LOOK_FULL` loses to decay across the ramp window. TASK 227.

    **THE TOLERANCE EVERY RAMP ARM USES, DERIVED AND NOT PICKED.** The credit for one
    episode is a TOTAL on the hold paid in pieces as the hold grows, so a level read at
    the end of a saturating hold is the total minus whatever the earliest pieces decayed
    while the later ones were still arriving. The bound is the whole credit decayed
    across the window, 0.003 at today's constants -- three orders of magnitude below a
    per-tick rate's error and nine above a float step, so an arm with this tolerance
    still fails under a wrong rule.
    """
    return rows.FOCUS_LOOK_FULL * (1.0 - math.pow(
        0.5, (rows.FOCUS_LOOK_FULL_S - rows.FOCUS_LOOK_FLOOR_S)
        / rows.FOCUS_HALF_LIFE_S))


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
    #: **A LOOK IS A RAMP ON THE HELD DURATION SINCE TASK 227** (RYAN-DECISIONS 93),
    #: and its two numbers are these. `FOCUS_LOOK` and `FOCUS_LOOK_REACHES` are gone:
    #: the amount is no longer a constant at all, so a pin on it would be a pin on a
    #: number the ramp never pays.
    #:
    #: THE FLOOR is his "about a second or two", and it is what makes a glance free.
    assert rows.FOCUS_LOOK_FLOOR_S == 2.0
    #: THE SATURATION IS DERIVED AND NOT PICKED: `ATTENTIVE_HELD_S`, the hold the
    #: scene already requires before it will call a look an OPENING. One definition
    #: of "a held look" in `rows.py`, so the two cannot drift apart.
    assert rows.FOCUS_LOOK_FULL_S == rows.ATTENTIVE_HELD_S == 5.0
    assert rows.FOCUS_LOOK_FLOOR_S < rows.FOCUS_LOOK_FULL_S, "the ramp has a span"
    #: AND IT LANDS INSIDE HIS "5 TO 10 SECONDS", at the bottom -- which is the end
    #: that has to be honoured, because the pin is that a hold ANYWHERE in that range
    #: reaches the follow band and 10 s would leave 5 s short.
    assert 5.0 <= rows.FOCUS_LOOK_FULL_S <= 10.0

    #: A FULL HELD LOOK IS WORTH THE FOLLOW BAND, which is his "might strongly
    #: increase it's rate": ONE look held past saturation gets the head. The old flat
    #: per-edge amount was a THIRD of this.
    assert rows.FOCUS_LOOK_FULL > rows.FOCUS_FOLLOW_F
    #: **AND IT IS THE EDGE CARRIED BACK ACROSS THE RAMP WINDOW, DERIVED AND NOT A
    #: TUNED MARGIN.** The credit is paid in pieces as the hold grows, so the first
    #: pieces have been decaying for up to the window's length when the last lands: a
    #: saturation credit of exactly `FOCUS_FOLLOW_F` arrives at 0.5992 and never
    #: reaches the band (measured, which is how this term got here). Written as the
    #: band edge divided by the decay across the window, so the WORST case -- every
    #: piece paid at the floor -- lands exactly on the edge.
    window = rows.FOCUS_LOOK_FULL_S - rows.FOCUS_LOOK_FLOOR_S
    assert rows.FOCUS_LOOK_FULL == pytest.approx(
        rows.FOCUS_FOLLOW_F / math.pow(0.5, window / rows.FOCUS_HALF_LIFE_S),
        abs=1e-12)
    #: 0.51 percent, so it is a correction and not a second knob: it is far below the
    #: band width and far above a float step.
    assert 1.0 < rows.FOCUS_LOOK_FULL / rows.FOCUS_FOLLOW_F < 1.01
    #: **STRICTLY greater, which is the machine-checkable form of "there is margin"**
    #: -- here for a BAND EDGE rather than for repeated addition: `band()` tests
    #: `f >= FOCUS_FOLLOW_F`, and a saturated credit EQUAL to the edge asserts a tie.
    assert moment_mod.band(moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S)) == \
        rows.FOCUS_BAND_HIGH

    #: **RYAN-DECISIONS 46'S THREE-LOOKS RULE, A FORTIORI.** `FOCUS_LOOK_REACHES = 3`
    #: carried "three looks in one decay window reach the follow band"; three HELD
    #: looks still do, because one does. Asserted as the count rather than inferred,
    #: so a future shape that weakened a single look still has to answer for 46.
    three = 0.0
    for _ in range(3):
        three = moment_mod.raise_to(
            three, rows.FOCUS_RAISED_LOOK,
            amount=moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S))
    assert three >= rows.FOCUS_FOLLOW_F
    #: AND THE OTHER HALF OF 46'S DERIVATION -- "a passer-by's single glance does not
    #: capture the head" -- moved from the COUNT to the FLOOR, and is tighter than it
    #: was: a glance earns EXACTLY ZERO where it used to earn 0.2.
    assert moment_mod.look_credit(1.0) == 0.0
    assert moment_mod.look_credit(rows.FOCUS_LOOK_FLOOR_S) == 0.0

    #: THE CURVE IS WHAT "ACCELERATE" MEANS: the rate rises with the hold, so the
    #: second half of the ramp is worth more than the first. A LINEAR ramp would make
    #: these two equal, which is the mutant this assertion exists to refuse.
    assert rows.FOCUS_LOOK_CURVE > 1.0
    mid = 0.5 * (rows.FOCUS_LOOK_FLOOR_S + rows.FOCUS_LOOK_FULL_S)
    first_half = moment_mod.look_credit(mid) - moment_mod.look_credit(
        rows.FOCUS_LOOK_FLOOR_S)
    second_half = moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S) - \
        moment_mod.look_credit(mid)
    assert second_half > 2.0 * first_half, (first_half, second_half)

    #: A THOUGHT: `FOLLOW_F / 6`, and the smallest input, because it is the only one
    #: that can feed back on itself (a thought raises the level, the level affords an
    #: act, the act is a thing to have thoughts about). Re-derived in 227 because
    #: `FOCUS_LOOK` is gone, and the number did not move: NOT half of a full HELD look,
    #: which would be 0.3 and would start the head trailing toward the robot's own
    #: thought -- the one thing this constant exists to refuse.
    assert rows.FOCUS_OWN_THOUGHT_REACHES == 6
    assert rows.FOCUS_OWN_THOUGHT == pytest.approx(
        rows.FOCUS_FOLLOW_F / rows.FOCUS_OWN_THOUGHT_REACHES, abs=1e-12)
    assert rows.FOCUS_OWN_THOUGHT * rows.FOCUS_OWN_THOUGHT_REACHES > \
        rows.FOCUS_FOLLOW_F
    assert rows.FOCUS_OWN_THOUGHT < rows.FOCUS_TRAILING_F
    assert rows.FOCUS_OWN_THOUGHT < rows.FOCUS_LOOK_FULL

    #: THE ADDS TABLE IS THE ONE SPELLING of which reasons add A FIXED AMOUNT, and
    #: `look` IS NOT IN IT any more -- its absence is the declaration that a look has
    #: no constant amount. `raise_to` therefore REFUSES a look with no amount rather
    #: than reading a default: a caller that forgot to measure the hold would
    #: otherwise be indistinguishable from a glance that earned nothing, for ever.
    assert rows.FOCUS_RAISE_ADDS == {
        rows.FOCUS_RAISED_ANSWERED_BID: rows.FOCUS_ANSWERED_BID,
        rows.FOCUS_RAISED_OWN_THOUGHT: rows.FOCUS_OWN_THOUGHT,
    }
    with pytest.raises(ValueError):
        moment_mod.raise_to(0.0, rows.FOCUS_RAISED_LOOK)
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
#
# **EVERY ARM BELOW GROWS `attentive_since` THROUGH THE SCENE'S OWN WRITER AND NEVER
# A HAND-BUILT DICT OR A HAND-SET CURSOR** (task 227's rule for these pins, and it is
# not a formality: `SceneTask.compute` stamps the episode's start itself with
# `self._attentive_since.setdefault(who, now)` and publishes `now - began`, so the
# ONLY honest way to drive a held look is to hold `attentive=True` in the roster and
# MOVE THE CLOCK. A fixture that assigned `attentive_since` would also pass under a
# rule that read the flag edge, which is the rule 227 removes.)
#
# **WHOSE CLOCK: the monotonic one the scene task, the moment and the moment task all
# share** -- `_wired(clock=lambda: now[0])` hands the same callable to all three, so
# `now[0]` IS the subject's clock and not the test process's. Each arm asserts the
# round trip: the hold the scene PUBLISHED equals the seconds the clock moved, and the
# level the moment reports at its own clock equals the level it reports at `now[0]`.


def _away(scene_task, task, store, *, who="id:Ryan"):
    """End any attentive episode. The cursor is dropped on BOTH sides.

    `SceneTask` forgets the episode's start (so the next look starts its hold at
    zero) and `MomentTask` forgets the credit (so the next look starts its credit at
    zero) -- the pair that makes look, away, look two episodes rather than one hold.
    """
    write_room(store, roster=[roster_entry(attentive=False, key=who)])
    _publish(scene_task, store)
    task.tick()
    assert who not in scene_task._attentive_since
    assert who not in task._attentive_seen


def _hold(scene_task, task, store, *, now, seconds, step=0.5, who="id:Ryan",
          watch=None):
    """One attentive episode HELD `seconds`, ticked every `step`. Returns the holds
    the scene published, newest last.

    The control is in here rather than in each caller: the first published hold must
    be 0.0 (the episode began on this tick) and the last must be `seconds` to the
    millisecond the row carries. Without those two a fixture that never grew the hold
    -- a clock that did not move, a roster rewritten under a new key, an episode the
    scene thought was still the previous one -- would report "the ramp paid nothing"
    about a look that never happened, which is the empty-instrument reading.
    """
    write_room(store, roster=[roster_entry(attentive=True, key=who)])
    began = now[0]
    held: list[float] = []
    while True:
        scene = _publish(scene_task, store)
        person, = scene["people"]
        assert person["who"] == who and person["attentive"] is True
        held.append(person["attentive_since"])
        task.tick()
        if watch is not None:
            #: Sampled AFTER the tick and at the subject's own clock, so a caller
            #: watching the level sees what this tick left and not what the previous
            #: one did.
            watch()
        if now[0] - began >= seconds - 1e-9:
            break
        now[0] = min(began + seconds, now[0] + step)
    assert held[0] == 0.0, f"the episode did not begin on this tick: {held[:3]}"
    assert held[-1] == pytest.approx(seconds, abs=0.002), (
        f"the scene published a hold of {held[-1]} where the clock moved "
        f"{seconds}: the fixture did not grow the hold, so nothing below is a "
        f"reading about the ramp. All holds: {held}")
    return held


def test_A_HELD_LOOK_RAISES_THE_LEVEL_THROUGH_THE_PRODUCTION_PATH(store):
    """The scene's own `attentive` reaches the level, with no new reader of the ledger.

    Red on the pre-142 tree, where `MomentTask.tick` raised only on a conversation
    state: the level stayed 0.0 with the person staring at the robot. **And the look
    has to be HELD since 227** -- this arm drives it to saturation and asserts the
    credit, where before 227 the mere EDGE was the whole input.
    """
    now = [1000.0]
    write_room(store, roster=[roster_entry(attentive=False)])
    scene_task, task, moment, relay = _wired(store, clock=lambda: now[0])
    scene = _publish(scene_task, store)
    assert scene["conversation"]["state"] == rows.CONVERSATION_IDLE, "no turn"

    _hold(scene_task, task, store, now=now, seconds=rows.FOCUS_LOOK_FULL_S)
    assert task.looks_raised > 0
    assert moment.focus_of("id:Ryan") == pytest.approx(
        moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S), abs=window_slack())
    assert moment.focus_of("id:Ryan") >= rows.FOCUS_FOLLOW_F
    #: THE ROUND TRIP ON THE SUBJECT'S CLOCK: the level the moment reports from its
    #: own clock is the level it reports at `now[0]`, so the decay above was measured
    #: in the clock this test moved and not in the test process's.
    assert moment.focus_of("id:Ryan") == moment.focus_of("id:Ryan", now[0])
    #: AND A FULL HELD LOOK GETS THE HEAD, which is RYAN-DECISIONS 93's "prolonged
    #: looking for 5-10 seconds might strongly increase it's rate".
    assert isinstance(relay.policies[-1], Follow)
    assert relay.policies[-1].who == "id:Ryan"


# ----------------------------------------- 227's three pins on the ramp's properties


def test_PIN_1_A_ONE_SECOND_GLANCE_LEAVES_THE_BAND_SILENT(store):
    """**RYAN-DECISIONS 93: "A brief glance should barely register."**

    WHAT MAKES THIS FAIL: on the pre-227 tree the episode EDGE adds a flat
    `FOCUS_LOOK` 0.2 whatever the hold, so a one-second glance leaves the level at
    0.2 and `focus_of` is not 0.0. It fails for the same reason on any ramp whose
    floor pays a fraction rather than nothing.

    Driven at a 0.25 s step so the glance is SAMPLED four times and still earns
    nothing: a floor that is only true between ticks is the loop period deciding the
    focus, which is the "a rate over an edge-driven writer" fault.
    """
    now = [1000.0]
    scene_task, task, moment, relay = _wired(store, clock=lambda: now[0])
    held = _hold(scene_task, task, store, now=now, seconds=1.0, step=0.25)
    assert len(held) >= 4, held
    assert max(held) == pytest.approx(1.0, abs=0.002)
    assert max(held) < rows.FOCUS_LOOK_FLOOR_S, "precondition: under the floor"

    assert moment.focus_of("id:Ryan") == 0.0, (
        f"a {max(held)} s glance earned "
        f"{moment.focus_of('id:Ryan')} -- it must earn nothing")
    assert moment_mod.band(moment.focus_of("id:Ryan")) == rows.FOCUS_BAND_SILENT
    assert task.looks_raised == 0, "no tick paid anything"
    assert isinstance(relay.policies[-1], Explore)


def test_PIN_2_FIVE_TO_TEN_SECONDS_HELD_REACHES_THE_FOLLOW_BAND(store):
    """**RYAN-DECISIONS 93: "Prolonged looking for 5-10 seconds might strongly
    increase it's rate."** The whole range, not one point in it.

    WHAT MAKES THIS FAIL: on the pre-227 tree one episode is worth 0.2, a THIRD of
    the follow band, so no single hold of any length reaches it -- the level lands in
    the SILENT band and `band()` says so. It also fails on a ramp that saturates at
    ten seconds rather than five, because the 5 s arm would be four fifths short.

    Each hold is a FRESH episode (`_away` between them), so this is five independent
    looks and not one look sampled five times.
    """
    now = [1000.0]
    scene_task, task, moment, relay = _wired(store, clock=lambda: now[0])
    for seconds in (5.0, 6.0, 7.5, 9.0, 10.0):
        _away(scene_task, task, store)
        #: A clean start: the previous look's level is taken away, so each arm is
        #: measured from zero rather than from what the one before it left.
        moment._focus.pop("id:Ryan", None)
        assert moment.focus_of("id:Ryan") == 0.0
        reached: list[float] = []
        #: Bound explicitly rather than closed over the loop variable: a lambda that
        #: captured `reached` by name would read whichever list the LAST iteration
        #: bound, which is B023 and a sampler watching the wrong arm.
        def _watch(into: list[float] = reached) -> None:
            into.append(moment.focus_of("id:Ryan"))

        held = _hold(scene_task, task, store, now=now, seconds=seconds,
                     watch=_watch)
        #: **"REACHES" IS AN EVENT AND NOT A STEADY STATE**, and that is the design's
        #: and not a weakening: `F` decays at every instant (407 s half-life), so a
        #: level that entered the follow band at saturation is a few thousandths below
        #: the edge five seconds later. The question his ruling asks is whether a 5 to
        #: 10 s hold GETS there, so the whole hold is watched and the crossing
        #: asserted -- with the instant it happened named, which a read of the last
        #: tick alone could not report.
        peak = max(reached)
        assert len(held) == len(reached), (len(held), len(reached))
        crossed = [h for h, f in zip(held, reached, strict=True)
                   if f >= rows.FOCUS_FOLLOW_F]
        assert moment_mod.band(peak) == rows.FOCUS_BAND_HIGH, (
            f"a look held {max(held)} s peaked at {peak} "
            f"(band {moment_mod.band(peak)}), never reaching the follow band "
            f"{rows.FOCUS_FOLLOW_F}. Levels by hold: "
            f"{list(zip(held, [round(f, 4) for f in reached], strict=True))}")
        assert crossed, "nothing to report the crossing instant from"
        assert crossed[0] == pytest.approx(rows.FOCUS_LOOK_FULL_S, abs=0.6), (
            f"the band was reached at a hold of {crossed[0]} s, which is not "
            f"saturation ({rows.FOCUS_LOOK_FULL_S} s)")
        #: AND THE HEAD IS ON HIM AT THE END OF THE HOLD, whichever band the level
        #: has drifted into: `render`'s trailing arm follows too, which is what makes
        #: the crossing above the thing worth asserting rather than the last tick.
        assert isinstance(relay.policies[-1], Follow)
        assert relay.policies[-1].who == "id:Ryan"
        #: THE ROUND TRIP, per arm: the decay these readings are in is the clock this
        #: loop moved, not the test process's.
        assert reached[-1] == moment.focus_of("id:Ryan", now[0])


def test_PIN_3_SIXTY_SECONDS_HELD_DOES_NOT_EXCEED_1_AND_SATURATES(store):
    """**"saturating rather than climbing"** -- and the bound is the EPISODE'S, not
    the clamp's.

    WHAT MAKES THIS FAIL: a ramp applied per tick WITHOUT a per-episode total pays
    something on every tick of a held stare, so a minute at 0.5 s steps pays 120
    times and lands at 1.0 -- the clamp alone would hide that, which is why the
    assertion is on `FOCUS_LOOK_FULL` and on `looks_raised` STOPPING, and `1.0` is
    only the last of the three. Pre-227 this arm passes trivially (one edge, 0.2),
    so it is the pins above that carry the change and this one that bounds it.
    """
    now = [1000.0]
    scene_task, task, moment, _relay = _wired(store, clock=lambda: now[0])
    step = 0.5
    held = _hold(scene_task, task, store, now=now, seconds=60.0, step=step)
    assert max(held) == pytest.approx(60.0, abs=0.002)

    #: **THE CLOSED COUNT, with its denominator.** A tick can only pay while the hold
    #: is INSIDE the ramp window, so the ticks that may have paid are exactly those
    #: whose published hold is past the floor and at or before saturation -- six of the
    #: 121 this hold published. Derived from the holds the fixture actually published
    #: rather than typed, and asserted EQUAL: one extra payment is a tick past
    #: saturation that paid, which is the unbounded-ramp fault, and one fewer is the
    #: ramp failing to pay inside its own window.
    window_ticks = [h for h in held
                    if rows.FOCUS_LOOK_FLOOR_S < h <= rows.FOCUS_LOOK_FULL_S]
    assert len(window_ticks) >= 4, (len(window_ticks), held[:20])
    assert len(held) > 100, f"only {len(held)} ticks: the minute was not driven"
    assert task.looks_raised == len(window_ticks), (
        f"{task.looks_raised} ticks paid against {len(window_ticks)} inside the "
        f"ramp window of {len(held)} ticks over the minute: the episode's credit is "
        f"not bounded, only clamped")

    level = moment.focus_of("id:Ryan")
    assert level <= 1.0
    #: AND IT IS THE SATURATED CREDIT, DECAYED -- not 1.0 shaved by the clamp. The
    #: bound is TWO-SIDED and both ends are the ramp window's: the credit cannot have
    #: been paid earlier than the floor nor later than saturation, so the level now is
    #: between those two decays of `FOCUS_LOOK_FULL`. A per-tick rate over a minute
    #: would be far above the upper bound (it would be the clamp).
    oldest = moment_mod.decay(rows.FOCUS_LOOK_FULL, 60.0 - rows.FOCUS_LOOK_FLOOR_S)
    newest = moment_mod.decay(rows.FOCUS_LOOK_FULL, 60.0 - rows.FOCUS_LOOK_FULL_S)
    assert oldest <= level <= newest, (level, oldest, newest)
    assert level < rows.FOCUS_LOOK_FULL, "a minute of staring climbed"
    #: THE ROUND TRIP on the subject's clock.
    assert level == moment.focus_of("id:Ryan", now[0])


# ------------------------------------ 227's cadence arm: the one that is RED today


def test_THE_FLAGS_OWN_CADENCE_NO_LONGER_PINS_THE_HEAD(store):
    """**THE ARM THE 211-TEST SUITE DID NOT HAVE, and the one Ryan's complaint is
    about.** His words, 2026-10-18 22:2xZ, verbatim: "then the tuning is wrong, I've
    barely looked directly at it and it's done nothing at all except stare directly at
    me for 45 minutes".

    N = 7 attentive episodes at a 99.05 s cadence over 595 s -- ten minutes -- each a
    SHORT hold of 1.0 s, under `FOCUS_LOOK_FLOOR_S`; then silence; then the level
    asserted at or below `FOCUS_FOLLOW_F` 150 s after the last one, which is inside the
    300 s the brief asks for.

    **WHICH CUT OF "THE LIVE CADENCE" THIS IS, AND WHY IT IS NOT 46 s.** Brief 227's
    text says "the live median gap between episodes is 46.1 s", and that figure DOES NOT
    REPRODUCE: measuring the same 31 episodes over the same window from
    `person.attentive_flip.prior_s` gives four different cuts -- away gaps median 23.47 s
    (mean 52.25), episode START-TO-START median 64.64 s and mean 99.05 s, any-edge-to-
    next-edge median 22.55 s, and 16.23 s for the sibling cut the brief's "2 of 26 gaps
    over 238 s" came from. None is 46.1 s (gx10-1's own correction, 2026-10-19). The
    quantity an equilibrium argument about `F` needs is HOW OFTEN A RAISE ARRIVES, which
    is episode START-TO-START and nothing else: a raise is paid per episode, so the away
    gap and the any-edge gap both count instants at which nothing is paid.

    Of the two start-to-start cuts this arm takes the SPARSEST, the mean 99.05 s -- the
    figure brief 227 relayed as "one episode per 98 s", the one of its two that does
    reproduce. Sparsest because it is the cadence least favourable to this arm being
    red: if the defect is visible at one episode per 99 s it is visible at one per 64.64
    s and at one per 46 s too, and the margins below are stated at all three.

    **WHAT MAKES IT FAIL, and the pre-change arithmetic, SIMULATED AND NOT ASSUMED**
    (clamping at 1.0 makes the closed-form equilibrium an over-estimate, so the fixed
    point is not the number to argue from). Each episode EDGE used to add 0.2 whatever
    its hold, so seven of them at 99.05 s leave `F` at 0.8929 -- not the 1.0 the
    equilibrium 0.2 / (1 - 0.5 ** (99.05 / 407.07)) = 1.289 would suggest -- and 150 s
    later it is 0.6916, ABOVE the follow edge. At the denser cuts it is 0.7746 at both
    64.64 s and 46 s, because `F` saturates. **AND THE READ INSTANT MATTERS AT THE
    SPARSEST CUT**: at 0.8 of the crossing (240 s) the pre-change level is 0.5934 and
    this arm would be GREEN ON THE DEFECT -- so the read is at HALF the crossing, where
    every cut is red, and that is a property of the arm worth knowing rather than a
    number tuned until it passed.

    Nothing in the suite asserted anything about the ARRIVAL RATE of episodes, which is
    what decides whether Follow ever releases, and that is why 211 green tests sat over
    the defect.

    **WHAT THIS ARM DOES NOT CLAIM.** It is about the flag's sub-floor flapping, which
    is the class the ramp kills outright. It is NOT a claim that the head releases
    against his real attention: 24 of his 31 measured episodes are held past five
    seconds and each of those now earns `FOCUS_LOOK_FULL` 0.603 where it used to earn
    0.2, so the mean credit per episode RISES from 0.200 to 0.469 and against THAT
    population the equilibrium is 3.02 at 99.05 s -- clamped at 1.000, no release, worse
    than before, not better. Results 227 carries the table; RYAN-DECISIONS 95 holds the
    three knobs that would release it, and 227 turns none of them.
    """
    #: THE CADENCE AND ITS CUT, named in the code and not only in the prose above.
    CADENCE_S, GLANCE_S = 99.05, 1.0
    assert GLANCE_S < rows.FOCUS_LOOK_FLOOR_S, "precondition: a sub-floor glance"
    #: Ten minutes of STARTS at that cadence, derived rather than typed, so the cut
    #: moving moves N with it.
    N = 1 + int(600.0 // CADENCE_S)
    assert N == 7, N
    now = [1000.0]
    scene_task, task, moment, relay = _wired(store, clock=lambda: now[0])

    began = now[0]
    episodes: list[float] = []
    for i in range(N):
        _away(scene_task, task, store)
        held = _hold(scene_task, task, store, now=now, seconds=GLANCE_S, step=0.5)
        episodes.append(max(held))
        if i < N - 1:
            now[0] += CADENCE_S - GLANCE_S
    last_at = now[0]
    #: THE FIXTURE'S OWN DENOMINATOR, printed in the failure rather than assumed: N
    #: episodes really happened, each really reached the glance length, and they
    #: really spanned ten minutes of the subject's clock.
    assert len(episodes) == N and all(
        h == pytest.approx(GLANCE_S, abs=0.002) for h in episodes), episodes
    span = last_at - began
    assert span == pytest.approx((N - 1) * CADENCE_S + GLANCE_S, abs=0.01), span
    assert 590.0 <= span <= 610.0, f"the arm spanned {span} s, not ten minutes"

    #: THEN SILENCE, and the read inside 300 s of the last episode. HALF the crossing,
    #: derived from the constant: at 0.8 of it the pre-change level is 0.5934 and this
    #: arm would pass over the defect (see the docstring).
    _away(scene_task, task, store)
    read_at = 0.5 * rows.FOCUS_FOLLOW_CROSS_S
    assert read_at < rows.FOCUS_FOLLOW_CROSS_S
    now[0] = last_at + read_at
    #: THE ROUND TRIP TO THE SUBJECT'S `now + d`, asserted and not assumed: the
    #: clock the moment decays against is the one this test moved.
    assert now[0] == pytest.approx(last_at + read_at)
    _publish(scene_task, store)
    task.tick()
    level = moment.focus_of("id:Ryan")
    assert level == moment.focus_of("id:Ryan", now[0])

    assert level <= rows.FOCUS_FOLLOW_F, (
        f"{N} glances of {GLANCE_S} s at a {CADENCE_S} s cadence left F={level:.4f} "
        f"{read_at} s later, above the follow edge {rows.FOCUS_FOLLOW_F}: the "
        f"flag's own flapping is still pinning the head")
    #: AND THE STRONGER FORM, which is what the floor actually buys: not one of the
    #: seven paid anything at all, so the level is not merely below the edge, it
    #: is zero and the head is in the ROOM policy rather than trailing on him.
    assert task.looks_raised == 0, "a sub-floor glance paid"
    assert level == 0.0
    assert moment_mod.band(level) == rows.FOCUS_BAND_SILENT
    assert isinstance(relay.policies[-1], Explore)


# ---------------------------------------------- the episode boundary, still an edge


def test_A_HELD_LOOK_IS_ONE_EPISODE_AND_ITS_CREDIT_IS_BOUNDED(store):
    """**THE FAULT THIS CLOSES IS THE ONE THE LEVEL INVITES.** The scene publishes
    attention as a LEVEL with a duration beside it, so paying a flat amount every tick
    would make a person holding one look cross the follow band in three ticks and reach
    1.0 in five -- a stare stronger than being spoken to. 227 pays the HOLD, so the
    bound is no longer "once per episode" but "once per episode's TOTAL", and this arm
    is what says the second is as tight as the first was.

    Driven over a hold at two step sizes, which is the discriminating fixture: a
    per-tick rate would leave the 0.25 s run at twice the level of the 1.0 s run, and
    a TOTAL on the hold leaves them equal. A single step size would pass under both.
    """
    now = [1000.0]
    scene_task, task, moment, _relay = _wired(store, clock=lambda: now[0])
    levels = []
    for step in (1.0, 0.25):
        _away(scene_task, task, store)
        moment._focus.pop("id:Ryan", None)
        before = task.looks_raised
        _hold(scene_task, task, store, now=now,
              seconds=rows.FOCUS_LOOK_FULL_S, step=step)
        levels.append((step, task.looks_raised - before,
                       moment.focus_of("id:Ryan")))
    (_s1, paid1, level1), (_s2, paid2, level2) = levels
    assert paid2 > paid1, f"the finer run did not sample more often: {levels}"
    #: **THE TOLERANCE IS DERIVED AND IT IS THE WINDOW'S OWN DECAY**, not a round
    #: number: the two runs pay the same TOTAL at different instants inside the ramp
    #: window, so they can differ by at most what `FOCUS_LOOK_FULL` loses across that
    #: window -- 0.003 at a 407 s half-life. A per-tick RATE would differ by a factor
    #: of four here (four times the ticks), which is three orders of magnitude more.
    slack = window_slack()
    assert slack < 0.004, slack
    assert level1 == pytest.approx(level2, abs=slack), (
        f"the loop period changed the level by more than the window's own decay "
        f"({slack:.5f}): {levels} -- the credit is being paid as a rate per tick "
        f"and not as a total on the hold")
    assert abs(level1 - moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S)) <= slack


def test_LOOK_AWAY_LOOK_IS_TWO_EPISODES_AND_TWO_CREDITS(store):
    """Two episodes are two looks. The credit is FORGOTTEN when the episode ends,
    which is what makes the second look earn its own ramp rather than continuing the
    first one's -- and what makes a man who looks twice reach further than one who
    looks once for the same total time."""
    now = [1000.0]
    scene_task, task, moment, _relay = _wired(store, clock=lambda: now[0])

    _hold(scene_task, task, store, now=now, seconds=rows.FOCUS_LOOK_FULL_S)
    one = moment.focus_of("id:Ryan")
    assert one == pytest.approx(moment_mod.look_credit(rows.FOCUS_LOOK_FULL_S),
                                abs=window_slack())

    _away(scene_task, task, store)
    _hold(scene_task, task, store, now=now, seconds=rows.FOCUS_LOOK_FULL_S)
    #: Two full held looks: clamped at 1.0, where one landed on the follow edge.
    assert moment.focus_of("id:Ryan") > one
    assert moment.focus_of("id:Ryan") == pytest.approx(1.0, abs=1e-9)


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
    #: **AND IT IS A HELD LOOK SINCE 227**: the scene's hold is grown by the clock
    #: through the scene's own writer, and the amount is `look_credit` on it. A 0.5 s
    #: glance -- which is what this arm drove before 227 -- now earns nothing, which
    #: is RYAN-DECISIONS 93 and not a regression.
    raised_from = moment.focus_of("id:Ryan")
    paid_before = task.looks_raised
    _hold(scene_task, task, store, now=now, seconds=rows.FOCUS_LOOK_FULL_S)
    assert task.looks_raised > paid_before
    #: Decayed over the hold itself, which is why the comparison is against the
    #: decayed base and not against the raw level from before it.
    #: **ANCHORED ON A BAND CONSTANT AND NOT ON `look_credit`, which is the function
    #: under test.** The first version of this line computed its expectation from
    #: `look_credit` and so agreed with ANY amount that function returned: it passed
    #: unchanged under the pre-227 reverse-apply, where a one-second flap paid 0.2 --
    #: an assertion downstream of its own subject, caught by running the reversal.
    #: What a held look must be worth is stated against the bands instead: more than
    #: the whole trailing band in one episode, which the old flat 0.2 is not.
    before_the_look = moment_mod.decay(raised_from, rows.FOCUS_LOOK_FULL_S)
    paid = moment.focus_of("id:Ryan") - before_the_look
    assert paid > rows.FOCUS_TRAILING_F, (
        f"a full held look from a trailing {before_the_look:.4f} paid {paid:.4f}, "
        f"which is less than the trailing band {rows.FOCUS_TRAILING_F}")
    #: CLAMPED, and the clamp is the point of the `min`: a trailing level plus a full
    #: held look is more than 1.0, and `raise_to` is what stops it.
    slack = window_slack()
    assert moment.focus_of("id:Ryan") == pytest.approx(
        min(1.0, before_the_look + rows.FOCUS_LOOK_FULL), abs=slack)
    assert moment.focus_of("id:Ryan") == pytest.approx(1.0, abs=1e-9), "clamped"


def test_THE_CENSUS_SAYS_WHICH_INPUT_DID_THE_WORK(store):
    """`looks_raised` 0 with people attentive is the edge detector broken, not a quiet
    room -- which is exactly the reading 142 Part 0 did not have when `focus_raised` was
    structurally 0 and nobody could tell that from nobody looking."""
    now = [1000.0]
    scene_task, task, _moment, _relay = _wired(store, clock=lambda: now[0])
    _hold(scene_task, task, store, now=now, seconds=rows.FOCUS_LOOK_FULL_S)
    got = task.describe()
    assert got["looks_raised"] >= 1
    assert got["thoughts_raised"] == 0
    assert got["focus_raised"] >= got["looks_raised"] + got["thoughts_raised"]
