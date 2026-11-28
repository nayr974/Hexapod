"""Brief 591: the speaker underrun on (most of) his replies is the reply's END.

THE FAULT. `SpeakerBuffer.pull` counted every partial fill as an underrun the
moment it happened. A reply's audio is almost never a whole number of 512-sample
device blocks, so its LAST block is a partial fill: the final samples, then
zeros. That is the end of the reply, not a dry speaker, and it was counted as
`underruns_speech: 1`. The ledger says so (body.speaker rows since 2026-11-15,
drained, joined to `turn_marks.pcm_bytes`): a reply whose resampled length is a
whole number of blocks reads 0 on 52 of 55; one whose last block holds more
than the drain floor (320 samples) reads at least 1 on 111 of 111; and 587's
set has no partial fill anywhere but the last block in the offline replay
(`bench/591/replay_speaker.py`).

THE RULE. A partial fill is counted only when the SAME utterance's audio
follows it: the speaker ran dry between a reply's first and last frame. The
last block of a reply, and a reply whose speaker never ran dry, read 0.
"""

from __future__ import annotations

import json

from body.shell import audio as audiomod

from tests.body.test_shell_audio import (
    FakeClock,
    FakeSocket,
    attach_socket,
    feed_pcm,
    make_service,
    silence,
)

BLOCK = 512


def _drain(buffer_, blocks: int = 64) -> None:
    for _ in range(blocks):
        buffer_.pull(BLOCK)


def test_a_reply_that_never_ran_dry_reads_zero_underruns() -> None:
    """5 blocks and 100 samples of speech, played to the end with nothing
    missing: the last block is 100 samples and 412 of silence AFTER the reply.
    Pre-591 this read 1."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    start = buffer_.mark()
    buffer_.arm_first_speech()
    assert buffer_.write(silence(5 * BLOCK + 100), speech=True)
    _drain(buffer_)
    end = buffer_.mark()
    assert end.underruns_speech - start.underruns_speech == 0
    assert end.underruns - start.underruns == 0


def test_a_dry_speaker_between_two_chunks_of_one_reply_is_still_one_underrun() -> None:
    """The counter still counts what it is for: the first chunk runs out in the
    middle of a block, the device plays zeros, then the second chunk arrives.
    That is a gap the listener hears, and it reads 1 (and the reply's own last
    block still adds nothing)."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    start = buffer_.mark()
    buffer_.arm_first_speech()
    buffer_.write(silence(2 * BLOCK + 100), speech=True)
    _drain(buffer_, 5)                      # dry from the third block on
    buffer_.write(silence(3 * BLOCK + 7), speech=True)
    _drain(buffer_)
    end = buffer_.mark()
    assert end.underruns_speech - start.underruns_speech == 1
    assert end.underruns_filler - start.underruns_filler == 0


def test_the_last_block_of_one_reply_is_not_charged_to_the_next() -> None:
    """The deferral must end at the utterance: reply 1's last block is pending
    when reply 2 starts, and reply 2's first audio is not a resumption of it."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    buffer_.arm_first_speech()
    buffer_.write(silence(BLOCK + 50), speech=True)
    _drain(buffer_, 4)
    start = buffer_.mark()                  # reply 2's audio.start
    buffer_.arm_first_speech()
    buffer_.write(silence(4 * BLOCK), speech=True)
    _drain(buffer_)
    end = buffer_.mark()
    assert end.underruns_speech - start.underruns_speech == 0
    assert buffer_.underruns == 0


def test_the_speaker_report_of_a_reply_that_never_ran_dry_reads_zero() -> None:
    """Through the real service, `audio.start` to the drained report: 4801
    samples at 24 kHz resample to 3200 at 16 kHz, which is 6 blocks and 128."""
    clock = FakeClock()
    service = make_service(clock=clock)
    attach_socket(service, FakeSocket())
    service.begin_speech("r591")
    service._on_audio_start({"sample_rate": 24000})
    feed_pcm(service, silence(4801))
    for _ in range(8):
        service.speaker.pull(BLOCK)
    service._on_text(json.dumps({"type": "audio.end"}).encode())
    clock.advance(0.1)
    service._tick_playback()
    reports = [f for f in service.sent if f.get("type") == "speaker_report"]
    assert len(reports) == 1
    assert reports[0]["end_reason"] == "drained"
    assert reports[0]["underruns_speech"] == 0
    assert reports[0]["underruns"] == 0


def test_a_dry_that_ends_on_a_block_boundary_is_a_speech_underrun() -> None:
    """Brief 675, body 0.8.32. The speech runs out EXACTLY at a block's end
    (two whole blocks), the device plays two empty blocks, then the same
    utterance's speech resumes. No partial fill ever happened, so pre-675
    `underruns_speech` read 0 on a gap the listener heard. It reads 1."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    start = buffer_.mark()
    buffer_.arm_first_speech()
    buffer_.write(silence(2 * BLOCK), speech=True)
    _drain(buffer_, 4)                      # two full blocks, then two empty
    buffer_.write(silence(3 * BLOCK), speech=True)
    _drain(buffer_)
    end = buffer_.mark()
    assert end.underruns_speech - start.underruns_speech == 1
    assert end.underruns - start.underruns == 1
    assert end.underruns_filler - start.underruns_filler == 0


def test_a_reply_ending_on_a_block_boundary_still_reads_zero() -> None:
    """The boundary dry is held like a partial one: a reply of whole blocks
    that simply ENDS, followed by the next reply's `audio.start`, is not a
    dry -- and neither is filler after it."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    buffer_.arm_first_speech()
    buffer_.write(silence(3 * BLOCK), speech=True)
    _drain(buffer_, 6)
    buffer_.write(silence(BLOCK))           # the thinking loop, not speech
    _drain(buffer_, 2)
    start = buffer_.mark()
    buffer_.arm_first_speech()
    buffer_.write(silence(2 * BLOCK), speech=True)
    _drain(buffer_)
    assert buffer_.mark().underruns_speech - start.underruns_speech == 0
    assert buffer_.underruns_speech == 0


def test_the_silence_before_a_replys_first_audio_is_not_a_dry() -> None:
    """Only an empty block AFTER a full speech block is a boundary dry: the
    device playing nothing before the reply's first sample, or after filler,
    is silence by design (`io.py:412-418`)."""
    buffer_ = audiomod.SpeakerBuffer(16000, prefill_ms=0.0)
    buffer_.arm_first_speech()
    _drain(buffer_, 3)                      # nothing written yet
    buffer_.write(silence(BLOCK))           # filler, a whole block
    _drain(buffer_, 3)
    buffer_.write(silence(2 * BLOCK), speech=True)
    _drain(buffer_)
    assert buffer_.underruns_speech == 0
    assert buffer_.underruns == 0
