"""303: no turn from nothing; a left bound without a VAD edge; who was bound.

Brief `docs/tasks/303-the-second-pass-may-not-invent-a-turn.md`, box gx10-2.
These tests FIX where 302's PINNED. Results 302 recorded what the gateway did
on 2026-10-29 at 18:40:25Z -- a second pass over 2.944 s of silence became a
turn the robot answered -- deliberately, so this landing would have a
before-picture that is not a lie. Every 302 assertion this landing flips is
named in `docs/results/303-the-second-pass-may-not-invent-a-turn.md`.

The three sections:

1. **No turn from nothing.** With no streaming text AND a VAD peak under the
   threshold, `transcribe` makes no request and commits nothing; the capture
   ends with one `stt_source` row carrying a reason, and no `turns` row.
   **The third state is the one that costs something**: a clip the VAD scored
   NO frame over is not a clip with no speech, it is a clip nobody measured,
   and the refusal does not fire on it.
2. **A left bound that does not need a VAD edge.** `UtteranceBuffer.seal`
   names which of three bounds applied and applies `MAX_NO_ONSET_CLIP_S`
   where it can.
3. **The console renders the binding.** `binder.label_for` is the one owner;
   the chat panel's chooser reads it, and `you` is reserved for `source='web'`.

Nothing here opens a socket, calls a model, reads the live store or needs the
GPU. The store is a dict double; no file is named `hexapod.db`.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import re
import time
from pathlib import Path
from typing import Any

import pytest
from brain.console.events import with_speaker_label
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.marks import build_turn_marks_row
from brain.gateway_voice.session import VoiceSession, has_speech
from brain.row_keys import (
    MARKS_SECOND_PASS_BOUND,
    MARKS_SECOND_PASS_CLIP_S,
    MARKS_SECOND_PASS_REASON,
    MARKS_SECOND_PASS_VAD_PEAK,
    MARKS_STREAMING_CHARS,
    MARKS_STT_SOURCE,
    TURN_MARKS_WRITES,
)
from brain.turn import binder

REPO_ROOT = Path(__file__).resolve().parents[2]
SESSION_PY = REPO_ROOT / "brain/src/brain/gateway_voice/session.py"
SECOND_PASS_PY = REPO_ROOT / "brain/src/brain/gateway_voice/second_pass.py"
CONSOLE_HTML = REPO_ROOT / "console/index.html"

#: THE FIXTURE IS A REAL ROW. Results 301's 18:40:25.984Z turn, field for
#: field: `streaming_chars` 0 with an empty partial, a clip of 2.944 s, the
#: VAD's peak over it 0.0018 against its 0.5 threshold, 113 ms after the
#: 18:40:22.706Z unmute. Granite answered "thank you" into it and the gateway
#: committed it.
FIXTURE_CLIP_S = 2.944
FIXTURE_PEAK = 0.0018
FIXTURE_THRESHOLD = 0.5
FIXTURE_STREAMING = ""
PHANTOM = "thank you"

#: THE CONTROL, and it is the whole reason the refusal is two terms and not
#: one. The same two words, SPOKEN: streaming text present, a VAD peak well
#: over the threshold. Results 301 part 6: the other 15 second-pass rows in
#: his window all had streaming text, so a refusal on "nothing heard" costs
#: a real short reply nothing -- and this asserts that rather than repeating
#: it.
CONTROL_STREAMING = "thank you"
CONTROL_PEAK = 0.9972  # his 18:40:27.907Z `turn_cut` row, verbatim


def _silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(seconds * sp.SAMPLE_RATE)


def _run(coro):
    return asyncio.run(coro)


def _granite(url, pcm, key, timeout, model, contexts):
    """The engine's answer at 18:40:25Z, as a `_post` double.

    Production's signature, positionally -- `_post`'s own docstring says why
    a defaulted `model` here would let a stale double pass while production
    sent a field it never saw.
    """
    return "Thank you."


# =========================================================================
# 1. NO TURN FROM NOTHING
# =========================================================================


def test_the_18_40_25z_fixture_commits_nothing_and_names_why():
    """The fixture, field for field, through the production function.

    No request is made at all -- the `_post` double raises if called -- so
    the engine never gets the chance to write words into silence.
    """
    def never(url, pcm, key, timeout, model, contexts):  # pragma: no cover - must not run
        raise AssertionError("the engine was asked to transcribe silence")

    res = _run(sp.transcribe(
        _silence(FIXTURE_CLIP_S), FIXTURE_STREAMING, url="http://x",
        peak_prob=FIXTURE_PEAK, vad_threshold=FIXTURE_THRESHOLD, post=never))

    assert res.source == sp.SOURCE_NO_SPEECH
    assert res.committed_nothing is True
    assert res.reason == sp.REASON_NO_SPEECH
    assert res.text == ""
    assert res.streaming_chars == 0
    #: No request, so no engine is named and there is no latency to report --
    #: the same shape `not pcm` has used since task 285.
    assert res.model is None
    assert res.latency_ms is None
    assert res.second_pass_chars is None
    #: AND THE GATEWAY'S LAST CONTENT TEST NOW REFUSES IT. This is the whole
    #: chain: 302 pinned that the engine's answer passed `has_speech` on its
    #: way to a `chat.send`; the streaming final it is no longer written over
    #: does not.
    assert has_speech(PHANTOM) is True
    assert has_speech(res.text) is False


def test_a_real_short_reply_still_commits_on_either_half():
    """The control, both ways round, because the rule is an AND.

    Streaming text present is enough on its own, and a VAD peak over the
    threshold is enough on its own. A refusal that needed both to be good
    would have cost him every short reply the streaming model dropped a word
    of -- which is the case the second pass was built for.
    """
    #: Streaming text, and a peak UNDER the threshold.
    res = _run(sp.transcribe(
        _silence(FIXTURE_CLIP_S), CONTROL_STREAMING, url="http://x",
        peak_prob=FIXTURE_PEAK, vad_threshold=FIXTURE_THRESHOLD,
        post=_granite))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.text == "Thank you."
    assert res.reason is None

    #: No streaming text, and a peak OVER the threshold -- his real
    #: 18:40:27.907Z clip's own peak. This is the case the second pass exists
    #: for: the streaming model dropped the words and the VAD heard them.
    res = _run(sp.transcribe(
        _silence(FIXTURE_CLIP_S), "", url="http://x",
        peak_prob=CONTROL_PEAK, vad_threshold=FIXTURE_THRESHOLD,
        post=_granite))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.text == "Thank you."
    assert res.streaming_chars == 0


def test_an_unmeasured_clip_is_not_a_silent_one():
    """THE THIRD STATE, and it is the one a two-case fix gets wrong.

    `peak_prob is None` means the VAD scored no frame over this clip -- no
    model, no onnxruntime, a socket that fed none. That is the subject not
    having been OBSERVED, not a reading of zero, and reading it as zero would
    make a VAD-less build refuse every turn it ever heard. CLAUDE.md: a zero
    is checked for whether its subject was observable before it is read as
    clean.
    """
    res = _run(sp.transcribe(
        _silence(FIXTURE_CLIP_S), "", url="http://x", peak_prob=None,
        vad_threshold=FIXTURE_THRESHOLD, post=_granite))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.text == "Thank you."
    #: And the boundary itself: a peak exactly AT the threshold is not under
    #: it. The VAD's own `prob >= self.threshold` opens on equality, so the
    #: refusal must not fire where the VAD would have opened.
    at = _run(sp.transcribe(
        _silence(FIXTURE_CLIP_S), "", url="http://x",
        peak_prob=FIXTURE_THRESHOLD, vad_threshold=FIXTURE_THRESHOLD,
        post=_granite))
    assert at.source == sp.SOURCE_SECOND_PASS


def test_the_refusal_is_fed_by_the_vad_tap_through_the_real_wiring():
    """`vad.on_frame` reaches the clip, driven rather than argued.

    CLAUDE.md: a plan's dependency arrow is not a wiring. `ScriptedVad` is
    the production tap's own double -- `session.__init__` assigns
    `vad.on_frame` and this asserts the buffer's peak moved through that
    assignment, not through a direct call.
    """
    from brain.gateway_voice.vad import ScriptedVad

    vad = ScriptedVad()
    s = _session(vad=vad)
    #: Both readers are still on the one slot: the cut tap was here first.
    assert list(s.cut._frames) == []
    vad.prob = FIXTURE_PEAK
    vad.feed(_silence(1.0))
    assert s._second_pass_audio.peak_prob == pytest.approx(FIXTURE_PEAK)
    assert len(s.cut._frames) > 0, "the cut tap lost its frames to the chain"
    #: A louder window raises the peak and a quieter one does not lower it.
    vad.prob = CONTROL_PEAK
    vad.feed(_silence(0.5))
    vad.prob = 0.0
    vad.feed(_silence(0.5))
    assert s._second_pass_audio.peak_prob == pytest.approx(CONTROL_PEAK)
    #: And the measure is per CLIP: `take` resets it with everything else.
    s._second_pass_audio.take()
    assert s._second_pass_audio.peak_prob is None


def _session(**kw: Any) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = kw.pop("config", None) or VoiceConfig.from_env({
        "BRAIN_VOICE_SECOND_PASS": "1",
        "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000",
    })
    kw.setdefault("ledger", [].append)
    return VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                        stt_engine=None, tts_engine=None, **kw)


@contextlib.contextmanager
def _engine(*, never: bool = False):
    """`second_pass.transcribe` with a `_post` double injected.

    `transcribe` binds `post=_post` as a DEFAULT, evaluated at import, so
    patching the module attribute does not reach it and the call dials the
    configured URL for real -- which `tests/conftest.py` blocks, correctly.
    The real `transcribe` still runs: only the HTTP leg is doubled, so every
    branch this landing added is the production one.

    `never=True` asserts the engine is not asked at all, which is half of
    what the refusal is for.
    """
    def post(url, pcm, key, timeout, model, contexts):
        if never:  # pragma: no cover - the assertion is that this never runs
            raise AssertionError("the engine was asked to transcribe silence")
        return "Thank you."

    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        kw["post"] = post
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def test_the_capture_ends_with_one_countable_row_and_no_turn():
    """END TO END through `_emit_final`, which is where the defect lived.

    Results 302: `_emit_final` runs the second pass BEFORE `has_speech`, so
    an empty streaming final became a turn through the answer written over
    it. The order is UNCHANGED by this landing -- what changed is that the
    answer is not written. This drives the production entry point with the
    fixture and asserts both halves: no `chat.send`, and one `turn_marks`
    row that a census can count by `stt_source` alone.
    """
    rows: list[dict[str, Any]] = []
    s = _session(ledger=rows.append, drive=True)
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    #: The clip, and the VAD having scored it. Fed through `note_vad` rather
    #: than assigned, so the state is reached by the production path.
    s._second_pass_audio.add(_silence(FIXTURE_CLIP_S))
    for _ in range(int(FIXTURE_CLIP_S * sp.SAMPLE_RATE / 512)):
        s._second_pass_audio.note_vad(FIXTURE_PEAK)
    s.marks["final"] = time.monotonic()

    with _engine(never=True):
        _run(s._emit_final("", "pause", False))

    assert submitted == [], "the capture became a turn"
    marks = [row for row in rows if row.get("event") == "turn_marks"]
    assert len(marks) == 1, rows
    row = marks[0]
    assert row[MARKS_STT_SOURCE] == sp.SOURCE_NO_SPEECH
    assert row[MARKS_SECOND_PASS_REASON] == sp.REASON_NO_SPEECH
    assert row[MARKS_STREAMING_CHARS] == 0
    assert row[MARKS_SECOND_PASS_VAD_PEAK] == pytest.approx(FIXTURE_PEAK)
    assert row[MARKS_SECOND_PASS_CLIP_S] == pytest.approx(FIXTURE_CLIP_S, abs=0.01)
    assert row[MARKS_SECOND_PASS_BOUND] == sp.BOUND_NO_ONSET
    #: And the gateway recorded WHY it dropped the turn, on its own row, so
    #: the refusal is findable from the drop as well as from the clip.
    null = [row for row in rows if row.get("event") == "turn_null_run"]
    assert len(null) == 1 and null[0]["gate"] == "gateway:no-speech"


def test_a_refused_capture_does_not_swallow_the_next_turn_s_marks():
    """RESULTS 291 SECTION 4.3, which is why this test exists at all.

    The phantom did not only invent a turn: his REAL 18:40:27.981Z utterance
    has zero `turn_marks` rows carrying its own run id, because the marks row
    written for it at 18:40:27.886Z carries the PHANTOM's reply run
    (`r2c6005d2de5a`) together with the real clip's fields -- 2.176 s,
    21 chars. So "suppress the phantom" had to be checked for whether it
    drops the next capture's row rather than returning it.

    **It does not, and the mechanism is worth stating because it is not
    obvious.** A SUBMITTED turn does not write its `turn_marks` row in
    `_emit_final`: the row is written by `_finish_turn` when that turn's
    REPLY ends. At 18:40 the phantom's reply was still open when his real
    final arrived, so the real capture's `_maybe_second_pass` set
    `self._stt_source` and the phantom's `_finish_turn` then TOOK it -- one
    row, the phantom's run id, the real clip's fields, and no row left for
    the real utterance at all.

    A REFUSED capture closes inside `_emit_final` (`has_speech("")` is
    False, so `_finish_turn` runs there), which writes its own block to its
    own row and leaves `_stt_source` None. There is no open reply to inherit
    the next capture's numbers. This drives exactly that sequence.

    What it does NOT settle is the run id attribution itself: a phantom that
    still submitted would still swallow, and `_turn_run_id` is 291's
    territory. Results 303 section 1 names it as an open edge.
    """
    rows: list[dict[str, Any]] = []
    s = _session(ledger=rows.append, drive=True)
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]

    #: Capture 1: the phantom's shape. Refused.
    s._second_pass_audio.add(_silence(FIXTURE_CLIP_S))
    for _ in range(90):
        s._second_pass_audio.note_vad(FIXTURE_PEAK)
    s.marks["final"] = time.monotonic()
    with _engine(never=True):
        _run(s._emit_final("", "pause", False))
    #: THE WHOLE OF THE 291 ANSWER, IN ONE ASSERTION: the refused capture
    #: closed and took its own block, so there is no open reply left to
    #: inherit the next capture's clip fields.
    assert s._stt_source is None

    #: Capture 2: his real one, 2.176 s and 21 characters, the VAD open.
    real_text = "a real short answer x"
    assert len(real_text) == 21
    s._second_pass_audio.add(_silence(2.176))
    for _ in range(60):
        s._second_pass_audio.note_vad(CONTROL_PEAK)
    s.marks["final"] = time.monotonic()
    with _engine():
        _run(s._emit_final(real_text, "pause", False))
    #: The real turn was SUBMITTED, so its row is written when its reply
    #: ends -- which is what `_finish_turn` is, driven here rather than
    #: waited for.
    s._finish_turn("final")

    marks = [row for row in rows if row.get("event") == "turn_marks"]
    assert len(marks) == 2, "a capture lost its row"
    first, second = marks
    assert first[MARKS_STT_SOURCE] == sp.SOURCE_NO_SPEECH
    assert first[MARKS_STREAMING_CHARS] == 0
    assert first[MARKS_SECOND_PASS_CLIP_S] == pytest.approx(FIXTURE_CLIP_S, abs=0.01)
    assert second[MARKS_STT_SOURCE] == sp.SOURCE_SECOND_PASS
    assert second[MARKS_STREAMING_CHARS] == 21
    assert second[MARKS_SECOND_PASS_CLIP_S] == pytest.approx(2.176, abs=0.01)
    assert second[MARKS_SECOND_PASS_REASON] is None
    #: And the real turn still went out.
    #: BRIEF 746 (3): "Thank you." holds fewer than half of its five words,
    #: so the first pass's text is the one that went out.
    assert submitted == [real_text]


def test_the_three_new_fields_are_on_every_row_the_writer_writes():
    """Present and null rather than absent, which is `MARKS_MIC`'s rule.

    Built by calling the real writer (CLAUDE.md: a reader's fixture is BUILT
    BY CALLING THE WRITER), once with no block at all -- the flag off.
    """
    for key in (MARKS_SECOND_PASS_REASON, MARKS_SECOND_PASS_VAD_PEAK,
                MARKS_SECOND_PASS_BOUND):
        assert key in TURN_MARKS_WRITES
    row = build_turn_marks_row(
        {"final": 1.0}, session_id="s", socket_id="k", run_id=None,
        client_msg_id=None, reason="final", drive=False, driven=False,
        transcript="", pcm_bytes=0, sample_rate=24000,
        now_monotonic=1.0, now_wall=1.0)
    assert row[MARKS_SECOND_PASS_REASON] is None
    assert row[MARKS_SECOND_PASS_VAD_PEAK] is None
    assert row[MARKS_SECOND_PASS_BOUND] is None


# =========================================================================
# 2. A LEFT BOUND THAT DOES NOT NEED A VAD EDGE
# =========================================================================


def test_with_no_onset_the_clip_is_bounded_and_the_row_says_which_bound():
    """A capture with no onset and 60 s of frames yields `MAX_NO_ONSET_CLIP_S`.

    Results 301: two of gx10-1's 16 live clips were back at the 60 s cap with
    `lead_s` 0.0, which is results 297's shape behind a phantom head on 20 of
    22 capped clips. `lead_s` is written in this case too, and
    `second_pass_bound` says which bound produced it -- until this landing
    `lead_s` 0.0 meant either "the onset found nothing in front" or "no onset
    ever marked", and a reader had to infer the second from `truncated`.
    """
    buf = sp.UtteranceBuffer()
    buf.add(_silence(60.0))
    for _ in range(100):
        buf.note_vad(0.01)          # the VAD ran, and never opened
    assert buf.seal() == sp.BOUND_NO_ONSET
    assert buf.seconds == pytest.approx(sp.MAX_NO_ONSET_CLIP_S)
    assert buf.lead_s == pytest.approx(60.0 - sp.MAX_NO_ONSET_CLIP_S)
    assert len(buf.take()) == int(sp.MAX_NO_ONSET_CLIP_S) * 2 * sp.SAMPLE_RATE


def test_a_clip_with_an_onset_is_unchanged_by_this_landing():
    """297's bound still wins, and `seal` only names it.

    The control for the branch above: with an onset the head goes bar the
    pre-roll, exactly as results 297 left it, and no new bound touches it
    even when the clip is far longer than `MAX_NO_ONSET_CLIP_S`.
    """
    buf = sp.UtteranceBuffer()
    buf.add(_silence(50.0))
    buf.note_vad(CONTROL_PEAK)
    buf.mark_onset()
    buf.add(_silence(30.0))         # a 30 s utterance, well past the bound
    assert buf.seal() == sp.BOUND_ONSET
    assert buf.seconds == pytest.approx(30.0 + sp.ONSET_PRE_ROLL_S)
    assert buf.lead_s == pytest.approx(50.0 - sp.ONSET_PRE_ROLL_S)


def test_a_clip_the_vad_never_scored_is_not_bounded_at_all():
    """THE THIRD STATE AGAIN, on the other fix.

    A build with no VAD (`vad.load_vad` returns None on a missing model or a
    missing onnxruntime) raises no `speech_start` AND taps no frame, so
    "there was no onset" is not a fact this process holds. Bounding there
    would cut the head off a long utterance on exactly the build that has no
    VAD to find it again, and `MAX_NO_ONSET_CLIP_S` is a margin over a
    sample of SHORT turns (its own comment, and results 303 section 2). The
    old behaviour stands and the row says `unclassified`.
    """
    buf = sp.UtteranceBuffer()
    buf.add(_silence(60.0))
    assert buf.peak_prob is None
    assert buf.seal() == sp.BOUND_UNCLASSIFIED
    assert buf.seconds == pytest.approx(60.0)
    assert buf.lead_s == 0.0


def test_the_no_onset_bound_keeps_the_tail_and_not_the_head():
    """"the last `MAX_NO_ONSET_CLIP_S` seconds before the final", as written.

    A bound that kept the wrong end would pass every length assertion above
    and hand the engine the room instead of the utterance, so the bytes are
    the assertion: two distinguishable fills, and what survives is the
    second.
    """
    buf = sp.UtteranceBuffer()
    buf.add(b"\x05\x00" * (sp.SAMPLE_RATE * 55))    # 55 s of room
    buf.add(b"\x40\x1f" * (sp.SAMPLE_RATE * 5))     # 5 s of "speech"
    buf.note_vad(0.02)
    assert buf.seal() == sp.BOUND_NO_ONSET
    clip = buf.take()
    assert len(clip) == int(sp.MAX_NO_ONSET_CLIP_S) * 2 * sp.SAMPLE_RATE
    assert clip.endswith(b"\x40\x1f" * 100)
    #: and the five seconds of speech are all still in it.
    assert clip.count(b"\x40\x1f") == sp.SAMPLE_RATE * 5


def test_the_seal_runs_above_the_read_which_runs_above_the_take():
    """Pinned from the AST because it is an ORDER and not a value.

    `seal` drops bytes off the head, so it moves `lead_s` and `seconds`. With
    the seal below the read, every no-onset row would report the UNBOUNDED
    clip's numbers under a bounded clip's audio -- a row describing audio
    that was never sent, which is the `_take_stt_source` fault (task 108 B.7)
    in a third field.
    """
    tree = ast.parse(SESSION_PY.read_text(), filename=str(SESSION_PY))
    fns = [n for n in ast.walk(tree)
           if isinstance(n, ast.AsyncFunctionDef) and n.name == "_maybe_second_pass"]
    assert len(fns) == 1
    body = [ast.unparse(stmt) for stmt in fns[0].body]
    seal_at = [i for i, s in enumerate(body) if ".seal()" in s]
    read_at = [i for i, s in enumerate(body) if "_second_pass_audio.lead_s" in s]
    take_at = [i for i, s in enumerate(body) if ".take()" in s]
    assert len(seal_at) == 1 and len(read_at) == 1 and len(take_at) == 1
    assert seal_at[0] < read_at[0] < take_at[0]


# =========================================================================
# 3. THE CONSOLE RENDERS THE BINDING
# =========================================================================


class _Store:
    """A `speaker_bindings` double with the production read's signature.

    `get(collection, key)`, which is what `binder.label_for` calls and what
    `RunEngine.label_for` has always called. A double with a narrower
    signature is the fault CLAUDE.md names at 256.
    """

    def __init__(self, rows: dict[str, dict[str, Any]] | None = None) -> None:
        self.rows = rows or {}
        self.asked: list[tuple[str, str]] = []

    def get(self, collection: str, key: str) -> dict[str, Any] | None:
        self.asked.append((collection, key))
        return self.rows.get(key) if collection == "speaker_bindings" else None


#: THE THREE ROWS THE BRIEF NAMES, from results 301's own window.
BOUND_ROW = {"role": "user", "source": "voice", "speaker": "speaker_1",
             "speaker_epoch": "7742a22d", "turn_seq": 10274}
TAGGED_UNBOUND_ROW = {"role": "user", "source": "voice", "speaker": "speaker_2",
                      "speaker_epoch": "7742a22d", "turn_seq": 10275}
UNTAGGED_ROW = {"role": "user", "source": "voice", "speaker": None,
                "speaker_epoch": None, "turn_seq": 10272}
TYPED_ROW = {"role": "user", "source": "web", "speaker": None,
             "speaker_epoch": None, "turn_seq": 10280}

#: `speaker_bindings` held exactly this for turn 10274 -- name `Ryan`, by
#: face, confidence 0.982 -- while the console showed `speaker_1`.
BINDINGS = {"7742a22d:10274:speaker_1": {"name": "Ryan", "face_id": "450ed9",
                                         "confidence": 0.982,
                                         "bound_by": "face"}}


def test_the_row_carries_the_bound_name_the_raw_tag_or_nothing():
    """`binder.label_for` over the three rows, through the console's decorator.

    One owner: `RunEngine.label_for` delegates to this function, so the
    screen and the model's own user line cannot disagree about who spoke.
    """
    store = _Store(BINDINGS)
    assert with_speaker_label(store, BOUND_ROW)["speaker_label"] == "Ryan"
    assert with_speaker_label(store, TAGGED_UNBOUND_ROW)["speaker_label"] == "speaker_2"
    assert with_speaker_label(store, UNTAGGED_ROW)["speaker_label"] is None
    #: The key is the triple and nothing else was asked for.
    assert ("speaker_bindings", "7742a22d:10274:speaker_1") in store.asked
    #: The row is COPIED: `store_tap` is handed the store's own dict.
    assert "speaker_label" not in BOUND_ROW
    #: An assistant row is untouched -- the field is a user-row field.
    out = with_speaker_label(store, {"role": "assistant", "speaker": None})
    assert "speaker_label" not in out


def test_a_store_that_refuses_gives_back_the_tag_and_never_a_500():
    """A label is not worth a 500 on the transcript route."""
    class _Broken:
        def get(self, collection, key):
            raise RuntimeError("the store is wedged")

    assert with_speaker_label(_Broken(), BOUND_ROW)["speaker_label"] == "speaker_1"


def test_the_engine_and_the_console_share_one_resolution():
    """`RunEngine.label_for` is the delegate, read from the AST.

    A second speller of this resolution is how two renderers come to
    disagree, so the assertion is that there is no second body to drift: the
    method's whole body is the one call.
    """
    engine_py = REPO_ROOT / "brain/src/brain/turn/engine.py"
    tree = ast.parse(engine_py.read_text(), filename=str(engine_py))
    fns = [n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef) and n.name == "label_for"]
    assert len(fns) == 1
    statements = [s for s in fns[0].body if not isinstance(s, ast.Expr)]
    assert len(statements) == 1
    assert ast.unparse(statements[0]) == (
        "return _binder.label_for(self.store, speaker, speaker_epoch, turn_seq)")


def _chooser_source() -> str:
    """`userLabel`'s body, comments stripped.

    Comments go first for the reason results 302 gives: the default is
    DISCUSSED in a comment above the line that applies it, and a bare search
    reports the wrong denominator.
    """
    code = "\n".join(re.sub(r"//.*$", "", line)
                     for line in CONSOLE_HTML.read_text().splitlines())
    start = code.index("userLabel(row) {")
    return code[start:code.index("}", start) + 1]


def test_the_console_chooser_reads_the_binding_and_reserves_you_for_web():
    """THE RENDERER ITSELF, pinned as source because it is JavaScript.

    There is no JS engine in this venv (checked: no quickjs, dukpy, js2py,
    py_mini_racer or STPyV8), and a Python re-implementation of the
    expression would be a SECOND SPELLER agreeing with itself. So the chooser
    is read: a named function with one branch and one fallback chain, pinned
    whole, beside the three rows above that give it its input.
    """
    chooser = _chooser_source()
    assert 'if (row.source === "web") return "you";' in chooser
    assert 'return row.speaker_label || row.speaker || "untagged";' in chooser
    #: `you` is reserved: it appears ONCE in the chooser, on the typed branch.
    assert chooser.count('"you"') == 1
    #: AND THE OLD FALLBACK IS GONE FROM THE WHOLE FILE. Results 302 pinned
    #: `row.speaker || "you"` as the one user-label chooser; it is the
    #: expression this landing removes, so its absence is the fuse.
    code = "\n".join(re.sub(r"//.*$", "", line)
                     for line in CONSOLE_HTML.read_text().splitlines())
    assert re.findall(r'row\.speaker\s*\|\|\s*"you"', code) == []
    #: One chooser, and the renderer calls it rather than inlining a second.
    assert code.count("userLabel(row) {") == 1
    assert code.count("t.userLabel(row)") == 1


def test_the_three_rows_render_three_different_labels():
    """The chooser's fallback chain over the three rows' resolved fields.

    The rows go through the real server-side resolution; the chain the
    browser then applies is `speaker_label || speaker || "untagged"`, which
    is pinned verbatim above. Bound, tagged-unbound and untagged must land on
    three DIFFERENT strings, and none of them is `you`.
    """
    store = _Store(BINDINGS)
    labels = []
    for row in (BOUND_ROW, TAGGED_UNBOUND_ROW, UNTAGGED_ROW):
        out = with_speaker_label(store, row)
        labels.append(out.get("speaker_label") or out.get("speaker")
                      or binder.UNTAGGED)
    assert labels == ["Ryan", "speaker_2", binder.UNTAGGED]
    assert "you" not in labels
    #: And what he TYPED is him, read from the row's source and not from an
    #: empty field.
    typed = with_speaker_label(store, TYPED_ROW)
    assert typed["speaker_label"] is None and typed["source"] == "web"
