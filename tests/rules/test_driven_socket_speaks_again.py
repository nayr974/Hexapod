"""A driven socket speaks many replies in sequence. Task 39 Part F.1.

**The fault, measured on the robot on 2026-09-15.** The thin body shell opens
ONE duplex websocket for its whole lifetime (body protocol v2, task 39 Part D,
a deliberate choice) and sends one `{"type":"tts","driven":true}` per reply on
it (`body/src/body/shell/audio.py`, `begin_speech`). The voice gateway's driven
path assumed the opposite -- one socket per reply, contract 10.1's "exactly one
per socket" -- so across four user turns with four LLM replies that all landed
as assistant turns:

* `POST /v1/audio/speech` happened twice (19:13:29.024Z, 19:13:32.779Z), both
  of them clauses of reply 1, and never again;
* `decode_pacing` released the run that spoke on `hold_release: "audio_sent"`
  after `hold_s: 0.145`, and every later run on `hold_release: "cap"` after
  `hold_s: 4.001` -- waiting out the cap for an audio-sent event that could
  never arrive;
* the brain log showed `attached as driven speech` ONCE (socket ba881995),
  where the old app showed nine different socket ids.

`on_run_text` opened with `if self._driven_done: return`, so every later
reply's text was discarded **silently**: no TTS request, no `error` frame, no
row. Nothing in the record said a reply had been dropped.

**The decision (Ryan's authority, planning): the contract changes, not the
shell.** A driven socket may speak many replies in sequence; `_driven_done`
becomes per-reply state, cleared when a new run attaches on the same socket.
The v1 shape -- attach once, speak, close -- is the special case of it with one
reply in it, and `test_the_v1_shape_is_unchanged` is the guard on that.

The four tests the brief asks for, one each, plus the fifth that makes the
"forgot to reset one flag" fault a test failure rather than a matter of care.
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

REPLY_A = "The light moves across the sill. It only ever goes one way. I notice it."
REPLY_B = "The kettle is loud enough to hear from the hall. It stops on its own."
REPLY_C = "Yes. The camera has been dark since this afternoon."
REPLY_D = "I put it back where the mug was, which is not where it lives."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _empty_floor():
    """The floor is process-wide and keyed by session id, as three registries
    in this gateway are. Every test here uses the one session the deployed
    robot uses, so each starts from an empty one."""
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


def bind_recorder(monkeypatch, store) -> SpeechOutcomeRecorder:
    recorder = SpeechOutcomeRecorder(store, writer="test")
    monkeypatch.setattr("brain.mind_loop.speech_outcome.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.driven.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.session.RECORDER", recorder)
    return recorder


@contextlib.asynccontextmanager
async def shell_socket(observer, store, tts, *, drive: bool = False):
    """**The thin body shell's one socket**, not the Pi's per-reply one.

    The difference is the whole of this file: this object is opened once and
    kept, and every reply of the conversation is spoken down it.

    A context manager because `aclose` is not optional: `_run_queue` suppresses
    the `CancelledError` raised into its `await self._current` and goes back to
    `self._queue.get()`, so a worker left running with a clause in flight is not
    collected by the loop's teardown -- it is `aclose`'s sentinel that ends it,
    and a test that fails an assertion before reaching one hangs the whole
    session (which is exactly how this file was first written, and it cost
    twenty minutes). `tests/rules/test_one_voice_at_a_time.py` records the same
    rule as `close_all`.
    """
    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts,
        observers=None,
        ledger=store_marks_sink(store, writer="test"),
        drive=drive,
    )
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


async def speak_one_reply(
    observer: RunObserver, socket: VoiceSession, run_id: str, text: str
) -> None:
    """**One whole reply, exactly as the shell drives one.**

    The order is the shell's own: the ack reaches `/robot`, the first
    `assistant_delta` makes the shell call `begin_speech` -- which is the one
    driven `tts` request, and so `attach_driven` here -- and the run's terminal
    follows. The attach lands AFTER the first delta on purpose: that is the
    live ordering (`_on_assistant_delta`), and the observer hands the socket
    the words it missed.
    """
    ends = socket.sends.count("audio.end") + socket.sends.count("audio.cancelled")
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
    await observer.on_frame({"type": "assistant_delta", "run_id": run_id, "text": text})
    await socket.attach_driven()
    await observer.on_frame({"type": "run_state", "run_id": run_id, "state": "final"})
    await until(
        lambda: socket.sends.count("audio.end") + socket.sends.count("audio.cancelled")
        > ends,
        what=f"the reply for {run_id} never reached its terminal frame",
    )


# ------------------------------------------------------------------- the fault


@pytest.mark.asyncio
async def test_a_second_run_on_one_socket_is_spoken(store, monkeypatch):
    """**Two replies, one socket: two TTS requests and two `audio.end`s.**

    The measured fault, in its smallest form. Before Part F.1 the second
    `attach_driven` returned at its first line, the second run's text was
    dropped at `on_run_text`'s first line, and this socket sent one
    `audio.start` and one `audio.end` for the whole conversation.
    """
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    turn_for(store, "rB")
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await speak_one_reply(observer, socket, "rA", REPLY_A)
        spoke_first = len(tts.requests)
        assert spoke_first >= 1, "reply 1 was never synthesised"
        assert socket.sends.count("audio.start") == 1
        assert socket.sends.count("audio.end") == 1

        # The floor is given up between replies, and taken again at the next
        # attach: a socket that sat on it would mute every later reply.
        assert FLOOR.holder("reachy") is None
        assert socket.holds_floor() is False

        await speak_one_reply(observer, socket, "rB", REPLY_B)
        assert len(tts.requests) > spoke_first, "reply 2 never reached the TTS engine"
        assert socket.sends.count("audio.start") == 2
        assert socket.sends.count("audio.end") == 2
        assert socket.sends.count("error") == 0

        # And the record says two replies, each on its own run -- one `turn_marks`
        # row per reply, not one per socket.
        rows = marks_rows(store)
        assert [r["run_id"] for r in rows] == ["rA", "rB"]
        assert all(r["driven"] for r in rows)
        assert all(r["pcm_bytes"] > 0 for r in rows), "a row with no audio in it"
        assert rows[0]["socket_id"] == rows[1]["socket_id"], "one socket, two replies"


@pytest.mark.asyncio
async def test_four_replies_in_sequence_are_all_spoken(store, monkeypatch):
    """The live window's shape: four user turns, four replies, one socket.

    Two is the fix; four is the evidence that nothing accumulates -- a flag
    left set on reply 2 would silence 3 and 4.
    """
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        for run_id, text in (
            ("r1", REPLY_A), ("r2", REPLY_B), ("r3", REPLY_C), ("r4", REPLY_D)
        ):
            turn_for(store, run_id)
            await speak_one_reply(observer, socket, run_id, text)

        assert socket.sends.count("audio.start") == 4
        assert socket.sends.count("audio.end") == 4
        assert [r["run_id"] for r in marks_rows(store)] == ["r1", "r2", "r3", "r4"]
        assert socket._driven_replies == 4


# -------------------------------------------------------------- the barge path


@pytest.mark.asyncio
async def test_a_barge_leaves_the_socket_able_to_speak_the_next_reply(
    store, monkeypatch
):
    """**The cancel path is a reply's terminal, not the socket's.**

    `_cancel_tts` set `_driven_done` with the comment "the Pi opens a new
    socket for the next reply". The shell does not, so a single barge-in used
    to mute the robot for the rest of the conversation -- the worst shape of
    this fault, because a barge is exactly when the person is waiting for an
    answer.
    """
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    turn_for(store, "rB")
    tts = StubTtsEngine(delay_s=0.05)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await socket.attach_driven()
        await until(lambda: socket._utterance_open, what="reply A never became audible")

        # The barge, as the body delivers one: `chat.abort` reaching the run's
        # terminal with the unlabelled `user` reason (`turn/why.is_body_barge`).
        await observer.on_frame(
            {"type": "run_state", "run_id": "rA", "state": "aborted", "reason": "user"}
        )
        assert "audio.cancelled" in socket.sends.kinds()
        assert socket._driven_done is True, "the reply went through the cancel path"
        assert socket.holds_floor() is False
        assert FLOOR.holder("reachy") is None

        # The person's new turn. The same socket speaks it.
        await speak_one_reply(observer, socket, "rB", REPLY_B)
        assert socket.sends.count("audio.start") == 2
        assert socket.sends.count("audio.end") == 1, "B ended, A was cancelled"
        assert socket.sends.count("audio.cancelled") == 1
        assert any(t for t, _ in tts.requests if t.startswith("The kettle")), (
            "the reply after the barge never reached the TTS engine"
        )


# ------------------------------------------------------------- the v1 shape


@pytest.mark.asyncio
async def test_the_v1_shape_is_unchanged(store, monkeypatch):
    """One reply then close, and a second request DURING the reply ignored.

    Contract 10.2/10.3, the Pi's per-reply socket. This one cannot fail
    against the code before Part F.1 -- it is the regression guard on the half
    that must not move, and it is here because "the contract changes, not the
    shell" only holds if the old client sees no change at all.
    """
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    tts = StubTtsEngine(delay_s=0.02)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await socket.attach_driven()
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await until(lambda: socket._utterance_open, what="the reply never became audible")

        # 10.1's "a second driven request on the same socket is ignored": still
        # true while the reply is in flight, which is the whole of what it ever
        # protected -- a cutter reset under a reply that is mid-clause.
        # Deliberately asserted on the WIRE and on the engine only, with no
        # attribute this task added: this test has to be runnable, and to pass,
        # against the code before Part F.1 as well as after it. That is what
        # makes it a guard on the half that did not move.
        requests_before = len(tts.requests)
        await socket.attach_driven()
        assert socket.sends.count("audio.start") == 1, "a second attach mid-reply"
        assert socket.sends.count("audio.end") == 0

        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})
        await until(lambda: socket.sends.count("audio.end") == 1, what="no audio.end")
        assert socket.sends.kinds() == ["audio.start", "audio.end"]
        assert len(tts.requests) > requests_before, "the clauses after the cut"

        rows = marks_rows(store)
        assert len(rows) == 1 and rows[0]["run_id"] == "rA"


# ----------------------------------------------------------- the floor's probe


@pytest.mark.asyncio
async def test_the_floor_probe_answers_all_four_states(store, monkeypatch):
    """`floor.Speaker.holds_floor` in every state one socket now passes through.

    It is called with the floor's lock held and decides whether a session is
    mute: a socket that looks forever busy wedges the floor, one that looks
    free while it speaks breaks the queue.
    """
    bind_recorder(monkeypatch, store)
    turn_for(store, "rA")
    turn_for(store, "rB")
    tts = StubTtsEngine(delay_s=0.02)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        # 0. not attached at all: the floor is not this socket's to hold.
        assert socket.holds_floor() is False

        # 1. attached, nothing said yet.
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await socket.attach_driven()
        assert socket._utterance_open is False
        assert socket.holds_floor() is True, "an attached socket is a reply about to speak"
        assert FLOOR.holder("reachy") is socket

        # 2. speaking.
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await until(lambda: socket._utterance_open, what="never became audible")
        assert socket.holds_floor() is True

        # 3. between two replies: the reply ended, the socket did not.
        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})
        await until(lambda: socket.sends.count("audio.end") == 1, what="no audio.end")
        assert socket.holds_floor() is False, "an idle socket must not hold the floor"
        assert FLOOR.holder("reachy") is None

        # 3b. and it comes back: the next reply attaches on the same socket.
        await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
        await socket.attach_driven()
        assert socket.holds_floor() is True, "the socket speaks again, so it holds again"
        assert FLOOR.holder("reachy") is socket

        # 4. done and closed. `aclose` is idempotent, so the context manager's
        # own close after this block is a no-op.
        await socket.aclose()
        assert socket.holds_floor() is False


# --------------------------------------------- the reset that cannot forget one


def scalar_state(session: VoiceSession) -> dict:
    """Every plain-valued attribute of the socket. Objects are not compared.

    A per-reply flag is a bool, a string, a count or a run id -- which is why
    this filter catches the fault it is aimed at. The cutter and the span are
    objects and are checked by hand below.
    """
    return {
        name: value
        for name, value in vars(session).items()
        if isinstance(value, bool | int | float | str | type(None))
    }


#: **Deliberately allowed to differ between one attach and the next**, each for
#: a reason written down in `DRIVEN_REPLY_STATE`'s comment. Adding a name here
#: is an act; forgetting to reset a flag is not.
CUMULATIVE = {
    "_cancel_epoch",       # monotonic by design
    "_sending_stopped_at", # the SESSION's audible drain (playback.DRAIN_GUARD_S)
    "_last_barge_at",      # this socket's barge cooldown, across replies
    "_heard_text",         # the microphone's, not the reply's
    "_heard_final",
    "_driven_replies",     # the count this test is about
}


@pytest.mark.asyncio
async def test_no_per_reply_state_survives_into_the_next_reply(store, monkeypatch):
    """**The guard on the reset itself.**

    A reset that forgets one flag is this project's recurring fault, and the
    fix for this task is a reset. So the socket's own scalar state is
    photographed the moment its first reply attaches and again the moment its
    third does, and the two must agree: anything that drifts is a flag the next
    reply inherits. A per-reply field added to `VoiceSession` later and left
    out of `DRIVEN_REPLY_STATE` fails HERE, without anybody remembering to come
    back and extend this test.
    """
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        # The two photographed attaches land BEFORE their run's first delta,
        # which is contract 10.1's other legal ordering ("the session's current
        # or NEXT run"). It is the ordering that makes the comparison mean
        # something: an attach taken after the observer has handed the socket
        # its tail is holding that reply's text and that reply's run id, and
        # two different replies differ there for the most ordinary reason.
        turn_for(store, "rA")
        await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
        await socket.attach_driven()
        first = scalar_state(socket)
        first_marks = set(socket.marks)
        await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
        await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})
        await until(lambda: socket.sends.count("audio.end") == 1, what="no audio.end")

        # A cancelled reply in between, because the cancel path sets flags the
        # ordinary one does not (`_drop`, `_end_reason`, `_cancel_epoch`).
        turn_for(store, "rB")
        await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rB", "text": REPLY_B})
        await socket.attach_driven()
        await until(lambda: socket._utterance_open, what="B never became audible")
        await observer.on_frame(
            {"type": "run_state", "run_id": "rB", "state": "aborted", "reason": "user"}
        )
        await until(lambda: socket.sends.count("audio.cancelled") == 1, what="no cancel")

        turn_for(store, "rC")
        await observer.on_frame({"type": "user_message_ack", "run_id": "rC"})
        await socket.attach_driven()
        third = scalar_state(socket)

        drift = {
            name: (first.get(name), third.get(name))
            for name in set(first) | set(third)
            if name not in CUMULATIVE and first.get(name) != third.get(name)
        }
        assert drift == {}, f"per-reply state survived into the next reply: {drift}"

        # The two objects the filter above cannot compare, by hand.
        assert socket._cutter.buffer == "", "the cutter still holds the last reply"
        assert socket._cutter.cuts == 0
        assert set(socket.marks) == first_marks, "the marks of two replies on one row"

        # And the declaration itself is the reset: every name in it is an attribute
        # of the session, so a typo in the dict is a failure here and not a silent
        # no-op three replies later.
        for name in DRIVEN_REPLY_STATE:
            assert hasattr(socket, name), f"{name} is declared per-reply and does not exist"
