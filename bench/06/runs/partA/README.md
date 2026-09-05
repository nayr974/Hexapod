# Task 06 Part A raw output: Fish s2-pro on the vendor's fp16-codec recipe

Written 2026-09-05 21:53–22:07 UTC on `gx10-1`. Prose and the comparison against
task 05: `docs/results/06-tts-two-experiments.md` § Part A.

**Nothing under `bench/05/` was modified.** `probe.py` imports task 05's
`bench/05/adapters/fish_omni.py` unmodified and reads `bench/05/text/manifest.tsv`
and `bench/05/ref/voice.wav`; the harness run calls `bench/05/tts_feed.py`.

## The measurement

One synthesis of manifest item **06** (45 words, the longest neutral item),
streamed, with an `nvidia-smi` sampler beside it — the same shape as
`bench/05/runs/fish-util/`.

| run | chunks | audio | TTFA | `rtf_gen` | `rtf_total` |
|---|---|---|---|---|---|
| 1 Hz sampler | 41 | 15.047 s | 0.507 s | **2.064** | 2.097 |
| 200 ms sampler | 41 | 15.186 s | 0.488 s | **2.046** | 2.078 |
| harness, `tts_feed.py` | 42 | 15.047 s | 0.489 s | 2.059 | **2.092** (RTF) |

Task 05 on the same item: `rtf_gen` 2.105 / 2.136, RTF 2.118, TTFA 0.496 s,
GPU util mean 95.3 / 95.2 %.

GPU util over the synthesis window: **mean 93.2 %** (1 Hz) / **94.5 %** (200 ms),
SM clock 2411 MHz, 27–29 W. Idle before: 0 %, ~10 W.

## Reproducing it

The server must be up first (`bench/06/engines/fish_fp16/serve.sh`; see
`docs/results/06-tts-two-experiments.md` § Part A "Serving it"). Then, from the
repo root:

```bash
# 1 Hz arm
bench/06/runs/partA/sample_util.sh bench/06/runs/partA/util-1hz.csv -l 1 &
/home/ryan/venvs/vllm-omni/bin/python bench/06/runs/partA/probe.py \
    --label 1Hz --out bench/06/runs/partA/synth-1hz.jsonl
kill %1

# 200 ms arm
bench/06/runs/partA/sample_util.sh bench/06/runs/partA/util-200ms.csv --loop-ms 200 &
/home/ryan/venvs/vllm-omni/bin/python bench/06/runs/partA/probe.py \
    --label 200ms --out bench/06/runs/partA/synth-200ms.jsonl
kill %1

# the harness's own single-item RTF, comparable with task 05's Part C row
python3 bench/05/tts_feed.py --engine fish_omni \
    --manifest bench/05/text/manifest.tsv \
    --limit-ids bench/06/runs/partA/limit-ids-06.txt \
    --out bench/06/runs/partA/harness-06

# the reduction quoted in the results file
python3 bench/06/runs/partA/analyse_util.py
```

`probe.py` needs the vllm-omni venv only because that is the interpreter task 05
used; it imports nothing from vllm-omni and would run under `python3`.

## Files

| file | what |
|---|---|
| `probe.py` | one streamed synthesis of item 06 through task 05's adapter; writes the JSONL |
| `sample_util.sh` | the `nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm` sampler, both rates |
| `analyse_util.py` | util/power/clock over the `sent`→`done` window; writes `util-summary.txt` |
| `synth-1hz.jsonl`, `synth-200ms.jsonl` | the two syntheses: `load`, `sent`, `done` with chunk sizes and per-chunk arrival times |
| `util-1hz.csv`, `util-200ms.csv` | the samplers' raw output (they also cover idle time either side of the run) |
| `util-summary.txt` | the windowed reduction |
| `harness-06/` | `bench/05/tts_feed.py` on item 06 only: `items.jsonl`, `summary.json/txt`, one WAV under `listen/` |
| `limit-ids-06.txt` | the `--limit-ids` file (one line, `06`) |

## What is **not** here

**No 40-item pass, no listening folder, no instrument columns, no table row.**
The brief gates step 2 on RTF under about 1.2; it measured **2.09**, so step 2
was not run. `harness-06/listen/06-i-keep-two-maps.wav` is the single item the
probe produced and is **not** a listening set — `bench/06/listen/` has no
`fish_fp16` folder and task 05's `bench/05/listen/fish_omni/` stands unchanged.
