# Task 10 measurement: c2-cell2-perception-on-room-empty

Generated 2026-09-12T05:02:09+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/31/gx10-1/partC2/cell2-perception-on-room-empty/turns-attempt2/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

7 turn(s) with a run id; 0 spoken by the Pi's driven socket, 7 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r423c93a2be4b | 04:59:37.150 | speech_end | 37 | 0.394 | 0.000 | -2.298 | -1.459 | -0.866 | 5.166 | 7.20 | drive |
| r9b378a8c394f | 04:59:52.611 | speech_end | 53 | 0.396 | 0.000 | 0.645 | 1.243 | 3.215 | 0.931 | 1.88 | drive |
| r42b9b3e0e6dc | 05:00:24.081 | speech_end | 64 | 0.394 | 0.000 | 0.617 | 1.123 | 1.719 | 0.762 | 1.64 | drive |
| r0ea04aa5f852 | 05:00:39.370 | speech_end | 47 | 0.368 | 0.000 | 0.706 | 1.193 | 1.796 | 0.769 | 1.64 | drive |
| r2216272363f4 | 05:00:53.770 | speech_end | 26 | 0.396 | 0.000 | 0.758 | 1.283 | 1.898 | 0.765 | 1.64 | drive |
| rc64df7b216c4 | 05:01:09.651 | speech_end | 25 | 0.398 | 0.000 | 0.813 | 1.340 | 1.930 | 0.763 | 1.64 | drive |
| r0e6db08dfae3 | 05:01:46.858 | speech_end | 67 | 0.407 | 0.000 | -4.772 | -3.097 | 0.443 | 18.725 | 24.48 | drive |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 7 | 1.193 | 1.340 | -3.097 | 1.340 | 2.07 |
| eos -> first audio sent | 7 | 1.796 | 3.215 | -0.866 | 3.215 | 5.03 |
| eos -> final | 7 | 0.396 | 0.407 | 0.368 | 0.407 | - |
| send -> first delta (TTFT) | 7 | 0.645 | 0.813 | -4.772 | 0.813 | - |
| first audio -> last audio | 7 | 0.769 | 18.725 | 0.762 | 18.725 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
