# Task 10 measurement: task26

Generated 2026-09-10T20:10:38+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1789070636' --until '@1789071102'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r837a07879255 | 20:04:56.200 | speech_end | 35 | 0.393 | 0.000 | 0.935 | 1.935 | 2.844 | 10.643 | 12.08 | driven |
| r4bf24433d84a | 20:05:23.329 | speech_end | 73 | 0.394 | 0.000 | 0.881 | 1.976 | 2.583 | 9.542 | 10.56 | driven |
| r333169982938 | 20:05:46.819 | speech_end | 53 | 0.368 | 0.000 | 0.693 | 1.514 | 2.350 | 10.917 | 11.92 | driven |
| r081af40f5169 | 20:06:10.985 | speech_end | 38 | 0.394 | 0.000 | 0.943 | 1.563 | 2.391 | 7.835 | 8.52 | driven |
| r0529ae5b23a3 | 20:06:33.490 | speech_end | 64 | 0.393 | 0.000 | 0.697 | 1.926 | 2.749 | 10.341 | 11.60 | driven |
| rae7b2448d51b | 20:06:57.900 | speech_end | 46 | 0.393 | 0.000 | 0.729 | 1.498 | 2.252 | 9.348 | 10.12 | driven |
| r86cf4124a9f7 | 20:07:19.979 | speech_end | 26 | 0.394 | 0.000 | 0.792 | 1.488 | 2.328 | 31.526 | 34.24 | driven |
| r067fda507b13 | 20:08:16.439 | first_delta | - | - | - | - | 0.512 | 2.878 | 29.190 | 16.52 | driven |
| r5e3be6ea35a9 | 20:08:55.815 | speech_end | 84 | 0.394 | 0.000 | 0.731 | 1.504 | 2.261 | 28.634 | 31.16 | driven |
| r8cce1519ca6b | 20:09:39.945 | speech_end | 67 | 0.393 | 0.000 | 0.797 | 1.345 | 2.221 | 55.008 | 58.84 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 1.514 | 1.976 | 0.512 | 1.976 | 2.07 |
| eos -> first audio sent | 10 | 2.391 | 2.878 | 2.221 | 2.878 | 5.03 |
| eos -> final | 9 | 0.393 | 0.394 | 0.368 | 0.394 | - |
| send -> first delta (TTFT) | 9 | 0.792 | 0.943 | 0.693 | 0.943 | - |
| first audio -> last audio | 10 | 10.917 | 55.008 | 7.835 | 55.008 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r837a07879255 | 20:05:12.054 | 14.52 | 165 | 2 | 10087 | 621 | 19 | 1182 | 0 | yes |
| r4bf24433d84a | 20:05:37.718 | 13.10 | 141 | 0 | 9052 | 540 | 16 | 1252 | 0 | yes |
| r333169982938 | 20:06:02.871 | 14.98 | 182 | 0 | 10383 | 610 | 19 | 1288 | 256 | yes |
| r081af40f5169 | 20:06:22.901 | 10.57 | 90 | 1 | 7431 | 437 | 13 | 1180 | 256 | yes |
| r0529ae5b23a3 | 20:06:49.077 | 14.48 | 164 | 0 | 9776 | 592 | 18 | 1238 | 256 | yes |
| rae7b2448d51b | 20:07:11.668 | 12.64 | 167 | 1 | 8870 | 518 | 17 | 1245 | 0 | yes |
| r86cf4124a9f7 | 20:08:00.947 | 39.77 | 513 | 1 | 29746 | 1752 | 283 | 2147 | 320 | yes |
| rccdb31cf6404 | 20:08:44.528 | 37.38 | 342 | 4 | 33603 | 1261 | 52 | 5785 | 0 | no |
| r067fda507b13 | 20:09:01.296 | 44.85 | 198 | 1 | 9289 | 844 | 211 | 72 | 0 | yes |
| r5e3be6ea35a9 | 20:09:33.298 | 36.35 | 444 | 1 | 23912 | 1597 | 241 | 1601 | 288 | yes |

- **underrun_chunks** over the 9 joined turns: total 7, p50 1, p95 2, max 2
- **behind_ms** over the 9 joined turns: total 118546, p50 9776, p95 29746, max 29746
- **wall_s** over the 9 joined turns: total 201.26, p50 14.52, p95 44.85, max 44.85
- **chunks** over the 9 joined turns: total 7511, p50 610, p95 1752, max 1752
- **slow** over the 9 joined turns: total 837, p50 19, p95 283, max 283

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r837a07879255 | 1.935 | 2.844 | 10.643 | 14.52 | 2 | 10087 | 19/621 |
| r4bf24433d84a | 1.976 | 2.583 | 9.542 | 13.10 | 0 | 9052 | 16/540 |
| r333169982938 | 1.514 | 2.350 | 10.917 | 14.98 | 0 | 10383 | 19/610 |
| r081af40f5169 | 1.563 | 2.391 | 7.835 | 10.57 | 1 | 7431 | 13/437 |
| r0529ae5b23a3 | 1.926 | 2.749 | 10.341 | 14.48 | 0 | 9776 | 18/592 |
| rae7b2448d51b | 1.498 | 2.252 | 9.348 | 12.64 | 1 | 8870 | 17/518 |
| r86cf4124a9f7 | 1.488 | 2.328 | 31.526 | 39.77 | 1 | 29746 | 283/1752 |
| r067fda507b13 | 0.512 | 2.878 | 29.190 | 44.85 | 1 | 9289 | 211/844 |
| r5e3be6ea35a9 | 1.504 | 2.261 | 28.634 | 36.35 | 1 | 23912 | 241/1597 |
| r8cce1519ca6b | 1.345 | 2.221 | 55.008 | - | - | - | - |
