"""Brief 662: the first clip starts at its first sound.

The reply's FIRST clause is held at its head until its onset is found, and the
samples ahead of the onset (less the trim's 40 ms pre-roll) are dropped before
anything -- not even `audio.start` -- goes to the Pi. Later clauses keep their
leading pause. The hold's bound is kept: with no onset inside
`CLAUSE_TRIM_HEAD_MAX_MS` the clip goes out whole.

The marks half: `first_delta` is the engine's first delta (the run's STREAMING
row), not the instant a late driven socket attached, and `first_audible` is
`first_heard` plus whatever of clip 0's onset offset was still SENT.

Offline throughout: a shaped TTS engine, a real `VoiceSession`, a real
`RunEngine` for the one test that needs a STREAMING row.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
from array import array

import pytest
from brain.body import Hub
from brain.body import emotion as body_emotion
from brain.gateway import TextDelta, UsageDelta
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice import marks as _marks
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.marks import FIRST_HEARD, TURN_MARKS_EVENT
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_HEAD_ENV,
    CLAUSE_TRIM_HEAD_MAX_MS,
    CLAUSE_TRIM_PREROLL_MS,
    ClauseSilenceTrim,
    clause_trim_head_enabled,
)
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import RunEngine, Turn

asyncio_test = pytest.mark.asyncio

#: Read off the module so this file runs (and fails per test) on the pre-fix tree.
FIRST_AUDIBLE = getattr(_marks, "FIRST_AUDIBLE", "first_audible")

RATE = 24000
MS_PER_CHAR = 60.0
#: Well over the trim's -50 dBFS threshold (-12.2 dBFS).
SPEECH = 8000
#: The live engine's first chunk: 302 ms in 7 of the 8 turns brief 662 read.
CHUNK_MS = 302
DEVICE_RATE = 16000


def ms_samples(ms: float) -> int:
    return int(RATE * ms / 1000)


def ms_bytes(ms: float) -> int:
    return 2 * ms_samples(ms)


def silence(ms: float) -> bytes:
    return bytes(ms_bytes(ms))


def speech(ms: float) -> bytes:
    n = ms_samples(ms)
    return array("h", [SPEECH if i % 2 else -SPEECH for i in range(n)]).tobytes()


class ShapedEngine:
    """`head_ms` of silence, then `MS_PER_CHAR` of speech per character.

    So a character's position in the clause maps to a sample exactly, which
    is what lets "the anchor fires at its word" be checked against the bytes.
    `gate`, when given, parks the stream after its first chunk.
    """

    def __init__(self, head_ms: float, *, gate: asyncio.Event | None = None) -> None:
        self.sample_rate = RATE
        self.head_ms = head_ms
        self.gate = gate
        self.first_out = asyncio.Event()
        self.requests: list[str] = []

    async def health(self) -> dict:
        return {"status": "ok"}

    def pcm(self, text: str) -> bytes:
        return silence(self.head_ms) + speech(len(text) * MS_PER_CHAR)

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append(text)
        pcm = self.pcm(text)
        step = ms_bytes(CHUNK_MS)
        for start in range(0, len(pcm), step):
            yield pcm[start : start + step]
            if not self.first_out.is_set():
                self.first_out.set()
                if self.gate is not None:
                    await self.gate.wait()
            await asyncio.sleep(0)

    async def aclose(self) -> None:
        return None


class Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []
        #: (kind, payload) in wire order, so "nothing before audio.start" is
        #: an ordering assertion and not two independent ones.
        self.wire: list[tuple[str, object]] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)
        self.wire.append(("json", frame.get("type")))

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)
        self.wire.append(("pcm", len(data)))

    @property
    def pcm(self) -> bytes:
        return b"".join(self.binary)


class Harness:
    """A driven session with the emotion tap wired, as `app.py` wires it."""

    def __init__(self, engine, *, run_id: str = "r662test") -> None:
        self.session_id = "reachy"
        self.run_id = run_id
        self.sends = Sends()
        self.rows: list[dict] = []
        self.session = VoiceSession(
            send_json=self.sends.json,
            send_bytes=self.sends.bytes,
            config=VoiceConfig(),
            stt_engine=StubSttEngine(),
            tts_engine=engine,
            ledger=self.rows.append,
        )
        self.session.driven = True
        self.session._turn_run_id = run_id
        self.emitted: list[dict] = []
        self.tap = body_emotion.emotion_tap(self._downstream, anchor=ANCHORS.offer)
        ANCHORS.attach(self.session_id, self.session._offer_anchor)

    def _downstream(self, _sid: str, frame: dict) -> None:
        if frame.get("type") == "emotion":
            self.emitted.append(frame)

    def close(self) -> None:
        ANCHORS.detach(self.session_id, self.session._offer_anchor)

    async def deliver(self, text: str) -> None:
        self.tap(self.session_id,
                 {"type": "assistant_delta", "run_id": self.run_id, "text": text})
        await self.session._on_delta(text)

    async def finish(self) -> None:
        self.tap(self.session_id,
                 {"type": "run_state", "run_id": self.run_id, "state": "final"})
        await self.session._on_terminal("final")
        await self.drain()
        await self.session._maybe_finish_turn("audio_end")

    async def drain(self) -> None:
        for _ in range(8000):
            if not self.session._speech_pending():
                return
            await asyncio.sleep(0.001)
        raise AssertionError("the TTS queue never drained")


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    # The DEPLOYED state: the knob unset, so the default is what is tested.
    monkeypatch.delenv(CLAUSE_TRIM_HEAD_ENV, raising=False)
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    ANCHORS.clear()
    PLAYBACK.clear()


def first_loud_sample(pcm: bytes) -> int:
    samples = array("h")
    samples.frombytes(pcm)
    for i, v in enumerate(samples):
        if v:
            return i
    raise AssertionError("no sound reached the socket")


# --------------------------------------------------------------------------
# 1. clip 0 goes to the socket from its onset, and its anchors still land
# --------------------------------------------------------------------------


def test_the_head_hold_is_on_by_default() -> None:
    """Decision 220: nothing lands behind a switch that is off."""
    assert clause_trim_head_enabled() is True
    assert clause_trim_head_enabled({CLAUSE_TRIM_HEAD_ENV: "0"}) is False


@asyncio_test
async def test_a_600ms_silent_clip_starts_at_its_onset_and_its_tag_fires_at_its_word():
    """The brief's first test. 600 ms of silence, then the words.

    What reaches the socket starts `CLAUSE_TRIM_PREROLL_MS` before the onset,
    and nothing -- not `audio.start` -- goes out ahead of it. The tag on the
    THIRD word is dated in the samples actually SENT, so it lands on that
    word in the stream the Pi plays; with the 600 ms still on the wire the
    character interpolation put it a third of a second early.
    """
    engine = ShapedEngine(600)
    h = Harness(engine)
    try:
        # A leading tag, so `curious` is not the reply's first tag (which
        # part 5 pulls to sample 0) but one dated where it stands.
        await h.deliver("[EMOTION:happy]One two [EMOTION:curious]three four.")
        await h.finish()
    finally:
        h.close()

    spoken = engine.requests[0]
    assert spoken == "One two three four."
    clip = engine.pcm(spoken)
    sent_clip = h.sends.pcm[: len(clip) - ms_bytes(600 - CLAUSE_TRIM_PREROLL_MS)]
    # At its onset: the 560 ms ahead of the pre-roll never left.
    assert sent_clip == clip[ms_bytes(600 - CLAUSE_TRIM_PREROLL_MS):]
    assert first_loud_sample(h.sends.pcm) == ms_samples(CLAUSE_TRIM_PREROLL_MS)
    # ...and audio.start went out with it, not 600 ms of audio earlier.
    kinds = [k if k == "pcm" else v for k, v in h.sends.wire]
    assert kinds.index("audio.start") < kinds.index("pcm")
    assert kinds[: kinds.index("audio.start")].count("pcm") == 0

    # The anchor, against the word's position in the SENT stream.
    word = spoken.index("three")
    at_word = first_loud_sample(h.sends.pcm) + ms_samples(word * MS_PER_CHAR)
    anchors = [f.get("anchor_samples") for f in h.emitted if f.get("tag") == "curious"]
    assert len(anchors) == 1 and anchors[0] is not None
    assert abs(anchors[0] - at_word) <= ms_samples(50), (
        f"the tag fired {1000 * (anchors[0] - at_word) / RATE:+.0f} ms off its word"
    )


@asyncio_test
async def test_a_later_clause_keeps_its_leading_pause_only_with_the_675b_switch_off(
        monkeypatch):
    """Brief 662 held clause 0 only. Brief 675b trims every clause's head by
    the same rule (`BRAIN_CLAUSE_TRIM_HEAD_ALL`, on); off is 662 exactly."""
    for switch, whole in (("0", True), ("1", False)):
        monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD_ALL", switch)
        engine = ShapedEngine(600)
        h = Harness(engine)
        try:
            await h.deliver("One two three four five six. Seven eight nine ten eleven twelve.")
            await h.finish()
        finally:
            h.close()

        assert len(engine.requests) == 2, engine.requests
        first, second = (engine.pcm(t) for t in engine.requests)
        sent = h.sends.pcm
        assert sent.startswith(first[ms_bytes(600 - CLAUSE_TRIM_PREROLL_MS):])
        if whole:
            # The second clip went out whole, its 600 ms included.
            assert sent.find(second) > 0
        else:
            assert sent.find(second) < 0, "clause 1's head was trimmed too"
            assert sent.find(second[ms_bytes(600 - CLAUSE_TRIM_PREROLL_MS):]) > 0


def test_no_onset_within_the_bound_and_the_clip_is_sent_whole() -> None:
    """The bound is kept: past it with no onset, nothing is cut."""
    pcm = silence(CLAUSE_TRIM_HEAD_MAX_MS + 300) + speech(300)
    trim = ClauseSilenceTrim(sample_rate=RATE)
    out = bytearray()
    step = ms_bytes(CHUNK_MS)
    for start in range(0, len(pcm), step):
        for piece in trim.feed(pcm[start : start + step]):
            out += piece
    for piece in trim.flush():
        out += piece
    assert bytes(out) == pcm
    assert trim.head_trim_ms == 0.0
    assert trim.head_trim_bounded is True


@asyncio_test
async def test_a_barge_in_during_the_hold_cancels_with_nothing_sent():
    """The head is held; a barge lands; not one byte or frame of it leaves."""
    gate = asyncio.Event()
    engine = ShapedEngine(600, gate=gate)
    sends = Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=engine,
    )
    await session.on_tts({"type": "tts", "text": "One two three four.", "flush": True})
    await asyncio.wait_for(engine.first_out.wait(), 5.0)
    await asyncio.sleep(0.01)
    # The head is in the trim and not on the socket.
    assert sends.binary == []
    await session._cancel_tts(notify=True, reason="barge_in")
    gate.set()
    for _ in range(50):
        await asyncio.sleep(0.001)
    assert sends.binary == []
    assert [f.get("type") for f in sends.frames] == []
    await session.aclose()


# --------------------------------------------------------------------------
# 3. the marks
# --------------------------------------------------------------------------


def _playback(run_id: str, **extra) -> dict:
    frame = {
        "type": "playback",
        "ts": "2026-11-27T16:04:11.372Z",
        "run_id": run_id,
        "state": "position",
        "samples_played": 480,
        "sample_rate": RATE,
        "position_source": "device",
        "device_rate": DEVICE_RATE,
        "first_speech_sample": 0,
        "buffered_samples_at_start": 0,
    }
    frame.update(extra)
    return frame


async def _marks_for(head_ms: float) -> dict:
    engine = ShapedEngine(head_ms)
    h = Harness(engine)
    try:
        h.session.marks["speech_end"] = 100.0
        await h.deliver("Hello there, Ryan.")
        await h.drain()
        PLAYBACK.note(h.session_id, _playback(h.run_id))
        await h.finish()
    finally:
        h.close()
    rows = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT]
    assert len(rows) == 1
    return rows[0]


@asyncio_test
async def test_the_audible_mark_equals_first_heard_when_nothing_was_trimmed():
    """A clip that opens on its first sample: first heard IS first audible."""
    row = await _marks_for(0)
    marks = row["marks_ms"]
    assert marks[FIRST_HEARD] is not None
    assert marks[FIRST_AUDIBLE] == marks[FIRST_HEARD]


@asyncio_test
async def test_the_audible_mark_adds_the_onset_offset_as_sent():
    """Trimmed: what is left ahead of the onset is the pre-roll, 40 ms."""
    row = await _marks_for(600)
    marks = row["marks_ms"]
    assert marks[FIRST_AUDIBLE] - marks[FIRST_HEARD] == pytest.approx(
        CLAUSE_TRIM_PREROLL_MS, abs=1.0)
    assert row["chain"]["first_delta_to_first_audible_ms"] is None or isinstance(
        row["chain"]["first_delta_to_first_audible_ms"], float)


class _Gateway:
    """One request: the words, slowly enough that the run is still streaming
    when the socket attaches."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        for word in self.text.split(" "):
            yield TextDelta(text=word + " ")
            await asyncio.sleep(0.05)
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        return None


