"""260's 2026-10-24 amendment: the reply window is measured from the ROOM.

**THE DEFECT, IN THREE INSTANTS RESULTS 267 MEASURED OFF THE LIVE STORE.** On
the sentence before Ryan complained that the robot had stopped answering, the
turn was stamped at 20:05:39.162Z, the GATEWAY drained at 20:05:44.999Z and
the ROOM drained at 20:05:46.928Z -- 1.929 s later. 260 took the gateway's
drain as the base of the 30 s window, so his next turn at 20:06:15.753Z missed
it by **0.754 s** and was stored `overheard`. From the room's end it was
inside the window with 1.175 s to spare. RYAN-DECISIONS 103 is explicit about
which end it means: "30 seconds after the robot has last finished speaking
(important that it's after the robot finishes speaking, not when it starts
speaking)", and the robot finishes speaking when the room goes quiet.

**THE CARRIER THE FIRST AMENDMENT NAMED WAS THE WRONG ONE, WHICH IS WHY THIS
FILE EXISTS AND NOT A SMALLER ONE.** The 02:44Z amendment put the room's
instant on the `turn_marks` row's own `ts`; results 267's own table labels
that row the GATEWAY's drain, written by `_finish_turn` before the room has
drained at all, so the change as written would have landed green and moved
nothing. The brain's FIRST knowledge that the device finished playing is the
Pi's `speaker_report` frame, 1.5 to 2.0 s after the gateway stops sending
(`turn/played.py`'s measurement), and that is what re-stamps the base here.

WHAT EVERY ARM DRIVES, AND WHY NONE OF THEM CALLS A STEP. The fault 228 step
1b recorded is a five-function state machine with one caller, 550 tests green:
every arm below goes in at a PRODUCER -- the speaking writer's falling edge
for the gateway base, a real `speaker_report` frame through the real
dispatcher for the room's -- and reads the window afterwards. The frames come
from the body's own builder (`body.frames.speaker_report`), so a change to the
Pi's arithmetic arrives here as a failure rather than being mirrored by hand.

THE TWO ARMS THE AMENDMENT ASKS FOR BY NAME are
`test_a_report_at_the_measured_lag_leaves_his_late_reply_inside` and
`test_a_reply_with_no_speaker_report_stays_on_the_gateway_base`, and they are
each other's control: the second is the pre-fix behaviour, still reachable, so
the first cannot pass by the window having grown for everybody.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import json
import pathlib

import body.frames as bf
import jsonschema
import pytest
from brain.body import BodyTelemetry
from brain.row_keys import (
    BODY_SPEAKER_EVENT,
    BODY_SPEAKER_WINDOW_BASE,
    EVENT,
    SPEAKING_REASON_DRAINED,
    SPEAKING_REASON_ENQUEUE,
)
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.speaking_state import SpeakingWriter
from brain.store import Store
from brain.turn import ManualClock
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

from tests.rules.telemetry_harness import dispatch

#: The gate's monotonic start, and the wall stamp the seeded roster wears.
#: Two clocks on purpose: `spoke_at` is CLOCK_MONOTONIC and the row's `ts` is
#: wall text, which is the whole of this amendment's one subtlety.
T0 = 1_000.0
WALL = 1_761_000_000.0

#: RESULTS 267'S OWN NUMBERS, in seconds from the gateway's drain.
LAG_S = 1.9           # the report lands: 1.5 to 2.0 s measured
#: **296: HIS ANSWER IS PLACED RELATIVE TO THE LIVE WINDOW AND NO LONGER AT
#: A LITERAL 30.5 s.** The arms below need one instant that is inside the
#: window from the ROOM's base and outside it from the GATEWAY's, which is a
#: fact about the LAG and not about the window's length; 296 took the window
#: from 30.0 s to a floor derived from Ryan's measured reply gaps, and a
#: literal 30.5 silently stopped discriminating (both bases read "inside"),
#: leaving this amendment's two arms passing and empty.
#:
#: `LATE_BY_S` is results 267's own miss: his reply landed 0.754 s past the
#: window measured from the gateway's drain. It must stay UNDER `LAG_S` or
#: there is no instant the two bases disagree about.
LATE_BY_S = 0.754
HIS_REPLY_S = addr.REPLY_WINDOW_S + LATE_BY_S

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)

DEVICE_RATE = 16_000
SAMPLES = 10_240  # 0.640 s, results 118 8.5's reply


def rid(n: int) -> str:
    """`r` + 12 lowercase hex, the shape `engine.py` mints and the frozen
    contract requires. The meaning lives in the constant's NAME."""
    return "r" + format(n, "012x")


