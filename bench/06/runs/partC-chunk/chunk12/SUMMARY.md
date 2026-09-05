# Task 06 Part C — the turn, end to end: `qwen3_tts_fq2`

Engine `qwen3_tts_fq2` (`adapters/qwen3_tts_fq2.py`), streaming=True, native rate 24000 Hz, emotion control style_prompt, version faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912. Tier A `tier-a` at `http://127.0.0.1:8000/v1/chat/completions`, `priority: 0`, thinking off, `max_tokens 150`, task 03 r6 request (16k stable prefix aligned to 1600, 500-token volatile tail; 13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)).

Reproduce: `bash bench/06/run_part_d.sh qwen3_tts_fq2 <outdir>`

## The three arms

| metric (p50 / p95) | with the r6 ambient load | engine and box idle | with the load, NO synthesis (--no-tts) |
|---|---|---|---|
| LLM TTFT | 0.517s / 0.586s | - / - | - / - |
| end of prompt -> first sentence complete | 2.425s / 3.104s | - / - | - / - |
| end of prompt -> first audio | 6.393s / 6.893s | - / - | - / - |
| LLM decode tok/s | 8.20 / 10.30 | - / - | - / - |
| LLM decode tok/s (content window) | 8.51 / 10.78 | - / - | - / - |
| last token -> last audio (tail) | 13.260s / 18.647s | - / - | - / - |
| last token | 4.228s / 6.277s | - / - | - / - |
| last audio | 17.066s / 24.923s | - / - | - / - |
| audio per turn | 6.84s / 12.36s | - / - | - / - |
| completion tokens | 31.0 / 46.7 | - / - | - / - |
| prompt tokens | 15023 / 15038 | - / - | - / - |
| cached tokens | 14112 / 14112 | - / - | - / - |
| chunk granularity | 170.5 ms / 462.0 ms | - / - | - / - |
| turns | 10 scored, 0 error, 0 no-done | - scored, - error, - no-done | - scored, - error, - no-done |
| underruns | 9 of 10 turns, 39 events, 42.513 s (engine 39 / 42.513 s) | - | - |

## The two sentences the brief asks for

**End of prompt to first audio.** p50 **6.393s** with the r6 ambient load and **-** with the box idle (p95 6.893s and -; 10 and - scored turns).

**What synthesis costs Tier A.** Under the same load, TTFT p50 is **0.517s** with synthesis and **-** without — - — and decode is **8.20 tok/s** with and **- tok/s** without — -.

## Inputs

### `with-load` — with the r6 ambient load

```
arm               with-load
engine            qwen3_tts_fq2 (adapters/qwen3_tts_fq2.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=style_prompt  version=faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 162)
wall              290.6 s over 30 s periods, load 8.5 s, 70.4 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.517s    0.586s    0.527s    0.504s    0.638s  10
first sentence            2.425s    3.104s    2.355s    1.359s    3.218s  10
first audio               6.393s    6.893s    6.306s    5.347s    6.933s  10
decode tok/s               8.198    10.302     8.635     6.683    10.314  10
tail latency             13.260s   18.647s   12.338s    6.667s   20.656s  10
decode tok/s (content)     8.512    10.785     8.989     6.999    10.801  10
last token                4.228s    6.277s    4.139s    2.664s    7.016s  10
last audio               17.066s   24.923s   16.477s    9.586s   27.672s  10
audio per turn            6.840s   12.360s    7.040s    2.880s   14.880s  10
LLM request wall          4.392s    6.498s    4.285s    2.765s    7.230s  10
turn wall                17.071s   24.930s   16.480s    9.588s   27.679s  10
sentences                  2.000     3.000     2.300     1.000     3.000  10
completion tokens         31.000    46.700    31.700    18.000    53.000  10
prompt tokens          15023.000 15037.650 15023.200 15008.000 15039.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          911.000   925.650   911.200   896.000   927.000  10
granularity            170.542 ms 462.000 ms 258.325 ms 170.542 ms 480.000 ms  10

underruns         9 of 10 turns, 39 events, 42.513 s total gap  (engine 39 events / 42.513 s)
```

### `idle` — engine and box idle

No `summary.json`; see `idle/turn.log`.

### `no-tts-with-load` — with the load, NO synthesis (--no-tts)

No `summary.json`; see `no-tts-with-load/turn.log`.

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