def _epoch(stamp: str) -> float:
    return _dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


@asyncio_test
async def test_first_delta_is_the_streaming_instant_with_a_400ms_late_attach(tmp_path):
    """The console read text 245-445 ms before `first_delta` because the mark
    was the Pi's attach. It is the engine's first delta now."""
    hub = Hub()
    observers = RunObservers(hub)
    rows: list[dict] = []
    session = VoiceSession(
        send_json=Sends().json,
        send_bytes=Sends().bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(sample_rate=RATE, ms_per_char=5.0),
        hub=hub,
        observers=observers,
        ledger=rows.append,
        session_id="reachy",
    )
    store = Store.open(tmp_path / "hexapod.db")
    engine = RunEngine(
        store=store,
        gateway=_Gateway("Hello there Ryan, it is good to hear you again today."),
        broadcast=hub.broadcast,
        tools=ToolRegistry([]),
    )
    await session.start()
    try:
        await engine.submit(Turn(text="hello"))
        streaming = None
        for _ in range(2000):
            streaming = [r for r in store.query("runs", order="id asc")
                         if r["state"] == "STREAMING"]
            if streaming:
                break
            await asyncio.sleep(0.001)
        assert streaming, "the run never streamed"
        await asyncio.sleep(0.4)
        await session.attach_driven()
        await engine.settle()
        for _ in range(8000):
            if not session._speech_pending() and not session.marks:
                break
            await asyncio.sleep(0.001)
    finally:
        await session.aclose()
        store.close()

    marks_rows = [r for r in rows if r.get("event") == TURN_MARKS_EVENT
                  and "first_delta" in (r.get("marks_ms") or {})]
    assert marks_rows, json.dumps(rows, default=str)[:2000]
    row = marks_rows[0]
    anchor = _epoch(row["anchor_ts"])
    first_delta = anchor + row["marks_ms"]["first_delta"] / 1000.0
    attach = anchor + row["marks_ms"]["attach"] / 1000.0
    streamed = _epoch(streaming[0]["ts"])
    assert abs(first_delta - streamed) <= 0.05, (
        f"first_delta is {1000 * (first_delta - streamed):+.0f} ms off STREAMING")
    assert attach - first_delta >= 0.35