RUN_REPLY = rid(0x267)      # the reply whose report lands on time
RUN_SILENT = rid(0x0FF)     # no report ever arrives: the fallback arm
RUN_OTHER = rid(0xA11E)     # a report for a run this state is not holding


def speaker_frame(run_id, *, samples_out=SAMPLES, ts="2026-10-23T20:05:46.928Z"):
    """One `speaker_report`, FROM THE BODY'S OWN BUILDER and schema-checked.

    `ts` is the PI's clock and is deliberately a wall stamp from the night
    results 267 measured: nothing in this chain may subtract it from
    anything, and an arm below asserts that the base moved to the gate's own
    reading rather than to any function of this field.
    """
    frame = bf.speaker_report(
        run_id=run_id, buffered_max=8192, buffered_end=0, underruns=0,
        underruns_speech=0, underruns_filler=0, filler_dropped_samples=0,
        cleared_samples=0, clears=0, behind_ms=12.5, device_rate=DEVICE_RATE,
        end_reason="drained", samples_out=samples_out, ts=ts)
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    return frame


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        s.set("state", "room_now",
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        yield s


class Rig:
    """The three production objects, wired the way `brain/app.py` wires them.

    `app.py` does this in two binds -- `_bind_speech_end_stamp` on the
    speaking writer and `_bind_speaker_base` on the body telemetry -- and a
    test that reached past either would be asserting a machine nobody calls.
    The binds themselves are checked against `app.py`'s source in section 5.
    """

    def __init__(self, store, **knobs):
        knobs.setdefault("presence_mode", MODE_OFF)
        knobs.setdefault("rest_mode", MODE_OFF)
        knobs.setdefault("floor_mode", MODE_OFF)
        knobs.setdefault("addressing_mode", MODE_ENFORCE)
        self.clock = ManualClock(T0)
        self.store = store
        self.stack = GateStack(
            config=dataclasses.replace(GateConfig(), **knobs),
            store=store, clock=self.clock, wall_clock=lambda: WALL)
        self.speaking = SpeakingWriter(store, now=lambda: WALL)
        self.speaking.bind_speech_ended(self.stack.note_speech_ended)
        self.telemetry = BodyTelemetry(store)
        self.telemetry.set_window_base(self.stack.note_speaker_drained)

    # -- the producers, each driven as production drives it ---------------

    def robot_speaks(self, who="id:Ryan"):
        """The occasion: the robot is about to say something. Provisional."""
        return self.stack.note_robot_spoke(who)

    def gateway_drains(self, run_id):
        """The falling edge of the one speaking predicate. 260's base."""
        self.speaking.note(True, SPEAKING_REASON_ENQUEUE, run_id=run_id)
        self.speaking.note(False, SPEAKING_REASON_DRAINED, run_id=run_id)

    def report_lands(self, run_id, **kw):
        """A real frame through the real dispatcher into the real sink."""
        asyncio.run(dispatch(None, "s-260", speaker_frame(run_id, **kw),
                             telemetry=self.telemetry))

    # -- the readings ------------------------------------------------------

    def speaker_rows(self):
        return [r["json"] for r in self.store.query("ledger", order="id asc")
                if r["json"].get(EVENT) == BODY_SPEAKER_EVENT]

    def inside_window(self):
        return self.stack.addressing.inside_window(self.clock.now())

    @property
    def state(self):
        return self.stack.addressing


@pytest.fixture
def rig(store):
    return Rig(store)


# =====================================================================
# 1. the two arms the amendment names
# =====================================================================


def test_a_report_at_the_measured_lag_leaves_his_late_reply_inside(rig):
    """**THE ARM THE AMENDMENT ASKS FOR, AND IT IS RED ON THE PRE-FIX CODE.**

    Gateway drain at t, the Pi's report at t + 1.9, his reply at
    t + the window + 0.754 s. Before this change the base was t and the
    reply was past the window, so his sentence was stored `overheard`;
    after it the base is t + 1.9 and he has 1.175 s left -- results 267's
    own pair, 30.754 s and 0.754 s, when the window was 30.0 s.

    **RENAMED BY 296**, which made the window 94.344 s: the instants that
    separate the two bases are a function of the LAG, so they are written
    as one here and the old name's `30_5` would have been a figure from a
    window that no longer exists.
    """
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    assert rig.state.spoke_at == T0
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_GATEWAY

    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)
    assert rig.state.spoke_at == pytest.approx(T0 + LAG_S)
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_SPEAKER

    rig.clock.advance(HIS_REPLY_S - LAG_S)
    assert rig.clock.now() == pytest.approx(T0 + HIS_REPLY_S)
    assert rig.inside_window() is True
    #: The pre-fix reading, computed here rather than asserted by absence:
    #: from the GATEWAY's base this same instant is outside the window, which
    #: is the 0.754 s results 267 measured.
    assert (rig.clock.now() - T0) > addr.REPLY_WINDOW_S


