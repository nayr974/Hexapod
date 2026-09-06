# Task 10 measurement: addendum-first-clause-hold

Generated 2026-09-06T14:31:41+00:00.
Chain source: `bench/11/addendum/runs/first_clause_hold/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788704613' --until '@1788705099'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r11167eb508ff | 14:24:33.468 | speech_end | 35 | 0.393 | 0.000 | 1.199 | 2.081 | 2.877 | 0.918 | 1.88 | driven |
| r573af2d1bc62 | 14:24:50.998 | speech_end | 73 | 0.393 | 0.000 | 2.588 | 3.047 | 4.771 | 25.258 | 22.40 | driven |
| r7aae4cf1ea41 | 14:25:32.567 | speech_end | 53 | 0.393 | 0.000 | 1.190 | 3.168 | 4.413 | 14.409 | 14.04 | driven |
| rb927f6ff9d28 | 14:26:02.493 | speech_end | 38 | 0.393 | 0.000 | 1.053 | 2.751 | 3.650 | 27.584 | 24.12 | driven |
| rd5bb1586fdd7 | 14:26:46.118 | speech_end | 64 | 0.393 | 0.000 | 1.895 | 2.883 | 3.795 | 10.338 | 10.28 | driven |
| rd0b06008083d | 14:27:11.487 | speech_end | 47 | 0.393 | 0.000 | 1.195 | 3.085 | 3.991 | 17.553 | 16.36 | driven |
| r54ab01bfd6ab | 14:27:43.488 | speech_end | 26 | 0.393 | 0.000 | 0.335 | 2.043 | 2.945 | 11.116 | 11.52 | driven |
| rdf5af68df2ec | 14:28:07.688 | speech_end | 25 | 0.365 | 0.000 | 0.321 | 1.113 | 1.913 | 0.755 | 1.64 | driven |
| r369830a8ac97 | 14:28:24.023 | speech_end | 84 | 0.413 | 0.000 | 2.099 | 4.528 | 6.794 | 16.011 | 14.80 | driven |
| rc6aec1dbf6a9 | 14:29:00.013 | speech_end | 67 | 0.396 | 0.000 | 1.905 | 2.408 | 3.312 | 21.639 | 19.80 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.883 | 4.528 | 1.113 | 4.528 | 2.07 |
| eos -> first audio sent | 10 | 3.795 | 6.794 | 1.913 | 6.794 | 5.03 |
| eos -> final | 10 | 0.393 | 0.413 | 0.365 | 0.413 | - |
| send -> first delta (TTFT) | 10 | 1.199 | 2.588 | 0.321 | 2.588 | - |
| first audio -> last audio | 10 | 16.011 | 27.584 | 0.755 | 27.584 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r11167eb508ff | 14:24:38.275 | 3.21 | 22 | 1 | 844 | 94 | 2 | 517 | 0 | yes |
| r573af2d1bc62 | 14:25:25.187 | 31.20 | 386 | 3 | 24069 | 1120 | 89 | 3693 | 0 | yes |
| r7aae4cf1ea41 | 14:25:54.179 | 20.02 | 266 | 1 | 13592 | 702 | 22 | 1183 | 0 | yes |
| rb927f6ff9d28 | 14:26:38.399 | 34.45 | 461 | 1 | 26467 | 1206 | 107 | 4242 | 128 | yes |
| rd5bb1586fdd7 | 14:27:02.144 | 13.73 | 107 | 3 | 9727 | 514 | 16 | 1184 | 0 | yes |
| rd0b06008083d | 14:27:36.255 | 23.17 | 299 | 2 | 16694 | 818 | 28 | 3138 | 0 | yes |
| r54ab01bfd6ab | 14:27:59.807 | 15.58 | 179 | 2 | 10507 | 576 | 18 | 1189 | 0 | yes |
| rdf5af68df2ec | 14:28:11.262 | 2.88 | 22 | 1 | 687 | 82 | 2 | 537 | 0 | yes |
| r632ea2206044 | 14:28:31.038 | 19.19 | 170 | 1 | 16656 | 658 | 21 | 3679 | 0 | no |
| r369830a8ac97 | 14:28:49.664 | 23.11 | 244 | 2 | 14953 | 740 | 23 | 1913 | 0 | yes |
| rc6aec1dbf6a9 | 14:29:28.895 | 26.57 | 224 | 2 | 20497 | 990 | 80 | 3690 | 256 | yes |
| rf9e0a929f0f8 | 14:29:38.300 | 4.78 | 25 | 0 | 2251 | 106 | 2 | 1162 | 128 | no |
| racaa3befe126 | 14:30:03.773 | 4.61 | 17 | 1 | 2133 | 102 | 2 | 1150 | 0 | no |

- **underrun_chunks** over the 10 joined turns: total 18, p50 2, p95 3, max 3
- **behind_ms** over the 10 joined turns: total 138037, p50 14953, p95 26467, max 26467
- **wall_s** over the 10 joined turns: total 193.92, p50 23.11, p95 34.45, max 34.45
- **chunks** over the 10 joined turns: total 6842, p50 740, p95 1206, max 1206
- **slow** over the 10 joined turns: total 387, p50 23, p95 107, max 107

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r11167eb508ff | 2.081 | 2.877 | 0.918 | 3.21 | 1 | 844 | 2/94 |
| r573af2d1bc62 | 3.047 | 4.771 | 25.258 | 31.20 | 3 | 24069 | 89/1120 |
| r7aae4cf1ea41 | 3.168 | 4.413 | 14.409 | 20.02 | 1 | 13592 | 22/702 |
| rb927f6ff9d28 | 2.751 | 3.650 | 27.584 | 34.45 | 1 | 26467 | 107/1206 |
| rd5bb1586fdd7 | 2.883 | 3.795 | 10.338 | 13.73 | 3 | 9727 | 16/514 |
| rd0b06008083d | 3.085 | 3.991 | 17.553 | 23.17 | 2 | 16694 | 28/818 |
| r54ab01bfd6ab | 2.043 | 2.945 | 11.116 | 15.58 | 2 | 10507 | 18/576 |
| rdf5af68df2ec | 1.113 | 1.913 | 0.755 | 2.88 | 1 | 687 | 2/82 |
| r369830a8ac97 | 4.528 | 6.794 | 16.011 | 23.11 | 2 | 14953 | 23/740 |
| rc6aec1dbf6a9 | 2.408 | 3.312 | 21.639 | 26.57 | 2 | 20497 | 80/990 |
