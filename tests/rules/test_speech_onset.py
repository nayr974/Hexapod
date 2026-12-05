"""Task 54 Part C: the speech-onset channel, as SEQUENCES the robot walks.

WHAT THIS FILE IS AND WHAT IT IS NOT. It is not a test that `busy()` returns
True after something set busy; CLAUDE.md calls that a test of an assignment.
It is the seven sequences the task names, driven end to end through the real
objects: the real `SileroVad` double's `on_onset` wiring inside a real
`VoiceSession`, the real `OnsetWriter`, a real file, the real `OnsetReader`,
and a real `RunEngine` whose `_append_run_row` is the only thing that clears
the state. Four of the seven live here; the three that need SEV's stage and a
socket live in `test_sev_speech_onset.py`.

  1. a fresh gateway process with no turn yet reads NOT BUSY      (section 1)
  2. an onset with no run row yet reads BUSY                      (section 2)
  5. the busy state clears at the chosen end point                (section 3)
  6. a stale state file from a DEAD PID reads NOT BUSY            (section 4)
  7. the switch off restores today's behaviour                    (section 5)

SECTION 2 CARRIES THE CONTROL THAT IS THE WHOLE REASON FOR THE REBUILD. At the
same instant the new channel says BUSY, a real `gist.SpeechProbe` over a store
with no `runs` row says NOT busy -- which is results 52 Part D stage 1's 2,638
ms p50 lag in a form a test can hold. Without that control, "the reader says
busy" is a test of the writer and nothing more.

SECTION 4 CARRIES THE CONTROL THAT DISTINGUISHES A CONJUNCTION FROM A
DISJUNCTION. The rule is stale AND the PID gone. A test that only asserted
"old file -> not busy" would pass with the rule broken to an OR, so the old
file whose writer is ALIVE is here as its own case, and so is the fresh file
whose writer is dead. Three cases, one rule.

THE STATE FILE IS NEVER THE LIVE ONE. Every path here comes from `tmp_path`.
`tests/conftest.py` additionally points `BRAIN_SPEECH_ONSET_PATH` and
`PERCEPTION_SEV_ONSET_PATH` at the run's own directory before any module is
imported, because the writer is a process singleton built on first use; a
suite run on gx10-1 that wrote `/run/user/1000/hexapod/speech-onset.json`
would hold or abort the robot's REAL describes for up to the ceiling. Section
0 asserts that redirect is in force rather than trusting it.

Each assertion here was run once against an input or a mutant that must fail
it; what was broken and what the failure said is in
`bench/54/gx10-1/C/seen-to-fail.md`, and the mutants are
`bench/54/gx10-1/C/mutants54.py`.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time

import pytest
from brain.gateway_voice import (
    StubSttEngine,
    StubTtsEngine,
    VoiceConfig,
    VoiceSession,
)
from brain.gateway_voice.marks import store_marks_sink
from brain.gateway_voice.vad import WINDOW, ScriptedVad
from brain.row_keys import (
    ONSET_BUSY,
    ONSET_DEADLINE_WALL,
    ONSET_FILENAME,
    ONSET_FIRST_VOICED_WALL,
    ONSET_OPEN_WALL,
    ONSET_PID,
    ONSET_REASON,
    ONSET_REASON_CEILING,
    ONSET_REASON_FIRST_DELTA,
    ONSET_REASON_RUN_TERMINAL,
    ONSET_REASON_SPEECH,
    ONSET_REASON_START,
    ONSET_RUN_ID,
    ONSET_SCHEMA,
    ONSET_SEQ,
    ONSET_SESSION_ID,
    ONSET_VERSION,
    ONSET_WRITTEN_WALL,
)
from brain.speech_onset import (
    CEILING_S,
    END_FINAL,
    END_FIRST_DELTA,
    OnsetWriter,
    set_writer,
)
from brain.store import Store
from brain.turn import ManualClock, RunEngine, RunState, Turn
from perception.gist import SpeechProbe
from perception.speech_onset import (
    NOT_BUSY_QUIET,
    NOT_BUSY_SCHEMA,
    NOT_BUSY_STALE,
    NOT_BUSY_TIMEOUT,
    NOT_BUSY_UNPARSEABLE,
    NOT_BUSY_UNREADABLE,
    STALE_S,
    OnsetReader,
)

#: One VAD window of PCM16LE, the unit `ScriptedVad` counts in.
FRAME_BYTES = WINDOW * 2


# =====================================================================
# section 0: the harness, and the guard on the live file
# =====================================================================


@pytest.fixture
def state_path(tmp_path):
    """The channel, under the test's own directory. NEVER the runtime dir."""
    return str(tmp_path / ONSET_FILENAME)


