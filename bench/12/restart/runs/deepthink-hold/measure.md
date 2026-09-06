# Task 10 measurement: restart-deepthink

Generated 2026-09-06T16:54:38+00:00.
Chain source: `bench/12/restart/runs/deepthink-hold/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

1 turn(s) with a run id; 1 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r5f75dd59c257 | 16:52:54.726 | speech_end | 99 | 0.393 | 0.000 | 1.703 | 2.689 | 3.586 | 99.957 | 32.56 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 1 | 2.689 | 2.689 | 2.689 | 2.689 | 2.07 |
| eos -> first audio sent | 1 | 3.586 | 3.586 | 3.586 | 3.586 | 5.03 |
| eos -> final | 1 | 0.393 | 0.393 | 0.393 | 0.393 | - |
| send -> first delta (TTFT) | 1 | 1.703 | 1.703 | 1.703 | 1.703 | - |
| first audio -> last audio | 1 | 99.957 | 99.957 | 99.957 | 99.957 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