# --------------------------------------------------------------------------
# 5. the reply's FIRST tag fires at the start of speech; the rest inline
# --------------------------------------------------------------------------

#: The brief's reply: a short sentence first, then the tag (the prompt's new
#: shape), and a second tag that must stay where it stands.
TAGGED = "Sentence one. [EMOTION:happy] Sentence two. [EMOTION:sad] Three."


def _anchor_of(h: Harness, tag: str) -> dict:
    frames = [f for f in h.emitted if f.get("tag") == tag]
    assert len(frames) == 1, h.emitted
    return frames[0]


@asyncio_test
async def test_the_first_tag_known_before_first_audio_fires_at_sample_zero_and_the_second_inline():
    """happy is known before a sample has gone out: it is pulled to sample 0.
    sad is not the first tag: it lands where it stands, exactly the anchor the
    same reply gives when the first tag already sat at offset 0."""
    h = Harness(ShapedEngine(0))
    try:
        await h.deliver(TAGGED)
        await h.finish()
    finally:
        h.close()

    control = Harness(ShapedEngine(0), run_id="r662ctl")
    try:
        await control.deliver("[EMOTION:happy]Sentence one. Sentence two. [EMOTION:sad] Three.")
        await control.finish()
    finally:
        control.close()

    assert _anchor_of(h, "happy").get("anchor_samples") == 0
    sad = _anchor_of(h, "sad").get("anchor_samples")
    assert sad is not None and sad > 0
    assert sad == _anchor_of(control, "sad").get("anchor_samples")


