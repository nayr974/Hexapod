# Task 10 measurement: c2-cell1-perception-off

Generated 2026-09-12T04:32:17+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/31/gx10-1/partC2/cell1-perception-off/turns-attempt2/store-snapshot.sqlite (no Pi journal; re-run pi_summary.py --ssh)`.

0 turn(s) with a run id; 0 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 0 | - | - | - | - | 2.07 |
| eos -> first audio sent | 0 | - | - | - | - | 5.03 |
| eos -> final | 0 | - | - | - | - | - |
| send -> first delta (TTFT) | 0 | - | - | - | - | - |
| first audio -> last audio | 0 | - | - | - | - | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._
