"""A TTS failure ends the reply it belongs to. It does not mute the socket.

Task 39 Part F.2. The second half of Part F.1's finding, and it comes from the
same change of shape: `_tts_failed` was **sticky for the socket's life**
(contract v1 ambiguity 8), which was harmless while the Pi opened one socket
per reply -- a muted socket was a muted reply, and the next reply arrived on a
new socket with a clean flag. Body protocol v2's shell opens ONE duplex socket
for its whole lifetime (`body/src/body/shell/audio.py`, `begin_speech`), so
that same stickiness mutes **the entire session** on one backend hiccup, and
only an app restart clears it.

Planning's rule, on Ryan's authority: *"a reply that failed is one row, not a
mute robot"*.

**The concrete path.** `_open_tts` is the lazy first use: it calls the engine's
`health()` and, on any exception, sets `_tts_failed`, sends `error`
`tts_unavailable` and refuses the attach. Before this part, `on_tts`'s FIRST
line was `if self._tts_failed: return`, so the next reply's driven `tts` frame
-- the shell's `begin_speech` -- was dropped before it was even looked at.
Silently: no `error`, no row, no log. The `tts-qwen3-vc.service` unit on this
box is restartable from the console (`ROBOT_ACTIONS`), so the outage that
caused the failure is routinely fixed WITHIN a session -- and the robot stayed
mute anyway, because the flag had outlived the reply that set it.

The tests drive `on_tts` rather than `attach_driven`, because the gate that
this part moves is in `on_tts` and a test that called `attach_driven` directly
would step over it. That is the frame the shell actually puts on the wire.
"""

from __future__ import annotations

import asyncio
import contextlib

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.floor import FLOOR
from brain.gateway_voice.marks import TURN_MARKS_EVENT, store_marks_sink
from brain.gateway_voice.session import DRIVEN_REPLY_STATE, VoiceSession
from brain.mind_loop.speech_outcome import SpeechOutcomeRecorder
from brain.store import Store
from brain.turn import SpeechProgress
from brain.turn import why as why_module

REPLY_A = "The light moves across the sill. It only ever goes one way. I notice it."
REPLY_B = "The kettle is loud enough to hear from the hall. It stops on its own."
REPLY_C = "Yes. The camera has been dark since this afternoon."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _empty_floor():
    FLOOR.clear()
    yield
    FLOOR.clear()


class _Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]

    def count(self, kind: str) -> int:
        return self.kinds().count(kind)

    def errors(self) -> list[str]:
        # Contract 5.8: the code is `error`, not `code` (`protocol.error`).
        return [str(f.get("error")) for f in self.frames if f.get("type") == "error"]


def bind_recorder(monkeypatch, store) -> SpeechOutcomeRecorder:
    recorder = SpeechOutcomeRecorder(store, writer="test")
    monkeypatch.setattr("brain.mind_loop.speech_outcome.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.driven.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.session.RECORDER", recorder)
    return recorder


@contextlib.asynccontextmanager
async def shell_socket(observer, store, tts, *, attach_observer: bool = True, ledger=None):
    """The shell's one socket, kept for the whole conversation.

    `attach_observer=False` is the brain with no run watcher, which is the
    OTHER thing that used to set `_tts_failed` and is a different fact -- see
    `test_a_brain_with_no_run_watcher_stays_refused`.
    """
    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts,
        observers=None,
        ledger=ledger if ledger is not None else store_marks_sink(store, writer="test"),
    )
    if attach_observer:
        session._observer = observer
    session.sends = sends  # type: ignore[attr-defined]
    try:
        yield session
    finally:
        await session.aclose()


def turn_for(store, run_id: str) -> int:
    return store.append(
        "turns",
        {"session_id": "reachy", "role": "assistant", "text": run_id, "run_id": run_id},
        writer="brain.turn",
    )


def marks_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": "gateway"}, order="id asc")
    return [
        r["json"] for r in rows
        if isinstance(r.get("json"), dict) and r["json"].get("event") == TURN_MARKS_EVENT
    ]


