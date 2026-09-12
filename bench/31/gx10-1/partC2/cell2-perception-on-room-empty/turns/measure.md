# Task 10 measurement: c2-cell2-perception-on-room-empty

Generated 2026-09-12T04:58:50+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/31/gx10-1/partC2/cell2-perception-on-room-empty/turns/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

7 turn(s) with a run id; 0 spoken by the Pi's driven socket, 7 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r93ad60a5f9e9 | 04:56:40.411 | speech_end | 53 | 0.396 | 0.000 | 0.400 | 0.958 | 1.589 | 0.950 | 1.88 | drive |
| r939d89f1db06 | 04:56:55.456 | speech_end | 38 | 0.367 | 0.000 | 0.429 | 1.256 | 1.841 | 2.518 | 3.88 | drive |
| rc1fc9f4c4fcc | 04:57:15.162 | speech_end | 64 | 0.365 | 0.000 | 0.456 | 0.943 | 1.559 | 0.754 | 1.64 | drive |
| r894b5a34f45a | 04:57:31.732 | speech_end | 47 | 0.367 | 0.000 | 0.458 | 1.315 | 2.358 | 3.205 | 3.80 | drive |
| rc9a484fdcfb4 | 04:57:50.211 | speech_end | 25 | 0.399 | 0.000 | 0.462 | 0.986 | 1.588 | 0.762 | 1.64 | drive |
| rb9a0921e8009 | 04:58:08.411 | speech_end | 36 | 0.408 | 0.000 | -2.201 | -1.198 | -0.602 | 4.826 | 6.72 | drive |
| rc449e2f29a37 | 04:58:27.165 | speech_end | 84 | 0.399 | 0.000 | 0.515 | 1.076 | 1.679 | 0.930 | 1.88 | drive |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 7 | 0.986 | 1.315 | -1.198 | 1.315 | 2.07 |
| eos -> first audio sent | 7 | 1.589 | 2.358 | -0.602 | 2.358 | 5.03 |
| eos -> final | 7 | 0.396 | 0.408 | 0.365 | 0.408 | - |
| send -> first delta (TTFT) | 7 | 0.456 | 0.515 | -2.201 | 0.515 | - |
| first audio -> last audio | 7 | 0.950 | 4.826 | 0.754 | 4.826 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
