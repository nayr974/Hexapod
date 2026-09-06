# Task 10 measurement: appraiser-off

Generated 2026-09-06T23:17:08+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-off/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788736129' --until '@1788736747'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r7c53b85ae5ec | 23:09:49.348 | speech_end | 35 | 0.393 | 0.000 | 2.181 | 3.085 | 3.993 | 11.444 | 4.64 | driven |
| rc4a12261772d | 23:10:32.554 | first_delta | - | - | - | - | 0.687 | 11.942 | 2.388 | 2.12 | driven |
| r300a37b906d7 | 23:10:58.049 | speech_end | 54 | 0.408 | 0.000 | 3.153 | 4.322 | 8.023 | 38.457 | 17.28 | driven |
| r1d6638b58a5d | 23:12:20.675 | first_delta | - | - | - | - | 0.934 | 8.466 | 35.583 | 5.04 | driven |
| r54474b8e3c53 | 23:13:17.120 | speech_end | 64 | 0.403 | 0.000 | 4.260 | 5.836 | 7.704 | 5.369 | 3.68 | driven |
| r534bd6bfe0e8 | 23:13:52.089 | speech_end | 47 | 0.397 | 0.000 | 3.095 | 4.897 | 8.594 | 27.362 | 12.48 | driven |
| rf5c353be4a45 | 23:14:38.569 | speech_end | 25 | 0.369 | 0.000 | 2.643 | 3.521 | 4.440 | 32.801 | 13.84 | driven |
| rf0b177074830 | 23:15:40.062 | first_delta | - | - | - | - | 0.883 | 5.951 | 35.180 | 10.60 | driven |
| rb3f94f5900f5 | 23:16:15.523 | speech_end | 84 | 0.412 | 0.000 | 4.236 | 6.939 | 10.657 | 25.273 | 11.48 | driven |
| r7602a21e3ad3 | 23:17:04.613 | speech_end | 67 | 0.393 | 0.000 | 1.331 | - | - | - | 0.00 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 3.521 | 6.939 | 0.687 | 6.939 | 2.07 |
| eos -> first audio sent | 9 | 8.023 | 11.942 | 3.993 | 11.942 | 5.03 |
| eos -> final | 7 | 0.397 | 0.412 | 0.369 | 0.412 | - |
| send -> first delta (TTFT) | 7 | 3.095 | 4.260 | 1.331 | 4.260 | - |
| first audio -> last audio | 9 | 27.362 | 38.457 | 2.388 | 38.457 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r7c53b85ae5ec | 23:10:05.628 | 13.69 | 43 | 3 | 11223 | 232 | 6 | 3676 | 128 | yes |
| r374dbbdea486 | 23:10:55.737 | 37.32 | 184 | 6 | 31796 | 602 | 19 | 9782 | 0 | no |
| rc4a12261772d | 23:10:55.746 | 23.18 | 25 | 6 | 0 | 0 | 0 | 0 | 0 | yes |
| r300a37b906d7 | 23:11:45.144 | 43.52 | 245 | 6 | 37496 | 864 | 27 | 3696 | 0 | yes |
| r1d6638b58a5d | 23:13:22.933 | 62.25 | 68 | 0 | 0 | 94 | 0 | 0 | 0 | yes |
| r54474b8e3c53 | 23:13:40.858 | 19.06 | 181 | 2 | 5190 | 184 | 5 | 1200 | 0 | yes |
| rf4bb25cb410b | 23:13:51.014 | 114.94 | 408 | 2 | 97462 | 1612 | 53 | 10115 | 0 | no |
| r534bd6bfe0e8 | 23:14:28.853 | 33.26 | 198 | 7 | 26650 | 624 | 20 | 3709 | 0 | yes |
| rf5c353be4a45 | 23:15:16.466 | 34.87 | 198 | 5 | 32045 | 692 | 21 | 3748 | 0 | yes |
| rb7c1fdb8a1af | 23:16:03.442 | 34.34 | 117 | 2 | 31029 | 420 | 13 | 9828 | 0 | no |
| rf0b177074830 | 23:16:22.001 | 41.93 | 146 | 0 | 17354 | 530 | 12 | 3718 | 128 | yes |
| rb3f94f5900f5 | 23:16:52.276 | 32.09 | 175 | 4 | 24572 | 574 | 18 | 3708 | 128 | yes |
| r7602a21e3ad3 | 23:17:06.411 | 0.06 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 33, p50 4, p95 7, max 7
- **behind_ms** over the 10 joined turns: total 154530, p50 17354, p95 37496, max 37496
- **wall_s** over the 10 joined turns: total 303.91, p50 33.26, p95 62.25, max 62.25
- **chunks** over the 10 joined turns: total 3794, p50 530, p95 864, max 864
- **slow** over the 10 joined turns: total 109, p50 12, p95 27, max 27

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r7c53b85ae5ec | 3.085 | 3.993 | 11.444 | 13.69 | 3 | 11223 | 6/232 |
| rc4a12261772d | 0.687 | 11.942 | 2.388 | 23.18 | 6 | 0 | 0/0 |
| r300a37b906d7 | 4.322 | 8.023 | 38.457 | 43.52 | 6 | 37496 | 27/864 |
| r1d6638b58a5d | 0.934 | 8.466 | 35.583 | 62.25 | 0 | 0 | 0/94 |
| r54474b8e3c53 | 5.836 | 7.704 | 5.369 | 19.06 | 2 | 5190 | 5/184 |
| r534bd6bfe0e8 | 4.897 | 8.594 | 27.362 | 33.26 | 7 | 26650 | 20/624 |
| rf5c353be4a45 | 3.521 | 4.440 | 32.801 | 34.87 | 5 | 32045 | 21/692 |
| rf0b177074830 | 0.883 | 5.951 | 35.180 | 41.93 | 0 | 17354 | 12/530 |
| rb3f94f5900f5 | 6.939 | 10.657 | 25.273 | 32.09 | 4 | 24572 | 18/574 |
| r7602a21e3ad3 | - | - | - | 0.06 | 0 | 0 | 0/0 |