def test_a_reply_with_no_speaker_report_stays_on_the_gateway_base(rig):
    """The fallback, and the first arm's control: nothing scheduled, nothing
    waited for. The gateway's drain is already standing, so a report that
    never comes costs no clock and cannot fire late -- the fallback IS the
    absence of a re-stamp.

    It is also the pre-fix behaviour, still reachable: if this went green by
    the window having grown for every reply, the first arm would prove
    nothing about the re-stamp.
    """
    rig.robot_speaks()
    rig.gateway_drains(RUN_SILENT)

    rig.clock.advance(HIS_REPLY_S)
    assert rig.state.spoke_at == T0
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_GATEWAY
    assert rig.inside_window() is False
    assert rig.speaker_rows() == []


# =====================================================================
# 2. what the row says, because the row is the only record it happened
# =====================================================================


def test_the_speaker_row_carries_which_base_the_run_ended_on(rig):
    """`speaker` when the re-stamp took. The row's EXISTENCE says a report
    arrived; this key says whether it moved anything, and results 266's
    "whether it fired is unfindable" is the sentence it answers."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)

    rows_out = rig.speaker_rows()
    assert len(rows_out) == 1
    assert rows_out[0][BODY_SPEAKER_WINDOW_BASE] == \
        social_rows.ADDRESSING_BASE_SPEAKER
    assert rows_out[0]["run_id"] == RUN_REPLY


def test_a_refused_restamp_says_gateway_on_the_very_same_row_shape(rig):
    """The discriminator, and the reason the key is worth a row at all.

    A report for a run the state is not holding writes a row that is
    identical in every other field to the one above. Without this key a
    census of `body.speaker` could not tell a window that moved from one that
    did not, which is exactly the hole results 266 reported.
    """
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_OTHER)

    rows_out = rig.speaker_rows()
    assert len(rows_out) == 1
    assert rows_out[0][BODY_SPEAKER_WINDOW_BASE] == \
        social_rows.ADDRESSING_BASE_GATEWAY
    assert rig.state.spoke_at == T0


def test_the_base_on_the_row_is_only_ever_one_of_the_two_declared_words(rig):
    """A closed vocabulary, asserted against the set and not against two
    literals: the values are the addressing layer's and `brain/body/` never
    spells one, so a third arriving is a producer fault."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)
    #: A second report for a run this state never held: refused, and the row
    #: says so. Both words appear, so the set below is an EQUALITY and not a
    #: containment that one value could satisfy on its own.
    rig.report_lands(RUN_OTHER)

    seen = {r[BODY_SPEAKER_WINDOW_BASE] for r in rig.speaker_rows()}
    assert len(rig.speaker_rows()) == 2
    assert seen == social_rows.ADDRESSING_BASES


