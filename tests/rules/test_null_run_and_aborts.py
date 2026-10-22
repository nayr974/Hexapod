"""Every turn that produced no run says why, and every aborted run says what killed it.

Task 30 Part B, against `brain/turn/why.py`, `brain/turn/gates.py`,
`brain/turn/engine.py` and `brain/gateway_voice/session.py`.

The two holes this closes, both from the live store:

* Results 28: 91 of 214 `turn_marks` rows on 2026-09-11 carried a null run id,
  87 of them clean finals of a median four words, and **nothing anywhere said
  which gate dropped them**. "Hey Rich." -- Ryan's "Hey Reachy", mis-heard by
  the STT -- was one of them: it transcribed cleanly, it produced a
  `turn_marks` row, and the reason it never became a reply was not written
  down. The name gate's behaviour on a mis-heard name is a finding for the
  live day, not a fix here, and this file does not change it.
* Results 29 item 7: 193 runs have ended `ABORTED` since 2026-09-06 carrying
  only the EFFECT -- `tts_cancel` on 55 of them, nothing at all on 136 -- and
  no cause. 107 of the 193 had already begun streaming.

**THE GATE'S DECISION IS NOT CHANGED BY THIS TASK.** Section 0 is the proof:
the same turns through the same stack with the record on and with it
impossible produce byte-identical decisions. `tests/rules/test_gates.py` is
the other half of that proof and is unchanged by this task -- every verdict,
every trace and every frame it pins still holds.

The store is a real SQLite file in `tmp_path`, as in `tests/rules/test_gates.py`,
so the rows are asserted where they will really be read.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import sqlite3
import time

import pytest
from brain.body import Hub, frames
from brain.gateway import TextDelta, TierUnavailable
from brain.gateway_voice import (
    StubSttEngine,
    StubTtsEngine,
    VoiceConfig,
    mount_voice,
)
from brain.gateway_voice.session import VoiceSession
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, RunState, Turn
from brain.turn import why as why_module
from brain.turn.gates import (
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    REST_REST_AT,
    GateConfig,
    GateStack,
)
from brain.turn.heard import HEARD, HEARD_TEXT_MAX_CHARS, Heard, Listening, Speaking
from brain.turn.why import (
    ABORTED_EVENT,
    NULL_RUN_EVENT,
    ORIGIN_BODY,
    ORIGIN_CONSOLE,
    ORIGIN_ENGINE,
    WHY_BARGE_IN,
    WHY_BODY_ABORT,
    WHY_CONSOLE_CANCEL,
    WHY_DRIVE_SOCKET,
    WHY_QUEUE_AGE_CAP,
    WHY_SHUTDOWN,
    WHY_SUPERSEDED,
    WHY_UNKNOWN,
    WHY_VOICE_PREEMPT,
    WHY_WATCHDOG,
    abort_why,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

#: `asyncio_mode = "strict"` (pyproject) and this file has both kinds of test:
#: the gate and engine ones are coroutines, and the three that drive a real
#: WebSocket through `TestClient` must NOT be -- `TestClient` runs its own
#: portal and cannot be entered from inside a running loop. So the mark is per
#: test here rather than module-wide.
PCM_FRAME = b"\x00\x00" * 512  # contract 2.1: 32 ms at 16 kHz


# --------------------------------------------------------------------------
# doubles and fixtures (the shapes `tests/rules/test_gates.py` uses)
# --------------------------------------------------------------------------


class WallClock:
    """UTC seconds a test moves by hand, for `state.room_now.ts` only."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += float(seconds)


class ClassifierGateway:
    """A `complete_json` stand-in for the floor classifier."""

    def __init__(self, verdict: str | None = "RESPOND", *, error: Exception | None = None) -> None:
        self.verdict = verdict
        self.error = error
        self.calls: list[object] = []

    async def complete_json(self, request):
        self.calls.append(request)
        if self.error is not None:
            raise self.error
        return {"verdict": self.verdict}


class ScriptedGateway:
    """`stream_turn` as an async generator, with a `Hang` for the abort tests."""

    class Hang:
        pass

    def __init__(self, script=None) -> None:
        self.script = list(script or [])

    def stream_turn(self, req):
        return self._run()

    async def _run(self):
        for item in self.script:
            if isinstance(item, ScriptedGateway.Hang):
                await asyncio.Event().wait()
            else:
                yield item

    async def complete_json(self, req):
        return {"verdict": "RESPOND"}


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


@pytest.fixture
def wall():
    return WallClock()


def write_room(store, wall, **fields) -> dict:
    room = {"ts": wall(), "camera_ok": True, "people": 0, "unknowns": 0}
    room.update(fields)
    store.set("state", "room_now", {"json": room}, writer="perception.room")
    return room


def make_stack(store, clock, wall, gateway=None, **knobs) -> GateStack:
    #: TASK 228: THIS HARNESS IS ABOUT ANOTHER GATE, so it pins the
    #: addressing gate OFF rather than inheriting the live default, which is
    #: `enforce`. 195's lesson in one line: an arm that drives a
    #: mode-selected feature pins its mode, or its coverage is a property of
    #: whatever the tree currently defaults to.
    knobs.setdefault("addressing_mode", MODE_OFF)
    return GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store,
        gateway=gateway,
        clock=clock,
        wall_clock=wall,
    )


def null_run_rows(store) -> list[dict]:
    return [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == NULL_RUN_EVENT
    ]


def aborted_rows(store) -> list[dict]:
    return [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == ABORTED_EVENT
    ]


def seed_turn_marks(store, *, session_id: str, transcript: str, run_id: str | None = None) -> int:
    """One `turn_marks` row in the shape `brain/gateway_voice/marks.py` writes.

    This is the deployed microphone socket's row: `drive=0`, so it carries the
    transcript and no run id -- the Pi submits the turn over `/robot` a moment
    later and the run belongs to a different socket.
    """
    return store.append(
        "ledger",
        {"source": "gateway", "json": {
            "event": "turn_marks",
            "run_id": run_id,
            "session_id": session_id,
            "socket_id": "aabbccdd",
            "client_msg_id": "m-" + transcript[:4],
            "reason": "final",
            "drive": False,
            "driven": False,
            "transcript_chars": len(transcript),
            "transcript_words": len(transcript.split()),
        }},
        writer="brain.gateway_voice",
    )


# ==========================================================================
# 0. the decision is not changed by any of this
# ==========================================================================


#: One turn per gate outcome the stack can reach, as `(name, knobs, room,
#: gateway, resting, text, which, admit)`. The fixture day of Part B.2: every
#: outcome, on one store, in one pass.
@dataclasses.dataclass
class Outcome:
    name: str
    text: str
    which: str
    admit: bool
    knobs: dict
    room: dict | None = None
    gateway: object = None
    resting: bool = False
    engaged: bool = False


ENFORCE_ALL = {"presence_mode": MODE_ENFORCE, "rest_mode": MODE_ENFORCE,
               "floor_mode": MODE_ENFORCE}