@asyncio_test
async def test_the_first_tag_after_first_audio_fires_on_arrival_and_the_second_inline():
    """The tag only exists once audio has left (request 2 of the hold): it
    fires AT ONCE, unanchored, and is never held to its character offset."""
    h = Harness(ShapedEngine(0))
    try:
        await h.deliver("Sentence one is long enough to cut on its own. ")
        for _ in range(4000):
            if h.sends.binary and not h.session._speech_pending():
                break
            await asyncio.sleep(0.001)
        assert h.sends.binary, "the first clause never spoke"
        sent_before = len(h.sends.pcm)
        await h.deliver("[EMOTION:happy] Sentence two. [EMOTION:sad] Three.")
        happy_at = len(h.emitted)
        await h.finish()
    finally:
        h.close()

    happy = _anchor_of(h, "happy")
    assert "anchor_samples" not in happy or happy["anchor_samples"] is None
    # On arrival: it went out at the offer, before the clause it heads spoke.
    assert happy_at >= 1 and h.emitted[0] is happy
    sad = _anchor_of(h, "sad").get("anchor_samples")
    assert sad is not None and sad > sent_before // 2


async def _first_cut(text_deltas: list[str]) -> tuple[str, int, list[str]]:
    """(first clause, spoken chars delivered when it was cut, engine requests)."""
    engine = ShapedEngine(0)
    h = Harness(engine)
    seen: list[tuple[str, int]] = []
    delivered = {"spoken": 0}
    original = h.session._speak_clause

    async def spy(clause):
        seen.append((str(clause), delivered["spoken"]))
        await original(clause)

    h.session._speak_clause = spy
    import re as _re
    try:
        for d in text_deltas:
            delivered["spoken"] += len(_re.sub(r"\[[^\]]*\]\s*", "", d))
            await h.deliver(d)
        await h.finish()
    finally:
        h.close()
    return seen[0][0], seen[0][1], engine.requests


