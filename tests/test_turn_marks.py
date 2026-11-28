"""One `ledger` row per turn: the chain becomes a SQL query.

Task 10 Part A.2. `bench/09/partD/SUMMARY.md`, "What could not be measured,
and why": "`VoiceSession.marks` is written and never read. The brief's 'first
audio sent, last audio sent' line depends on a dict that goes nowhere", and
task 09's chain table had to be assembled by hand out of two journals. These
tests are the record that the dict now lands in the store, in the shape
`bench/10/turn_chain.py` reads.

The turn is stubbed end to end -- `StubSttEngine`, `StubTtsEngine`, a scripted
run engine over the real `Hub` -- but the store is the real one, so the row is
asserted where it will actually be read: `select ... from ledger where
source='gateway'`, decoded by the store, and once more through `json_extract`
in raw sqlite3, which is the query `bench/10/README.md` publishes.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import time

import pytest
from brain.body import Hub, frames
from brain.gateway_voice import (
    RunObservers,
    StubSttEngine,
    StubTtsEngine,
    VoiceConfig,
    VoiceSession,
    build_turn_marks_row,
    mount_voice,
)
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

PCM_FRAME = b"\x00\x00" * 512  # contract 2.1: 32 ms at 16 kHz


class ScriptedRunEngine:
    """`submit` broadcasts a whole run, and carries the store the way the real
    `RunEngine` does -- which is where `mount_voice` finds the ledger sink."""

    def __init__(
        self,
        hub: Hub,
        store,
        # Task 10 Part C.2 put an eight-word floor on the first cut, so
        # "Sure, I can do that." is now ONE clause; the third part keeps this
        # harness at the two clauses its assertions describe.
        parts=("Sure, ", "I can do that. ", "Anything else?"),
    ) -> None:
        self.hub = hub
        self.store = store
        self.parts = list(parts)
        self.turns: list[object] = []
        self.run_id = "r0123456789ab"

    async def submit(self, turn):
        self.turns.append(turn)
        sid = turn.session_id
        self.hub.broadcast(sid, frames.user_message_ack(turn.client_msg_id, self.run_id))
        for seq, part in enumerate(self.parts):
            self.hub.broadcast(sid, frames.assistant_delta(self.run_id, seq, part))
        self.hub.broadcast(sid, frames.run_state(self.run_id, "final", ""))
        return self.run_id, None


def build(store, **kwargs):
    app = FastAPI()
    hub = Hub()
    engine = ScriptedRunEngine(hub, store, **kwargs)
    stt, tts = StubSttEngine(), StubTtsEngine()
    mount_voice(
        app,
        config=VoiceConfig(debug_frames=True, drive_turns=True),
        stt_engine=stt,
        tts_engine=tts,
        engine=engine,
        hub=hub,
        vad_factory=lambda: None,
    )
    return app, engine, stt, tts


def wait_for_stream(stt, index: int = 0, timeout: float = 2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if len(stt.streams) > index:
            return stt.streams[index]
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


def gateway_rows(store) -> list[dict]:
    return [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == "turn_marks"
    ]


def run_one_turn(store, text: str = "Can you turn the lights off?") -> None:
    app, _, stt, _ = build(store)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime?session=reachy") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.final_text = text
        ws.send_json({"type": "commit"})
        read_until(ws, "final")
        read_until(ws, "audio.end")
        read_until(ws, "audio.end")


# --------------------------------------------------------------------------
# the row, after a stubbed turn
# --------------------------------------------------------------------------


def test_a_stubbed_turn_writes_one_turn_marks_row(tmp_path) -> None:
    """Presence: one row, `source='gateway'`, event `turn_marks`, written when
    the turn's audio ended -- not one per clause and not one per delta."""
    with Store.open(tmp_path / "hexapod.db") as store:
        run_one_turn(store)
        rows = gateway_rows(store)
        raw = store.query("ledger", order="id asc")
    assert len(rows) == 1
    # Every gateway row is this module's, and every one names its event. Task
    # 34 D.2 added a second event on the same source -- `stt_diarization`, one
    # row per STT session rather than per turn -- so "one row" is asserted on
    # the event, which is what `bench/10/turn_chain.py` and every other reader
    # filters on.
    assert {r["source"] for r in raw} == {"gateway"}
    assert [r["writer"] for r in raw] == ["brain.gateway_voice"] * len(raw)
    # THE ORDER IS THE TURN'S, and task 34 Part C changed it for this harness.
    # The stub answers the commit with a transcript and NO WORDS, which is
    # silence -- and silence is no longer evidence that diarization was
    # refused, so the acceptance record stays pending through the turn and
    # settles at the close, after the marks row. On the robot, where the
    # words come back tagged, the acceptance row still lands first.
    # TASK 39 PART E added a THIRD event on the same source: `mic_ingest`, one
    # row per SOCKET saying how many bytes of microphone audio arrived on it
    # and over how long. A socket that received nothing still writes one --
    # that row IS the measured zero the mute claim is made of -- so it is here
    # on a stub turn too, written last, when the socket closes.
    events = [r["json"].get("event") for r in raw]
    # TASK 48 PART B added a FOURTH event on this source: `speech_cancelled`.
    # Until this task `audio.cancelled` was a wire frame only -- sent only when
    # audio had already started, recorded nowhere -- which is why results 48
    # Part A's barge census had to be assembled out of `run_aborted` (n=12)
    # plus `speech_dropped` (n=25) and still missed a barge on an empty floor,
    # a suppressed barge and a falsy-`run_id` drop entirely. It is written on
    # EVERY cancel, this stub's included, when the socket cancels.
    assert events == ["turn_marks", "speech_cancelled", "stt_diarization",
                      "mic_ingest"]
    # Indexed by EVENT rather than by position, now that a fourth event shares
    # the source and lands between them.
    by_event = {r["json"].get("event"): r["json"] for r in raw}
    diar = by_event["stt_diarization"]
    mic = by_event["mic_ingest"]
    assert mic["frames"] == 1 and mic["bytes"] == len(PCM_FRAME), (
        "the counter is armed at the socket and counts the one frame this "
        "harness sent")
    assert mic["armed_s"] >= 0.0 and mic["armed_ts"].endswith("Z")
    assert diar["state"] == "empty" and diar["empty"] == 1, (
        "nobody spoke into the stub: an empty word list is silence, not a "
        "diarizer refusing")
    assert rows[0]["reason"] == "audio_end"