def test_no_gate_stack_writes_no_base_rather_than_a_guess(store):
    """An unbound telemetry -- a process with no gate stack, and every test
    in `test_played_ms_pi.py` -- writes the key as None. Absent is not
    `gateway`: one says the window was not re-stamped, the other says nobody
    was asked."""
    sink = BodyTelemetry(store)
    asyncio.run(dispatch(None, "s-260", speaker_frame(RUN_REPLY),
                         telemetry=sink))

    written = [r["json"] for r in store.query("ledger", order="id asc")
               if r["json"].get(EVENT) == BODY_SPEAKER_EVENT]
    assert len(written) == 1
    assert written[0][BODY_SPEAKER_WINDOW_BASE] is None
    assert sink.window_base_errors == 0


# =====================================================================
# 3. the refusals, each one a way the base could have been moved wrongly
# =====================================================================


def test_a_report_past_the_bound_leaves_the_provisional_base_standing(rig):
    """`SPEAKER_REPORT_BOUND_S` is 5.0 s against a measured 1.5-2.0 s lag.
    A report later than that is recorded and ignored, because every second
    of slack here is a second a late frame could add to the window."""
    assert addr.SPEAKER_REPORT_BOUND_S == 5.0
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)

    rig.clock.advance(addr.SPEAKER_REPORT_BOUND_S + 0.1)
    rig.report_lands(RUN_REPLY)

    assert rig.state.spoke_at == T0
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_GATEWAY
    assert rig.speaker_rows()[0][BODY_SPEAKER_WINDOW_BASE] == \
        social_rows.ADDRESSING_BASE_GATEWAY


def test_a_report_exactly_on_the_bound_is_admitted(rig):
    """The edge is `>` and not `>=`, driven at the transition it guards: a
    bound reached by addition is asserted strictly or it is not pinned."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)

    rig.clock.advance(addr.SPEAKER_REPORT_BOUND_S)
    rig.report_lands(RUN_REPLY)

    assert rig.state.spoke_at == pytest.approx(T0 + addr.SPEAKER_REPORT_BOUND_S)
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_SPEAKER


def test_a_second_report_for_one_run_does_not_walk_the_base_forward(rig):
    """The body emits one report per reply from two sites (drain and cancel).
    A duplicate must not move the base again: `window_left` subtracts this
    stamp from a live `now`, so a base that drifts on a repeated frame is a
    window that quietly grows. The row still says `speaker`, because that IS
    the base in force -- the refusal is about moving it, not about what it
    is."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)
    first = rig.state.spoke_at

    rig.clock.advance(1.0)
    rig.report_lands(RUN_REPLY)

    assert rig.state.spoke_at == first
    bases = [r[BODY_SPEAKER_WINDOW_BASE] for r in rig.speaker_rows()]
    assert bases == [social_rows.ADDRESSING_BASE_SPEAKER,
                     social_rows.ADDRESSING_BASE_SPEAKER]


