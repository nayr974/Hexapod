# 194 stage 3 -- stand-in boot verification, in order
# Derived 2026-10-16T03:37Z..03:55Z.  Nothing here was executed by Claude.
# L = /tmp/.../scratchpad/stage3/standin_boot.log  (capture it first)

    docker logs qwen38-standin-194 > "$L" 2>&1

**Slice to the CURRENT boot before reading anything.**  `docker logs` on the live
engine carries 31 boots back to 10-02; reading its head gave me a 10-02 boot.
For a fresh container there is only one boot, but do it anyway so the habit holds:

    LAST=$(grep -n 'non-default args' "$L" | tail -1 | cut -d: -f1); tail -n +"$LAST" "$L" > "$L.boot"

---

### 0. MemAvailable, continuously, from before the stop until after warmup
    while :; do printf '%s %s\n' "$(date -u +%H:%M:%SZ)" \
      "$(awk '/^MemAvailable/{printf "%.2f GiB", $2/1048576}' /proc/meminfo)"; sleep 5; done
**PASS:** never below **8.0 GiB**.  **ABORT THE BOOT at 4.0 GiB** (see item 1).
Run this in its own pane *before* stopping the live engine, so you have the
pre-stop baseline in the same series.

### 1. The serve line, read off the boot -- not off the create script
    grep -m1 'non-default args' "$L.boot" | tr ',' '\n' | grep -E \
      "gpu_memory_utilization|scheduling_policy|kv_cache_dtype|mamba_ssm|served_model_name|host|port|load_format|safetensors_load_strategy|reasoning_parser|tool_call_parser|mm_processor_cache_gb|max_model_len|max_num"
**PASS:** `gpu_memory_utilization: 0.672`, `scheduling_policy: 'priority'`,
`host: '127.0.0.1'`, `port: 18300`, `served_model_name: ['qwen3.8-flash-next']`,
`safetensors_load_strategy: 'lazy'`, `tool_call_parser: 'qwen3_coder'`,
`reasoning_parser: 'qwen3'`, `kv_cache_dtype: 'fp8'`,
`mamba_ssm_cache_dtype: 'bfloat16'`, `mm_processor_cache_gb: 0.0`.
`--scheduling-policy` is on this list because it was **silently lost across an
earlier swap for seven boots**.  Read it; do not assume it.

### 2. PLE mode actually selected -- the item-3 ruling, confirmed or refuted
    grep -nE 'Ple|PLE|io_uring|DiskTable|O_DIRECT|mapped_host|shared table|packed mmap' "$L.boot"