OUTCOMES = [
    # -- gate 1, voice presence
    Outcome("presence drops an empty room", "hello", "presence:empty-room", False,
            {"presence_mode": MODE_ENFORCE, "rest_mode": MODE_OFF, "floor_mode": MODE_OFF},
            room={"people": 0, "unknowns": 0}),
    Outcome("presence admits a room with someone in it", "hello", "presence:present", True,
            {"presence_mode": MODE_ENFORCE, "rest_mode": MODE_OFF, "floor_mode": MODE_OFF},
            room={"people": 1}),
    Outcome("presence in shadow admits and says so", "hello", "presence:shadow:empty-room", True,
            {"presence_mode": MODE_SHADOW, "rest_mode": MODE_OFF, "floor_mode": MODE_OFF},
            room={"people": 0, "unknowns": 0}),
    # -- gate 2, the rest name-gate
    Outcome("rest stirs on a nameless line to a sleeping robot", "did you see the game",
            "rest:stir", False,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_ENFORCE, "floor_mode": MODE_OFF},
            resting=True),
    Outcome("rest wakes on the name", "reachy wake up", "rest:wake:name", True,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_ENFORCE, "floor_mode": MODE_OFF},
            resting=True),
    # -- gate 3, the floor
    Outcome("floor lets a solo speaker through", "what time is it", "floor:solo", True,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_OFF, "floor_mode": MODE_ENFORCE},
            room={"people": 1}),
    Outcome("floor lets the name through in a crowd", "reachy, what time is it",
            "floor:name", True,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_OFF, "floor_mode": MODE_ENFORCE},
            room={"people": 4}),
    Outcome("floor drops on the classifier's SILENT", "hmm okay, but why though?",
            "floor:classifier:ambient", False,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_OFF, "floor_mode": MODE_ENFORCE},
            room={"people": 4}, gateway=ClassifierGateway("SILENT"), engaged=True),
    Outcome("floor admits on the classifier's RESPOND", "hmm okay, but why though?",
            "floor:classifier:respond", True,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_OFF, "floor_mode": MODE_ENFORCE},
            room={"people": 4}, gateway=ClassifierGateway("RESPOND")),
    Outcome("floor drops on the margin when the classifier is down",
            "hmm okay, but why though?", "floor:margin:ambient", False,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_OFF, "floor_mode": MODE_ENFORCE},
            room={"people": 4},
            gateway=ClassifierGateway(error=TierUnavailable("tier b down", tier="b"))),
    Outcome("floor admits on the margin when the classifier is down",
            "hmm okay, but why though?", "floor:margin:respond", True,
            {"presence_mode": MODE_OFF, "rest_mode": MODE_OFF, "floor_mode": MODE_ENFORCE},
            room={"people": 4}, engaged=True,
            gateway=ClassifierGateway(error=TierUnavailable("tier b down", tier="b"))),
    # -- all three at once, the shape the deployed brain runs in
    Outcome("the whole stack admits a solo speaker", "what time is it",
            "presence:present rest:awake floor:solo", True, ENFORCE_ALL, room={"people": 1}),
]


def build_outcome(case: Outcome, store, clock, wall) -> GateStack:
    stack = make_stack(store, clock, wall, gateway=case.gateway, **case.knobs)
    if case.room is not None:
        write_room(store, wall, **case.room)
    if case.resting:
        stack.rest.tick(clock.now())
        stack.rest.w = REST_REST_AT - 0.01
        stack.rest._recompute(clock.now())
        assert stack.rest.resting, "the fixture turn needs a sleeping robot"
    if case.engaged:
        # A fresh exchange AND gaze: A = 1.2 against a bar of 0.58, so the
        # margin is unambiguously over `FLOOR_MARGIN_HI`.
        write_room(store, wall, **{**(case.room or {}), "gaze": {"ryan": wall()}})
        stack.floor.engaged("ryan", clock.now())
    return stack


@pytest.mark.parametrize("case", OUTCOMES, ids=lambda c: c.name)
@pytest.mark.asyncio
async def test_the_record_does_not_change_the_decision(case, store, tmp_path, clock, wall):
    """[Part B.1] "The gate's decision is not changed by this task."

    The same turn is put through the same stack twice: once against the real
    store, where every record this task adds is written, and once against a
    store object whose every method raises, so the record is not merely off but
    impossible. `admit`, `which`, `reason` and the frames earned must be
    identical, character for character.

    This is the guard against the trap the brief names: a knob or a field that
    reaches a config object but not the code that decides. Verified by
    behaviour -- two runs, one diff.
    """

    class NoAppend:
        """The real store, with `append` -- and only `append` -- impossible.

        Reads still work, because wedging them would change the *input* the
        gates decide on (a room that cannot be read is `no-perception`, which
        fails open by design) and the question here is whether the RECORD
        changes the decision. Every row this task adds goes through `append`.
        """

        def __init__(self, real) -> None:
            self._real = real
            self.attempts = 0

        def __getattr__(self, name):
            return getattr(self._real, name)

        def append(self, *args, **kwargs):
            self.attempts += 1
            raise RuntimeError("append is wedged")

    with Store.open(tmp_path / "second.db") as other:
        # The room and the rest state have to be the same on both sides, so
        # the second stack is built against its own real store and then has
        # the wedged one swapped in -- after `read_room` would have run.
        recorded = build_outcome(case, store, clock, WallClock(wall()))
        control = build_outcome(case, other, ManualClock(1_000.0), WallClock(wall()))
        room = store.get("state", "room_now")
        if room:
            other.set("state", "room_now", {"json": room["json"]}, writer="perception.room")

        a = await recorded.decide(Turn(text=case.text, speaker="ryan", session_id="reachy"))
        wedged = NoAppend(other)
        control.store = wedged
        b = await control.decide(Turn(text=case.text, speaker="ryan", session_id="reachy"))
        if not case.admit:
            assert wedged.attempts, "the control really did try to write and really did fail"

    assert (a.admit, a.which) == (case.admit, case.which), "the fixture day's outcome"
    assert (b.admit, b.which, b.reason) == (a.admit, a.which, a.reason), (
        "the decision changed when the record could not be written"
    )
    assert [f["type"] for f in b.frames] == [f["type"] for f in a.frames]


@pytest.mark.asyncio
async def test_the_default_turn_is_recorded_by_the_gate_not_the_submitter(store, clock, wall):
    """[Part B.1] `Turn.records_null_run` defaults False and the default is the
    whole of the deployed path.

    Every submitter but a driving `VoiceSession` -- `body/server.py`'s
    dispatcher, which is the Pi over `/robot` and therefore the robot's real
    turns, the mind's deliveries, a bench harness -- leaves the flag alone.
    """
    assert Turn().records_null_run is False
    assert Turn().gate_outcome is None

    stack = make_stack(store, clock, wall, presence_mode=MODE_ENFORCE,
                       rest_mode=MODE_OFF, floor_mode=MODE_OFF)
    write_room(store, wall, people=0)
    turn = Turn(text="hello", session_id="reachy")
    await stack.decide(turn)

    assert len(null_run_rows(store)) == 1, "the gate wrote it, because nobody else would"
    assert turn.gate_outcome is not None, "and the turn is stamped either way"

    claimed = Turn(text="hello", session_id="reachy", records_null_run=True)
    await stack.decide(claimed)
    assert len(null_run_rows(store)) == 1, "the claimed turn's row is the submitter's to write"
    assert claimed.gate_outcome.gate == "presence:empty-room"


# ==========================================================================
# 1. a row per gate outcome, on the fixture day
# ==========================================================================


