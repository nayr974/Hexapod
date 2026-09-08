# Task 10 measurement: 22-fabric

Generated 2026-09-08T02:24:47+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/22/turn/22-fabric/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788834163' --until '@1788834345'"   # read-only
```

1 turn(s) with a run id; 1 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r498ead9a79be | 02:23:43.811 | speech_end | 35 | 0.393 | 0.000 | 0.346 | 1.019 | 1.705 | 0.538 | 1.40 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 1 | 1.019 | 1.019 | 1.019 | 1.019 | 2.07 |
| eos -> first audio sent | 1 | 1.705 | 1.705 | 1.705 | 1.705 | 5.03 |
| eos -> final | 1 | 0.393 | 0.393 | 0.393 | 0.393 | - |
| send -> first delta (TTFT) | 1 | 0.346 | 0.346 | 0.346 | 0.346 | - |
| first audio -> last audio | 1 | 0.538 | 0.538 | 0.538 | 0.538 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r498ead9a79be | 02:23:46.930 | 2.38 | 12 | 1 | 504 | 72 | 1 | 523 | 0 | yes |

- **underrun_chunks** over the 1 joined turns: total 1, p50 1, p95 1, max 1
- **behind_ms** over the 1 joined turns: total 504, p50 504, p95 504, max 504
- **wall_s** over the 1 joined turns: total 2.38, p50 2.38, p95 2.38, max 2.38
- **chunks** over the 1 joined turns: total 72, p50 72, p95 72, max 72
- **slow** over the 1 joined turns: total 1, p50 1, p95 1, max 1

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r498ead9a79be | 1.019 | 1.705 | 0.538 | 2.38 | 1 | 504 | 1/72 |
