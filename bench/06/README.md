# `bench/06/` — task 06, two bounded TTS experiments

Brief: `docs/tasks/06-tts-two-experiments.md`. Results:
`docs/results/06-tts-two-experiments.md`. Box: `gx10-1` (GB10, sm_121, driver
580.173.02, CUDA 13.0), 2026-09-05.

Task 05's files are **not** modified by anything here; this tree imports or
copies from `bench/05/` and writes only under `bench/06/`.

## Preconditions, once, before any engine

```bash
# the record is bench/06/logs/preconditions.md, the capture preconditions-raw.txt
uptime; free -h; grep -E 'MemFree|MemAvailable|^Cached|SwapFree' /proc/meminfo
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/health   # Tier A -> 200
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8004/health   # Tier B -> 200
tr '\0' '\n' < /proc/4086353/cmdline | grep -c 'speculative-config'     # -> 0
ss -ltnp | grep -E '801[0-3]'                                           # -> nothing
```

**One TTS engine resident at a time.** Stop each before starting the next and
record `MemFree` before each start.

## Part A — Fish s2-pro on the vendor's fp16-codec recipe

Engine: `bench/06/engines/fish_fp16/`. The recipe is task 05's
`fish_qwen3_omni.gx10.yaml` with the brief's seven `extra:` keys and nothing
else; `serve.sh` is a copy of task 05's pointing at it, on `:8010`, logging under
`bench/06/logs/`.

```bash
# 1. free the page cache if MemFree is low (task 05's lever; no sudo, deletes nothing)
python3 bench/06/engines/fish_fp16/drop_pagecache.py

# 2. serve -- this is the exact configuration task 05 measured, plus the extra: block
GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
  LOG=bench/06/logs/fish-fp16-gmu0.145-ctx4096.log \
  bash bench/06/engines/fish_fp16/serve.sh
# ready in ~136 s; poll http://127.0.0.1:8010/health for 200

# 3. the utilisation probe on item 06 -- see bench/06/runs/partA/README.md
#    for the four commands and what each file is

# 4. stop, by the API server's PID; its two stage engine cores are its children
kill <api-pid>
```

`DRY_RUN=1` prints the command and the rendered deploy config without starting
anything. `bench/06/engines/fish_fp16/memsample.sh <out.tsv>` samples
`MemFree`/`MemAvailable` at 1 Hz beside a start, which is the number that decides
whether stage 1's CUDA context can be created.

**Step 2 (the 40-item pass) was not run**: the brief gates it on RTF under about
1.2 and the recipe measured 2.09. There is no `bench/06/listen/fish_fp16/`
folder and no Fish row in any task 06 table.

## Part B — faster-qwen3-tts with instruct and a short chunk

Engine: `bench/06/engines/qwen3_tts_fq2/`. Build and serve record, with both
commits and the build failure verbatim: `engines/qwen3_tts_fq2/BUILD.md`.
Row: `runs/TABLE.md`. Results: `docs/results/06-tts-two-experiments.md` § Part B.

```bash
# 1. build. NOTE the build arg: the repo's default (`--branch main`) produces an
#    image that builds and will NOT boot -- the Dockerfile's last pip line
#    (qwen-asr) downgrades transformers to 4.57.6, and upstream 0.4.0 needs 5.x.
#    BUILD.md 3.2 has the traceback. 0.2.6 is the upstream the published image
#    ran, and openai_server.py is byte-identical either way.
git clone https://github.com/mARTin-B78/dgx-spark-faster-qwen3-tts \
    /home/ryan/build/dgx-spark-faster-qwen3-tts        # 4eafdc338bc4..., v6.10
cd /home/ryan/build/dgx-spark-faster-qwen3-tts
sg docker -c "docker build --progress=plain \
    --build-arg FASTER_QWEN3_TTS_REF=0.2.6 \
    -t faster-qwen3-tts-dgx-spark:local-u026 ."        # 131 s

# 2. serve on :8013, HF cache read-only, offline. MemFree before the start goes
#    in engines/qwen3_tts_fq2/logs/mem-before.txt.
bash bench/06/engines/qwen3_tts_fq2/serve.sh start
bash bench/06/engines/qwen3_tts_fq2/serve.sh wait      # 34 s to /health 200

# 3. confirm the served request model really carries `instruct` (v6.9)
curl -s http://127.0.0.1:8013/openapi.json \
  | python3 -c "import json,sys; print(sorted(json.load(sys.stdin)['components']['schemas']['SpeechRequest']['properties']))"
# -> ['input', 'instruct', 'model', 'response_format', 'speed', 'voice']

# 4. the paced 40-item pass + both instruments + the 1 Hz sampler
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python \
  bash bench/06/run_pass.sh qwen3_tts_fq2 bench/06/runs/qwen3_tts_fq2

# 5. levels, the neutral/emotive spread, and the listening index
python3 bench/06/listen/levels.py
python3 bench/06/listen/spread.py qwen3_tts_fq2 --vs fish_omni
python3 bench/06/listen/make_index.py

# 6. item 31 three times at one seed and once at another, instruct on
python3 bench/06/engines/qwen3_tts_fq2/drift_renders.py

# 7. stop
bash bench/06/engines/qwen3_tts_fq2/serve.sh stop
```