def test_the_row_carries_the_marks_the_run_and_the_pcm(tmp_path) -> None:
    """Shape: the eight marks the session defines, the run id, the session id,
    the transcript length, and the bytes actually sent to the Pi with their
    seconds at the TTS engine's rate."""
    with Store.open(tmp_path / "hexapod.db") as store:
        run_one_turn(store)
        row = gateway_rows(store)[0]

    assert row["session_id"] == "reachy"
    assert row["run_id"] == "r0123456789ab"
    assert row["socket_id"] and row["client_msg_id"]
    assert row["drive"] is True
    assert row["transcript_chars"] == len("Can you turn the lights off?")
    assert row["transcript_words"] == 6

    # No VAD in this harness, so the anchor is the endpointer's commit -- end
    # of speech PLUS the hold, which the row says out loud.
    assert row["anchor"] == "commit"
    assert row["anchor_ts"].endswith("Z")

    # Every mark this turn produced, by the session's own names. `speech_end`
    # needs VAD and `first_partial` needs a partial; this turn had neither, and
    # a mark that did not happen is absent rather than zero.
    #
    # TASK 95 PART C (2026-09-25) added the three below. This set is
    # EXHAUSTIVE on purpose -- it is the contract for what a completed turn
    # records -- so a new mark belongs here or it does not belong on the row.
    # A driven turn reaches all three: `stt_final` in `_note_engine_final`,
    # `turn_built` and `request_sent` either side of `engine.submit`.
    marks = row["marks_ms"]
    assert set(marks) == {
        "commit",
        "stt_final",
        "final",
        "submit",
        "turn_built",
        "request_sent",
        "first_delta",
        "first_clause",
        # BRIEF 663: clause 0's request to the voice model, on every path.
        "voice_request",
        "first_audio",
        "last_audio",
    }
    assert marks["commit"] == 0.0  # the anchor is its own zero
    for name in ("final", "submit", "first_delta", "first_clause", "first_audio",
                 "last_audio", "stt_final", "turn_built", "request_sent"):
        assert marks[name] >= 0.0, name
    #: The Part C legs are in order on a real turn: the engine's final, then
    #: the endpointer's, then the turn built, then the request away.
    assert marks["stt_final"] <= marks["final"] <= marks["turn_built"] <= marks["request_sent"]

    # The stub speaks 24 kHz silence in 20 ms frames; two clauses were spoken.
    assert row["sample_rate"] == 24000
    assert row["pcm_bytes"] > 0
    assert row["pcm_bytes"] % 2 == 0
    assert row["pcm_seconds"] == pytest.approx(row["pcm_bytes"] / 48000.0, abs=1e-3)


