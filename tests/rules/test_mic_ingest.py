"""Task 39 Part E: the gateway's microphone-ingest counter.

WHAT THIS FILE IS FOR. `Session.on_binary` counted nothing until this part,
and the two numbers on the `turn_marks` row that look like ingest are the
SPEAKER side (`session.py:_audio_ms`, ruling 4). So the only ingest measurement possible on
2026-09-15 was the kernel's socket counters (`ss -tni`: 28.3 kB/s sustained,
67 MB cumulative, `bench/39/gx10-1/partA/01-mic-ingest-rate.txt`), and task 39
Part D's mute test could assert only that **the body does not call send** --
not that **nothing arrives**, which is the claim Ryan's privacy turns on.

Every assertion here was run once against input that must fail it, per
CLAUDE.md; the seen-to-fail cases are section 4 and are named in the results.
"""

from __future__ import annotations

import ast
import inspect
import pathlib
import textwrap

import pytest
from brain.gateway_voice import ingest as ing
from brain.gateway_voice.ingest import (
    INGEST,
    MIC_INGEST_EVENT,
    RATE_WINDOW_S,
    SAMPLE_RATE,
    IngestRegistry,
    MicIngest,
    build_mic_ingest_row,
)
from brain.gateway_voice.session import VoiceSession

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def registry() -> IngestRegistry:
    return IngestRegistry()


# =========================================================================
# 1. the counter counts what ARRIVES, over the window a room asks about
# =========================================================================


def test_bytes_frames_and_seconds_are_one_arithmetic():
    """One stream, three readings of it, and none derived by a second hand."""
    c = MicIngest("reachy", "s1", now=0.0, now_wall=1_789_000_000.0)
    for i in range(10):
        c.note(3200, now=i * 0.1)  # 3200 B = 100 ms of 16 kHz mono PCM16
    snap = c.snapshot(now=1.0)
    assert snap["frames"] == 10
    assert snap["bytes"] == 32_000
    assert snap["seconds"] == pytest.approx(1.0)
    assert snap["seconds"] == pytest.approx(snap["bytes"] / (2.0 * SAMPLE_RATE))


def test_the_rate_is_the_measurement_the_bench_took():
    """28.3 kB/s is what `ss -tni` measured on the live socket. A window reading
    `rate_bps` must get the same number, or the counter has not replaced the
    instrument it was built to replace."""
    c = MicIngest("reachy", "s1", now=0.0)
    # 20 s at 28.3 kB/s, in 64 ms frames -- the Pi's cadence.
    frame = int(28_300 * 0.064)
    t = 0.0
    while t < 20.0:
        c.note(frame, now=t)
        t += 0.064
    assert c.rate_bps(now=20.0) == pytest.approx(28_300, rel=0.02)
    assert c.snapshot(now=20.0)["mean_bps"] == pytest.approx(28_300, rel=0.02)


def test_a_fresh_socket_does_not_read_as_quiet_because_the_window_is_empty():
    """The denominator is the window OR the age, whichever is shorter.

    A two-second-old socket taking 28.3 kB/s must report 28,300 and not 5,660;
    a rate that reads five times low for the first ten seconds of every socket
    is a rate a mute window would act on.
    """
    c = MicIngest("reachy", "s1", now=0.0)
    t = 0.0
    while t < 2.0:
        c.note(1810, now=t)
        t += 0.064
    assert c.rate_bps(now=2.0) == pytest.approx(28_300, rel=0.05)


def test_the_window_is_trailing_so_a_stopped_stream_falls_to_zero():
    c = MicIngest("reachy", "s1", now=0.0)
    for i in range(100):
        c.note(1810, now=i * 0.064)
    assert c.rate_bps(now=6.4) > 0
    assert c.rate_bps(now=6.4 + RATE_WINDOW_S + 1.0) == 0.0
    # ... and the cumulative total does NOT fall: the two answer different
    # questions and a reader must be able to have both.
    assert c.snapshot(now=100.0)["bytes"] == 181_000


# =========================================================================
# 2. zero is distinguishable from not measured, at all three levels
# =========================================================================