@pytest.mark.parametrize("case", OUTCOMES, ids=lambda c: c.name)
@pytest.mark.asyncio
async def test_one_row_per_outcome_and_only_for_the_drops(case, store, clock, wall):
    """[Part B.1] "Every path that ends a turn without a run writes one ledger
    row" -- and, just as load-bearing, a turn that DID produce a run writes
    none. A file of rows that fires on every turn answers nothing.
    """
    stack = build_outcome(case, store, clock, wall)
    marks_id = seed_turn_marks(store, session_id="reachy", transcript=case.text)

    decision = await stack.decide(Turn(text=case.text, speaker="ryan", session_id="reachy"))
    assert (decision.admit, decision.which) == (case.admit, case.which)

    rows = null_run_rows(store)
    if case.admit:
        assert rows == [], f"{case.which} admitted; there is no null run to record"
        return

    assert len(rows) == 1, f"{case.which} dropped the turn and wrote exactly one row"
    row = rows[0]
    assert row["gate"] == case.which, "the DECIDING gate's own name, in GateStack's vocabulary"
    assert row["reason"] == decision.reason, "the gate's own reason string, not a paraphrase"
    assert row["reason"], "and it is not empty: a row that says only 'dropped' is the bug"
    assert row["turn_marks_id"] == marks_id, "the two join"
    assert (row["transcript_chars"], row["transcript_words"]) == (
        len(case.text), len(case.text.split())
    )
    assert row["session_id"] == "reachy"
    assert row["speaker"] == "ryan"
    assert row["trigger"] == "voice"
    assert set(case.which.split(":")[:1]) <= {"presence", "rest", "floor"}


@pytest.mark.asyncio
async def test_the_row_is_source_gateway_with_no_migration(store, clock, wall):
    """[Part B.1] "`source` `gateway`, the existing value; no migration."

    `ledger.source` is a CHECK-constrained closed set (`schema.sql`), so a new
    value would need a table rebuild. Asserted against the real schema, and
    read back through `json_extract` in raw sqlite3 -- the query the reporting
    script uses.
    """
    stack = make_stack(store, clock, wall, presence_mode=MODE_ENFORCE,
                       rest_mode=MODE_OFF, floor_mode=MODE_OFF)
    write_room(store, wall, people=0)
    await stack.decide(Turn(text="hello", session_id="reachy"))

    raw = [r for r in store.query("ledger", order="id asc")
           if r["json"].get("event") == NULL_RUN_EVENT]
    assert len(raw) == 1
    assert raw[0]["source"] == "gateway"
    assert raw[0]["writer"] == "brain.turn.gates"
    assert store.query("runs") == [], "a dropped turn still has no run and no `runs` row"

    path = store.path if hasattr(store, "path") else None
    if path:
        import sqlite3

        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as conn:
            found = conn.execute(
                "select json_extract(json,'$.gate'), json_extract(json,'$.reason') "
                "from ledger where source='gateway' "
                "and json_extract(json,'$.event')='turn_null_run'"
            ).fetchall()
        assert found == [("presence:empty-room", raw[0]["json"]["reason"])]


@pytest.mark.asyncio
async def test_n_present_is_recorded_as_the_gate_saw_it_not_as_a_bare_count(
    store, clock, wall
):
    """[Part B.1] "`n_present` and its freshness as the gate saw them".

    `n_present_from` answers 1 for an unreadable room -- the solo bypass, "the
    floor gate must never mute a one-on-one chat over a dead perception file".
    A 1 from that fallback and a 1 from a fresh snapshot of one person are the
    same integer and not the same fact, which is why the freshness is on the
    row beside it. Name the number, not the event.
    """
    gateway = ClassifierGateway(error=TierUnavailable("tier b down", tier="b"))
    stack = make_stack(store, clock, wall, gateway=gateway, presence_mode=MODE_OFF,
                       rest_mode=MODE_OFF, floor_mode=MODE_ENFORCE)

    # (a) a fresh snapshot of four people
    write_room(store, wall, people=4)
    await stack.decide(Turn(text="hmm okay, but why though?", speaker="ryan"))
    fresh = null_run_rows(store)[-1]
    assert fresh["n_present"] == 4
    assert fresh["n_present_fresh"] is True
    assert fresh["n_present_fresh_s"] == GateConfig().floor_n_present_fresh_s
    assert fresh["room_age_s"] == pytest.approx(0.0, abs=1e-6)

    # (b) the same room, gone stale past the window. The floor gate cannot be
    # the one to drop it -- a stale room IS the solo fallback and solo admits,
    # which is the rule -- so the rest gate drops this one instead, and the
    # room the stack read is recorded all the same.
    age = GateConfig().floor_n_present_fresh_s + 30.0
    wall.advance(age)
    resting = make_stack(store, clock, wall, presence_mode=MODE_OFF,
                         rest_mode=MODE_ENFORCE, floor_mode=MODE_OFF)
    resting.rest.tick(clock.now())
    resting.rest.w = REST_REST_AT - 0.01
    resting.rest._recompute(clock.now())
    await resting.decide(Turn(text="did you see the game", speaker="ryan"))

    stale = null_run_rows(store)[-1]
    assert stale["gate"] == "rest:stir"
    assert stale["n_present"] == 1, "the solo fallback"
    assert stale["n_present_fresh"] is False, "and the row says it is a fallback"
    assert stale["room_age_s"] == pytest.approx(age, abs=1e-3)


@pytest.mark.asyncio
async def test_the_join_never_guesses_when_the_transcripts_disagree(store, clock, wall):
    """[Part B.1] "the `turn_marks` row's id, so the two join".

    Newest-first within the session, matched on the transcript's shape. A
    recency-only lookup would staple a drop to the previous turn's marks row,
    and a wrong join is worse than an absent one.
    """
    stack = make_stack(store, clock, wall, presence_mode=MODE_ENFORCE,
                       rest_mode=MODE_OFF, floor_mode=MODE_OFF)
    write_room(store, wall, people=0)

    seed_turn_marks(store, session_id="reachy", transcript="something else entirely")
    seed_turn_marks(store, session_id="elsewhere", transcript="Hey Rich.")
    await stack.decide(Turn(text="Hey Rich.", session_id="reachy"))
    assert null_run_rows(store)[-1]["turn_marks_id"] is None, (
        "no marks row on this session matches this transcript; None, not the neighbour's id"
    )

    mine = seed_turn_marks(store, session_id="reachy", transcript="Hey Rich.")
    await stack.decide(Turn(text="Hey Rich.", session_id="reachy"))
    assert null_run_rows(store)[-1]["turn_marks_id"] == mine

    ran = seed_turn_marks(store, session_id="reachy", transcript="Hey Rich.", run_id="rabc123")
    await stack.decide(Turn(text="Hey Rich.", session_id="reachy"))
    assert null_run_rows(store)[-1]["turn_marks_id"] == mine, (
        f"row {ran} got a run; a turn that ran is not this dropped turn"
    )


@pytest.mark.asyncio
async def test_hey_rich_the_turn_results_28_could_not_explain(store, clock, wall):
    """[Part B] The utterance the brief is named after.

    "Hey Rich." is Ryan's "Hey Reachy" as the STT heard it. It transcribes
    cleanly, it is two words, and the name gate does not see a name in it --
    so a sleeping robot stirs and says nothing. Before this task that was a
    `turn_marks` row with a null run id and no explanation anywhere. The name
    gate's behaviour here is the finding to state, not to fix: this test pins
    what the record now says about it, not a new decision.
    """
    stack = make_stack(store, clock, wall, presence_mode=MODE_OFF,
                       rest_mode=MODE_ENFORCE, floor_mode=MODE_OFF)
    stack.rest.tick(clock.now())
    stack.rest.w = REST_REST_AT - 0.01
    stack.rest._recompute(clock.now())
    marks_id = seed_turn_marks(store, session_id="reachy", transcript="Hey Rich.")

    decision = await stack.decide(Turn(text="Hey Rich.", speaker="ryan", session_id="reachy"))

    assert decision.admit is False
    row = null_run_rows(store)[-1]
    assert row["gate"] == "rest:stir"
    assert row["reason"].startswith("resting, no wake name"), (
        "the gate's own sentence, with its own W in it"
    )
    assert (row["transcript_chars"], row["transcript_words"]) == (9, 2)
    assert row["turn_marks_id"] == marks_id