def test_a_report_for_another_run_never_takes_this_runs_window(rig):
    """`turn/played.py`'s argument, as an arm. A per-session slot hands a
    reply the PREVIOUS reply's figure whenever its own report is missing --
    the silent, cumulative failure -- so the match is on `run_id` and there
    is no nearest-in-time arm to fall into."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)

    rig.report_lands(RUN_OTHER)

    assert rig.state.spoke_run == RUN_REPLY
    assert rig.state.spoke_at == T0
    assert rig.state.spoke_base == social_rows.ADDRESSING_BASE_GATEWAY


def test_a_closed_state_is_not_opened_by_the_robots_own_audio_draining(rig):
    """CLOSED is a no-op here as it is at the gateway edge: nothing is waiting
    for a reply, so there is no base to move, and opening a conversation off
    the end of the robot's audio is a decision 103 does not make."""
    assert rig.state.state == social_rows.ADDRESSING_CLOSED
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)

    assert rig.state.state == social_rows.ADDRESSING_CLOSED
    assert rig.state.spoke_at is None
    assert rig.speaker_rows()[0][BODY_SPEAKER_WINDOW_BASE] == \
        social_rows.ADDRESSING_BASE_GATEWAY


def test_the_base_never_moves_backwards(rig):
    """A guard against a READING, not against a scenario. No clock this
    process reads should put the report before the drain; `max()` would have
    hidden it, and a base that can only move forward is a sentence a reader
    can check."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    before = rig.state

    step = addr.step_speaker_drained(before, now=T0 - 0.5, run_id=RUN_REPLY)

    assert step.state.spoke_at == T0
    assert step.base == social_rows.ADDRESSING_BASE_GATEWAY


def test_the_gate_switched_off_moves_nothing_and_answers_nothing(store):
    """`BRAIN_GATE_ADDRESSING=off`: the producer is a no-op, not a state
    change nobody publishes. The row then carries no base at all."""
    rig = Rig(store, addressing_mode=MODE_OFF)
    assert rig.stack.note_speaker_drained(RUN_REPLY) is None

    rig.report_lands(RUN_REPLY)
    assert rig.speaker_rows()[0][BODY_SPEAKER_WINDOW_BASE] is None


# =====================================================================
# 4. the clock domains, which is the one place this could be subtly wrong
# =====================================================================


def test_the_restamp_takes_the_gates_clock_and_never_the_pis_frame_ts(rig):
    """**THE RULING SAYS "the `body.speaker` row's own `ts`" AND THAT IS THE
    GATE'S READING OF THE SAME EVENT.**

    Three clocks touch this row: the Pi's `frame_ts` (BST, and the two boxes
    skew by seconds), the row's `ts` column (this box's wall clock at
    receipt) and `spoke_at` (CLOCK_MONOTONIC, what `window_left` subtracts
    from a live `now`). The ruling's point is WHICH EVENT is stamped -- the
    brain's receipt, never the Pi's frame -- and the arithmetic must happen
    in one domain, so the gate reads its own clock at the instant the row is
    written.

    Driven with a `frame_ts` from a different day: if any of it leaked into
    the base, the window would be nonsense rather than slightly wrong.
    """
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY, ts="2020-01-01T00:00:00.000Z")

    assert rig.state.spoke_at == pytest.approx(T0 + LAG_S)
    assert rig.speaker_rows()[0]["frame_ts"] == "2020-01-01T00:00:00.000Z"


def test_a_restored_state_keeps_no_base_and_no_run(rig):
    """`from_row` discards `spoke_at` because a monotonic stamp from a
    previous boot belongs to a clock that no longer exists. Its two
    companions go with it: a restored state holding a run id for a base it
    does not have is the next boot's body re-stamping a window that is not
    there."""
    rig.robot_speaks()
    rig.gateway_drains(RUN_REPLY)
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)

    back = addr.from_row(rig.state.as_row(), now=T0)
    assert back.spoke_at is None
    assert back.spoke_run is None
    assert back.spoke_base is None


def test_spoke_base_is_none_exactly_when_there_is_no_base(rig):
    """The pair's whole contract, over the three states that carry a stamp
    and the two that do not."""
    assert addr.closed(T0).spoke_base is None
    rig.robot_speaks()
    assert rig.state.spoke_at is not None and rig.state.spoke_base is not None
    rig.gateway_drains(RUN_REPLY)
    assert rig.state.spoke_at is not None and rig.state.spoke_base is not None
    rig.clock.advance(LAG_S)
    rig.report_lands(RUN_REPLY)
    assert rig.state.spoke_at is not None and rig.state.spoke_base is not None


# =====================================================================
# 5. the wiring, because an unwired producer reads like a quiet robot
# =====================================================================


def test_app_binds_the_speaker_base_where_it_builds_the_telemetry():
    """The bind is a METHOD and it is CALLED, both asserted on the source.

    `step_tick` and `step_robot_spoke` shipped green and unreachable for nine
    days because their bind lived in `_lifespan`, where nothing asserts it.
    This checks the two halves that made that possible: the bind exists as
    its own method, and `_lifespan`'s telemetry construction calls it.
    """
    import ast

    from brain.app import Brain

    assert callable(Brain._bind_speaker_base)
    assert callable(Brain._addressing_speaker_base)

    source = inspect.getsource(Brain._bind_speaker_base)
    assert "set_window_base" in source
    assert "_addressing_speaker_base" in source

    tree = ast.parse(inspect.getsource(inspect.getmodule(Brain)))
    calls = {getattr(n.func, "attr", "") for n in ast.walk(tree)
             if isinstance(n, ast.Call)}
    assert "_bind_speaker_base" in calls, "the bind is a method nobody calls"


def test_the_speaking_writers_falling_edge_carries_the_run_id(store):
    """The id was already at the edge and dropped one frame short of the
    hook: `note` has taken `run_id` since task 75 B.2. Without it the
    re-stamp would have to match on "the most recent reply"."""
    seen: list[tuple[str, str | None]] = []
    writer = SpeakingWriter(store, now=lambda: WALL)
    writer.bind_speech_ended(lambda reason, run_id: seen.append((reason, run_id)))

    writer.note(True, SPEAKING_REASON_ENQUEUE, run_id=RUN_REPLY)
    writer.note(False, SPEAKING_REASON_DRAINED, run_id=RUN_REPLY)

    assert seen == [(SPEAKING_REASON_DRAINED, RUN_REPLY)]


def test_a_hook_that_raises_is_counted_and_never_costs_the_row(store):
    """The instrument never takes the robot down, and a blank base from a
    broken hook must not read like a blank base from no hook at all."""
    sink = BodyTelemetry(store)
    sink.set_window_base(lambda run_id: (_ for _ in ()).throw(RuntimeError("no")))

    asyncio.run(dispatch(None, "s-260", speaker_frame(RUN_REPLY),
                         telemetry=sink))

    assert sink.window_base_errors == 1
    assert sink.speaker_reports == 1
    written = [r["json"] for r in store.query("ledger", order="id asc")
               if r["json"].get(EVENT) == BODY_SPEAKER_EVENT]
    assert len(written) == 1
    assert written[0][BODY_SPEAKER_WINDOW_BASE] is None
    assert sink.snapshot()["window_base_errors"] == 1


def test_the_setter_refuses_a_non_callable(store):
    """A setter and not a bare attribute, for `set_gaze_target`'s reason: a
    wrong object here would make every row say the window was never
    re-stamped, which is indistinguishable from the true reading on a robot
    whose Pi is silent."""
    sink = BodyTelemetry(store)
    with pytest.raises(TypeError):
        sink.set_window_base("gateway")
    sink.set_window_base(None)
    assert sink.window_base is None


def test_body_telemetry_still_does_not_import_the_social_package():
    """personality.md 3.2's direction, pinned at the module this change
    edited: the base's two WORDS are the addressing layer's and arrive
    through the callback; `brain/body/` names only the KEY, from `row_keys`.
    """
    import brain.body.telemetry as telemetry_mod

    source = pathlib.Path(telemetry_mod.__file__).read_text("utf-8")
    assert "social" not in source.replace("social autonomy", "").replace(
        "SOCIAL AUTONOMY", "")
