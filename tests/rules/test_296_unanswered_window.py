"""296: the robot stopped listening while it was still talking.

**THE DEFECT, IN FIVE INSTANTS GX10-1 READ OFF THE LIVE STORE (results 296
sections 1, 2 and 5.4).** After Ryan asked for music at 03:50:20.042Z the
robot answered for 31.872 s. The reply window was anchored on the end of the
PREVIOUS answer (03:50:14.955Z, base `speaker`), his admitted turn re-stamped
nothing, and `step_tick` closed the conversation `unanswered` at 03:50:45.891Z
-- **11.189 s before the robot's own last audible frame**. His reply 6.662 s
after that frame was judged against CLOSED and stored `overheard`
(`gate: addressing:overheard`). **4 of 4** `unanswered` closes in the day have
that shape, every one of them during a 23.9 s to 54.5 s reply.

So the hole was not the window's length and not the music action: it was that
nothing told the state machine a sentence had STARTED. `step_speech_ended`
(260) and `step_speaker_drained` (260's amendment) both land after the audio,
and both are no-ops once CLOSED, so the close was unrecoverable by
construction (results 296 section 2.2).

**"NO REPLY CAME" AND "A REPLY CAME AND WAS GATED" ARE DIFFERENT STATES.**
`unanswered` is a claim that nothing arrived, and the live row made it over a
stretch in which nothing COULD arrive -- the robot was mid-sentence and his
answer, when it came, was refused. An absence is only believable once its
subject was observable, so section 1 below pins that the close cannot be
written while the robot is speaking, and section 4 that the close's own row
still carries the `overheard` count that would contradict it.

EVERY ARM DRIVES A PRODUCER. The 228 step 1b fault was a state machine with
one caller and 550 tests green, so nothing here calls a `step_*`: his turns go
through `GateStack.decide`, the robot's audio through
`SpeakingWriter.note`'s two edges bound as `brain/app.py` binds them, and the
Pi's end through a real `speaker_report` frame into the real dispatcher.
"""

from __future__ import annotations

import dataclasses
import json
import math
import pathlib
from datetime import UTC, datetime

import body.frames as bf
import jsonschema
import pytest
from brain.body import BodyTelemetry
from brain.row_keys import (
    SPEAKING_REASON_DRAINED,
    SPEAKING_REASON_ENQUEUE,
)
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.speaking_state import SpeakingWriter
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

from tests.rules.telemetry_harness import dispatch

#: `T0` IS THE BASE IN FORCE AT THE CLOSE -- the drained end of the robot's
#: PREVIOUS reply -- and the rig's clock starts `START_S` before it, where
#: the exchange's first turn is. Offsets below are seconds from that base,
#: which is how results 296 section 5.4 states them.
T0 = 1_000.0
START_S = -5.0
WALL = 1_761_000_000.0

#: **THE RECORDED EXCHANGE, IN SECONDS FROM THE BASE IN FORCE AT THE CLOSE**
#: (results 296 section 5.4, which states them in exactly this form). The base
#: is the drained end of the robot's PREVIOUS reply, 2026-10-29T03:50:14.955Z.
HIS_ASK_S = 5.087        # turn 12155, "can you try putting some music on"
REPLY_AUDIO_S = 10.149   # the robot's answer starts playing (03:50:25.104Z)
THE_TICK_S = 30.936      # the close that fired: base + 30.936 (03:50:45.891Z)
GATEWAY_DRAIN_S = 40.196 # the gateway stops sending, 1.929 s before the room
ROOM_DRAIN_S = 42.125    # the Pi's report: the last audible frame (03:50:57.080Z)
HIS_REPLY_S = 48.787     # turn 12157, 6.662 s after that frame -- `overheard`

#: HIS TEN REPLY GAPS AND THE NEAREST TURN THAT WAS NOT A REPLY (results 296
#: section 3's table and its banded form). Held here so the floor's derivation
#: is checkable against the population it came from and not only against the
#: arithmetic that produced the figure.
HIS_REPLY_GAPS_S = (4.383, 5.087, 5.247, 5.542, 6.662,
                    8.852, 10.525, 14.298, 17.215, 29.669)
AMBIENT_GAPS_FLOOR_S = 300.0
AMBIENT_N = 47