# ==========================================================================
# 2. the gateway's own ends: a turn that never reached a gate
# ==========================================================================


class ScriptedRunEngine:
    """`submit` plays a whole run, or drops it. Carries the store the way the
    real `RunEngine` does, which is where `mount_voice` finds the ledger sink.
    """

    def __init__(self, hub: Hub, store, *, drop: object = None) -> None:
        self.hub = hub
        self.store = store
        self.drop = drop
        self.turns: list[Turn] = []
        self.run_id = "r0123456789ab"

    async def submit(self, turn):
        self.turns.append(turn)
        sid = turn.session_id
        if self.drop is not None:
            turn.gate_outcome = self.drop
            self.hub.broadcast(sid, frames.user_message_ack(turn.client_msg_id, None))
            return None, Admission.DROPPED
        self.hub.broadcast(sid, frames.user_message_ack(turn.client_msg_id, self.run_id))
        self.hub.broadcast(sid, frames.assistant_delta(self.run_id, 0, "Sure, I can do that."))
        self.hub.broadcast(sid, frames.run_state(self.run_id, "final", ""))
        return self.run_id, Admission.RUN_NOW


def voice_app(store, *, drop=None, drive: bool = True):
    app = FastAPI()
    hub = Hub()
    engine = ScriptedRunEngine(hub, store, drop=drop)
    stt = StubSttEngine()
    mount_voice(
        app,
        config=VoiceConfig(debug_frames=True, drive_turns=drive),
        stt_engine=stt,
        tts_engine=StubTtsEngine(),
        engine=engine,
        hub=hub,
        vad_factory=lambda: None,
    )
    return app, stt


