# Task 10 measurement: d3-link-ten-turns

Generated 2026-09-07T02:06:04+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788746480' --until '@1788746879'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r2549772faea8 |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| re817cffac418 |  | - | - | - | - | - | - | - | 11.408 | 4.04 | driven |
| r2f15fb0866bb |  | - | - | - | - | - | - | - | 0.682 | 1.16 | driven |
| r9a8059164937 |  | - | - | - | - | - | - | - | 3.243 | 3.80 | driven |
| r750034a7474f |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| raee5415e7465 |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| r5f5162b5f305 |  | - | - | - | - | - | - | - | - | 0.64 | driven |
| r0812a77ebb05 | 02:02:48.067 | first_delta | - | - | - | - | 1.373 | 6.226 | 16.266 | 3.96 | driven |
| rf911e948bade | 02:03:21.759 | speech_end | 54 | 0.426 | 0.001 | 3.786 | - | - | - | 0.00 | driven |
| rb131ad4cef12 | 02:05:42.444 | first_delta | - | - | - | - | 1.484 | 3.486 | 0.555 | 0.64 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 2 | 1.484 | 1.484 | 1.373 | 1.484 | 2.07 |
| eos -> first audio sent | 2 | 6.226 | 6.226 | 3.486 | 6.226 | 5.03 |
| eos -> final | 1 | 0.426 | 0.426 | 0.426 | 0.426 | - |
| send -> first delta (TTFT) | 1 | 3.786 | 3.786 | 3.786 | 3.786 | - |
| first audio -> last audio | 5 | 3.243 | 16.266 | 0.555 | 16.266 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r626d837397e9 | 02:01:45.480 | 8.85 | 82 | 1 | 4795 | 316 | 10 | 1039 | 128 | no |
| r47cb7afe01bb | 02:02:01.673 | 4.71 | 6 | 1 | 510 | 54 | 1 | 530 | 0 | no |
| r25e9290b53f9 | 02:03:23.698 | 53.33 | 265 | 1 | 34078 | 714 | 21 | 10268 | 0 | no |
| rceee2c4d3f0f | 02:03:31.527 | 13.67 | 68 | 1 | 11566 | 296 | 9 | 3806 | 0 | no |
| rf911e948bade | 02:03:31.531 | 5.55 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | yes |
| re817cffac418 | 02:03:54.763 | 15.72 | 32 | 0 | 11196 | 202 | 7 | 3735 | 0 | yes |
| r2ea3079e82c9 | 02:04:11.013 | 22.01 | 45 | 1 | 11663 | 218 | 7 | 3822 | 0 | no |
| r2f15fb0866bb | 02:04:12.806 | 2.86 | 6 | 1 | 657 | 58 | 1 | 677 | 128 | yes |
| r9a8059164937 | 02:04:50.443 | 22.23 | 235 | 1 | 4844 | 158 | 4 | 1719 | 0 | yes |

- **underrun_chunks** over the 4 joined turns: total 3, p50 1, p95 1, max 1
- **behind_ms** over the 4 joined turns: total 16697, p50 657, p95 11196, max 11196
- **wall_s** over the 4 joined turns: total 46.36, p50 5.55, p95 22.23, max 22.23
- **chunks** over the 4 joined turns: total 418, p50 58, p95 202, max 202
- **slow** over the 4 joined turns: total 12, p50 1, p95 7, max 7

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r2549772faea8 | - | - | - | - | - | - | - |
| re817cffac418 | - | - | 11.408 | 15.72 | 0 | 11196 | 7/202 |
| r2f15fb0866bb | - | - | 0.682 | 2.86 | 1 | 657 | 1/58 |
| r9a8059164937 | - | - | 3.243 | 22.23 | 1 | 4844 | 4/158 |
| r750034a7474f | - | - | - | - | - | - | - |
| raee5415e7465 | - | - | - | - | - | - | - |
| r5f5162b5f305 | - | - | - | - | - | - | - |
| r0812a77ebb05 | 1.373 | 6.226 | 16.266 | - | - | - | - |
| rf911e948bade | - | - | - | 5.55 | 1 | 0 | 0/0 |
| rb131ad4cef12 | 1.484 | 3.486 | 0.555 | - | - | - | - |