@pytest.fixture
def writer(state_path):
    """A real `OnsetWriter`, installed as the process singleton.

    Installed rather than injected because the two taps that matter --
    `VoiceSession.__init__` and `RunEngine._append_run_row` -- reach the
    writer through `speech_onset.writer()`, and a test that handed each of
    them its own object would exercise neither wire.
    """
    one = OnsetWriter(state_path)
    previous = set_writer(one)
    try:
        yield one
    finally:
        set_writer(previous)


@pytest.fixture
def reader(state_path):
    return OnsetReader(state_path)


def _obj(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.loads(handle.read())


def _dead_pid() -> int:
    """A PID that is certainly gone: a child run to completion and reaped.

    `os.kill(pid, 0)` on it raises `ProcessLookupError`, which is exactly the
    signal `_pid_alive` reads. Nothing is killed here -- the child exits on
    its own -- so the box's kill-by-PID-only rule is not in play.
    """
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    pid = child.pid
    # THE PREMISE, ASSERTED: a PID the kernel has handed back out would make
    # the stale test pass for the wrong reason, and the whole point of section
    # 4 is that it is the PID and not the age that answers.
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    return pid


class _Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data) -> None:  # pragma: no cover - no TTS here
        pass


def voice_session(store, session_id: str = "reachy"):
    """A real `VoiceSession` with a real `ScriptedVad`.

    `session.__init__` does the wiring (`vad.on_onset = self._note_onset`),
    not the test: this is the production wire, and it is the only thing that
    connects the VAD's open to the writer.
    """
    vad = ScriptedVad()
    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(),
        ledger=store_marks_sink(store),
        session_id=session_id,
        vad=vad,
    )
    return session, vad


async def speak(session, vad, frames: int = 4) -> None:
    """A turn's opening, up the real `on_binary` path.

    `ScriptedVad.emit` queues the event and `feed` fires `on_onset` as it
    returns it, which is where the live `SileroVad` fires it -- `vad.py:278`,
    the line that sets `_triggered`, before `speech_start` is even appended.
    """
    vad.emit("speech_start")
    for _ in range(frames):
        await session.on_binary(b"\x00\x01" * WINDOW)
    for _ in range(4):
        await asyncio.sleep(0)


def test_the_conftest_redirect_is_in_force_and_is_not_the_runtime_path():
    """SECTION 0. The redirect is load-bearing, so it is asserted, not assumed.

    Without it the writer's singleton would be built from the environment on
    first use and would publish `$XDG_RUNTIME_DIR/hexapod/speech-onset.json`
    -- the file perception's SEV stage reads on the live robot. A suite run
    beside the robot would then hold or abort Ryan's real describes.
    """
    live = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/run/user/1000"),
                        "hexapod", ONSET_FILENAME)
    for name in ("BRAIN_SPEECH_ONSET_PATH", "PERCEPTION_SEV_ONSET_PATH"):
        value = os.environ.get(name)
        assert value, f"{name} is unset: the suite would write the live state"
        assert value != live, f"{name} points at the LIVE state file"
    assert os.environ["BRAIN_SPEECH_ONSET_PATH"] == \
        os.environ["PERCEPTION_SEV_ONSET_PATH"], (
        "the two ends must be redirected to the SAME file or the redirect "
        "hides a channel that would not work")


