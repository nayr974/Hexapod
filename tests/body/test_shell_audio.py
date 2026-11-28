"""The ears and the voice: task 39 Part D, and the three failures named first.

HOW THIS FILE IS ORGANISED

  Part D.8 wrote down the three likeliest first-window failures IN ADVANCE.
  Sections A, B and C below are those three, in order, and each one carries
  its SEEN-TO-FAIL twin: the deployed app's shape, written out here as a few
  lines, driven through the same input, and asserted to produce the wrong
  answer. That is the point -- a check that has never failed is a check
  nobody has read (CLAUDE.md), and in all three of these cases the wrong
  answer is a healthy-looking system, so "it passed" would prove nothing.

  Sections D onwards are the rest of Part D: the mute, the send seam, the
  tracked threads, the sfx banks, the dispositions, the abort vocabulary, the
  playback cadence, the speaker buffer and the direction of arrival.

WHAT CANNOT BE TESTED HERE, AND IS RECORDED RATHER THAN FAKED

  gx10-1 has no sound card, no `sounddevice`, no `reachy_mini` and no
  ReSpeaker, and this session opened no audio device anywhere. So
  `PortAudioBackend`, `load_sounddevice`, `motion/sdk.build_doa`'s device half
  and `_set_realtime_priority`'s success path are exercised by nothing -- they
  are marked untested in their own docstrings and listed in the results. What
  IS tested is every line above them, through the same seam the robot will
  use, which is the shape `docs/rules/body-audio.md` section 18 asks for:
  "Every gate, disposition and pure function is tested. Every device call ...
  has zero coverage -- by construction ... The new app's tests should keep
  this shape for the rules and add a device-shaped pre-flight for the
  plumbing."
"""

from __future__ import annotations

import array as array_module
import ast
import datetime as _dt
import json
import logging
import sys
import threading
import time
from pathlib import Path

import pytest
from body.shell import audio as audiomod
from body.shell import sfx as sfxmod
from websockets.sync import server as websockets_server

from body import frames

AUDIO_SOURCE = Path(audiomod.__file__).read_text()

#: Contract invariant 14's shape. Only `frames.apply` reads it here, and only
#: because a `volume` frame carries one; nothing below asserts on its value.
TS_FOR_VOLUME = "2026-09-15T12:00:00.000Z"


# ===========================================================================
# Harness
# ===========================================================================