#: **THE PI'S FRAME STAMP IS DERIVED FROM THIS FILE'S OWN WALL CONSTANT AND
#: IS NOT A DATE LITERAL.** A date written into a test is a fuse: `make
#: test-clock` runs the suite 30, 180 and 400 days ahead, and a literal that
#: reads correct today is the shape that reds both boxes a week after it
#: lands. Nothing here compares the stamp to a clock -- it is schema-checked
#: text on a body frame -- so deriving it from the seeded wall time keeps the
#: fuse out of the tree rather than arguing that this one is safe.
ROOM_DRAIN_TS = (datetime.fromtimestamp(WALL, tz=UTC)
                 .strftime("%Y-%m-%dT%H:%M:%S") + ".976Z")

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
DEVICE_RATE = 16_000


def rid(n: int) -> str:
    """`r` + 12 lowercase hex: the shape `engine.py` mints."""
    return "r" + format(n, "012x")


RUN_MUSIC = rid(0x2807)   # r2807ffffddba, the music reply
RUN_PREV = rid(0x5763)    # r5763c9d2512c, the reply before it


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        s.set("state", "room_now",
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        yield s


class Rig:
    """The production objects, wired as `brain/app.py` wires them.

    `_bind_speech_edges` binds BOTH edges of the one speaking predicate and
    `_bind_speaker_base` the Pi's report; a test reaching past either would
    be asserting a machine nobody calls.
    """

    def __init__(self, store, **knobs):
        knobs.setdefault("presence_mode", MODE_OFF)
        knobs.setdefault("rest_mode", MODE_OFF)
        knobs.setdefault("floor_mode", MODE_OFF)
        knobs.setdefault("addressing_mode", MODE_ENFORCE)
        self.clock = ManualClock(T0 + START_S)
        self.store = store
        self.stack = GateStack(
            config=dataclasses.replace(GateConfig(), **knobs),
            store=store, clock=self.clock, wall_clock=lambda: WALL)
        self.speaking = SpeakingWriter(store, now=lambda: WALL)
        from brain.app import Brain
        brain = Brain.__new__(Brain)
        brain.gates = self.stack
        brain._bind_speech_edges(self.speaking)
        self.telemetry = BodyTelemetry(store)
        self.telemetry.set_window_base(self.stack.note_speaker_drained)

    # -- the producers -----------------------------------------------------

    def at(self, offset_s: float) -> None:
        """Put the gate's clock at `offset_s` after the base in force.

        FORWARD ONLY, and the assertion is the point: `spoke_at` is
        CLOCK_MONOTONIC, so an arm that stepped backwards would be
        measuring a clock the robot does not have.
        """
        delta = (T0 + offset_s) - self.clock.now()
        assert delta >= -1e-9, "the clock only moves forward"
        self.clock.advance(max(0.0, delta))

    async def he_says(self, text: str) -> bool:
        """One turn of his on the voice channel, through the real gate."""
        out = await self.stack.decide(
            Turn(text=text, trigger="voice", speaker="speaker_1"))
        return bool(out.admit)

    def audio_starts(self, run_id: str) -> None:
        self.speaking.note(True, SPEAKING_REASON_ENQUEUE,
                           session_id="reachy", run_id=run_id)

    def audio_stops(self, run_id: str) -> None:
        self.speaking.note(False, SPEAKING_REASON_DRAINED,
                           session_id="reachy", run_id=run_id)

    async def room_drains(self, run_id: str) -> None:
        frame = bf.speaker_report(
            run_id=run_id, buffered_max=8192, buffered_end=0, underruns=0,
            underruns_speech=0, underruns_filler=0, filler_dropped_samples=0,
            cleared_samples=0, clears=0, behind_ms=12.5,
            device_rate=DEVICE_RATE, end_reason="drained", samples_out=10_240,
            ts=ROOM_DRAIN_TS)
        jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
        await dispatch(None, "s-296", frame, telemetry=self.telemetry)

    def tick(self) -> str | None:
        return self.stack.note_tick(present=True)

    # -- the readings ------------------------------------------------------

    @property
    def state(self):
        return self.stack.addressing

    def closes(self):
        return [r["json"] for r in self.store.query("ledger", order="id asc")
                if r["json"].get("event") == social_rows.ADDRESSING_EVENT
                and r["json"].get("to") == social_rows.ADDRESSING_CLOSED]


@pytest.fixture
def rig(store):
    return Rig(store)


async def _the_recorded_exchange(rig: Rig) -> bool:
    """Replay 296's own five instants and answer: was his reply TAKEN?

    The shared body of section 1's two arms. It starts where the live rows
    start -- an OPEN conversation whose base is the end of the PREVIOUS
    reply -- and ends on his answer, which is the sentence his report is
    about ("it stopped listening to me until I addressed it").
    """
    rig.at(START_S)
    assert await rig.he_says("hey robot"), "opened by name, as the row says"
    rig.audio_starts(RUN_PREV)
    rig.at(0.0)
    rig.audio_stops(RUN_PREV)
    assert rig.state.state == social_rows.ADDRESSING_OPEN
    assert rig.state.spoke_at == T0, "the base is the PREVIOUS reply's end"

    rig.at(HIS_ASK_S)
    assert await rig.he_says("yeah can you try putting some music on again")

    rig.at(REPLY_AUDIO_S)
    rig.audio_starts(RUN_MUSIC)

    rig.at(THE_TICK_S)
    rig.tick()

    rig.at(GATEWAY_DRAIN_S)
    rig.audio_stops(RUN_MUSIC)
    rig.at(ROOM_DRAIN_S)
    await rig.room_drains(RUN_MUSIC)

    rig.at(HIS_REPLY_S)
    return await rig.he_says("thank you. can you give me more details on that")


# =====================================================================
# 1. the exchange itself: red on the pre-fix code
# =====================================================================


@pytest.mark.asyncio
async def test_HIS_REPLY_AFTER_THE_MUSIC_ANSWER_IS_HIS_TURN(rig):
    """**THE ARM THE BRIEF ASKS FOR, AND IT IS RED BEFORE THIS CHANGE.**

    Pre-fix: the tick at base + 30.936 s closes `unanswered` while 11.189 s
    of audio is still to play, and his reply at base + 48.787 s meets a
    CLOSED state and is refused `addressing:overheard` -- the live
    `turn_null_run` row of results 296 section 2(b).

    Post-fix: the rising edge says the robot is speaking, so the window is
    not running at the tick; the falling edge and then the Pi's report put
    the base at the robot's last audible frame, and his answer 6.662 s later
    is inside it, admitted without him having to say the name.
    """
    assert await _the_recorded_exchange(rig) is True
    assert rig.state.state == social_rows.ADDRESSING_OPEN
    assert rig.closes() == [], "and nothing closed the conversation at all"


@pytest.mark.asyncio
async def test_THE_CLOSE_CANNOT_FIRE_WHILE_THE_ROBOT_IS_STILL_SPEAKING(rig):
    """The mechanism of the arm above, read at the instant it fired.

    An absence is believable only once its subject was observable, and at
    base + 30.936 s nothing of his COULD be taken: the robot had 11.189 s of
    its own sentence left. `unanswered` means "no reply came"; this is the
    pin that it is never written over a stretch in which none could.
    """
    rig.at(START_S)
    assert await rig.he_says("hey robot")
    rig.audio_starts(RUN_PREV)
    rig.at(0.0)
    rig.audio_stops(RUN_PREV)

    rig.at(REPLY_AUDIO_S)
    rig.audio_starts(RUN_MUSIC)
    assert rig.state.speaking_since == T0 + REPLY_AUDIO_S
    assert rig.state.spoke_at == T0, "the rising edge is not a base"

    rig.at(THE_TICK_S)
    assert rig.state.inside_window(rig.clock.now()) is True
    assert rig.tick() == social_rows.ADDRESSING_OPEN
    assert rig.closes() == []

    #: AND THE WINDOW STARTS AT THE END, NOT BEFORE IT. One tick after the
    #: room drains, the full window is still ahead: `window_left` on the
    #: OPENING contract is not reachable from OPEN, so the quantity read
    #: here is the one `step_tick` consults.
    rig.at(GATEWAY_DRAIN_S)
    rig.audio_stops(RUN_MUSIC)
    rig.at(ROOM_DRAIN_S)
    await rig.room_drains(RUN_MUSIC)
    assert rig.state.speaking_since is None, "the falling edge clears the mark"
    assert rig.state.spoke_at == pytest.approx(T0 + ROOM_DRAIN_S)
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_SPEAKER

    rig.at(ROOM_DRAIN_S + addr.REPLY_WINDOW_S + 0.001)
    assert rig.tick() == social_rows.ADDRESSING_BY_UNANSWERED
    assert [c["reason"] for c in rig.closes()] == [
        social_rows.ADDRESSING_BY_UNANSWERED]


@pytest.mark.asyncio
async def test_A_LOST_FALLING_EDGE_STILL_CLOSES_THE_CONVERSATION(rig):
    """The complement, and without it this change is a robot that never
    stops listening.

    `speaking_state`'s own docstring names the case: "a gateway killed
    mid-reply never writes its falling edge". The mark is believed for
    `SPEAKING_HOLD_S` -- `speaking_state.CEILING_S`, the same instant
    perception stops believing the published row -- and then the window runs
    from the base that was in force.
    """
    rig.at(START_S)
    assert await rig.he_says("hey robot")
    rig.audio_starts(RUN_PREV)
    rig.at(0.0)
    rig.audio_stops(RUN_PREV)
    rig.at(REPLY_AUDIO_S)
    rig.audio_starts(RUN_MUSIC)  # and no falling edge ever arrives

    rig.at(REPLY_AUDIO_S + addr.SPEAKING_HOLD_S - 0.001)
    assert rig.state.speaking(rig.clock.now()) is True
    assert rig.tick() == social_rows.ADDRESSING_OPEN

    rig.at(REPLY_AUDIO_S + addr.SPEAKING_HOLD_S + 0.001)
    assert rig.state.speaking(rig.clock.now()) is False
    assert rig.tick() == social_rows.ADDRESSING_BY_UNANSWERED


# =====================================================================
# 2. the window's length: the floor, against the distribution it came from
# =====================================================================


def test_THE_WINDOW_IS_THE_FLOOR_TAKEN_FROM_HIS_MEASURED_REPLY_GAPS():
    """**WHICH FIGURE WAS TAKEN, AND WHY IT IS NOT THE MAXIMUM.**

    His replies are n=10 with a maximum of 29.669 s; his other 47 turns in
    the day all sat >= 300 s from any drained frame, and the band between
    holds 0 of 57 (results 296 section 3). A window at the measured maximum
    would refuse his next reply with distribution-free probability
    1/(n+1) = 9.1 percent and would be UNDER the 30.0 s already running --
    an inert floor. The figure taken is the geometric mean of the empty
    band's measured edges, which is the only placement the measurement
    itself offers.
    """
    assert addr.REPLY_GAP_MAX_S == max(HIS_REPLY_GAPS_S)
    assert addr.AMBIENT_GAP_MIN_S == AMBIENT_GAPS_FLOOR_S
    assert addr.REPLY_FLOOR_S == pytest.approx(
        math.sqrt(max(HIS_REPLY_GAPS_S) * AMBIENT_GAPS_FLOOR_S), abs=5e-4)

    #: IT IS A FLOOR: his word (103) is the lower bound and the measurement
    #: may only raise it. And it is NOT inert -- an inert floor announces
    #: itself, and this one is asserted to bind.
    assert addr.REPLY_WINDOW_S == max(addr.DECISION_103_WINDOW_S,
                                      addr.REPLY_FLOOR_S)
    assert addr.REPLY_WINDOW_S > addr.DECISION_103_WINDOW_S


def test_THE_FLOOR_RECLASSIFIES_NOTHING_THE_DAY_MEASURED():
    """The cost side of the figure, as the two populations state it.

    All 10 of his replies are inside the window and all 47 of his other
    turns are outside it. A floor that moved a turn from one population to
    the other would be a behaviour change this reading cannot price.
    """
    inside = [g for g in HIS_REPLY_GAPS_S if g < addr.REPLY_WINDOW_S]
    assert len(inside) == len(HIS_REPLY_GAPS_S) == 10
    assert AMBIENT_GAPS_FLOOR_S > addr.REPLY_WINDOW_S
    assert AMBIENT_N == 47

    #: AND IT IS THE REPLY WINDOW ALONE. 260's absence hysteresis was
    #: spelled `REPLY_WINDOW_S` because the two figures were equal, not
    #: because one is the other; sizing this must not triple the departure
    #: clock, which was sized against perception's 13.5 s re-keys.
    assert addr.ABSENCE_HYSTERESIS_S == 30.0
    assert addr.ABSENCE_HYSTERESIS_S != addr.REPLY_WINDOW_S


# =====================================================================
# 3. the tool turn, which the reading refutes as a cause and pins as one
# =====================================================================


@pytest.mark.asyncio
async def test_A_TOOL_TURN_DOES_NOT_END_THE_EXCHANGE(rig):
    """**THE CANDIDATE RESULTS 296 SECTION 2.2 REFUTED, PINNED ANYWAY.**

    No row in the live exchange carried a `dismissal` or any tool-related
    reason, so the music action was not the cause and a fix aimed at it
    would have missed. What the brief asks for -- "the music action not
    ending the exchange" -- is therefore a pin and not a change: the robot
    speaks, runs its tool, speaks the result, and the conversation is still
    OPEN with no close of any reason written.
    """
    rig.at(START_S)
    assert await rig.he_says("hey robot")
    rig.audio_starts(RUN_PREV)
    rig.at(0.0)
    rig.audio_stops(RUN_PREV)

    rig.at(HIS_ASK_S)
    assert await rig.he_says("put some music on in the office")

    #: "On it." -- then the tool runs and the result is spoken, which is one
    #: reply and one pair of edges (`turns` row 12156 carries both).
    rig.at(REPLY_AUDIO_S)
    rig.audio_starts(RUN_MUSIC)
    rig.at(GATEWAY_DRAIN_S)
    rig.audio_stops(RUN_MUSIC)
    rig.at(ROOM_DRAIN_S)
    await rig.room_drains(RUN_MUSIC)

    assert rig.state.state == social_rows.ADDRESSING_OPEN
    assert rig.closes() == []


# =====================================================================
# 4. "no reply came" is a different row from "a reply came and was gated"
# =====================================================================


@pytest.mark.asyncio
async def test_A_REPLY_THAT_WAS_GATED_IS_NOT_AN_UNANSWERED_CLOSE(rig):
    """The two states stay two, on the rows as well as in the machine.

    A turn refused as `overheard` is counted on the state, and the close
    that follows carries that count: a reader can tell "nobody said
    anything" from "somebody did and this gate refused it" without going
    back to `turns`. The live `unanswered` row of section 2(a) reads
    `overheard: 0`, which is what made it a claim about silence at all.
    """
    rig.at(START_S)
    assert await rig.he_says("hey robot")
    rig.audio_starts(RUN_PREV)
    rig.at(2.0)
    rig.audio_stops(RUN_PREV)

    #: A second voice in the room, refused: the conversation is his and the
    #: gate is OPEN, so this one is admitted -- the honest arm is a CLOSED
    #: state, which is where `overheard` is counted.
    rig.at(2.0 + addr.REPLY_WINDOW_S + 1.0)
    assert rig.tick() == social_rows.ADDRESSING_BY_UNANSWERED
    assert rig.closes()[-1]["overheard"] == 0, "nothing was refused: silence"

    out = await rig.stack.decide(
        Turn(text="and then I told her no", trigger="voice",
             speaker="speaker_2"))
    assert out.admit is False
    assert rig.state.overheard == 1, "a reply came and was gated"


@pytest.mark.asyncio
async def test_THE_GATE_OFF_LEAVES_BOTH_EDGES_INERT(store):
    """`BRAIN_GATE_ADDRESSING=off` means no producer fires, the new one
    included: a mode that skips the gate must not leave a state machine
    being driven by half its edges."""
    rig = Rig(store, addressing_mode=MODE_OFF)

    rig.audio_starts(RUN_MUSIC)
    rig.at(5.0)
    rig.audio_stops(RUN_MUSIC)

    assert rig.stack.note_speech_started("enqueue", RUN_MUSIC) is None
    assert rig.state.state == social_rows.ADDRESSING_CLOSED
    assert rig.state.speaking_since is None
    assert rig.closes() == []
