# Task 01: GX10 baseline and Tier A LLM

Phase 1 of `REWRITE-PLAN.md`. This task establishes the box, its idle cost,
the power-input question, and the main language model serving under a load
shaped like the real robot's. Nothing else. STT, TTS and the head link are
tasks 02 to 04.

Results go to `docs/results/01-gx10-baseline-and-tier-a.md`. Raw output,
scripts and logs go under `bench/01/`.

## Goal

By the end of this task we know, from files in this repo:

1. What this box is: versions, memory, storage, USB and network hardware.
2. What it costs to leave it on: idle power and temperature, headless.
3. Whether it runs from a 140 W, 28 V USB-C source, and if so whether it
   throttles. (Ryan does the physical part.)
4. Tier A serving on vLLM: which model, which flags work on GB10, memory
   used, and the interactive latency under ambient load with priority
   scheduling actually engaged.

## Part A: system inventory

Record to `bench/01/sysinfo.txt` and summarize in the results file.

- `uname -a`, `cat /etc/os-release`, DGX OS version if reported separately.
- `nvidia-smi`, `nvidia-smi -q | head -80`, CUDA toolkit version, driver
  version, `nvcc --version` if present.
- `free -h`, `df -h`, `lsblk`.
- `lsusb`, `lsusb -t`, `lspci`, `ip link`, Wi-Fi chipset (`lspci` or
  `lshw -C network`), whether the Wi-Fi driver reports AP mode support
  (`iw list | grep -A8 "Supported interface modes"`).
- Python version, whether Docker and the NVIDIA container toolkit are
  installed and working (`docker run --rm --gpus all` on a small CUDA image).
- Thermal and power telemetry available: what `nvidia-smi -q -d
  POWER,TEMPERATURE,CLOCK` reports, whether `sensors` or sysfs hwmon nodes
  expose SoC and board temperatures, whether any node reports input power.

Expectation from `DESIGN-SUMMARY.md`: 128 GB unified, 20-core Arm, Blackwell
sm_121, 4 USB-C, 10 GbE, ConnectX-7, Wi-Fi 7. Note anything that differs.

## Part B: idle baseline

Headless, no engines running, display off or disconnected, Wi-Fi as it is.

- Sample every 10 s for 15 minutes: GPU power and temperature from
  `nvidia-smi`, any SoC or board temperature node, CPU load. Script it;
  save the script and the CSV under `bench/01/idle/`.
- If Ryan has a wall meter on the adapter, he records the wall watts at
  minute 5, 10 and 15 in the results file. The community figure is about
  22 W idle after the firmware update; note the firmware version.
- Record fan behaviour (audible, and any reported RPM).

## Part C: the 28 V power test (Ryan present)

Ryan supplies a 140 W USB-C PD adapter (28 V, 5 A) and, if available, a
PD analyser or the wall meter.

1. With the box shut down, swap the stock 240 W adapter for the 140 W one.
   Boot.
2. Record from the box: `dmesg | grep -i -E "pd|power|usb.*type"`, every
   `/sys/class/power_supply/*/` node and its `uevent`, `nvidia-smi -q -d
   POWER` for any reported power cap or throttle reason, and whether the
   firmware reports a reduced power mode (look for a 30 W or "safety" mode
   in `dmesg`, `journalctl -b`, and `nvidia-smi -q`).
3. Repeat Part B for 5 minutes on the 140 W adapter.
4. Run the Part E interactive benchmark for 5 minutes on the 140 W adapter
   and compare TTFT, decode rate and clocks to the stock adapter.
5. Swap back to the stock adapter. Record the same nodes again.

Outcome to state plainly: boots, does not boot, boots but capped (at what),
boots and throttles under load (to what). This decides the power station in
`DESIGN-SUMMARY.md` section 5.

## Part D: Tier A serving

Target: Qwen3.8-27B at NVFP4 if a checkpoint exists on the Hub with a
revision that vLLM loads on GB10; otherwise the best available quantization
of the same model (INT8 compressed-tensors is the current production choice
on the workstation). Record the exact repo id and revision used.

Runtime: start with NVIDIA's vLLM build for DGX Spark (the NGC container or
the Spark playbook instructions), since upstream `vllm/vllm-openai` images
are x86 only. Record which build, which vLLM version, and how it was
launched. If a source build is needed, record the commit and the build
time.