def test_the_chain_the_bench_script_reads_is_monotonic(tmp_path) -> None:
    """Part C.3 and D read three numbers off this row: end of speech, first
    TTS request, first audio sent. They must be present and in order."""
    with Store.open(tmp_path / "hexapod.db") as store:
        run_one_turn(store)
        chain = gateway_rows(store)[0]["chain"]
    for key in ("eos_to_final_ms", "eos_to_first_clause_ms", "eos_to_first_audio_ms", "audio_ms"):
        assert chain[key] is not None, key
    assert 0.0 <= chain["eos_to_final_ms"] <= chain["eos_to_first_clause_ms"]
    assert chain["eos_to_first_clause_ms"] <= chain["eos_to_first_audio_ms"]
    assert chain["audio_ms"] >= 0.0


def test_the_published_sql_finds_the_row(tmp_path) -> None:
    """`bench/10/README.md`'s query, verbatim in shape: `json_extract` over the
    `ledger.json` column. It only works because the store owns the encoding and
    the sink hands it a dict rather than a pre-serialised string."""
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        run_one_turn(store)
    conn = sqlite3.connect(str(path))
    got = conn.execute(
        """
        select json_extract(json,'$.run_id'),
               json_extract(json,'$.chain.eos_to_first_clause_ms'),
               json_extract(json,'$.chain.eos_to_first_audio_ms'),
               json_extract(json,'$.pcm_bytes')
          from ledger
         where source='gateway' and json_extract(json,'$.event')='turn_marks'
        """
    ).fetchall()
    conn.close()
    assert len(got) == 1
    run_id, to_clause, to_audio, pcm = got[0]
    assert run_id == "r0123456789ab"
    assert to_clause is not None and to_audio is not None and pcm > 0


def test_a_tts_only_socket_records_its_audio_and_writes_no_transcript(tmp_path) -> None:
    """The Pi's per-reply socket (contract 2.3) is where `first audio sent` and
    `last audio sent` live on the deployed topology. Its row is written when
    the socket closes, which is how that reply ends."""
    with Store.open(tmp_path / "hexapod.db") as store:
        app, _, stt, _ = build(store)
        with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
            ws.send_json({"type": "tts", "text": "Playing.", "flush": True})
            read_until(ws, "audio.end")
        rows = gateway_rows(store)
    assert stt.streams == []  # Part A.2: no recognizer for a TTS-only socket
    assert len(rows) == 1
    assert rows[0]["reason"] == "closed"
    assert rows[0]["run_id"] is None
    assert rows[0]["transcript_chars"] == 0
    assert rows[0]["anchor"] == "first_audio"
    assert rows[0]["pcm_bytes"] > 0
    assert rows[0]["chain"]["audio_ms"] is not None


def test_a_cancelled_reply_still_writes_the_row_it_has(tmp_path) -> None:
    """"...or on abort/cancel with what exists": a `tts_cancel` mid-clause ends
    the record, and the marks that never happened are null rather than absent."""
    with Store.open(tmp_path / "hexapod.db") as store:
        app = FastAPI()
        hub = Hub()
        engine = ScriptedRunEngine(hub, store)
        mount_voice(
            app,
            config=VoiceConfig(debug_frames=True),
            stt_engine=StubSttEngine(),
            tts_engine=StubTtsEngine(delay_s=0.01),
            engine=engine,
            hub=hub,
            vad_factory=lambda: None,
        )
        with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
            ws.send_json({"type": "tts", "text": "A long sentence to interrupt.", "flush": True})
            read_until(ws, "audio.start")
            ws.send_json({"type": "tts_cancel"})
            read_until(ws, "audio.cancelled")
        rows = gateway_rows(store)
    assert [row["reason"] for row in rows] == ["tts_cancel"]
    assert rows[0]["chain"]["eos_to_final_ms"] is None
    assert rows[0]["marks_ms"]["first_audio"] == 0.0