class FakeClock:
    """A monotonic clock a test advances by hand.

    `iso_at` is `shell/clock.py:Clock.iso_at`'s seam, kept here so the underrun
    line can be asserted with a real stamp on it: the real one derives the wall
    time from the monotonic instant it is handed, and returns **None** when the
    Pi's clock is not synced, which is a case the line has to survive.
    `synced=False` is how a test asks for that case.
    """

    def __init__(self, start: float = 1000.0, *, synced: bool = True) -> None:
        self.t = start
        self.synced = synced

    def mono(self) -> float:
        return self.t

    def uptime_s(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt

    def iso_at(self, mono_s: float) -> str | None:
        if not self.synced:
            return None
        # A fixed, arbitrary epoch so the STAMP is deterministic and the
        # monotonic instant is still what it is derived from.
        return frames.iso_ms(
            _dt.datetime(2026, 9, 24, 0, 0, 0, tzinfo=_dt.UTC)
            + _dt.timedelta(seconds=mono_s - 1000.0)
        )


class FakeSocket:
    """A `wsclient.WebSocket` stand-in that records what was sent."""

    def __init__(self) -> None:
        self.binary: list[bytes] = []
        self.text: list[dict] = []
        self.closed = False

    def send_bytes(self, data: bytes) -> None:
        if self.closed:
            raise OSError("closed")
        self.binary.append(data)

    def send_text(self, data: str) -> None:
        if self.closed:
            raise OSError("closed")
        self.text.append(json.loads(data))

    def close(self, code: int = 1000) -> None:
        self.closed = True

    @property
    def bytes_sent(self) -> int:
        return sum(len(b) for b in self.binary)


class FakeBackend(audiomod.Backend):
    """A sound card that does exactly what a test tells it to.

    It is the same seam `PortAudioBackend` sits behind, so everything above
    the device is driven by the real code path.
    """

    def __init__(self, *, latency_s: float | None = None) -> None:
        self.on_input = None
        self.on_output = None
        self.started = False
        self.stopped = False
        self._time = 0.0
        self._latency = latency_s

    def start(self, *, on_input, on_output) -> None:
        self.on_input, self.on_output = on_input, on_output
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def output_time(self) -> float | None:
        return self._time

    def output_latency_s(self) -> float | None:
        return self._latency

    def detail(self) -> dict:
        return {"fake": True}

    # -- what a test drives -------------------------------------------------

    def capture(self, block: bytes) -> None:
        self.on_input(block)

    def play(self, frames_n: int, dac_time: float | None = None) -> bytes:
        return self.on_output(frames_n, dac_time)


def silence(samples: int) -> bytes:
    return b"\x00\x00" * samples


def make_service(**kwargs):
    """An `AudioService` over a fake backend and a fake socket, not started.

    Deliberately NOT started: `start()` spawns threads, and a test that wants
    determinism drives the callbacks itself. The tests that do want the
    threads start them explicitly.
    """
    clock = kwargs.pop("clock", None) or FakeClock()
    state = kwargs.pop("state", None) or frames.BodyState()
    sent: list[dict] = []
    backend = kwargs.pop("backend", None) or FakeBackend()

    def send_frame(frame: dict) -> bool:
        sent.append(frame)
        return True

    service = audiomod.AudioService(
        audiomod.AudioConfig(voice_url="ws://127.0.0.1:1/v1/realtime", **kwargs),
        clock,
        state,
        send_frame=send_frame,
        backend_factory=lambda: backend,
        connect=lambda *a, **k: (_ for _ in ()).throw(OSError("no gateway in a test")),
    )
    service.sent = sent
    service.backend_fake = backend
    service.clock_fake = clock
    return service


def attach_output(service) -> None:
    """Put the fake backend's callbacks in place without starting threads.

    `make_service` deliberately does not `start()` -- that spawns threads and a
    test that wants determinism drives the callbacks itself -- but a test of the
    OUTPUT callback has to go through the real seam to be testing anything, so
    this is `PortAudioBackend.start`'s two assignments and nothing else.
    """
    service.backend = service.backend_fake
    service.backend_fake.start(
        on_input=service._on_capture, on_output=service._on_playback_need
    )


def attach_socket(service, sock: FakeSocket) -> None:
    """Put a live fake socket under the voice link, without a network."""
    service.voice._ws = sock
    service.voice.connected = True


def feed_pcm(service, payload: bytes) -> None:
    """One PCM message through the READER and then the WRITER, synchronously.

    body 0.8.4 (task 83) put a queue between the two: `_on_pcm` runs on the
    one thread that reads the voice socket and hands off without ever
    touching the speaker, and `_pcm_writer_loop` does the blocking write. A
    test that wants determinism drives both itself -- `make_service`
    deliberately starts no threads -- and it drives them through the SAME
    `_pump_pcm_handoff` the thread runs, never a second path, because a drain
    that only tests take is a drain the robot never exercises.
    """
    service._on_pcm(payload)
    while service._handoff:
        service._pump_pcm_handoff()


# ===========================================================================
# A. The `error` frame on ONE duplex socket -- brief D.8a
# ===========================================================================

#: Voice protocol v1 section 5.8 is the whole vocabulary, and 10.4 says so
#: outright: "No new error code: the four of section 5.8 are still the whole
#: list." One row per code, plus the two shapes that are not a code at all.
ERROR_TABLE = [
    # code, drops the session, known
    ("engine_unavailable", True, True),
    ("stream_begin_failed", True, True),
    ("tts_unavailable", False, True),
    ("tts_backend", False, True),
    ("something_new_in_2027", False, False),
    ("", False, False),
]


@pytest.mark.parametrize("code,drops,known", ERROR_TABLE)
def test_an_error_is_discriminated_on_its_own_code(code, drops, known) -> None:
    """A TEST PER CODE, which is what the brief asks for.

    The deployed app reads no `code` field at all: the severity is decided by
    which socket the frame arrived on (`cortex_client.py:268-272` vs
    `:571-573`), and Part D.2 deletes that distinction by collapsing the two
    sockets into one.
    """
    decision = audiomod.classify_error({"type": "error", "error": code})
    assert decision.code == code
    assert decision.drop_session is drops
    assert decision.known is known
    # Every error ends the speech run. That half is the same for all six:
    # whatever went wrong, this reply is not going to finish well.
    assert decision.end_speech is True


def _deployed_style_severity(frame: dict, *, arrived_on_stt: bool) -> bool:
    """The deployed discrimination, written out: which SOCKET, not which code.

    `cortex_client.py:268-272` (STT): log, push a `RuntimeError`, `return` --
    which via the reader's `finally` posts `_CLOSED` and triggers a full
    reconnect. `:571-573` (TTS): log and `break`, ending that run only. The
    frame is not consulted.
    """
    return arrived_on_stt


def test_the_deployed_discrimination_is_seen_to_fail_on_one_socket() -> None:
    """SEEN TO FAIL. This is the whole of D.8a in four lines.

    On ONE duplex socket every frame arrives on the STT socket, because there
    is only one socket. So the deployed rule says every error is fatal -- and
    a `tts_backend` (the TTS engine returning a non-200 mid-reply, voice
    protocol 5.8) would tear down the STT session, renumber the diarizer under
    a fresh `speaker_epoch`, and leave the robot deaf while the log says it
    reconnected.
    """
    tts_error = {"type": "error", "error": "tts_backend", "status": 503}
    # The deployed rule, on one socket: fatal.
    assert _deployed_style_severity(tts_error, arrived_on_stt=True) is True
    # The shell's rule, on the same frame: not fatal.
    assert audiomod.classify_error(tts_error).drop_session is False


def test_the_wire_spells_it_error_not_code() -> None:
    """SEEN TO FAIL, in the shape task 34 already paid for once.

    The gateway sends `{"type":"error","error":"tts_unavailable", ...}` --
    `error`, not `code` (voice protocol 5.8). A classifier that read only
    `code` would find nothing, call every real frame unknown, and be a reader
    with no writer: task 34's `pcm_sec` against `pcm_seconds`, in the one
    place where the cost is the robot's hearing. So the check below is run
    against a reader that only knows `code`, and it must not find it.
    """
    frame = {"type": "error", "error": "engine_unavailable"}
    assert frame.get("code") is None  # the seen-to-fail half
    assert audiomod.classify_error(frame).known is True
    assert audiomod.classify_error(frame).drop_session is True
    # And the other spelling still works, so a gateway that changes its mind
    # is not a silent regression.
    assert audiomod.classify_error({"type": "error", "code": "tts_backend"}).known


def test_a_tts_error_ends_the_reply_and_keeps_the_session() -> None:
    service = make_service()
    sock = FakeSocket()
    attach_socket(service, sock)
    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": 24000})
    service._on_text(json.dumps({"type": "error", "error": "tts_backend"}).encode())

    assert service.voice.stats.errors_dropped_session == 0
    assert sock.closed is False
    assert service._current_run().cancelled is True
    assert service.voice.stats.errors_by_code == {"tts_backend": 1}


def test_an_stt_error_drops_the_session() -> None:
    service = make_service()
    sock = FakeSocket()
    attach_socket(service, sock)
    service._on_text(
        json.dumps({"type": "error", "error": "engine_unavailable"}).encode()
    )
    assert service.voice.stats.errors_dropped_session == 1
    assert sock.closed is True


# ===========================================================================
# B. The reconnect storm, on the CLOSE path -- brief D.8b
# ===========================================================================


class AcceptThenClose:
    """A gateway that completes the handshake and then closes. A REAL server.

    This is `engine_unavailable`/close-4502's shape and it is precisely the
    input the deployed backoff does not cover: `start()` SUCCEEDS, so the
    `try` branch is taken and the reconnect returns with no delay
    (`audio_subprocess.py:4464-4468`). Results 34 D measured 47 reopens 64 ms
    apart over 2.944 s against the gateway and had to put the damper THERE
    because the body had none.

    A fake `connect` cannot stand in for this: the whole fault is that the
    accept succeeds, so the test has to have something that really accepts.
    """

    def __init__(self) -> None:
        self.accepts = 0
        self._lock = threading.Lock()
        self.server = websockets_server.serve(self._handler, "127.0.0.1", 0)
        self.port = self.server.socket.getsockname()[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def _handler(self, ws) -> None:
        with self._lock:
            self.accepts += 1
        ws.close(4502)

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/v1/realtime"

    def close(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)


def test_an_accept_then_close_gateway_cannot_produce_a_64ms_storm() -> None:
    """The brief's requirement, against the input it names.

    Four properties, and the first is the one results 34 D measured:

      * no delay below `BACKOFF_MIN_S` is reachable from this loop at all;
      * an accept-then-close is a REFUSAL (`frames.is_refusal`: a close inside
        `AUTH_FAIL_WINDOW_S` of the handshake), so the backoff does not reset;
      * so the delays double to the cap instead of holding at the floor;
      * and the gateway sees a handful of accepts in the time it saw 47.
    """
    gateway = AcceptThenClose()
    delays: list[float] = []
    clock = FakeClock()

    def sleep(seconds: float) -> None:
        delays.append(seconds)
        clock.advance(seconds)
        if len(delays) >= 6:
            link.stop()

    link = audiomod.VoiceLink(
        gateway.url,
        "token-not-logged",
        clock=clock,
        on_text=lambda payload: None,
        on_pcm=lambda payload: None,
        sleep=sleep,
    )
    try:
        link.run()
    finally:
        gateway.close()

    assert delays, "the loop must sleep between sessions, not only on a raise"
    assert min(delays) >= frames.BACKOFF_MIN_S
    assert delays[:5] == [0.25, 0.5, 1.0, 2.0, 4.0]
    assert link.stats.refusals == len(delays)
    assert gateway.accepts <= len(delays) + 1
    # 64 ms is the number results 34 D measured. It is not in the sequence and
    # cannot be: the floor is 250 ms and this input never resets it.
    assert all(delay > 0.064 for delay in delays)


def _deployed_style_reconnect(connect, url, *, attempts: int) -> list[float]:
    """The deployed reconnect, written out. The delay is inside `except`.

        while not stop:
            try:
                await self._scribe.start()
                return            # <-- this branch, and no delay on it
            except Exception:
                ...
                wait 2 s

    `audio_subprocess.py:4446-4475`, whose comment claims "Backoff: 2 s
    between attempts, capped indefinitely so a sustained outage doesn't
    restart-storm" (`:4455-4456`).
    """
    slept: list[float] = []
    for _ in range(attempts):
        try:
            sock = connect()
        except Exception:  # noqa: BLE001
            slept.append(2.0)
            continue
        # The accept SUCCEEDED, so this is the `return` branch. The session
        # then dies on the close and the consumer loop comes straight back.
        try:
            sock.close()
        except Exception:  # noqa: BLE001
            pass
    return slept


def test_the_deployed_backoff_is_seen_to_fail_on_this_input() -> None:
    """SEEN TO FAIL. Lifting the old function does NOT satisfy the brief.

    The same accept-then-close server, through the deployed shape: every
    attempt takes the success branch, so the list of delays is EMPTY and the
    loop reconnects at the speed of a LAN handshake. That is the 64 ms storm,
    and it is why the brief says the backoff belongs on the close and not on
    the connect failure.
    """
    from body.shell import wsclient

    gateway = AcceptThenClose()
    try:
        slept = _deployed_style_reconnect(
            lambda: wsclient.connect(gateway.url, timeout=5.0), gateway.url, attempts=5
        )
    finally:
        gateway.close()
    assert slept == [], "the deployed backoff does not cover the close path"


def test_a_long_healthy_session_resets_the_backoff() -> None:
    """The other half of `is_refusal`, so the fix is not just a slow body.

    A session that outlived `AUTH_FAIL_WINDOW_S` is not a refusal, so the next
    delay is the floor rather than the previous double. A mid-conversation
    blip costs 250 ms; an accept-then-close costs five seconds. One predicate
    tells them apart, and it is contract 2.4's, already in this package.
    """
    assert frames.is_refusal(None, 0.1) is True
    assert frames.is_refusal(None, frames.AUTH_FAIL_WINDOW_S + 0.1) is False
    assert frames.is_refusal(frames.UNAUTHORIZED_CLOSE_CODE, 3600.0) is True
    assert frames.next_backoff_s(None) == frames.BACKOFF_MIN_S
    assert frames.next_backoff_s(4.0, refused=True) == frames.BACKOFF_MAX_S


# ===========================================================================
# C. The playback position is a DEVICE position -- brief D.8c
# ===========================================================================

#: `patch_asoundrc.py:54-55`: the playback dmix slave is `period_size 1024` /
#: `buffer_size 4096`, which at 16 kHz is 64 ms / 256 ms. 19.7 records that
#: whether the patch is still applied on the robot was not verified from this
#: box; the number is used here as the modelled depth because it is the one
#: the tree documents, and the test's conclusion does not depend on its exact
#: value -- only on it being much larger than 50 ms.
DMIX_BUFFER_S = 0.256


def _play_through(position, buffer_, backend, *, blocks: int, blocksize: int, rate: int):
    """Drive `blocks` output callbacks with DAC times a `DMIX_BUFFER_S` ahead.

    That is what `outputBufferDacTime` means: the time the FIRST SAMPLE of
    this buffer will reach the output. A block handed to the device now is
    heard a buffer-depth later.
    """
    for _ in range(blocks):
        first = buffer_.samples_out
        dac = backend._time + DMIX_BUFFER_S
        position.note_block(dac, first, blocksize)
        buffer_.pull(blocksize)
        backend._time += blocksize / rate


def test_the_device_position_lags_the_push_by_the_hardware_depth() -> None:
    rate = 16000
    blocksize = 512
    buffer_ = audiomod.SpeakerBuffer(rate, prefill_ms=0.0, blocksize=blocksize)
    position = audiomod.DevicePosition(rate)
    backend = FakeBackend()
    buffer_.write(silence(rate * 2))  # two seconds of audio to play

    _play_through(position, buffer_, backend, blocks=30, blocksize=blocksize, rate=rate)

    handed = buffer_.samples_out
    played = position.played_samples(
        backend._time,
        handed_to_device=handed,
        latency_s=None,
        buffered_samples=buffer_.buffered_samples,
    )
    assert position.source == "device"
    lag = handed - played
    expected = DMIX_BUFFER_S * rate
    assert abs(lag - expected) < blocksize, (
        f"the device position must trail what was handed to the device by the "
        f"hardware depth: lag {lag} samples, expected about {expected}"
    )


def test_the_app_buffer_model_is_seen_to_over_claim_by_a_quarter_second() -> None:
    """SEEN TO FAIL. The deployed position, on the same run.

    `played = max(0, pushed_samples - speaker.buffered_samples)`
    (`audio_subprocess.py:688-699`) counts a sample as played the moment the
    callback copies it out of the deque -- while it is still in PortAudio's
    ring and the dmix buffer. The app's own estimate of the gap,
    `_SPEAKER_PIPELINE_LATENCY_S = 0.050`, is applied to a different consumer
    entirely and is about five times too small either way.

    Every symptom of this is a JUDGEMENT error, not a failure: nothing logs
    and nothing counts, so the only way it is ever seen is a test that
    computes both numbers over one run and subtracts them.
    """
    rate = 16000
    blocksize = 512
    buffer_ = audiomod.SpeakerBuffer(rate, prefill_ms=0.0, blocksize=blocksize)
    position = audiomod.DevicePosition(rate)
    backend = FakeBackend()
    buffer_.write(silence(rate * 2))
    _play_through(position, buffer_, backend, blocks=30, blocksize=blocksize, rate=rate)

    device_played = position.played_samples(
        backend._time,
        handed_to_device=buffer_.samples_out,
        latency_s=None,
        buffered_samples=buffer_.buffered_samples,
    )
    # The deployed model, in one line, over the same state.
    app_buffer_played = buffer_.samples_written - buffer_.buffered_samples

    over_claim_s = (app_buffer_played - device_played) / rate
    assert over_claim_s == pytest.approx(DMIX_BUFFER_S, abs=blocksize / rate)
    # And the app's own estimate of that gap, for the size of the error.
    assert over_claim_s > 5 * 0.050


def test_the_position_source_starts_unread_and_not_buffer() -> None:
    """Found by the production pre-flight, not by a test (2026-09-15 05:48Z).

    A freshly built service published `position_source: buffer` on `/status`,
    because that was the field's initial value. `buffer` is the ALARMING value
    -- it means the body is reporting the deployed app's app-buffer depth,
    which runs ~256 ms ahead of the sound, and the surface tells a window not
    to tune a gate against it. A field whose default is its own alarm is a
    field nobody can read.
    """
    assert audiomod.DevicePosition(16000).source == "unread"
    service = make_service()
    assert service.snapshot()["position_source"] == "unread"


def test_an_unprobed_array_says_so_rather_than_saying_nothing() -> None:
    """The pre-flight's other find. `present: false` with `absent_reason:
    null` cannot tell "there is no array" from "nobody looked", and Part D.7
    asks for exactly that distinction."""
    service = make_service()
    assert service.doa is None
    assert service.doa_absent_reason
    assert "not been probed" in service.doa_absent_reason


def test_the_position_says_which_source_it_used() -> None:
    """Three sources, in order, and `/status` publishes the one in force.

    A window that reads `buffer` there is reading the deployed app's number
    and must not tune a gate threshold against it.
    """
    position = audiomod.DevicePosition(16000)
    # No DAC time has ever arrived; the stream reports a latency.
    played = position.played_samples(
        1.0, handed_to_device=16000, latency_s=0.256, buffered_samples=0
    )
    assert position.source == "latency"
    assert played == 16000 - int(0.256 * 16000)
    # Neither: the deployed estimate, named as such.
    played = position.played_samples(
        None, handed_to_device=16000, latency_s=None, buffered_samples=4096
    )
    assert position.source == "buffer"
    assert played == 16000 - 4096
    assert position.fallbacks == 2


def test_samples_played_is_reported_in_the_streams_own_rate() -> None:
    """Contract 3.8: "samples of THIS stream ... at `sample_rate`".

    The gateway synthesises at 24 kHz and says so on `audio.start`; the
    speaker runs at 16 kHz. A body that reported device samples would tell the
    gateway the reply is two thirds of the way through when it is not.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": 24000})
    run = service._current_run()
    run.written_samples = 16000          # one second at the speaker's rate
    run.origin_sample = 0
    service.speaker.samples_out = 16000
    service.position.source = "buffer"
    service.backend = service.backend_fake
    service.backend_fake._latency = 0.0
    assert service.played_stream_samples(run) == 24000


# ===========================================================================
# D. The mute -- Part D.5, and section 20.1's live fault
# ===========================================================================


def test_with_mute_set_no_audio_at_all_leaves_the_body() -> None:
    """The brief's test, against exactly the deployed case.

    Measured on the deployed app from the gateway side on 2026-09-15 04:08Z:
    28.3 kB/s sustained with nobody speaking, because the live send path
    checks neither the mute flag nor the send gate
    (`audio_subprocess.py:3490-3504`).

    WHAT THIS PROVES AND WHAT IT DOES NOT, stated here because the results
    repeat it: the assertion is at THIS BODY'S OWN SEND SEAM -- the one call
    site of `send_bytes` in the module. It proves the body does not call send.
    It does not prove nothing arrives at the gateway, because the gateway's
    per-session microphone-ingest counter is Part E's and does not exist yet
    (`Session.on_binary` counts nothing today, which is why the only ingest
    measurement available for Part A was the kernel's socket counters). The
    number that closes that gap is one counter in Part E's window.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    sock = FakeSocket()
    attach_socket(service, sock)

    state.muted = True
    for _ in range(50):
        service.gate.send(silence(512))

    assert sock.binary == []
    assert sock.bytes_sent == 0
    assert service.gate.stats.bytes_sent == 0
    assert service.gate.stats.sent == 0
    assert service.gate.stats.dropped_muted == 50

    # And the two things a person in the room can see agree with the wire,
    # because they are downstream of it: with nothing sent, no `partial` can
    # come back, so the listening cue is never raised.
    assert service._listening is False

    state.muted = False
    for _ in range(3):
        service.gate.send(silence(512))
    assert sock.bytes_sent == 3 * 1024
    assert service.gate.stats.sent == 3


def test_the_body_holds_no_mute_opinion_of_its_own() -> None:
    """RYAN'S DECISION, 2026-09-15, in his words: "I would like the robot's
    'double tap' action to persist, but the mute action can trigger the
    console's mute it does not need a separate mute mechanism."

    One mute, and the brain owns it. The body reports raw `touch` EDGES
    (contract 3.6) and judges nothing; the brain recognises the gesture and
    toggles the same state the console's button sets; the body honours the
    `mute` frame. The two paths never meet on this side.

    Checked structurally rather than asserted in prose, because the failure
    mode is someone adding a local toggle back as a "fix": `state.muted` has
    exactly ONE writer in the whole package and it is `frames.apply`'s `mute`
    branch, and the gesture's own thresholds (0.15-1.4 s apart, 2.0 s
    cooldown, the 10 s startup warmup that exists because motor enable and the
    neutral goto read as touch -- `docs/rules/body-motion.md` section 15) do
    not appear anywhere in this package at all.

    What it buys: "the console says muted and the robot thinks otherwise"
    cannot happen on the body's side. It is not a bug that is fixed; it is a
    bug with nowhere to live.
    """
    package = Path(audiomod.__file__).parent.parent
    writers = []
    for path in package.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Assign, ast.AugAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Attribute) and target.attr == "muted":
                    writers.append(f"{path.name}:{node.lineno}")
    assert len(writers) == 1, f"one writer of `muted`, and it is the frame: {writers}"
    assert writers[0].startswith("frames.py")

    source = "\n".join(p.read_text() for p in package.rglob("*.py"))
    for absent in ("DoubleBump", "double_tap", "toggle_mute", "set_mic_muted"):
        assert absent not in source, f"{absent} is the brain's now, not the body's"

    # And the audio module only ever READS it.
    service = make_service()
    assert service._is_muted() is False
    service.state.muted = True          # as `frames.apply` would, from a frame
    assert service._is_muted() is True


def test_the_deployed_send_path_is_seen_to_stream_while_muted() -> None:
    """SEEN TO FAIL, and this is the one with a human cost.

    The deployed live branch, in the shape `audio_subprocess.py:3490-3504`
    has it: send, then an unconditional `continue` that makes the checked
    path below it unreachable. The comment above it says "stream every
    non-muted chunk"; three docstrings say audio is dropped before it leaves
    the device. None of them consults the flag.
    """
    sock = FakeSocket()
    muted = True

    def deployed_send_loop(blocks):
        for block in blocks:
            sock.send_bytes(block)   # the live cortex branch
            continue                 # `:3504`, unconditional
            if muted:  # `:3505-3515`, after an unconditional continue
                continue

    deployed_send_loop([silence(512) for _ in range(50)])
    assert sock.bytes_sent == 50 * 1024, "the deployed path streams while muted"
    assert muted is True


def test_the_beep_and_the_listening_cue_agree_with_the_wire() -> None:
    """Part D.5: "the beep and the pose agree with the wire".

    In the deployed app the mute DOES reach the speech-onset emit (`:3399`)
    and the transcript door (`:3606-3613`), so the beep and the pose stop --
    which is precisely why a muted robot looks muted from the room while it
    streams. Here the three cannot disagree, because there is one flag and the
    other two are downstream of the first.
    """
    state = frames.BodyState()
    heard: list[bool] = []
    service = make_service(state=state)
    service._on_listening = heard.append
    sock = FakeSocket()
    attach_socket(service, sock)

    state.muted = True
    service.gate.send(silence(512))
    # Nothing was sent, so the gateway has nothing to answer with. Prove the
    # chain rather than asserting each link: no bytes, therefore no partial,
    # therefore no cue.
    assert sock.bytes_sent == 0
    assert heard == []

    # Unmuted: the bytes go, a partial comes back, the cue is raised once.
    state.muted = False
    service.gate.send(silence(512))
    service._on_text(json.dumps({"type": "partial", "text": "hello"}).encode())
    service._on_text(json.dumps({"type": "partial", "text": "hello there"}).encode())
    assert sock.bytes_sent == 1024
    assert heard == [True]  # once per turn, not once per partial
    service._on_text(json.dumps({"type": "turn_end"}).encode())
    assert heard == [True, False]


def test_a_muted_body_sends_no_keepalive_audio_either() -> None:
    """The keepalive is carried as a WATCH, not as a behaviour.

    The deployed client sends 20 ms of int16 zeros when the socket has been
    idle 10 s (`cortex_client.py:173-204`). Its stated trigger is "The robot
    streams NO mic audio up while it's speaking (the TTS-mute window)" --
    which is section 6's dead window, so on a continuously streaming mic it
    can never fire. The one time it WOULD fire on this body is while muted,
    and then it would be audio leaving a muted robot.

    So there is no keepalive here at all, and the check is a grep: the module
    must not contain a silence-sending path. Liveness rests on the gateway's
    own WebSocket ping, which `wsclient.recv_message` answers, and on
    `audio_detail.idle_s`, which is what says whether that is holding.
    """
    assert "KEEPALIVE" not in AUDIO_SOURCE
    tree = ast.parse(AUDIO_SOURCE)
    senders = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "send_bytes"
    ]
    assert len(senders) == 1, "one binary send path, and it is the mute gate's"


# ===========================================================================
# E. The two structural rules, checked by AST rather than asserted in prose
# ===========================================================================


def _enclosing_functions(tree, predicate) -> list[str]:
    """Names of the functions containing every node matching `predicate`."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for inner in ast.walk(node):
            if inner is node:
                continue
            if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if predicate(inner):
                found.append(node.name)
                break
    return found


def _is_binary_send(node) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "send_bytes"
    )


def _is_thread_construction(node) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "Thread"
    )


def test_there_is_exactly_one_binary_send_call_site_and_it_is_the_gate() -> None:
    """A trap made impossible, not named.

    The deployed fault is not that someone forgot a check; it is that there
    were TWO send paths and only one of them had it. So the property under
    test is not "the send path checks the mute" -- it is "there is one send
    path". A second one anywhere in this module is a failing test.
    """
    tree = ast.parse(AUDIO_SOURCE)
    sites = [node for node in ast.walk(tree) if _is_binary_send(node)]
    assert len(sites) == 1
    assert _enclosing_functions(tree, _is_binary_send) == ["send"]


def test_the_one_send_call_site_check_is_seen_to_fail() -> None:
    """SEEN TO FAIL, on the deployed shape: two paths, one of them unchecked."""
    two_paths = ast.parse(
        "class Mic:\n"
        "    def gated(self, pcm):\n"
        "        if self.muted: return\n"
        "        self.ws.send_bytes(pcm)\n"
        "    def live(self, pcm):\n"
        "        self.ws.send_bytes(pcm)\n"
    )
    sites = [node for node in ast.walk(two_paths) if _is_binary_send(node)]
    assert len(sites) == 2
    assert sorted(_enclosing_functions(two_paths, _is_binary_send)) == ["gated", "live"]


def test_every_thread_this_module_starts_goes_through_spawn() -> None:
    """Section 20.2's idiom, in the shape this shell has.

    The old app has eight fire-and-forget `create_task` calls that keep no
    reference, three of which fail silently and totally -- the microphone
    never starting while "ready" is logged; a session never leaving SPEAKING;
    no `tts_cancel` on an abort. There is no event loop here, so the
    language-level hazard does not apply; the equivalent is an untracked
    thread, and the answer is the same one
    `audio_coordinator._spawn_action_task` gives: keep it in a set, discard it
    on completion, and have exactly one place that does so.
    """
    tree = ast.parse(AUDIO_SOURCE)
    assert _enclosing_functions(tree, _is_thread_construction) == ["_spawn"]


def test_the_spawn_check_is_seen_to_fail() -> None:
    """SEEN TO FAIL: a bare thread started somewhere else in the file."""
    loose = ast.parse(
        "import threading\n"
        "class S:\n"
        "    def _spawn(self, fn):\n"
        "        threading.Thread(target=fn).start()\n"
        "    def start(self):\n"
        "        threading.Thread(target=self._run).start()\n"
    )
    assert sorted(_enclosing_functions(loose, _is_thread_construction)) == [
        "_spawn",
        "start",
    ]


def test_the_tracked_threads_are_joined_by_stop() -> None:
    service = make_service()
    service.start()
    assert service.started is True
    assert service.backend_fake.started is True
    # THE PRODUCTION ENTRY POINT, RUN ONCE AGAINST ITS OWN SHAPE (CLAUDE.md):
    # `body-pcm-writer` is body 0.8.4's new thread and nothing but `start()`
    # creates it, so a shell whose `start()` forgot it would hand off every
    # PCM chunk of every reply into a queue nobody drained -- a robot that
    # receives audio, reports a healthy link and says nothing, with the whole
    # of this file's other tests green because they pump the handoff by hand.
    assert "body-pcm-writer" in {t.name for t in service._threads}, (
        "start() did not spawn the thread that writes speech to the speaker"
    )
    service.stop()
    assert service.backend_fake.stopped is True
    # Every thread it started is either finished or was named in the warning.
    for _ in range(50):
        if not [t for t in service._threads if t.is_alive()]:
            break
        time.sleep(0.02)
    assert [t.name for t in service._threads if t.is_alive()] == []


# ===========================================================================
# F. The sfx banks: synthesised, no asset, gated on `beeps`
# ===========================================================================


def test_the_package_ships_no_audio_asset() -> None:
    """Part D.1: "the shell synthesises or embeds them the same way and
    declares no asset". This is the check that it declares none AND has none.

    The deployed app's stated reason for embedding its tool chirp as base64 --
    "this wheel build declares no package_data ... verified:
    prompts/default.txt is absent from the deployed wheel" -- is false
    (`robot/pyproject.toml:120` declares it and the file IS in wheels 0.2.565
    and 0.2.566). So the choice here is made on its own reasons, and the one
    that decides it is that `body` has no numpy to synthesise WITH: every clip
    is `math`, `array` and `random`, as int16 bytes.
    """
    package = Path(audiomod.__file__).parent.parent
    assets = [
        p
        for p in package.rglob("*")
        if p.suffix.lower() in (".wav", ".raw", ".pcm", ".mp3", ".ogg", ".flac")
    ]
    assert assets == []
    pyproject = (package.parent.parent / "pyproject.toml").read_text()
    assert "package-data" not in pyproject
    assert "force-include" not in pyproject


def test_the_banks_are_synthesised_at_construction_and_are_reproducible() -> None:
    first = sfxmod.SfxBanks()
    second = sfxmod.SfxBanks()
    assert first.names() == second.names()
    for name in first.names():
        assert first.banks[name] == second.banks[name], name
    assert first.total_bytes() > 0
    assert len(first.banks["thinking"]) == sfxmod.N_THINKING
    assert len(first.banks["thinking_intro"]) == sfxmod.N_THINKING_INTRO
    assert len(first.banks["ambient"]) == sfxmod.N_AMBIENT


def test_pick_wraps_and_never_raises() -> None:
    """19.5, carried: "an `sfx` frame naming a variant out of range must wrap,
    not raise", and an absent bank returns zero bytes -- because every caller
    checks for an empty clip and a raise would take down three synchronous
    play sites that have no handler."""
    banks = sfxmod.SfxBanks()
    assert banks.pick("ack", 0) == banks.pick("ack", len(banks.banks["ack"]))
    assert banks.pick("no-such-bank") == b""
    assert banks.pick("no-such-bank", 3) == b""
    assert banks.pick("ack", -1) == banks.pick("ack", len(banks.banks["ack"]) - 1)


def test_the_ack_chirp_is_short_enough_never_to_overlap_a_reply() -> None:
    """Rules section 13's design constraint, as an assertion rather than a
    comment: "Total duration <250 ms so it never overlaps with the actual TTS
    reply" (`filler_sounds.py:10-20`)."""
    banks = sfxmod.SfxBanks()
    for clip in banks.banks["ack"]:
        seconds = len(clip) / 2 / sfxmod.DEFAULT_RATE
        assert seconds <= sfxmod.ACK_MAX_S


def test_the_ack_length_check_is_seen_to_fail() -> None:
    """SEEN TO FAIL: a clip built past the bound is caught by the same line."""
    long_clip = b"\x00\x00" * int(sfxmod.DEFAULT_RATE * 0.4)
    seconds = len(long_clip) / 2 / sfxmod.DEFAULT_RATE
    assert seconds > sfxmod.ACK_MAX_S


def _measure_clip(pcm: bytes, rate: int = sfxmod.DEFAULT_RATE) -> tuple[float, float]:
    """`(seconds, peak as a fraction of full scale)` off the rendered bytes."""
    got = array_module.array("h")
    got.frombytes(pcm)
    peak = max((abs(v) for v in got), default=0) / sfxmod.FULL_SCALE
    return len(got) / rate, peak


def test_the_tool_cues_durations_and_peak_are_the_old_apps_five_seeks() -> None:
    """RYAN, 2026-09-23: "the tool call worked, but did not play the sound".

    Written for 0.8.1 as an ENVELOPE -- anything between `TOOL_MIN_S` and
    `TOOL_MAX_S`, peak at least the ack's -- because what it replaced was a
    bank of 0.030 s clips at 0.0995 full scale, 12-21x shorter and ~8 dB
    quieter than the five floppy-drive seeks it stood in for, which through
    the body's 0.75 output gain is about -22 dBFS for thirty milliseconds:
    a sound that plays, is counted, and is not heard.

    TIGHTENED BY TASK 77, because the cue is now the recording and not
    something inside its envelope: the durations are the five seeks' OWN --
    0.380, 0.640, 0.380, 0.360 and 0.360 s, in that order -- and the peak is
    `TOOL_PEAK` itself, within the one int16 step the scaling rounds by.
    `TOOL_PEAK` stays Ryan's knob: change it and this test follows it, which
    is the point of re-deriving the bound from the constant.

    SEEN TO FAIL against 0.8.1's synthesised bank, on the first duration:
    "tool variant 0 runs 0.392s; seek 0 of the recording is 0.380s".
    """
    from body.shell import sfx_tool_pcm

    banks = sfxmod.SfxBanks()
    clips = banks.banks["tool"]
    assert len(clips) == 5, "the old app's five variants, and the random pick"
    want = [n / sfx_tool_pcm.SOURCE_RATE for n in sfx_tool_pcm.CLIP_LENGTHS]
    assert min(want) >= sfxmod.TOOL_MIN_S and max(want) <= sfxmod.TOOL_MAX_S
    step = 1.0 / sfxmod.FULL_SCALE
    for index, clip in enumerate(clips):
        seconds, peak = _measure_clip(clip)
        assert abs(seconds - want[index]) < 1e-9, (
            f"tool variant {index} runs {seconds:.3f}s; seek {index} of the "
            f"recording is {want[index]:.3f}s"
        )
        assert abs(peak - sfxmod.TOOL_PEAK) <= step, (
            f"tool variant {index} peaks at {peak:.4f} full scale, not "
            f"`TOOL_PEAK` {sfxmod.TOOL_PEAK}; the recording's own 0.2510 is "
            "normalised to the knob so the knob still means what it says"
        )
        assert peak >= sfxmod.ACK_PEAK, (
            f"tool variant {index} peaks at {peak:.4f} full scale, under the "
            f"ack's {sfxmod.ACK_PEAK}; the tool cue is the one sound that "
            "interrupts a thinking loop and it cannot be the quietest"
        )


def test_the_tool_bank_is_the_old_apps_recording_sample_for_sample() -> None:
    """RYAN, 2026-09-23: "the tool sound worked, but it's not the 'disk drive
    sound' that should have been ported from the old app."

    0.8.1 matched the ENVELOPE of the old app's cue with a synthesised tick
    burst -- right length, right level, wrong sound. This asserts the thing
    he actually asked for: that the clips in the bank ARE the five
    floppy-drive seeks, not something shaped like them. Two halves, and a
    synthesis fails both:

      * the embedded payload decodes to exactly the source's samples --
        five clips of (6080, 10240, 6080, 5760, 5760) at a peak of 8224,
        and a sha256 over the concatenated int16 that no other audio has;
      * every byte the bank hands the speaker is that recording multiplied
        by one number, `TOOL_PEAK / SOURCE_PEAK`, re-derived here from the
        decode rather than read off the bank.

    SEEN TO FAIL against 0.8.1's `_tool_bank`, on the second half's first
    line: "tool variant 0 is 6274 samples, the recording is 6080" -- the
    synthesis drew its own lengths from a seeded `Random` inside the
    envelope, so it could not be the recording even by accident.
    """
    import hashlib

    from body.shell import sfx_tool_pcm

    clips = sfx_tool_pcm.decode_tool_pcm()
    assert tuple(len(c) for c in clips) == sfx_tool_pcm.CLIP_LENGTHS
    assert [max(max(c), -min(c)) for c in clips] == [
        sfx_tool_pcm.SOURCE_PEAK_INT16
    ] * 5, "the recording's own level, identical in all five seeks"
    digest = hashlib.sha256(b"".join(c.tobytes() for c in clips)).hexdigest()
    assert digest == sfx_tool_pcm.PCM_SHA256, (
        f"the embedded PCM hashes to {digest}, not the old app's "
        f"{sfx_tool_pcm.PCM_SHA256}; this is no longer that recording"
    )

    gain = sfxmod.TOOL_PEAK / sfx_tool_pcm.SOURCE_PEAK
    banks = sfxmod.SfxBanks()
    rendered = banks.banks["tool"]
    assert len(rendered) == len(clips)
    for index, (pcm, source) in enumerate(zip(rendered, clips, strict=True)):
        got = array_module.array("h")
        got.frombytes(pcm)
        assert len(got) == len(source), (
            f"tool variant {index} is {len(got)} samples, the recording is "
            f"{len(source)}"
        )
        for position, (value, sample) in enumerate(
            zip(got, source, strict=True)
        ):
            want = int(round(sample * gain))
            assert value == want, (
                f"tool variant {index} sample {position} is {value}, the "
                f"recording scaled is {want}; the bank is not the port"
            )


def test_the_tool_cue_is_a_recording_and_an_oscillator_cannot_fake_it()\
        -> None:
    """The property that separates a seek from a synthesis, off the BYTES.

    This is the check that would have caught 0.8.1 without anyone hearing
    it, and it does not depend on the digest above -- a re-level, a resample
    or a re-trim of the same recording still passes it, a tone generator
    still fails it. A 3.5-inch head stepping is broadband and aperiodic; an
    oscillator bank is neither:

      * PEAK AUTOCORRELATION over lags 3-400, on the mean-removed clip. A
        sine burst correlates with itself at its own period. Measured: the
        recording 0.459-0.549, 0.8.1's tick bursts 0.838-0.908, a pure tone
        0.995.
      * SPECTRAL FLATNESS, the geometric over the arithmetic mean of the
        power spectrum. Measured: the recording 0.019-0.038, 0.8.1's bursts
        0.000069-0.000191 -- two orders of magnitude, so the bound is not a
        near thing.

    REPLACES `test_the_tool_cue_is_a_burst_of_ticks_and_not_one_tone`, whose
    premise task 77 overturned: it counted runs of EXACT ZERO between ticks
    and required four of them per clip, which is a property only a
    synthesiser has. The recording has no digital silence in it at all (6 to
    18 zero samples in a clip, no run near 10 ms), so that test now fails on
    the ported sound, and the thing it was defending -- "the cue is a burst,
    not a single tone" -- is what the two bounds below say properly.

    SEEN TO FAIL against 0.8.1's `_tool_bank`: "tool variant 0 peaks at 0.906
    autocorrelation ... that is an oscillator, not a drive seeking".
    """
    numpy = pytest.importorskip("numpy")

    banks = sfxmod.SfxBanks()
    for index, clip in enumerate(banks.banks["tool"]):
        got = array_module.array("h")
        got.frombytes(clip)
        samples = numpy.asarray(got, dtype=numpy.float64)
        samples = samples - samples.mean()
        correlation = numpy.correlate(samples, samples, mode="full")[
            len(samples) - 1:
        ]
        correlation = correlation / correlation[0]
        peak = float(numpy.max(numpy.abs(correlation[3:400])))
        assert peak < 0.70, (
            f"tool variant {index} peaks at {peak:.3f} autocorrelation over "
            "lags 3-400; that is an oscillator, not a drive seeking (the "
            "recording measures 0.46-0.55, a synthesised tick burst 0.84+)"
        )
        spectrum = (
            numpy.abs(numpy.fft.rfft(samples * numpy.hanning(len(samples))))
            ** 2
        ) + 1e-20
        flatness = float(
            numpy.exp(numpy.mean(numpy.log(spectrum))) / numpy.mean(spectrum)
        )
        assert flatness > 0.005, (
            f"tool variant {index} has spectral flatness {flatness:.6f}; the "
            "recording measures 0.019-0.038 and a tone bank 0.0002, so this "
            "is a synthesis wearing the right envelope"
        )


def test_the_tool_bank_keeps_five_variants_and_the_random_pick() -> None:
    """The old app's `build_tool_chirp_bank` + `pick`, both halves carried.

    Five clips because the recording holds five distinct seeks, and the pick
    is UNSEEDED so repeated tool calls vary -- "a random variant per call so
    repeated tool calls vary" (`filler_sounds.py:152`). A named variant still
    wraps with `%` rather than raising (19.5).

    SEEN TO FAIL with the bank truncated to its first clip: "the five seeks
    of the recording, and 1 of them is not five".
    """
    banks = sfxmod.SfxBanks()
    clips = banks.banks["tool"]
    assert len(clips) == 5, (
        f"the five seeks of the recording, and {len(clips)} of them is not "
        "five"
    )
    assert len(set(clips)) == 5, "five DISTINCT seeks, not one repeated"

    seen = {banks.pick("tool") for _ in range(400)}
    assert len(seen) == 5, (
        f"400 unseeded picks landed on {len(seen)} of 5 clips; the pick is "
        "random per call, not fixed at render"
    )
    for variant in range(12):
        assert banks.pick("tool", variant) is clips[variant % 5]


def test_sfx_is_gated_on_beeps_at_the_play_site() -> None:
    """Contract 4.7: `beeps` is "the gate on `sfx`", and putting it on the
    BODY means "a body that reconnected to a brain that forgot still cannot
    make a noise it was told not to"."""
    state = frames.BodyState()
    service = make_service(state=state)
    state.beeps_enabled = False
    service.handle({"type": "sfx", "bank": "ack", "cue": None})
    assert service.sfx_played == 0
    assert service.sfx_dropped_beeps == 1

    state.beeps_enabled = True
    service.handle({"type": "sfx", "bank": "ack", "cue": 0})
    for _ in range(50):
        if service.sfx_played:
            break
        time.sleep(0.02)
    assert service.sfx_played == 1
    assert service.speaker.samples_written > 0


def test_an_unknown_bank_is_dropped_and_counted() -> None:
    """Contract 4.12: `bank` is an open set and "a body drops a bank it does
    not have". Counted, so the gateway's asset assumptions are visible."""
    service = make_service()
    service.handle({"type": "sfx", "bank": "harpsichord"})
    assert service.sfx_dropped_unknown == 1
    assert service.sfx_played == 0


def test_the_thinking_loop_is_paced_by_the_speaker_not_by_a_timer() -> None:
    """Part D.5: "the thinking sound from `sfx` only, never from the body's
    own timer".

    Rules section 14 records that the deployed loop is already this shape --
    `while not stop: pick a clip; await speaker.write(clip)`, where `write`
    blocks above the 3 s high-water and returns as the device drains. The
    change is only that the DECISION to start comes from `sfx`. The proof
    here is that the loop stops advancing when the device stops consuming: no
    `sleep` in the loop, and no timer anywhere near it.
    """
    service = make_service()
    service.handle({"type": "sfx", "bank": "thinking"})
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if service.speaker.buffered_samples >= service.speaker.high_water_samples:
            break
        time.sleep(0.01)
    # The loop has filled the buffer to the high-water mark and is now parked
    # in `write` -- which is the device's pacing, because only `pull` releases
    # it. Nothing here is a clock.
    assert service.speaker.buffered_samples >= service.speaker.high_water_samples
    before = service.speaker.samples_written
    time.sleep(0.15)
    assert service.speaker.samples_written == before, "a timer would have advanced it"
    service.handle({"type": "sfx", "bank": "thinking", "stop": True})
    service._stopping.set()
    service.speaker.close()


# ===========================================================================
# G. Dispositions and `chat.abort` -- Part D.4, contract 3.2
# ===========================================================================


def test_the_body_submits_every_final_and_judges_nothing() -> None:
    """Part D.4, in two counters that must be equal.

    The deployed app decides three things at this point -- `_final_disposition`
    (emit / clobber / drop), `_overhear_disposition`, and the
    no-alphanumeric drop at `audio_subprocess.py:3652-3658`. All three are
    judgements on text and all three move to the gateway. So the disposition
    report "in v2 is simple: the body submits every final and judges nothing",
    and a window that finds these two counters unequal has found a judgement
    that crept back in.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    finals = [
        {"type": "final", "text": "Turn the lights off.", "speaker": "speaker_1",
         "speaker_epoch": "3fa9c01e"},
        {"type": "final", "text": ""},                 # the old app dropped this
        {"type": "final", "text": "..."},              # and this
        {"type": "final", "text": "yes"},              # and this, during a reply
    ]
    for final in finals:
        service._on_text(json.dumps(final).encode())

    assert service.voice.stats.finals == 4
    assert service.voice.stats.finals_submitted == 4
    sends = [f for f in service.sent if f["type"] == "chat.send"]
    assert len(sends) == 4
    assert sends[0]["speaker"] == "speaker_1"
    assert sends[0]["speaker_epoch"] == "3fa9c01e"


def test_the_disposition_check_is_seen_to_fail_on_a_judging_body() -> None:
    """SEEN TO FAIL: a body that drops empty finals has unequal counters."""
    received, submitted = 0, 0
    for text in ("hello", "", "..."):
        received += 1
        if text.strip() and any(ch.isalnum() for ch in text):  # the deployed rule
            submitted += 1
    assert received == 3
    assert submitted == 1
    assert received != submitted


def test_the_abort_vocabulary_is_closed_and_the_body_uses_two_of_it() -> None:
    """Contract 3.2. `frames.chat_abort` raises outside the set -- "the
    producer test is the last place a wrong one can be caught cheaply"."""
    with pytest.raises(ValueError):
        frames.chat_abort("r1", "superseded-merge")  # the v1 wire spelling
    with pytest.raises(ValueError):
        frames.chat_abort("r1", "")
    assert set(frames.ABORT_REASONS) == {
        "barge_in",
        "superseded",
        "superseded_merge",
        "stale_ack",
        "shutdown",
    }


def test_a_barge_in_cancels_the_run_clears_the_queue_and_aborts_with_a_reason() -> None:
    """Rules section 9, carried: a barge clears the queue (results 30 Part C).

    The gateway decides now (Part E); the body obeys `{barge_in}`, which the
    deployed client silently drops on the STT socket
    (`cortex_client.py:265-267`).
    """
    service = make_service()
    sock = FakeSocket()
    attach_socket(service, sock)
    service.begin_speech("r7")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4800))
    assert service.speaker.buffered_samples > 0

    service._on_text(json.dumps({"type": "barge_in"}).encode())

    assert service.speaker.buffered_samples == 0
    assert service.speaker.clears == 1
    assert {"type": "tts_cancel"} in sock.text
    aborts = [f for f in service.sent if f["type"] == "chat.abort"]
    assert [a["reason"] for a in aborts] == ["barge_in"]
    assert aborts[0]["run_id"] == "r7"
    cancels = [f for f in service.sent if f.get("state") == "cancelled"]
    assert cancels and cancels[0]["type"] == "playback"