# =====================================================================
# section 1: SEQUENCE 1 -- a fresh gateway process with no turn yet
# =====================================================================


def test_a_fresh_gateway_process_with_no_turn_yet_reads_not_busy(writer, reader,
                                                                 state_path):
    """And it reads it from a ROW, not from a missing file.

    `app.py` calls `start()` once, where the voice gateway is mounted. The
    distinction the row buys is between "the writer is up and quiet" and
    "there is no writer at all", which a missing file cannot make.
    """
    before = reader.read()
    assert before.busy is False
    assert before.reason == NOT_BUSY_UNREADABLE, (
        "with no writer at all the verdict must say so")

    writer.start()

    after = reader.read()
    assert after.busy is False
    assert after.reason == NOT_BUSY_QUIET, (
        "a started writer must read `quiet`, not `no_state`")
    assert after.pid == os.getpid()
    on_disk = _obj(state_path)
    assert on_disk[ONSET_VERSION] == ONSET_SCHEMA
    assert on_disk[ONSET_BUSY] is False
    assert on_disk[ONSET_REASON] == ONSET_REASON_START
    assert on_disk[ONSET_SEQ] == 0
    assert on_disk[ONSET_FIRST_VOICED_WALL] is None
    assert reader.missing == 1 and reader.busy_reads == 0


@pytest.mark.asyncio
async def test_a_mounted_gateway_with_a_live_session_is_still_quiet(
        tmp_path, writer, reader):
    """THE CONTROL FOR SEQUENCE 1, and it is the one that could be skipped.

    "Not busy before a turn" is trivially true of a writer nobody called. It
    is worth asserting only against a gateway that has been MOUNTED and has a
    live session wired to it -- the state a fresh brain is actually in, and
    the state in which a describe must still be allowed out.
    """
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, _vad = voice_session(store)
        assert session._onset is writer, (
            "the session must take the PROCESS writer, not build its own")
        state = reader.read()
        assert state.busy is False and state.reason == NOT_BUSY_QUIET
        assert writer.onsets == 0
        assert writer.writes == 1, "mounting a session must write nothing"


# =====================================================================
# section 2: SEQUENCE 2 -- an onset with no run row yet reads BUSY
# =====================================================================


@pytest.mark.asyncio
async def test_an_onset_with_no_run_row_yet_reads_busy(tmp_path, writer, reader,
                                                       state_path):
    """THE WHOLE POINT OF THE REBUILD, driven through the real wire.

    The audio goes up `VoiceSession.on_binary`, the VAD opens, and
    `session.__init__`'s own `vad.on_onset = self._note_onset` carries it to
    the writer. No run has been submitted, so there is no `runs` row of any
    kind -- and the channel still answers BUSY.
    """
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = voice_session(store)
        assert reader.read().busy is False
        await speak(session, vad)

        state = reader.read()
        assert state.busy is True, "the onset did not reach the reader"
        assert state.reason == ONSET_REASON_SPEECH
        assert state.session_id == "reachy"
        assert state.run_id is None, "no run has been submitted"
        assert state.seq == 1
        assert state.pid == os.getpid()
        assert store.query("runs") == [], "the premise: there is no runs row"

        # THE LATENCY, per event, which is what the row carries to Part D.
        # The bound is loose on purpose and the number is what is read: the
        # claim under test is "the answer is available in the same breath",
        # against a `SpeechProbe` that results 52 Part D stage 1 measured
        # 2,638 ms p50 behind the first voiced frame.
        assert state.onset_to_read_ms is not None
        assert 0.0 <= state.onset_to_read_ms < 250.0, (
            f"onset to read was {state.onset_to_read_ms} ms")
        assert 0.0 < state.read_us < 20_000.0, f"the read cost {state.read_us} us"

        on_disk = _obj(state_path)
        assert on_disk[ONSET_BUSY] is True
        assert on_disk[ONSET_FIRST_VOICED_WALL] is not None
        assert on_disk[ONSET_OPEN_WALL] is not None
        assert on_disk[ONSET_SESSION_ID] == "reachy"
        # The two stamps are taken at the same point of the same loop and
        # neither is reconstructed from the other, so the open is never
        # BEFORE the first voiced frame.
        assert on_disk[ONSET_OPEN_WALL] >= on_disk[ONSET_FIRST_VOICED_WALL]
        assert on_disk[ONSET_DEADLINE_WALL] == pytest.approx(
            on_disk[ONSET_OPEN_WALL] + CEILING_S)
        # The write stamp is the staleness rule's input and is taken at the
        # write, not at the onset, so a rewrite refreshes it.
        assert on_disk[ONSET_WRITTEN_WALL] >= on_disk[ONSET_OPEN_WALL]
        assert on_disk[ONSET_WRITTEN_WALL] <= time.time()