**PASS:** evidence of the **io_uring / DiskTable** path and **no** reference to a
`mapped_host` allocation, to `/dev/shm/vllm-ple`, or to populating a shared
table.  **FAIL (the blocker):** an `EPERM` / "Operation not permitted" from
`io_uring_setup`, or `ImportError: Qwen4Exp requires b12x.sequence.ple_embedding`.
That is the AppArmor restriction (`apparmor_restrict_unprivileged_io_uring = 1`)
and it means stop, not retry. Also confirm the 26.82 GiB packed_u8 was **not**
rebuilt:
    ls -la /home/ryan/.cache/vllm/ple_cache/*/ ; ls -la /dev/shm/vllm-ple 2>&1
**PASS:** the old packed_u8 keeps its 2026-09-21 mtime and `/dev/shm/vllm-ple`
does not exist.

### 3. The memory profile -- checks the GMU derivation's weakest term
    grep -nE 'gpu_worker.py:9|Available KV cache memory|GPU KV cache size|Free memory on device' "$L.boot"
**PASS (predicted, falsifiable):** "Desired GPU memory utilization is (0.672,
~81.74 GiB)", **consumed ~71.9 GiB** (= W 68.30 + N 3.59), peak activation
~1.9 GiB, CUDAGraph ~0.03 GiB, "Available KV cache memory: **~7.9 GiB**",
"GPU KV cache size: **~615,000 tokens**".
**If consumed differs from 71.9 GiB by more than ~1 GiB, the derivation's N term
is wrong** -- recompute the GMU from *this* line before any second boot.
If the engine refuses to start for want of KV, that is the cheap failure: raise
the GMU using this line's own numbers, not mine.

### 4. `/v1/models` -- status and the served id
    curl -s -m 10 -o /tmp/m.json -w 'http=%{http_code}\n' http://127.0.0.1:18300/v1/models && \
      python3 -I -c "import json;d=json.load(open('/tmp/m.json'));print(d['data'][0]['id'], d['data'][0]['max_model_len'], d['data'][0]['root'])"
**PASS:** `http=200`, id **exactly** `qwen3.8-flash-next`, max_model_len
`262144`.  `root` **will change** to the new snapshot path -- that is expected
and is not a failure.  Any other `id` 404s the brain.

### 5. The listener -- loopback only, and NOT a global address
    ss -ltnp | grep 18300
    ss -H -ltn | awk '{print $4}' | grep -E '^(0\.0\.0\.0|\*|\[::\])' | sort -u
**PASS:** first command shows `LISTEN ... 127.0.0.1:18300`; the engine's port
does **not** appear in the second command's output.  Baseline for the second
command tonight (03:47Z) was `0.0.0.0:22`, `[::]:22`, `*:3389` -- three entries,
none of them 18300.  **FAIL:** `0.0.0.0:18300` or `[::]:18300`, i.e. the engine
is on the house LAN; stop it immediately.

### 6. THE ATTENTION BLOCK SIZE -- read it from the boot's own line
    grep -nE 'attention block size|block_size|Setting attention' "$L.boot"
**PASS:** the line exists and you have read the number.  The live engine's
CURRENT boot (MTP 0) says:
    interface.py:915 "Setting attention block size to 1600 tokens to ensure
    that attention page size is >= mamba page size."
**NOTE -- a correction to the brief.** The brief says the record has this moving
1600 -> 800 between MTP 2 and MTP 0 "on another build".  On *this* build at
MTP 0 it is **1600**, measured.  And `BRAIN_PREFIX_BLOCK` is documented in the
live tree (brain/src/brain/context/history.py:516) as having been **800 since
2026-09-11**, with bench/73 partD noting "BRAIN_PREFIX_BLOCK 1600" -- so the two
are already not obviously in agreement and I did not resolve which is current.
**DO NOT TOUCH `BRAIN_PREFIX_BLOCK` UNTIL THIS LINE IS READ.** A stale pin puts
the brain's seal inside a block.

### 7. MTP is actually off, in the boot's own output
    grep -nE 'speculative_config|Speculative|num_speculative|draft' "$L.boot" | head
    grep -nE 'cudagraph_capture_sizes' "$L.boot" | head -1
**PASS:** `speculative_config=None` in the EngineCore config line, and
`cudagraph_capture_sizes: [1, 2, 3, 4]`.  **FAIL:** any non-None speculative
config, or capture sizes containing values above 4.

### 8. Startup actually completed
    grep -nE 'Starting vLLM server on|Application startup complete|init engine' "$L.boot"
**PASS:** "Starting vLLM server on http://127.0.0.1:18300" and
"Application startup complete."  (Live, for scale: init engine took 24.69 s, but
total boot was ~8.5 min because of the 95 GiB cold read.)

---

## Capture for brief 196 (gx10-2 carries the second spec)
    C=qwen38-standin-194
    docker inspect $C --format '{{json .Config.Entrypoint}}'
    docker inspect $C --format '{{json .Config.Cmd}}'
    docker inspect $C --format '{{.Path}}{{range .Args}} {{.}}{{end}}' | wc -w   # argv count
    docker inspect $C --format '{{range .Mounts}}{{.Type}} {{.Source}} -> {{.Destination}} rw={{.RW}}{{println}}{{end}}'
    docker inspect $C --format '{{range .Config.Env}}{{println .}}{{end}}' | sed 's/=.*//'   # NAMES ONLY
    docker inspect $C --format 'Memory={{.HostConfig.Memory}} MemorySwap={{.HostConfig.MemorySwap}} ShmSize={{.HostConfig.ShmSize}} NetworkMode={{.HostConfig.NetworkMode}} IpcMode={{.HostConfig.IpcMode}} Restart={{.HostConfig.RestartPolicy.Name}} CapAdd={{json .HostConfig.CapAdd}} SecurityOpt={{json .HostConfig.SecurityOpt}} DeviceRequests={{json .HostConfig.DeviceRequests}}'
    docker inspect $C --format 'Image={{.Image}} ImageName={{.Config.Image}}'
    grep -m1 'gpu_worker.py:9' "$L.boot"      # GMU + the whole memory budget
    grep -m1 'Available KV cache memory' "$L.boot"
    grep -m1 'GPU KV cache size' "$L.boot"
    grep -m1 'attention block size' "$L.boot"
**Expected:** Entrypoint `["/opt/nvidia/nvidia_entrypoint.sh"]`, Cmd 43 tokens,
argv count **44** (1 + 43 -- note this DIFFERS from live's 43, because live
carries 2 entrypoint tokens and this image carries 1), **2 mounts**, **7 env
names**, Memory 103079215104, IpcMode host, NetworkMode host, Restart no.