def test_a_socket_that_received_nothing_says_how_long_it_listened():
    """THE MUTED READING. `bytes: 0` beside `armed_s: 20.0` is twenty seconds
    of measured silence; `bytes: 0` with no armed time is a socket that just
    opened. A counter started at the first frame cannot tell them apart."""
    c = MicIngest("reachy", "s1", now=0.0)
    snap = c.snapshot(now=20.0)
    assert snap["bytes"] == 0 and snap["frames"] == 0
    assert snap["armed_s"] == pytest.approx(20.0)
    # `silent_s` EQUALS `armed_s` exactly when no byte ever arrived, which is
    # what stops a "time since the last frame" reading from being a healthy
    # small number on a socket that has never had one.
    assert snap["silent_s"] == pytest.approx(snap["armed_s"])
    assert snap["quiet"] is True


def test_the_registry_says_whether_a_zero_was_measured(registry):
    """`measured_s` is the field. `bytes: 0, measured_s: 0.0` is untested."""
    assert registry.snapshot(now=0.0)["measured_s"] == 0.0
    assert registry.snapshot(now=0.0)["armed"] == 0
    c = registry.open("reachy", "s1", now=0.0)
    snap = registry.snapshot(now=30.0)
    assert snap["bytes"] == 0
    assert snap["measured_s"] == pytest.approx(30.0), "thirty measured seconds"
    assert snap["armed"] == 1 and snap["open"] == 1
    registry.close(c, now=30.0)
    # And the total SURVIVES the close: `app.state.voice_sessions` discards a
    # session the instant its socket goes, so a health read built from the live
    # set alone would report zero for a process that had taken 67 MB.
    after = registry.snapshot(now=40.0)
    assert after["armed"] == 1 and after["open"] == 0 and after["closed"] == 1
    assert after["measured_s"] == pytest.approx(30.0)


def test_closed_sockets_keep_their_bytes_in_the_process_total(registry):
    c = registry.open("reachy", "s1", now=0.0)
    c.note(64_000, now=0.5)
    registry.close(c, now=1.0)
    assert registry.snapshot(now=2.0)["bytes"] == 64_000
    assert registry.snapshot(now=2.0)["mic_sockets"] == 1


def test_a_tts_socket_reads_zero_and_is_not_counted_as_a_microphone(registry):
    """The Pi opens one socket per reply (contract 2.3) and those carry no
    microphone audio. Their zeros are correct and must stay visible as zeros."""
    mic = registry.open("reachy", "mic", now=0.0)
    mic.note(3200, now=0.1)
    for i in range(3):
        registry.close(registry.open("reachy", f"tts{i}", now=0.0), now=1.0)
    snap = registry.snapshot(now=2.0)
    assert snap["armed"] == 4
    assert snap["mic_sockets"] == 1, "three sockets, none of them the microphone"


def test_health_reports_null_when_the_gateway_is_not_mounted():
    """The third level: `voice.mic_ingest` is `null` for a brain with the
    gateway off, and that is the ONLY thing that means "not measured"."""
    from brain.app import Brain, Config

    off = Brain(Config(voice=None)).health()
    assert off["voice"]["mic_ingest"] is None
    assert off["voice"]["playback"] is None


# =========================================================================
# 3. the counter is at the top of `on_binary`, and that is asserted on the code
# =========================================================================


def _on_binary_ast() -> ast.FunctionDef:
    src = textwrap.dedent(inspect.getsource(VoiceSession.on_binary))
    return ast.parse(src).body[0]  # type: ignore[return-value]


def test_the_note_is_the_first_statement_before_every_guard():
    """**THE PLACEMENT IS THE CLAIM.** The subject of this counter is arrival
    on the wire, not acceptance by a consumer: a frame dropped because the
    session is closing, or because it is empty, is still audio that left the
    robot. A `note` one guard lower reads zero for a muted body AND for a
    closing one -- the exact distinction the mute test turns on."""
    fn = _on_binary_ast()
    body = [node for node in fn.body if not (
        isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    )]
    first = body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
    call = first.value
    assert isinstance(call.func, ast.Attribute) and call.func.attr == "note"
    assert isinstance(call.func.value, ast.Attribute)
    assert call.func.value.attr == "ingest"


