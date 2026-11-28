"""Brief 662d: the clip-0 head trim sees through the quiet bed.

662c cut 40 ms ahead of the first 10 ms frame over -70 dBFS. On the live
voice a quiet bed above -70 starts within the first 40 ms of some clips, so
that rule cut nothing and shipped 800 and 1,232 ms of near-silence (tts_trace,
2026-11-28 04:12-04:13Z). 662d measures the bed on the clip's own opening
frames and takes the onset as the first SUSTAINED rise above that bed; an
opening that is not a steady bed is sent whole.

The beds and the speech here are synthetic and seeded, and "speech" is judged
on the SPEECH COMPONENT alone (computed here, never by the code under test):
a frame of it is speech once it is within 50 dB of its own peak (662c's test)
and has come up out of the bed -- under the bed it is not yet audible over it.

And the ring: the first 1.6 s of clause 0 as received, for the last 200
replies, bounded on count and bytes.
"""

from __future__ import annotations

import json
import math
import pathlib
import random
import wave
from array import array

import pytest
from brain.gateway_voice import head_ring
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_BED_HOLD_MS,
    CLAUSE_TRIM_BED_MS,
    CLAUSE_TRIM_BED_RISE_DB,
    CLAUSE_TRIM_PREROLL_MS,
    ClauseSilenceTrim,
)

RATE = 24000
FRAME = RATE // 100
CHUNKINGS = (None, 30720, 14474)


def noise(ms: float, dbfs: float, seed: int) -> list[float]:
    """Seeded Gaussian noise at `dbfs` RMS, as floats."""
    rng = random.Random(seed)
    sigma = 32768.0 * 10.0 ** (dbfs / 20.0)
    return [rng.gauss(0.0, sigma) for _ in range(int(RATE * ms / 1000))]


def tone(ms: float, start_dbfs: float, slope_db_per_10ms: float, peak_dbfs: float) -> list[float]:
    """A 220 Hz tone whose level rises at `slope` dB per 10 ms from
    `start_dbfs` until `peak_dbfs`, then holds. RMS of a sine = amp/sqrt(2)."""
    out = []
    for n in range(int(RATE * ms / 1000)):
        level = min(peak_dbfs, start_dbfs + slope_db_per_10ms * (n / FRAME))
        amp = math.sqrt(2.0) * 32768.0 * 10.0 ** (level / 20.0)
        out.append(amp * math.sin(2 * math.pi * 220.0 * n / RATE))
    return out


def pcm(samples: list[float]) -> bytes:
    return array("h", [max(-32768, min(32767, int(round(s)))) for s in samples]).tobytes()


def levels(samples: list[float]) -> list[float]:
    out = []
    for i in range(0, len(samples) - FRAME + 1, FRAME):
        total = sum(x * x for x in samples[i : i + FRAME]) / FRAME
        out.append(-120.0 if total <= 0 else 10.0 * math.log10(total / 32768.0**2))
    return out


def run(data: bytes, step: int | None) -> tuple[ClauseSilenceTrim, bytes]:
    trim = ClauseSilenceTrim(sample_rate=RATE)
    step = step or len(data)
    out = bytearray()
    for i in range(0, len(data), step):
        for piece in trim.feed(data[i : i + step]):
            out += piece
    for piece in trim.flush():
        out += piece
    return trim, bytes(out)


# --------------------------------------------------------------------------
# 1. a -62 dBFS bed for 900 ms, then speech, is cut at its pre-rolled onset
# --------------------------------------------------------------------------


@pytest.mark.parametrize("step", CHUNKINGS)
def test_a_minus_62_bed_then_speech_is_cut_at_its_pre_rolled_onset(step) -> None:
    """RED ON 662c: the bed is over -70 from its first frame, so the rise
    rule's cut is 0 and the whole 900 ms of bed was shipped."""
    bed = noise(900, -62.0, seed=1)
    speech = tone(400, -20.0, 100.0, -20.0)
    tail = noise(200, -62.0, seed=2)
    mixed = bed + [s + n for s, n in zip(speech, noise(400, -62.0, seed=3), strict=True)] + tail
    data = pcm(mixed)
    trim, out = run(data, step)
    assert trim.decision == "cut"
    assert trim.bed_db == pytest.approx(-62.0, abs=1.5)
    assert trim.head_trim_ms == 900 - CLAUSE_TRIM_PREROLL_MS
    assert out == data[len(data) - len(out) :]
    # The near-silence shipped ahead of the -50 onset is the pre-roll.
    assert trim.sent_onset_ms == CLAUSE_TRIM_PREROLL_MS
    # What was dropped is the bed, and the row can say how loud it was.
    assert trim.head_max_db is not None and trim.head_max_db < -58.0


# --------------------------------------------------------------------------
# 2. a soft start rising slowly out of the bed: ahead of its first speech
#    frame, or not at all
# --------------------------------------------------------------------------


