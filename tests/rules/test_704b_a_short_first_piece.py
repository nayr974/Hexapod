"""Brief 704b step 2: the brain is brought to a short first piece.

The voice may start a clause on a ramp, chunks of 3, 5 and then 8 codec frames
(`TTS_CHUNK_SCHEDULE` on the speech box): 240, 400 and then 640 ms of audio.
694's cushion was derived on chunks all 640 ms long and assumed it in three
places (`cushion.py`, BRIEF 704b STEP 2): one interval for any chunk, "an
untrimmed first piece goes at once", and "a cut head waits for the next chunk,
by rule". Each is now read from the chunks' own audio. The trim (662) was read
for the same assumption and carries none; one case pins that.

Sequence cases run a clause through the real `ClauseSilenceTrim` and the real
`DryCushion` in the order `VoiceSession._run_clause` calls them (arrived, feed,
hold_for_next on a cut head, offer; at the end flush and flush), on the
script's own clock: every `now` is the scripted arrival, and the Pi is the
pacer's model (`_pace_deadline`: each piece's own seconds from when it is
sent, or from where the Pi's audio ends if it still has some). No wall clock,
no sleep: the order is the script's.
"""

from __future__ import annotations

import pytest
from brain.gateway_voice import cushion
from brain.gateway_voice.tts import ClauseSilenceTrim

from tests.rules.test_675_a_dry_restarts_on_a_cushion import CHUNK_S, RATE, silence, tone

BPS = 2.0 * RATE
#: The ramp's chunks, seconds of audio: 3, 5, then 8 frames at 12.5 Hz.
RAMP = (0.24, 0.40, CHUNK_S, CHUNK_S, CHUNK_S)


@pytest.fixture(autouse=True)
def _prior():
    cushion.set_last_interval(None)
    yield
    cushion.set_last_interval(None)


def _size(seconds: float) -> int:
    return len(silence(seconds))


def _previous_clause(gaps: tuple[float, ...], sizes: tuple[float, ...] = RAMP) -> None:
    """A previous clause through a real cushion: chunk k arrives gaps[k-1]
    after chunk k-1. Its close() leaves the prior the next clause reads."""
    gate = cushion.DryCushion(bytes_per_s=BPS)
    at = 0.0
    for k, s in enumerate(sizes):
        if k:
            at += gaps[k - 1]
        gate.arrived(_size(s), at)
    gate.close()


class Clause:
    """One clause, its pieces and the Pi's dries, on the script's clock."""

    def __init__(self, script: list[tuple[float, bytes]]) -> None:
        self.arrivals = [at for at, _ in script]
        self.sent: list[tuple[float, float]] = []
        self.gaps: list[tuple[float, float]] = []
        self._deadline: float | None = None
        trim = ClauseSilenceTrim(sample_rate=RATE, enabled=True, head=True, bed=True)
        gate = cushion.DryCushion(bytes_per_s=BPS)
        for at, pcm in script:
            gate.arrived(len(pcm), at)
            holding = trim.head_holding
            pieces = trim.feed(pcm)
            if holding and pieces and trim.head_trim_ms > 0.0:
                gate.hold_for_next()
            for piece in pieces:
                self._send(gate.offer(piece, now=at, pi_left_s=self._left(at)), at)
        end = self.arrivals[-1]
        for piece in trim.flush():
            self._send(gate.offer(piece, now=end, pi_left_s=self._left(end)), end)
        self._send(gate.flush(end), end)
        gate.close()

    def _left(self, now: float) -> float:
        return 0.0 if self._deadline is None else max(0.0, self._deadline - now)

    def _send(self, pieces: list[bytes], now: float) -> None:
        for piece in pieces:
            seconds = len(piece) / BPS
            if self._deadline is not None and self._deadline + 1e-9 < now:
                self.gaps.append((self._deadline, now - self._deadline))
            start = now if self._deadline is None or self._deadline < now else self._deadline
            self._deadline = start + seconds
            self.sent.append((now, seconds))


def test_after_a_240ms_chunk_the_wait_is_for_a_400ms_chunk_not_a_640ms_one() -> None:
    """The previous clause ran the ramp at 460 ms per 640 ms chunk (290 ms for
    its 400 ms chunk). A 240 ms chunk 0 has just arrived: the next is a 400 ms
    chunk, 460 x 400/640 = 287.5 ms away. 694 waited the 640 ms chunk's 460."""
    _previous_clause((0.29, 0.46, 0.46, 0.46))
    gate = cushion.DryCushion(bytes_per_s=BPS)
    gate.arrived(_size(0.24), 0.0)
    assert gate.need_s(0.0) == pytest.approx(0.46 * 0.40 / CHUNK_S)


def test_after_the_400ms_chunk_its_gap_is_scaled_to_the_640ms_one_coming() -> None:
    """Chunk 1 (400 ms) came 290 ms after chunk 0. The chunk after is 640 ms,
    so the wait is 290 x 640/400 = 464 ms; 694 read the 290 ms as the wait."""
    _previous_clause((0.29, 0.46, 0.46, 0.46))
    gate = cushion.DryCushion(bytes_per_s=BPS)
    gate.arrived(_size(0.24), 0.0)
    gate.arrived(_size(0.40), 0.29)
    assert gate.interval() == pytest.approx(0.29 * CHUNK_S / 0.40)