def wait_for_stream(stt, timeout: float = 2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if stt.streams:
            return stt.streams[0]
        time.sleep(0.005)
    raise AssertionError("no STT stream opened")


def read_until(ws, kind: str, limit: int = 400):
    for _ in range(limit):
        message = ws.receive()
        if message.get("bytes") is not None:
            continue
        if message.get("text") is None:
            raise AssertionError(f"socket closed before {kind}")
        frame = json.loads(message["text"])
        if frame["type"] == kind:
            return frame
    raise AssertionError(f"no {kind} in {limit} messages")


def speak_one(store, text: str, *, drop=None, drive: bool = True):
    app, stt = voice_app(store, drop=drop, drive=drive)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime?session=reachy") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.final_text = text
        ws.send_json({"type": "commit"})
        read_until(ws, "final")
        read_until(ws, "turn_end")


def test_a_final_with_no_speech_in_it_says_so(tmp_path) -> None:
    """[Part B.1] The path that ends the turn BEFORE any gate: a final with no
    alphanumeric character is never sent as a `chat.send` (`has_speech`, the
    pre-gate carried from `audio_subprocess.py:3643-3655`). That turn produced
    no run either, and it is named in the same `name:verdict` shape.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        speak_one(store, "...")
        rows = null_run_rows(store)
        marks = [
            row for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
            if row["json"].get("event") == "turn_marks"
        ]

    assert len(rows) == 1
    assert rows[0]["gate"] == "gateway:no-speech"
    assert "no alphanumeric character" in rows[0]["reason"]
    assert rows[0]["transcript_chars"] == 3
    assert rows[0]["transcript_words"] == 1
    assert len(marks) == 1
    assert rows[0]["turn_marks_id"] == marks[0]["id"], "written after the marks row, and joined"


def test_a_non_driving_socket_claims_no_cause_it_cannot_know(tmp_path) -> None:
    """[Part B.1] The same empty final, on a socket that would not have
    submitted it.

    `has_speech` governs THIS gateway's `chat.send` and nothing else; the
    `final` frame has already gone to the Pi, and on the deployed `drive=0`
    microphone socket it is the Pi that decides whether the transcript becomes
    a turn. A `gateway:no-speech` row from here would assert a cause this
    socket cannot know -- which is the defect being fixed, not a fix of it.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        speak_one(store, "...", drive=False)
        assert null_run_rows(store) == []
        marks = [
            row["json"] for row in store.query("ledger", where={"source": "gateway"})
            if row["json"].get("event") == "turn_marks"
        ]
    assert len(marks) == 1, "the turn is still on the record; only the cause is withheld"
    assert marks[0]["transcript_chars"] == 3


def test_a_transcript_forwarded_to_the_pi_is_not_a_null_run(tmp_path) -> None:
    """[Part B.1] The one path that looks like a drop and is not.

    The deployed microphone socket runs `drive=0`: it transcribes, sends the
    `final`, and the Pi submits the turn over `/robot`. Its `turn_marks` row
    carries a null run id because the run belongs to another socket -- 131 of
    2026-09-11's 146 null-run marks rows are exactly this -- and that turn is
    on its way to a reply, not dropped. Recording it as a drop would make the
    new rows as useless as the null run id was.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        speak_one(store, "Can you turn the lights off?", drive=False)
        assert null_run_rows(store) == []
        marks = [
            row["json"] for row in store.query("ledger", where={"source": "gateway"})
            if row["json"].get("event") == "turn_marks"
        ]
    assert len(marks) == 1
    assert marks[0]["run_id"] is None and marks[0]["reason"] == "final"


def test_a_driving_socket_writes_its_own_row_with_the_marks_id_on_it(tmp_path) -> None:
    """[Part B.1] The submitter that owns the turn's end owns the row.

    A driving socket (`?drive=1`) hands the turn to the engine in-process, so
    the gate's decision comes back stamped on the `Turn` and the row is written
    in `_finish_turn`, after the `turn_marks` row, with the id it just got
    back. Before this task a gate-dropped turn on this socket produced NO marks
    row at all until the socket closed -- there is no terminal frame to close
    it -- and its marks bled into the next turn's row.
    """
    from brain.turn.why import GateOutcome, RoomSeen

    outcome = GateOutcome(
        gate="floor:classifier:ambient",
        reason="A=0.00 theta=0.58 margin=-0.58",
        room=RoomSeen(n_present=4, fresh_s=90.0, fresh=True, age_s=1.5),
    )
    with Store.open(tmp_path / "hexapod.db") as store:
        speak_one(store, "so then he says, and I quote", drop=outcome)
        gateway = [
            row for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        ]

    marks = [r for r in gateway if r["json"].get("event") == "turn_marks"]
    nulls = [r for r in gateway if r["json"].get("event") == NULL_RUN_EVENT]
    assert len(marks) == 1, "the dropped turn's marks are flushed, not left to bleed"
    assert len(nulls) == 1, "exactly one row, and the gate did not also write it"
    assert marks[0]["id"] < nulls[0]["id"], "the marks row first, so its id exists"
    row = nulls[0]["json"]
    assert row["turn_marks_id"] == marks[0]["id"]
    assert row["gate"] == "floor:classifier:ambient"
    assert row["reason"] == "A=0.00 theta=0.58 margin=-0.58"
    assert (row["transcript_chars"], row["transcript_words"]) == (
        len("so then he says, and I quote"), 7
    )
    assert (row["n_present"], row["n_present_fresh"]) == (4, True)
    assert marks[0]["json"]["run_id"] is None
    assert marks[0]["json"]["reason"] == "gate_drop"


# ==========================================================================
# 3. why a run died
# ==========================================================================


WHY_CASES = [
    ("barge_in", ORIGIN_BODY, WHY_BARGE_IN),
    ("barge-in", ORIGIN_BODY, WHY_BARGE_IN),
    ("preempt", ORIGIN_ENGINE, WHY_VOICE_PREEMPT),
    ("stall-timeout", ORIGIN_ENGINE, WHY_WATCHDOG),
    ("robot-overflow", ORIGIN_ENGINE, WHY_DRIVE_SOCKET),
    ("drive-crash", ORIGIN_BODY, WHY_DRIVE_SOCKET),
    ("superseded-merge", ORIGIN_BODY, WHY_SUPERSEDED),
    ("queue-age-cap", ORIGIN_ENGINE, WHY_QUEUE_AGE_CAP),
    ("shutdown", ORIGIN_ENGINE, WHY_SHUTDOWN),
    ("console-cancel", ORIGIN_CONSOLE, WHY_CONSOLE_CANCEL),
    # A cancel from the console: there is no `engine.abort` caller under
    # `brain/console/` today, so the origin is what will name it on the day
    # one is wired, rather than a reason string back-filled afterwards.
    ("user", ORIGIN_CONSOLE, WHY_CONSOLE_CANCEL),
    # The one that matters most, and the one it would have been easiest to get
    # wrong. RRRobot's `brain_bridge.abort` sends `chat.abort` with NO reason
    # from the decay path, the interrupt path and the ack path alike
    # (`robot/src/rrrobot/brain_bridge.py:472-484`, read-only citation), so
    # the brain defaults it to `user` and the cause is genuinely not on the
    # wire. Calling that a barge-in would be inventing the cause -- which is
    # the defect this task exists to fix, in a new field.
    ("user", ORIGIN_BODY, WHY_BODY_ABORT),
    ("", ORIGIN_BODY, WHY_BODY_ABORT),
    ("something the Pi has not shipped yet", ORIGIN_ENGINE, WHY_UNKNOWN),
]


@pytest.mark.parametrize(("reason", "origin", "expected"), WHY_CASES)
@pytest.mark.asyncio
async def test_abort_why_names_the_cause_and_keeps_the_evidence(reason, origin, expected):
    """[Part B.2] The classifier, pure. A reason that names a cause wins from
    either end; otherwise the origin decides, and `body` becomes `body_abort`
    and not a guess.
    """
    assert abort_why(reason, origin=origin) == expected


@pytest.mark.asyncio
async def test_an_aborted_run_records_the_cause_the_run_id_and_that_it_streamed(
    store, clock
):
    """[Part B.2] "a run that ends `ABORTED` writes one ledger row with `why`
    ..., the run id, and whether it had streamed".

    107 of the 193 aborted runs since 2026-09-06 had already begun streaming.
    `tts_cancel` -- the string 55 of them left on a `turn_marks` row -- names
    what happened to the synthesis, not why the run died, and this row is
    deliberately not another field of that kind.
    """
    gateway = ScriptedGateway([TextDelta(text="half a sent"), ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1", via="voice"))
    await engine.drain()

    assert await engine.abort("reachy", run_id, reason="user", origin=ORIGIN_BODY) is True
    await engine.drain()

    rows = aborted_rows(store)
    assert len(rows) == 1, "one row per aborted run"
    row = rows[0]
    assert row["run_id"] == run_id
    assert row["session_id"] == "reachy"
    assert row["why"] == WHY_BODY_ABORT
    assert row["reason"] == "user", "the raw string is kept, so the classification is auditable"
    assert row["origin"] == ORIGIN_BODY
    assert row["streamed"] is True
    assert row["deltas"] >= 1, "the evidence behind the boolean"
    assert row["chars"] == len("half a sent")
    assert row["ttft_ms"] is not None
    assert row["total_ms"] is not None
    assert row["client_msg_id"] == "m1"
    assert row["via"] == "voice"

    states = [r["state"] for r in store.query("runs", where={"run_id": run_id}, order="id asc")]
    assert states[-1] == RunState.ABORTED.stored, "the terminal itself is unchanged"


@pytest.mark.asyncio
async def test_a_run_aborted_before_its_first_token_says_it_never_streamed(store, clock):
    """[Part B.2] The other half of the required field: 86 of the 193 died
    before a token, and "the reply died before it started" and "the reply died
    mid-sentence" are different faults with the same terminal.
    """
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    run_id, _ = await engine.submit(Turn(text="hello"))
    await engine.drain()

    await engine.abort("reachy", run_id, reason="stall-timeout")
    await engine.drain()

    row = aborted_rows(store)[0]
    assert row["why"] == WHY_WATCHDOG
    assert row["streamed"] is False
    assert (row["deltas"], row["chars"], row["ttft_ms"]) == (0, 0, None)


@pytest.mark.asyncio
async def test_a_terminal_that_is_not_an_abort_writes_no_row(store, clock):
    """[Part B.2] `FINAL`, `SILENT` and `ERROR` all leave their evidence on the
    `runs` row already. A row per run for a fact that is a column is noise."""
    gateway = ScriptedGateway([TextDelta(text="all done")])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    run_id, _ = await engine.submit(Turn(text="hello"))
    await engine.drain()

    states = [r["state"] for r in store.query("runs", where={"run_id": run_id}, order="id asc")]
    assert states[-1] == RunState.FINAL.stored
    assert aborted_rows(store) == []


@pytest.mark.asyncio
async def test_an_abort_that_is_a_silent_no_op_records_nothing(store, clock):
    """[Part B.2] Contract 3.2: an abort naming a run that is not this
    session's active, non-terminal run does nothing and sends nothing. It must
    also write nothing, or the breakdown counts aborts that never happened.
    """
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    await engine.submit(Turn(text="one"))
    await engine.drain()

    assert await engine.abort("reachy", "rdeadbeefdead") is False
    assert await engine.abort("nobody") is False
    assert aborted_rows(store) == []


@pytest.mark.asyncio
async def test_aborting_twice_still_records_one_row(store, clock):
    """[Part B.2] `_finalize` is idempotent and so is its record: a second
    abort of the same run is a no-op, not a second row in the breakdown."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    run_id, _ = await engine.submit(Turn(text="one"))
    await engine.drain()

    await engine.abort("reachy", run_id, reason="barge_in", origin=ORIGIN_BODY)
    await engine.abort("reachy", run_id, reason="barge_in", origin=ORIGIN_BODY)
    await engine.drain()

    rows = aborted_rows(store)
    assert len(rows) == 1
    assert rows[0]["why"] == WHY_BARGE_IN


@pytest.mark.asyncio
async def test_a_superseded_merge_abort_is_counted_even_though_it_persists_no_turn(
    store, clock
):
    """[Part B.2] `_finalize` skips the assistant row for a `superseded-merge`
    abort -- "its half-reply stub is noise" -- but the abort still happened and
    still belongs in the breakdown, so the record is written outside that
    branch.
    """
    gateway = ScriptedGateway([TextDelta(text="half "), ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    run_id, _ = await engine.submit(Turn(text="hello"))
    await engine.drain()

    await engine.abort("reachy", run_id, reason="superseded-merge", origin=ORIGIN_BODY)
    await engine.drain()

    assert [r["role"] for r in store.query("turns", where={"run_id": run_id})] == ["user"]
    row = aborted_rows(store)[0]
    assert row["why"] == WHY_SUPERSEDED
    assert row["streamed"] is True


@pytest.mark.asyncio
async def test_a_queued_turn_that_ages_out_is_recorded_without_a_run(store, clock):
    """[Part B.2] The one `ABORTED` terminal that never goes through
    `_finalize`: the depth-1 queue slot's age cap. It had no `Run` at all, so
    `streamed` is structurally False and there is nothing else to report.
    """
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    await engine.submit(Turn(text="one", client_msg_id="m1"))
    await engine.drain()
    await engine.submit(Turn(text="two", client_msg_id="m2"))
    await engine.drain()

    clock.advance(engine.queue_age_cap_s + 1.0)
    await engine.submit(Turn(text="three", client_msg_id="m3"))
    await engine.drain()

    rows = [r for r in aborted_rows(store) if r["why"] == WHY_QUEUE_AGE_CAP]
    assert len(rows) == 1, "the aged-out queued turn is in the breakdown"
    assert rows[0]["streamed"] is False
    assert rows[0]["run_id"].startswith("r")
    assert rows[0]["gate"] == "queue-age-cap"


# ==========================================================================
# 4. what was heard, and whether the robot was audible (Part B.3's follow-up)
# ==========================================================================
#
# Part B.3's finding, from the first live day of `why`: Ryan's session,
# 20:16:13Z-20:42:23Z, 187 turns and **143 aborts**, every one
# `why=body_abort reason=user`, against 210 STT `speech_end` finals. `why`
# gave one answer to all 143 and three readings fit them equally well --
# Ryan barging deliberately, the room being picked up, or the robot hearing
# itself -- and **Part C's queue cannot be designed until they separate**,
# because under the second reading that queue discards the robot's reply
# whenever the room is noisy.
#
# These tests pin the fields that separate them, and the property that makes
# the text trustworthy: `heard_chars` is the FULL length and is taken from the
# same string the bounded `heard_text` is sliced from, so the two cannot
# disagree by construction. That is `ClauseMark.text`'s property, carried over
# deliberately -- it is the reason tonight's speaker-side question was
# answerable at all.


@pytest.fixture(autouse=True)
def heard_registry():
    """`heard.HEARD` is process-wide, exactly as `pacing.PROGRESS` is. Empty
    it around every test in this file so no session's last utterance leaks
    into another test's abort row."""
    HEARD.clear()
    yield HEARD
    HEARD.clear()


def speaker(**fields):
    """Attach a stand-in for the speaking socket's probe, and return it."""
    state = Speaking(**fields)
    HEARD.attach_speaker("reachy", lambda: state)
    return state


async def abort_one(store, clock, *, reason="user", origin=ORIGIN_BODY, text="half a sent"):
    """One run, aborted. Returns its `run_aborted` row."""
    gateway = ScriptedGateway([TextDelta(text=text), ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    run_id, _ = await engine.submit(Turn(text="hello", via="voice"))
    await engine.drain()
    await engine.abort("reachy", run_id, reason=reason, origin=origin)
    await engine.drain()
    rows = aborted_rows(store)
    assert len(rows) == 1
    return rows[0]


# -- the property: the text and its length cannot disagree -----------------


@pytest.mark.parametrize(
    "chars",
    [0, 1, 12, HEARD_TEXT_MAX_CHARS - 1, HEARD_TEXT_MAX_CHARS, HEARD_TEXT_MAX_CHARS + 1, 1000],
)
def test_heard_text_is_bounded_and_heard_chars_is_the_full_length(chars):
    """[B.3 follow-up] **The property this record is built on.**

    `ClauseMark.as_row` settled the same class of question for the speaker
    side: the row carries the text bounded, a `*_truncated` bool, and the full
    length as a separate unbounded integer taken FROM THE SAME STRING. 446
    `tts_trace` rows had recorded `chars` and no text, and `"Ryan. Eighteen."`
    and `"Ryan. [EMOTION:"` are both exactly fifteen characters -- a count
    that cannot be checked against the words it counted is not evidence.

    So, on every length across the bound: the stored text is the first
    `HEARD_TEXT_MAX_CHARS` characters and no more, `heard_chars` is the length
    of the WHOLE utterance, and `heard_text_truncated` says exactly when the
    two differ.
    """
    said = "x" * chars
    row = Listening(heard=Heard(text=said, final=True), heard_ms=0.0).as_json()

    assert row["heard_chars"] == chars == len(said), "the full, unbounded length"
    assert len(row["heard_text"]) == min(chars, HEARD_TEXT_MAX_CHARS), "bounded"
    assert said.startswith(row["heard_text"]), "the bound is a prefix, never a summary"
    assert row["heard_text_truncated"] is (chars > HEARD_TEXT_MAX_CHARS)
    # The one that makes it a property and not a coincidence: whatever was
    # stored, the count describes the utterance and the text is a prefix of it.
    assert row["heard_chars"] >= len(row["heard_text"])


def test_heard_chars_counts_the_utterance_the_row_shows_a_prefix_of():
    """[B.3 follow-up] The failure mode the property exists to make
    impossible: a long utterance whose row would otherwise say 200.

    A 15 s turn (`max_speech_s`) is far more speech than 200 characters, and
    the row has to be able to say "this was a paragraph of room conversation"
    without carrying the paragraph.
    """
    said = "so then he says, and I quote, " * 20
    row = Listening(heard=Heard(text=said, final=True), heard_ms=0.0).as_json()

    assert row["heard_chars"] == 600
    assert row["heard_text_truncated"] is True
    assert len(row["heard_text"]) == HEARD_TEXT_MAX_CHARS
    assert row["heard_words"] == len(said.split()) == 140
    assert row["heard_chars"] != len(row["heard_text"]), "the count is not the slice's"


def test_nothing_heard_is_a_null_and_not_a_zero():
    """[B.3 follow-up] An abort with no utterance behind it at all -- and 143
    of 143 rows saying `heard_chars = 0` would have been indistinguishable
    from 143 empty transcripts.
    """
    row = Listening().as_json()
    assert row["heard_chars"] is None
    assert row["heard_text"] is None
    assert row["heard_kind"] is None
    assert row["heard_while_speaking"] is None
    assert row["heard_text_truncated"] is False
    assert row["speaking"] is False, "'not speaking' is an answer; null would not be"


# -- what was heard, on the row ------------------------------------------


@pytest.mark.asyncio
async def test_an_abort_says_what_was_heard_when_and_off_which_socket(store, clock):
    """[B.3 follow-up] The four fields of "what was heard": the text, whether
    it was a final or a partial, the socket it came off, and how long before
    the abort it landed.

    Without the last of these, 143 aborts and 210 finals are two counts that
    cannot be put next to each other.
    """
    HEARD.note_heard(
        "reachy", text="Reachy, stop.", final=True, socket_id="a1b2c3d4", at=time.monotonic() - 0.4
    )
    row = await abort_one(store, clock)

    assert row["heard_text"] == "Reachy, stop."
    assert row["heard_chars"] == 13
    assert row["heard_words"] == 2
    assert row["heard_kind"] == "final"
    assert row["heard_socket_id"] == "a1b2c3d4"
    assert 300.0 <= row["heard_ms_before_abort"] <= 3_000.0
    assert row["why"] == WHY_BODY_ABORT, "`why` is unchanged and still answers"


@pytest.mark.asyncio
async def test_a_partial_and_a_final_are_told_apart(store, clock):
    """[B.3 follow-up] A barge lands on the speech ONSET, long before the
    final: contract 5.7 cancels on the VAD's `speech_start`. So the thing
    nearest most aborts is a partial, and a row that could not say so would
    make "the utterance was two words" mean two different things.
    """
    HEARD.note_heard("reachy", text="no wait", final=False, socket_id="ff00ff00")
    row = await abort_one(store, clock)

    assert row["heard_kind"] == "partial"
    assert row["heard_text"] == "no wait"


@pytest.mark.asyncio
async def test_the_newest_utterance_is_the_one_on_the_row(store, clock):
    """[B.3 follow-up] "nearest *before* the abort". 32 of the 143 aborts
    landed within 2 s of the previous one, so which utterance the row means
    is not academic.
    """
    HEARD.note_heard("reachy", text="the first thing", final=True, socket_id="s1")
    HEARD.note_heard("reachy", text="the second thing", final=False, socket_id="s2")
    row = await abort_one(store, clock)

    assert row["heard_text"] == "the second thing"
    assert row["heard_socket_id"] == "s2"
    assert row["heard_kind"] == "partial"


def test_an_empty_partial_does_not_displace_the_words_that_were_said():
    """[B.3 follow-up] The STT emits partials that transcribe to nothing.
    Letting one become "the thing heard nearest the abort" would hide the
    utterance the abort is actually about.
    """
    HEARD.note_heard("reachy", text="turn the lights off", final=True, socket_id="s1")
    HEARD.note_heard("reachy", text="   ", final=False, socket_id="s1")

    assert HEARD.snapshot("reachy").as_json()["heard_text"] == "turn the lights off"


@pytest.mark.asyncio
async def test_one_session_cannot_answer_for_another(store, clock):
    """[B.3 follow-up] The registry is keyed by session. `reachy` is Ryan's
    live conversation and the console's own session is not it.
    """
    HEARD.note_heard("console", text="somebody else entirely", final=True, socket_id="s9")
    row = await abort_one(store, clock)

    assert row["session_id"] == "reachy"
    assert row["heard_text"] is None


# -- whether the robot was audible ----------------------------------------


@pytest.mark.asyncio
async def test_an_abort_says_the_robot_was_speaking_and_how_far_in(store, clock):
    """[B.3 follow-up] "was the robot's own audio playing when the abort
    landed, and if so how far into the reply".

    88 of the 143 had begun speaking and 55 had no audio at all, which is what
    ruled self-barge out as the WHOLE story and left it in as a part. The
    clause index is here because "it was cut in clause 0" and "it was cut in
    clause 7" are different events with the same `streamed: true`.
    """
    speaker(playing=True, audio_ms=1_240, elapsed_ms=1_310, clause_index=2)
    HEARD.note_heard("reachy", text="actually never mind", final=False, socket_id="s1")
    row = await abort_one(store, clock)

    assert row["speaking"] is True
    assert row["speaking_audio_ms"] == 1_240
    assert row["speaking_elapsed_ms"] == 1_310
    assert row["speaking_clause_index"] == 2


@pytest.mark.asyncio
async def test_a_silent_robot_reports_no_position_in_a_reply(store, clock):
    """[B.3 follow-up] "IF so, how far in". The numbers a socket still holds
    between replies describe the reply it finished, not this abort, and a
    `speaking_audio_ms` beside `speaking: false` would be read as the second.
    """
    speaker(playing=False, audio_ms=4_000, elapsed_ms=4_100, clause_index=9)
    row = await abort_one(store, clock)

    assert row["speaking"] is False
    assert row["speaking_audio_ms"] is None
    assert row["speaking_elapsed_ms"] is None
    assert row["speaking_clause_index"] is None


@pytest.mark.asyncio
async def test_a_speaking_probe_that_fails_costs_the_turn_nothing(store, clock):
    """[B.3 follow-up] Rules 1, and `why.write_row`'s own bargain: a record is
    never worth a turn. A probe that raises answers "not speaking" and the
    abort is recorded regardless.
    """
    def broken() -> Speaking:
        raise RuntimeError("the speaking socket went away mid-read")

    HEARD.attach_speaker("reachy", broken)
    HEARD.note_heard("reachy", text="stop", final=True, socket_id="s1")
    row = await abort_one(store, clock)

    assert row["speaking"] is False
    assert row["heard_text"] == "stop", "the half that still worked is still on the row"


def test_an_utterance_heard_while_the_robot_was_audible_says_so():
    """[B.3 follow-up] **Reading 3's own field, and why it is taken at the
    utterance rather than at the abort.**

    The gateway's own barge-in cancels the audio on the speech ONSET
    (`session.py:_barge_in`), which can be a beat before the Pi's `chat.abort`
    reaches the engine. Read at the abort, a self-echo that the gateway had
    already silenced looks exactly like speech in a quiet room; read at the
    utterance it does not.
    """
    speaker(playing=True, audio_ms=800, elapsed_ms=820, clause_index=1)
    HEARD.note_heard("reachy", text="...and the second thing is", final=False, socket_id="s1")
    heard_while_audible = HEARD.snapshot("reachy").as_json()

    # The robot then stops, and only afterwards does the abort land.
    HEARD.attach_speaker("reachy", lambda: Speaking(playing=False))
    at_the_abort = HEARD.snapshot("reachy").as_json()

    assert heard_while_audible["heard_while_speaking"] is True
    assert at_the_abort["heard_while_speaking"] is True, "the utterance's own instant, kept"
    assert at_the_abort["speaking"] is False, "the abort's instant, and not the same fact"


def test_the_speaking_probe_is_asked_at_the_abort_not_pushed_ahead_of_it():
    """[B.3 follow-up] `speaking_audio_ms` has to be the audio that had really
    gone out by the abort. A value pushed when the audio started would say
    zero on every row.
    """
    played = {"ms": 0}
    HEARD.attach_speaker("reachy", lambda: Speaking(playing=True, audio_ms=played["ms"]))

    assert HEARD.snapshot("reachy").as_json()["speaking_audio_ms"] == 0
    played["ms"] = 2_600
    assert HEARD.snapshot("reachy").as_json()["speaking_audio_ms"] == 2_600


def test_a_closing_socket_cannot_unhook_the_one_that_replaced_it():
    """[B.3 follow-up] The Pi opens one socket per reply (contract 2.3), so
    the previous reply's socket very often closes AFTER the next one has
    started speaking. `SpeechProgressRegistry.detach`'s rule, and the same
    reason.
    """
    first = lambda: Speaking(playing=True, audio_ms=1)  # noqa: E731
    second = lambda: Speaking(playing=True, audio_ms=2)  # noqa: E731
    HEARD.attach_speaker("reachy", first)
    HEARD.attach_speaker("reachy", second)

    HEARD.detach_speaker("reachy", first)
    assert HEARD.speaking("reachy").audio_ms == 2, "the live speaker is still attached"

    HEARD.detach_speaker("reachy", second)
    assert HEARD.speaking("reachy") == Speaking(), "and its own detach does land"


# -- every existing field is unchanged ------------------------------------


def test_why_and_every_field_that_existed_this_morning_are_untouched():
    """[B.3 follow-up] The 143 rows from 2026-09-11 have to stay comparable
    with tomorrow's. The new fields are BESIDE `why`, never inside it.
    """
    before = why_module.build_aborted_row(
        run_id="r1", session_id="reachy", reason="user", origin=ORIGIN_BODY,
        streamed=True, deltas=18, chars=80, ttft_ms=814, total_ms=3060,
        trigger="voice", via="robot", client_msg_id="m1", gate="floor:solo",
    )
    after = why_module.build_aborted_row(
        run_id="r1", session_id="reachy", reason="user", origin=ORIGIN_BODY,
        streamed=True, deltas=18, chars=80, ttft_ms=814, total_ms=3060,
        trigger="voice", via="robot", client_msg_id="m1", gate="floor:solo",
        listening=Listening(heard=Heard(text="stop", final=True, socket_id="s1"), heard_ms=210.0),
    )
    old_keys = (
        "event", "run_id", "session_id", "why", "reason", "origin", "streamed",
        "deltas", "chars", "ttft_ms", "total_ms", "trigger", "via", "client_msg_id", "gate",
    )
    assert {k: before[k] for k in old_keys} == {k: after[k] for k in old_keys}
    assert before["why"] == WHY_BODY_ABORT
    assert set(after) - set(before) == set(), "the fields are on every row, listening or not"


@pytest.mark.asyncio
async def test_the_queue_age_cap_row_carries_them_too(store, clock):
    """[B.3 follow-up] "on EVERY aborted run". The age cap is the one
    `ABORTED` terminal that never reaches `_finalize`, and Part C's queue is
    exactly the mechanism that will produce more of them.
    """
    speaker(playing=True, audio_ms=900, elapsed_ms=910, clause_index=0)
    HEARD.note_heard("reachy", text="and another thing", final=True, socket_id="s1")

    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine = RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=clock,
                       merge_window_s=0.0)  # task 48 Part B: the queue path
    await engine.submit(Turn(text="one", client_msg_id="m1"))
    await engine.drain()
    await engine.submit(Turn(text="two", client_msg_id="m2"))
    await engine.drain()
    clock.advance(engine.queue_age_cap_s + 1.0)
    await engine.submit(Turn(text="three", client_msg_id="m3"))
    await engine.drain()

    row = next(r for r in aborted_rows(store) if r["why"] == WHY_QUEUE_AGE_CAP)
    assert row["heard_text"] == "and another thing"
    assert row["speaking"] is True
    assert row["speaking_clause_index"] == 0


# -- the three readings, from one query -----------------------------------


@pytest.mark.asyncio
async def test_the_three_readings_are_countable_from_one_query(tmp_path, clock):
    """[B.3 follow-up] **The requirement, tested as it will be used.**

    Part B.3: three readings fit the 143 rows equally well and the ledger
    cannot separate them. This is that same query, over rows in the shape the
    engine writes, with stdlib `sqlite3` and no join -- `bench/30/gx10-1/
    null_run_report.py` reads the store exactly this way.
    """
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        engine = RunEngine(
            store=store,
            gateway=ScriptedGateway([ScriptedGateway.Hang()]),
            broadcast=Sink(),
            clock=clock,
        )
        # Reading 3: the robot hearing its own voice.
        speaker(playing=True, audio_ms=1_500, elapsed_ms=1_520, clause_index=3)
        for text in ("and the second thing is", "which is why the legs"):
            HEARD.note_heard("reachy", text=text, final=False, socket_id="echo")
            run_id, _ = await engine.submit(Turn(text="hi"))
            await engine.drain()
            await engine.abort("reachy", run_id, reason="user", origin=ORIGIN_BODY)
            await engine.drain()
        # Reading 1: a deliberate barge, with the robot silent.
        HEARD.attach_speaker("reachy", lambda: Speaking(playing=False))
        HEARD.note_heard("reachy", text="Reachy, stop.", final=True, socket_id="mic")
        run_id, _ = await engine.submit(Turn(text="hi"))
        await engine.drain()
        await engine.abort("reachy", run_id, reason="user", origin=ORIGIN_BODY)
        await engine.drain()
        # Reading 2: the room, not the robot -- nobody addressing it.
        HEARD.note_heard(
            "reachy", text="no I told him Tuesday, he said the same thing", final=True,
            socket_id="mic",
        )
        run_id, _ = await engine.submit(Turn(text="hi"))
        await engine.drain()
        await engine.abort("reachy", run_id, reason="user", origin=ORIGIN_BODY)
        await engine.drain()

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        counted = conn.execute(
            """
            select json_extract(json,'$.heard_while_speaking') as self_audible,
                   json_extract(json,'$.heard_kind')           as kind,
                   count(*)                                    as aborts,
                   max(json_extract(json,'$.heard_chars'))     as longest
              from ledger
             where source='gateway'
               and json_extract(json,'$.event')='run_aborted'
             group by self_audible, kind
             order by self_audible desc, kind
            """
        ).fetchall()
    finally:
        conn.close()

    # Reading 3 is a COUNT, not an inference: two aborts, both partials, both
    # with the robot's own audio in the room when the microphone heard them.
    assert (1, "partial", 2) == counted[0][:3]
    # Readings 1 and 2 are the other bucket and split on the text, which is
    # on the row: a directed barge against a sentence of room conversation.
    assert (0, "final", 2) == counted[1][:3]
    assert counted[1][3] == len("no I told him Tuesday, he said the same thing")
    assert len(counted) == 2, "and nothing falls outside the three"


# -- the microphone socket really writes it -------------------------------


def test_the_microphone_socket_records_what_it_heard_on_the_session(tmp_path) -> None:
    """[B.3 follow-up] End to end through a real `/v1/realtime` socket: the
    STT final reaches the registry with this socket's own id on it.

    `_commit` and not `_on_stt_event` is the path a turn's final takes, which
    is why both call `_note_heard`.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        speak_one(store, "Can you turn the lights off?", drive=False)

    row = HEARD.snapshot("reachy").as_json()
    assert row["heard_text"] == "Can you turn the lights off?"
    assert row["heard_kind"] == "final"
    assert row["heard_socket_id"] and len(row["heard_socket_id"]) == 8, "`secrets.token_hex(4)`"
    assert row["speaking"] is False, "the socket closed, so nothing answers for the audio"


@pytest.mark.asyncio
async def test_a_speaking_socket_answers_for_the_audio_until_it_closes() -> None:
    """[B.3 follow-up] The speaking half, on a real `VoiceSession`: the probe
    is registered when the first PCM frame goes out, it reports this reply's
    own position, and `aclose` takes it away.
    """
    sent: list[dict] = []

    async def send_json(frame):
        sent.append(frame)

    async def send_bytes(_data):
        return None

    session = VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(),
        session_id="reachy",
    )
    assert HEARD.speaking("reachy") == Speaking(), "nothing answers before any audio"

    session._clause_index = 2
    await session._begin_audio()
    session._pcm_bytes = 24_000 * 2  # one second at the stub's sample rate

    state = HEARD.speaking("reachy")
    assert state.playing is True
    assert state.audio_ms == 1_000, "`_audio_ms`, the same count `turn_marks` uses"
    assert state.elapsed_ms is not None and state.elapsed_ms >= 0
    assert state.clause_index == 2
    assert [f["type"] for f in sent] == ["audio.start"], "the protocol is unchanged"

    await session.aclose()
    assert HEARD.speaking("reachy") == Speaking(), "a closed socket answers for nothing"
