#!/usr/bin/env python3
"""Task 80, read half (gx10-1): what `head_trim_ms` IS, run rather than argued.

Four hypotheses were put to this script, all about whether `head_trim_ms` is a
position in the clause's waveform or something else:

  (a) quantised/accumulated on the ENGINE's chunk grid -- a count of whole
      chunks withheld rather than a position;
  (b) the point where the first-clause HOLD released, not where the detector
      fired (`BRAIN_DECODE_PACING=first_clause_hold` is live);
  (c) accumulated across chunks, so a head spanning two chunks reports a sum;
  (d) written on a path where the detector never ran.

It drives the SHIPPED `ClauseSilenceTrim` over synthetic PCM. No network, no
engine, no TTS service, no socket -- the class is imported and fed bytes.

Run:  ./.venv/bin/python bench/80/gx10-1/trim_arith_check.py
"""

from __future__ import annotations

import math
import struct
import sys

sys.path.insert(0, "brain/src")

from brain.gateway_voice.tts import (  # noqa: E402
    CLAUSE_TRIM_FRAME_MS,
    CLAUSE_TRIM_HEAD_MAX_MS,
    CLAUSE_TRIM_LEVEL_DBFS,
    CLAUSE_TRIM_PREROLL_MS,
    CLAUSE_TRIM_TAIL_MAX_MS,
    ClauseSilenceTrim,
)

RATE = 24000                 # the trace's own `sample_rate` on every live row
BPMS = RATE * 2 / 1000.0     # 48 bytes per millisecond


def silence(ms: float) -> bytes:
    return b"\x00\x00" * int(RATE * ms / 1000)


def tone(ms: float, dbfs: float) -> bytes:
    """A 300 Hz sine at `dbfs` RMS -- a hard onset, no ramp."""
    amp = 32767.0 * (10.0 ** (dbfs / 20.0)) * math.sqrt(2.0)
    n = int(RATE * ms / 1000)
    return struct.pack(
        f"<{n}h",
        *[int(amp * math.sin(2 * math.pi * 300 * i / RATE)) for i in range(n)],
    )


def cut(pcm: bytes, sizes: list[int], *, head: bool = True):
    """Feed `pcm` through a fresh trim in chunks of the given sizes (cycled)."""
    trim = ClauseSilenceTrim(sample_rate=RATE, enabled=True, head=head)
    out = bytearray()
    at, i = 0, 0
    first_piece = None
    while at < len(pcm):
        size = sizes[i % len(sizes)]
        i += 1
        for piece in trim.feed(pcm[at : at + size]):
            if first_piece is None and piece:
                first_piece = len(piece)
            out += piece
        at += size
    for piece in trim.flush():
        if first_piece is None and piece:
            first_piece = len(piece)
        out += piece
    return trim, bytes(out), first_piece