def test_a_stop_with_a_reply_audible_aborts_with_shutdown() -> None:
    """Contract 3.2's one member with no call site in the deployed app.

    It is also why `audio` is the FIRST teardown step: the frame needs a brain
    link that is still up, and `link` is step three.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r9")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(2400))
    service.stop()
    aborts = [f for f in service.sent if f["type"] == "chat.abort"]
    assert [a["reason"] for a in aborts] == ["shutdown"]


def test_a_stop_with_nothing_audible_sends_no_abort() -> None:
    service = make_service()
    attach_socket(service, FakeSocket())
    service.stop()
    assert [f for f in service.sent if f["type"] == "chat.abort"] == []


# ===========================================================================
# H. The `playback` frame -- Part D.3, contract 3.8
# ===========================================================================


def test_played_clause_prefix_never_claims_half_a_clause_or_half_a_word() -> None:
    """Carried verbatim from `audio_subprocess.py:152-175`, with its own
    tests' shape: pure, deterministic, conservative by construction."""
    text = "Hi there. Good to see you, really. How are you?"
    assert audiomod.played_clause_prefix(text, 0.0) == ""
    assert audiomod.played_clause_prefix(text, 1.0) == text
    assert audiomod.played_clause_prefix(text, 0.3) == "Hi there."
    # Inside the first word: nothing, never a fragment.
    assert audiomod.played_clause_prefix("Extraordinary", 0.4) == ""
    # Past a clause mark but mid-word after it: back to the mark.
    assert audiomod.played_clause_prefix(text, 0.6) == "Hi there. Good to see you,"
    # Never a partial word when there is no mark at all.
    assert audiomod.played_clause_prefix("one two three four", 0.6) == "one two"


def test_count_clauses_counts_what_the_prefix_ends_on() -> None:
    assert audiomod.count_clauses("") == 0
    assert audiomod.count_clauses("Hi there.") == 1
    assert audiomod.count_clauses("Hi there. Good, yes.") == 3


def test_one_playback_frame_per_clause_boundary_and_a_floor_under_it() -> None:
    """Contract 3.8's cadence, re-derived into the two rules the module states.

    The deployed cadence is a 4 Hz poll with a change-guard that happens to
    land on clause boundaries because of the trim (`_TTS_PROGRESS_INTERVAL_S`
    0.25, `:938-954`), which is a different rule wearing the same clothes.
    Here the clause boundary IS the rule, and the floor exists because Part
    E's echo check and barge-in gate read the position, not the text.
    """
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(clock=clock, state=state)
    attach_socket(service, FakeSocket())
    state.run_text["r1"] = "Hi there. Good to see you. How have you been?"
    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": 24000})
    run = service._current_run()
    run.received_samples = 24000
    run.written_samples = 16000
    service.speaker.samples_out = 0
    service.backend = service.backend_fake
    service.backend_fake._latency = 0.0

    def played(samples_16k: int) -> None:
        service.speaker.samples_out = samples_16k
        service.position.source = "buffer"

    starts = [f for f in service.sent if f.get("state") == "start"]
    assert len(starts) == 1
    assert starts[0]["samples_played"] == 0
    assert starts[0]["sample_rate"] == 24000

    # Inside the floor and inside the first clause: no frame.
    played(1000)
    clock.advance(0.05)
    service._tick_playback()
    assert len([f for f in service.sent if f.get("state") == "position"]) == 0

    # Past the first clause boundary: a frame, whatever the floor says.
    played(9000)
    clock.advance(0.05)
    service._tick_playback()
    positions = [f for f in service.sent if f.get("state") == "position"]
    assert len(positions) == 1
    assert positions[0]["text_played"] == "Hi there."
    assert positions[0]["clauses_played"] == 1

    # No clause change and inside the floor: still one.
    played(9100)
    clock.advance(0.05)
    service._tick_playback()
    assert len([f for f in service.sent if f.get("state") == "position"]) == 1

    # No clause change but past the floor: the floor fires, because Part E
    # reads the POSITION and a one-clause reply would otherwise be silent.
    clock.advance(audiomod.POSITION_FLOOR_S + 0.01)
    service._tick_playback()
    assert len([f for f in service.sent if f.get("state") == "position"]) == 2


def test_the_playback_state_vocabulary_is_closed() -> None:
    """`frames.playback` raises outside contract 3.8's four states."""
    with pytest.raises(ValueError):
        frames.playback("playing", run_id="r1", samples_played=0, sample_rate=24000)
    assert set(frames.PLAYBACK_STATES) == {"start", "position", "end", "cancelled"}


def test_the_end_frame_waits_for_the_device_not_for_the_gateway() -> None:
    """`audio.end` says the gateway finished SENDING. The listener has not
    finished HEARING, and the two are up to three seconds apart -- the
    speaker's high-water mark.

    Rules section 9's shape, carried: "Wait for speaker buffer to drain
    near-empty so audio plays out before we emit Finished". Its port note asks
    for the 5 s deadline to be re-derived against the teardown budget; here it
    never touches it, because the drain is WATCHED by the position loop and
    `stop()` waits for nothing.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r2")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4800))          # 3200 samples at the speaker's rate
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    assert service._current_run().ended is True
    assert [f for f in service.sent if f.get("state") == "end"] == []

    clock.advance(0.5)
    service._tick_playback()
    assert [f for f in service.sent if f.get("state") == "end"] == []

    # The device plays it out; now the `end` frame goes, once.
    service.speaker.pull(4096)
    assert service.speaker.buffered_samples == 0
    clock.advance(0.5)
    service._tick_playback()
    service._tick_playback()
    ends = [f for f in service.sent if f.get("state") == "end"]
    assert len(ends) == 1
    assert ends[0]["run_id"] == "r2"


def test_the_end_frame_is_not_held_for_ever_by_a_stalled_device() -> None:
    """The other side of the same rule: a device that stops consuming must not
    leave a reply "ended but never heard" on the gateway's books. 5.0 s is the
    outer bound and nothing blocks on it."""
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r5")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(48000))
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(audiomod.DRAIN_DEADLINE_S - 0.1)
    service._tick_playback()
    assert [f for f in service.sent if f.get("state") == "end"] == []
    clock.advance(0.2)
    service._tick_playback()
    assert len([f for f in service.sent if f.get("state") == "end"]) == 1


def test_a_stalled_reply_ends_on_the_driven_backstop() -> None:
    """Rules section 8, driven-mode value: "the backstop has to outlast a gap
    in RECEPTION (a TTS-engine stall mid-reply), not just a dropped end
    frame. 3 s is the v1 per-clause figure and is too tight"."""
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r3")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(2400))
    clock.advance(audiomod.END_IDLE_GRACE_S - 1.0)
    service._tick_playback()
    assert service._current_run().ended is False
    clock.advance(2.0)
    service._tick_playback()
    assert service._current_run().ended is True


# ===========================================================================
# I. The speaker buffer
# ===========================================================================


def test_pull_always_returns_exactly_what_the_callback_asked_for() -> None:
    """A short return from an output callback is a click, or worse, an
    exception on PortAudio's own thread."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    assert len(buffer_.pull(512)) == 1024
    buffer_.write(silence(100))
    assert len(buffer_.pull(512)) == 1024
    buffer_.write(silence(2000))
    assert len(buffer_.pull(512)) == 1024


def test_an_underrun_is_only_a_partial_fill() -> None:
    """Carried WITH ITS DEFINITION (`io.py:412-418`): "A fully-empty buffer
    (`written == 0`) is silence-by-design ... The previous count was
    misleading -- most of it was just TTFB-delay silence". A counter whose
    definition was wrong once travels with its definition."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    buffer_.pull(512)
    assert buffer_.underruns == 0          # empty is not an underrun
    buffer_.write(silence(100))
    buffer_.pull(512)
    # BRIEF 591: a partial fill is HELD until audio follows it -- with
    # nothing after it, it is the utterance's last block, not a dry speaker.
    assert buffer_.underruns == 0
    buffer_.write(silence(2000))
    buffer_.pull(512)
    assert buffer_.underruns == 1          # partial, then more: it ran dry
    buffer_.pull(512)
    assert buffer_.underruns == 1          # full is not


def test_the_prefill_cushion_holds_silence_and_is_not_an_underrun() -> None:
    """Rules section 4, carried: "holds silent until this many ms are buffered
    before draining, so the buffer floats with a lead instead of riding the
    floor"; and "Holding silence here is by-design (building the lead), NOT an
    underrun -- so it isn't counted"."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=80.0)
    assert buffer_.prefill_samples == 1280
    buffer_.write(silence(200))            # below the cushion
    assert buffer_.pull(512) == b"\x00" * 1024
    assert buffer_.underruns == 0
    assert buffer_.buffered_samples == 200  # nothing was drained
    buffer_.write(silence(2000))
    buffer_.pull(512)
    assert buffer_.buffered_samples < 2200


def test_a_clear_releases_a_blocked_write_without_enqueueing_it() -> None:
    """19.2's race, made impossible rather than re-checked.

    "A barge-in interrupt can fire while `write()` is blocked on backpressure:
    `_run_interrupt` calls `speaker.clear()` which empties the buffer AND
    signals the drain event, which wakes the blocked write -- which then
    quietly enqueues the chunk anyway because the buffer now has room. Without
    this second check, that one chunk (~450 ms of audio) plays after the
    interrupt, producing the 'audio cuts, tiny gap, fragment plays, cuts
    again' symptom" (`audio_subprocess.py:890-901`).
    """
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    buffer_.write(silence(buffer_.high_water_samples + 10))
    result: list[bool] = []

    def writer() -> None:
        result.append(buffer_.write(silence(7200)))

    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    time.sleep(0.05)
    assert result == [], "the write must be blocked above the high-water mark"
    buffer_.clear()
    thread.join(timeout=2.0)
    assert result == [False], "the woken write must NOT enqueue into the cleared buffer"
    assert buffer_.buffered_samples == 0


def test_a_clear_re_arms_the_cushion() -> None:
    """`io.py:374-386`: "Re-cushion the next utterance after a barge-in"."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=80.0)
    buffer_.write(silence(4000))
    buffer_.pull(512)
    assert buffer_._priming is False
    buffer_.clear()
    assert buffer_._priming is True



# ===========================================================================
# I.1 The underrun line and the per-reply speaker record -- body 0.8.3
# ===========================================================================


def _underrun_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if r.name == "body.audio" and "speaker underrun" in r.getMessage()]


def test_the_underrun_line_fires_on_a_partial_fill_and_on_neither_other_fill(caplog) -> None:
    """THE SEQUENCE, not three predicates.

    A test per branch cannot see a fault in their composition (CLAUDE.md, the
    periodic-warm mutants of 2026-09-19), and here the composition is the whole
    claim: the three fills happen to ONE buffer in one order, and the line has
    to appear at exactly one of them. The zero fill is the one that matters --
    `io.py:412-418`, carried at `pull`'s own comment: "A fully-empty buffer
    (`written == 0`) is silence-by-design (pre-first-write, post-interrupt, or
    end-of-utterance tail)". A line there would make every reply's tail, every
    barge and every pre-first-chunk gap read as a fault in the journal.
    """
    clock = FakeClock()
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0, clock=clock)
    with caplog.at_level(logging.WARNING, logger="body.audio"):
        # 1. ZERO fill: nothing queued at all. A silent callback, not an underrun.
        assert buffer_.pull(512) == b"\x00" * 1024
        assert buffer_.underruns == 0
        assert _underrun_lines(caplog) == [], "a silent callback is not an underrun"

        # 2. FULL fill: the device got everything it asked for.
        buffer_.write(silence(4000))
        for _ in range(6):
            buffer_.pull(512)
        assert buffer_.underruns == 0
        assert _underrun_lines(caplog) == [], "a full fill is not an underrun"

        # 3. PARTIAL fill: 4000 - 6*512 = 928 left, so 512 asked and 512 given,
        #    then 416 asked for 512 -- the one fill that is an underrun, once
        #    (brief 591) audio follows it; until then it may be the last block.
        buffer_.pull(512)
        assert buffer_.buffered_samples == 416
        clock.advance(audiomod.UNDERRUN_LOG_PERIOD_S + 1.0)
        buffer_.pull(512)
        assert buffer_.underruns == 0
        assert _underrun_lines(caplog) == [], "a last block is not an underrun"
        buffer_.write(silence(512))
        buffer_.pull(512)
        assert buffer_.underruns == 1
        lines = _underrun_lines(caplog)
        assert len(lines) == 1, lines

        # 4. and the zero fill that FOLLOWS an underrun is still not one.
        clock.advance(audiomod.UNDERRUN_LOG_PERIOD_S + 1.0)
        buffer_.pull(512)
        assert buffer_.underruns == 1
        assert len(_underrun_lines(caplog)) == 1


def test_the_underrun_line_carries_a_stamp_the_brains_ledger_can_be_joined_on(caplog) -> None:
    """Every field the line exists for, and the ISO stamp DERIVED FROM THE
    MONOTONIC CLOCK (`shell/clock.py:Clock.iso_at`) rather than spelled a
    second way. Before this line the only speaker evidence was
    `SpeakerBuffer.detail()`'s cumulative counters, which carry no time and no
    run, so no past underrun could be placed against a reply at all."""
    clock = FakeClock()
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0, clock=clock)
    with caplog.at_level(logging.WARNING, logger="body.audio"):
        buffer_.write(silence(100))
        buffer_.pull(512)
        # BRIEF 591: a partial fill counts once audio FOLLOWS it.
        buffer_.write(silence(512))
        buffer_.pull(512)
    line = _underrun_lines(caplog)[0]
    assert "wall=2026-09-24T00:00:00.000Z" in line, line
    assert "mono_s=1000.000000" in line
    assert "n=1" in line                     # the ordinal, after the increment
    assert "since_last=0" in line
    assert "need=512" in line and "wrote=100" in line
    assert "buffered=0" in line


def test_an_unsynced_pi_clock_says_so_rather_than_printing_a_plausible_lie(caplog) -> None:
    """`shell/clock.py`: the Pi has no RTC and for the first minutes of every
    boot its wall clock is hours in the past WITHOUT LOOKING WRONG (a +5 h 21 m
    step was measured). `Clock.iso_at` returns None there, and the line prints
    `unsynced` and keeps `mono_s`, which is true whatever the wall clock says.
    """
    clock = FakeClock(synced=False)
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0, clock=clock)
    with caplog.at_level(logging.WARNING, logger="body.audio"):
        buffer_.write(silence(100))
        buffer_.pull(512)
        # BRIEF 591: a partial fill counts once audio FOLLOWS it.
        buffer_.write(silence(512))
        buffer_.pull(512)
    line = _underrun_lines(caplog)[0]
    assert "wall=unsynced" in line, line
    assert "mono_s=1000.000000" in line


def test_the_rate_limit_actually_limits_and_the_storms_size_survives_it(caplog) -> None:
    """Driven with a storm and the lines are COUNTED.

    200 partial fills inside one period is ~6.4 s of real underrunning at the
    512-sample block. Unlimited that is 200 journal lines; the cap makes it
    one, and `since_last` on the next line is what stops the cap losing the
    storm. The budget is on `UNDERRUN_LOG_PERIOD_S` and the disk it protects
    is the robot's ~56 %-full SD card.
    """
    clock = FakeClock()
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0, clock=clock)
    with caplog.at_level(logging.WARNING, logger="body.audio"):
        for _ in range(200):
            buffer_.write(silence(10))
            buffer_.pull(512)
            clock.advance(0.032)          # one block at 16 kHz: 6.4 s in all
        # BRIEF 591: each partial is counted by the next write's audio; the
        # 200th by this one.
        buffer_.write(silence(10))
        buffer_.pull(512)
        assert buffer_.underruns == 200
        lines = _underrun_lines(caplog)
        assert len(lines) == 2, (
            "6.4 s of storm at a 5.0 s period is the first line plus one more, "
            f"not {len(lines)}"
        )
        assert "n=1" in lines[0] and "since_last=0" in lines[0]
        # 5.0 s / 0.032 s = 156.25, so the first pull at or past the period is
        # the 158th underrun, and it carries the 156 the cap suppressed.
        assert "n=158" in lines[1] and "since_last=156" in lines[1], lines[1]


def _speaker_records(service) -> list[dict]:
    return [f for f in service.sent if f.get("type") == "speaker_report"]


def _play_out(service, blocks: int = 64, blocksize: int = 512) -> None:
    """Drain the speaker the way the device does, a block at a time."""
    for _ in range(blocks):
        if service.speaker.buffered_samples <= 0:
            break
        service.speaker.pull(blocksize)


def test_two_replies_in_a_row_and_the_second_record_carries_none_of_the_first() -> None:
    """THE SEQUENCE THIS FRAME EXISTS FOR, and the one thing that can silently
    break it.

    Every counter on `SpeakerBuffer` is a LIFETIME counter -- `/status` read
    `underruns: 24` on the live robot on 2026-09-24 -- and a per-reply row
    built from one would say "this reply underran 24 times" to every future
    reader of the table. So this drives TWO replies through the real service:
    the first underruns and has filler flushed out from under it, the second
    does neither, and the second record must read zero on both. Two tests, one
    per reply, could not see a delta that was never taken.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())

    # --- reply 1: queued behind thinking filler, and it underruns -----------
    service.begin_speech("r1")
    service.speaker.write(silence(2000))            # the thinking loop's blips
    service._on_audio_start({"sample_rate": 24000})
    assert service.speaker.detail()["filler_dropped_samples"] == 2000
    feed_pcm(service, silence(4800))                  # 3200 samples at 16 kHz
    _play_out(service)                              # runs dry on a partial
    feed_pcm(service, silence(480))                 # BRIEF 591: and more follows
    _play_out(service)
    assert service.speaker.underruns == 1
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.4)
    service._tick_playback()

    first = _speaker_records(service)
    assert len(first) == 1, "one record per reply, at the end of its audio"
    assert first[0]["run_id"] == "r1"
    assert first[0]["underruns"] == 1
    assert first[0]["filler_dropped_samples"] == 2000
    assert first[0]["buffered_max"] == 3200, (
        "the peak is reset AFTER the flush, so it is this reply's own backlog "
        "and not the 2000 samples of filler it was queued behind"
    )
    assert first[0]["buffered_end"] == 0
    assert first[0]["behind_ms"] == 400.0
    assert first[0]["end_reason"] == "drained"
    assert first[0]["device_rate"] == 16000

    # --- reply 2: no filler, no underrun ------------------------------------
    service.begin_speech("r2")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4800))
    for _ in range(6):                              # 6 * 512 = 3072 of 3200
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()

    records = _speaker_records(service)
    assert len(records) == 2
    second = records[1]
    assert second["run_id"] == "r2"
    assert second["underruns"] == 0, (
        "the lifetime counter is 1 here; a record carrying it would attribute "
        "reply 1's underrun to reply 2"
    )
    assert second["filler_dropped_samples"] == 0
    assert second["cleared_samples"] == 0
    assert second["buffered_max"] == 3200
    assert second["buffered_end"] == 128       # 3200 - 3072, under the floor
    assert second["behind_ms"] == 100.0
    # and the lifetime counters themselves were never reset by any of it
    assert service.speaker.underruns == 1


def test_the_record_reports_the_speech_a_barge_took_and_says_it_was_speech() -> None:
    """The drop counter choice, asserted rather than only argued.

    `filler_dropped_samples` can never be speech -- `drop_filler` walks the
    deque and keeps every speech chunk. `clear()` is the one that CAN, and it
    is what a barge-in runs. A record that carried only the filler number
    would report the one kind of drop the listener was always going to miss
    and stay silent about the kind they were not.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r9")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(48000))              # 32000 samples of speech
    service.speaker.pull(512)
    service.speaker.clear()                      # the barge
    assert service.speaker.detail()["cleared_samples"] == 32000 - 512
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.2)
    service._tick_playback()

    record = _speaker_records(service)[0]
    assert record["clears"] == 1
    assert record["cleared_samples"] == 32000 - 512
    assert record["filler_dropped_samples"] == 0, (
        "none of that was filler, and the filler counter must not absorb it"
    )


