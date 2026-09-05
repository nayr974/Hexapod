# Task 05 Part D — the turn, end to end: `fish_omni`

Engine `fish_omni` (`adapters/fish_omni.py`), streaming=True, native rate 44100 Hz, emotion control tags, version vllm-omni 0.28.0 / fishaudio/s2-pro. Tier A `tier-a` at `http://127.0.0.1:8000/v1/chat/completions`, `priority: 0`, thinking off, `max_tokens 150`, task 03 r6 request (16k stable prefix aligned to 1600, 500-token volatile tail; 13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)).

Reproduce: `bash bench/05/run_part_d.sh fish_omni <outdir>`

## The three arms

| metric (p50 / p95) | with the r6 ambient load | engine and box idle | with the load, NO synthesis (--no-tts) |
|---|---|---|---|
| LLM TTFT | 0.646s / 0.714s | 0.504s / 0.519s | 0.700s / 0.884s |
| end of prompt -> first sentence complete | 2.001s / 3.669s | 2.235s / 2.800s | 2.339s / 3.072s |
| end of prompt -> first audio | 3.099s / 4.809s | 3.321s / 3.764s | - / - |
| LLM decode tok/s | 6.26 / 7.38 | 6.80 / 9.99 | 10.39 / 10.83 |
| LLM decode tok/s (content window) | 6.76 / 7.72 | 7.10 / 10.47 | 10.61 / 11.30 |
| last token -> last audio (tail) | 21.566s / 32.803s | 13.610s / 15.435s | - / - |
| last token | 5.505s / 7.975s | 5.581s / 6.951s | 3.769s / 7.898s |
| last audio | 29.446s / 38.449s | 19.394s / 22.006s | - / - |
| audio per turn | 5.48s / 7.84s | 6.92s / 7.85s | 0.00s / 0.00s |
| completion tokens | 34.5 / 38.5 | 36.0 / 44.1 | 31.5 / 71.3 |
| prompt tokens | 15022 / 15037 | 15022 / 15037 | 15022 / 15037 |
| cached tokens | 14112 / 14112 | 14112 / 14112 | 14112 / 14112 |
| chunk granularity | 92.9 ms / 92.9 ms | 92.9 ms / 92.9 ms | - / - |
| turns | 10 scored, 0 error, 0 no-done | 10 scored, 0 error, 0 no-done | 10 scored, 0 error, 0 no-done |
| underruns | 10 of 10 turns, 158 events, 195.255 s (engine 131 / 173.502 s) | 10 of 10 turns, 136 events, 93.942 s (engine 107 / 75.459 s) | 0 of 10 turns, 0 events, 0.000 s (engine 0 / 0.000 s) |

## The two sentences the brief asks for

**End of prompt to first audio.** p50 **3.099s** with the r6 ambient load and **3.321s** with the box idle (p95 4.809s and 3.764s; 10 and 10 scored turns).

**What synthesis costs Tier A.** Under the same load, TTFT p50 is **0.646s** with synthesis and **0.700s** without — -0.054s (-7.8 %) — and decode is **6.26 tok/s** with and **10.39 tok/s** without — -4.13 (-39.7 %).

## Inputs

### `with-load` — with the r6 ambient load

```
arm               with-load
engine            fish_omni (adapters/fish_omni.py)
capability        streaming=True  native_rate=44100 Hz  emotion_control=tags  version=vllm-omni 0.28.0 / fishaudio/s2-pro
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 360)
wall              299.9 s over 30 s periods, load 8.0 s, 53.6 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.646s    0.714s    0.621s    0.504s    0.728s  10
first sentence            2.001s    3.669s    2.350s    1.431s    3.995s  10
first audio               3.099s    4.809s    3.454s    2.506s    5.163s  10
decode tok/s               6.264     7.382     6.144     4.211     7.585  10
tail latency             21.566s   32.803s   22.304s    6.527s   35.093s  10
decode tok/s (content)     6.759     7.724     6.530     4.322     7.944  10
last token                5.505s    7.975s    5.618s    3.829s    8.834s  10
last audio               29.446s   38.449s   27.922s   10.963s   40.243s  10
audio per turn            5.480s    7.839s    5.364s    1.765s    8.173s  10
LLM request wall          5.730s    8.199s    5.909s    4.058s    9.053s  10
turn wall                29.450s   38.453s   27.925s   10.963s   40.247s  10
sentences                  2.000     3.000     2.400     2.000     3.000  10
completion tokens         34.500    38.550    31.500    21.000    39.000  10
prompt tokens          15022.000 15036.650 15022.200 15007.000 15038.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          910.000   924.650   910.200   895.000   926.000  10
granularity            92.914 ms 92.948 ms 92.900 ms 92.812 ms 92.948 ms  10

underruns         10 of 10 turns, 158 events, 195.255 s total gap  (engine 131 events / 173.502 s)
```

### `idle` — engine and box idle

```
arm               idle
engine            fish_omni (adapters/fish_omni.py)
capability        streaming=True  native_rate=44100 Hz  emotion_control=tags  version=vllm-omni 0.28.0 / fishaudio/s2-pro
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 386)
wall              290.6 s over 30 s periods, load 3.5 s, 66.8 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.504s    0.519s    0.503s    0.474s    0.520s  10
first sentence            2.235s    2.800s    2.292s    1.900s    2.842s  10
first audio               3.321s    3.764s    3.337s    2.992s    3.935s  10
decode tok/s               6.804     9.995     7.406     6.231    11.137  10
tail latency             13.610s   15.435s   13.405s   10.792s   15.855s  10
decode tok/s (content)     7.098    10.471     7.732     6.448    11.606  10
last token                5.581s    6.951s    5.388s    2.748s    7.088s  10
last audio               19.394s   22.006s   18.793s   13.700s   22.640s  10
audio per turn            6.920s    7.846s    6.683s    4.969s    8.034s  10
LLM request wall          5.800s    7.173s    5.594s    2.843s    7.297s  10
turn wall                19.397s   22.008s   18.796s   13.702s   22.641s  10
sentences                  2.000     3.000     2.200     1.000     3.000  10
completion tokens         36.000    44.100    36.000    26.000    45.000  10
prompt tokens          15022.000 15036.650 15022.200 15007.000 15038.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          910.000   924.650   910.200   895.000   926.000  10
granularity            92.948 ms 92.948 ms 92.948 ms 92.948 ms 92.948 ms  10

underruns         10 of 10 turns, 136 events, 93.942 s total gap  (engine 107 events / 75.459 s)
```

### `no-tts-with-load` — with the load, NO synthesis (--no-tts)

```
arm               no-tts-with-load
engine            (none: --no-tts, LLM only)
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 0, chunks 0)
wall              273.2 s over 30 s periods, load 0.0 s, 0.0 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.700s    0.884s    0.711s    0.544s    0.888s  10
first sentence            2.339s    3.072s    2.362s    1.478s    3.110s  10
decode tok/s              10.391    10.833    10.254     9.577    10.841  10
decode tok/s (content)    10.606    11.297    10.591     9.912    11.322  10
last token                3.769s    7.898s    4.326s    2.853s   10.797s  10
LLM request wall          3.869s    7.997s    4.426s    2.955s   10.895s  10
turn wall                 3.872s    8.001s    4.429s    2.955s   10.899s  10
sentences                  2.000     4.000     2.600     2.000     4.000  10
completion tokens         31.500    71.300    37.800    26.000   101.000  10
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

