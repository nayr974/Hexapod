# Task 05 Part D — the turn, end to end: `qwen3_tts`

Engine `qwen3_tts` (`adapters/qwen3_tts.py`), streaming=True, native rate 24000 Hz, emotion control style_prompt, version vllm-omni 0.28.0 / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912. Tier A `tier-a` at `http://127.0.0.1:8000/v1/chat/completions`, `priority: 0`, thinking off, `max_tokens 150`, task 03 r6 request (16k stable prefix aligned to 1600, 500-token volatile tail; 13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)).

Reproduce: `bash bench/05/run_part_d.sh qwen3_tts <outdir>`

## The three arms

| metric (p50 / p95) | with the r6 ambient load | engine and box idle | with the load, NO synthesis (--no-tts) |
|---|---|---|---|
| LLM TTFT | 0.695s / 0.717s | 0.506s / 0.517s | 0.697s / 0.884s |
| end of prompt -> first sentence complete | 2.563s / 3.386s | 2.283s / 2.878s | 2.445s / 3.743s |
| end of prompt -> first audio | 2.939s / 3.755s | 2.657s / 3.249s | - / - |
| LLM decode tok/s | 7.18 / 8.33 | 8.20 / 9.13 | 10.20 / 11.72 |
| LLM decode tok/s (content window) | 7.44 / 9.00 | 8.65 / 9.71 | 10.49 / 13.16 |
| last token -> last audio (tail) | 5.001s / 8.673s | 2.540s / 3.180s | - / - |
| last token | 6.009s / 10.947s | 4.232s / 5.729s | 3.527s / 4.598s |
| last audio | 11.064s / 19.621s | 6.805s / 8.485s | - / - |
| audio per turn | 8.28s / 16.23s | 6.40s / 9.00s | 0.00s / 0.00s |
| completion tokens | 39.0 / 65.4 | 33.5 / 38.1 | 29.5 / 37.0 |
| prompt tokens | 15022 / 15037 | 15022 / 15037 | 15022 / 15037 |
| cached tokens | 14112 / 14112 | 14112 / 14112 | 14112 / 14112 |
| chunk granularity | 183.9 ms / 464.2 ms | 223.9 ms / 398.1 ms | - / - |
| turns | 10 scored, 0 error, 0 no-done | 10 scored, 0 error, 0 no-done | 10 scored, 0 error, 0 no-done |
| underruns | 10 of 10 turns, 18 events, 18.236 s (engine 6 / 1.103 s) | 10 of 10 turns, 13 events, 16.410 s (engine 1 / 0.129 s) | 0 of 10 turns, 0 events, 0.000 s (engine 0 / 0.000 s) |

## The two sentences the brief asks for

**End of prompt to first audio.** p50 **2.939s** with the r6 ambient load and **2.657s** with the box idle (p95 3.755s and 3.249s; 10 and 10 scored turns).

**What synthesis costs Tier A.** Under the same load, TTFT p50 is **0.695s** with synthesis and **0.697s** without — -0.003s (-0.4 %) — and decode is **7.18 tok/s** with and **10.20 tok/s** without — -3.02 (-29.6 %).

## Inputs

### `with-load` — with the r6 ambient load

```
arm               with-load
engine            qwen3_tts (adapters/qwen3_tts.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=style_prompt  version=vllm-omni 0.28.0 / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 168)
wall              281.1 s over 30 s periods, load 3.3 s, 89.2 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.695s    0.717s    0.696s    0.670s    0.720s  10
first sentence            2.563s    3.386s    2.496s    1.540s    3.728s  10
first audio               2.939s    3.755s    2.867s    1.916s    4.098s  10
decode tok/s               7.180     8.335     7.233     6.233     8.844  10
tail latency              5.001s    8.673s    4.921s    2.398s    9.752s  10
decode tok/s (content)     7.440     8.996     7.565     6.335     9.432  10
last token                6.009s   10.947s    6.087s    2.808s   13.008s  10
last audio               11.064s   19.621s   11.008s    5.787s   22.760s  10
audio per turn            8.280s   16.228s    8.920s    3.600s   19.360s  10
LLM request wall          6.155s   11.155s    6.276s    3.015s   13.210s  10
turn wall                11.068s   19.623s   11.011s    5.790s   22.764s  10
sentences                  2.000     3.000     2.400     2.000     3.000  10
completion tokens         39.000    65.400    38.800    18.000    78.000  10
prompt tokens          15022.000 15036.650 15022.200 15007.000 15038.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          910.000   924.650   910.200   895.000   926.000  10
granularity            183.948 ms 464.167 ms 253.567 ms 170.500 ms 464.167 ms  10

underruns         10 of 10 turns, 18 events, 18.236 s total gap  (engine 6 events / 1.103 s)
```