@pytest.mark.parametrize("slope", (3.0, 1.0, 0.5, 0.25))
@pytest.mark.parametrize("step", CHUNKINGS)
def test_a_soft_start_out_of_the_bed_is_cut_ahead_of_its_first_speech_frame(slope, step) -> None:
    bed_db, peak = -62.0, -18.0
    head_ms, body_ms = 600, 1200
    speech = [0.0] * int(RATE * head_ms / 1000) + tone(body_ms, -80.0, slope, peak)
    bed = noise(head_ms + body_ms, bed_db, seed=7)
    mixed = [s + n for s, n in zip(speech, bed, strict=True)]
    trim, out = run(pcm(mixed), step)
    clean = levels(speech)
    first_speech = next(
        i for i, v in enumerate(clean) if v > peak - 50.0 and v >= bed_db
    )
    assert trim.head_trim_ms <= first_speech * 10, (slope, trim.head_trim_ms, first_speech)
    if slope >= 1.0:
        # Not vacuous: a rise the detector can see IS cut, through the bed.
        # RED ON 662c, which cut 0 on every one of these.
        assert trim.decision == "cut"
        assert trim.head_trim_ms >= head_ms - CLAUSE_TRIM_PREROLL_MS
    else:
        assert trim.decision in ("cut", "whole_bounded", "whole_no_onset")


# --------------------------------------------------------------------------
# 3. an unsteady opening is sent whole
# --------------------------------------------------------------------------


@pytest.mark.parametrize("step", CHUNKINGS)
def test_an_unsteady_opening_is_sent_whole(step) -> None:
    """60 ms of digital silence, then something at -58 dBFS that pulses on
    and off inside the opening, then speech at 600 ms. It is not a bed, so
    there is nothing to measure a rise against. RED ON 662c, which cut 40 ms
    ahead of the first pulse (20 ms)."""
    samples: list[float] = [0.0] * int(RATE * 0.06)
    for k in range(27):
        samples += noise(10, -58.0, seed=100 + k) if k % 2 == 0 else [0.0] * FRAME
    samples += tone(500, -20.0, 100.0, -20.0)
    data = pcm(samples)
    trim, out = run(data, step)
    assert trim.decision == "whole_unsteady"
    assert trim.head_trim_ms == 0.0
    assert out == data


def test_the_opening_is_the_constants_and_the_bed_is_read_before_any_cut() -> None:
    """The rule's numbers are where the derivation script reads them."""
    assert CLAUSE_TRIM_BED_MS == 100
    assert CLAUSE_TRIM_BED_HOLD_MS >= 20
    assert CLAUSE_TRIM_BED_RISE_DB > 0


# --------------------------------------------------------------------------
# 4. the ring never exceeds its bound, or 1.6 s a clip
# --------------------------------------------------------------------------


def test_the_ring_never_exceeds_its_bound_or_one_point_six_seconds_a_clip(tmp_path) -> None:
    ring = head_ring.HeadRing(tmp_path / "heads", slots=7)
    rng = random.Random(5)
    for n in range(40):
        ms = rng.choice((0, 300, 1599, 1600, 1601, 2500, 6000))
        rate = rng.choice((24000, 16000, 48000))
        audio = bytes(int(rate * 2 * ms / 1000))
        ring.offer(run_id=f"r{n:03d}" + "x" * rng.choice((0, 500)), pcm=audio,
                   sample_rate=rate, trim=None)
        ring.drain()
        files = sorted((tmp_path / "heads").iterdir())
        assert len([f for f in files if f.suffix == ".wav"]) <= 7
        total = sum(f.stat().st_size for f in files)
        assert total <= ring.bound_bytes
        for f in files:
            if f.suffix == ".wav":
                with wave.open(str(f), "rb") as w:
                    assert w.getnframes() / w.getframerate() <= 1.6
    # Oldest overwritten: the seven kept are the last seven offered (one per
    # slot), and each carries its run id and the trim's decision beside it.
    metas = [json.loads(p.read_text()) for p in (tmp_path / "heads").glob("*.json")]
    assert sorted(m["seq"] for m in metas) == list(range(33, 40))
    assert all("decision" in m and m["run_id"].startswith("r") for m in metas)


def test_the_production_bound_is_about_fifteen_megabytes() -> None:
    assert head_ring.HEAD_RING_SLOTS == 200
    assert head_ring.HEAD_RING_CLIP_MS == 1600
    ring = head_ring.HeadRing(pathlib.Path("/nonexistent-never-written"))
    assert 15_000_000 <= ring.bound_bytes <= 16_000_000


def test_the_ring_resumes_its_sequence_and_overwrites_the_oldest(tmp_path) -> None:
    for n in range(5):
        ring = head_ring.HeadRing(tmp_path, slots=3)
        ring.offer(run_id=f"r{n}", pcm=bytes(4800), sample_rate=24000, trim=None)
        ring.drain()
    metas = sorted((json.loads(p.read_text()) for p in tmp_path.glob("*.json")),
                   key=lambda m: m["seq"])
    assert [m["run_id"] for m in metas] == ["r2", "r3", "r4"]