def main() -> None:
    print("live constants as imported from the shipped module:")
    print(f"  CLAUSE_TRIM_LEVEL_DBFS   = {CLAUSE_TRIM_LEVEL_DBFS}")
    print(f"  CLAUSE_TRIM_PREROLL_MS   = {CLAUSE_TRIM_PREROLL_MS}")
    print(f"  CLAUSE_TRIM_HEAD_MAX_MS  = {CLAUSE_TRIM_HEAD_MAX_MS}")
    print(f"  CLAUSE_TRIM_FRAME_MS     = {CLAUSE_TRIM_FRAME_MS}")
    print(f"  CLAUSE_TRIM_TAIL_MAX_MS  = {CLAUSE_TRIM_TAIL_MAX_MS}")

    # -- (a) and (c): chunk-grid invariance --------------------------------
    # The live engine's chunk is 30720 bytes (640 ms); the HTTP transport
    # splits it as 14474 + 16246 on about half the deliveries. Both, plus
    # extremes, must give the SAME head_trim_ms.
    print("\n(a)/(c) chunk-grid invariance -- head silence 1140 ms, then a "
          "hard -20 dBFS onset")
    pcm = silence(1140) + tone(2000, -20.0)
    for label, sizes in (
        ("engine chunk 30720", [30720]),
        ("split 14474/16246", [14474, 16246]),
        ("tiny 8-byte chunks", [8]),
        ("one 3140 ms chunk", [len(pcm)]),
        ("ragged 7001", [7001]),
    ):
        trim, out, first = cut(pcm, sizes)
        dropped = len(pcm) - len(out)
        print(f"  {label:22s} head_trim_ms={trim.head_trim_ms:<8.1f} "
              f"onset_level_db={trim.onset_level_db} "
              f"bounded={trim.head_trim_bounded} "
              f"dropped_bytes={dropped} first_piece_bytes={first}")
    print(f"  expected head_trim_ms = onset_frame_start - preroll = "
          f"1140 - {CLAUSE_TRIM_PREROLL_MS} = {1140 - CLAUSE_TRIM_PREROLL_MS}")

    # The live clause r1aea5c68d71a#1 recorded head_trim_ms=1100 and its
    # first DELIVERED chunk was 8640 bytes. 1100 ms = 52800 bytes; the engine
    # chunk is 30720, so 52800 = 30720 + 22080 and 30720 - 22080 = 8640.
    trim, out, first = cut(pcm, [30720])
    print(f"\n  live cross-check r1aea5c68d71a#1: recorded first delivered "
          f"chunk 8640 bytes; this reproduction gives {first}")

    # -- resolution: the cut is on the 10 ms FRAME grid, not the chunk grid
    print("\n  frame-grid resolution -- onset walked 10 ms at a time")
    for head_ms in (500, 510, 520, 525, 1145):
        pcm2 = silence(head_ms) + tone(1000, -20.0)
        trim, out, first = cut(pcm2, [30720])
        print(f"    head={head_ms:>5} ms -> head_trim_ms={trim.head_trim_ms:<8.1f} "
              f"dropped={len(pcm2)-len(out)} bytes")

    # -- the bound: it CUTS NOTHING ----------------------------------------
    print("\n  the bound (head silence 2000 ms, no onset before it)")
    pcm3 = silence(2000) + tone(1000, -20.0)
    trim, out, first = cut(pcm3, [30720])
    print(f"    head_trim_ms={trim.head_trim_ms} bounded={trim.head_trim_bounded} "
          f"onset_level_db={trim.onset_level_db} "
          f"bytes_in={len(pcm3)} bytes_out={len(out)} "
          f"dropped={len(pcm3)-len(out)}")
    print("    -> bounded means head_trim_ms == 0.0 and NOTHING is dropped: "
          "the bound sends the clause as it came.")

    # -- the last trim the detector can produce before the bound ------------
    print("\n  the live window of head_trim_ms")
    for head_ms in (1190, 1200, 1210):
        pcm4 = silence(head_ms) + tone(1000, -20.0)
        trim, out, first = cut(pcm4, [30720])
        print(f"    head={head_ms} ms -> head_trim_ms={trim.head_trim_ms} "
              f"bounded={trim.head_trim_bounded} dropped={len(pcm4)-len(out)}")


    # -- the bound is NOT a bound on head_trim_ms --------------------------
    # `_scan_head` scans EVERY frame already in the buffer before it tests the
    # bound, so a crossing past 1200 ms that is already in the buffer is found
    # FIRST and trimmed. The bound therefore only fires when a whole delivery
    # arrives with no crossing anywhere in >= 1200 ms of accumulated frames --
    # which makes its live value a function of the ENGINE'S CHUNK SIZE.
    print("\n  the bound's LIVE value, per delivery size "
          "(live engine chunk = 30720 bytes = 640 ms)")
    for sizes, label in (([30720], "640 ms chunks"),
                         ([14474, 16246], "the split delivery"),
                         ([1 << 30], "whole clause in one delivery")):
        worst, fired = None, None
        for head_ms in range(1180, 4000, 10):
            pcm6 = silence(head_ms) + tone(500, -20.0)
            trim, out, first = cut(pcm6, sizes)
            if trim.head_trim_bounded:
                fired = head_ms
                break
            worst = (head_ms, trim.head_trim_ms)
        where = (f"bound first fires at head={fired} ms" if fired
                 else "bound NEVER fires -- the onset is already in the buffer")
        print(f"    {label:30s} largest UNBOUNDED trim: "
              f"head={worst[0]} ms -> head_trim_ms={worst[1]} ({where})")
    print("    -> CLAUSE_TRIM_HEAD_MAX_MS=1200 is the bound on the SCAN, "
          "not on the cut.")

    # -- (d) and the deployed path: hold OFF -------------------------------
    print("\n(d) the DEPLOYED path today, BRAIN_CLAUSE_TRIM_HEAD=0 (head=False)")
    trim, out, first = cut(pcm, [30720], head=False)
    print(f"    head_trim_ms={trim.head_trim_ms} bounded={trim.head_trim_bounded} "
          f"onset_level_db={trim.onset_level_db} "
          f"dropped={len(pcm)-len(out)}")
    print("    -> the LEVEL is still measured, the POSITION is not: "
          "head_trim_ms is written 0.0 whatever the onset's position was.")

    # -- what a sub-threshold leading phoneme does -------------------------
    print("\n  a quiet leading phoneme the detector cannot see "
          "(300 ms at the given RMS, then a -20 dBFS body)")
    for quiet_db in (-42.0, -48.0, -52.0, -56.0, -60.0):
        pcm5 = silence(400) + tone(300, quiet_db) + tone(1000, -20.0)
        trim, out, first = cut(pcm5, [30720])
        print(f"    leading {quiet_db:>6} dBFS -> head_trim_ms="
              f"{trim.head_trim_ms:<8.1f} onset_level_db={trim.onset_level_db} "
              f"(the quiet 300 ms is "
              f"{'KEPT' if trim.head_trim_ms <= 400 else 'CUT'})")


if __name__ == "__main__":
    main()
