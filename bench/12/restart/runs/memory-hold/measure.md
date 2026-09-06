# Task 10 measurement: restart-memory

Generated 2026-09-06T16:56:02+00:00.
Chain source: `bench/12/restart/runs/memory-hold/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

1 turn(s) with a run id; 1 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r28ae40cdb346 | 16:55:42.032 | speech_end | 68 | 0.394 | 0.000 | 11.669 | 13.352 | 15.148 | 5.299 | 7.44 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 1 | 13.352 | 13.352 | 13.352 | 13.352 | 2.07 |
| eos -> first audio sent | 1 | 15.148 | 15.148 | 15.148 | 15.148 | 5.03 |
| eos -> final | 1 | 0.394 | 0.394 | 0.394 | 0.394 | - |
| send -> first delta (TTFT) | 1 | 11.669 | 11.669 | 11.669 | 11.669 | - |
| first audio -> last audio | 1 | 5.299 | 5.299 | 5.299 | 5.299 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