@pytest.mark.asyncio
async def test_the_old_speech_probe_reads_not_busy_at_that_same_instant(
        tmp_path, writer, reader):
    """THE CONTROL, AND IT IS THE REASON THE REBUILD EXISTS.

    `gist.SpeechProbe` asks "is a run live" over two store queries. A turn
    that is 0 ms old has no `runs` row and no unspoken assistant `turns` row,
    so the probe answers NOT BUSY -- which is results 52 Part D stage 1's
    "cannot fire for any turn younger than ~2.6 s", held as a test rather
    than quoted. Both readings are taken from the same store at the same
    instant, so the difference is the channel and nothing else.
    """
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = voice_session(store)
        await speak(session, vad)

        probe = SpeechProbe(store.query)
        busy, reason, detail = probe.busy()
        assert busy is False, (
            f"the premise fails: the old probe said busy ({reason} {detail})")
        assert probe.read_errors == 0, "the probe's queries must have worked"
        assert reader.read().busy is True, (
            "the new channel must answer where the old one cannot")


# =====================================================================
# section 3: SEQUENCE 5 -- the busy state clears at the chosen end point
# =====================================================================


class _GatedGateway:
    """A `stream_turn` that emits one delta and then WAITS on an event.

    The gate is what makes the sequence observable: without it the run is
    born, streams and reaches FINAL inside one `await`, and a test could only
    read the state at the end -- where every end point looks the same.
    """

    def __init__(self) -> None:
        self.streaming = asyncio.Event()
        self.release = asyncio.Event()

    def stream_turn(self, req):
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        yield TextDelta(text="the ")
        self.streaming.set()
        await self.release.wait()
        yield TextDelta(text="lights are on.")

    async def complete_json(self, req):  # pragma: no cover - no gate here
        return {"verdict": "RESPOND"}


async def _run_to_streaming(engine, gateway, **turn):
    run_id, _admission = await engine.submit(Turn(**turn))
    await asyncio.wait_for(gateway.streaming.wait(), timeout=5.0)
    for _ in range(8):
        await asyncio.sleep(0)
    #: BRIEF 798b (3): the `runs` rows are made on the store's writer.
    from brain.store.read_ahead import drain_store_writer

    await drain_store_writer()
    return run_id


@pytest.mark.asyncio
async def test_the_state_clears_at_the_runs_terminal_and_not_before(
        tmp_path, writer, reader):
    """SEQUENCE 5 at the DEFAULT end point, through the real `RunEngine`.

    Three readings and the middle one is the test: busy at the onset, STILL
    busy once the run is STREAMING (results 54 A.2 chose FINAL over
    `first_delta` and this is that choice as a sequence), not busy once the
    run's terminal row lands.
    """
    assert writer.end_point == END_FINAL, "the default end point"
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = voice_session(store)
        await speak(session, vad)
        assert reader.read().busy is True

        gateway = _GatedGateway()
        engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
        run_id = await _run_to_streaming(engine, gateway, text="are the lights on",
                                         session_id="reachy")

        bound = reader.read()
        assert bound.busy is True, "STREAMING must not clear at end_point=final"
        assert bound.run_id == run_id, "the onset bound to the run it heard"
        assert _obj(str(reader.path))[ONSET_RUN_ID] == run_id, (
            "the binding is on the FILE, not only in the writer's memory")
        assert [r["state"] for r in store.query("runs", order="id asc")] == [
            RunState.PENDING.stored, RunState.STREAMING.stored]

        gateway.release.set()
        await engine.drain()

        done = reader.read()
        assert done.busy is False, "the terminal must clear the state"
        assert done.reason == NOT_BUSY_QUIET
        assert store.query("runs", order="id desc")[0]["state"] == \
            RunState.FINAL.stored
        assert writer.cleared_terminal == 1
        assert writer.cleared_first_delta == 0 and writer.cleared_ceiling == 0
        on_disk = _obj(str(reader.path))
        assert on_disk[ONSET_REASON] == ONSET_REASON_RUN_TERMINAL


