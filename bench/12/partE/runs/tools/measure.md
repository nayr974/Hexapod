# Task 10 measurement: parte-tools

Generated 2026-09-06T16:11:24+00:00.
Chain source: `bench/12/partE/runs/tools/chain.json`.

10 turn(s) with a run id; 9 spoken by the Pi's driven socket, 1 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r1731e8f54e9e | 16:02:48.444 | speech_end | 35 | 0.393 | 0.000 | 26.022 | 26.708 | 29.853 | 4.186 | 6.16 | driven |
| r12d7b36da7a5 | 16:03:32.483 | speech_end | 26 | 0.365 | 0.000 | 16.209 | 18.066 | 21.771 | 55.409 | 40.60 | driven |
| r80194b0c6b1e | 16:05:15.638 | first_delta | - | - | - | - | 1.177 | 11.336 | 15.906 | 16.20 | driven |
| r67301a7a88ca | 16:05:44.773 | speech_end | 68 | 0.393 | 0.000 | 1.978 | 4.063 | 5.081 | 22.395 | 20.76 | driven |
| r11c9aecfb70d | 16:06:23.863 | speech_end | 54 | 0.397 | 0.000 | 1.146 | 3.117 | 4.029 | 39.217 | 23.80 | driven |
| r47c30d30532b | 16:07:21.023 | speech_end | 99 | 0.364 | 0.000 | - | - | - | - | 0.00 | drive |
| r236a91edf5cd | 16:07:49.529 | speech_end | 64 | 0.366 | 0.000 | 2.723 | 4.236 | 4.830 | 28.778 | 25.52 | driven |
| rff625ef69402 | 16:08:33.887 | speech_end | 49 | 0.364 | 0.000 | 5.842 | 16.485 | 20.206 | 12.867 | 14.12 | driven |
| r3557dacb1541 | 16:09:18.057 | speech_end | 47 | 0.364 | 0.000 | 2.654 | 4.421 | 5.325 | 10.173 | 10.28 | driven |
| rb589eb4239b6 | 16:09:44.258 | speech_end | 42 | 0.392 | 0.000 | 1.972 | 2.956 | 3.872 | 34.377 | 26.16 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 4.236 | 26.708 | 1.177 | 26.708 | 2.07 |
| eos -> first audio sent | 9 | 5.325 | 29.853 | 3.872 | 29.853 | 5.03 |
| eos -> final | 9 | 0.366 | 0.397 | 0.364 | 0.397 | - |
| send -> first delta (TTFT) | 8 | 2.654 | 26.022 | 1.146 | 26.022 | - |
| first audio -> last audio | 9 | 22.395 | 55.409 | 4.186 | 55.409 | - |

## The Pi's playback (`ws-speak summary`)

_No journal read. Re-run `pi_summary.py --ssh <host>` with the same `--chain` to fill this in._

### The gateway socket's own rows (`?speak=0`: it sent no audio)

| run | speaker | anchor | chars | eos>final ms | ttft ms | pcm s |
|---|---|---|---|---|---|---|
| r1731e8f54e9e | driven | speech_end | 35 | 393.341 | 26022.394 | 6.16 |
| r12d7b36da7a5 | driven | speech_end | 26 | 364.767 | 16209.306 | 40.6 |
| r80194b0c6b1e | driven | first_delta | 0 | None | None | 16.2 |
| r67301a7a88ca | driven | speech_end | 68 | 393.085 | 1977.825 | 20.76 |
| r11c9aecfb70d | driven | speech_end | 54 | 396.637 | 1145.745 | 23.8 |
| r47c30d30532b | drive | speech_end | 99 | 364.189 | None | 0.0 |
| r236a91edf5cd | driven | speech_end | 64 | 365.801 | 2723.157 | 25.52 |
| rff625ef69402 | driven | speech_end | 49 | 363.994 | 5841.934 | 14.12 |
| r3557dacb1541 | driven | speech_end | 47 | 364.344 | 2653.613 | 10.28 |
| rb589eb4239b6 | driven | speech_end | 42 | 392.488 | 1971.555 | 26.16 |

### Joined

_Built by `bench/12/partE/joined_rows.py` from the chain alone: no Pi journal was read this session, so `Pi wall s`, `underruns` and `behind ms` are `-`. The other five columns are `pi_summary.join_turn`'s own, unchanged._

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r1731e8f54e9e | 26.708 | 29.853 | 4.186 | - | - | - | - |
| r12d7b36da7a5 | 18.066 | 21.771 | 55.409 | - | - | - | - |
| r80194b0c6b1e | 1.177 | 11.336 | 15.906 | - | - | - | - |
| r67301a7a88ca | 4.063 | 5.081 | 22.395 | - | - | - | - |
| r11c9aecfb70d | 3.117 | 4.029 | 39.217 | - | - | - | - |
| r47c30d30532b | - | - | - | - | - | - | - |
| r236a91edf5cd | 4.236 | 4.830 | 28.778 | - | - | - | - |
| rff625ef69402 | 16.485 | 20.206 | 12.867 | - | - | - | - |
| r3557dacb1541 | 4.421 | 5.325 | 10.173 | - | - | - | - |
| rb589eb4239b6 | 2.956 | 3.872 | 34.377 | - | - | - | - |