### `idle` — engine and box idle

```
arm               idle
engine            qwen3_tts (adapters/qwen3_tts.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=style_prompt  version=vllm-omni 0.28.0 / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 136)
wall              277.6 s over 30 s periods, load 1.4 s, 66.6 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.506s    0.517s    0.503s    0.464s    0.523s  10
first sentence            2.283s    2.878s    2.315s    1.530s    3.121s  10
first audio               2.657s    3.249s    2.686s    1.905s    3.493s  10
decode tok/s               8.205     9.126     8.128     6.709     9.205  10
tail latency              2.540s    3.180s    2.526s    1.589s    3.414s  10
decode tok/s (content)     8.654     9.708     8.575     6.945     9.726  10
last token                4.232s    5.729s    4.341s    3.076s    6.123s  10
last audio                6.805s    8.485s    6.867s    5.430s    8.775s  10
audio per turn            6.400s    9.004s    6.664s    4.160s    9.040s  10
LLM request wall          4.422s    5.926s    4.539s    3.275s    6.321s  10
turn wall                 6.807s    8.488s    6.870s    5.435s    8.778s  10
sentences                  2.000     3.000     2.300     2.000     3.000  10
completion tokens         33.500    38.100    32.200    25.000    39.000  10
prompt tokens          15022.000 15036.650 15022.200 15007.000 15038.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          910.000   924.650   910.200   895.000   926.000  10
granularity            223.948 ms 398.101 ms 250.621 ms 170.500 ms 464.167 ms  10

underruns         10 of 10 turns, 13 events, 16.410 s total gap  (engine 1 events / 0.129 s)
```

### `no-tts-with-load` — with the load, NO synthesis (--no-tts)

```
arm               no-tts-with-load
engine            (none: --no-tts, LLM only)
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 0, chunks 0)
wall              272.8 s over 30 s periods, load 0.0 s, 0.0 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.697s    0.884s    0.713s    0.549s    0.885s  10
first sentence            2.445s    3.743s    2.552s    1.099s    3.807s  10
decode tok/s              10.199    11.718    10.357     9.391    12.354  10
decode tok/s (content)    10.493    13.158    10.898     9.808    14.553  10
last token                3.527s    4.598s    3.435s    1.099s    4.601s  10
LLM request wall          3.626s    4.698s    3.534s    1.197s    4.700s  10
turn wall                 3.630s    4.698s    3.536s    1.202s    4.701s  10
sentences                  2.000     2.000     1.900     1.000     2.000  10
completion tokens         29.500    37.000    28.600     8.000    37.000  10
prompt tokens          15022.000 15036.650 15022.200 15007.000 15038.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          910.000   924.650   910.200   895.000   926.000  10
```

### The ambient load

```
bench/03/loadgen.py r6 flags, run AS IS: loadgen has no option to
disable its interactive stream (--route takes ambient|scene|floor only;
interactive=a is accepted and ignored, interactive=b is refused; the
interactive period is the constant PERIOD_INTERACTIVE, not a flag). So this
arm's background load is ambient + scene on Tier A, floor on Tier B, AND
loadgen's own 30 s interactive fire (priority 0, 150 tokens) on Tier A, which
is additional load beyond 'ambient only'. Command:
  /home/ryan/venvs/vllm/bin/python bench/03/loadgen.py --model tier-a --route ambient=a --route scene=a --route floor=b --interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send --duration 750 --floor-deadline 30 --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
```

The `with-load` and `no-tts-with-load` arms carry the identical load, so the synthesis-cost sentence is a like-for-like pair. The `idle` arm has no load at all.