Flags to bring up, in this order, recording pass or fail and memory for
each step:

1. Plain serve, `--max-model-len 65536`, `--max-num-seqs 8`.
2. `--enable-prefix-caching`. Verify with two identical 16k prompts that the
   second reports cached tokens (check the `usage` field or the vLLM metrics
   endpoint for prefix cache hits).
3. `--scheduling-policy priority`. Verify it is honoured: see Part E.
4. MTP speculative decoding, `{"method":"mtp","num_speculative_tokens":3}`.
   Record acceptance rate from the metrics endpoint. The workstation needed
   a patched `config.json` so the draft head was not quantized; check
   whether this checkpoint has the same issue before applying that patch.
5. `--kv-cache-dtype fp8`. Record whether it loads and whether TTFT or
   decode change.
6. Tool calling: `--enable-auto-tool-choice` with the parser the model's
   card recommends. One request with a tool definition must return a parsed
   tool call.
7. Vision: one request with one image and one with four images must
   return a sensible description. Record `--limit-mm-per-prompt`.

Record for the final configuration: GPU memory after load, memory after
one 64k-context request, and the full launch command. Put a launch script
under `bench/01/vllm/` and, when stable, a draft systemd unit under
`deploy/`.

`VLLM_USE_DEEP_GEMM=0` is not set unless something fails without it, and
then the failure is recorded first.

## Part E: the robot-shaped benchmark

Write `bench/01/loadgen.py` (Python, `httpx` or `openai` client, no other
dependencies). It models the brain's real traffic from `REWRITE-PLAN.md`
section 6.1 and `RRROBOT-ONDEVICE-REVIEW.md` section 2:

- **Interactive turn**, priority 0: a stable 16k-token system prefix (same
  text every call) plus a 1.5k-token volatile tail (room block, self block,
  recall, wall clock, user text; varies every call), streaming, 150-token
  reply. One every 30 s.
- **Ambient appraiser**, priority 1: a 4k-token stable prefix plus a 1k
  volatile brief, 60-token JSON reply. One every 10 s.
- **Scene gist**, priority 1: one image plus a 500-token prompt, 80-token
  reply. One every 20 s.
- **Floor classifier**, priority 1: 300-token prompt, 24-token reply,
  1 s client timeout. One every 30 s, offset from the interactive turn by
  2 s.

Measure over 30 minutes, then over 60 minutes for the final configuration:

| Metric | How |
|---|---|
| Interactive TTFT p50, p95, warm (prefix cached) | client-side, first streamed token |
| Interactive decode tok/s | client-side |
| Ambient TTFT p50 | client-side |
| Floor classifier timeouts | count of 1 s deadline misses |
| Prefix cache hit rate | vLLM metrics endpoint |
| MTP acceptance rate | metrics endpoint |
| GPU power, temperature, clocks | `nvidia-smi` sampled every 10 s |
| Wall watts | Ryan's meter, minute 10 and 30, if available |
| Memory | `nvidia-smi` and `free -h` at minute 30 |

Run the 30-minute measurement three ways and record all three:

1. Priority scheduling on, `priority` sent on every request.
2. Priority scheduling on, `priority` field omitted (this is what the
   current Cortex gateway does, so it is the baseline).
3. Priority scheduling off.

Expectations to check against, from `DESIGN-SUMMARY.md`: prefill around
4,000 tok/s, decode 28 to 38 tok/s, warm TTFT around 0.5 s, 60 to 90 W
under inference. Say where this box differs.

## Acceptance

- Parts A, B and D are recorded in files. Part C is recorded, or recorded
  as "not run, adapter not available".
- The final Tier A configuration survives the 60-minute run with no
  restarts, no OOM and no floor-classifier timeout rate above 5 percent.
- The three priority runs are in the results file side by side, with the
  conclusion stated in one sentence: does sending `priority` reduce
  interactive TTFT under ambient load on this box, and by how much.
- `deploy/` has a draft unit for Tier A. `bench/01/` has every script
  needed to reproduce the numbers.

## Out of scope for this task

STT, TTS, diarization, ONNX Runtime, the Tier B model, the head link, the
second GX10, and any tuning beyond what Part D lists. If something outside
this list blocks a step, record it and continue with the next part.