async def until(predicate, timeout_s: float = 10.0, what: str = "") -> None:
    for _ in range(int(timeout_s * 1000)):
        if predicate():
            return
        await asyncio.sleep(0.001)
    raise AssertionError(what or "the condition never became true")


DRIVEN_TTS = {"type": "tts", "driven": True}


async def speak_one_reply(
    observer: RunObserver, socket: VoiceSession, run_id: str, text: str
) -> None:
    """One whole reply, driven through the wire frame the shell sends."""
    ends = socket.sends.count("audio.end") + socket.sends.count("audio.cancelled")
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
    await observer.on_frame({"type": "assistant_delta", "run_id": run_id, "text": text})
    await socket.on_tts(dict(DRIVEN_TTS))
    await observer.on_frame({"type": "run_state", "run_id": run_id, "state": "final"})
    await until(
        lambda: socket.sends.count("audio.end") + socket.sends.count("audio.cancelled")
        > ends,
        what=f"the reply for {run_id} never reached its terminal frame",
    )


# ------------------------------------------------------------------- the fault


@pytest.mark.asyncio
async def test_a_reply_after_a_failed_one_is_still_spoken(store, monkeypatch):
    """**The fault, in its smallest form.** One outage, then a healthy engine.

    Reply A's lazy connect fails; the engine recovers (the operator restarts
    `tts-qwen3-vc.service`, which is one console button); reply B arrives on
    the SAME socket and must be spoken.

    Before this part: reply B's `tts` frame returned at `on_tts`'s first line
    and this socket never made another sound.
    """
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    turn_for(store, "rB")
    tts = StubTtsEngine(delay_s=0.001, open_fail=RuntimeError("connection refused"))
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        # -- reply A: the backend is down.
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await socket.on_tts(dict(DRIVEN_TTS))
        assert socket.sends.errors() == ["tts_unavailable"], (
            "the failed reply is owed its one error frame"
        )
        assert socket.sends.count("audio.start") == 0
        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})

        # -- the engine comes back. Nothing on the socket changes; nothing
        # reconnects; the next reply simply asks again.
        tts.open_fail = None

        # -- reply B, on the same socket, the same object, the same wire.
        await speak_one_reply(observer, socket, "rB", REPLY_B)
        assert socket.sends.count("audio.start") == 1, (
            "the reply after a failed one was never spoken: `_tts_failed` "
            "outlived the reply that set it"
        )
        assert socket.sends.count("audio.end") == 1
        assert any(t.startswith("The kettle") for t, _ in tts.requests), (
            "reply B never reached the TTS engine"
        )
        assert socket.sends.errors() == ["tts_unavailable"], "B raised an error of its own"

        # One row, for the reply that spoke. The failed reply never opened a
        # turn on this socket, so it writes none -- "one row, not a mute robot"
        # means the row belongs to the reply, and a reply with no audio and no
        # marks has nothing to say.
        assert [r["run_id"] for r in marks_rows(store)] == ["rB"]


@pytest.mark.asyncio
async def test_a_failure_does_not_survive_two_replies(store, monkeypatch):
    """Three replies: fail, speak, speak. Nothing accumulates.

    Two is the fix; three is the evidence that the clear is the reply's own
    and not a one-shot pardon.
    """
    bind_recorder(monkeypatch, store)
    for run_id in ("rA", "rB", "rC"):
        turn_for(store, run_id)
    tts = StubTtsEngine(delay_s=0.001, open_fail=RuntimeError("connection refused"))
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await socket.on_tts(dict(DRIVEN_TTS))
        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})
        tts.open_fail = None

        await speak_one_reply(observer, socket, "rB", REPLY_B)
        await speak_one_reply(observer, socket, "rC", REPLY_C)
        assert socket.sends.count("audio.start") == 2
        assert socket.sends.count("audio.end") == 2
        assert [r["run_id"] for r in marks_rows(store)] == ["rB", "rC"]


