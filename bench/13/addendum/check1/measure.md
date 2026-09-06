# Task 10 measurement: check1-as-it-will-run

Generated 2026-09-06T20:56:20+00:00.
Chain source: `bench/13/addendum/check1/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788727692' --until '@1788728208'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r108bd114471a | 20:49:12.010 | speech_end | 35 | 0.394 | 0.001 | 1.768 | 2.677 | 3.582 | 4.457 | 4.64 | driven |
| r084744e4b4b8 | 20:49:45.011 | first_delta | - | - | - | - | 3.498 | 6.637 | 25.272 | 17.32 | driven |
| r60be8bfbceeb | 20:50:20.389 | speech_end | 54 | 0.393 | 0.000 | 0.730 | 1.828 | 2.746 | 18.979 | 17.20 | driven |
| r7ef5f2881a7b | 20:50:53.036 | speech_end | 38 | 0.393 | 0.000 | 1.424 | 1.916 | 2.833 | 7.468 | 6.88 | driven |
| rafad60aaf752 | 20:51:15.461 | speech_end | 63 | 0.365 | 0.000 | 0.746 | 2.424 | 3.338 | 42.239 | 28.04 | driven |
| r4b72bf738bf0 | 20:52:12.270 | speech_end | 47 | 0.396 | 0.000 | 0.773 | 9.674 | 11.235 | 12.894 | 11.92 | driven |
| rf106ac6cbee5 | 20:52:46.830 | speech_end | 26 | 0.393 | 0.000 | 2.620 | 4.638 | 6.572 | 22.726 | 22.60 | driven |
| rc113b1ef79a1 | 20:53:40.581 | first_delta | - | - | - | - | 1.100 | 2.385 | 18.233 | 12.36 | driven |
| rc6a98e924895 | 20:54:06.184 | speech_end | 84 | 0.397 | 0.000 | 1.503 | 2.397 | 3.313 | 22.711 | 19.96 | driven |
| r2e076d487720 | 20:54:45.437 | speech_end | 67 | 0.365 | 0.000 | 1.918 | 9.516 | 10.569 | 72.865 | 63.92 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.677 | 9.674 | 1.100 | 9.674 | 2.07 |
| eos -> first audio sent | 10 | 3.582 | 11.235 | 2.385 | 11.235 | 5.03 |
| eos -> final | 8 | 0.393 | 0.397 | 0.365 | 0.397 | - |
| send -> first delta (TTFT) | 8 | 1.424 | 2.620 | 0.730 | 2.620 | - |
| first audio -> last audio | 10 | 22.711 | 72.865 | 4.457 | 72.865 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r108bd114471a | 20:49:21.337 | 7.18 | 43 | 0 | 4249 | 232 | 6 | 1187 | 64 | yes |
| rb532629a1d8e | 20:50:11.127 | 38.18 | 302 | 2 | 33328 | 836 | 27 | 9313 | 0 | no |
| r084744e4b4b8 | 20:50:28.599 | 43.60 | 242 | 1 | 9770 | 866 | 224 | 68 | 0 | yes |
| r60be8bfbceeb | 20:50:46.326 | 24.83 | 216 | 1 | 12262 | 860 | 101 | 2317 | 32 | yes |
| r7ef5f2881a7b | 20:51:04.823 | 9.99 | 77 | 2 | 7112 | 344 | 10 | 2041 | 0 | yes |
| rafad60aaf752 | 20:52:04.916 | 48.36 | 386 | 6 | 40762 | 1402 | 86 | 3701 | 256 | yes |
| r4b72bf738bf0 | 20:52:38.771 | 25.35 | 194 | 0 | 12290 | 596 | 18 | 1493 | 96 | yes |
| rf106ac6cbee5 | 20:53:20.824 | 31.00 | 364 | 1 | 21742 | 1130 | 111 | 2539 | 0 | yes |
| rc0026a82cc01 | 20:53:54.664 | 25.34 | 200 | 3 | 21466 | 614 | 20 | 5961 | 0 | no |
| rc113b1ef79a1 | 20:54:07.284 | 26.71 | 100 | 4 | 6364 | 618 | 146 | 70 | 0 | yes |
| rc6a98e924895 | 20:54:36.786 | 28.72 | 327 | 4 | 21534 | 998 | 109 | 3694 | 0 | yes |
| r2e076d487720 | 20:56:20.336 | 92.63 | 1076 | 2 | 68118 | 3196 | 583 | 3702 | 32 | yes |

- **underrun_chunks** over the 10 joined turns: total 21, p50 2, p95 6, max 6
- **behind_ms** over the 10 joined turns: total 204203, p50 12290, p95 68118, max 68118
- **wall_s** over the 10 joined turns: total 338.37, p50 28.72, p95 92.63, max 92.63
- **chunks** over the 10 joined turns: total 10242, p50 866, p95 3196, max 3196
- **slow** over the 10 joined turns: total 1394, p50 109, p95 583, max 583

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r108bd114471a | 2.677 | 3.582 | 4.457 | 7.18 | 0 | 4249 | 6/232 |
| r084744e4b4b8 | 3.498 | 6.637 | 25.272 | 43.60 | 1 | 9770 | 224/866 |
| r60be8bfbceeb | 1.828 | 2.746 | 18.979 | 24.83 | 1 | 12262 | 101/860 |
| r7ef5f2881a7b | 1.916 | 2.833 | 7.468 | 9.99 | 2 | 7112 | 10/344 |
| rafad60aaf752 | 2.424 | 3.338 | 42.239 | 48.36 | 6 | 40762 | 86/1402 |
| r4b72bf738bf0 | 9.674 | 11.235 | 12.894 | 25.35 | 0 | 12290 | 18/596 |
| rf106ac6cbee5 | 4.638 | 6.572 | 22.726 | 31.00 | 1 | 21742 | 111/1130 |
| rc113b1ef79a1 | 1.100 | 2.385 | 18.233 | 26.71 | 4 | 6364 | 146/618 |
| rc6a98e924895 | 2.397 | 3.313 | 22.711 | 28.72 | 4 | 21534 | 109/998 |
| r2e076d487720 | 9.516 | 10.569 | 72.865 | 92.63 | 2 | 68118 | 583/3196 |
