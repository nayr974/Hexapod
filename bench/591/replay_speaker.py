"""591: replay real replies through the body's own speaker buffer, offline.

No audio, no robot, no Pi. Each reply in `replies.json` is the gateway's own
record of what it sent the Pi (`tts_trace` chunks at `t_sent_to_pi_ms`, plus
each clause's `pause_applied_ms` pad at its last chunk; the bytes sum to the
row's `turn_marks.pcm_bytes`), read read-only from gx10-1's ledger for
body.speaker rows since 2026-11-15 with end_reason=drained.

The replay drives `body.shell.audio.SpeakerBuffer` and `LinearResampler` (the
real classes, from PYTHONPATH) the way the shell does: PCM is resampled and
written on arrival, the device pulls 512 samples every 32 ms, and the report's
end mark is taken on the first 0.1 s position tick after the last send at
which `buffered <= rate // 50` (`DRAIN_FLOOR_SAMPLES_DIVISOR`). The device
phase and the tick phase are unknown, so each reply is replayed at PHASES
evenly spaced phases and the mean is reported.

    PYTHONPATH=body/src python3 bench/591/replay_speaker.py bench/591/replies.json

It prints, per population, the replayed per-reply `underruns_speech` against the
row's own, and where each replayed partial fill fell: mid-reply (more speech
followed it) or the reply's last block.
"""
from __future__ import annotations

import json
import logging
import sys
from collections import Counter

from body.shell import audio as A

RATE = A.SPEAKER_RATE
BLOCK = A.BLOCKSIZE
BLOCK_S = BLOCK / RATE
TICK_S = A.POSITION_POLL_S
FLOOR = RATE // A.DRAIN_FLOOR_SAMPLES_DIVISOR
PHASES = 8
logging.disable(logging.WARNING)  # the underrun journal line, once per partial fill


def replay(sends: list[list[float]], dev_phase: float, tick_phase: float) -> dict:
    buf = A.SpeakerBuffer(RATE)
    res = A.LinearResampler(24000, RATE)
    sends = [(t / 1000.0, int(b)) for t, b in sends]
    t0 = sends[0][0]
    last = sends[-1][0]
    start = buf.mark()
    buf.arm_first_speech()
    pending: list[bytes] = []
    i = 0
    t = t0 + dev_phase * BLOCK_S
    tick = t0 + tick_phase * TICK_S
    partials: list[int] = []   # sample index (in this reply's speech) of each partial fill
    taken = 0
    end = None
    while t < last + 30.0:
        while i < len(sends) and sends[i][0] <= t:
            pending.append(res.feed(b"\x00\x01" * (sends[i][1] // 2)))
            i += 1
        while pending and buf.write(pending[0], speech=True, timeout=0):
            pending.pop(0)
        while end is None and tick <= t:
            if i == len(sends) and not pending and buf.buffered_samples <= FLOOR:
                end = buf.mark()
            tick += TICK_S
        got = buf.buffered_samples
        buf.pull(BLOCK)
        took = got - buf.buffered_samples
        if 0 < took < BLOCK:
            partials.append(taken + took)
        taken += took
        if end is not None and i == len(sends) and not pending and buf.buffered_samples == 0:
            break
        t += BLOCK_S
    if end is None:
        end = buf.mark()
    total = taken
    return {
        "underruns_speech": end.underruns_speech - start.underruns_speech,
        "mid": sum(1 for p in partials if p < total),
        "tail": sum(1 for p in partials if p == total),
        "tail_dry_ms": [(BLOCK - (total % BLOCK)) / RATE * 1000.0] if total % BLOCK else [],
    }


def main(path: str) -> None:
    replies = json.load(open(path))
    pops = {"all drained": replies, "587's set": [r for r in replies if r["in_587"]]}
    for name, rs in pops.items():
        got: Counter = Counter()
        row: Counter = Counter()
        agree = 0
        tot_row = tot_rep = 0.0
        mid = tail = 0
        dry: list[float] = []
        for r in rs:
            runs = [replay(r["sends_ms_bytes"], k / PHASES, ((k * 3) % PHASES) / PHASES)
                    for k in range(PHASES)]
            mean = sum(x["underruns_speech"] for x in runs) / PHASES
            got[round(mean)] += 1
            row[r["underruns_speech"]] += 1
            agree += round(mean) == r["underruns_speech"]
            tot_row += r["underruns_speech"]
            tot_rep += mean
            mid += sum(x["mid"] for x in runs) / PHASES
            tail += sum(x["tail"] for x in runs) / PHASES
            dry += runs[0]["tail_dry_ms"]
        dry.sort()
        print(f"== {name}: n={len(rs)}")
        print(f"   row underruns_speech      {dict(sorted(row.items()))}")
        print(f"   replay underruns_speech   {dict(sorted(got.items()))}  "
              f"(mean over {PHASES} phases, rounded)")
        print(f"   replay == row             {agree}/{len(rs)}")
        print(f"   underruns_speech, summed  row {tot_row:.0f}, replay {tot_rep:.1f}")
        print(f"   partial fills per reply   mid-reply {mid / len(rs):.3f}, "
              f"last block {tail / len(rs):.3f}")
        if dry:
            print(f"   last block's unfilled ms  median {dry[len(dry) // 2]:.1f}, "
                  f"max {dry[-1]:.1f}, n={len(dry)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "bench/591/replies.json")