@pytest.mark.asyncio
async def test_the_failure_is_declared_per_reply(store, monkeypatch):
    """`_tts_failed` is in `DRIVEN_REPLY_STATE`, so `_begin_reply` clears it.

    The declaration is the reset (Part F.1), so this asserts on the
    declaration rather than on a second run of assignments somebody has to
    keep in step.
    """
    assert "_tts_failed" in DRIVEN_REPLY_STATE
    assert DRIVEN_REPLY_STATE["_tts_failed"] is False

    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        socket._tts_failed = True
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await socket.on_tts(dict(DRIVEN_TTS))
        assert socket._tts_failed is False, "the new reply did not clear the last one's"


# ------------------------------------------------- the reader that DIVERGES


@pytest.mark.asyncio
async def test_a_brain_with_no_run_watcher_stays_refused(store, monkeypatch):
    """**The one reader that must NOT become per-reply.**

    `attach_driven` used the same flag for a different fact: "this brain cannot
    speak a run it did not submit" (no run watcher, or the mode disabled).
    That is a property of the BUILD, not of a reply -- it will be just as true
    on reply 200 -- so it keeps its stickiness under its own name, and the
    client keeps contract 10.4's answer: one `tts_unavailable`, and every later
    driven request on that socket refused.

    Sharing one flag between the two facts is what made "the backend hiccuped"
    and "this brain will never speak" indistinguishable.
    """
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts, attach_observer=False) as socket:
        await socket.on_tts(dict(DRIVEN_TTS))
        assert socket.sends.errors() == ["tts_unavailable"]
        assert socket.driven is False

        # Every later request: still refused, and still with no new noise on
        # the wire, exactly as ambiguity 8 said and as 10.4 still says.
        await socket.on_tts(dict(DRIVEN_TTS))
        await socket.on_tts(dict(DRIVEN_TTS))
        assert socket.sends.errors() == ["tts_unavailable"], (
            "a brain with no run watcher answered twice"
        )
        assert socket.sends.count("audio.start") == 0
        assert len(tts.requests) == 0

        # And 10.4's row kept whole: a client that falls back to chunking the
        # reply itself is still refused on this socket. Part F.2 narrows
        # ambiguity 8 to the TTS backend and narrows nothing else.
        await socket.on_tts({"type": "tts", "text": REPLY_A, "flush": True})
        assert len(tts.requests) == 0, "a socket already answered `tts_unavailable` spoke"


# ------------------------------------------------------- the v1 clause path


@pytest.mark.asyncio
async def test_a_v1_socket_still_drops_the_rest_of_a_failed_reply(store, monkeypatch):
    """The half that must not move: clause text after the failure is dropped.

    A v1 `tts` frame carries a clause, and the clauses of a reply whose engine
    is unreachable are still dropped -- that is `_speak_clause`'s guard and it
    always meant "this reply", because a v1 socket on the Pi IS one reply.
    This test passes before this part and after it, which is what makes it the
    guard on the unchanged half.
    """
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001, open_fail=RuntimeError("connection refused"))
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await socket.on_tts({"type": "tts", "text": REPLY_A, "flush": True})
        assert socket.sends.errors() == ["tts_unavailable"]
        assert len(tts.requests) == 0

        # The rest of the same reply, clause by clause, silently dropped: one
        # error per reply, not one per clause.
        await socket.on_tts({"type": "tts", "text": REPLY_B, "flush": True})
        await socket.on_tts({"type": "tts", "text": REPLY_C, "flush": True})
        assert socket.sends.errors() == ["tts_unavailable"]
        assert len(tts.requests) == 0
        assert socket.sends.count("audio.start") == 0


# --------------------------------------------------------------- the sink (D.4)


def dropped_rows(rows: list[dict]) -> list[dict]:
    """`speech_dropped` only. A list ledger sees this socket's marks rows too."""
    return [r for r in rows if r.get("event") == why_module.DROPPED_SPEECH_EVENT]


