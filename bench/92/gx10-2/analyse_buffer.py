#!/usr/bin/env python3
"""Task 92 Part B: the buffer side, from A.1's per-chunk stamps.

THE BOUND, NOT THE LIVE RATE. This says what underrun exposure each chunk_size
CARRIES on a quiet box with a perfect network: the Pi's own jitter, the
network, and anything else the body does are not in it. The live number is
body 0.8.4's `underruns_speech` after a change, and that change is gx10-1's.

Two live bounds, read from the source rather than taken on trust:
  SEND_AHEAD_MAX_S   2.0   brain/src/brain/gateway_voice/protocol.py:111
  SPEAKER_HIGH_WATER_S 3.0 brain/src/brain/gateway_voice/gates.py:626

The pacer means the buffer can never hold more than SEND_AHEAD_MAX_S of lead,
so a fast burst cannot build an unlimited cushion. The simulation below applies
that ceiling as the audio arrives, which is why its minimum can be lower than
the uncapped one.
"""
import json, pathlib, statistics as st, sys

IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/92/gx10-2")
SR = 24000
SEND_AHEAD_MAX_S = 2.0
SPEAKER_HIGH_WATER_S = 3.0
#: The codec runs at 12.5 steps a second (results 72/78), so a chunk of N steps
#: is N/12.5 seconds of audio. THE CHUNK COUNT IS DERIVED FROM THIS, not from
#: the number of HTTP reads: `read(8192)` returns transport-sized pieces, and
#: the first version of this script reported "30 chunks, 0.168 s" for ALL THREE
#: settings, which is what an 8 KB read granularity looks like when it is
#: mistaken for a chunk boundary. A chunk count that does not change with
#: chunk_size is wrong on its face.
CODEC_STEPS_PER_S = 12.5


def capped_lead_min(arrivals, first_ms, cap=SEND_AHEAD_MAX_S):
    """Simulate the buffer with the pacer's ceiling applied.

    lead is seconds of audio held. It drains at real time and fills as chunks
    land, but never exceeds `cap`, because the brain stops sending ahead there.
    """
    lead, prev_ms, prev_bytes, worst = 0.0, first_ms, 0, None
    for ms, nbytes in arrivals:
        lead -= (ms - prev_ms) / 1000.0
        lead += (nbytes - prev_bytes) / 2 / SR
        lead = min(lead, cap)
        if worst is None or lead < worst:
            worst = lead
        prev_ms, prev_bytes = ms, nbytes
    return round(worst if worst is not None else 0.0, 3)


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else None


def main():
    data = json.loads((IDX / "A1-renders.json").read_text())
    table, per_clause = {}, {}
    for cs, rows in sorted(data.items(), key=lambda kv: int(kv[0])):
        fb = [r["first_byte_ms"] for r in rows]
        chunk_audio_s = int(cs) / CODEC_STEPS_PER_S
        chunks = [max(1, round(r["audio_s"] / chunk_audio_s)) for r in rows]
        chunk_s = [chunk_audio_s] * len(rows)
        reads = [r["n_arrivals"] for r in rows]
        raw_min = [r["buffer_min_s"] for r in rows]
        capped = [capped_lead_min(r["arrivals"], r["first_byte_ms"]) for r in rows]
        late = [r["late_chunks"] for r in rows]
        table[cs] = {
            "first_byte_p50_ms": pct(fb, 0.5), "first_byte_max_ms": max(fb),
            "chunks_per_clause_p50": pct(chunks, 0.5),
            "chunk_seconds": round(chunk_audio_s, 3),
            "http_reads_p50": pct(reads, 0.5),
            "buffer_min_s_worst": min(raw_min),
            "buffer_min_s_p50": round(pct(raw_min, 0.5), 3),
            "capped_min_s_worst": min(capped),
            "capped_min_s_p50": round(pct(capped, 0.5), 3),
            "late_chunks_total": sum(late),
            "clauses_with_a_late_chunk": sum(1 for x in late if x),
            "audio_s_total": round(sum(r["audio_s"] for r in rows), 2),
        }
        per_clause[cs] = [{"i": r["i"], "chars": r["chars"],
                           "first_byte_ms": r["first_byte_ms"],
                           "audio_s": r["audio_s"], "arrivals": r["n_arrivals"],
                           "chunks": ch,
                           "buffer_min_s": r["buffer_min_s"],
                           "capped_min_s": c, "late": r["late_chunks"]}
                          for r, c, ch in zip(rows, capped, chunks)]
    print(f"  {'cs':>3} {'fb p50':>8} {'fb max':>8} {'chunks':>7} {'chunk s':>8} "
          f"{'bufmin':>8} {'capped':>8} {'late':>5} {'clauses late':>13}")
    for cs, t in table.items():
        print(f"  {cs:>3} {t['first_byte_p50_ms']:8.1f} {t['first_byte_max_ms']:8.1f} "
              f"{t['chunks_per_clause_p50']:7d} {t['chunk_seconds']:8.3f} "
              f"{t['buffer_min_s_worst']:+8.3f} {t['capped_min_s_worst']:+8.3f} "
              f"{t['late_chunks_total']:5d} {t['clauses_with_a_late_chunk']:13d}")
    (IDX / "B-buffer.json").write_text(json.dumps(
        {"bounds": {"SEND_AHEAD_MAX_S": SEND_AHEAD_MAX_S,
                    "SPEAKER_HIGH_WATER_S": SPEAKER_HIGH_WATER_S},
         "by_setting": table, "per_clause": per_clause}, indent=2) + "\n")
    print(f"\n  wrote {IDX/'B-buffer.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