def test_a_device_that_stops_consuming_is_a_bound_and_the_record_says_so() -> None:
    """`end_reason` is on the frame because `behind_ms` means two different
    things. On the deadline branch the speaker never emptied, so the number is
    a lower bound; a row that did not carry which branch it came from would be
    read as a measurement."""
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r4")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(48000))
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(audiomod.DRAIN_DEADLINE_S + 0.1)
    service._tick_playback()

    record = _speaker_records(service)[0]
    assert record["end_reason"] == "deadline"
    assert record["buffered_end"] == 32000, "nothing was ever played out"
    assert record["behind_ms"] == pytest.approx(5100.0)


def test_a_run_that_never_started_sends_no_record_rather_than_a_lifetime_total() -> None:
    """A run with no `audio.start` has no reading to difference against. The
    honest answer is no row; the tempting one is the process's lifetime
    totals under this reply's `run_id`, which is the exact fault the lifetime
    counters already have."""
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    # A lifetime underrun exists before this run: 1400 samples clears the
    # service's 80 ms prefill cushion, then the third block runs it short.
    service.speaker.write(silence(1400))
    for _ in range(3):
        service.speaker.pull(512)
    service.speaker.write(silence(600))             # BRIEF 591: audio follows
    service.speaker.pull(512)
    assert service.speaker.underruns == 1
    service.begin_speech("r7")
    run = service._current_run()
    assert run.start_mark is None
    run.started, run.ended, run.ended_at = True, True, clock.mono()
    clock.advance(1.0)
    service._tick_playback()
    assert [f for f in service.sent if f.get("state") == "end"], "the end frame still goes"
    assert _speaker_records(service) == []

# ===========================================================================
# I.2 TASK 83, body 0.8.4: the socket reader must never park, and the cancel
#     that is ordered behind the PCM on the same socket
# ===========================================================================
#
# WHAT THESE ARE ABOUT, in one paragraph, because every test below is one
# reading of it. The brain sends audio and control frames on ONE FIFO
# websocket, so a `barge_in` text frame is strictly behind every PCM byte
# already handed to `send`. The Pi reads that socket on ONE thread with no
# queue (`VoiceLink._session`: `recv_message()` dispatching `_on_text` or
# `_on_pcm` INLINE). And until body 0.8.4 `_on_pcm` called
# `SpeakerBuffer.write` with no `timeout`, so above the 3.0 s high-water mark
# it waited WITHOUT BOUND. The reader therefore could not read its own cancel:
# it was released only as the device drained, read the next PCM -- still ahead
# of the cancel -- played it, and repeated at exactly 1x playback until the
# queued audio ran out. `bench/83/gx10-1/in-flight.md` (commit 20a23d79)
# establishes it: the live voice socket reads `rwnd_limited:90816ms (85.8%)`,
# and both barges on the live body cleared 48,071 samples against a 48,000
# sample cap -- the signature of a writer that had just been parked.
#
# AND WHY THEY ARE SEQUENCE TESTS AND NOT PREDICATE TESTS. The two epoch
# guards in `_on_pcm` (at entry and after the write) are each individually
# CORRECT, and a test per guard passes on both of them, which is exactly how
# this survived: a frame ahead of the cancel in the stream is not "after" it,
# so neither guard can fire early and no mutant of either is caught by the
# fault. The fault lives in the composition -- reader, queue, speaker, and the
# order the socket delivers them in -- so the driven reader below is the test,
# and a unit test of any one predicate is not (CLAUDE.md: test the sequence,
# not the predicates).

#: How long a driven reader is given to get through its whole script and come
#: back. It is not the interval under test -- `PCM_HANDOFF_TIMEOUT_S` is, and
#: the script below never fills the handoff, so the reader should return in
#: milliseconds. This is the watchdog that turns "parked for ever" into a
#: named failure instead of a hung suite.
READER_WATCHDOG_S = 5.0


def _drive_reader(service, script):
    """`VoiceLink._session`'s loop, on its own thread, over a scripted socket.

    `(is_text, payload)` pairs, dispatched exactly as the real reader
    dispatches them (`audio.py`'s `recv_message()` -> `_on_text` / `_on_pcm`).
    The point of driving it on a thread is that the fault being tested is the
    thread not coming back: a reader parked inside `speaker.write()` cannot be
    observed from inside itself.
    """
    done = threading.Event()

    def _run() -> None:
        try:
            for is_text, payload in script:
                if is_text:
                    service._on_text(payload)
                else:
                    service._on_pcm(payload)
        finally:
            done.set()

    thread = threading.Thread(target=_run, name="test-voice-reader", daemon=True)
    thread.start()
    return thread, done


def _start_pcm_writer(service):
    """The real writer thread, through the real `_spawn`, and stopped by the
    real `_stopping` event. Not a stand-in: `_pcm_writer_loop` is the thing
    that is allowed to block on the speaker, and a test that drove a
    hand-rolled drain instead would be testing a path the robot never runs."""
    thread = service._spawn("body-pcm-writer", service._pcm_writer_loop)

    def _stop() -> None:
        service._stopping.set()
        with service._handoff_cond:
            service._handoff_cond.notify_all()
        service.speaker.close()
        thread.join(timeout=READER_WATCHDOG_S)

    return thread, _stop


def _nonsilent_samples(pcm: bytes) -> int:
    got = array_module.array("h")
    got.frombytes(pcm)
    return sum(1 for v in got if v != 0)


def test_a_cancel_queued_behind_pcm_takes_effect_within_one_bounded_interval() -> None:
    """THE TEST THIS WHOLE CHANGE EXISTS FOR, and it is a sequence.

    Speaker at high water, a `barge_in` frame queued BEHIND more PCM on the
    one socket, and a driven reader. Two things must hold and neither is a
    property of any single guard:

      1. the cancel takes effect within one bounded interval -- the reader
         comes back from its whole script instead of being released at 1x
         playback by a device that is not even consuming here; and
      2. no PCM of the cancelled run reaches the device after it. The audio is
         a TONE, not silence, so "nothing of that run played" is a reading of
         the samples and not of a counter: a gain, a clear or a drop over
         silence is silence, which would pass saying nothing.

    The device never pulls, so the speaker stays at its cap for the whole run
    -- which is the live condition (`cleared_samples/clears = 48,071` against
    a 48,000 cap at both barges) and not a contrived one.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    _, stop_writer = _start_pcm_writer(service)
    try:
        service.begin_speech("r-barge")
        service._on_audio_start({"sample_rate": 24000})
        run = service._current_run()

        # 4.0 s of speech at the gateway's 24 kHz, in the gateway's own 20 ms
        # frames, then the cancel, then a second later. The high-water mark is
        # 3.0 s at 16 kHz, so the speaker is full well before the barge.
        chunk = _tone_pcm(480)                       # 20 ms at 24 kHz
        script = [(False, chunk) for _ in range(200)]
        script.append((True, json.dumps({"type": "barge_in"}).encode()))
        script += [(False, chunk) for _ in range(100)]

        reader, done = _drive_reader(service, script)
        assert done.wait(timeout=READER_WATCHDOG_S), (
            "the socket reader never came back: it is parked inside "
            "SpeakerBuffer.write() above the high-water mark and cannot read "
            "the barge_in frame that would release it -- which is the whole "
            "fault (bench/83/gx10-1/in-flight.md)"
        )
        reader.join(timeout=READER_WATCHDOG_S)
        assert not reader.is_alive()

        assert run.cancelled, "the cancel must have taken effect"
        assert service.voice.stats.barge_ins == 1
    finally:
        stop_writer()

    # (2) NOTHING OF THAT RUN PLAYS AFTER THE CANCEL. The buffer was cleared
    # at the cancel and every later chunk was refused, so eight blocks of the
    # device's own pull must be pure silence.
    played = b"".join(service.speaker.pull(512) for _ in range(8))
    assert _nonsilent_samples(played) == 0, (
        "audio of the cancelled reply reached the device after the cancel"
    )
    assert service.speaker.buffered_samples == 0


def test_the_reader_stays_responsive_to_ordinary_text_while_the_speaker_is_full() -> None:
    """The other half of (1), and the half a cancel-only test cannot see.

    The fault is not "the cancel is special"; it is that the READER is blind
    for as long as the write blocks, so EVERY text frame behind the PCM is
    late by the same amount -- `partial`, `final`, `turn_end`, `audio.end`,
    `error`. A fix that special-cased the cancel would leave the turn
    machinery reading a `turn_end` three seconds after the gateway sent it.

    Driven with the speaker already at its cap and a `turn_end` behind a PCM
    message, and it must ALSO not cancel anything: a responsive reader that
    reads a non-cancel frame as a cancel would pass the test above and break
    every reply.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    _, stop_writer = _start_pcm_writer(service)
    try:
        service.begin_speech("r-text")
        service._on_audio_start({"sample_rate": 24000})
        run = service._current_run()
        service.speaker.write(silence(service.speaker.high_water_samples))
        assert (service.speaker.buffered_samples
                >= service.speaker.high_water_samples), "the speaker is full"

        script = [(False, _tone_pcm(480)) for _ in range(20)]
        script.append((True, json.dumps({"type": "turn_end"}).encode()))
        reader, done = _drive_reader(service, script)
        assert done.wait(timeout=READER_WATCHDOG_S), (
            "a non-cancel text frame behind PCM is unreachable while the "
            "speaker is full"
        )
        reader.join(timeout=READER_WATCHDOG_S)
        assert service.voice.stats.turn_ends == 1
        assert not run.cancelled, (
            "turn_end is not a cancel; a reader that treated every text frame "
            "as one would pass the barge test and break every reply"
        )
    finally:
        stop_writer()


def test_the_handoff_refuses_rather_than_parking_the_reader_and_the_bound_is_the_constant() -> None:
    """`PCM_HANDOFF_TIMEOUT_S` IS THE GUARANTEE, so it is measured.

    Everything above shows the reader coming back quickly because the handoff
    was nowhere near its depth. This is the one state in which the reader can
    still wait at all -- a handoff at `PCM_HANDOFF_DEPTH_S` with a writer that
    is going nowhere -- and the claim is that the wait is BOUNDED by the named
    constant and ends in a counted drop, not in a park. Without a bound here
    the whole change would only have moved the unbounded wait one method along.
    """
    service = make_service()
    run = audiomod.SpeechRun(run_id="r-full", epoch=service._epoch)
    capacity = int(service.cfg.speaker_rate * audiomod.PCM_HANDOFF_DEPTH_S)
    chunk = silence(1600)                      # 0.1 s at the speaker's rate
    while service._handoff_samples + 1600 <= capacity:
        assert service._offer_pcm(run, chunk)
    assert service.pcm_handoff_drops == 0

    started = time.monotonic()
    assert service._offer_pcm(run, chunk) is False
    waited = time.monotonic() - started
    assert waited >= audiomod.PCM_HANDOFF_TIMEOUT_S, (
        f"it gave up in {waited:.3f}s, before the bound it is allowed to wait"
    )
    assert waited < audiomod.PCM_HANDOFF_TIMEOUT_S * 4, (
        f"the reader waited {waited:.3f}s on a full handoff; the bound is "
        f"{audiomod.PCM_HANDOFF_TIMEOUT_S}s and it is the only interval for "
        "which this thread cannot read a text frame"
    )
    assert service.pcm_handoff_drops == 1
    assert service.pcm_handoff_dropped_samples == 1600
    assert service.pcm_handoff_peak_samples == service._handoff_samples


def test_the_cancel_path_emits_exactly_one_speaker_report_with_the_barges_own_numbers() -> None:
    """0 OF 121 BARGES HAD ONE (`bench/83/gx10-1/census.md`), and the reason
    was structural: `_emit_speaker_report` was reachable only from
    `_tick_playback`'s end branch, which needs `run.ended`, and a cancelled run
    returns nineteen lines before it. The one outcome the frame was built to
    explain was the one outcome it could never describe.

    Driven as the sequence: a reply, some of it played, a barge, then the
    ticks that follow a cancel -- because "exactly one" is a claim about what
    the position loop does AFTERWARDS as much as about the cancel itself.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r-rec")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, _tone_pcm(48000))        # 2.0 s at 24 kHz -> 32000 at 16
    for _ in range(4):
        service.speaker.pull(512)              # 2048 samples reach the device

    assert _speaker_records(service) == [], "nothing is owed until the cancel"
    service._on_text(json.dumps({"type": "barge_in"}).encode())

    records = _speaker_records(service)
    assert len(records) == 1, "the barge is a reply ending, and it has a record"
    record = records[0]
    assert record["run_id"] == "r-rec"
    assert record["end_reason"] == "cancelled", (
        "neither `drained` nor `deadline`: the audio was thrown away, not "
        "played, so `behind_ms` is neither a measurement nor a bound"
    )
    assert record["clears"] == 1
    assert record["cleared_samples"] == 32000 - 2048, (
        "the audio this barge took off the listener, which is the number the "
        "row exists for and the one `_tick_playback` could never write"
    )
    assert record["buffered_max"] == 32000
    assert record["buffered_end"] == 0
    assert record["device_rate"] == 16000

    # AND EXACTLY ONE. The position loop keeps ticking after a cancel, and a
    # second row under one `run_id` would double every count derived from it.
    for _ in range(5):
        clock.advance(0.1)
        service._tick_playback()
    assert len(_speaker_records(service)) == 1
    # A second barge on the same run is a no-op, not a second row.
    service._on_text(json.dumps({"type": "barge_in"}).encode())
    assert len(_speaker_records(service)) == 1


def test_a_cancelled_run_that_never_started_still_sends_no_record() -> None:
    """The 0.8.3 rule survives the new caller. A run with no `audio.start` has
    no `start_mark` to difference against, so the honest answer is no row --
    and the tempting one, now that `_cancel_run` emits, is the process's
    lifetime totals under this reply's `run_id`."""
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r-nostart")
    run = service._current_run()
    assert run.start_mark is None
    service._on_text(json.dumps({"type": "barge_in"}).encode())
    assert run.cancelled
    assert _speaker_records(service) == []


def test_an_underrun_is_counted_against_what_the_device_was_actually_playing() -> None:
    """TASK 83 item 4, and it is a sequence on ONE buffer for the usual reason.

    A per-reply underrun count contaminated by the thinking loop's own stops
    cannot answer "did the speaker starve on THIS reply" -- and the loop, the
    sfx banks and the tool cue all run through this buffer, so the
    contamination is the normal case rather than an edge. The buffer already
    tags every chunk `is_speech`; the split reads that tag at the one line
    that raises the total, so the two can never disagree with it.
    """
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0, clock=FakeClock())

    # 1. FILLER runs short: the thinking loop stopping, which is not a starve.
    buffer_.write(silence(700))
    buffer_.pull(512)
    buffer_.pull(512)
    # BRIEF 591: each partial below is counted once audio follows it.
    buffer_.write(silence(512))
    buffer_.pull(512)
    assert buffer_.underruns == 1
    assert buffer_.underruns_filler == 1
    assert buffer_.underruns_speech == 0, (
        "a filler stop counted as a speech underrun is the contamination this "
        "split exists to remove"
    )

    # 2. SPEECH runs short: the listener heard a gap in the reply.
    buffer_.write(silence(700), speech=True)
    buffer_.pull(512)
    buffer_.pull(512)
    buffer_.write(silence(512), speech=True)
    buffer_.pull(512)
    assert buffer_.underruns == 2
    assert buffer_.underruns_filler == 1
    assert buffer_.underruns_speech == 1

    # 3. A MIXED block is a speech underrun: the reply is what was interrupted.
    buffer_.write(silence(100))
    buffer_.write(silence(100), speech=True)
    buffer_.pull(512)
    buffer_.write(silence(512), speech=True)
    buffer_.pull(512)
    assert buffer_.underruns == 3
    assert buffer_.underruns_speech == 2
    assert buffer_.underruns_filler == 1

    # 4. AND THE TOTAL KEEPS ITS OLD MEANING. `/status` has published
    #    `underruns` since 0.8.0 and the journal line's `n` is its ordinal;
    #    the split is beside it, never instead of it.
    assert (buffer_.underruns_speech + buffer_.underruns_filler
            == buffer_.underruns)
    detail = buffer_.detail()
    assert detail["underruns"] == 3
    assert detail["underruns_speech"] == 2
    assert detail["underruns_filler"] == 1


def test_a_replys_record_separates_its_own_starve_from_the_filler_it_waited_behind() -> None:
    """The split where it is read: one reply, one filler underrun before its
    own audio and one speech underrun during it, and the row must tell them
    apart. A `speaker_report` carrying `underruns: 2` and nothing else cannot
    say whether the listener heard a gap."""
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())

    # The thinking loop runs out before the reply starts: a filler underrun.
    service.speaker.write(silence(2000))
    for _ in range(4):
        service.speaker.pull(512)
    service.speaker.write(silence(512))           # BRIEF 591: audio follows
    for _ in range(6):
        service.speaker.pull(512)
    assert service.speaker.underruns_filler == 1

    service.begin_speech("r-split")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4800))              # 3200 samples at 16 kHz
    _play_out(service)                            # runs dry on a partial
    feed_pcm(service, silence(480))               # BRIEF 591: and more follows
    _play_out(service)
    assert service.speaker.underruns_speech == 1
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.2)
    service._tick_playback()

    record = _speaker_records(service)[0]
    assert record["underruns"] == 1
    assert record["underruns_speech"] == 1
    assert record["underruns_filler"] == 0, (
        "the filler underrun happened BEFORE this reply's start mark and must "
        "not appear on its row at all"
    )
    assert record["end_reason"] == "drained"


def test_the_speaker_never_fills_and_0_8_3s_behaviour_is_unchanged() -> None:
    """THE CONTROL, and it is the arm most easily left out.

    Everything above is about the full-buffer case. This is the case the robot
    is in for most of every reply, and the claim is that the handoff is
    invisible in it: the samples land, in order, the drain report still says
    `drained`, and every handoff counter reads zero -- no drop, no discard, and
    a peak no larger than the one chunk in flight.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r-quiet")
    service._on_audio_start({"sample_rate": 24000})

    feed_pcm(service, _tone_pcm(4800))            # 3200 samples at 16 kHz
    assert service.speaker.buffered_samples == 3200
    run = service._current_run()
    assert run.written_samples == 3200
    assert service._handoff_samples == 0, "nothing is left queued"
    assert service.pcm_handoff_drops == 0
    assert service.pcm_handoff_discards == 0
    assert service.pcm_handoff_peak_samples == 3200

    # SIX blocks, not seven: 6 x 512 = 3072 of 3200, so the device is never
    # handed a partial fill and this arm stays the one it is named for.
    played = b"".join(service.speaker.pull(512) for _ in range(6))
    assert _nonsilent_samples(played) > 0, "the reply really played"
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()
    record = _speaker_records(service)[0]
    assert record["end_reason"] == "drained"
    assert record["cleared_samples"] == 0
    assert record["clears"] == 0
    assert record["underruns_speech"] == 0
    snapshot = service.snapshot()["pcm_handoff"]
    assert snapshot["drops"] == 0 and snapshot["discards"] == 0
    assert snapshot["capacity_samples"] == int(
        service.cfg.speaker_rate * audiomod.PCM_HANDOFF_DEPTH_S)


def test_a_cancel_reaches_audio_that_was_queued_but_not_yet_written() -> None:
    """The order inside `_cancel_run`, asserted.

    `_discard_pcm_handoff` runs BEFORE `speaker.clear()` and both run after
    the flag. Clearing the buffer without draining the queue would let the
    writer hand the device the next chunk a millisecond after the clear, which
    is the same bug one layer in: audio of a cancelled reply, played after the
    cancel, because it was in a queue nobody emptied.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r-queued")
    service._on_audio_start({"sample_rate": 24000})
    run = service._current_run()
    service._on_pcm(_tone_pcm(4800))              # handed off, NOT written
    assert service._handoff_samples == 3200, "still in the queue"

    service._on_text(json.dumps({"type": "barge_in"}).encode())
    assert run.cancelled
    assert service._handoff_samples == 0
    assert service.pcm_handoff_discards == 1
    assert service.pcm_handoff_discarded_samples == 3200

    # And a pump that runs after the cancel writes nothing, whatever it finds.
    assert service._pump_pcm_handoff() == 0
    played = b"".join(service.speaker.pull(512) for _ in range(8))
    assert _nonsilent_samples(played) == 0


def test_the_reply_does_not_end_while_its_tail_is_still_in_the_handoff() -> None:
    """The one thing the queue could have broken that is not the cancel path.

    Before 0.8.4 every sample of a reply was inside `SpeakerBuffer` by the
    time `_on_pcm` returned, so the buffer's depth WAS the backlog and the
    drain watcher could read it alone. It is not any more. The case where a
    chunk sits in the handoff for a scheduling slice is the tail of a reply
    whose speaker is nearly empty -- exactly the state the drain branch fires
    on -- so an unrepaired drain check would emit `playback end` and the
    reply's whole `speaker_report` while audio was still on its way to the
    device, and every count on that row would be short by the tail.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r-tail")
    service._on_audio_start({"sample_rate": 24000})

    service._on_pcm(_tone_pcm(4800))              # the tail: handed off only
    assert service.speaker.buffered_samples == 0, "the speaker is empty"
    assert service._handoff_samples == 3200, "and the reply is not over"
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()
    assert _speaker_records(service) == [], (
        "the reply ended while its own tail was still queued for the writer"
    )
    assert not [f for f in service.sent if f.get("state") == "end"]

    # Once the writer has it and the device has played it, the end is real.
    service._pump_pcm_handoff()
    _play_out(service)
    clock.advance(0.1)
    service._tick_playback()
    record = _speaker_records(service)[0]
    assert record["end_reason"] == "drained"
    assert record["buffered_max"] == 3200, (
        "and the peak includes the tail, which a row written a tick early "
        "would have reported as 0"
    )


def test_a_write_that_races_the_cancels_clear_is_refused_by_the_generation() -> None:
    """The one interleaving the flag check cannot catch, and the reason
    `SpeakerBuffer.write` took a `gen` argument in 0.8.4.

    `_write_pcm` reads `clears`, checks the run, then writes. If the cancel
    lands in the window between the check and the write, the flag was clean
    when it was read and the chunk would go into a buffer the clear has just
    emptied -- audio of a cancelled reply, playing after it. Driven here by
    doing exactly that to the buffer between the two, which is the only way to
    see it: no amount of running the normal path makes that window observable.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r-race")
    service._on_audio_start({"sample_rate": 24000})
    run = service._current_run()

    gen = service.speaker.clears
    assert not run.cancelled                      # the check passes, honestly
    service.speaker.clear()                       # ... and the cancel lands here
    assert service.speaker.write(_tone_pcm(1600), speech=True, gen=gen) is False
    assert service.speaker.buffered_samples == 0
    # Without `gen` the same call succeeds, which is the fault written out.
    assert service.speaker.write(_tone_pcm(1600), speech=True) is True
    assert service.speaker.buffered_samples == 1600