@pytest.mark.asyncio
async def test_the_first_delta_end_point_clears_at_streaming_instead(
        tmp_path, state_path, reader):
    """B.6's OTHER value, and the control that makes the test above a test.

    If the end point were ignored, the case above would pass for a writer
    that cleared at STREAMING as well. Here the same sequence with
    `end_point=first_delta` must clear one row EARLIER, and the reason on the
    file says which rule did it.
    """
    one = OnsetWriter(state_path, end_point=END_FIRST_DELTA)
    previous = set_writer(one)
    try:
        one.start()
        with Store.open(tmp_path / "hexapod.db") as store:
            session, vad = voice_session(store)
            await speak(session, vad)
            assert reader.read().busy is True

            gateway = _GatedGateway()
            engine = RunEngine(store=store, gateway=gateway,
                               clock=ManualClock(1000.0))
            await _run_to_streaming(engine, gateway, text="are the lights on",
                                    session_id="reachy")

            state = reader.read()
            assert state.busy is False, (
                "end_point=first_delta must clear at the STREAMING row")
            assert one.cleared_first_delta == 1 and one.cleared_terminal == 0
            assert _obj(state_path)[ONSET_REASON] == ONSET_REASON_FIRST_DELTA

            gateway.release.set()
            await engine.drain()
    finally:
        set_writer(previous)


@pytest.mark.asyncio
async def test_a_run_already_streaming_when_he_speaks_does_not_clear_the_state(
        tmp_path, writer, reader):
    """THE BINDING, and it is the sequence the docstring's argument rests on.

    A run that was already streaming when Ryan opened his mouth reaches FINAL
    a moment later. If ANY terminal cleared the state, that one would reopen
    the collision in the middle of his first sentence -- the exact failure
    this module exists to remove. So: run first, onset second, terminal
    third, and the state must still be busy at the end.
    """
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = voice_session(store)
        gateway = _GatedGateway()
        engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
        run_id = await _run_to_streaming(engine, gateway, text="what time is it",
                                         session_id="reachy")
        assert reader.read().busy is False, "the premise: quiet before the onset"

        await speak(session, vad)
        onset = reader.read()
        assert onset.busy is True
        assert onset.run_id is None, (
            f"a run that predates the onset must not be bound ({run_id})")

        gateway.release.set()
        await engine.drain()
        assert store.query("runs", order="id desc")[0]["state"] == \
            RunState.FINAL.stored

        after = reader.read()
        assert after.busy is True, (
            "the old run's terminal cleared the state mid-sentence")
        assert writer.cleared_terminal == 0


@pytest.mark.asyncio
async def test_a_non_voice_trigger_does_not_bind_and_does_not_clear(
        tmp_path, writer, reader):
    """The inner voice, a ritual or a presence wake is not Ryan speaking.

    `VOICE_TRIGGERS` is `{voice, web}`; a run with any other trigger has
    nothing to do with his sentence, and binding one would let it clear the
    state in the middle of it.
    """
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = voice_session(store)
        await speak(session, vad)

        gateway = _GatedGateway()
        engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
        await _run_to_streaming(engine, gateway, text="a thought",
                                session_id="reachy", trigger="inner_voice")
        assert reader.read().run_id is None
        gateway.release.set()
        await engine.drain()

        assert reader.read().busy is True, (
            "an inner-voice run cleared the state Ryan's onset set")
        assert writer.cleared_terminal == 0