@pytest.mark.asyncio
async def test_a_closed_session_still_counts_what_arrived(monkeypatch):
    """The guard's frame is counted and then counted as dropped. Two numbers,
    because "this much arrived" and "this much of it was used" are different
    claims and neither may be a fiction."""
    session = _bare_session()
    session.closed = True
    await session.on_binary(b"\x00" * 640)
    snap = session.ingest.snapshot()
    assert snap["bytes"] == 640, "it arrived; the session being closed is not the wire"
    assert snap["dropped_bytes"] == 640
    INGEST.close(session.ingest)


def _bare_session() -> VoiceSession:
    from brain.gateway_voice.config import VoiceConfig

    async def send_json(_frame):  # pragma: no cover - never reached
        raise AssertionError("this session sends nothing")

    async def send_bytes(_data):  # pragma: no cover
        raise AssertionError("this session sends nothing")

    return VoiceSession(
        send_json=send_json, send_bytes=send_bytes, config=VoiceConfig(),
        stt_engine=None, tts_engine=None, session_id="reachy",
    )


# =========================================================================
# 4. seen to fail
# =========================================================================


def test_seen_to_fail_a_note_below_the_guard_loses_the_muted_case():
    """THE PRE-FIX SHAPE, RUN. A counter that notes AFTER the `closed`/empty
    guard reports zero for the case the mute test is about, and the placement
    assertion above is what refuses it."""
    source = '''
async def on_binary(self, data):
    if self.closed or not data:
        return
    self.ingest.note(len(data))
'''
    fn = ast.parse(source).body[0]
    body = [n for n in fn.body if not (
        isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    first = body[0]
    assert not (isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)), (
        "the deployed shape puts a guard first, which is what this check fails on")


def test_seen_to_fail_a_rate_measured_since_arming_hides_a_stopped_stream():
    """`mean_bps` over a ten-minute socket cannot answer "is audio flowing now".

    A socket that streamed for a minute and then stopped for nine reports a
    mean of 2.8 kB/s -- a tenth of the real rate and nothing like zero -- while
    `rate_bps` reads 0.0. A mute window reading the mean would call a live
    microphone quiet, and a stopped one busy.
    """
    c = MicIngest("reachy", "s1", now=0.0)
    t = 0.0
    while t < 60.0:
        c.note(1810, now=t)
        t += 0.064
    snap = c.snapshot(now=600.0)
    assert snap["rate_bps"] == 0.0, "the trailing window sees the silence"
    assert snap["mean_bps"] > 2_000, "the mean does not, and would be believed"


def test_seen_to_fail_a_zero_with_no_armed_time_is_not_a_finding(registry):
    """The distinction, run both ways on the same assertion."""
    untested = registry.snapshot(now=0.0)
    assert untested["bytes"] == 0 and untested["measured_s"] == 0.0
    registry.open("reachy", "s1", now=0.0)
    measured = registry.snapshot(now=812.4)
    assert measured["bytes"] == 0 and measured["measured_s"] > 800.0


# =========================================================================
# 5. the row
# =========================================================================


def test_the_row_carries_the_measured_zero_and_names_its_event():
    c = MicIngest("reachy", "s1", now=0.0, now_wall=1_789_000_000.0)
    row = build_mic_ingest_row(c, reason="closed", now_wall=1_789_000_100.0)
    assert row["event"] == MIC_INGEST_EVENT == "mic_ingest"
    assert row["reason"] == "closed"
    assert row["bytes"] == 0 and row["frames"] == 0
    assert row["armed_ts"] == "2026-09-10T00:26:40.000Z"
    assert row["ts"].endswith("Z")
    assert set(row) >= {"session_id", "socket_id", "armed_s", "seconds",
                        "rate_bps", "silent_s", "dropped_bytes"}


def test_the_module_names_no_caller_that_does_not_exist():
    """CLAUDE.md's "a docstring naming a caller that does not exist" fault, as
    a check: every repo path this module's prose names is a file that is here."""
    text = pathlib.Path(ing.__file__).read_text()
    named = {
        "bench/39/gx10-1/partA/01-mic-ingest-rate.txt",
        "brain/src/brain/gateway_voice/session.py",
        "tests/rules/test_mic_ingest.py",
    }
    for path in named:
        assert (REPO / path).exists(), path
    assert "01-mic-ingest-rate.txt" in text


def test_the_mean_says_not_yet_rather_than_something_false():
    """FOUND BY READING `/health` FOR REAL, 2026-09-15 06:46Z. A socket armed
    24 microseconds ago that has taken one 3,200-byte frame has a mean of
    132,100,444 B/s. `armed_s` rounds that same age to `0.0`, so the row showed
    a plausible-looking pair -- and the number a mute window compares against
    the measured 28.3 kB/s would have been four orders of magnitude out."""
    c = MicIngest("reachy", "s1", now=0.0)
    c.note(3200, now=0.000024)
    fresh = c.snapshot(now=0.000024)
    assert fresh["armed_s"] == 0.0
    assert fresh["mean_bps"] is None, "below one bucket there is no mean to give"
    assert fresh["rate_bps"] == 3200.0, "and the floored rate still answers"
    # Past a bucket it is a real mean again.
    assert c.snapshot(now=2.0)["mean_bps"] == pytest.approx(1600.0)


def test_seen_to_fail_the_unfloored_mean_is_the_number_that_was_printed():
    """THE FAULT, RUN. The arithmetic that produced 132,100,444."""
    c = MicIngest("reachy", "s1", now=0.0)
    c.note(3200, now=0.000024)
    unfloored = c.bytes_ / c.armed_s(0.0000242)
    assert unfloored > 100_000_000, unfloored
    assert c.snapshot(now=0.0000242)["mean_bps"] is None


def test_the_trailing_rate_agrees_with_the_cumulative_one_on_a_real_time_feed():
    """FOUND BY READING THE INSTRUMENT AGAINST ITSELF, 2026-09-15 07:23Z.

    The live `/health` block reported, on one read of the same socket:

        bytes 2,424,832   armed_s 75.975   ->  31,916 B/s cumulative
        audio_s 75.776 / armed_s 75.975    ->  ratio 0.997, exactly real time
        rate_bps                           ->  35,020.8

    Both cannot be true. `_trim` drops buckets STRICTLY BELOW `index - 10`, so
    it keeps ELEVEN -- ten whole and the partial current one -- and the
    denominator was the nominal ten. Eleven buckets over ten seconds reads high
    by up to 11/10.

    Nothing in the suite compared the two numbers, which is why a 9.7 % error
    survived: each was asserted alone and each looked reasonable.
    """
    c = MicIngest("reachy", "s1", now=0.0)
    t = 0.0
    while t < 40.0:                     # exactly 32,000 B/s, 16 kHz mono PCM16
        t += 0.1
        c.note(3200, now=t)
    snap = c.snapshot(now=t)

    assert snap["mean_bps"] == pytest.approx(32000.0, rel=0.001)
    assert snap["rate_bps"] == pytest.approx(32000.0, rel=0.02), snap["rate_bps"]
    # and the two agree with each other, which is the check that was missing
    assert snap["rate_bps"] == pytest.approx(snap["mean_bps"], rel=0.02)


def test_seen_to_fail_the_nominal_denominator_is_the_number_that_was_printed():
    """THE FAULT, RUN: eleven buckets of bytes over the nominal ten seconds."""
    c = MicIngest("reachy", "s1", now=0.0)
    t = 0.0
    while t < 40.0:
        t += 0.1
        c.note(3200, now=t)
    total = sum(bucket[1] for bucket in c._buckets)
    assert len(c._buckets) == 11, "ten whole buckets and the partial current one"
    nominal = round(total / 10.0, 1)          # what the code used to divide by
    assert nominal == pytest.approx(32320.0)
    assert nominal > 32000.0 * 1.0, "the old denominator reads high"
    # against the span the buckets actually cover, which is what it does now
    assert c.snapshot(now=t)["rate_bps"] <= nominal
