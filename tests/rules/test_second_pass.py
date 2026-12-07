"""Task 108 B.2: the second pass's sequence, and that it fails open every way.

Ryan, 2026-09-25: "Let's build and enable the second-pass transcriber."

The streaming recogniser damages proper names and results 103 found no setting
that reaches the shape. This path re-reads the committed audio with a stronger
model -- but it sits in front of the one thing the robot cannot do without, so
every branch here is about what happens when it does NOT work.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice.second_pass import (
    MAX_BUFFER_BYTES,
    MAX_BUFFER_S,
    MODEL,
    ONSET_PRE_ROLL_S,
    SAMPLE_RATE,
    SOURCE_ERROR,
    SOURCE_SECOND_PASS,
    SOURCE_STREAMING,
    SOURCE_TIMEOUT,
    UtteranceBuffer,
    transcribe,
)

STREAM = "Did you find Wald?"
BETTER = "Did you find Waldo?"
PCM = b"\x00\x01" * 16000          # 2 s of 16 kHz PCM16


#: NOT A REAL ADDRESS, DELIBERATELY: every test here injects its own `post`,
#: so nothing dials this and the value only has to be URL-shaped. 192.0.2.0/24
#: is RFC 5737 TEST-NET-1, reserved for documentation and unroutable, so this
#: fixture cannot go stale with a box again -- it carried the 200G fabric's
#: `192.168.200.2:18804` until that cable came out on 2026-10-07/08 (task 147),
#: which is also when the PRODUCTION default moved off it
#: (`gateway_voice/config.py`, where the live value belongs).
FAKE_URL = "http://192.0.2.1:18804/v1/audio/transcriptions"


def run(**kw):
    kw.setdefault("url", FAKE_URL)
    return asyncio.run(transcribe(PCM, STREAM, **kw))


# ------------------------------------------------- (1) inside the deadline


def test_a_second_pass_inside_the_deadline_is_the_text_the_brain_acts_on():
    def fast(url, pcm, key, timeout, model):
        return BETTER

    r = run(post=fast, deadline_ms=400)
    assert r.source == SOURCE_SECOND_PASS
    assert r.text == BETTER
    assert r.used_second_pass
    assert r.streaming_chars == len(STREAM)
    assert r.second_pass_chars == len(BETTER)
    assert r.differs is True
    assert r.latency_ms is not None


def test_two_texts_that_agree_are_not_reported_as_differing():
    """`differs` is the field a reader counts to ask whether the second pass is
    earning its place; casing and trailing punctuation are not a disagreement
    about the words."""
    def same(url, pcm, key, timeout, model):
        return STREAM.upper()

    r = run(post=same)
    assert r.source == SOURCE_SECOND_PASS
    assert r.differs is False


# ------------------------------------------------- (2) after the deadline


def test_a_late_second_pass_is_discarded_and_the_streaming_final_is_used():
    """And the late reply must not reach the NEXT turn. A stamp applied to the
    turn after the one it belongs to is the exact fault results 95 spent two
    rounds removing from the first-sound instrument."""
    def slow(url, pcm, key, timeout, model):
        import time
        time.sleep(0.40)
        return BETTER

    r = run(post=slow, deadline_ms=120)
    assert r.source == SOURCE_TIMEOUT
    assert r.text == STREAM, "the brain acts on the streaming final"
    assert r.second_pass_chars is None, "a late text is not recorded as a text"
    assert r.differs is None
    assert r.latency_ms is not None and r.latency_ms >= 120

    #: The next turn is unaffected: a fresh call with a fast responder gets its
    #: own answer and not the late one.
    def fast(url, pcm, key, timeout, model):
        return BETTER

    nxt = run(post=fast, deadline_ms=400)
    assert nxt.source == SOURCE_SECOND_PASS and nxt.text == BETTER


# ------------------------------------------------- (3) it errors


@pytest.mark.parametrize("boom", [
    OSError("connection refused"),
    ValueError("not json"),
])
def test_an_error_keeps_the_streaming_final_and_names_itself(boom):
    def bad(url, pcm, key, timeout, model):
        raise boom

    r = run(post=bad)
    assert r.source == SOURCE_ERROR
    assert r.text == STREAM
    assert r.differs is None


def test_an_empty_transcript_is_not_an_improvement_on_a_final_with_words():
    def empty(url, pcm, key, timeout, model):
        return "   "

    r = run(post=empty)
    assert r.source == SOURCE_ERROR
    assert r.text == STREAM


def test_no_audio_means_no_request_at_all():
    called = []

    def never(url, pcm, key, timeout, model):
        called.append(url)
        return BETTER

    r = asyncio.run(transcribe(b"", STREAM, url="http://x/y", post=never))
    assert r.source == SOURCE_STREAMING
    assert r.text == STREAM
    assert called == [], "an empty utterance must not reach the network"


# ------------------------------------------------- the bounded buffer


def test_the_buffer_is_bounded_and_says_when_it_dropped_audio():
    """A socket that never commits must not grow without bound, and a reader
    has to know the second pass saw less than the streaming model did."""
    b = UtteranceBuffer()
    b.add(b"\x00" * (MAX_BUFFER_BYTES // 2))
    assert not b.truncated
    b.add(b"\x00" * MAX_BUFFER_BYTES)
    assert b.truncated
    assert len(b.take()) <= MAX_BUFFER_BYTES


def test_the_buffer_keeps_the_END_of_an_overlong_utterance():
    """Oldest first, because a late commit is about the tail."""
    b = UtteranceBuffer()
    b.add(b"A" * MAX_BUFFER_BYTES)
    b.add(b"Z" * 1000)
    out = b.take()
    assert out.endswith(b"Z" * 1000)
    assert len(out) <= MAX_BUFFER_BYTES


def test_take_resets_so_one_utterance_is_never_sent_twice():
    b = UtteranceBuffer()
    b.add(b"\x11" * 640)
    assert b.take() == b"\x11" * 640
    assert b.take() == b""


# ------------------------------------------------- (4) the flag is off


def test_with_the_flag_off_no_request_is_made_and_no_block_is_written():
    """The default. A restart that does not name the flag must change nothing:
    no audio buffered, no socket opened, and no `stt_source` on the row -- its
    `stt_source is None` is how a reader tells "the flag was off" from "the
    second pass declined" (`second_pass_timeout`, `second_pass_error`), which
    are different facts and must not collapse.
    """
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.marks import build_turn_marks_row

    cfg = VoiceConfig()
    assert cfg.second_pass is False, "the flag ships OFF"

    row = build_turn_marks_row(
        {"speech_end": 10.0, "final": 10.5},
        session_id="reachy", socket_id="s1", run_id="r1",
        now_monotonic=100.0, now_wall=1_700_000_000.0)
    #: PRESENT AND None, not absent: the row's shape is a contract
    #: (`test_the_turn_marks_row_is_unchanged_by_the_instrument`), and a key
    #: that appears and disappears makes every reader write a branch.
    #: `stt_source is None` is "the flag was off"; `second_pass_timeout` is
    #: the flag ON and the pass declining, and those are different facts.
    assert row["stt_source"] is None
    assert row["second_pass_ms"] is None
    assert row["texts_differ"] is None


def test_the_block_reaches_the_row_when_the_flag_is_on():
    from brain.gateway_voice.marks import build_turn_marks_row

    row = build_turn_marks_row(
        {"speech_end": 10.0, "final": 10.5},
        session_id="reachy", socket_id="s1", run_id="r1",
        now_monotonic=100.0, now_wall=1_700_000_000.0,
        stt_source={"stt_source": SOURCE_SECOND_PASS, "second_pass_ms": 21.0,
                    "streaming_chars": 18, "second_pass_chars": 19,
                    "texts_differ": True, "second_pass_truncated": False})
    assert row["stt_source"] == SOURCE_SECOND_PASS
    assert row["texts_differ"] is True
    assert row["second_pass_ms"] == 21.0
    #: and no text of his anywhere on the row
    for v in row.values():
        assert v not in (STREAM, BETTER)


def test_the_declared_keys_and_the_written_keys_agree():
    """The row-key contract is what caught B.5's undeclared field; this asserts
    the new six are declared rather than waiting for that test to fail."""
    from brain.row_keys import TURN_MARKS_WRITES

    for name in ("stt_source", "second_pass_ms", "streaming_chars",
                 "second_pass_chars", "texts_differ", "second_pass_truncated",
                 #: TASK 285's seventh, so a `stt_source` census the day
                 #: after the Granite swap can be split by engine.
                 "second_pass_model"):
        assert name in TURN_MARKS_WRITES, name


# ------------------------------------------------- a 401 is not a slow service


def test_a_401_reads_as_an_error_with_its_status_not_as_a_timeout():
    """A wrong or missing key must be DIAGNOSABLE from the row.

    An auth failure that lands in the timeout path is indistinguishable from a
    slow engine, and the operator then tunes a deadline that was never the
    problem. The HTTP status is not a secret -- the key is, and no key, text or
    body goes on the row.
    """
    import urllib.error

    def unauthorised(url, pcm, key, timeout, model):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

    r = run(post=unauthorised, deadline_ms=400)
    assert r.source == SOURCE_ERROR, "a 401 is an error, never a timeout"
    assert r.text == STREAM, "and it still fails open"
    assert r.http_status == 401, "the status is on the result, so the row can carry it"


def test_a_transport_failure_has_no_status_rather_than_a_made_up_one():
    def refused(url, pcm, key, timeout, model):
        raise OSError("connection refused")

    r = run(post=refused)
    assert r.source == SOURCE_ERROR
    assert r.http_status is None, "absent, never a stand-in value"


def test_a_timeout_carries_no_status_either():
    def slow(url, pcm, key, timeout, model):
        import time
        time.sleep(0.30)
        return BETTER

    r = run(post=slow, deadline_ms=100)
    assert r.source == SOURCE_TIMEOUT
    assert r.http_status is None


# ------------------------------------------------- B.7: it must not bleed


def _session():
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    rows: list[dict] = []
    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=VoiceConfig(),
                     stt_engine=None, tts_engine=None, ledger=rows.append)
    return s, rows


def test_the_second_pass_block_is_TAKEN_with_the_marks_not_merely_read():
    """TASK 108 B.7. The block is per-TURN and must leave with its turn.

    gx10-1 found `stt_source='second_pass'` and `second_pass_ms=113.9`
    IDENTICAL on a 16:48Z voice turn and on wake-triggered turns at 17:20Z and
    17:24Z that had no speech at all. The field was set on the turn that ran a
    second pass and then READ by every later row, so a turn that never called
    the second pass published the previous turn's numbers as its own.

    Same family as the `_audio_run_id` fallback results 95 removed: a value
    that survives its turn on purpose, consulted by a turn it does not belong
    to.
    """
    s, _rows = _session()
    s._stt_source = {"stt_source": SOURCE_SECOND_PASS, "second_pass_ms": 113.9,
                     "streaming_chars": 18, "second_pass_chars": 19,
                     "texts_differ": True, "second_pass_truncated": False,
                     "second_pass_status": None}

    taken = s._take_stt_source()
    assert taken is not None and taken["second_pass_ms"] == 113.9
    assert s._stt_source is None, (
        "TAKEN, not read: the next turn's row must not be able to find it")
    assert s._take_stt_source() is None, "and it is gone, not merely stale"


def test_a_turn_that_ran_no_second_pass_carries_NULL_not_the_last_turn_s():
    """The wake-triggered turn that follows a voice turn. Every second-pass
    field NULL, because nothing joined for THIS turn -- absent, never the
    previous turn's value wearing this turn's timestamp."""
    from brain.gateway_voice.marks import build_turn_marks_row

    s, _rows = _session()
    s._stt_source = {"stt_source": SOURCE_SECOND_PASS, "second_pass_ms": 113.9,
                     "streaming_chars": 18, "second_pass_chars": 19,
                     "texts_differ": True, "second_pass_truncated": False,
                     "second_pass_status": None}

    # turn 1: the voice turn. It takes the block.
    row1 = build_turn_marks_row(
        {"speech_end": 10.0, "final": 10.5}, session_id="reachy",
        socket_id="s1", run_id="r1", now_monotonic=100.0, now_wall=1_700_000_000.0,
        stt_source=s._take_stt_source())
    assert row1["stt_source"] == SOURCE_SECOND_PASS
    assert row1["second_pass_ms"] == 113.9

    # turn 2: a wake turn, no speech, no second pass.
    row2 = build_turn_marks_row(
        {"final": 20.0}, session_id="reachy", socket_id="s1", run_id="r2",
        now_monotonic=200.0, now_wall=1_700_000_100.0,
        stt_source=s._take_stt_source())
    for field in ("stt_source", "second_pass_ms", "streaming_chars",
                  "second_pass_chars", "texts_differ", "second_pass_truncated",
                  "second_pass_status", "second_pass_model"):
        assert row2[field] is None, f"{field} carried forward from the voice turn"


# ===================================================================
# TASK 285: THE MODEL IS A KNOB, AND THE ROW NAMES THE ENGINE
# ===================================================================
#
# Ryan, decision 112, 2026-10-25: "I'd like to try granite as the second term
# live". Results 279 recommended KEEP and he ruled otherwise, so the swap is
# three lines in gx10-1's `brain.env` and a restart. Everything below exists
# because a swap made by configuration has to be (a) inert until the
# configuration says otherwise and (b) visible on the row afterwards.


def test_the_model_knob_defaults_to_the_literal_the_gateway_already_sent():
    """NOTHING CHANGES UNTIL THE ENV SAYS SO.

    `_post` carried the literal `parakeet-tdt`; the default must be that same
    string by IDENTITY with the module constant, not a second spelling of it,
    or the default drifts the first time one of the two is edited.
    """
    from brain.gateway_voice.config import VoiceConfig

    assert MODEL == "parakeet-tdt"
    #: DECISION 376 / BRIEF 883: the default is now the candidate's id, by
    #: identity with its module constant; `MODEL` stays as the way back.
    from brain.gateway_voice.second_pass import CANDIDATE_MODEL
    assert VoiceConfig().second_pass_model is CANDIDATE_MODEL
    assert VoiceConfig.from_env({}).second_pass_model is CANDIDATE_MODEL


def test_the_model_knob_is_read_and_an_empty_one_is_not_an_empty_field():
    from brain.gateway_voice.config import VoiceConfig

    cfg = VoiceConfig.from_env(
        {"BRAIN_VOICE_SECOND_PASS_MODEL": "granite-speech-4.1-2b"})
    assert cfg.second_pass_model == "granite-speech-4.1-2b"
    #: An operator who clears the knob gets the default, not a request with
    #: no model in it: the engine would 400 or silently pick its only model,
    #: and "cleared" must not be a way to send a malformed field.
    from brain.gateway_voice.second_pass import CANDIDATE_MODEL
    assert VoiceConfig.from_env(
        {"BRAIN_VOICE_SECOND_PASS_MODEL": "   "}).second_pass_model == CANDIDATE_MODEL


def test_the_deadline_knob_is_read_and_1000_is_reachable():
    """Ryan, 2026-10-25 19:39Z: "lets up that to a second of latency".

    The knob existed before task 285; what is pinned here is that the value
    he is going to write reaches the config as a float, because the deadline
    and the model are written in the same three lines and a task that only
    proved one of them would have proved the swap half-way.
    """
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.second_pass import DEADLINE_MS

    assert VoiceConfig.from_env({}).second_pass_deadline_ms == DEADLINE_MS
    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000"})
    assert cfg.second_pass_deadline_ms == 1000.0


def test_the_model_the_caller_names_is_the_model_the_request_carries():
    """Through `transcribe` to the double, and on to the result."""
    seen = {}

    def capture(url, pcm, key, timeout, model):
        seen["model"] = model
        return BETTER

    r = run(post=capture, model="granite-speech-4.1-2b")
    assert seen["model"] == "granite-speech-4.1-2b"
    assert r.model == "granite-speech-4.1-2b"


def test_the_multipart_body_carries_the_model_part():
    """THE WIRE, NOT THE ARGUMENT.

    `transcribe` passing `model` along proves nothing about the bytes: the
    name has to land in the `model` form field, which is where the engine
    reads it. `urlopen` is swapped for a capture so the real `_post` builds
    the real body.
    """
    import urllib.request

    from brain.gateway_voice import second_pass as sp

    captured = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"text": "ok"}'

    def fake_urlopen(req, timeout=None):
        captured["body"] = req.data
        captured["headers"] = dict(req.header_items())
        return _Resp()

    real = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        out = sp._post("http://192.0.2.1:18806/v1/audio/transcriptions",
                       PCM, "k", 1.0, "granite-speech-4.1-2b")
    finally:
        urllib.request.urlopen = real

    assert out == "ok"
    body = captured["body"]
    assert (b'Content-Disposition: form-data; name="model"\r\n\r\n'
            b'granite-speech-4.1-2b\r\n') in body
    assert b"parakeet-tdt" not in body
    #: and the key is a header, never a form field or a query string
    assert b"k" not in body.split(b"RIFF")[0].replace(b"----hexapod", b"")


def test_a_post_double_carries_production_s_signature():
    """A STALE DOUBLE MUST FAIL LOUDLY, NOT SILENTLY.

    CLAUDE.md, incident 256: a two-positional store double let the
    `tool_call` row never be written once in production, the `TypeError`
    swallowed by a fail-open handler. `transcribe`'s fail-open is the same
    shape -- a `TypeError` from `post` lands in the error branch and returns
    the streaming text -- so a double that is one parameter behind
    production would read as "the engine declined" forever. `model` is
    therefore REQUIRED on `_post`, and this asserts the arity every double in
    this file is written against.
    """
    import inspect

    from brain.gateway_voice import second_pass as sp

    params = list(inspect.signature(sp._post).parameters)
    assert params == ["url", "pcm", "key", "timeout_s", "model"]
    assert all(
        p.default is inspect.Parameter.empty
        for p in inspect.signature(sp._post).parameters.values()), (
        "every parameter is required, so a stale double raises TypeError")


def test_a_miss_names_the_engine_it_missed_on():
    """The timeout and error rows carry the model, and that is the point.

    "Granite missed the deadline" and "Parakeet missed the deadline" are the
    two facts the day after the swap most needs to tell apart, and
    `stt_source` alone says neither.
    """
    import time
    import urllib.error

    def slow(url, pcm, key, timeout, model):
        time.sleep(0.30)
        return BETTER

    r = run(post=slow, deadline_ms=50, model="granite-speech-4.1-2b")
    assert r.source == SOURCE_TIMEOUT
    assert r.text == STREAM, "a miss still returns the streaming text"
    assert r.model == "granite-speech-4.1-2b"

    def unauthorised(url, pcm, key, timeout, model):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

    e = run(post=unauthorised, model="granite-speech-4.1-2b")
    assert e.source == SOURCE_ERROR
    assert e.model == "granite-speech-4.1-2b"
    assert e.http_status == 401


def test_no_request_means_no_engine_is_named():
    """`model` is None in exactly one case: nothing was sent."""
    r = asyncio.run(transcribe(b"", STREAM, url=FAKE_URL,
                               model="granite-speech-4.1-2b"))
    assert r.source == SOURCE_STREAMING
    assert r.model is None


def test_the_row_carries_the_engine_the_turn_was_sent_to():
    from brain.gateway_voice.marks import build_turn_marks_row

    row = build_turn_marks_row(
        {"speech_end": 10.0, "final": 10.5},
        session_id="reachy", socket_id="s1", run_id="r1",
        now_monotonic=100.0, now_wall=1_700_000_000.0,
        stt_source={"stt_source": SOURCE_SECOND_PASS, "second_pass_ms": 236.0,
                    "streaming_chars": 44, "second_pass_chars": 44,
                    "texts_differ": False, "second_pass_truncated": False,
                    "second_pass_status": None,
                    "second_pass_model": "granite-speech-4.1-2b"})
    assert row["second_pass_model"] == "granite-speech-4.1-2b"


def test_the_session_sends_the_configured_model_and_records_what_it_sent():
    """The wiring, driven through the session rather than argued from it.

    CLAUDE.md: "a plan's dependency arrow is not a wiring". `_maybe_second_pass`
    is the only caller of `transcribe` in production, so this drives it with
    the flag on and a config naming Granite, and asserts both that the
    request carried that name and that the block the row is built from does.
    """
    from brain.gateway_voice import second_pass as sp
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({
        "BRAIN_VOICE_SECOND_PASS": "1",
        "BRAIN_VOICE_SECOND_PASS_MODEL": "granite-speech-4.1-2b",
        "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000",
    })
    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                     stt_engine=None, tts_engine=None, ledger=[].append)
    s._second_pass_audio.add(PCM)

    seen = {}

    async def fake_transcribe(pcm, text, **kw):
        seen.update(kw)
        return sp.SecondPassResult(SOURCE_SECOND_PASS, BETTER, 236.0,
                                   len(text), len(BETTER), True,
                                   model=kw["model"])

    real = sp.transcribe
    sp.transcribe = fake_transcribe
    try:
        out = asyncio.run(s._maybe_second_pass(STREAM))
    finally:
        sp.transcribe = real

    assert out == BETTER
    assert seen["model"] == "granite-speech-4.1-2b"
    assert seen["deadline_ms"] == 1000.0
    assert s._stt_source["second_pass_model"] == "granite-speech-4.1-2b"


# =========================================================================
# TASK 297: WHERE THE CLIP BEGINS
#
# Ryan, 2026-10-29 (his own session, verbatim): "Since changing speech to
# Granite, it often hears a phatom \"Thank you\" at the start of my responses
# when I reply to the robot. I'm not sure if something is getting clipped at
# the wrong spot or there might be some other bug."
#
# It is the clipping. gx10-1 read it (results 297 sections 1-3): `take`
# bounds the clip on the RIGHT at the final and nothing bounded it on the
# LEFT, so the second pass was handed every mic frame since the PREVIOUS
# final, capped at 60 s. A phantom head landed on 20 of 22 clips that hit
# that cap against 7 of 314 under it, and on 0 of 377 Parakeet rows in the
# control window -- a control that was present, not blind: it found 176 of
# 377 heads differing and 51 strict prepends of its own.
#
# THE DEFECT IS REPRODUCED ON THE PRE-FIX CODE in the first test below: an
# unmarked buffer still returns the whole span, which is what every clip was
# before this landing and is also the fail-open a VAD-less build keeps.
# =========================================================================

#: 2 s of his sentence, and a minute of the room in front of it -- the shape
#: of the 20 capped rows. Neither is zero: a zero would read as a file of
#: digital silence, which is not what a microphone sends.
UTTERANCE = b"\x40\x1f" * 32000           # 2.0 s
ROOM = b"\x05\x00" * (16000 * 60)         # 60.0 s


def _buffer_of(head: bytes, tail: bytes, frame: int = 1024):
    """A buffer fed in socket-sized frames, as `on_binary` feeds it."""
    b = UtteranceBuffer()
    blob = head + tail
    for i in range(0, len(blob), frame):
        b.add(blob[i:i + frame])
    return b


def test_an_unmarked_buffer_is_the_whole_gap_the_pre_fix_shape():
    """THE DEFECT, on the code as it was, and the fail-open as it stays.

    No `mark_onset` is the pre-fix call graph exactly -- `reset` had no
    production caller and nothing bounded the left -- and it is also what a
    build whose VAD degraded off still does, because `vad.load_vad` returns
    `None` on a missing model and raises no `speech_start` to mark with.
    """
    b = _buffer_of(ROOM, UTTERANCE)
    out = b.take()
    #: The cap, not the utterance: 62 s went in, 60 s comes out, and 58 of
    #: those 60 are room. This is the clip Granite was being sent. The cap
    #: drops WHOLE frames, so the length lands one frame under it.
    assert b.truncated
    assert MAX_BUFFER_BYTES - 1024 < len(out) <= MAX_BUFFER_BYTES
    assert out.endswith(UTTERANCE)
    assert b.lead_s == 0.0, "nothing was trimmed, and the row must say so"


def test_the_clip_starts_at_the_onset_and_keeps_one_pre_roll():
    b = _buffer_of(ROOM, b"")
    b.mark_onset()
    b.add(UTTERANCE)
    out = b.take()
    expect = int(ONSET_PRE_ROLL_S * 2 * SAMPLE_RATE) + len(UTTERANCE)
    assert len(out) == expect
    #: And it is the END of the room that was kept, not the start of it.
    assert out.endswith(UTTERANCE)


def test_the_pre_roll_keeps_the_syllable_the_vad_opened_on():
    """The mark arrives AFTER the first phoneme, so the trim must reach back.

    Silero opens after `VAD_MIN_SPEECH_S` of consecutive speech scored on
    32 ms windows, and the socket frame carrying the opening window may be
    longer still. A pre-roll shorter than that latency cuts into his first
    word, which is the one thing the second pass exists to get right.
    """
    from brain.gateway_voice.turn_end import VAD_MIN_SPEECH_S

    assert ONSET_PRE_ROLL_S >= VAD_MIN_SPEECH_S * 5


def test_only_the_first_onset_of_a_turn_bounds_the_clip():
    """`turn_end._speech_start_at`'s own semantics, mirrored.

    That field is set on the first `speech_start` of a turn and survives a
    pause that does not finalise; it is cleared in `_reset_turn`. A clip
    re-bounded at the LAST onset would cut his sentence at the first breath,
    which is a worse fault than the one being fixed.
    """
    b = _buffer_of(ROOM, b"")
    b.mark_onset()
    b.add(UTTERANCE)
    b.mark_onset()            # the breath in the middle of his sentence
    out = b.take()
    assert out.endswith(UTTERANCE)
    assert len(out) == int(ONSET_PRE_ROLL_S * 2 * SAMPLE_RATE) + len(UTTERANCE)


def test_take_resets_the_onset_so_the_next_clip_is_bounded_by_its_own():
    b = _buffer_of(ROOM, b"")
    b.mark_onset()
    b.take()
    #: A second turn, and nothing has marked it yet: the fail-open, again.
    b.add(UTTERANCE)
    assert b.take() == UTTERANCE
    #: And a mark on the third turn still works, which it would not if the
    #: latch had survived the take.
    b.add(ROOM[:32000])
    b.mark_onset()
    b.add(UTTERANCE)
    assert b.take().endswith(UTTERANCE)


def test_lead_seconds_is_what_the_trim_dropped_and_is_zero_not_absent():
    """Results 297 section 5.2 asked for this field by name."""
    b = _buffer_of(ROOM, b"")
    b.mark_onset()
    assert b.lead_s == pytest.approx(60.0 - ONSET_PRE_ROLL_S, abs=0.05)
    #: An utterance with nothing in front of it reports 0.0, which says the
    #: onset was marked and found nothing -- not the same fact as no clip.
    c = UtteranceBuffer()
    c.mark_onset()
    assert c.lead_s == 0.0
    c.add(UTTERANCE)
    assert c.take() == UTTERANCE


def test_the_cap_flag_is_about_the_clip_and_not_the_gap_in_front_of_it():
    """`second_pass_truncated` answers "did the second pass see less than the
    streaming model did". Audio the cap dropped BEFORE the onset was never
    part of the utterance, so a row that reported it answered a different
    question -- and that row is the instrument results 297 section 3 built
    its cross-tab from.
    """
    b = _buffer_of(ROOM + ROOM, b"")      # 120 s of room: the cap has fired
    assert b.truncated
    b.mark_onset()
    b.add(UTTERANCE)
    assert not b.truncated, "the cap dropped room, not his words"
    #: A genuinely overlong utterance still says so.
    d = UtteranceBuffer()
    d.mark_onset()
    d.add(b"\x40\x1f" * (MAX_BUFFER_BYTES // 2 + 16000))
    assert d.truncated


def test_the_onset_is_marked_from_the_vad_up_the_real_on_binary_path(tmp_path):
    """THE WIRING, driven through production's entry point.

    Not `mark_onset` called by the test: `ScriptedVad` queues a
    `speech_start`, `session.on_binary` feeds the buffer and then the
    endpointer, and `session.__init__`'s own wiring is what has to carry the
    event to the buffer. On the pre-fix tree this test fails -- the call
    site did not exist -- which is the whole point of driving it from here.
    """
    import asyncio as _asyncio

    from brain.gateway_voice import (
        StubSttEngine,
        StubTtsEngine,
        VoiceSession,
    )
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.vad import ScriptedVad

    from brain import speech_onset

    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    vad = ScriptedVad()
    #: BARGE OFF, because this test is about the clip and not the barge, and
    #: the barge path reaches the floor, the gates and the social layer from
    #: inside a mic frame. The restructured `elif` that carries the onset
    #: keeps the barge arm for `self.config.barge_in` and the suite's own
    #: barge tests drive that branch.
    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                "BRAIN_VOICE_BARGE_IN": "0"})
    #: **THE ONSET WRITER IS INJECTED, AND IT HAS TO BE.** `session.__init__`
    #: wires `vad.on_onset` to `_note_onset`, so the `speech_start` below
    #: publishes BUSY to the speech-onset state -- and this turn never ends,
    #: so it stays busy for the 30 s ceiling. `perception`'s SEV stage and
    #: `social.scene` both read that state, and left on the process
    #: singleton it took three `tests/rules/test_social_gaze_promotion.py`
    #: tests red in the same session while each passed alone: the head
    #: followed `id:Ryan` where the stranded-key control wants `anon:...`.
    #:
    #: MEASURED, NOT GUESSED, and the first two fixes were WRONG: swapping
    #: `speech_onset.set_writer` AFTER this line does nothing, because
    #: `self._onset` is bound at construction (`session.py`, `self._onset =
    #: onset if onset is not None else speech_onset.writer()`), and
    #: redirecting the path alone does not help for the same reason. The
    #: constructor's own `onset=` is the seam, so nothing global is touched
    #: and there is nothing to restore. CLAUDE.md: "a singleton a test
    #: touches is swapped and restored by that file's fixture", and better
    #: still, not touched.
    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                     stt_engine=StubSttEngine(), tts_engine=StubTtsEngine(),
                     ledger=[].append, session_id="reachy", vad=vad,
                     onset=speech_onset.OnsetWriter(
                         str(tmp_path / "speech-onset.json")))

    async def drive():
        #: The robot's own reply and an empty room, a frame at a time.
        for i in range(0, len(ROOM), 1024):
            await s.on_binary(ROOM[i:i + 1024])
        before = s._second_pass_audio.seconds
        #: And now he speaks: the VAD opens on this frame.
        vad.emit("speech_start")
        await s.on_binary(UTTERANCE[:1024])
        for i in range(1024, len(UTTERANCE), 1024):
            await s.on_binary(UTTERANCE[i:i + 1024])
        return before

    before = _asyncio.run(drive())
    assert before == pytest.approx(MAX_BUFFER_S, abs=0.1), (
        "the pre-onset buffer is the gap, which is the defect being fixed")
    after = s._second_pass_audio.seconds
    #: Two seconds of him plus the pre-roll and the frame the VAD opened on,
    #: not sixty-two seconds of the room.
    assert after < 3.0, after
    assert s._second_pass_audio.lead_s > 55.0


def test_the_row_carries_the_clip_and_its_dropped_head():
    """The two keys are declared, written, and present-and-None with the
    flag off, which is `MARKS_MIC`'s rule and the row's standing contract."""
    from brain.gateway_voice.marks import build_turn_marks_row
    from brain.row_keys import (
        MARKS_SECOND_PASS_CLIP_S,
        MARKS_SECOND_PASS_LEAD_S,
        TURN_MARKS_WRITES,
    )

    assert MARKS_SECOND_PASS_CLIP_S in TURN_MARKS_WRITES
    assert MARKS_SECOND_PASS_LEAD_S in TURN_MARKS_WRITES

    row = build_turn_marks_row(
        {"speech_end": 10.0, "final": 10.5},
        session_id="reachy", socket_id="s1", run_id="r1",
        now_monotonic=100.0, now_wall=1_700_000_000.0)
    assert row[MARKS_SECOND_PASS_CLIP_S] is None
    assert row[MARKS_SECOND_PASS_LEAD_S] is None

    row = build_turn_marks_row(
        {"speech_end": 10.0, "final": 10.5},
        session_id="reachy", socket_id="s1", run_id="r1",
        now_monotonic=100.0, now_wall=1_700_000_000.0,
        stt_source={MARKS_SECOND_PASS_CLIP_S: 2.5,
                    MARKS_SECOND_PASS_LEAD_S: 41.2})
    assert row[MARKS_SECOND_PASS_CLIP_S] == 2.5
    assert row[MARKS_SECOND_PASS_LEAD_S] == 41.2


def test_the_session_puts_the_clip_and_the_head_on_the_block():
    """Through `_maybe_second_pass`, and READ BEFORE THE TAKE: a read after
    it would publish the next clip's zeros under this turn's timestamp,
    which is `_take_stt_source`'s own fault one method above.
    """
    from brain.gateway_voice import second_pass as sp
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.session import VoiceSession
    from brain.row_keys import (
        MARKS_SECOND_PASS_CLIP_S,
        MARKS_SECOND_PASS_LEAD_S,
    )

    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1"})
    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                     stt_engine=None, tts_engine=None, ledger=[].append)
    for i in range(0, len(ROOM), 1024):
        s._second_pass_audio.add(ROOM[i:i + 1024])
    s._second_pass_audio.mark_onset()
    s._second_pass_audio.add(UTTERANCE)

    sent = {}

    async def fake_transcribe(pcm, text, **kw):
        sent["bytes"] = len(pcm)
        return sp.SecondPassResult(SOURCE_SECOND_PASS, BETTER, 236.0,
                                   len(text), len(BETTER), True,
                                   model=kw["model"])

    real = sp.transcribe
    sp.transcribe = fake_transcribe
    try:
        asyncio.run(s._maybe_second_pass(STREAM))
    finally:
        sp.transcribe = real

    block = s._stt_source
    #: BRIEF 746 (1): the pre-roll is 1.0 s (it was 0.5: 2.5 and 59.5 here).
    assert block[MARKS_SECOND_PASS_CLIP_S] == pytest.approx(
        2.0 + sp.ONSET_PRE_ROLL_S, abs=0.01)
    assert block[MARKS_SECOND_PASS_LEAD_S] == pytest.approx(
        60.0 - sp.ONSET_PRE_ROLL_S, abs=0.05)
    #: The row's clip length is the clip that was SENT, not a derivation.
    assert sent["bytes"] == int(block[MARKS_SECOND_PASS_CLIP_S] * 2 * SAMPLE_RATE)