@pytest.mark.asyncio
async def test_a_run_in_another_session_does_not_bind(tmp_path, writer, reader):
    """The state names the session that heard the onset, and only that one's
    run may clear it. A bench socket's reply is not Ryan's turn ending."""
    writer.start()
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = voice_session(store, session_id="reachy")
        await speak(session, vad)

        gateway = _GatedGateway()
        engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
        await _run_to_streaming(engine, gateway, text="hello",
                                session_id="bench54")
        gateway.release.set()
        await engine.drain()

        assert reader.read().busy is True, (
            "another session's run cleared this session's onset")
        assert writer.cleared_terminal == 0


# =====================================================================
# section 3b: the ceiling, which is the other way the state can clear
# =====================================================================


def test_a_busy_state_past_its_deadline_reads_not_busy(state_path):
    """SEQUENCE 5's fail-open half: the ceiling is enforced on the READ side.

    The mic session never learns its turn's `run_id` and a turn can end with
    no run at all (`turn_null_run`), so a state that waited for a terminal
    that never came would park SEV silent for ever. The deadline is in the
    object and the reader compares it against its own clock, so the rule
    holds even with the writer's process gone.
    """
    base = 10_000.0
    one = OnsetWriter(state_path, clock=lambda: base)
    one.note_onset(first_voiced_wall=base, open_wall=base, session_id="reachy")

    inside = OnsetReader(state_path, now=lambda: base + CEILING_S - 0.5)
    state = inside.read()
    assert state.busy is True, "the control: inside the ceiling it is busy"

    past = OnsetReader(state_path, now=lambda: base + CEILING_S + 0.5)
    expired = past.read()
    assert expired.busy is False
    assert expired.reason == NOT_BUSY_TIMEOUT
    assert past.expired == 1


def test_expire_rewrites_the_file_once_the_ceiling_has_passed(state_path):
    """`expire()` is an AFFORDANCE, not what makes the ceiling work.

    Nothing in the brain calls it today and `speech_onset` says so in as many
    words: the ceiling is enforced on the READ side, from the deadline inside
    the object, so it holds with the writer's process gone. This is the case
    that keeps the file honest for a human reading it, and it must agree with
    the reader rather than invent a third answer.
    """
    base = 10_000.0
    now = [base]
    one = OnsetWriter(state_path, clock=lambda: now[0])
    one.note_onset(first_voiced_wall=base, open_wall=base)
    assert one.expire() is False, "inside the ceiling there is nothing to expire"

    now[0] = base + CEILING_S + 0.5
    assert one.expire() is True
    assert one.cleared_ceiling == 1
    assert _obj(state_path)[ONSET_REASON] == ONSET_REASON_CEILING
    assert _obj(state_path)[ONSET_BUSY] is False
    assert one.expire() is False, "a cleared state expires once"
    assert OnsetReader(state_path, now=lambda: now[0]).read().reason == \
        NOT_BUSY_QUIET, "the file and the reader must agree after an expire"


def test_a_busy_object_with_no_deadline_is_malformed_and_reads_not_busy(
        state_path):
    """A busy claim with nothing to expire it is the one shape that could
    park SEV for ever, so it is refused rather than honoured."""
    base = 10_000.0
    one = OnsetWriter(state_path, clock=lambda: base)
    one.note_onset(first_voiced_wall=base, open_wall=base)
    obj = _obj(state_path)
    assert obj[ONSET_BUSY] is True and obj[ONSET_DEADLINE_WALL] is not None
    obj[ONSET_DEADLINE_WALL] = None
    with open(state_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(obj))

    state = OnsetReader(state_path, now=lambda: base + 1.0).read()
    assert state.busy is False and state.reason == NOT_BUSY_TIMEOUT


