# Task 10 measurement: addendum-continuous

Generated 2026-09-06T14:22:52+00:00.
Chain source: `bench/11/addendum/runs/continuous/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788704083' --until '@1788704571'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r4799a297c584 | 14:15:43.913 | speech_end | 35 | 0.393 | 0.000 | 1.199 | 2.287 | 5.996 | 12.902 | 14.80 | driven |
| ra203b7bf050a | 14:16:32.619 | first_delta | - | - | - | - | 0.635 | 12.215 | 23.632 | 17.68 | driven |
| r17bc583aa37c | 14:17:18.053 | speech_end | 54 | 0.392 | 0.000 | 0.334 | 2.145 | 5.833 | 27.295 | 25.80 | driven |
| r3970e3a1d2e1 | 14:18:02.058 | speech_end | 38 | 0.393 | 0.000 | 1.200 | 2.477 | 3.277 | 1.838 | 3.00 | driven |
| ra5fe1850c3a6 | 14:18:19.522 | speech_end | 64 | 0.364 | 0.000 | 1.175 | 3.116 | 6.820 | 13.852 | 16.80 | driven |
| rbb841a4fc8f2 | 14:18:51.372 | speech_end | 47 | 0.365 | 0.000 | 1.174 | 2.121 | 5.823 | 17.506 | 18.64 | driven |
| rff8c519e6f17 | 14:19:25.293 | speech_end | 26 | 0.393 | 0.000 | 0.314 | 1.929 | 5.627 | 11.196 | 6.20 | driven |
| rcca5cd07f342 | 14:19:52.452 | speech_end | 25 | 0.393 | 0.000 | 1.761 | 2.563 | 3.608 | 1.716 | 1.64 | driven |
| r0b2e108342aa | 14:20:10.308 | speech_end | 84 | 0.370 | 0.000 | 1.207 | 3.358 | 7.067 | 10.706 | 13.60 | driven |
| r74c91b1bef3f | 14:20:41.259 | speech_end | 67 | 0.393 | 0.000 | 1.200 | 2.472 | 5.163 | 6.870 | 8.92 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.472 | 3.358 | 0.635 | 3.358 | 2.07 |
| eos -> first audio sent | 10 | 5.833 | 12.215 | 3.277 | 12.215 | 5.03 |
| eos -> final | 9 | 0.393 | 0.393 | 0.364 | 0.393 | - |
| send -> first delta (TTFT) | 9 | 1.199 | 1.761 | 0.314 | 1.761 | - |
| first audio -> last audio | 10 | 12.902 | 27.295 | 1.716 | 27.295 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r4799a297c584 | 14:16:05.900 | 20.38 | 133 | 1 | 12133 | 740 | 24 | 1183 | 128 | yes |
| r73cbc5cdaaa5 | 14:17:09.196 | 53.49 | 478 | 4 | 45332 | 1322 | 42 | 6496 | 0 | no |
| ra203b7bf050a | 14:17:26.857 | 54.23 | 253 | 0 | 9976 | 884 | 229 | 65 | 256 | yes |
| r17bc583aa37c | 14:17:56.684 | 37.90 | 473 | 1 | 23079 | 1290 | 162 | 3680 | 0 | yes |
| r3970e3a1d2e1 | 14:18:08.333 | 4.67 | 47 | 1 | 1669 | 150 | 4 | 526 | 0 | yes |
| ra5fe1850c3a6 | 14:18:44.042 | 22.97 | 272 | 3 | 13218 | 840 | 54 | 1143 | 0 | yes |
| rbb841a4fc8f2 | 14:19:19.113 | 26.19 | 304 | 2 | 16514 | 932 | 98 | 3198 | 128 | yes |
| rff8c519e6f17 | 14:19:43.240 | 17.23 | 124 | 0 | 10851 | 310 | 10 | 3677 | 320 | yes |
| rcca5cd07f342 | 14:19:58.345 | 3.73 | 20 | 1 | 1636 | 82 | 2 | 1236 | 0 | yes |
| r1aa2ea8dd17b | 14:20:07.112 | 9.77 | 73 | 2 | 2925 | 198 | 5 | 1118 | 0 | no |
| r0b2e108342aa | 14:20:31.111 | 19.22 | 181 | 1 | 9930 | 680 | 22 | 751 | 192 | yes |
| r74c91b1bef3f | 14:20:55.367 | 12.50 | 105 | 1 | 6410 | 446 | 14 | 584 | 0 | yes |
| r5c4ffd8c58d6 | 14:21:50.854 | 51.92 | 510 | 8 | 40040 | 1668 | 173 | 3580 | 0 | no |
| ra4d116493719 | 14:22:19.319 | 0.06 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | no |

- **underrun_chunks** over the 10 joined turns: total 11, p50 1, p95 3, max 3
- **behind_ms** over the 10 joined turns: total 105416, p50 10851, p95 23079, max 23079
- **wall_s** over the 10 joined turns: total 219.02, p50 20.38, p95 54.23, max 54.23
- **chunks** over the 10 joined turns: total 6354, p50 740, p95 1290, max 1290
- **slow** over the 10 joined turns: total 619, p50 24, p95 229, max 229

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r4799a297c584 | 2.287 | 5.996 | 12.902 | 20.38 | 1 | 12133 | 24/740 |
| ra203b7bf050a | 0.635 | 12.215 | 23.632 | 54.23 | 0 | 9976 | 229/884 |
| r17bc583aa37c | 2.145 | 5.833 | 27.295 | 37.90 | 1 | 23079 | 162/1290 |
| r3970e3a1d2e1 | 2.477 | 3.277 | 1.838 | 4.67 | 1 | 1669 | 4/150 |
| ra5fe1850c3a6 | 3.116 | 6.820 | 13.852 | 22.97 | 3 | 13218 | 54/840 |
| rbb841a4fc8f2 | 2.121 | 5.823 | 17.506 | 26.19 | 2 | 16514 | 98/932 |
| rff8c519e6f17 | 1.929 | 5.627 | 11.196 | 17.23 | 0 | 10851 | 10/310 |
| rcca5cd07f342 | 2.563 | 3.608 | 1.716 | 3.73 | 1 | 1636 | 2/82 |
| r0b2e108342aa | 3.358 | 7.067 | 10.706 | 19.22 | 1 | 9930 | 22/680 |
| r74c91b1bef3f | 2.472 | 5.163 | 6.870 | 12.50 | 1 | 6410 | 14/446 |
