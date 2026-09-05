# Task 06 Part C — the turn, end to end: `qwen3_tts_fq2`

Engine `qwen3_tts_fq2` (`adapters/qwen3_tts_fq2.py`), streaming=True, native rate 24000 Hz, emotion control style_prompt, version faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912. Tier A `tier-a` at `http://127.0.0.1:8000/v1/chat/completions`, `priority: 0`, thinking off, `max_tokens 150`, task 03 r6 request (16k stable prefix aligned to 1600, 500-token volatile tail; 13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)).

Reproduce: `bash bench/06/run_part_d.sh qwen3_tts_fq2 <outdir>`

## The three arms

| metric (p50 / p95) | with the r6 ambient load | engine and box idle | with the load, NO synthesis (--no-tts) |
|---|---|---|---|
| LLM TTFT | 0.511s / 0.593s | - / - | - / - |
| end of prompt -> first sentence complete | 2.691s / 3.052s | - / - | - / - |
| end of prompt -> first audio | 6.159s / 6.541s | - / - | - / - |
| LLM decode tok/s | 9.09 / 10.10 | - / - | - / - |
| LLM decode tok/s (content window) | 9.34 / 10.48 | - / - | - / - |
| last token -> last audio (tail) | 12.226s / 15.893s | - / - | - / - |
| last token | 3.904s / 4.857s | - / - | - / - |
| last audio | 16.146s / 20.365s | - / - | - / - |
| audio per turn | 7.48s / 9.70s | - / - | - / - |
| completion tokens | 32.5 / 39.5 | - / - | - / - |
| prompt tokens | 15023 / 15038 | - / - | - / - |
| cached tokens | 14112 / 14112 | - / - | - / - |
| chunk granularity | 170.5 ms / 222.0 ms | - / - | - / - |
| turns | 10 scored, 0 error, 0 no-done | - scored, - error, - no-done | - scored, - error, - no-done |
| underruns | 9 of 10 turns, 48 events, 34.061 s (engine 48 / 34.061 s) | - | - |

## The two sentences the brief asks for

**End of prompt to first audio.** p50 **6.159s** with the r6 ambient load and **-** with the box idle (p95 6.541s and -; 10 and - scored turns).

**What synthesis costs Tier A.** Under the same load, TTFT p50 is **0.511s** with synthesis and **-** without — - — and decode is **9.09 tok/s** with and **- tok/s** without — -.

## Inputs

### `with-load` — with the r6 ambient load

```
arm               with-load
engine            qwen3_tts_fq2 (adapters/qwen3_tts_fq2.py)
capability        streaming=True  native_rate=24000 Hz  emotion_control=style_prompt  version=faster-qwen3-tts local 5ae964a39fad / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
request           tier-a at http://127.0.0.1:8000/v1/chat/completions  priority=0  max_tokens=150  tail=500 tok  thinking=off
align-prefix      13630 -> 14400 tokens, 736 filler words, 4 /tokenize calls (messages form)
turns             10 (scored 10, warmup 0, error 0, no done 0, with audio 10, chunks 240)
wall              285.8 s over 30 s periods, load 8.9 s, 72.2 s audio synthesised

metric                       p50       p95      mean       min       max  n
LLM TTFT                  0.511s    0.593s    0.527s    0.498s    0.641s  10
first sentence            2.691s    3.052s    2.599s    2.109s    3.180s  10
first audio               6.159s    6.541s    6.092s    5.589s    6.680s  10
decode tok/s               9.094    10.096     8.987     7.357    10.164  10
tail latency             12.226s   15.893s   12.142s    7.950s   15.967s  10
decode tok/s (content)     9.341    10.479     9.302     7.796    10.603  10
last token                3.904s    4.857s    3.899s    2.450s    5.111s  10
last audio               16.146s   20.365s   16.041s   11.102s   21.078s  10
audio per turn            7.480s    9.704s    7.224s    2.960s    9.920s  10
LLM request wall          4.017s    4.971s    4.013s    2.565s    5.226s  10
turn wall                16.151s   20.368s   16.045s   11.105s   21.080s  10
sentences                  2.000     2.550     2.100     2.000     3.000  10
completion tokens         32.500    39.550    31.600    15.000    40.000  10
prompt tokens          15023.000 15037.650 15023.200 15008.000 15039.000  10
cached tokens          14112.000 14112.000 14112.000 14112.000 14112.000  10
uncached tokens          911.000   925.650   911.200   896.000   927.000  10
granularity            170.542 ms 222.000 ms 180.434 ms 170.542 ms 240.000 ms  10

underruns         9 of 10 turns, 48 events, 34.061 s total gap  (engine 48 events / 34.061 s)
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