# =====================================================================
# section 4: SEQUENCE 6 -- a stale state file from a DEAD PID
# =====================================================================


def _busy_file(state_path: str, *, pid: int, at: float) -> OnsetWriter:
    """A busy state written at `at` by `pid`, with the ceiling far away.

    The ceiling is pushed out deliberately: with the default 30 s a "stale"
    reading taken 10 s later would also be past nothing, but a test that let
    the two rules overlap could not say which one answered.
    """
    one = OnsetWriter(state_path, ceiling_s=10_000.0, clock=lambda: at, pid=pid)
    one.note_onset(first_voiced_wall=at, open_wall=at, session_id="reachy")
    return one


def test_a_stale_state_file_from_a_dead_pid_reads_not_busy(state_path):
    """SEQUENCE 6. Old AND the writer gone."""
    at = 10_000.0
    dead = _dead_pid()
    _busy_file(state_path, pid=dead, at=at)

    reader = OnsetReader(state_path, now=lambda: at + STALE_S + 1.0)
    state = reader.read()
    assert state.busy is False
    assert state.reason == NOT_BUSY_STALE
    assert state.pid == dead
    assert reader.stale == 1


def test_an_old_file_whose_writer_is_still_alive_reads_busy(state_path):
    """THE CASE THAT DISTINGUISHES THE CONJUNCTION FROM A DISJUNCTION.

    A healthy writer rewrites the file only when the state CHANGES, so a busy
    file is expected to sit untouched for the whole of a turn -- twelve
    seconds of `TURN_MAX_SPEECH_S` is two and a half `STALE_S`. If age alone
    cleared the state, every long sentence would let a describe out halfway
    through it, and a test that checked only "old -> not busy" would pass.
    """
    at = 10_000.0
    _busy_file(state_path, pid=os.getpid(), at=at)

    reader = OnsetReader(state_path, now=lambda: at + STALE_S + 1.0)
    state = reader.read()
    assert state.busy is True, "an old file with a LIVE writer is still busy"
    assert state.reason == ONSET_REASON_SPEECH
    assert reader.stale == 0


def test_a_fresh_file_from_a_dead_pid_reads_busy(state_path):
    """The conjunction's other half. The PID is consulted only once the file
    is older than `STALE_S`, so a describe is never let out on the strength of
    a PID check inside the first five seconds of a sentence."""
    at = 10_000.0
    _busy_file(state_path, pid=_dead_pid(), at=at)

    reader = OnsetReader(state_path, now=lambda: at + STALE_S - 1.0)
    state = reader.read()
    assert state.busy is True, "a fresh file is busy whatever the PID says"
    assert reader.stale == 0


def test_every_unknown_reads_not_busy_and_only_a_broken_file_is_an_error(
        state_path, tmp_path):
    """Fail-open, one case per branch, and the counters that separate them.

    A MISSING file is not an error -- it is what a box with the writer
    switched off looks like, and counting it as one would put a switched-off
    feature on perception's fault surface. A file that is there and cannot be
    understood is an error.
    """
    reader = OnsetReader(state_path)
    assert reader.read().reason == NOT_BUSY_UNREADABLE

    with open(state_path, "w", encoding="utf-8") as handle:
        handle.write("{not json")
    assert reader.read().reason == NOT_BUSY_UNPARSEABLE

    with open(state_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({ONSET_VERSION: ONSET_SCHEMA + 1,
                                 ONSET_BUSY: True}))
    assert reader.read().reason == NOT_BUSY_SCHEMA

    directory = str(tmp_path / "a-directory")
    os.mkdir(directory)
    assert OnsetReader(directory).read().reason == NOT_BUSY_UNREADABLE

    assert [s.busy for s in (reader.last,)] == [False]
    assert reader.missing == 1, "a missing file is not a channel error"
    assert reader.read_errors == 2, "the two broken files are"
    assert reader.busy_reads == 0, "nothing here may ever manufacture busy"


# =====================================================================
# section 5: SEQUENCE 7 -- the switch off restores today's behaviour
# =====================================================================


