"""Brief 662c: the clip-0 head trim never cuts a soft start.

Three stored soft-start clips of this engine and voice (task 78's stand-in on
gx10-2, the live unit's model, reference, seed and chunk_size; provenance in
`tests/fixtures/clause_onset_662c/PROVENANCE.json`), excerpted from sample 0
to 100 ms past the first frame within 20 dB of the source clip's own peak.

**How "speech energy" is judged.** A dropped 10 ms frame is speech energy if
its RMS is within 50 dB of the WHOLE source clip's loudest 10 ms frame (peaks
here are -11.5 to -16.7 dBFS, so anything louder than -61.5 to -66.7 dBFS
counts). That is 30 dB stricter than "the first frame within 20 dB of the peak
lies after the cut", which the pre-662c rule already met on every stored clip
and so could not have caught the clipped words.

Before 662c the cut was the -50 dBFS crossing less 40 ms; on these three it
dropped a -55.1, a -53.1 and a -54.4 dBFS frame -- each within 40 dB of its
clip's peak. From 662c the cut is 40 ms ahead of the RISE (the first frame
over -70 dBFS), and the -50 onset the row records is unchanged.
"""

from __future__ import annotations

import json
import math
import pathlib
import wave
from array import array

import pytest
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_PREROLL_MS,
    CLAUSE_TRIM_RISE_DBFS,
    ClauseSilenceTrim,
)

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "clause_onset_662c"
PROVENANCE = json.loads((FIXTURES / "PROVENANCE.json").read_text())["clips"]

#: The criterion, in dB under the source clip's own peak frame.
SPEECH_WITHIN_DB = 50.0

#: name -> (head_trim_ms, onset_ms at -50, onset_level_db), pinned from the
#: shipped rule. The pre-662c cuts were 530, 520 and 690 ms.
PINNED = {
    "t80-002-022chars.wav": (440.0, 570.0, -48.84),
    "t80-023-075chars.wav": (440.0, 560.0, -47.32),
    "b7b-107chars.wav": (570.0, 730.0, -49.11),
}

#: The live engine's two deliveries: one 640 ms chunk whole, and the same
#: chunk as the transport splits it (14,474 + 16,246 bytes).
CHUNKINGS = (None, 30720, 14474)


def load(name: str) -> tuple[int, bytes]:
    with wave.open(str(FIXTURES / name), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth()) == (1, 2)
        return w.getframerate(), w.readframes(w.getnframes())


def frame_levels(pcm: bytes, rate: int) -> list[float]:
    """10 ms RMS frames in dBFS, computed here and not by the code under test."""
    samples = array("h")
    samples.frombytes(pcm)
    n = rate // 100
    out = []
    for i in range(0, len(samples) - n + 1, n):
        total = sum(x * x for x in samples[i : i + n]) / n
        out.append(-120.0 if total <= 0 else 10.0 * math.log10(total / 32768.0**2))
    return out


def run(pcm: bytes, rate: int, step: int | None) -> tuple[ClauseSilenceTrim, bytes]:
    trim = ClauseSilenceTrim(sample_rate=rate)
    step = step or len(pcm)
    out = bytearray()
    for i in range(0, len(pcm), step):
        for piece in trim.feed(pcm[i : i + step]):
            out += piece
    for piece in trim.flush():
        out += piece
    return trim, bytes(out)


def test_the_fixtures_are_tiny_and_are_what_provenance_says() -> None:
    assert sorted(PINNED) == sorted(PROVENANCE)
    for name, meta in PROVENANCE.items():
        path = FIXTURES / name
        assert path.stat().st_size < 100_000  # far under the 5 MB rule
        rate, pcm = load(name)
        assert rate == meta["sample_rate"] == 24000
        assert len(pcm) // 2 == meta["excerpt_samples"]


@pytest.mark.parametrize("name", sorted(PINNED))
@pytest.mark.parametrize("step", CHUNKINGS)
def test_no_dropped_frame_carries_speech_energy(name: str, step: int | None) -> None:
    """RED BEFORE 662c: the -50 crossing less 40 ms dropped a frame within
    40 dB of the clip's peak on all three."""
    rate, pcm = load(name)
    trim, out = run(pcm, rate, step)
    peak = PROVENANCE[name]["clip_peak_frame_dbfs"]
    cut_frames = int(round(trim.head_trim_ms / 10))
    dropped = frame_levels(pcm, rate)[:cut_frames]
    assert dropped, "a soft start with a silent head is still trimmed"
    assert max(dropped) < peak - SPEECH_WITHIN_DB, (name, max(dropped), peak)
    # And under the rise by construction; the row's own reading agrees.
    assert max(dropped) <= CLAUSE_TRIM_RISE_DBFS
    assert trim.head_max_db is None or trim.head_max_db <= CLAUSE_TRIM_RISE_DBFS
    # What went out is the clip from the cut on, byte for byte.
    assert out == pcm[len(pcm) - len(out) :]
    assert len(pcm) - len(out) == int(trim.head_trim_ms * rate * 2 / 1000)


@pytest.mark.parametrize("name", sorted(PINNED))
@pytest.mark.parametrize("step", CHUNKINGS)
def test_the_rule_is_pinned_on_the_stored_soft_starts(name: str, step: int | None) -> None:
    """The cut, the -50 onset and its level, identical however delivered."""
    rate, pcm = load(name)
    trim, _ = run(pcm, rate, step)
    head_trim_ms, onset_ms, onset_level_db = PINNED[name]
    assert trim.head_trim_ms == head_trim_ms
    assert trim.onset_ms == onset_ms
    assert trim.onset_level_db == onset_level_db
    assert trim.head_trim_bounded is False
    # The kept lead ahead of the -50 onset: the rise plus the pre-roll.
    assert trim.sent_onset_ms == onset_ms - head_trim_ms
    assert trim.sent_onset_ms > CLAUSE_TRIM_PREROLL_MS


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_cut_is_the_pre_roll_ahead_of_the_first_frame_over_the_rise(name: str) -> None:
    """The rule, read off the audio independently of the class."""
    rate, pcm = load(name)
    levels = frame_levels(pcm, rate)
    rise = next(i for i, v in enumerate(levels) if v > CLAUSE_TRIM_RISE_DBFS)
    trim, _ = run(pcm, rate, None)
    assert trim.head_trim_ms == (rise * 10) - CLAUSE_TRIM_PREROLL_MS