def test_a_socket_that_carried_nothing_writes_nothing(tmp_path) -> None:
    """A connect and a disconnect is not a turn."""
    with Store.open(tmp_path / "hexapod.db") as store:
        app, _, _, _ = build(store)
        with TestClient(app) as client, client.websocket_connect("/v1/realtime"):
            pass
        assert gateway_rows(store) == []


# --------------------------------------------------------------------------
# the row builder itself
# --------------------------------------------------------------------------


def test_the_vad_anchor_wins_and_the_wall_clock_is_derived_from_it() -> None:
    """`marks.py`: end of speech has two anchors and the VAD's is the true one.
    Task 09 got its EOS column by subtracting the 0.35 s hold from the commit
    line by hand; a row with `speech_end` in it needs no such correction."""
    mono, wall = 1_000.0, 1_756_000_000.0
    row = build_turn_marks_row(
        {
            "speech_end": 100.0,
            "commit": 100.35,
            "final": 100.75,
            "submit": 100.76,
            "first_delta": 101.0,
            "first_clause": 102.0,
            "first_audio": 103.5,
            "last_audio": 110.0,
        },
        session_id="reachy",
        socket_id="abcd1234",
        run_id="r1",
        transcript="hello there",
        pcm_bytes=48_000,
        sample_rate=24_000,
        now_monotonic=mono,
        now_wall=wall,
    )
    assert row["anchor"] == "speech_end"
    assert row["chain"]["eos_to_commit_ms"] == 350.0
    assert row["chain"]["eos_to_first_clause_ms"] == 2000.0
    assert row["chain"]["eos_to_first_audio_ms"] == 3500.0
    assert row["chain"]["first_clause_to_first_audio_ms"] == 1500.0
    assert row["chain"]["audio_ms"] == 6500.0
    assert row["pcm_seconds"] == 1.0
    # 900 s before `now_monotonic`, so 900 s before `now_wall`.
    assert row["anchor_ts"] == "2025-08-24T01:31:40.000Z"


def test_the_commit_anchor_is_the_fallback_and_says_so() -> None:
    """Without VAD there is no `speech_end`, so the row anchors on `commit` and
    every chain number is short by the hold. `anchor` is how a reader knows."""
    row = build_turn_marks_row(
        {"commit": 10.0, "final": 10.4, "first_audio": 12.0},
        session_id="reachy",
        socket_id="abcd1234",
        now_monotonic=20.0,
        now_wall=1_756_000_000.0,
    )
    assert row["anchor"] == "commit"
    assert row["chain"]["eos_to_first_audio_ms"] == 2000.0
    assert row["chain"]["eos_to_final_ms"] == 400.0
    assert row["chain"]["send_to_first_delta_ms"] is None
    assert row["marks_ms"] == {"commit": 0.0, "final": 400.0, "first_audio": 2000.0}


# --------------------------------------------------------------------------
# the run id on a driven row, when two runs overlap
# --------------------------------------------------------------------------
#
# Task 10 Part D addendum. `bench/10/runs/c3-continuous/NOTES.md`: "two
# `driven` rows in the window carry that run id ... because the Pi's per-reply
# socket for the *first* half was still attached when the second run started.
# The run id on a driven row is filled in from the session's current run, so an
# overlap like this mis-attributes it." Seen once per arm (`r4f5cf208b192`,
# `r6e7fe784f159`). These build the overlap directly -- two `VoiceSession`s,
# one `RunObserver`, a TTS engine that holds reply A's clause open while run B
# is acked -- because it is a race that a websocket test cannot stage.

RUN_A = "raaaaaaaaaaaa"
RUN_B = "rbbbbbbbbbbbb"


class HeldTtsEngine:
    """A TTS engine whose clause emits one frame and then waits to be let go."""

    sample_rate = 24000

    def __init__(self) -> None:
        self.gate: asyncio.Event | None = None
        self.requests: list[str] = []

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append(text)
        if self.gate is None:
            self.gate = asyncio.Event()
        yield b"\x00\x00" * 240
        await self.gate.wait()

    def release(self) -> None:
        if self.gate is not None:
            self.gate.set()

    async def aclose(self) -> None:
        return None


