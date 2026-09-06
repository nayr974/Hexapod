# Task 10 measurement: d-paced

Generated 2026-09-06T10:17:11+00:00.
Chain source: `bench/10/runs/d-paced/chain.json`.

```
# parsed from bench/10/runs/d-paced/pi-journal.txt
```

2 turn(s) with a run id; 2 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r53ddf690b874 | 10:02:06.869 | speech_end | 35 | 0.393 | 0.000 | 0.263 | 0.981 | 4.559 | 6.031 | 8.20 | driven |
| r6e7fe784f159 | 10:02:41.877 | first_delta | - | - | - | - | -12.249 | -8.537 | 89.981 | 53.16 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 2 | 0.981 | 0.981 | -12.249 | 0.981 | 2.07 |
| eos -> first audio sent | 2 | 4.559 | 4.559 | -8.537 | 4.559 | 5.03 |
| eos -> final | 1 | 0.393 | 0.393 | 0.393 | 0.393 | - |
| send -> first delta (TTFT) | 1 | 0.263 | 0.263 | 0.263 | 0.263 | - |
| first audio -> last audio | 2 | 89.981 | 89.981 | 6.031 | 89.981 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r53ddf690b874 | 10:02:19.623 | 12.09 | 81 | 0 | 5600 | 410 | 12 | 565 | 128 | yes |
| r6e7fe784f159 | 10:04:23.927 | 102.04 | 675 | 0 | 25246 | 1990 | 578 | 74 | 48128 | yes |
| r7494ed22b522 | 10:04:37.880 | 128.44 | 176 | 0 | 112811 | 2658 | 282 | 36970 | 48256 | no |

- **underrun_chunks** over the 2 joined turns: total 0, p50 0, p95 0, max 0
- **behind_ms** over the 2 joined turns: total 30846, p50 25246, p95 25246, max 25246
- **wall_s** over the 2 joined turns: total 114.13, p50 102.04, p95 102.04, max 102.04
- **chunks** over the 2 joined turns: total 2400, p50 1990, p95 1990, max 1990
- **slow** over the 2 joined turns: total 590, p50 578, p95 578, max 578

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r53ddf690b874 | 0.981 | 4.559 | 6.031 | 12.09 | 0 | 5600 | 12/410 |
| r6e7fe784f159 | -12.249 | -8.537 | 89.981 | 102.04 | 0 | 25246 | 578/1990 |
