# Task 10 measurement: ttft-event

Generated 2026-09-06T17:15:28+00:00.
Chain source: `bench/12/release/runs/event/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788714510' --until '@1788714926'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rd102e3f43612 |  | - | - | - | - | - | - | - | 8.947 | 6.64 | driven |
| r79bf44177c11 | 17:09:30.233 | speech_end | 35 | 0.393 | 0.000 | 2.292 | 2.986 | 3.881 | 3.433 | 3.68 | driven |
| ref763fc3f99f | 17:09:51.283 | speech_end | 73 | 0.393 | 0.000 | 1.203 | 2.984 | 3.886 | 23.019 | 18.36 | driven |
| r7904d66766ff | 17:10:29.332 | speech_end | 54 | 0.392 | 0.000 | 1.195 | 2.776 | 3.677 | 45.483 | 40.76 | driven |
| rdce8244c911e | 17:11:31.249 | first_delta | - | - | - | - | 0.222 | 2.829 | 0.753 | 1.64 | driven |
| r0e8f1413950f | 17:11:45.843 | speech_end | 64 | 0.393 | 0.000 | 1.208 | 2.788 | 3.697 | 33.348 | 30.00 | driven |
| r40b16da5ecbf | 17:12:34.092 | speech_end | 47 | 0.393 | 0.000 | 1.913 | 2.709 | 3.612 | 7.203 | 7.04 | driven |
| r21febb2e1c9c | 17:12:55.293 | speech_end | 26 | 0.397 | 0.000 | 0.338 | 0.961 | 1.875 | 21.435 | 18.04 | driven |
| rc8ba839645cc | 17:13:53.686 | speech_end | 84 | 0.397 | 0.000 | 1.248 | 3.428 | 4.455 | 20.227 | 15.52 | driven |
| rf2ad937b4c99 | 17:14:31.657 | speech_end | 67 | 0.396 | 0.000 | 1.218 | 2.701 | 3.611 | 40.807 | 35.96 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 2.776 | 3.428 | 0.222 | 3.428 | 2.07 |
| eos -> first audio sent | 9 | 3.677 | 4.455 | 1.875 | 4.455 | 5.03 |
| eos -> final | 8 | 0.393 | 0.397 | 0.392 | 0.397 | - |
| send -> first delta (TTFT) | 8 | 1.208 | 2.292 | 0.338 | 2.292 | - |
| first audio -> last audio | 10 | 21.435 | 45.483 | 0.753 | 45.483 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r79bf44177c11 | 17:09:38.519 | 5.57 | 36 | 1 | 3248 | 184 | 5 | 1054 | 128 | yes |
| ref763fc3f99f | 17:10:21.399 | 28.50 | 353 | 2 | 21800 | 918 | 46 | 3643 | 0 | yes |
| r7904d66766ff | 17:11:26.166 | 55.22 | 633 | 2 | 42822 | 2038 | 332 | 3695 | 0 | yes |
| r7bb1f8374418 | 17:11:34.551 | 4.05 | 15 | 1 | 1119 | 110 | 3 | 529 | 0 | no |
| rdce8244c911e | 17:11:36.216 | 4.94 | 11 | 2 | 242 | 82 | 2 | 186 | 0 | yes |
| r0e8f1413950f | 17:12:29.015 | 41.55 | 547 | 4 | 31689 | 1500 | 208 | 3677 | 0 | yes |
| r40b16da5ecbf | 17:12:46.356 | 9.93 | 98 | 2 | 6883 | 352 | 10 | 1377 | 0 | yes |
| r21febb2e1c9c | 17:13:22.774 | 26.72 | 340 | 3 | 20802 | 902 | 68 | 3702 | 0 | yes |
| rd102e3f43612 | 17:13:42.614 | 11.66 | 96 | 2 | 8576 | 332 | 10 | 3357 | 0 | yes |
| r525f75356060 | 17:13:55.221 | 18.72 | 173 | 3 | 9881 | 510 | 15 | 3106 | 256 | no |
| rc8ba839645cc | 17:14:19.156 | 23.80 | 271 | 4 | 19369 | 776 | 24 | 1231 | 0 | yes |
| rf2ad937b4c99 | 17:15:22.964 | 49.66 | 671 | 1 | 38469 | 1798 | 280 | 3715 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 23, p50 2, p95 4, max 4
- **behind_ms** over the 10 joined turns: total 193900, p50 20802, p95 42822, max 42822
- **wall_s** over the 10 joined turns: total 257.55, p50 26.72, p95 55.22, max 55.22
- **chunks** over the 10 joined turns: total 8882, p50 902, p95 2038, max 2038
- **slow** over the 10 joined turns: total 985, p50 46, p95 332, max 332

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rd102e3f43612 | - | - | 8.947 | 11.66 | 2 | 8576 | 10/332 |
| r79bf44177c11 | 2.986 | 3.881 | 3.433 | 5.57 | 1 | 3248 | 5/184 |
| ref763fc3f99f | 2.984 | 3.886 | 23.019 | 28.50 | 2 | 21800 | 46/918 |
| r7904d66766ff | 2.776 | 3.677 | 45.483 | 55.22 | 2 | 42822 | 332/2038 |
| rdce8244c911e | 0.222 | 2.829 | 0.753 | 4.94 | 2 | 242 | 2/82 |
| r0e8f1413950f | 2.788 | 3.697 | 33.348 | 41.55 | 4 | 31689 | 208/1500 |
| r40b16da5ecbf | 2.709 | 3.612 | 7.203 | 9.93 | 2 | 6883 | 10/352 |
| r21febb2e1c9c | 0.961 | 1.875 | 21.435 | 26.72 | 3 | 20802 | 68/902 |
| rc8ba839645cc | 3.428 | 4.455 | 20.227 | 23.80 | 4 | 19369 | 24/776 |
| rf2ad937b4c99 | 2.701 | 3.611 | 40.807 | 49.66 | 1 | 38469 | 280/1798 |