# ===========================================================================
# J. Direction of arrival -- Part D.7
# ===========================================================================


class FakeArray:
    """A ReSpeaker stand-in. `read()` is the seam `motion/sdk.DoADevice` gives."""

    def __init__(self, readings) -> None:
        self.readings = list(readings)

    def read(self):
        return self.readings.pop(0) if self.readings else None


def test_an_absent_array_is_recorded_as_absent_with_a_reason() -> None:
    """Part D.7: "carried on `sensors` if it exists, recorded as absent if
    not". Contract 3.9: "`doa_deg` is null until the array is measured to
    expose one ... A null here is the honest value; a zero would be a
    bearing."

    THIS IS ALSO THE ANSWER THIS BOX CAN GIVE. gx10-1 has no `reachy_mini` and
    no ReSpeaker, so whether the robot's array exposes a bearing is not
    knowable here; what is testable is that the body says which it got.
    """
    service = make_service()
    service.start()
    try:
        assert service.doa is None
        assert "no DoA factory" in service.doa_absent_reason
        assert service.snapshot()["doa"]["present"] is False
        # The position loop sends it; `maybe_send_sensors` is on that cadence
        # (contract 3.9 caps it at 1 Hz on change, and a second thread to send
        # one frame a second is a thread to join in the teardown budget).
        for _ in range(100):
            if [f for f in service.sent if f["type"] == "sensors"]:
                break
            time.sleep(0.02)
        sensors = [f for f in service.sent if f["type"] == "sensors"]
        assert sensors, "a body with no array still reports the null bearing"
        assert sensors[-1]["doa_deg"] is None
        assert sensors[-1]["doa_confidence"] is None
    finally:
        service.stop()


def test_only_speech_readings_are_cached_and_they_go_stale() -> None:
    """Rules section 15, both halves carried.

    The quality filter: "the chip emits stale angles between utterances; we
    don't want those polluting the cache". And the freshness read that does
    NOT clear: "the same reading can satisfy a late-arriving final after an
    early partial".
    """
    clock = FakeClock()
    array = FakeArray([(1.2, False), (0.5, True), (2.9, False)])
    poller = audiomod.DoAPoller(array, clock, poll_s=0.0)
    thread = threading.Thread(target=poller.run, daemon=True)
    thread.start()
    for _ in range(100):
        if poller.reads >= 3:
            break
        time.sleep(0.01)
    poller.stop()
    thread.join(timeout=2.0)

    assert poller.speech_reads == 1
    assert poller.recent_angle_rad() == 0.5
    # Read twice: the cache is not cleared.
    assert poller.recent_angle_rad() == 0.5
    clock.advance(audiomod.DOA_MAX_AGE_S + 0.1)
    assert poller.recent_angle_rad() is None


def test_a_bearing_reaches_the_sensors_frame_in_degrees() -> None:
    """Contract 3.9: "`doa_deg` is in the head frame, positive left"."""
    clock = FakeClock()
    service = make_service(clock=clock)
    service.doa = audiomod.DoAPoller(FakeArray([]), clock)
    with service.doa._lock:
        service.doa._angle_rad = 1.5707963267948966  # pi/2
        service.doa._stamp = clock.mono()
    clock.advance(audiomod.SENSORS_MIN_INTERVAL_S + 0.1)
    assert service.maybe_send_sensors() is True
    sensors = [f for f in service.sent if f["type"] == "sensors"]
    assert sensors[-1]["doa_deg"] == 90.0


def test_sensors_is_at_most_1hz_and_on_change() -> None:
    clock = FakeClock()
    service = make_service(clock=clock)
    clock.advance(2.0)
    assert service.maybe_send_sensors() is True
    clock.advance(0.2)
    assert service.maybe_send_sensors() is False   # inside the 1 Hz cap
    clock.advance(2.0)
    assert service.maybe_send_sensors() is False   # no change


# ===========================================================================
# K. The resampler, and the one thing 19.3 says not to do to it
# ===========================================================================


def test_the_resampler_carries_its_tail_across_chunks() -> None:
    """19.3: "carries the fractional read position + unconsumed tail across
    chunks so there's no per-chunk boundary discontinuity" -- and "do NOT
    rebuild it per chunk: rebuilding mid-clause reintroduces exactly the
    boundary discontinuity it exists to remove"."""
    import array as arraymod

    def ramp(n: int, start: int = 0) -> bytes:
        return arraymod.array("h", [start + i for i in range(n)]).tobytes()

    whole = audiomod.LinearResampler(24000, 16000)
    one_go = whole.feed(ramp(600))

    piecewise = audiomod.LinearResampler(24000, 16000)
    in_parts = b"".join(piecewise.feed(ramp(200, i * 200)) for i in range(3))

    assert one_go == in_parts, "the tail must survive the chunk boundary"

    per_chunk = b"".join(
        audiomod.LinearResampler(24000, 16000).feed(ramp(200, i * 200))
        for i in range(3)
    )
    assert per_chunk != one_go, "a resampler rebuilt per chunk is seen to differ"


def test_an_odd_trailing_byte_is_dropped_rather_than_raising() -> None:
    """19.3: "`np.frombuffer` on a length that is not a multiple of 2 raises,
    inside the read loop, killing the run's audio mid-reply ... One byte of
    framing slop from any intermediary is enough"."""
    resampler = audiomod.LinearResampler(24000, 16000)
    assert resampler.feed(b"\x00\x01\x00") is not None
    passthrough = audiomod.LinearResampler(16000, 16000)
    assert passthrough.feed(b"\x01\x02") == b"\x01\x02"


# ===========================================================================
# L. The shell's own seams
# ===========================================================================


def test_the_module_imports_nothing_third_party_at_module_scope() -> None:
    """The property `-m body.main` depends on. `test_shell_packaging.py` does
    this for the whole package; it is repeated here because THIS module is the
    one that added the fourth `SEAMS` entry."""
    tree = ast.parse(AUDIO_SOURCE)
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    assert "sounddevice" not in names
    assert "numpy" not in names


def test_the_only_sounddevice_import_is_guarded_and_inside_a_function() -> None:
    tree = ast.parse(AUDIO_SOURCE)
    holders = _enclosing_functions(
        tree,
        lambda n: isinstance(n, ast.Import)
        and any(a.name == "sounddevice" for a in n.names),
    )
    assert holders == ["load_sounddevice"]
    assert isinstance(audiomod.load_sounddevice, type(test_pick_wraps_and_never_raises))
    with pytest.raises(audiomod.AudioUnavailable):
        audiomod.load_sounddevice()


def test_no_sound_card_is_unknown_and_not_a_fault() -> None:
    """Contract 3.10's `unknown`: a checker that could not run reports
    `unknown`, never `ok` -- and never `fault`, because "nothing looked" is
    not "something is wrong"."""

    class NoDevice(audiomod.Backend):
        def start(self, *, on_input, on_output) -> None:
            raise audiomod.AudioUnavailable("sounddevice is not importable: no")

        def stop(self) -> None:
            return None

    service = make_service(backend=NoDevice())
    assert service.start() is False
    assert service.health.state() == "unknown"
    assert service.health.faults == 0
    assert "not importable" in service.snapshot()["unavailable"]


def test_a_real_failure_is_a_fault_not_unknown() -> None:
    class BrokenDevice(audiomod.Backend):
        def start(self, *, on_input, on_output) -> None:
            raise RuntimeError("the card is on fire")

        def stop(self) -> None:
            return None

    service = make_service(backend=BrokenDevice())
    assert service.start() is False
    assert service.health.state() == "fault"
    assert service.health.faults == 1


def test_the_realtime_priority_failure_is_a_warning_that_names_the_capability() -> None:
    """19.4: the audio side logs this at WARNING and the motion side logs the
    same failure at debug, which `body-motion.md` records as a fault. "Carry
    the audio side's level." """

    def refuse(pid, policy, param):
        raise PermissionError(1, "Operation not permitted")

    message = audiomod._set_realtime_priority(setter=refuse)
    assert "CAP_SYS_NICE" in message
    assert "SCHED_OTHER" in message

    recorded = []

    def accept(pid, policy, param):
        recorded.append((pid, policy, param.sched_priority))

    message = audiomod._set_realtime_priority(setter=accept)
    assert message == "SCHED_RR 50"
    # `pid` 0 is the CALLING THREAD, which is the whole point: the call is made
    # on the thread that will open the streams, so PortAudio's callback thread
    # inherits it -- and the shell's motion tick, in another thread of this
    # same process, keeps SCHED_RR 40.
    assert recorded == [(0, __import__("os").SCHED_RR, audiomod.AUDIO_RT_PRIORITY)]


def test_the_voice_socket_carries_the_token_on_the_header_and_never_logs_it(
    caplog,
) -> None:
    """The token is a secret. It rides the `Authorization` header, which the
    gateway accepts (`main.py:386-390`), and not the `?token=` query parameter
    the deployed client ALSO sends -- a token in a URL lands in logs, proxies
    and `ss` output, and this session reads `ss` output."""
    seen = {}

    def connect(url, *, headers=None, timeout=None):
        seen["url"] = url
        seen["headers"] = dict(headers or {})
        raise OSError("not connecting in a test")

    clock = FakeClock()
    link = audiomod.VoiceLink(
        "ws://127.0.0.1:18800/v1/realtime",
        "s3cr3t-token-value",
        clock=clock,
        on_text=lambda p: None,
        on_pcm=lambda p: None,
        connect=connect,
        sleep=lambda s: link.stop(),
    )
    with caplog.at_level("DEBUG"):
        link.run()
    assert seen["headers"]["Authorization"].endswith("s3cr3t-token-value")
    assert "token=" not in seen["url"]
    assert "s3cr3t" not in caplog.text
    assert "s3cr3t" not in json.dumps(link.snapshot())


def test_a_binary_frame_on_the_duplex_socket_is_pcm_and_not_dropped() -> None:
    """The line Part D.2 deletes, made into an assertion.

    `cortex_client.py:242-243` is `if isinstance(raw, (bytes, bytearray)):
    continue  # STT path is text-only down`. On two sockets that is correct.
    On ONE duplex socket the binary frames ARE the TTS PCM, and a reader that
    kept the line would eat every sample with nothing in the log.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r4")
    service._on_audio_start({"sample_rate": 16000})
    feed_pcm(service, silence(1600))
    assert service.speaker.samples_written == 1600
    assert service._current_run().received_samples == 1600


def test_the_wsclient_tells_text_and_binary_apart() -> None:
    """`recv()` keeps its own contract for `/robot` (text only, binary
    dropped); `recv_message()` is the voice path's, and says which it got."""
    from body.shell import wsclient

    received: list[tuple[bool, bytes]] = []

    def handler(ws):
        ws.send("hello")
        ws.send(b"\x01\x02\x03\x04")
        ws.send("bye")
        ws.close(1000)

    server = websockets_server.serve(handler, "127.0.0.1", 0)
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        sock = wsclient.connect(f"ws://127.0.0.1:{port}/v1/realtime")
        for _ in range(3):
            received.append(sock.recv_message())
        sock.close()
    finally:
        server.shutdown()
        thread.join(timeout=5)

    assert received == [
        (True, b"hello"),
        (False, b"\x01\x02\x03\x04"),
        (True, b"bye"),
    ]


def test_the_socket_is_not_reachable_from_the_mic_uplink() -> None:
    """Structural, not behavioural: `MicUplink` is handed `gate.send` and
    nothing else, so "the send path that forgot the mute" cannot be written in
    that class. Checked by what the object holds, because that is the fact."""
    service = make_service()
    held = [type(v).__name__ for v in vars(service.mic).values()]
    assert "WebSocket" not in held
    assert "FakeSocket" not in held
    assert service.mic._send == service.gate.send


def test_unknown_and_unparseable_frames_are_counted_and_ignored() -> None:
    """Voice protocol 2 and 5.9: text that is not JSON is ignored, and an
    unknown `type` is logged and ignored. Counted here, because the deployed
    client's silent drop of `turn_end`/`barge_in` on the STT socket
    (`cortex_client.py:265-267`) is exactly the fact Part E needs visible."""
    service = make_service()
    service._on_text(b"not json at all")
    service._on_text(json.dumps([1, 2, 3]).encode())
    service._on_text(json.dumps({"type": "eou_hint"}).encode())
    assert service.voice.stats.unknown_frames == 3


def test_the_frame_cap_is_large_enough_for_a_tts_burst() -> None:
    """19.3: `websockets`' default `max_size` is 1 MiB and the deployed client
    passes `max_size=None` on every connect for that reason -- "The failure is
    a socket close, so it arrives as 'scribe stream closed -- reconnecting'
    and looks like a network problem for as long as you care to chase it."
    This client's cap is explicit and is not 1 MiB."""
    from body.shell import wsclient

    assert wsclient.MAX_PAYLOAD_BYTES == 8 * 1024 * 1024
    assert wsclient.MAX_PAYLOAD_BYTES > 1024 * 1024


def test_the_shell_wires_audio_into_the_teardown_and_the_status(tmp_path) -> None:
    """The shell-level facts, so the module is not tested in isolation from
    the thing that holds it."""
    from body.shell import app as appmod
    from body.shell import config as configmod

    cfg = configmod.Config()
    cfg.audio_enabled = True
    cfg.voice_url = "ws://127.0.0.1:1/v1/realtime"
    shell = appmod.BodyShell(
        cfg,
        install_logging=False,
        audio_backend=lambda: FakeBackend(),
        connect=lambda *a, **k: (_ for _ in ()).throw(OSError("no brain in a test")),
    )
    try:
        assert shell.audio is not None
        plan = shell._teardown_plan()
        assert plan[0].name == "audio"
        assert plan[0].owner is shell.audio
        assert shell.health()["audio"] == "unknown"
        assert shell.audio_detail()["enabled"] is True
        assert shell.audio_detail()["position_source"] == "unread"
    finally:
        shell.stop()


def test_audio_switched_off_leaves_the_shell_exactly_as_it_was(tmp_path) -> None:
    """`BODY_AUDIO=0` must take the microphone out of the shell entirely.

    The default is ON since task 40 B.1 (the shell is the robot's app, so a
    robot that hears only when a key was remembered is results 38 F.28's
    fault); the argument that used to make the default off is now what makes
    this test the important one, because with it on this app opens the
    microphone and streams the room.
    """
    from body.shell import app as appmod
    from body.shell import config as configmod

    cfg = configmod.Config(audio_enabled=False)
    assert cfg.audio_enabled is False
    shell = appmod.BodyShell(
        cfg,
        install_logging=False,
        connect=lambda *a, **k: (_ for _ in ()).throw(OSError("no brain in a test")),
    )
    try:
        assert shell.audio is None
        assert shell.health()["audio"] == "unknown"
        assert shell.audio_detail()["enabled"] is False
        plan = shell._teardown_plan()
        assert plan[0].name == "audio" and plan[0].owner is None
    finally:
        shell.stop()


# ===========================================================================
# S. The volume -- contract 4.14, task 39 Part D.9
#
#   Ryan, 2026-09-15: "the console doesn't change the volume of the robot."
#   There had never been a path for it to: the console route stored a level,
#   v1 declared no frame and v2 kept it that way, and all three level controls
#   the robot actually has are dead ends (`docs/rules/body-audio.md` -- the old
#   app's scales are read at MODULE IMPORT, the USB card's ALSA mixer is
#   decorative, the daemon's PipeWire volume acts on an empty graph). So the
#   control is a software gain in this module, and these are the three
#   assertions the brief names plus the ones that keep them true.
# ===========================================================================

SFX_SOURCE = Path(sfxmod.__file__).read_text()


def _blocks_of(pcm: bytes, blocksize: int) -> list[bytes]:
    return [pcm[i : i + blocksize * 2] for i in range(0, len(pcm), blocksize * 2)]


def _tone_pcm(samples: int, peak: int = 20000, period: int = 64) -> bytes:
    """A deterministic non-silent int16 feed. Not silence: a gain over silence
    is silence at every level, which would pass every test below saying
    nothing."""
    import math

    out = array_module.array("h")
    for i in range(samples):
        out.append(int(peak * math.sin(2.0 * math.pi * i / period)))
    if array_module.array("h", [1]).tobytes()[0] == 0:  # pragma: no cover
        out.byteswap()
    return out.tobytes()


def _peak_of(pcm: bytes) -> int:
    got = array_module.array("h")
    got.frombytes(pcm)
    return max((abs(v) for v in got), default=0)


def test_a_level_change_mid_playback_changes_the_next_buffers_amplitude() -> None:
    """THE POINT OF THE CALLBACK PLACEMENT, and the first of the brief's three.

    A gain applied at the WRITE would only touch audio not yet buffered, and
    `SPEAKER_HIGH_WATER_S` is 3.0 s -- so the worst case would be three seconds
    still playing at the old level, which is the console's broken feel again
    with a shorter fuse. Here one whole utterance is written ONCE, at the top,
    and the level is changed with all of it already in the buffer: the very
    next block the device is handed is quieter.
    """
    service = make_service()
    attach_output(service)
    service.speaker.prefill_samples = 0
    service.speaker._priming = False
    # Three seconds of audio, all of it buffered before the level moves.
    service.speaker.write(_tone_pcm(3 * audiomod.SPEAKER_RATE))
    assert service.speaker.buffered_samples >= 2 * audiomod.SPEAKER_RATE

    loud = service.backend_fake.play(audiomod.BLOCKSIZE, 1.0)
    assert _peak_of(loud) == pytest.approx(20000, abs=200)

    service.handle({"type": "volume", "level": 10})  # no frame applied yet
    assert service.gain.level == 100, "handle reads the STATE, not the frame"

    frames.apply(service.state, {"type": "volume", "ts": TS_FOR_VOLUME, "level": 10})
    service.handle({"type": "volume", "ts": TS_FOR_VOLUME, "level": 10})
    assert service.gain.level == 10

    quiet = service.backend_fake.play(audiomod.BLOCKSIZE, 1.0)
    assert len(quiet) == len(loud), "a gain changes values, never counts"
    assert _peak_of(quiet) == pytest.approx(2000, abs=200)
    # And it is the NEXT block, not one three seconds later: the two blocks
    # above are adjacent in the stream the device saw.
    assert service.speaker.samples_out == 2 * audiomod.BLOCKSIZE


def test_the_write_time_gain_is_seen_to_fail_on_the_same_input() -> None:
    """SEEN TO FAIL: the design that was rejected, driven through the same feed.

    The obvious implementation scales audio as it is written. Three seconds are
    already in the buffer when the level changes, so every one of them plays at
    the old level -- `HIGH_WATER` blocks of "the console did nothing".
    """
    buffered = list(_blocks_of(_tone_pcm(3 * audiomod.SPEAKER_RATE), audiomod.BLOCKSIZE))
    # A write-time gain can only touch what has not been written yet.
    level_changed_at = 0
    played = [blk for blk in buffered[level_changed_at:]]
    assert _peak_of(played[0]) == pytest.approx(20000, abs=200)
    assert _peak_of(played[-1]) == pytest.approx(20000, abs=400)
    stale_s = len(played) * audiomod.BLOCKSIZE / audiomod.SPEAKER_RATE
    assert stale_s == pytest.approx(audiomod.SPEAKER_HIGH_WATER_S, abs=0.05)


def _run_a_reply_at(level: int) -> tuple[list[dict], bytes]:
    """One identical feed through the real service at `level`.

    Returns the `playback` frames the brain would have received and every byte
    the speaker was handed, so the caller can compare the two halves separately.
    """
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(clock=clock, state=state)
    attach_socket(service, FakeSocket())
    attach_output(service)
    service.backend_fake._latency = 0.0
    service.speaker.prefill_samples = 0
    service.speaker._priming = False

    frames.apply(state, {"type": "volume", "ts": TS_FOR_VOLUME, "level": level})
    service.handle({"type": "volume", "ts": TS_FOR_VOLUME, "level": level})
    assert service.gain.level == level

    state.run_text["r1"] = "Hi there. Good to see you. How have you been?"
    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": audiomod.SPEAKER_RATE})
    feed_pcm(service, _tone_pcm(2 * audiomod.SPEAKER_RATE))  # 2 s at the speaker rate

    # 60 device blocks, the clock advanced by one block each time -- so the
    # position, the floor and the clause boundaries all move at the rate the
    # device would move them, rather than at a rate chosen to make a frame
    # appear.
    block_s = audiomod.BLOCKSIZE / audiomod.SPEAKER_RATE
    heard = bytearray()
    for _ in range(60):
        # `_play_through`'s discipline: the DAC time is a dmix buffer AHEAD of
        # the stream clock, because that is what `outputBufferDacTime` means.
        dac = service.backend_fake._time + DMIX_BUFFER_S
        heard += service.backend_fake.play(audiomod.BLOCKSIZE, dac)
        service.backend_fake._time += block_s
        clock.advance(block_s)
        service._tick_playback()
    return [f for f in service.sent if f.get("type") == "playback"], bytes(heard)


def test_the_level_and_the_playback_frames_are_orthogonal() -> None:
    """ORTHOGONALITY, AS AN ASSERTION AND NOT A NOTE. The brief's third.

    `played_clause_prefix(text, played_fraction)` is pure, and
    `played_fraction` comes from `DevicePosition`, built from
    `outputBufferDacTime`, `first_sample` and `frames_n` -- a sample COUNT and
    a clock. Amplitude appears nowhere, so a gain that multiplies sample VALUES
    cannot move it. The same feed at level 100 and level 10 must therefore
    produce byte-identical `playback` frames and differ only in what the
    speaker got.

    The reason this is asserted rather than noted: a future gain implemented by
    DROPPING OR PADDING SAMPLES -- the lazy way to fade -- would pass every
    other test in this file and silently make the heard-text path lie to the
    brain about what Ryan actually heard. This is the test that fails instead.
    """
    loud_frames, loud_pcm = _run_a_reply_at(100)
    quiet_frames, quiet_pcm = _run_a_reply_at(10)

    def without_ts(frames_: list[dict]) -> list[dict]:
        """Everything but invariant 14's timestamp.

        `ts` is the SENDER'S WALL CLOCK at the moment the frame was built
        (invariant 14), so the two runs differ in it by however long the first
        one took. It is the one field that is allowed to differ and the only
        one; stripping it is what makes the rest an equality rather than a
        field-by-field comparison somebody could add a field past.
        """
        return [{k: v for k, v in f.items() if k != "ts"} for f in frames_]

    assert loud_frames and len(loud_frames) == len(quiet_frames)
    assert without_ts(loud_frames) == without_ts(quiet_frames)
    assert {k for f in loud_frames for k in f} == {
        "type", "ts", "run_id", "state", "samples_played", "sample_rate",
        "position_source", "clauses_played", "text_played",
        # Task 40's three, and they belong under this assertion for the same
        # reason the other six do: `first_speech_sample` is a device-axis
        # sample INDEX, taken in `SpeakerBuffer.pull` from `samples_out`,
        # which `Gain.apply` cannot move because it returns exactly as many
        # samples as it was given. A gain that dropped samples would move it,
        # and that is the fade this test exists to forbid.
        "first_speech_sample", "buffered_samples_at_start", "device_rate",
        # BRIEF 662b: a MIC reading on the ADC clock against the first speech
        # sample's DAC time. The speaker's gain cannot move the sample index
        # or either clock; in the room a louder speaker can make the rise come
        # sooner, which is the quantity it measures, not a fault in it.
        "first_in_room_ms",
    }, "a new playback field must be considered by this test, not skipped by it"
    for a, b in zip(loud_frames, quiet_frames, strict=True):
        assert a["samples_played"] == b["samples_played"]
        assert a["text_played"] == b["text_played"]
        assert a["clauses_played"] == b["clauses_played"]
        assert a["position_source"] == b["position_source"]
        assert a["first_speech_sample"] == b["first_speech_sample"]
        assert a["buffered_samples_at_start"] == b["buffered_samples_at_start"]
        assert a["device_rate"] == b["device_rate"]
    assert any(f["text_played"] for f in loud_frames), "a silent run proves nothing"

    # ... and the ONE thing that does differ.
    assert len(loud_pcm) == len(quiet_pcm)
    assert loud_pcm != quiet_pcm
    assert _peak_of(loud_pcm) == pytest.approx(20000, abs=200)
    assert _peak_of(quiet_pcm) == pytest.approx(2000, abs=200)


