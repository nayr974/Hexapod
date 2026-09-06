# Task 10 measurement: partf-continuous

Generated 2026-09-06T13:15:16+00:00.
Chain source: `bench/11/partF/runs/continuous/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788700004' --until '@1788700606'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rdf632f09fe8b | 13:07:44.904 | speech_end | 35 | 0.393 | 0.000 | 1.185 | 2.668 | 4.690 | 3.332 | 4.88 | driven |
| r1500bec76172 | 13:08:28.067 | first_delta | - | - | - | - | 3.212 | 20.126 | 55.762 | 39.28 | driven |
| r99d4a825dd3d | 13:09:43.684 | speech_end | 54 | 0.393 | 0.000 | 1.151 | 3.231 | 6.942 | 16.352 | 17.16 | driven |
| re94a637bd4ae | 13:10:23.450 | first_delta | - | - | - | - | 1.515 | 3.064 | 1.477 | 2.32 | driven |
| r269baad40575 | 13:10:40.273 | speech_end | 63 | 0.364 | 0.000 | 0.370 | 3.248 | 6.948 | 10.584 | 13.60 | driven |
| racdfe66260be | 13:11:08.924 | speech_end | 47 | 0.365 | 0.000 | 0.351 | 2.631 | 6.352 | 25.857 | 25.60 | driven |
| rf442188483fb | 13:11:51.564 | speech_end | 25 | 0.397 | 0.000 | 1.202 | 1.655 | 4.618 | 48.276 | 43.92 | driven |
| r402e42d5064e | 13:12:58.871 | first_delta | - | - | - | - | 4.727 | 6.699 | 3.676 | 5.48 | driven |
| r5b31cfe46704 | 13:13:21.698 | speech_end | 84 | 0.361 | 0.000 | 1.148 | 4.193 | 7.901 | 61.324 | 56.68 | driven |
| r218673da842d | 13:14:44.008 | speech_end | 67 | 0.393 | 0.000 | 0.351 | 2.946 | 4.306 | 4.963 | 6.92 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 3.212 | 4.727 | 1.515 | 4.727 | 2.07 |
| eos -> first audio sent | 10 | 6.699 | 20.126 | 3.064 | 20.126 | 5.03 |
| eos -> final | 7 | 0.393 | 0.397 | 0.361 | 0.397 | - |
| send -> first delta (TTFT) | 7 | 1.148 | 1.202 | 0.351 | 1.202 | - |
| first audio -> last audio | 10 | 16.352 | 61.324 | 1.477 | 61.324 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r6fca64d76e93 | 13:07:22.007 | 43.74 | 560 | 3 | 29996 | 1580 | 261 | 3554 | 0 | no |
| rdf632f09fe8b | 13:07:54.458 | 7.28 | 63 | 0 | 3073 | 244 | 7 | 568 | 256 | yes |
| r1500bec76172 | 13:10:09.814 | 101.75 | 760 | 0 | 25074 | 1964 | 574 | 74 | 48000 | yes |
| rf45f09228b76 | 13:10:15.785 | 130.13 | 689 | 0 | 115478 | 1954 | 148 | 36497 | 48128 | no |
| r99d4a825dd3d | 13:10:30.933 | 45.70 | 292 | 0 | 12649 | 858 | 268 | 1012 | 0 | yes |
| rb12e3601b1e4 | 13:10:40.916 | 22.11 | 156 | 0 | 4735 | 500 | 109 | 67 | 256 | no |
| re94a637bd4ae | 13:10:43.286 | 19.83 | 22 | 0 | 0 | 116 | 0 | 0 | 0 | yes |
| r269baad40575 | 13:11:01.396 | 19.77 | 229 | 0 | 10111 | 680 | 35 | 1143 | 0 | yes |
| racdfe66260be | 13:11:46.580 | 36.31 | 498 | 3 | 24541 | 1280 | 162 | 3680 | 320 | yes |
| rf442188483fb | 13:12:53.203 | 60.04 | 799 | 1 | 45401 | 2196 | 395 | 5479 | 128 | yes |
| r7309288a5a41 | 13:13:14.707 | 19.19 | 129 | 0 | 12587 | 444 | 14 | 4923 | 256 | no |
| r402e42d5064e | 13:13:20.210 | 20.05 | 70 | 1 | 1679 | 274 | 39 | 64 | 0 | yes |
| r5b31cfe46704 | 13:14:42.385 | 78.67 | 1013 | 4 | 57629 | 2834 | 567 | 3692 | 0 | yes |
| r218673da842d | 13:14:55.251 | 9.88 | 92 | 0 | 4628 | 346 | 10 | 568 | 128 | yes |

- **underrun_chunks** over the 10 joined turns: total 9, p50 0, p95 4, max 4
- **behind_ms** over the 10 joined turns: total 184785, p50 12649, p95 57629, max 57629
- **wall_s** over the 10 joined turns: total 399.28, p50 36.31, p95 101.75, max 101.75
- **chunks** over the 10 joined turns: total 10792, p50 858, p95 2834, max 2834
- **slow** over the 10 joined turns: total 2057, p50 162, p95 574, max 574

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rdf632f09fe8b | 2.668 | 4.690 | 3.332 | 7.28 | 0 | 3073 | 7/244 |
| r1500bec76172 | 3.212 | 20.126 | 55.762 | 101.75 | 0 | 25074 | 574/1964 |
| r99d4a825dd3d | 3.231 | 6.942 | 16.352 | 45.70 | 0 | 12649 | 268/858 |
| re94a637bd4ae | 1.515 | 3.064 | 1.477 | 19.83 | 0 | 0 | 0/116 |
| r269baad40575 | 3.248 | 6.948 | 10.584 | 19.77 | 0 | 10111 | 35/680 |
| racdfe66260be | 2.631 | 6.352 | 25.857 | 36.31 | 3 | 24541 | 162/1280 |
| rf442188483fb | 1.655 | 4.618 | 48.276 | 60.04 | 1 | 45401 | 395/2196 |
| r402e42d5064e | 4.727 | 6.699 | 3.676 | 20.05 | 1 | 1679 | 39/274 |
| r5b31cfe46704 | 4.193 | 7.901 | 61.324 | 78.67 | 4 | 57629 | 567/2834 |
| r218673da842d | 2.946 | 4.306 | 4.963 | 9.88 | 0 | 4628 | 10/346 |
