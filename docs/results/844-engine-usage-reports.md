# 844: the engines' usage reports, switched off live (the proof)

Repo side landed `48c5d1cc1` (every vLLM unit sets `VLLM_NO_USAGE_STATS=1` and `DO_NOT_TRACK=1`; TTS gets
`HF_HUB_DISABLE_TELEMETRY=1`; d3 gets `LLAMA_ARG_OFFLINE=1`; `live_plan.ENV_INTRODUCED`). This file is the
live steps of 2026-12-06 and what proves them. Code at `1ef582123` (gx10-1 checkout), `9256f7e4a` (gx10-2).
No row of `docs/architecture/personality.md` moved: 844 is engine plumbing, outside the felt and social
layers the audit tracks. Raw files are in `bench/844/`.

## 1. What was being sent

vLLM's usage reporter writes each report to `/root/.config/vllm/usage_stats.json` in the container, then
posts it. Under `--network host` the post can reach the internet. Read from the old Tier A container after
it stopped (`docker cp` out of `qwen38-flash-rollback-6ba96e0b6457`, rows parsed as JSON lines):

| rows | first | last | 45-key full reports | 2-key heartbeats |
|---|---|---|---|---|
| 3,554 | 2026-11-11T20:31:11Z | 2026-12-06T12:32:16Z | 33 | 3,521 |

A full report's keys are the hardware (`gpu_type`, `gpu_count`, `total_memory`, `cpu_type`, `num_cpu`),
the model's shape (`architecture`, `model_architecture`, `quantization`, `max_model_len`, ...), the engine
config, `vllm_version`, `env_var_json`, `uuid`, `provider`. There is no hostname, path or prompt.

## 2. The live steps (each with a line to planning at its stop and its return)

| step | down | read back (one name per read) |
|---|---|---|
| gx10-2 checkout pulled to `9256f7e4a`, `daemon-reload` | none | the units are symlinks into the checkout |
| Tier B `tier-b-qwen36-a3b` restart | 12:25:36-12:29:23Z | `docker inspect` env: `VLLM_NO_USAGE_STATS=1`, `DO_NOT_TRACK=1` |
| TTS `tts-qwen3-vc`, d3 `decision-d3-flash` restarts | 12:29:33-12:32:34Z | TTS env `HF_HUB_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`; d3 `/proc/PID/environ` `LLAMA_ARG_OFFLINE=1` |
| Tier A recreate, `live_plan.py` 435 route, restore timer armed 12:33:24Z before the cutover | 12:33:49-12:43:42Z | `DO_NOT_TRACK=1`, `VLLM_NO_USAGE_STATS=1` on `qwen38-flash` = `6e1b972c68c3`; brain `/health` `engine_verification` `verified` 12:46:17Z |
| `HF_HUB_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1` appended to `brain.env` and `perception.env`; `restart_ordered.py` | 12:46:38-12:46:49Z | all three in each process's environ; perception `full`; first minute WARNING 0 ERROR 0 in both logs |
| Tier B and TTS stopped for the `--network none` copy (section 4) | 12:48:57-13:08:49Z | switches re-read on the restarted container |

`capture` printed `Introduced environment (844): DO_NOT_TRACK=1, VLLM_NO_USAGE_STATS=1.` The old container is
kept as `qwen38-flash-rollback-6ba96e0b6457`, exited; nothing was removed.

**One step differed from OPERATIONAL.md's 844 script.** `systemctl --user stop
hexapod-memwatch-qwen38-flash.service` failed (`not loaded`: the transient had exited and been collected),
and `set -e` ended the script before the cutover with nothing stopped. The rerun treated `LoadState
not-found` as exited, as the Rollback section says. The permanent `hexapod-memwatch.service` (a separate
unit, not in the procedure) was left running.

## 3. The usage file no longer grows

Command: `bench/844/usage-file-read.sh <container>` (`docker cp` of the file, then `wc -l`).

| read | `qwen38-flash` (new, up 12:33:51Z) | `tier-b-qwen36-a3b` | old Tier A |
|---|---|---|---|
| 12:47:59Z | absent | absent (up 12:25:54Z) | 3,554 rows, last 12:32:16Z |
| 13:09:12Z | absent (35 min up) | absent (restarted 13:08Z) | 3,554 rows, last 12:32:16Z |

The reporter writes the file before it posts, so an absent file over 35 minutes means it did not run.
The old container wrote its last row 66 s before the cutover stopped it (raw: `bench/844/usage-file-1309.txt`).

## 4. A copy that cannot reach anything tries nothing after it serves

A copy of Tier B, the unit's own image, model, revision and flags with the same switches, ran under
`--network none` (`bench/844/netnone-bench-up.sh`). Live Tier B was stopped first: a copy beside it would
have taken gx10-2's MemAvailable (44 GiB) under the 16 GiB floor. In that namespace any send off the box
fails with no route, and the kernel counts it in `/proc/<pid>/net/snmp` `Ip: OutNoRoutes`. Sampled every
15 s (`bench/844/netnone-watch.sh`, log `bench/844/netnone-outnoroutes.log`, 63 samples):

| span | OutNoRoutes |
|---|---|
| start 12:49:00Z to 12:49:15Z | 0 |
| 12:49:30Z | 14 |
| serve (`Application startup complete`) 12:52:30Z to 13:04:32Z, 12 minutes | 14, flat |

The 14 fall in the 15 s that holds `ProcessGroupGloo ... Unable to resolve hostname to a (local) address.
Using the loopback address as fallback` (12:49:26Z, torch.distributed's own init). That is a hostname
lookup, before serve, and the switches do not govern it. After serve nothing was tried. The copy's usage
file was absent. The copy was stopped by name and is gone; the restore timer was disarmed.

## Not read
- A packet capture on the live boxes (it needs root).
- The STT units: they are not vLLM and were outside 844's unit list.
