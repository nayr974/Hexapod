# 424: the Unsloth GGUF screen (a measurement)

Brief: `docs/tasks/424-the-unsloth-gguf-screen.md`, with planning's 2026-11-10 amendments
(space freed by decisions 159/160, so BOTH arms; engine stopped under a guard, decision 157).
Serves `personality.md` section 3.7 (the decision engine and the model); no audit row moved: a
screen of a candidate engine changes nothing the robot runs until a port brief lands.
Box gx10-1, driven from gx10-2 over SSH. Raw: `bench/424/raw/`; scripts: `bench/424/*.py|sh`
(the copies that ran live in `~/bench-archive/424/scripts/` on gx10-1, byte-identical).

## Versions

| what | value | read by |
|---|---|---|
| llama.cpp | ggml-org/llama.cpp `15759e0ca9d5caa7f9d31cd999c2434f17e7a1f5` (2026-11-10T18:53:47+08:00), mainline, NOT the MTP branch; `llama-server --version`: `0.9.0-dev (build 1, commit 15759e0)` (shallow clone, so "build 1") | `raw/build.log` |
| build | `cmake -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF`, GNU 13.3.0, aarch64 | `bench/424/build.sh` |
| CUDA | nvcc 13.0, V13.0.88 (`/usr/local/cuda/bin/nvcc --version`) | |
| driver | NVIDIA 580.173.02 open kernel module (`nvidia-smi`, `/proc/driver/nvidia/version`); kernel 6.17.0-1032-nvidia | |
| GPU | NVIDIA GB10, 121 GiB unified (`free -b` total 130,596,052,992 B) | |
| model | `unsloth/Qwen3.8-Flash-Next-GGUF` (arch `qwen4exp`), UD-IQ4_XS shards 1-3 + an engram table stamped as shard 4/4 | `raw/hf-tree.json`, `raw/sha256.txt` |
| live tree | `8fe7f8dd9cc0` (gx10-1 `/home/ryan/Repos/Hexapod`), code used read-only to render the seal | `git -C ... log -1` |

## Downloads (engine up, 11:35Z-12:04Z)

`bench/424/download.sh` (curl, public repo, no token, no HF cache touched), free space read before
each file and a file leaving < 30 GB spare refused (none was). Fetched: UD-IQ4_XS
`-00001..3-of-00004` (64.87 GB; its bundled IQ4_NL table `-00004` NOT fetched), `engram/*Q8_0*`
(54.40 GB, 427 s), `engram/*BF16*` (102.40 GB, 745 s), `engram/set_split.py`, `engram/README.md`.
All five LFS files: sha256 MATCH their LFS oid (`raw/sha256.txt`). Then
`python3 -I engram/set_split.py <table> 4 4` on both tables (two header bytes; post-stamp sha256
also in `raw/sha256.txt`), and `hf/armB/`, `hf/armC/` hold symlinks (shards 1-3 + the table as
`-00004-of-00004.gguf`). Free on `/` after: 112 GB (`df`). Nothing deleted; all stays under
`~/bench-archive/424/`.

## The seal and the turns