@asyncio_test
async def test_first_audio_leaves_at_the_same_instant_with_and_without_the_tag():
    """The tag never moves the first cut, so it never moves first audio."""
    import re as _re
    words = _re.findall(r"\S+\s*", TAGGED)
    plain = [w for w in words if not w.startswith("[")]
    with_tag = await _first_cut(words)
    without = await _first_cut(plain)
    assert with_tag[0] == without[0]
    assert with_tag[1] == without[1]
    assert with_tag[2] == without[2]


# --------------------------------------------------------------------------
# 6. the prompt: the tag right after the first sentence (Ryan, try 2)
# --------------------------------------------------------------------------


def _body_language() -> str:
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2]
    text = (root / "prompts" / "AGENTS.md").read_text(encoding="utf-8")
    return text.split("## Body Language", 1)[1].split("\n## ", 1)[0]


def test_the_prompt_puts_the_tag_right_after_the_first_sentence():
    """Ryan, 2026-11-27: "Let's go with the try 2". The tag follows one short
    spoken sentence, is never first and never left out, and an expression is
    a tag and never narrated in words ("I blinked, then laughed")."""
    section = _body_language()
    assert "**Every reply has a tag right after its first sentence.**" in section
    assert "Write one short spoken sentence, then at once the `[EMOTION:x]`" in section
    assert "Never leave it out and never put it first" in section
    assert "never told in words: do not narrate your face or body" in section
    # The tag-first rule it replaces is gone, in all its places.
    assert "A reply starts with a tag." not in section
    assert "The first characters you write are an `[EMOTION:x]` tag" not in section
    assert "the reply still starts with a tag, never with a word" not in section
    assert "open with that `[EMOTION:x]`" not in section