def test_the_orthogonality_check_is_seen_to_fail_on_a_gain_that_drops_samples() -> None:
    """SEEN TO FAIL, on the implementation the assertion exists to forbid.

    A "gain" that attenuates by dropping one sample in ten is the lazy fade. It
    sounds roughly right for about a second and it moves `samples_played`,
    which is the number contract 3.8 sends to the brain and the number the
    gateway's echo check and barge-in gate are tuned against. Driven through
    the same arithmetic the real position uses, it claims a different prefix of
    the same reply -- so the check above would catch it.
    """
    text = "Hi there. Good to see you. How have you been?"
    received = 24000

    def prefix_for(played: int) -> str:
        return audiomod.played_clause_prefix(text, min(1.0, played / received))

    honest = prefix_for(14_400)  # 0.60 of the reply has actually been heard
    # One sample in ten dropped on the way to the device. The device emitted
    # the same NUMBER of blocks, so the count the body reports for the same
    # audio is 10 % short -- and the reported heard-text goes back a clause.
    lazy = prefix_for(int(14_400 * 0.9))
    assert honest != lazy
    assert honest == "Hi there. Good to see you."
    assert lazy == "Hi there."
    # The same 10 % applied as a real gain moves neither: the fraction is built
    # from a sample count, which a multiplication does not touch.
    assert prefix_for(14_400) == honest


def _is_audioop_mul(node) -> bool:
    """`audioop.mul(...)`, or the bound `self._mul(...)` that holds it."""
    return (
        isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Attribute) and node.func.attr == "mul")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "_mul")
        )
    )


def test_there_is_exactly_one_multiplication_of_the_audio_in_the_package() -> None:
    """A TRAP MADE IMPOSSIBLE, NOT NAMED -- the double-application trap.

    The level reaches the sfx clips through the SAME gain, because they go
    through the same speaker buffer. If `SfxBanks` also rendered at the level,
    a beep at level 10 would be one percent of full scale: inaudible, and
    nothing would report it. So the property under test is not "sfx.py does not
    use the level" -- it is that the package multiplies the audio in exactly
    ONE place, which is the shape `test_there_is_exactly_one_binary_send_call_
    site_and_it_is_the_gate` already uses for the mute.
    """
    tree = ast.parse(AUDIO_SOURCE)
    assert _enclosing_functions(tree, _is_audioop_mul) == ["apply"]
    assert [n for n in ast.walk(ast.parse(SFX_SOURCE)) if _is_audioop_mul(n)] == []
    # and the one call site really is the output callback's, not a helper
    # somebody could call twice.
    assert "self.gain.apply(self.speaker.pull(frames_n))" in AUDIO_SOURCE


def test_the_one_multiplication_check_is_seen_to_fail() -> None:
    """SEEN TO FAIL, on the shape it forbids: the level applied twice."""
    twice = ast.parse(
        "import audioop\n"
        "class Banks:\n"
        "    def render(self, level):\n"
        "        return audioop.mul(self.clip, 2, level / 100)\n"
        "class Out:\n"
        "    def apply(self, pcm):\n"
        "        return audioop.mul(pcm, 2, self._factor)\n"
    )
    assert sorted(_enclosing_functions(twice, _is_audioop_mul)) == ["apply", "render"]


def test_the_audioop_seam_is_guarded_and_is_present_on_this_interpreter() -> None:
    """THE DATED DEPENDENCY, AND THE LOUD FAILURE.

    `audioop` is deprecated and REMOVED IN PYTHON 3.13. Measured 2026-09-15:
    gx10-1 is 3.12.3, the robot's apps_venv is 3.12.12, both have `audioop.mul`,
    and both emit "'audioop' is deprecated and slated for removal in Python
    3.13" on import. This is the test that goes red on the day either venv
    moves -- so the failure is a red test on a development box rather than a
    robot on Ryan's desk whose volume slider silently stopped working.

    It also pins the guard SHAPE: inside a function, behind
    `try/except ImportError`, exactly as `load_sounddevice` and `camera.load_gst`
    are -- so importing this module costs nothing and fails nowhere.
    """
    module = audiomod.load_audioop()
    assert hasattr(module, "mul"), (
        "audioop.mul is gone. It was removed in Python 3.13 and this "
        f"interpreter is {sys.version.split()[0]}. The volume control (contract "
        "4.14) has no other implementation in a stdlib-only package: replace "
        "load_audioop's body before the next wheel is built."
    )
    assert module.__name__ == "audioop"
    assert module.mul(b"\x10\x27\x00\x00", 2, 0.5) == b"\x88\x13\x00\x00"

    # The guard shape, by AST: the only `audioop` import in the package, in a
    # function, inside a `try` that catches ImportError.
    tree = ast.parse(AUDIO_SOURCE)
    imports = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        and any(alias.name == "audioop" for alias in node.names)
    ]
    assert len(imports) == 1
    assert _enclosing_functions(
        tree,
        lambda n: isinstance(n, ast.Import)
        and any(a.name == "audioop" for a in n.names),
    ) == ["load_audioop"]
    tries = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Try)
        and any(
            isinstance(stmt, ast.Import)
            and any(a.name == "audioop" for a in stmt.names)
            for stmt in node.body
        )
    ]
    assert len(tries) == 1
    caught = {
        h.type.id
        for h in tries[0].handlers
        if isinstance(h.type, ast.Name)
    }
    assert caught == {"ImportError"}


def test_audioop_needs_no_seams_entry_because_it_is_the_standard_library() -> None:
    """The packaging rule, read rather than assumed -- and what it will say.

    `tests/body/test_shell_packaging.py` allows any name in
    `sys.stdlib_module_names` anywhere and lists only the NON-stdlib ones, so
    `audioop` needs no entry on 3.12 and adding one would make a deliberately
    short list longer without making it say more.

    AND THE SECOND HALF, WHICH IS FREE: on a 3.13 interpreter `audioop` stops
    being a stdlib name, so the same rule would flag it as an undeclared
    third-party import. That is a second red test from a list nobody had to
    edit, and it is asserted here as the property it depends on rather than
    left as a claim in a docstring.
    """
    from tests.body import test_shell_packaging as packaging

    assert "audioop" in sys.stdlib_module_names
    assert "audioop" in packaging.ALLOWED
    assert "audioop" not in {seam.name for seam in packaging.SEAMS}
    # The property the 3.13 red test depends on: ALLOWED is built from
    # `sys.stdlib_module_names`, so a name leaving the stdlib leaves ALLOWED.
    assert packaging.ALLOWED == set(sys.stdlib_module_names) | {"body"}


def test_a_gain_with_no_audioop_keeps_the_voice_and_says_the_control_is_dead() -> None:
    """The 3.13 runtime path, driven with the loader stubbed out.

    UNTESTED ON A REAL 3.13 INTERPRETER (there is none on this box); what is
    tested is the branch the missing import takes. The rule it encodes: a robot
    whose volume control died must keep talking AT FULL SCALE and must say on
    `/status` that the control is gone. A robot that went mute, or one whose
    slider silently did nothing, are both worse than the fault being loud.
    """

    def gone():
        raise audiomod.AudioUnavailable("audioop is not importable (3.13)")

    gain = audiomod.Gain(10, loader=gone)
    assert gain.level == 10, "the level is still recorded and still reported"
    assert gain.detail()["available"] is False
    assert "3.13" in gain.detail()["unavailable_reason"]
    pcm = _tone_pcm(64)
    assert gain.apply(pcm) == pcm, "full scale, not silence"


def test_full_scale_is_byte_identical_and_no_level_can_overflow() -> None:
    """Two bounds, both structural.

    Level 100 must be the same bytes a body with no gain at all would have
    produced, so nothing about this part can change how the robot sounds until
    somebody moves the slider. And `set_level` clamps to 0-100, so `_factor`
    can never exceed 1.0 -- which is what makes `audioop.mul`'s overflow
    behaviour something this code never has to reason about. (It saturates
    rather than wrapping; checked here so the claim is not folklore.)
    """
    gain = audiomod.Gain(100)
    extremes = array_module.array("h", [32767, -32768, 0, 1, -1]).tobytes()
    assert gain.apply(extremes) is extremes
    assert gain.factor == 1.0

    for asked, got in ((-5, 0), (0, 0), (250, 100), ("loud", 100), (None, 100)):
        assert gain.set_level(asked) == got, asked
        assert gain.factor <= 1.0

    gain.set_level(100)
    assert audiomod.load_audioop().mul(extremes, 2, 2.0) == array_module.array(
        "h", [32767, -32768, 0, 2, -2]
    ).tobytes(), "audioop.mul saturates; it does not wrap"

    gain.set_level(0)
    assert gain.apply(extremes) == b"\x00" * len(extremes)


def test_the_gain_returns_exactly_as_many_samples_as_it_was_given() -> None:
    """The count invariant, asserted directly and at every level.

    The orthogonality test catches a sample-dropping gain too, but only after
    driving a whole reply; this is the same property in one line, so the reason
    the reply test passes is visible without reading it. MEASURED here as the
    mutation that breaks it: a `Gain.apply` that drops one sample in ten turns
    the orthogonality run's 61 440 bytes into a different number, and both
    checks fail.
    """
    block = _tone_pcm(audiomod.BLOCKSIZE)
    for level in range(0, 101, 5):
        gain = audiomod.Gain(level)
        out = gain.apply(block)
        assert len(out) == len(block), level
        assert len(out) % 2 == 0


def test_the_sfx_banks_carry_balance_and_the_level_reaches_them_once() -> None:
    """Contract 4.14's last paragraph, asserted on both halves.

    The old app reads its scales at module import, so changing one needs a
    subprocess restart. Here they are runtime settings -- and they are BALANCE,
    never a second copy of the level: a beep follows the console slider because
    it goes through the same speaker buffer and therefore the same one gain.
    """
    service = make_service()
    attach_output(service)
    service.speaker.prefill_samples = 0
    service.speaker._priming = False
    clip = service.banks.pick("ack", 0)
    assert clip

    service.state.beeps_enabled = True
    service.handle({"type": "sfx", "bank": "ack", "cue": 0})
    for thread in list(service._threads):
        thread.join(timeout=2.0)
    at_full = service.backend_fake.play(audiomod.BLOCKSIZE, 1.0)

    frames.apply(service.state, {"type": "volume", "ts": TS_FOR_VOLUME, "level": 25})
    service.handle({"type": "volume", "ts": TS_FOR_VOLUME, "level": 25})
    at_quarter = service.backend_fake.play(audiomod.BLOCKSIZE, 1.0)

    assert _peak_of(at_full) > 0
    assert _peak_of(at_quarter) * 4 == pytest.approx(_peak_of(at_full), rel=0.15)
    # The banks themselves were NOT re-rendered by the level change: that is
    # the double-application the one-multiplication rule forbids.
    assert service.banks.renders == 0
    assert service.banks.scales() == {"beep": 1.0, "chirp": 1.0, "thinking": 1.0}


def test_the_sfx_balance_is_a_runtime_setting_and_needs_no_restart() -> None:
    """The half the old app could not do (`filler_sounds.py:40-43`).

    A setting that needs a subprocess restart is a setting nobody changes, and
    that is the whole reason the scales were made constructor arguments in Part
    A. `set_scales` finishes it: the banks re-render in place, quieter, with no
    device and no process boundary involved.
    """
    banks = sfxmod.SfxBanks(audiomod.SPEAKER_RATE)
    before = _peak_of(banks.pick("thinking", 0))
    assert before > 0
    assert banks.set_scales(thinking=0.25)["thinking"] == 0.25
    assert banks.renders == 1
    after = _peak_of(banks.pick("thinking", 0))
    assert after * 4 == pytest.approx(before, rel=0.1)
    # Idempotent: the same balance re-pushed does not churn the clips.
    banks.set_scales(thinking=0.25)
    assert banks.renders == 1
    # Bounded: a scale cannot be raised into a square wave at full scale.
    assert banks.set_scales(beep=99.0)["beep"] == 4.0
    assert banks.set_scales(beep="loud")["beep"] == 4.0


def test_the_level_survives_on_status_for_the_first_audio_window() -> None:
    """What the orchestrator's window reads to know the volume works.

    The window is bounded and cannot iterate, so the four numbers that answer
    "did it take" are on one surface: the level the body is at, the factor it
    is multiplying by, how many changes it has applied this process, and
    whether `audioop` is there at all.
    """
    service = make_service()
    detail = service.snapshot()["gain"]
    assert detail == {
        "level": 100,
        "factor": 1.0,
        "changes": 0,
        "available": True,
        "unavailable_reason": None,
    }
    frames.apply(service.state, {"type": "volume", "ts": TS_FOR_VOLUME, "level": 55})
    service.handle({"type": "volume", "ts": TS_FOR_VOLUME, "level": 55})
    detail = service.snapshot()["gain"]
    assert (detail["level"], detail["factor"], detail["changes"]) == (55, 0.55, 1)
    assert service.snapshot()["sfx"]["balance"] == {
        "beep": 1.0, "chirp": 1.0, "thinking": 1.0
    }


# ===========================================================================
# The orphaned run (task 39 item 2): a run whose brain went away
# ===========================================================================

#: The shape measured on the robot, twice, on 2026-09-15 -- `/status` under
#: `audio_detail.run`. `started: false` is the diagnostic half: the reply's
#: text began (that is what attached the socket) and its audio never did.
ORPHAN = {"started": False, "ended": False, "cancelled": False}


def delta(run_id: str) -> dict:
    return {"type": "assistant_delta", "run_id": run_id, "text": "Hello"}


def orphan_service():
    """A service holding exactly the run the robot held: attached, unstarted."""
    service = make_service()
    attach_socket(service, FakeSocket())
    service.handle(delta("r494207016e19"))
    run = service._current_run()
    assert run is not None and run.run_id == "r494207016e19"
    assert {k: getattr(run, k) for k in ORPHAN} == ORPHAN
    return service, run


def test_the_orphaned_run_is_seen_to_block_every_later_reply() -> None:
    """SEEN TO FAIL FIRST, because this is the fault and not the fix.

    `ended` is set by exactly one thing, `audio.end`. The brain that owed that
    frame restarted at 19:59:12.569Z with run `r494207016e19` in flight, and
    `_on_assistant_delta` refuses to attach while a run is neither ended nor
    cancelled -- so every later reply was `driven: false` on its `turn_marks`
    row and `speech_outcome: silent`, and the shell was mute until the app
    restarted. This test is that state, reproduced.
    """
    service, run = orphan_service()
    for i in range(5):
        service.handle(delta(f"r_later_{i}"))
        assert service._current_run() is run, (
            "the orphan is still holding the slot; no later reply can attach"
        )
    driven = [f for f in service.voice._ws.text if f.get("type") == "tts"]
    assert len(driven) == 1, "one attach in the whole process, and it was the orphan"


def test_the_run_is_cleared_on_the_links_reconnect_and_the_next_delta_attaches() -> None:
    """The brief's first condition. The 1012 close and the new hello are the
    event; `on_connect` fires once per accepted socket, before any frame of
    that session is applied, so the slot is free before the new brain's first
    `assistant_delta` arrives."""
    service, run = orphan_service()
    assert service.on_brain_reconnect(connects=2, reconnects=1) is True
    assert run.cancelled is True
    assert service.orphans_cleared == 1
    assert service.last_orphan["run_id"] == "r494207016e19"
    assert service.last_orphan["why"] == "brain link reconnected"

    service.handle(delta("r_after_the_restart"))
    fresh = service._current_run()
    assert fresh is not run and fresh.run_id == "r_after_the_restart"
    driven = [f for f in service.voice._ws.text if f.get("type") == "tts"]
    assert len(driven) == 2, "the new reply attached driven, which is the fix"


def test_a_reconnect_with_nothing_in_flight_clears_nothing() -> None:
    """The first connect of every process takes this path, which is why the
    hook needs no "is it a reconnect" branch of its own."""
    service = make_service()
    attach_socket(service, FakeSocket())
    assert service.on_brain_reconnect(connects=1, reconnects=0) is False
    assert service.orphans_cleared == 0

    # And a run that has already ended is not an orphan: `_on_assistant_delta`
    # attaches straight over it, so there is nothing to release.
    service.handle(delta("r_done"))
    service._on_audio_start({"sample_rate": 24000})
    service._on_audio_end()
    assert service.on_brain_reconnect(connects=3, reconnects=2) is False
    assert service.orphans_cleared == 0


def test_the_reconnect_clearing_moves_the_epoch_and_empties_the_speaker() -> None:
    """Why the clearing is `_cancel_run` and not `self._run = None`.

    Setting the slot to None would unblock the attach and leave three things
    wrong: PCM already in flight for the dead run would keep reaching the
    speaker, whatever of the dead reply is queued would play over the next
    one, and the brain would never be told the reply did not finish.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.handle(delta("r_in_flight"))
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4800))
    assert service.speaker.buffered_samples > 0
    epoch = service._epoch

    service.on_brain_reconnect(connects=2, reconnects=1)
    assert service._epoch > epoch, "stale PCM would still be written"
    assert service.speaker.buffered_samples == 0, "the dead reply would play on"
    states = [f["state"] for f in service.sent if f.get("type") == "playback"]
    assert states[-1] == "cancelled", "the brain was never told"
    # NO `chat.abort`: contract 3.2 names a reason to the brain that OWNS the
    # run, and that brain is gone. The socket that just came up has never
    # heard of this run_id.
    assert not [f for f in service.sent if f.get("type") == "chat.abort"]


def test_an_unstarted_run_with_no_frames_stops_blocking_after_the_bound() -> None:
    """The brief's second condition: a brain that dies WITHOUT a clean close
    leaves no reconnect event to hang the fix on, so there is a bound too."""
    service, run = orphan_service()
    clock = service.clock_fake

    clock.advance(audiomod.UNSTARTED_RUN_DEADLINE_S - 0.5)
    service._tick_playback()
    assert service._current_run() is run and not run.cancelled, (
        "a slow first clause must not be cut off early"
    )

    clock.advance(1.0)
    service._tick_playback()
    assert run.cancelled is True
    assert service.orphans_cleared == 1
    assert service.last_orphan["why"] == "no audio within the unstarted bound"

    service.handle(delta("r_after_the_bound"))
    assert service._current_run().run_id == "r_after_the_bound"


def test_the_bound_outlasts_the_slowest_first_audio_anyone_has_measured() -> None:
    """The number, argued against the measurements rather than chosen.

    From `begin_speech` (the first `assistant_delta`) to the first audio there
    are two measured terms: the gateway's clause-boundary hold, capped at
    4.0 s and MEASURED AT ITS CAP (results 39, `decode_pacing` `hold_release:
    "cap"`, `hold_s` 4.001, on the reply that went silent); and the TTS
    engine's first chunk, `t_first_chunk_ms` 597.012 / 594.146 / 575.385 /
    599.447 across the four Part F.2 `tts_trace` rows. So ~4.6 s is the
    slowest path anybody has measured, and the bound is more than 3x it.

    The floor is argued from this module's own table too: `END_IDLE_GRACE_S`
    is 10 s for a run that HAS started and then went quiet, and a run that
    has not started is not more urgent than one that stalled mid-reply.
    """
    gateway_hold_cap_s = 4.001
    slowest_first_chunk_s = max(0.597012, 0.594146, 0.575385, 0.599447)
    slowest_measured = gateway_hold_cap_s + slowest_first_chunk_s
    assert slowest_measured < 5.0
    assert audiomod.UNSTARTED_RUN_DEADLINE_S >= 3.0 * slowest_measured
    assert audiomod.UNSTARTED_RUN_DEADLINE_S >= audiomod.END_IDLE_GRACE_S


def test_a_run_that_is_merely_slow_to_start_is_not_an_orphan() -> None:
    """SEEN TO FAIL on a bound chosen from the happy path. At 4.5 s -- inside
    the gateway's own measured cap -- the audio arrives and the reply speaks;
    a bound below the cap would have cancelled it."""
    service, run = orphan_service()
    clock = service.clock_fake
    clock.advance(4.6)
    service._tick_playback()
    assert not run.cancelled

    service._on_audio_start({"sample_rate": 24000})
    assert run.started is True
    clock.advance(30.0)
    service._tick_playback()
    assert not run.cancelled, (
        "once started, the run is the END_IDLE_GRACE_S backstop's, not this one"
    )
    assert service.orphans_cleared == 0


def test_the_check_is_before_the_unstarted_guard_or_it_would_never_run() -> None:
    """The placement is the whole trick, so it is asserted rather than
    commented: `_tick_playback` returns early on `not run.started`, and an
    unstarted run is precisely what is being caught."""
    import ast
    import inspect

    src = inspect.getsource(audiomod.AudioService._tick_playback)
    tree = ast.parse(src.lstrip())
    body = tree.body[0].body
    text = [ast.unparse(node) for node in body]
    deadline = next(
        i for i, t in enumerate(text) if "UNSTARTED_RUN_DEADLINE_S" in t
    )
    guard = next(
        i for i, t in enumerate(text)
        if t.startswith("if not run.started or run.cancelled")
    )
    assert deadline < guard


def test_the_status_carries_the_two_numbers_a_window_reads() -> None:
    """`orphans_cleared` rising with replies speaking means the clearing is
    working; rising with replies silent means something else is wrong. Zero is
    a real reading and it is the healthy one."""
    service, run = orphan_service()
    snap = service.snapshot()
    assert snap["orphans_cleared"] == 0 and snap["last_orphan"] is None
    assert snap["unstarted_run_deadline_s"] == audiomod.UNSTARTED_RUN_DEADLINE_S
    assert snap["run"]["attached_for_s"] == 0.0

    service.clock_fake.advance(20.0)
    service._tick_playback()
    snap = service.snapshot()
    assert snap["orphans_cleared"] == 1
    assert snap["last_orphan"]["started"] is False
    assert snap["last_orphan"]["waited_s"] == 20.0


# ===========================================================================
# S. The filler flush, the audio-anchored emotion queue and the first-speech
#    stamp -- task 40, the shell half
# ===========================================================================
#
# THE RULE THIS SECTION IS WRITTEN UNDER. Three false conclusions were
# published on this project on 2026-09-18 by arranging an input so the effect
# could not appear. So every "it drops everything" / "it never fires" check
# below is PAIRED, in the same test, with the case that SHOULD fire: a queue
# that drops everything unconditionally, or a drain that never runs at all,
# would pass the negative half and fail the positive one.


class FakeManager:
    """`MovementManager`'s two emotion methods and nothing else."""

    def __init__(self) -> None:
        self.bumps: list[tuple[str, float, bool]] = []
        self.clears = 0

    def queue_emotion(
        self, tag: str, intensity: float, *, facing: bool = True,
    ) -> None:
        # `facing` MIRRORS the real `MovementManager.queue_emotion` (body
        # 0.8.10, brief 156(b)); a double missing a keyword the writer gained
        # raises TypeError in tests the change never touched.
        self.bumps.append((tag, intensity, facing))

    def queue_emotion_clear(self) -> None:
        self.clears += 1