The one voice-config change against task 05 is `"chunk_size": 4` in
`engines/qwen3_tts_fq2/config/voices.json` (the repo's v2 changelog value, 320 ms
at the 12.5 Hz codec, against the shipped 12 = 960 ms). Sampling is left unset so
the server's defaults apply — temperature 0.8, top_k 50, top_p 0.9;
`repetition_penalty` is not a key this server reads.

## Part C — the turn, end to end

For each experiment that produced a listening folder. **Only Part B did**, so
Part C is one engine: `qwen3_tts_fq2`. Part A stopped at step 1 (RTF 2.09
against the brief's ~1.2 gate), produced no `bench/06/listen/fish_fp16/`, and
therefore **no Fish turn was run**.

Raw: `bench/06/runs/partC/qwen3_tts_fq2/`. Summary written by hand beside it:
`bench/06/runs/partC/SUMMARY.md`. Serve / warm / stop records:
`bench/06/logs/partC/`. Results: `docs/results/06-tts-two-experiments.md`
§ Part C.

```bash
# 1. MemFree, ports and both tiers, before anything starts
#    -> bench/06/logs/partC/mem-before.txt
free -h; grep -E 'MemFree|MemAvailable|^Cached|SwapFree' /proc/meminfo
ss -ltn | grep -E ':801[0-3]'          # -> nothing

# 2. the same container as Part B, on :8013
bash bench/06/engines/qwen3_tts_fq2/serve.sh start
bash bench/06/engines/qwen3_tts_fq2/serve.sh wait          # 33 s to /health 200

# 3. confirm instruct is still on the served schema, and warm one sentence
curl -s http://127.0.0.1:8013/openapi.json \
  | python3 -c "import json,sys; print(sorted(json.load(sys.stdin)['components']['schemas']['SpeechRequest']['properties']))"
#   -> ['input', 'instruct', 'model', 'response_format', 'speed', 'voice']
#   warm: bench/06/logs/partC/warm.log  (adapter load + one sentence, TTFA 0.343 s)

# 4. the three arms: with the r6 load, idle, and no-tts with the load
TURNS=10 PERIOD=30 SLACK=420 \
  bash bench/06/run_part_d.sh qwen3_tts_fq2 bench/06/runs/partC/qwen3_tts_fq2
#   SLACK=420, not the default 90: task 05 Part D learned that ten 30 s turns
#   can outrun a 90 s slack window and leave the last turns running with the
#   load already finished, which breaks the like-for-like pair.

# 5. stop, and confirm the box is back where it started
bash bench/06/engines/qwen3_tts_fq2/serve.sh stop
free -h; ss -ltn | grep -E ':801[0-3]'                     # -> nothing
for p in 8000 8004; do curl -s -o /dev/null -w "$p %{http_code}\n" http://127.0.0.1:$p/health; done
```

`bench/06/run_part_d.sh` is `bench/05/run_part_d.sh` with **three functional
lines changed** — the adapter-resolution `sys.path` and `turn.py` come from
`bench/06/`, and `PYTHONDONTWRITEBYTECODE=1` is exported — plus five label
strings that say task 06. `bench/06/turn.py` is a **byte-identical copy** of
`bench/05/turn.py` (sha256
`5f51cf8145fda93f9d7eb900254e1bc33a912c8b6e9bd66589366d920be5c3d0`): `turn.py`
puts its *own* directory at the front of `sys.path` and does `import tts_feed`,
so run out of `bench/06/` it picks up `bench/06/tts_feed.py` and hence
`bench/06/adapters/`, where `adapters.qwen3_tts_fq2` lives. `gpu_sample.sh` is
still `bench/05`'s and `loadgen.py` still `bench/03`'s, both unmodified, and the
`box()` Tier A PID is the `${TIER_A_PID:-4086353}` form task 05 Part D fixed it
to, so both tier PIDs appear in every `box-*.txt`.

**The load caveat, unchanged from task 05 Part D.** `bench/03/loadgen.py` has no
option to turn its own interactive stream off (`--route` takes
`ambient|scene|floor` only; the interactive period is a constant, not a flag),
so it is run **as is** on the r6 flags and every loaded arm carries r6's own
30 s interactive fire — priority 0, 150 tokens, Tier A — on top of ambient,
scene and floor. Both loaded arms carry it identically, so the with-TTS /
without-TTS pair is like for like; the `with-load` / `idle` pair is against a
slightly heavier load than "ambient only". Each arm records this in
`load-note.txt`.

**The turn's sentences *do* carry tags — the brief expected otherwise.** The
brief's Part C assumed Tier A's own output carries no `[tags]`, so `instruct`
would not be exercised. It does: Tier A opened its reply with an emotion tag in
**30 of 30 turns** (`[EMOTION:confused] I'm not sure I follow, Tomas. …`). The
adapter strips the tag out of `input` — nothing is read aloud — and, `instruct`
being served, turns it into a style string; but Tier A's vocabulary is not the
manifest's Fish vocabulary, so `emotion:confused` is not a `TAG_INSTRUCTIONS`
key and every one fell to the adapter's *derived* branch. The first sentence of
all 20 TTS turns went out with `instruct: "sound emotion:<x>"` — `confused` ×13,
`curious` ×5, `thinking` ×1, `happy` ×1. Reconstructed offline from the recorded
reply text, no server involved: `bench/06/logs/partC/instruct-in-turn.txt`. So
`instruct` **was** exercised in Part C, but only ever with a derived nonsense
string; **Part B remains the measurement of what `instruct` does with real
tags**, and Part C measures the engine's latency inside a real turn while
carrying one.

### Addendum — `chunk_size` 8 and 12 under the r6 load

Does a bigger chunk fix what Part C found (`chunk_size: 4` at RTF 1.62 inside a
turn, 9/10 turns underrunning)? Two extra `with-load` arms, run 2026-09-05
23:16–23:31 UTC. Raw: `bench/06/runs/partC-chunk/` (`SUMMARY.md`, `chunk8/`,
`chunk12/`); serve / warm / stop records: `bench/06/logs/partC-chunk/`. Results:
`docs/results/06-tts-two-experiments.md` § Part C → *Addendum*.

Two knobs were added for it, both defaulting to the previous behaviour exactly:

- `serve.sh` **`CONFIG_DIR`** (default `config`) — the host directory
  bind-mounted at `/config`. `start` now also prints the mounted `chunk_size`
  and aborts if the directory has no `voices.json`.
- `run_part_d.sh` **`ARMS`** (default `with-load idle no-tts-with-load`) — the
  subset of arms to run. Its `SUMMARY.md` writer already tolerated a missing arm.

`config-chunk8/` and `config-chunk12/` are each a `cp -a` of `config/` with **one
line of `voices.json` changed** and nothing else; `run_server.py` and
`speakers/ref_voice.pt` are byte-identical across all three, and none of the
three has a `seed` key, so the server's derived default `780975343` applies
throughout.

```bash
# for N in 8 12 -- one engine resident at a time, container stopped after each
free -h; grep -E 'MemFree|MemAvailable' /proc/meminfo   # -> logs/partC-chunk/chunkN/mem-before.txt
ss -ltn | grep -E ':801[0-3]'                          # -> nothing

CONFIG_DIR=config-chunkN bash bench/06/engines/qwen3_tts_fq2/serve.sh start
CONFIG_DIR=config-chunkN bash bench/06/engines/qwen3_tts_fq2/serve.sh wait   # 36-37 s
curl -s http://127.0.0.1:8013/health                   # {"status":"ok","model_loaded":true}

# warm one sentence + confirm chunk_size on the wire: the first server chunk is
# exactly chunk_size x 80 ms of PCM (640 ms for 8, 960 ms for 12, 320 ms for 4).
# The server never logs the chunk size, so this probe is the confirmation.
#   -> bench/06/logs/partC-chunk/chunkN/warm.log

# ONLY the with-load arm. The no-TTS baseline is Part C's own
# (10.222 tok/s p50, TTFT 0.703 s) and was NOT rerun.
ARMS="with-load" TURNS=10 PERIOD=30 SLACK=420 \
  ADAPTER_OPT="voices_json=$PWD/bench/06/engines/qwen3_tts_fq2/config-chunkN/voices.json" \
  bash bench/06/run_part_d.sh qwen3_tts_fq2 bench/06/runs/partC-chunk/chunkN

CONFIG_DIR=config-chunkN bash bench/06/engines/qwen3_tts_fq2/serve.sh stop
free -h; ss -ltn | grep -E ':801[0-3]'                 # -> nothing
for p in 8000 8004; do curl -s -o /dev/null -w "$p %{http_code}\n" http://127.0.0.1:$p/health; done
```

`ADAPTER_OPT` points the adapter at the same `voices.json` the container mounts,
so `load_info.chunk_size_frames` / `seed_effective` in `turns.jsonl` describe the
configuration that actually ran.

**The answer, in one line:** none of the three keeps up (all underrun 9/10
turns); `chunk_size: 8` is the only one whose per-chunk cadence beats real time
(RTF 0.87) and it costs 0.48 s of first audio; `chunk_size: 12` is worse than 8
everywhere. With **no** TTS engine on the box, the r6 load plus Tier A already
sit at 96 % GPU utilisation through every one-second sample of every decode
window, so this is a shared-GPU problem that `chunk_size` can only
redistribute. Full numbers: `bench/06/runs/partC-chunk/SUMMARY.md`.

### How bench/06 runs the task 05 harness without touching bench/05

`tts_feed.py` puts its own directory at the front of `sys.path` and imports
`adapters.<name>`, and there is no `--adapters-dir`, so a task-06 adapter cannot
be reached from `bench/05/tts_feed.py` without editing a task-05 file.

- `bench/06/tts_feed.py` is a **byte-identical copy** of `bench/05/tts_feed.py`
  (sha256 `06ddf2d42abe9ee3f83f3351249fa5c8a8ffec606e008068494e544b3bc2409d`).
- `bench/06/adapters/__init__.py` **extends its package `__path__`** with
  `bench/05/adapters`, so `base.py`, `qwen3_tts.py`, `fish_omni.py` and the rest
  are read, not duplicated. `PYTHONDONTWRITEBYTECODE=1` (set by
  `bench/06/run_pass.sh`) keeps a `__pycache__` out of that directory.
- `bench/06/run_pass.sh` is `bench/05/run_pass.sh` with four lines changed; the
  manifest, `gpu_sample.sh`, `fidelity.py` and `intelligibility.py` are
  bench/05's, unmodified.
- `bench/06/text` is a symlink to `../05/text`, so the forty items and the file
  names are identical across the two tasks.
- `bench/06/listen/levels.py` and `make_index.py` are copies that operate on
  `bench/06/listen/`; `spread.py` is new (neutral/emotive level spread and the
  per-tag rank correlation against a bench/05 engine).

## Layout

```
bench/06/engines/fish_fp16/   Part A: the fp16 recipe, serve.sh, page-cache scripts
bench/06/logs/                preconditions, serve logs, rendered deploy configs,
                              MemFree samples, start/stop records
bench/06/runs/partA/          Part A step 1: the probe, both samplers, the
                              single-item harness run  (README.md beside it)
bench/06/engines/qwen3_tts_fq2/   Part B: BUILD.md, serve.sh, config/ (voices.json
                              with chunk_size 4), upstream/ as read, drift_renders.py,
                              logs/ (build failure, boot, openapi, mem, drift)
bench/06/adapters/            Part B: qwen3_tts_fq2.py + a package that reads
                              bench/05/adapters
bench/06/tts_feed.py          byte-identical copy of bench/05/tts_feed.py
bench/06/run_pass.sh          bench/05/run_pass.sh with four lines changed
bench/06/runs/qwen3_tts_fq2/  Part B: the 40-item pass and both instruments
bench/06/runs/drift/qwen3_tts_fq2/  Part B: the seeded item-31 renders
bench/06/runs/TABLE.md        the per-engine table
bench/06/turn.py              Part C: byte-identical copy of bench/05/turn.py
bench/06/run_part_d.sh        Part C: bench/05/run_part_d.sh, three lines changed
bench/06/runs/partC/          Part C: the three arms + SUMMARY.md
bench/06/logs/partC/          Part C: MemFree before/after/stop, warm, openapi,
                              start and run logs
bench/06/engines/qwen3_tts_fq2/config-chunk8/, config-chunk12/
                              Part C addendum: config/ copied with only
                              voices.json's chunk_size changed
bench/06/runs/partC-chunk/    Part C addendum: chunk8/ and chunk12/ with-load
                              arms + SUMMARY.md (chunk 4 vs 8 vs 12)
bench/06/logs/partC-chunk/    Part C addendum: mem before/after/stop, warm and
                              the chunk-cadence probe, start/stop and run logs
bench/06/listen/              listening folders, INDEX.md, levels.tsv
```