@pytest.mark.asyncio
async def test_a_reply_that_could_not_be_spoken_leaves_a_ledger_row(store, monkeypatch):
    """**TASK 111 D.4: THE SINK `_tts_failed` AND `_tts_failures` DID NOT HAVE.**

    Both were per-socket fields whose only readers were the two log lines in
    `_open_tts` -- its own docstring said so, "read by nothing that decides
    anything" -- and there is no `VoiceSession.health()` to put them on:
    `/health`'s `voice` block is built from module-level singletons, because a
    per-socket object is unreachable from `Brain`. So "how often could the robot
    not speak, and on which replies" was not a query, while the trigger fired
    dozens of times. A reply that cannot be spoken IS a dropped speech, so it
    goes on the row that already carries every other way a reply goes unspoken.

    Driven **both ways**: against two replies the engine refused, and then
    against one it took, which must write no drop row at all.
    """
    bind_recorder(monkeypatch, store)
    for run in ("rA", "rB", "rC"):
        turn_for(store, run)
    tts = StubTtsEngine(delay_s=0.001, open_fail=RuntimeError("connection refused"))
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    rows: list[dict] = []
    async with shell_socket(observer, store, tts, ledger=rows.append) as socket:
        # -- reply A: the backend is down.
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await socket.on_tts(dict(DRIVEN_TTS))

        assert socket.sends.errors() == ["tts_unavailable"], "the client is told first"
        dropped = dropped_rows(rows)
        assert len(dropped) == 1, "the reply that could not be spoken left no row"
        row = dropped[0]
        assert row["why"] == why_module.DROP_TTS_UNAVAILABLE
        # The word the client was given, so the frame and the row need no
        # translating between them.
        assert row["why"] == "tts_unavailable"
        # **The run id, which is the whole point of a joinable row.** It comes
        # from `_speech_run_id()`, whose last resort is the observer's own run --
        # and on this path that IS the resort, because `_open_tts` runs before
        # `_begin_reply` binds `_turn_run_id`.
        assert row["run_id"] == "rA"
        assert row["session_id"] == "reachy"
        assert row["role"] == why_module.ROLE_SPEAKING
        assert row["spoke"] is False, "no byte of this reply was ever synthesised"
        assert row["tts_failures"] == 1
        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})

        # -- reply B: still down. A second row, and the count has moved.
        await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rB", "text": REPLY_B})
        await socket.on_tts(dict(DRIVEN_TTS))
        dropped = dropped_rows(rows)
        assert len(dropped) == 2, "the second failed reply left no row"
        assert dropped[1]["run_id"] == "rB"
        assert dropped[1]["tts_failures"] == 2, (
            "the consecutive count is what tells one hiccup from an engine that is gone"
        )
        await observer.on_frame({"type": "run_state", "run_id": "rB", "state": "final"})

        # -- reply C: the engine is back. THE STATE THAT MUST NOT WRITE A ROW.
        tts.open_fail = None
        await speak_one_reply(observer, socket, "rC", REPLY_C)
        assert socket.sends.count("audio.start") == 1, "reply C was not spoken"
        assert len(dropped_rows(rows)) == 2, "a reply that WAS spoken wrote a drop row"


@pytest.mark.asyncio
async def test_a_healthy_reply_writes_no_tts_failures_key_at_all(store, monkeypatch):
    """ABSENT, not null, on every row whose drop had nothing to do with the TTS
    engine -- the rule `gate` and `stamps` already keep on this row, so a row
    written before this part reads exactly as it did.
    """
    bind_recorder(monkeypatch, store)
    barge = why_module.build_dropped_speech_row(
        why=why_module.DROP_BARGE, role=why_module.ROLE_QUEUED,
        run_id="rZ", session_id="reachy",
    )
    assert "tts_failures" not in barge
    assert "tts_failures" in why_module.build_dropped_speech_row(
        why=why_module.DROP_TTS_UNAVAILABLE, role=why_module.ROLE_SPEAKING,
        run_id="rZ", session_id="reachy", tts_failures=0,
    ), "a zero is a reading and must still land on the row"