def driven_session(hub, observers, tts, rows):
    """One driven socket, with nothing between it and the observer."""

    async def send_json(frame) -> None:
        return None

    async def send_bytes(data) -> None:
        return None

    return VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts,
        hub=hub,
        observers=observers,
        ledger=rows.append,
        session_id="reachy",
    )


async def spin(times: int = 40) -> None:
    """Let the observer's pump and the sessions' queue workers run."""
    for _ in range(times):
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_a_driven_row_keeps_the_run_it_spoke_when_the_next_run_overlaps() -> None:
    """A's row keeps A, B's row gets B.

    Against the pre-fix `on_run_text` -- which re-read `self._observer.run_id`
    on every delta, and was therefore stamped with whatever run the session was
    on when the last delta arrived -- this fails on the first assertion:

        assert by_socket[a.socket_id]["run_id"] == RUN_A
        AssertionError: assert 'rbbbbbbbbbbbb' == 'raaaaaaaaaaaa'

    because socket A, still draining reply A's audio, was handed run B's deltas
    and took its id.

    Task 30 Part C added the second half: the two replies no longer overlap at
    all. B is queued at its attach and starts at A's last audio, so the run
    binding is now checked on replies that take turns rather than on replies
    that talk over each other.
    """
    hub = Hub()
    observers = RunObservers(hub)
    rows: list[dict] = []
    tts_a, tts_b = HeldTtsEngine(), HeldTtsEngine()

    a = driven_session(hub, observers, tts_a, rows)
    await a.start()
    await a.attach_driven()

    # Run A: acked, one delta, terminal -- with the clause's audio still going.
    hub.broadcast("reachy", frames.user_message_ack("m1", RUN_A))
    await spin()
    hub.broadcast("reachy", frames.assistant_delta(RUN_A, 0, "Here is the first reply. "))
    await spin()
    hub.broadcast("reachy", frames.run_state(RUN_A, "final", ""))
    await spin()
    assert tts_a.requests == ["Here is the first reply."]
    assert rows == [], "A's row is not written while its audio is in flight"

    # The Pi opens the next reply's socket and run B is acked, both while A is
    # still speaking. This is the overlap.
    b = driven_session(hub, observers, tts_b, rows)
    await b.start()
    await b.attach_driven()
    hub.broadcast("reachy", frames.user_message_ack("m2", RUN_B))
    await spin()
    hub.broadcast("reachy", frames.assistant_delta(RUN_B, 0, "And here is the second. "))
    await spin()
    hub.broadcast("reachy", frames.run_state(RUN_B, "final", ""))
    await spin()

    # Run B's words went to run B's socket and nowhere else.
    assert tts_a.requests == ["Here is the first reply."], "A did not speak B's reply"
    # **Task 30 Part C: and B has not opened a TTS connection at all yet.** It
    # was admitted while A was speaking, so it is queued: its text accumulates
    # and it starts at A's last audio. Before Part C this assertion read
    # `tts_b.requests == ["And here is the second."]` here -- two sockets
    # synthesising into the one engine, which is the starve results 28 Part G
    # measured and which was seen live twice on 2026-09-11.
    assert tts_b.requests == [], "a queued reply synthesises nothing"
    assert b._queued is True and b._held_text

    tts_a.release()
    await spin(200)
    # A's last audio is when B starts, and only then.
    assert b._queued is False
    assert tts_b.requests == ["And here is the second."]
    tts_b.release()
    await spin(200)
    # And A still has not spoken B's reply, now that both queues have drained:
    # run B's text was never enqueued on socket A at all.
    assert tts_a.requests == ["Here is the first reply."]
    await a.aclose()
    await b.aclose()

    # Task 39 Part E: `rows` is the raw sink and now carries the per-socket
    # `mic_ingest` rows too, so the marks rows are taken by their event.
    driven_rows = [r for r in rows
                   if r.get("event") == "turn_marks" and r["driven"]]
    by_socket = {r["socket_id"]: r for r in driven_rows}
    assert set(by_socket) == {a.socket_id, b.socket_id}, "one row per socket"
    assert by_socket[a.socket_id]["run_id"] == RUN_A
    assert by_socket[b.socket_id]["run_id"] == RUN_B