@pytest.mark.asyncio
async def test_the_switch_off_writes_nothing_and_removes_a_state_left_behind(
        tmp_path, state_path, reader):
    """SEQUENCE 7, the brain's half, and it is a RESTORATION, not a skip.

    The gateway still hears: the VAD still opens, `speech_start` still
    reaches the endpointer, the barge is still armed. What is gone is the
    file -- including one a previous enabled run left behind, because leaving
    it would hold a reader on a state nobody maintains.
    """
    stale = OnsetWriter(state_path)
    stale.note_onset(first_voiced_wall=time.time(), open_wall=time.time())
    assert reader.read().busy is True, "the premise: a busy state is on disk"

    off = OnsetWriter(state_path, enabled=False)
    previous = set_writer(off)
    try:
        off.start()
        assert not os.path.exists(state_path), (
            "the switch off must REMOVE a state a reader would still honour")
        assert reader.read().reason == NOT_BUSY_UNREADABLE

        with Store.open(tmp_path / "hexapod.db") as store:
            session, vad = voice_session(store)
            assert session._onset is off
            await speak(session, vad)

            assert not os.path.exists(state_path), "an onset wrote a file"
            assert off.onsets == 0 and off.writes == 0
            assert reader.read().busy is False
            # Today's behaviour, and this is the half that would be missed by
            # asserting only the absence of the file: the VAD's own landmarks
            # still happen, so the gateway is unchanged rather than mute.
            assert session.endpointer._speech_start_at is not None, (
                "the VAD's speech_start no longer reaches the endpointer")
            assert session._barge_armed_audio_s is not None, (
                "the onset no longer arms the barge")

            gateway = _GatedGateway()
            engine = RunEngine(store=store, gateway=gateway,
                               clock=ManualClock(1000.0))
            await _run_to_streaming(engine, gateway, text="hello")
            gateway.release.set()
            await engine.drain()
            assert not os.path.exists(state_path), "a run row wrote a file"
            assert off.writes == 0
    finally:
        set_writer(previous)


def test_the_switch_off_snapshot_still_answers_health(state_path):
    """`/health` must answer with the feature off, not raise or vanish: a
    switched-off feature that cannot be seen is indistinguishable from a
    broken one."""
    off = OnsetWriter(state_path, enabled=False)
    snapshot = off.snapshot()
    assert snapshot["enabled"] is False
    assert snapshot[ONSET_BUSY] is False
    assert snapshot["busy_effective"] is False
    assert snapshot[ONSET_PID] == os.getpid()
    assert snapshot["gap_ms"] is None


def test_an_unrecognised_end_point_is_the_default_and_not_a_crash(state_path):
    """A typo in `brain.env` must not stop the gateway mounting."""
    one = OnsetWriter(state_path, end_point="FIRST-DELTA")
    assert one.end_point == END_FINAL


# =====================================================================
# section 6: the writer never raises into the VAD's window loop
# =====================================================================


@pytest.mark.asyncio
async def test_a_state_file_that_cannot_be_written_never_costs_the_robot_hearing(
        tmp_path):
    """`note_onset` runs inside `SileroVad.feed`, between the frame and
    `speech_start`. An ENOSPC on tmpfs must cost a describe gate, not a turn.

    The failure is made real by pointing the writer at a path whose parent is
    a FILE, so `mkdir` raises on every write.
    """
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    one = OnsetWriter(str(blocker / "sub" / ONSET_FILENAME))
    previous = set_writer(one)
    try:
        one.start()
        with Store.open(tmp_path / "hexapod.db") as store:
            session, vad = voice_session(store)
            await speak(session, vad)
        assert one.write_errors >= 1 and one.writes == 0
        assert one.last_error is not None
        assert one.onsets == 1, "the onset was still counted"
        # And a reader of the file that was never written reads NOT busy.
        assert OnsetReader(str(blocker / "sub" / ONSET_FILENAME)).read().busy \
            is False
    finally:
        set_writer(previous)
