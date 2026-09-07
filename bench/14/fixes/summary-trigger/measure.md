# Task 10 measurement: summary-trigger2

Generated 2026-09-07T00:12:33+00:00.
Chain source: `bench/14/fixes/summary-trigger/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

2 turn(s) with a run id; 2 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r54698fe0a8a5 | 00:11:52.732 | speech_end | 64 | 0.365 | 0.000 | 1.616 | 2.390 | 3.292 | 9.120 | 6.64 | driven |
| rc3b20958bb4a | 00:12:16.341 | speech_end | 47 | 0.393 | 0.000 | 0.415 | 2.430 | 3.338 | 13.217 | 10.24 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 2 | 2.430 | 2.430 | 2.390 | 2.430 | 2.07 |
| eos -> first audio sent | 2 | 3.338 | 3.338 | 3.292 | 3.338 | 5.03 |
| eos -> final | 2 | 0.393 | 0.393 | 0.365 | 0.393 | - |
| send -> first delta (TTFT) | 2 | 1.616 | 1.616 | 0.415 | 1.616 | - |
| first audio -> last audio | 2 | 13.217 | 13.217 | 9.120 | 13.217 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
