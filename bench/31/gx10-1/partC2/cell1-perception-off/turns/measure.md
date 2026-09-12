# Task 10 measurement: c2-cell1-perception-off

Generated 2026-09-12T04:29:15+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/31/gx10-1/partC2/cell1-perception-off/turns/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

3 turn(s) with a run id; 0 spoken by the Pi's driven socket, 3 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rf1d5333876db | 04:25:45.160 | speech_end | 35 | 0.395 | 0.000 | 0.574 | 1.722 | 2.320 | 29.170 | 32.76 | drive |
| r00ba78fc87fb | 04:26:53.222 | speech_end | 53 | 0.394 | 0.000 | 0.348 | 0.907 | 1.513 | 0.936 | 1.88 | drive |
| rc5fc630810ea | 04:27:26.210 | speech_end | 64 | 0.394 | 0.000 | -17.178 | -16.160 | -15.524 | 24.689 | 27.84 | drive |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 3 | 0.907 | 1.722 | -16.160 | 1.722 | 2.07 |
| eos -> first audio sent | 3 | 1.513 | 2.320 | -15.524 | 2.320 | 5.03 |
| eos -> final | 3 | 0.394 | 0.395 | 0.394 | 0.395 | - |
| send -> first delta (TTFT) | 3 | 0.348 | 0.574 | -17.178 | 0.574 | - |
| first audio -> last audio | 3 | 24.689 | 29.170 | 0.936 | 29.170 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