def test_with_640ms_chunks_every_figure_is_694s() -> None:
    """The way back: a schedule of 8 alone gives 694's numbers, and a short
    last chunk counts at its measured gap, as before. (A pin: 694's figures,
    green before 704b as after.)"""
    _previous_clause((0.54, 0.54, 0.54), sizes=(CHUNK_S,) * 4)
    assert cushion.last_interval() == pytest.approx(0.54)
    gate = cushion.DryCushion(bytes_per_s=BPS)
    gate.arrived(_size(CHUNK_S), 0.0)
    assert gate.need_s(0.0) == pytest.approx(0.54)
    gate.arrived(_size(CHUNK_S), 0.50)
    gate.arrived(_size(0.20), 0.80)  # the clause's partial last chunk
    assert gate.interval() == pytest.approx(0.50)
    gate.close()
    assert cushion.last_interval() == pytest.approx(0.50)


def test_a_chunk_made_at_three_times_real_time_is_a_gap_not_a_burst() -> None:
    """int8 (748) makes a 640 ms chunk in ~216 ms and the ramp's 400 ms one in
    ~160 ms. Under 694's half-the-audio bar both were 'bursts' and the clause
    measured nothing; a burst is two chunks a few ms apart."""
    gate = cushion.DryCushion(bytes_per_s=BPS)
    gate.arrived(_size(0.24), 0.0)
    gate.arrived(_size(0.40), 0.16)
    gate.arrived(_size(CHUNK_S), 0.376)
    gate.arrived(_size(CHUNK_S), 0.380)  # a real burst: 4 ms
    assert gate.interval() == pytest.approx(0.216)


def test_a_240ms_first_piece_on_a_slow_engine_waits_for_the_next() -> None:
    """An untrimmed 240 ms chunk 0, and the engine's 400 ms chunk 1 comes 420
    ms later (as the previous clause ran). 694 sent the 240 ms at once and the
    Pi ran dry 180 ms inside the first word; now it is held, and the Pi never
    runs dry inside the clause."""
    _previous_clause((0.42, 0.62, 0.62, 0.62))
    clause = Clause([(0.00, tone(0.24)), (0.42, tone(0.40)), (1.04, tone(CHUNK_S)),
                     (1.66, tone(CHUNK_S))])
    assert not clause.gaps, [(round(s, 3), round(d, 3)) for s, d in clause.gaps]
    assert clause.sent[0][0] > 0.0


def test_a_240ms_first_piece_on_a_fast_engine_goes_at_once() -> None:
    """The same chunk 0 when chunk 1 comes 160 ms later (int8): 240 ms reach
    it, so nothing is held and the ramp's first byte is the listener's. (A pin:
    694 sent every untrimmed first piece at once.)"""
    _previous_clause((0.16, 0.216, 0.216, 0.216))
    clause = Clause([(0.00, tone(0.24)), (0.16, tone(0.40)), (0.376, tone(CHUNK_S))])
    at_once = sum(s for at, s in clause.sent if at == 0.0)
    assert at_once == pytest.approx(0.24, abs=0.001)
    assert not clause.gaps


def test_a_cut_head_on_a_ramp_goes_when_it_reaches_the_next_chunk() -> None:
    """Chunk 0 is 240 ms of engine silence; chunk 1 (400 ms) opens on 160 ms
    more and arrives 160 ms later, chunk 2 216 ms after that (int8). The trim
    cuts at the rise less 40 ms and lets out ~280 ms, which outlasts the 216
    ms to chunk 2. 694's rule held it for chunk 2 anyway, by rule: 216 ms of
    first audible for nothing. Now it goes at chunk 1, and the Pi does not run
    dry."""
    _previous_clause((0.16, 0.216, 0.216, 0.216))
    clause = Clause([(0.00, silence(0.24)), (0.16, silence(0.16) + tone(0.24)),
                     (0.376, tone(CHUNK_S)), (0.592, tone(CHUNK_S))])
    assert clause.sent[0][0] == pytest.approx(clause.arrivals[1]), (
        f"the trimmed head went out at {clause.sent[0][0]:.3f} s, with chunk 2")
    assert not clause.gaps, [(round(s, 3), round(d, 3)) for s, d in clause.gaps]


def test_the_trim_cuts_a_ramped_head_where_it_cuts_one_whole_chunk() -> None:
    """662's head hold keeps every chunk until the onset, however many: the
    ramp's 240 + 400 ms give the same cut and bytes as one 640 ms chunk.
    (A pin: the trim carries no 640 ms assumption.)"""
    head = silence(0.32) + tone(0.32)

    def run(cuts: tuple[int, ...]) -> tuple[bytes, float]:
        trim = ClauseSilenceTrim(sample_rate=RATE, enabled=True, head=True, bed=True)
        out, start = [], 0
        for end in (*cuts, len(head)):
            out += trim.feed(head[start:end])
            start = end
        out += trim.flush()
        return b"".join(out), trim.head_trim_ms

    whole = run(())
    ramp = run((_size(0.24),))
    assert ramp == whole
    assert whole[1] > 0.0