def test_offer_never_blocks_the_audio_path(tmp_path) -> None:
    """A full queue drops the clip and counts it; it never waits."""
    ring = head_ring.HeadRing(tmp_path, slots=3, queue_max=2, start=False)
    for n in range(10):
        ring.offer(run_id=f"r{n}", pcm=bytes(4800), sample_rate=24000, trim=None)
    assert ring.dropped == 8


def test_clause_zero_keeps_its_first_one_point_six_seconds_as_received() -> None:
    data = pcm(noise(900, -62.0, seed=1) + tone(2000, -20.0, 100.0, -20.0))
    trim = ClauseSilenceTrim(sample_rate=RATE, keep_ms=1600)
    for i in range(0, len(data), 14474):
        trim.feed(data[i : i + 14474])
    trim.flush()
    assert bytes(trim.kept) == data[: RATE * 2 * 16 // 10]
    later = ClauseSilenceTrim(sample_rate=RATE)
    later.feed(data)
    assert not later.kept


def test_the_switches_are_on_unless_told_off() -> None:
    assert head_ring.head_ring_enabled({}) is True
    assert head_ring.head_ring_enabled({head_ring.HEAD_RING_ENV: "0"}) is False
    from brain.gateway_voice.tts import CLAUSE_TRIM_BED_ENV, clause_trim_bed_enabled

    assert clause_trim_bed_enabled({}) is True
    assert clause_trim_bed_enabled({CLAUSE_TRIM_BED_ENV: "off"}) is False


@pytest.mark.parametrize("step", CHUNKINGS)
def test_with_the_bed_rule_off_the_cut_is_662c_exactly(step) -> None:
    data = pcm(noise(900, -62.0, seed=1) + tone(400, -20.0, 100.0, -20.0))
    trim = ClauseSilenceTrim(sample_rate=RATE, bed=False)
    step = step or len(data)
    for i in range(0, len(data), step):
        trim.feed(data[i : i + step])
    trim.flush()
    assert trim.head_trim_ms == 0.0


@pytest.mark.parametrize("step", CHUNKINGS)
def test_a_lone_click_in_the_bed_is_not_the_onset(step) -> None:
    """The rise must be HELD for `CLAUSE_TRIM_BED_HOLD_MS`: one 10 ms frame
    at -40 dBFS at 300 ms is a click in the bed, not the onset at 900."""
    samples = noise(900, -62.0, seed=11)
    at = int(RATE * 0.3)
    click = noise(10, -40.0, seed=12)
    samples[at : at + FRAME] = [a + b for a, b in zip(samples[at : at + FRAME], click, strict=True)]
    samples += [s + n for s, n in zip(
        tone(400, -20.0, 100.0, -20.0), noise(400, -62.0, seed=13), strict=True
    )]
    trim, _ = run(pcm(samples), step)
    assert trim.decision == "cut"
    assert trim.head_trim_ms == 900 - CLAUSE_TRIM_PREROLL_MS


# --------------------------------------------------------------------------
# 5. the wiring: clause 0 of a reply reaches the ring, a later clause never
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_replys_clause_zero_reaches_the_ring_with_its_run_and_decision(
    tmp_path, monkeypatch
) -> None:
    from tests.rules.test_first_clip_onset import Harness, ShapedEngine

    ring = head_ring.HeadRing(tmp_path, slots=5, start=False)
    monkeypatch.setattr(head_ring, "default_ring", lambda: ring)
    engine = ShapedEngine(600)
    h = Harness(engine, run_id="r662d-wire")
    try:
        await h.deliver("One two three four five six. Seven eight nine ten eleven twelve.")
        await h.finish()
    finally:
        h.close()
    assert len(engine.requests) == 2
    ring.drain()
    metas = [json.loads(p.read_text()) for p in tmp_path.glob("*.json")]
    assert len(metas) == 1, metas
    (meta,) = metas
    assert meta["run_id"] == "r662d-wire"
    assert meta["decision"] == "cut"
    assert meta["head_trim_ms"] == 600 - CLAUSE_TRIM_PREROLL_MS
    with wave.open(str(tmp_path / "slot-000.wav"), "rb") as w:
        kept = w.readframes(w.getnframes())
    assert kept == engine.pcm(engine.requests[0])[: 24000 * 2 * 16 // 10]


def test_no_test_reaches_the_production_ring(monkeypatch) -> None:
    """The production default is resolved only by `default_ring`, which is
    None under a test run even with the switch on; so a test session never
    holds a ring and never keeps clause 0's audio for one."""
    monkeypatch.delenv(head_ring.HEAD_RING_ENV, raising=False)
    monkeypatch.setattr(head_ring, "_DEFAULT", None)
    assert head_ring.head_ring_enabled() is True
    assert head_ring.default_ring() is None
    assert head_ring._DEFAULT is None
    from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    async def _noop(_x) -> None:
        return None

    session = VoiceSession(send_json=_noop, send_bytes=_noop, config=VoiceConfig(),
                           stt_engine=StubSttEngine(), tts_engine=StubTtsEngine(),
                           ledger=lambda _row: None)
    assert session._head_ring is None
    assert session._clause_trim(first=True).kept == bytearray()
    assert session._clause_trim(first=True)._keep_left == 0