- **Seal** (`bench/424/seal.txt`, 56,291 chars): `bench/424/render_seal.py`, the live tree's
  `ContextAssembler` + `prelude_for_store` on `Store.open_read_only(hexapod.db)`, aligned with
  `tier_a_counter` against Tier A (127.0.0.1:18300, the live argv's port), no tools. Tier A counts it
  **14,400**; llama.cpp's `/tokenize` **14,401**; as a chat prompt `prompt_n` **14,419**. The live
  19,200 is this plus the 23-tool head: the brain's own first warm after the window read
  `prompt 19217, cached 0, ... 23 tool spec(s), history 0 turn(s)` (brain.log 12:27:09Z). The
  replay and prefill here are no-tools, per the brief, so 14.4k is the seal measured.
- **Turns** (`raw/turns-src.jsonl`): `bench/424/pick_turns.py`, mode=ro: `role='user' AND source
  IN ('voice','web') AND session_id='reachy'` (the live session; every bench/probe session has
  its own id and is excluded by it), non-empty, newest 40: ids 19785..(2026-11-08T16:52:31Z to
  2026-11-10T01:04:43Z). Sent only to the bench llama-server; nothing to the brain or its session.

## The window (engine down 12:07:25Z, serving again 12:26:06Z)

`bench/424/run_arms.sh` as `systemd-run --user --unit=b424-window --collect`. It armed
`b424-guard.timer` (`systemd-run --user --on-active=75min ... /usr/bin/docker start
qwen38-flash`, CLAUDE.md's arm-before-stop, same form as `window_receipt.sh arm_guard`) at
12:07:23Z, then `docker stop -t 30 qwen38-flash` (rc 0, 12:07:25Z). Each arm:
`llama-server -m <arm>/...-00001-of-00004.gguf --host 127.0.0.1 --port 18424 -c 24576 -ngl 999
-lm mmap --fit off -np 1 --metrics --no-webui` (`-lm mmap` is this build's `--mmap`; no mlock),
port 18424 free by `ss -ltnp`; a 2 s memwatch (`raw/memwatch-<arm>.tsv`) with an 8 GiB
MemAvailable kill floor (never hit); `bench/424/client.py` (prefill x2, decode 256, replay 40);
server stopped by its PID (SIGTERM, exit 0). Then `docker start qwen38-flash` 12:16:43Z, Tier A
`/v1/models` 200 at 12:26:06Z (563 s load), guard disarmed on that 200 (`raw/window.log`).

Sampling for every request: temperature 0.7, top_p 0.8, top_k 20, min_p 0, presence_penalty 1.5,
repeat_penalty 1.0, `chat_template_kwargs.enable_thinking=false` (no reasoning content came back
on any output). Numbers below are llama-server's own `timings` (`raw/measure-<arm>.json`).

## Results

| | B: UD-IQ4_XS + Q8_0 engram | C: UD-IQ4_XS + BF16 engram (mmap) |
|---|---|---|
| loads | yes, 244 s to /health 200 (main shards cold) | yes, 95 s (main shards still in page cache from B) |
| GPU (CUDA) memory, nvidia-smi per-process | 62,777 MiB after load, 62,849 after runs | 62,777 / 62,849 MiB |
| server RSS after runs (RssAnon / RssFile) | 1.86 GiB (1.00 / 0.81) | 1.90 GiB (1.00 / 0.85) |
| system MemAvailable, min over the arm | 53.60 GiB (12:12:50Z) | 53.34 GiB (12:16:27Z) |
| page cache (`Cached`) after load | 53.6 GiB | 54.6 GiB |
| prefill, 14,419 tokens uncached (`cache_prompt:false`), 2 runs | 18,601 / 18,109 ms = **775 / 796 tok/s** | 18,603 / 18,053 ms = **775 / 799 tok/s** |
| decode, 256 tokens (`ignore_eos`) | 10,893 ms = **23.41 tok/s** | 10,773 ms = **23.67 tok/s** |
| replay: 40 turns, errors | 40, 0 | 40, 0 |
| replay tail prefill (seal cached, `cache_n` 14,405; tail median 19 tokens) | median 253 ms, max 330 | median 249 ms, max 317 |
| replay output tokens median / max; decode median | 22 / 45; 23.29 tok/s | 19.5 / 46; 23.62 tok/s |
| replay wall per turn median / max | 1.19 / 2.16 s | 1.08 / 2.13 s |
| finish reasons | 40 stop | 40 stop |
| **loops** (a word 6-gram x3 in one output) | **0 / 40** | **0 / 40** |
| runs after load | 97.7 s | 94.6 s |

Memory (`raw/mem-snapshots.txt`): with the engine stopped MemAvailable was 116.8 GiB; each arm put
~61.3 GiB in CUDA buffers and its engram table stayed on the CPU side (`per_layer_token_embd` is a
`LAYER_INPUT`/`GET_ROWS` tensor in `src/llama-arch.cpp`), file-backed and mmap'd: the 102 GB BF16
table cost C no more resident memory than B's 54 GB table, and neither arm moved anonymous memory
(AnonPages 0.63 to 1.65 GiB system-wide). Neither came within 45 GiB of the 8 GiB floor. Neither
arm fits BESIDE the live engine: it holds ~80 GiB of CUDA memory (81,991 MiB, nvidia-smi,
engine-up snapshot), so a bench arm needs the engine stopped and a port replaces it.

The outputs read in character (39/40 B and 38/40 C carry the `[EMOTION:...]` tags the prompts ask
for; samples in `raw/turns-<arm>.jsonl`, every output kept, each file ~21 KB). Ryan reads them.

Commands for the derived columns: `python3 -I bench/424/loops.py raw/turns-B.jsonl
raw/turns-C.jsonl` (loops, output tokens, decode medians); memwatch extremes by `awk` over the
tsv (min of column 2, max of 6-8); tail prefill medians from `timings.prompt_ms` in the jsonl.

## Reading, and the engine port

- B and C are the same speed to within 0.3 tok/s decode and 0.4% prefill, and the same memory: the
  table type changes only what the n-gram lookup returns, not its cost. C (lossless table) is
  therefore free over B on this box; neither looped on his 40 turns.
- Against the live NVFP4 engine, the only same-day reading is the brain's first warm after the
  window: 19,217 uncached tokens in 10,610 ms (~1,811 tok/s, with tools, first request after a
  cold load). llama.cpp's 775-799 tok/s on 14,419 tokens is under half that, so a cold seal costs
  ~18 s here against ~11 s live. Decode 23.4-23.7 tok/s sits beside the dated 25.5 tok/s baseline
  of `turn-latency-invariants.md` (2026-09-23, another engine, before the 10-16 page-cache
  re-dating), which is not a same-conditions comparison and is not one here.
- Worth the engine port? **Not on speed**: if any arm is, it is C (the lossless table at no
  cost in memory or speed, ~62.8 GiB against the live ~80 GiB), but its cold prefill is ~2x slower
  than what runs now; the case for a port is quality (Ryan's read of the saved turns), not latency.

## Not done / deviations

- "Ten minutes of runs per arm after load" was used as the ceiling (client budget 600 s): the
  brief's runs (2 prefills, a 256-token decode, 40 turns) took 97.7 s and 94.6 s, so each arm
  stopped then. No soak beyond that.
- The seal is the 14.4k no-tools render, not the 19.2k with the tool head (above).
- No fincore/mincore read of the engram's resident pages (no `fincore` on gx10-1).

## After the window

TierA `/v1/models` 200 (12:26:06Z, and again 12:27:28Z); brain `/health` status `ok`,
`engine_verification` status `verified`, `block_agrees` true, `lock_agrees` true, BUT its
`started_at` still reads 11:16:15Z (the pre-window start; container id unchanged, f40fa3b8): the
brain did not re-verify the `docker start` of the same container (finding, read 12:27:50Z).
`python3 tools/hexapod-bootcount.py "2026-11-10T12:26:06Z"` (live tree): WARNING 0, ERROR 0, clean.
The brain did not restart; during the outage it logged one `prefix warm failed (tier a is not
answering)` WARNING per 120 s (5, 12:16:57Z-12:24:58Z), and its first warm after succeeded at
12:27:09Z. Failed user units: only `update-notifier-crash`. brain and perception active.
