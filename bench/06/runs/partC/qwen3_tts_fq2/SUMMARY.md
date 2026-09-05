# Task 06 Part C — the turn, end to end: `qwen3_tts_fq2`

Engine `qwen3_tts_fq2` (`adapters/qwen3_tts_fq2.py`), streaming=True, native rate 24000 Hz, emotion control style_prompt, version faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912. Tier A `tier-a` at `http://127.0.0.1:8000/v1/chat/completions`, `priority: 0`, thinking off, `max_tokens 150`, task 03 r6 request (16k stable prefix aligned to 1600, 500-token volatile tail; 13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)).

Reproduce: `bash bench/06/run_part_d.sh qwen3_tts_fq2 <outdir>`

## The three arms

| metric (p50 / p95) | with the r6 ambient load | engine and box idle | with the load, NO synthesis (--no-tts) |
|---|---|---|---|
| LLM TTFT | 0.543s / 0.673s | 0.527s / 0.544s | 0.703s / 0.896s |
| end of prompt -> first sentence complete | 2.708s / 3.259s | 2.345s / 2.890s | 2.797s / 3.823s |
| end of prompt -> first audio | 5.678s / 6.251s | 3.882s / 5.316s | - / - |
| LLM decode tok/s | 8.36 / 10.32 | 10.52 / 10.77 | 10.22 / 11.06 |
| LLM decode tok/s (content window) | 8.64 / 10.85 | 10.96 / 11.45 | 10.49 / 11.74 |
| last token -> last audio (tail) | 15.206s / 19.470s | 6.166s / 9.529s | - / - |
| last token | 4.110s / 6.515s | 3.340s / 4.805s | 3.519s / 5.364s |
| last audio | 19.060s / 25.822s | 9.506s / 14.310s | - / - |
| audio per turn | 6.48s / 11.78s | 6.64s / 10.88s | 0.00s / 0.00s |
| completion tokens | 30.0 / 51.8 | 31.0 / 44.1 | 30.5 / 44.5 |
| prompt tokens | 15023 / 15038 | 15023 / 15038 | 15023 / 15038 |
| cached tokens | 14112 / 14112 | 14112 / 14112 | 14112 / 14112 |
| chunk granularity | 160.0 ms / 160.0 ms | 157.4 ms / 160.0 ms | - / - |
| turns | 10 scored, 0 error, 0 no-done | 10 scored, 0 error, 0 no-done | 10 scored, 0 error, 0 no-done |
| underruns | 9 of 10 turns, 116 events, 53.761 s (engine 113 / 52.931 s) | 0 of 10 turns, 0 events, 0.000 s (engine 0 / 0.000 s) | 0 of 10 turns, 0 events, 0.000 s (engine 0 / 0.000 s) |

## The two sentences the brief asks for

**End of prompt to first audio.** p50 **5.678s** with the r6 ambient load and **3.882s** with the box idle (p95 6.251s and 5.316s; 10 and 10 scored turns).

**What synthesis costs Tier A.** Under the same load, TTFT p50 is **0.543s** with synthesis and **0.703s** without — -0.159s (-22.7 %) — and decode is **8.36 tok/s** with and **10.22 tok/s** without — -1.86 (-18.2 %).

## Inputs

### `with-load` — with the r6 ambient load

```
arm               with-load
engine            qwen3_tts_fq2 (adapters/qwen3_tts_fq2.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=style_prompt  version=faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 9, chunks 424)
wall              287.7 s over 30 s periods, load 9.7 s, 67.0 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.543s    0.673s    0.564s    0.520s    0.749s  10
first sentence            2.708s    3.259s    2.654s    1.754s    3.324s  10
first audio               5.678s    6.251s    5.674s    5.095s    6.326s  9
decode tok/s               8.359    10.323     8.625     6.126    10.621  10
tail latency             15.206s   19.470s   14.478s    7.444s   20.670s  9
decode tok/s (content)     8.640    10.847     8.979     6.631    11.347  10
last token                4.110s    6.515s    4.155s    1.754s    6.894s  10
last audio               19.060s   25.822s   18.900s    9.643s   27.564s  9
audio per turn            6.480s   11.776s    6.696s    0.000s   12.640s  10
LLM request wall          4.227s    6.726s    4.287s    1.853s    7.105s  10
turn wall                18.951s   25.608s   17.199s    1.863s   27.567s  10
sentences                  2.000     3.000     2.300     1.000     3.000  10
completion tokens         30.000    51.750    32.300     8.000    54.000  10
prompt tokens          15023.000 15037.650 15023.200 15008.000 15039.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          911.000   925.650   911.200   896.000   927.000  10
granularity            160.000 ms 160.000 ms 155.900 ms 149.458 ms 160.000 ms  9

underruns         9 of 10 turns, 116 events, 53.761 s total gap  (engine 113 events / 52.931 s)
```

### `idle` — engine and box idle

```
arm               idle
engine            qwen3_tts_fq2 (adapters/qwen3_tts_fq2.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=style_prompt  version=faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 426)
wall              277.5 s over 30 s periods, load 3.6 s, 67.4 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.527s    0.544s    0.528s    0.502s    0.544s  10
first sentence            2.345s    2.890s    2.244s    1.477s    3.154s  10
first audio               3.882s    5.316s    3.971s    2.561s    5.388s  10
decode tok/s              10.515    10.765    10.429     9.755    10.778  10
tail latency              6.166s    9.529s    6.231s    3.662s   10.343s  10
decode tok/s (content)    10.959    11.449    10.906    10.212    11.572  10
last token                3.340s    4.805s    3.426s    2.013s    4.909s  10
last audio                9.506s   14.310s    9.658s    5.675s   15.021s  10
audio per turn            6.640s   10.880s    6.744s    3.440s   11.600s  10
LLM request wall          3.448s    5.005s    3.553s    2.125s    5.115s  10
turn wall                 9.508s   14.313s    9.661s    5.677s   15.025s  10
sentences                  2.000     2.550     2.100     2.000     3.000  10
completion tokens         31.000    44.100    31.300    17.000    45.000  10
prompt tokens          15023.000 15037.650 15023.200 15008.000 15039.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          911.000   925.650   911.200   896.000   927.000  10
granularity            157.364 ms 160.000 ms 156.310 ms 149.458 ms 160.000 ms  10

underruns         0 of 10 turns, 0 events, 0.000 s total gap  (engine 0 events / 0.000 s)
```

### `no-tts-with-load` — with the load, NO synthesis (--no-tts)

```
arm               no-tts-with-load
engine            (none: --no-tts, LLM only)
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 0, chunks 0)
wall              273.9 s over 30 s periods, load 0.0 s, 0.0 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.703s    0.896s    0.719s    0.557s    0.902s  10
first sentence            2.797s    3.823s    2.567s    1.493s    3.831s  10
decode tok/s              10.222    11.064    10.302     9.431    11.103  10
decode tok/s (content)    10.489    11.744    10.711     9.856    11.824  10
last token                3.519s    5.364s    3.722s    2.083s    5.419s  10
LLM request wall          3.621s    5.463s    3.821s    2.182s    5.517s  10
turn wall                 3.624s    5.467s    3.824s    2.182s    5.520s  10
sentences                  2.500     3.000     2.500     2.000     3.000  10
completion tokens         30.500    44.550    31.400    18.000    45.000  10
prompt tokens          15023.000 15037.650 15023.200 15008.000 15039.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          911.000   925.650   911.200   896.000   927.000  10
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

