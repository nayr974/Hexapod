# Task 10 measurement: reboot

Generated 2026-09-08T02:48:26+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/22/turn/reboot/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788835560' --until '@1788835742'"   # read-only
```

1 turn(s) with a run id; 1 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r6bccef852ea2 | 02:47:00.274 | speech_end | 35 | 0.394 | 0.000 | 0.989 | 1.862 | 2.637 | 22.271 | 24.00 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 1 | 1.862 | 1.862 | 1.862 | 1.862 | 2.07 |
| eos -> first audio sent | 1 | 2.637 | 2.637 | 2.637 | 2.637 | 5.03 |
| eos -> final | 1 | 0.394 | 0.394 | 0.394 | 0.394 | - |
| send -> first delta (TTFT) | 1 | 0.989 | 0.989 | 0.989 | 0.989 | - |
| first audio -> last audio | 1 | 22.271 | 22.271 | 22.271 | 22.271 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r6bccef852ea2 | 02:47:28.864 | 27.20 | 409 | 1 | 21079 | 1226 | 59 | 2582 | 0 | yes |

- **underrun_chunks** over the 1 joined turns: total 1, p50 1, p95 1, max 1
- **behind_ms** over the 1 joined turns: total 21079, p50 21079, p95 21079, max 21079
- **wall_s** over the 1 joined turns: total 27.2, p50 27.2, p95 27.2, max 27.2
- **chunks** over the 1 joined turns: total 1226, p50 1226, p95 1226, max 1226
- **slow** over the 1 joined turns: total 59, p50 59, p95 59, max 59

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r6bccef852ea2 | 1.862 | 2.637 | 22.271 | 27.20 | 1 | 21079 | 59/1226 |