def anchored_service(run_id: str = "r1", *, stream_samples: int = 24_000 * 8):
    """A started run with `stream_samples` of audio written, and a position
    the test drives by hand through `speaker.samples_out`.

    `_latency = 0.0` with no `note_block` puts `DevicePosition` on its
    `latency` source, where `played = handed_to_device` exactly -- which is
    what makes `samples_out` the test's position dial.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech(run_id)
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(stream_samples))
    service.backend = service.backend_fake
    service.backend_fake._latency = 0.0
    service.speaker.samples_out = 0
    return service


def at_stream_sample(service, stream_samples: int) -> None:
    """Put the device at `stream_samples` of THIS stream, in the stream's rate.

    The inverse of `played_stream_samples`' one conversion: the device axis is
    16 kHz and the stream's is 24 kHz.
    """
    run = service._current_run()
    device = stream_samples * service.cfg.speaker_rate // run.src_rate
    service.speaker.samples_out = run.origin_sample + device


def test_an_anchor_of_zero_waits_for_the_first_sample_to_reach_the_device() -> None:
    """Anchor 0 is the head of the stream, and the head of the stream has not
    been HEARD while the device is still at `origin_sample`.

    This is the difference the whole feature exists for: applying on arrival
    is applying while the audio is still in a buffer up to three seconds deep.
    """
    service = anchored_service()
    fired: list[str] = []
    assert service.queue_anchored("r1", 0, lambda: fired.append("zero")) is True

    # Nothing has left the device yet.
    service._tick_playback()
    assert fired == [], "an anchor of 0 fired before any sample reached the device"

    # One sample out, and it fires.
    at_stream_sample(service, 2)
    service._tick_playback()
    assert fired == ["zero"]
    assert service.emotes_fired == 1


def test_an_anchor_fires_within_one_tick_of_the_position_and_not_before() -> None:
    """`samples_played >= N`, on the axis contract 3.8 already reports."""
    service = anchored_service()
    fired: list[str] = []
    service.queue_anchored("r1", 12_000, lambda: fired.append("half"))

    at_stream_sample(service, 11_998)
    service._tick_playback()
    assert fired == [], "the anchor fired before the position reached it"

    at_stream_sample(service, 12_000)
    service._tick_playback()
    assert fired == ["half"]


def test_an_anchor_already_passed_fires_on_the_next_tick() -> None:
    """Never worse than today: a late frame is applied, not lost."""
    service = anchored_service()
    at_stream_sample(service, 48_000)
    fired: list[str] = []
    service.queue_anchored("r1", 1_000, lambda: fired.append("late"))
    service._tick_playback()
    assert fired == ["late"]


def test_a_barge_drops_the_queue_past_the_cut_and_keeps_the_one_before_it() -> None:
    """THE TRAP, and its paired must-fire half.

    On `_cancel_run` the position is clamped and stops advancing, so an emote
    anchored past the cut would wait for a number that can never arrive. And
    while filler is unflushed the shared FIFO keeps the device position
    moving, so it could instead fire against somebody else's audio.

    The negative half alone is passed by a queue that drops everything always;
    the emote at 1 s firing at 2 s is what says the queue was ever alive.
    """
    service = anchored_service()
    fired: list[str] = []
    service.queue_anchored("r1", 24_000, lambda: fired.append("at_1s"))
    service.queue_anchored("r1", 120_000, lambda: fired.append("at_5s"))
    assert service.emotes_queued == 2

    # 2 s in: the first anchor is behind the device, the second is not.
    at_stream_sample(service, 48_000)
    service._tick_playback()
    assert fired == ["at_1s"], "the anchor before the cut never fired"

    service._on_text(json.dumps({"type": "barge_in"}).encode())

    run = service._current_run()
    assert run.cancelled
    assert run.anchored == []
    assert service.emotes_dropped == 1
    assert service.last_emote_drop["why"] == "cancelled"

    # And no position, however far past the anchor, brings it back.
    service.speaker.samples_out = 10_000_000
    for _ in range(5):
        service._tick_playback()
    assert fired == ["at_1s"]


def test_an_anchor_at_the_replys_end_fires_when_it_drains_and_one_past_it_is_dropped() -> None:
    """BRIEF 662b, body 0.8.31. Ryan, 2026-11-28: the trailing
    `[EMOTION:happy]` "never acted". Live: run `r85b7305b65c0` anchored it at
    354,960 samples, the reply's whole length, and the drain was declared
    with the position short of that by the device latency, so the end-drop
    threw it away. Paired: the one at the end FIRES, and the one past
    everything received is dropped and counted.
    """
    length = 24_000
    service = anchored_service(stream_samples=length)
    fired: list[str] = []
    service.queue_anchored("r1", length, lambda: fired.append("at_end"))
    service.queue_anchored("r1", length + 2_400, lambda: fired.append("past"))
    service._on_audio_end()
    service.speaker.pull(16_000)
    assert service.speaker.buffered_samples == 0
    # The device is still inside its latency: 60 ms short of the last sample.
    at_stream_sample(service, length - 1_440)
    service._tick_playback()
    assert fired == ["at_end"], "the anchor at the reply's last sample was dropped"
    assert service.emotes_dropped == 1
    assert service.last_emote_drop["why"] == "past_end"
    assert service.emotes_fired == 1


def _level_trace(t0: float, *, rise_at_ms: float | None, quiet_db: float = -60.0,
                 loud_db: float = -35.0) -> list[tuple[float, float]]:
    """A synthetic `(adc_time, level_db)` trace, one block every 32 ms, from
    400 ms before `t0` to 2.5 s after; loud from `rise_at_ms` on."""
    trace = []
    step = 0.032
    at = t0 - 0.4
    while at < t0 + 2.5:
        loud = rise_at_ms is not None and at >= t0 + rise_at_ms / 1000.0
        trace.append((at, loud_db if loud else quiet_db))
        at += step
    return trace


def test_first_in_room_is_the_mics_first_10_db_rise_after_the_first_sample() -> None:
    """BRIEF 662b: the rise is found on a synthetic level trace, block-quantised,
    against the 200 ms before the first speech sample's DAC time."""
    t0 = 1000.0
    ms, why = audiomod.first_rise(_level_trace(t0, rise_at_ms=150.0), t0)
    assert why == "rise"
    # The first block at or after 150 ms: blocks fall on t0 - 0.4 + k * 0.032.
    assert 150.0 <= ms < 150.0 + 32.0
    # A rise of 9 dB is not one.
    small = _level_trace(t0, rise_at_ms=150.0, loud_db=-51.0)
    assert audiomod.first_rise(small, t0, final=True) == (None, "no_rise")


def test_first_in_room_is_null_when_the_trace_never_rises() -> None:
    """Null and the reason, never a guess: no rise, no baseline, no clock,
    and `pending` while the capture has not reached the window's end."""
    t0 = 1000.0
    flat = _level_trace(t0, rise_at_ms=None)
    assert audiomod.first_rise(flat, t0) == (None, "no_rise")
    after_only = [(at, db) for at, db in flat if at >= t0]
    assert audiomod.first_rise(after_only, t0) == (None, "no_baseline")
    assert audiomod.first_rise(flat, None) == (None, "no_clock")
    early = [(at, db) for at, db in flat if at < t0 + 0.5]
    assert audiomod.first_rise(early, t0) == (None, "pending")
    assert audiomod.first_rise(early, t0, final=True) == (None, "no_rise")


def test_the_speaker_report_carries_first_in_room() -> None:
    """The service end to end: levels on the ADC clock, the first speech
    sample on the DAC clock, one number on the reply's `speaker_report`."""
    service = anchored_service(stream_samples=24_000)
    run = service._current_run()
    service.speaker.first_speech_out = run.origin_sample
    service.position.note_block(500.0, run.origin_sample, 512)
    quiet, loud = b"\x10\x00" * 512, b"\x00\x20" * 512
    at = 500.0 - 0.4
    while at < 500.0 + 2.5:
        service._on_capture(loud if at >= 500.2 else quiet, at)
        at += 0.032
    service._emit_speaker_report(run, "drained")
    reports = [f for f in service.sent if f.get("type") == "speaker_report"]
    assert reports and 200.0 <= reports[-1]["first_in_room_ms"] < 232.0


def test_an_absent_or_null_anchor_is_applied_immediately() -> None:
    """Old-brain interop: a brain that has never heard of `anchor_samples`
    keeps today's behaviour, and so does a brain that sends it as null."""
    from body.motion.consumer import MotionFrames
    from body.shell.app import route_emotion_anchor

    service = anchored_service()
    manager = FakeManager()
    motion = MotionFrames(manager=manager)

    def route(frame: dict, *, audio=service) -> bool:
        return route_emotion_anchor(frame, audio=audio, motion_frames=motion)

    base = {"type": "emotion", "tag": "happy", "intensity": 0.5, "run_id": "r1"}
    assert route(dict(base)) is False, "a frame with no anchor was taken by the queue"
    assert route({**base, "anchor_samples": None}) is False
    assert route({**base, "run_id": "someone-elses-run", "anchor_samples": 100}) is False
    assert route({**base, "anchor_samples": 100}, audio=None) is False
    assert route({**base, "anchor_samples": "not a number"}) is False
    assert service.emotes_queued == 0

    # THE PAIRED MUST-TAKE. A router that returned False for everything would
    # pass every line above.
    assert route({**base, "anchor_samples": 100}) is True
    assert service.emotes_queued == 1

    # And False means the caller applies now -- which is what the shell does.
    motion.handle(dict(base))
    assert [tag for tag, *_ in manager.bumps] == ["happy"]


def test_a_run_that_has_ended_takes_no_anchor() -> None:
    """Fallback by construction: nothing may be queued onto a run whose
    position will not advance again."""
    service = anchored_service()
    service._on_audio_end()
    assert service.queue_anchored("r1", 100, lambda: None) is False
    assert service.emotes_queued == 0


def test_the_run_start_flush_drops_queued_filler_and_never_queued_speech() -> None:
    """The user's felt 2.5 s: speech queued behind up to 3.0 s of blips.

    The old app flushed on the thinking loop's running->stopped transition and
    could only do it because filler and speech were mutually exclusive there
    (`docs/rules/body-audio.md` section 14). This flush needs no such proof:
    the FIFO carries which chunks are speech, and speech is never dropped.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r1")
    service.speaker.write(silence(32_000))  # 2.0 s of filler
    assert service.speaker.buffered_samples == 32_000

    service._on_audio_start({"sample_rate": 24000})
    assert service.speaker.buffered_samples == 0, "speech is still queued behind the filler"
    assert service.filler_flushes == 1
    assert service.filler_samples_flushed == 32_000

    # THE PAIRED MUST-KEEP, in the same FIFO: a flush that dropped everything
    # would pass the line above and eat the reply.
    service.speaker.write(silence(1_600), speech=True)
    service.speaker.write(silence(8_000))
    assert service.speaker.drop_filler() == 8_000
    assert service.speaker.buffered_samples == 1_600


def test_a_one_shot_cue_survives_the_run_start_flush_and_the_loop_does_not() -> None:
    """THE PRE-SPEECH DELETION, and the ordering that makes it the common case.

    A tool cue reaches `_on_sfx` and is written as FILLER, because `write`'s
    `speech` defaults False and that default is right (a new call site that
    forgets the flag should be flushable). The model, though, usually calls
    its tool BEFORE it speaks: the cue is queued, `audio.start` arrives, and
    `_flush_filler` deletes it -- deterministically, every time, with the
    `sfx_played` counter already incremented. Zero such journal lines since
    2026-09-22 says the ordering has not happened yet, not that it is safe.

    `speech=True` is the wrong lever: that flag means the reply's own audio,
    it is what the first-speech stamp is taken on, and a cue wearing it would
    stamp `first_speech_out` on a beep. So a one-shot cue is its own third
    category -- kept by the flush, still not speech.

    The LOOP must still be flushed by the same call, and it is: that flush is
    what stops the thinking blips running under the reply.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r1")
    service.speaker.write(silence(16_000))  # the thinking loop's blips
    service.speaker.write(silence(8_000), cue=True)  # the tool cue, 0.5 s

    service._on_audio_start({"sample_rate": 24000})

    assert service.filler_samples_flushed == 16_000, "the loop was not flushed"
    assert service.speaker.buffered_samples == 8_000, (
        "the tool cue was deleted before it could play"
    )
    # A first-speech stamp on a beep would make the instrument read the cue as
    # the reply, so the cue stays out of the one flag that means speech.
    service.speaker.pull(8_000)
    assert service.speaker.first_speech_out is None

    # THE PAIRED MUST-DROP: a barge clears everything, cue included. `clear`
    # is the interrupt; `drop_filler` is the tidy-up, and only one of them is
    # allowed to eat a queued cue.
    service.speaker.write(silence(8_000), cue=True)
    service.speaker.clear()
    assert service.speaker.buffered_samples == 0


def test_the_tool_cue_written_by_on_sfx_is_the_kind_the_flush_keeps() -> None:
    """The same fact through the production entry point rather than `write`.

    A test that only drives `SpeakerBuffer.write(cue=True)` proves the FIFO
    can keep a cue, not that `_on_sfx` asks it to -- which is the half that
    was wrong.
    """
    service = make_service()
    attach_socket(service, FakeSocket())
    service.begin_speech("r1")
    service._on_sfx({"type": "sfx", "bank": "tool", "cue": 0})
    for thread in list(service._threads):
        thread.join(timeout=2.0)
    queued = service.speaker.buffered_samples
    assert queued > 0, "the cue never reached the speaker"

    service._on_audio_start({"sample_rate": 24000})
    assert service.speaker.buffered_samples == queued, (
        "the tool cue was flushed by the reply it was supposed to precede"
    )
    assert service.filler_samples_flushed == 0


def test_a_filler_stop_flushes_what_the_loop_left_queued() -> None:
    """`_on_sfx`'s stop branch: set the event AND drop the blips it queued."""
    service = make_service()
    stop = threading.Event()
    service._sfx_stop["thinking"] = stop
    service.speaker.write(silence(24_000))

    service._on_sfx({"type": "sfx", "bank": "thinking", "stop": True})
    assert stop.is_set()
    assert service.speaker.buffered_samples == 0
    assert service.filler_flushes == 1

    # THE PAIRED MUST-KEEP: a stop for a bank with no loop running flushes
    # nothing, because there is no running->stopped transition to flush on.
    service.speaker.write(silence(24_000))
    service._on_sfx({"type": "sfx", "bank": "ambient", "stop": True})
    assert service.speaker.buffered_samples == 24_000
    assert service.filler_flushes == 1


def test_the_first_speech_stamp_is_the_first_non_filler_sample() -> None:
    """The instrument. Today the quantity the user complains about -- how long
    the speech waited behind the blips -- is not measurable at all.

    1_000 filler samples then speech: the stamp is 1_000, not 0 and not 1_024.
    A stamp taken at the first sample of any kind would read 0 and a stamp
    taken at the first block boundary would read 1_024.
    """
    buf = audiomod.SpeakerBuffer(rate=16_000, prefill_ms=0.0)
    buf.arm_first_speech()
    buf.write(silence(1_000))
    buf.write(silence(512), speech=True)

    buf.pull(512)
    assert buf.first_speech_out is None, "a filler-only block stamped the speech"
    buf.pull(512)
    assert buf.first_speech_out == 1_000


def test_the_stamp_and_the_start_backlog_ride_the_playback_frame() -> None:
    """What the brain reads to write turn-end -> first-heard."""
    service = make_service()
    attach_socket(service, FakeSocket())
    attach_output(service)
    service.begin_speech("r1")
    service.speaker.write(silence(16_000))  # 1.0 s of blips, still queued
    service._on_audio_start({"sample_rate": 24000})

    start = [f for f in service.sent if f.get("state") == "start"][0]
    assert start["buffered_samples_at_start"] == 16_000
    assert start["device_rate"] == service.cfg.speaker_rate
    assert start["first_speech_sample"] is None

    feed_pcm(service, silence(24_000))
    for _ in range(4):
        service.backend_fake.play(512, 0.0)
    service.backend = service.backend_fake
    service.backend_fake._latency = 0.0
    service._emit_playback(service._current_run(), "position", force=True)
    last = [f for f in service.sent if f["type"] == "playback"][-1]
    assert last["first_speech_sample"] == 0, (
        "the run-start flush left blips in front of the reply"
    )


def test_the_counters_a_window_reads_are_on_the_status_surface() -> None:
    """ZERO IS A REAL READING on all of these, so the test drives each one off
    zero rather than asserting the shape of an empty surface."""
    # A SHORT reply on purpose: `SpeakerBuffer.write` blocks above the 3.0 s
    # high-water mark, and a test that queues eight seconds and then writes
    # again is a test that hangs rather than one that fails.
    service = anchored_service(stream_samples=24_000)
    snap = service.snapshot()
    assert snap["filler_flushes"] == 0
    assert snap["speaker"]["filler_clears"] == 0, "an empty flush counted as a flush"
    assert snap["emotes"]["queued"] == 0

    service.queue_anchored("r1", 10, lambda: None)
    service.speaker.write(silence(8_000))
    service._flush_filler("a test")
    at_stream_sample(service, 24_000)
    service._tick_playback()

    snap = service.snapshot()
    assert snap["emotes"]["queued"] == 1
    assert snap["emotes"]["fired"] == 1
    assert snap["emotes"]["dropped"] == 0
    assert snap["emotes"]["pending"] == 0
    assert snap["emotes"]["accuracy_bound_s"] == pytest.approx(0.132)
    assert snap["filler_flushes"] == 1
    assert snap["filler_samples_flushed"] == 8_000
    assert snap["filler_flushed_s"] == 0.5
    assert snap["speaker"]["filler_clears"] == 1
    assert snap["run"]["buffered_at_start"] == 0


# ===========================================================================
# R. The mute cue -- body 0.8.6, Ryan's ruling: "the double tap action should
#    make a sound"
#
#    The sound is on the STATE CHANGE, not on the tap. The body never sees a
#    tap: it reports raw `touch` edges and the brain decides (section D's
#    `test_the_body_holds_no_mute_opinion_of_its_own`). So the trigger is the
#    `mute` frame arriving with a value different from the one this process
#    last observed -- which means a tap the brain did not act on stays silent,
#    and a console mute chirps too, because `frames.mute` carries neither a
#    source nor a `ts` and the body cannot tell the two apart. One mechanism,
#    one sound.
# ===========================================================================


def push_mute(service, state, muted: bool) -> None:
    """One `mute` frame through the PRODUCTION ORDERING, and nothing else.

    `link.py:305-307` is `frames.apply(self.state, frame)` and then, on the
    same thread, `self._on_frame(frame)` -> `app.py:_on_brain_frame` ->
    `audio.handle(frame)`. Both halves, in that order, because the whole
    design turns on `apply` having ALREADY overwritten `state.muted` by the
    time `handle` runs (`frames.py:764-765` assigns unconditionally). A test
    that called only `handle` would be testing a handler that still had the
    old value in reach, which is not the handler the robot runs.
    """
    frame = {"type": "mute", "muted": muted}
    assert frames.apply(state, frame) is True
    service.handle(frame)
    for thread in list(service._threads):
        thread.join(timeout=2.0)


def cued(service) -> int:
    return service.snapshot()["sfx"]["mute_cue"]["played"]


def _halves_hz(pcm: bytes, rate: int) -> tuple[float, float]:
    """The pitch of each half of a clip, by zero crossings. Two numbers.

    THE METHOD IS `tests/rules/test_body_sfx.py`'s `_measure`, deliberately
    the same one: that file already decides a bank's DIRECTION off the PCM
    this way, and a second method for the same question would be a second
    answer to defend. `sfx.py` renders with `math.sin` and nothing else, so a
    zero-crossing rate is reading enough to tell an octave apart without a
    DFT and without numpy (`body` is stdlib-only and so is this test).

    A half that contains the rendered silence reads LOW, because silence
    crosses nothing -- which is why this is only ever used to compare the two
    halves of one clip against each other and never as a frequency.
    """
    got = array_module.array("h")
    got.frombytes(pcm)
    half = len(got) // 2

    def zcr(seg) -> float:
        crossings = sum(
            1 for i in range(1, len(seg)) if (seg[i - 1] < 0) != (seg[i] < 0)
        )
        return crossings * rate / (2.0 * max(1, len(seg)))

    return zcr(got[:half]), zcr(got[half:])


# -- the two banks ----------------------------------------------------------


def test_the_two_directions_are_two_different_sounds() -> None:
    """Asserted on the RENDERED BYTES, not on the names.

    `tests/rules/test_body_sfx.py:518`'s discipline: two bank names prove a
    dict has two keys, and what Ryan asked for is two sounds. Descending for
    the mute and ascending for the unmute, which is the vocabulary `ack`
    (ascending, `sfx.py:_ack_bank`) and `clobber` (descending, "we cancelled
    what we were saying") already establish in this file.
    """
    banks = sfxmod.SfxBanks(16000)
    assert banks.has("mute_on")
    assert banks.has("mute_off")
    on_clips = banks.banks["mute_on"]
    off_clips = banks.banks["mute_off"]
    assert on_clips and off_clips
    assert on_clips != off_clips, "the two directions are one sound wearing two names"

    # The CONTOUR, off the samples. Ryan's words were "descending for mute,
    # ascending for unmute", so the direction is asserted on the rendered
    # tones and not on the constants that were meant to produce them.
    for name, clips in (("mute_on", on_clips), ("mute_off", off_clips)):
        for clip in clips:
            first, second = _halves_hz(clip, 16000)
            if name == "mute_on":
                assert second < first, f"{name} must fall: {first} -> {second}"
            else:
                assert second > first, f"{name} must rise: {first} -> {second}"


def test_the_cue_cannot_land_inside_the_reply_it_belongs_to() -> None:
    """The ack chirp's two bounds, applied to the two new banks.

    `sfx.py`'s `ACK_MAX_S` 0.25 s ("so it never overlaps with the actual TTS
    reply") and `ACK_PEAK` 0.18 ("below conversational TTS level ... so it
    reads as a UI sound rather than the robot trying to talk"). The cue is a
    UI sound by the same argument, so it takes the same two numbers -- and
    they are asserted here rather than written in a comment, which is the
    rule `test_the_ack_chirp_is_short_enough_never_to_overlap_a_reply`
    already applies to the ack.
    """
    banks = sfxmod.SfxBanks(16000)
    for name in ("mute_on", "mute_off"):
        for clip in banks.banks[name]:
            seconds = len(clip) / 2 / 16000
            assert seconds <= sfxmod.ACK_MAX_S, f"{name} is {seconds:.3f} s"
            peak = _peak_of(clip) / sfxmod.FULL_SCALE
            assert peak <= sfxmod.ACK_PEAK, f"{name} is louder than the ack chirp"
            assert peak == pytest.approx(sfxmod.MUTE_CUE_PEAK, abs=0.002)


def test_the_mute_cue_cannot_join_the_ack_banks_identity() -> None:
    """**THE COLLISION THE DESIGN DID NOT SEE, as a check.**

    `tests/rules/test_body_sfx.py:518` identifies the ack bank by SEARCHING
    every rendered bank for three properties -- peak 0.18 within 0.005,
    ascending in every clip, at most `ACK_MAX_S` -- and asserts that exactly
    ONE bank is all three, with its own docstring saying the near misses are
    "named so a future bank cannot quietly join them". An `mute_off` rendered
    at `ACK_PEAK` parity, ascending and under the bound, as this design first
    specified, IS all three, and that test went red.

    It was right to. The predicate is how this repo tells one sound from
    another off the PCM, so two banks satisfying it means two sounds a
    listener has no reliable way to tell apart -- and the ack chirp is sent
    on every admitted turn while the mute cue reports a state. So the peak
    moved to `MUTE_CUE_PEAK`, out of the ack's band in the same direction and
    by the same margin as `greeting`'s 0.16, and this asserts the separation
    from the mute cue's side rather than leaving it to the other file to
    notice again.
    """
    assert abs(sfxmod.MUTE_CUE_PEAK - sfxmod.ACK_PEAK) > 0.005, (
        "the mute cue is back inside the band the ack bank is identified by"
    )
    assert sfxmod.MUTE_CUE_PEAK < sfxmod.ACK_PEAK, "and quieter, not louder"


def test_the_banks_are_reproducible_like_every_other_bank() -> None:
    """Section 13's carried property, extended to the two new banks: the
    render is deterministic, so two boots make the same sound."""
    first = sfxmod.SfxBanks(16000)
    second = sfxmod.SfxBanks(16000)
    for name in ("mute_on", "mute_off"):
        assert first.banks[name] == second.banks[name], name


# -- the transition, and the boot ------------------------------------------


def test_a_mute_frame_that_changes_the_state_plays_one_cue() -> None:
    """The feature, through the real handler and the real frame.

    Two frames, two directions, two sounds -- and the clip that reaches the
    speaker is the one for the direction the state actually went.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    banks = service.banks

    push_mute(service, state, False)   # the first frame is an OBSERVATION
    assert cued(service) == 0
    assert service.speaker.samples_written == 0

    push_mute(service, state, True)
    assert cued(service) == 1
    assert service.speaker.buffered_samples > 0
    played = service.speaker.pull(service.speaker.buffered_samples)
    assert played.startswith(banks.banks["mute_on"][0][:64])

    push_mute(service, state, False)
    assert cued(service) == 2
    played = service.speaker.pull(service.speaker.buffered_samples)
    assert played.startswith(banks.banks["mute_off"][0][:64])


def test_the_first_mute_frame_after_a_boot_is_silent_either_way() -> None:
    """THE BOOT, and it is both values, not just the one planning named.

    `state.muted` is `False` at process start (`frames.py:664`), so a
    comparison against the STATE's default is silent on a first `muted=false`
    and chirps on a first `muted=true` -- a robot that boots into a muted
    brain announcing a mute nobody just performed. The rule is the stronger
    one: the first mute frame of a process is an observation, never a sound.
    """
    for first in (False, True):
        state = frames.BodyState()
        service = make_service(state=state)
        push_mute(service, state, first)
        assert cued(service) == 0, f"a boot into muted={first} made a sound"
        assert service.speaker.samples_written == 0
        # And the observation was RECORDED, so the next real change chirps.
        push_mute(service, state, not first)
        assert cued(service) == 1


def _false_init_naive(first_value: bool) -> int:
    """SEEN TO FAIL: the memory initialised `False` instead of `None`.

    One character of difference from the shipped shape, and it is the
    difference between a robot that boots quietly and one that announces a
    mute nobody performed.
    """
    last = False
    return 1 if first_value != last else 0


def test_the_false_initialised_memory_is_seen_to_fail_on_a_muted_boot() -> None:
    assert _false_init_naive(False) == 0, "both shapes agree on this half"
    assert _false_init_naive(True) == 1, (
        "the `False` memory is supposed to be wrong here; if it is not, this "
        "test has stopped testing anything"
    )
    # The shipped shape, same input, through the real handler.
    state = frames.BodyState()
    service = make_service(state=state)
    push_mute(service, state, True)
    assert cued(service) == 0


# -- THE LOAD-BEARING ONE: the reconnect re-push ---------------------------


def _arrival_naive(pushes: list[bool]) -> int:
    """SEEN TO FAIL: "a mute frame arrived, so make the sound".

    The shape anyone writes first, and the reason the re-push is the test
    that had to be red first. `ConvergeState.frames()` re-pushes absolute
    state on EVERY reconnect (`brain/body/server.py:199`), so this counts one
    cue per LAN flap.
    """
    return len(pushes)


def _ts_naive(pushes: list[bool], *, frames_sent: list[dict]) -> int:
    """SEEN TO FAIL the other way: "a frame whose `ts` I have not seen is new".

    `frames.mute` emits `{"type":"mute","muted":bool}` and NOTHING else
    (`brain/body/frames.py:105-107`), and `server.py` stamps no `ts` on the
    way out -- so `frame.get("ts")` is `None` on every mute frame the robot
    will ever receive. This implementation is quiet across the flaps by
    accident and then MISSES THE REAL CHANGE, which is the half that costs
    Ryan the feature.
    """
    seen: set = set()
    cues = 0
    for frame in frames_sent:
        ts = frame.get("ts")
        if ts not in seen:
            seen.add(ts)
            cues += 1
    return cues


def test_a_reconnect_re_push_is_silent_and_a_missed_change_is_not() -> None:
    """**THE HARD REQUIREMENT.** Both halves, and both naive shapes failing.

    HALF ONE. The body is up and holds `muted=true` because Ryan tapped the
    head and the brain toggled the one mute. The LAN flaps ten times. Each
    reconnect re-pushes absolute state (`brain/body/server.py:199-200`:
    `frames.mute(bool(store state.mute))`), which is BYTE-IDENTICAL to the
    frame that caused the change -- no `ts`, no source, nothing to tell them
    apart. The body must stay silent, because nothing changed.

    HALF TWO. The body is disconnected. While it is away the console unmutes,
    and the broadcast reaches nobody. On reconnect the re-push carries
    `muted=false` against a held `true`: the body must chirp exactly once,
    because the state genuinely changed and this re-push is the first the
    body hears of it. The same comparison answers both halves, which is why
    it is a comparison and not a connect counter.
    """
    state = frames.BodyState()
    service = make_service(state=state)

    push_mute(service, state, False)          # boot: the observation
    push_mute(service, state, True)           # the tap: one cue
    assert cued(service) == 1

    # HALF ONE: ten flaps, ten re-pushes of the value already held.
    sent = []
    for _ in range(10):
        sent.append({"type": "mute", "muted": True})
        push_mute(service, state, True)
    assert cued(service) == 1, "a re-push chirped; every LAN flap is now a beep"
    assert state.muted is True

    # Both naive shapes, on exactly these ten frames.
    assert _arrival_naive([True] * 10) == 10, (
        "the arrival-triggered shape is supposed to chirp ten times here"
    )
    assert _ts_naive([True] * 10, frames_sent=sent) == 1, (
        "the ts-triggered shape chirps once and then goes blind"
    )

    # HALF TWO: the change the body slept through.
    missed = [{"type": "mute", "muted": False}]
    push_mute(service, state, False)
    assert cued(service) == 2, (
        "the body missed the unmute while it was away and stayed silent on "
        "the re-push that told it"
    )
    assert state.muted is False
    # The ts shape is silent here -- `None` is already in its `seen` set --
    # which is the failure that costs the feature rather than the one that
    # costs the quiet.
    assert _ts_naive([False], frames_sent=sent + missed) == 1, (
        "ts-naive counted the ten flaps and the real change as one event"
    )


# -- the two gates ---------------------------------------------------------


def test_the_cue_is_gated_on_beeps_like_every_other_sound() -> None:
    """Contract 4.7 at the play site, which is where `_on_sfx` puts it too.

    The cue is the FIRST sound this body makes of its own volition -- every
    other clip is played because a brain `sfx` frame asked for it -- so the
    `beeps` knob is the only thing standing between it and a robot the
    console cannot silence. That makes this gate load-bearing rather than
    tidy.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    push_mute(service, state, False)

    state.beeps_enabled = False
    push_mute(service, state, True)
    assert cued(service) == 0
    assert service.speaker.samples_written == 0
    assert service.snapshot()["sfx"]["mute_cue"]["suppressed_beeps"] == 1

    state.beeps_enabled = True
    push_mute(service, state, False)
    assert cued(service) == 1


def test_a_reply_that_is_speaking_is_not_chirped_over() -> None:
    """The body-side twin of `tests/rules/test_body_sfx.py:604`.

    The brain suppresses the ack on `reply_was_audible` and that test records
    why it matters more here: "the shell's `_on_sfx` has NO equivalent: it
    writes the clip straight to the speaker. This is the only guard between a
    chirp and a reply the robot is saying out loud." The speaker does not
    mix and does not interrupt -- one serial FIFO -- so a cue written mid
    reply SPLICES into the sentence at whatever buffer boundary it lands on,
    which is an arbitrary point and likely mid-word. The predicate is the one
    the thinking loop already breaks on: `run.started and not run.ended`.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)

    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": 24000})
    run = service._current_run()
    assert run is not None and run.started and not run.ended

    push_mute(service, state, True)
    assert cued(service) == 0, "the cue spliced into a sentence"
    assert service.speaker.samples_written == 0
    #: BODY 0.8.7: DEFERRED, not suppressed. Ryan, 2026-10-01: "A double tap
    #: while speaking should play the tone after." The reason it cannot play NOW
    #: is unchanged -- one serial FIFO, no mixing -- so the guard above stays and
    #: what changed is that the tone is kept rather than dropped.
    snap = service.snapshot()["sfx"]["mute_cue"]
    assert snap["deferred"] == 1
    assert snap["pending"] is True, "the tone owed to the ear is not remembered"
    assert "suppressed_speaking" not in snap, (
        "the renamed counter is back; a 0 under the old name reads as 'no tap "
        "during a reply' when it means 'none deferred'")

    # The reply ends; the next real change is cued again.
    run.ended = True
    push_mute(service, state, False)
    assert cued(service) == 1


def test_the_memory_moves_even_when_the_cue_is_suppressed() -> None:
    """The bug this stops is the one that would have shipped.

    A memory updated only when a sound was MADE records "the last value I
    chirped", not "the last value I observed" -- so a change suppressed by
    beeps-off or by a speaking reply would leave the memory stale, and the
    next re-push of the value the body already holds would chirp. The memory
    is the body's record of what it has SEEN.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    push_mute(service, state, False)

    state.beeps_enabled = False
    push_mute(service, state, True)              # suppressed, not played
    assert cued(service) == 0
    state.beeps_enabled = True

    push_mute(service, state, True)              # the re-push of what is held
    assert cued(service) == 0, "the suppressed change left the memory behind"

    push_mute(service, state, False)             # a real change again
    assert cued(service) == 1


# -- the cue and the rest of the audio path --------------------------------


def test_a_muted_body_still_plays_the_cue() -> None:
    """Playback and the uplink share nothing the mute touches.

    `MuteGate.send` is the only thing in the module that puts bytes on the
    voice socket (`audio.py:1911-1915`, AST-enforced at one call site) and it
    drops PCM BEFORE `send_bytes`. Capture is not stopped and playback is a
    different object, a different thread and a different device. So the one
    assertion that matters is both halves at once: the clip reaches the
    speaker and nothing reaches the socket.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    sock = FakeSocket()
    attach_socket(service, sock)
    push_mute(service, state, False)

    push_mute(service, state, True)
    assert cued(service) == 1
    assert service.speaker.buffered_samples > 0, "a muted robot went silent on its own cue"

    for _ in range(20):
        service.gate.send(silence(512))
    assert sock.bytes_sent == 0
    assert service.gate.stats.dropped_muted == 20


def test_the_cue_is_the_kind_the_run_start_flush_keeps() -> None:
    """A one-shot cue, not filler and not speech -- `_on_sfx`'s third category.

    `cue=True` so `drop_filler` keeps it (a reply starting must not delete a
    cue that preceded it) and so no first-speech stamp is taken on a beep;
    still dropped by `clear()`, because a barge-in clears everything.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)
    push_mute(service, state, True)
    queued = service.speaker.buffered_samples
    assert queued > 0

    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": 24000})
    assert service.speaker.buffered_samples == queued, "the reply deleted the cue"
    assert service.filler_samples_flushed == 0
    service.speaker.pull(queued)
    assert service.speaker.first_speech_out is None, "a beep was stamped as the reply"

    service.speaker.write(silence(800), cue=True)
    service.speaker.clear()
    assert service.speaker.buffered_samples == 0


def test_the_cue_is_written_off_the_link_thread() -> None:
    """`handle` returns without touching the device.

    The frame handler runs on the one thread that reads the brain socket
    (`link.py:288-312`), and `speaker.write` blocks above the high-water mark.
    So the write goes through `_spawn` -- the module's only `threading.Thread`
    construction, which is itself AST-enforced -- exactly as `_on_sfx`'s
    one-shot does.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    push_mute(service, state, False)

    # Recorded at `_spawn` and not by looking for a live thread afterwards:
    # `_tracked` discards the thread the moment the target returns, so a clip
    # this short is usually gone before the assertion runs and the test would
    # pass or fail on scheduling. The route is the property; the thread is an
    # implementation of it.
    spawned: list[str] = []
    real_spawn = service._spawn
    service._spawn = lambda name, target: (spawned.append(name), real_spawn(name, target))[1]

    frame = {"type": "mute", "muted": True}
    frames.apply(state, frame)
    service.handle(frame)
    assert spawned == ["body-sfx"], "the cue was written on the link's own thread"

    for thread in list(service._threads):
        thread.join(timeout=2.0)
    assert cued(service) == 1
    assert service.speaker.samples_written > 0


def test_the_three_counters_are_on_the_status_surface() -> None:
    """ZERO IS A REAL READING, so this drives each one off zero.

    The counters are the only evidence the sound happened: the brain's ledger
    records the mute and the gesture, and nothing on the wire records the
    cue.
    """
    state = frames.BodyState()
    service = make_service(state=state)
    snap = service.snapshot()["sfx"]["mute_cue"]
    assert snap == {"played": 0, "deferred": 0, "deferred_cancelled": 0,
                    "pending": None, "heard": None, "suppressed_beeps": 0}

    push_mute(service, state, False)
    push_mute(service, state, True)
    state.beeps_enabled = False
    push_mute(service, state, False)
    state.beeps_enabled = True
    attach_socket(service, FakeSocket())
    service.begin_speech("r1")
    service._on_audio_start({"sample_rate": 24000})
    push_mute(service, state, True)

    assert service.snapshot()["sfx"]["mute_cue"] == {
        "played": 1,
        "deferred": 1,
        "deferred_cancelled": 0,
        #: THE TONE IS STILL OWED here: the reply has not drained, which is the
        #: whole of 0.8.7 -- `pending` is the ear's unpaid debt and `heard` is
        #: what it was last told.
        "pending": True,
        "heard": True,
        "suppressed_beeps": 1,
    }


def test_the_record_carries_WHAT_REACHED_THE_ROOM_in_samples_and_seconds() -> None:
    """TASK 134 ITEM 3, body 0.8.7, and results 118 8.5a is the reason.

    **The question "did the robot finish saying it" was answered from a DISCARD
    counter.** A reader took `cleared_samples` off the synthesis length and
    published 0.32 s as what "reached the room" for a reply that had played in
    full -- because `samples_out`, the only counter on this box that measures
    PLAYBACK (`audio.py:1037`, incremented in the device callback), was counted
    in the speaker's own snapshot and never put on the row. A high-water mark
    (`buffered_max`) is not a total and a discard counter is not a playback
    counter; a row with no column for a quantity cannot refute a witness who was
    in the room.

    SEEN RED FIRST: with the two fields absent from `frames.speaker_report` this
    test fails on `KeyError: 'samples_out'` at the first assertion, which is the
    state every row in the store is in today.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r_played")
    service._on_audio_start({"sample_rate": 24000})
    #: 49152 gateway samples at 24 kHz = 32768 on the device axis, which is
    #: EXACTLY 64 pulls of 512. A ragged number leaves a remainder that the next
    #: `pull` reads as a partial fill -- an underrun this test never meant to
    #: create -- and leaves samples in the buffer for a clear to take.
    feed_pcm(service, silence(49152))               # 32768 device samples
    for _ in range(64):                             # every sample, no remainder
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()

    record = _speaker_records(service)[0]
    assert record["samples_out"] == 32768
    #: SECONDS ON THE DEVICE AXIS, derived once in the frame builder rather than
    #: by each reader: 31744 / 16000, not the gateway's 24 kHz. That axis
    #: confusion is the trap `playback.first_speech_sample` carries and the
    #: reason `device_rate` is on this frame at all.
    assert record["device_rate"] == 16000
    assert record["played_s"] == pytest.approx(32768 / 16000, abs=1e-3)
    #: A DELTA, like every other count here. The lifetime counter is the same
    #: number on this fresh service, so the test drives a SECOND reply to prove
    #: the subtraction rather than asserting it on a coincidence.
    service.begin_speech("r_second")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4800))                # 3200 device samples
    for _ in range(6):
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()
    second = _speaker_records(service)[1]
    assert second["samples_out"] == 3072, (
        "the lifetime total is 35840 here; a row carrying it would say this "
        "reply played for twice as long as the whole session")


def test_an_abort_AFTER_the_audio_FINISHED_says_the_full_length_not_zero() -> None:
    """**THE UNTIDY FIXTURE, and it is the one results 118 8.5a got wrong.**

    A barge at the first word and an abort after the last one are the two cases
    this row has to tell apart, and `cleared_samples` reads 0 for BOTH: there was
    nothing left in the buffer to throw away either because it was all played or
    because it was never fed. The old row therefore said the same thing about a
    reply the listener heard in full and one they heard none of.

    Here the audio plays out completely and the abort arrives afterwards. The
    old row says `cleared_samples: 0`; the new one says 32768 samples and 2.048 s
    actually went to the device, which is the sentence Ryan's own ear would
    confirm.
    """
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r_late_abort")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(49152))               # 32768 device samples
    for _ in range(64):                             # every sample played, none left
        service.speaker.pull(512)
    #: DRIVEN BY THE REAL INBOUND FRAME, not by calling `_cancel_run` with a
    #: string: that method takes the live `SpeechRun`, and my first attempt
    #: passed the reason in its place. `barge_in` over the socket is also what
    #: the robot actually receives, so this exercises the path rather than the
    #: method.
    service._on_text(json.dumps({"type": "barge_in"}).encode())

    record = _speaker_records(service)[0]
    assert record["end_reason"] == "cancelled"
    assert record["cleared_samples"] == 0, (
        "nothing was left to clear -- which is exactly why this row used to be "
        "unreadable")
    assert record["samples_out"] == 32768
    assert record["played_s"] == pytest.approx(2.048, abs=1e-3)


def _speak_and_drain(service, clock, run_id: str, *, samples: int = 4096) -> None:
    """One whole reply, fed and played out to the speaker's own drain.

    The drain is where the deferred cue plays, so a test that only set
    `run.ended = True` would be asserting about the flag and not the sound.
    """
    service.begin_speech(run_id)
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(int(samples * 1.5)))   # 24k -> 16k device axis
    for _ in range(samples // 512):
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()


def test_a_tap_DURING_a_reply_plays_its_tone_AFTER_the_audio_drains() -> None:
    """TASK 134 ITEM 2, and Ryan's words are the whole specification.

    2026-10-01 (RYAN-DECISIONS 28): "A double tap while speaking should play the
    tone after." body 0.8.6 suppressed it -- the counter
    `mute_cue_suppressed_speaking` read 1 on the night of 2026-10-02 because he
    tapped during a reply and heard nothing (results 118 8.11).

    AFTER MEANS AFTER THE SOUND STOPPED, which is the speaker's own drain and
    not the brain's clause end: the brain can finish sending a reply seconds
    before the device finishes playing it, and a tone at the clause end would
    land in the middle of what the listener is still hearing.
    """
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(state=state, clock=clock)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)                 # the first observation
    assert cued(service) == 0

    service.begin_speech("r_tap")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(6144))                 # 4096 device samples
    push_mute(service, state, True)                  # he taps mid-reply
    assert cued(service) == 0, "the tone spliced into the sentence"
    assert service.snapshot()["sfx"]["mute_cue"]["deferred"] == 1

    for _ in range(8):                               # 8 * 512 = 4096, all of it
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()

    assert cued(service) == 1, "the deferred tone never arrived"
    snap = service.snapshot()["sfx"]["mute_cue"]
    assert snap["pending"] is None, "the pending value was read, not TAKEN"
    assert snap["heard"] is True


def test_TWO_toggles_in_one_reply_play_ONE_tone_the_final_states() -> None:
    """A state, not a queue of events. Two changes inside one reply owe the ear
    ONE sentence -- "you are muted now" -- and playing both would say it twice
    about a robot whose state moved once as far as the room is concerned."""
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(state=state, clock=clock)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)

    service.begin_speech("r_two")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(6144))
    push_mute(service, state, True)
    push_mute(service, state, False)
    push_mute(service, state, True)                  # three changes, one debt
    assert service.snapshot()["sfx"]["mute_cue"]["deferred"] == 3
    assert cued(service) == 0

    for _ in range(8):
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()
    assert cued(service) == 1, "one tone, not three"
    assert service.snapshot()["sfx"]["mute_cue"]["heard"] is True


def test_a_tap_AND_AN_UNTAP_in_one_reply_say_NOTHING_to_the_ear() -> None:
    """The state came back to the one the room already heard, so there is
    nothing to tell it -- and that is COUNTED rather than silent, because "the
    tone never came" and "there was nothing to say" are different faults."""
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(state=state, clock=clock)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)

    service.begin_speech("r_undo")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(6144))
    push_mute(service, state, True)
    push_mute(service, state, False)                 # tap, untap
    for _ in range(8):
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()

    assert cued(service) == 0, "a tone played for a state nothing changed"
    snap = service.snapshot()["sfx"]["mute_cue"]
    assert snap["deferred"] == 2
    assert snap["deferred_cancelled"] == 1
    assert snap["pending"] is None


def test_a_BARGE_also_pays_the_deferred_tone() -> None:
    """A barge is an end of audio too, and `speaker.clear()` has just emptied
    the buffer, so there is no sentence left to splice into. A tone owed to the
    ear is owed whichever way the reply finished."""
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(state=state, clock=clock)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)

    service.begin_speech("r_barge")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(6144))
    push_mute(service, state, True)
    assert cued(service) == 0
    service._on_text(json.dumps({"type": "barge_in"}).encode())

    assert cued(service) == 1, "the barge swallowed the tone the drain would pay"
    assert service.snapshot()["sfx"]["mute_cue"]["pending"] is None


def test_the_tone_is_NOT_deferred_past_the_reply_it_belongs_to() -> None:
    """The `_audio_run_id` rule: a per-turn value is TAKEN, not read. If the
    pending state survived its drain it would be consulted by the NEXT reply's
    drain and play a tone for a toggle two replies old -- which is exactly how
    the second-pass fields appeared on wake turns 36 minutes apart (108 B.7)."""
    clock = FakeClock()
    state = frames.BodyState()
    service = make_service(state=state, clock=clock)
    attach_socket(service, FakeSocket())
    push_mute(service, state, False)

    service.begin_speech("r_first")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(6144))
    push_mute(service, state, True)
    for _ in range(8):
        service.speaker.pull(512)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()
    assert cued(service) == 1

    _speak_and_drain(service, clock, "r_second")      # nothing tapped in it
    assert cued(service) == 1, "the next reply replayed the last one's tone"
    #: AND THE SECOND REPLY RESOLVED NOTHING, which is the assertion that
    #: discriminates. A pending value merely READ rather than TAKEN survives its
    #: drain, and the next reply's drain then compares it against `heard`, finds
    #: them equal and counts a CANCELLATION -- silent to the ear, so `cued` alone
    #: cannot see it. The audit found exactly that hole: the `heard` guard was
    #: masking the missing take.
    snap = service.snapshot()["sfx"]["mute_cue"]
    assert snap["pending"] is None, "the pending state outlived its reply"
    assert snap["deferred_cancelled"] == 0, (
        "the second reply resolved a debt that belonged to the first")
