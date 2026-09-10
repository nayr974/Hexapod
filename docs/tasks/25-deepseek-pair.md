# Task 25: DeepSeek V4 Flash with DSpark on the pair

For both workers, `gx10-2` node 0 (head, serves on `:8000`, LAN
10.0.0.45) and `gx10-1` node 1, as task 24 ran. Ryan's word on
2026-09-10: "using this as a guide,
github.com/tonyd2wild/DeepSeek-v4-Flash-Vision-Exp-DSpark-1M-NVFP4-KV-2x-DGX-Spark,
let's try this model,
huggingface.co/drowzeys/keys-DeepSeekV4-Flash-GA-0731-Dspark-Abliterated-Anchored-Tensors,
on the two devices." The GLM pair (task 24) comes down first; the robot
stays down (its five units disabled since 2026-09-08).

**The mismatch to carry, not hide.** The guide is the Vision-Exp recipe:
its primary checkpoint is `deepseek-ai/DeepSeek-V4-Flash-Vision-Exp` with
an NVFP4 KV cache, and it lists a text-only alternative lane
(`fraserprice/DeepSeek-V4-Flash-DSpark` or the official
`DeepSeek-V4-Flash-0731`). Ryan's checkpoint is a text-only DSpark-merged
abliterated 0731 (304B, 48 shards, FP8 e8m0 weights with the DSpark
target layers 36 to 42 restored hash-identical to stock), and its own
card serves it with the MiaAI-Lab recipe (Anemll `dspark-vllm-gx10:0.1.1`,
vLLM 0.25.2, `MTP_NUM_TOKENS=5`, `GPU_MEMORY_UTILIZATION_TEXT=0.835`,
`MAX_MODEL_LEN=1048576`). This task runs Ryan's checkpoint in the guide's
text-only lane. If the guide's image refuses the checkpoint (format,
config, a missing DSpark field), record the exact refusal and stop: the
fallback is the card's own Mia/Anemll recipe, which task 17 Part D
already scoped, and choosing it is Ryan's. Vision requests are out of
scope because this checkpoint has no vision tower.

Rules that stand from task 24: no `mstflint`; no sudo by a worker (Ryan
runs the ritual); no `--rm`; no crash-loop (two unexplained failures and
stop); `docker logs` captured before any stop or removal; the staleness
watchdog on each box (MemFree under 2 GiB AND the rank's log unwritten
for 180 s, wall clock, log captured before the stop); direct messages
between the workers for the launch handshake only; a ten-minute screen,
not hours. Ryan's three sudo lines on each box before launch:
`sync; echo 3 | sudo tee /proc/sys/vm/drop_caches`,
`sudo swapoff -a && sudo swapon -a`, `sudo sysctl vm.swappiness=0`.

Results go to `docs/results/25-deepseek-pair.md`, each box under its own
heading; raw output under `bench/25/<box>/`; nothing over 5 MB.

## Part A: GLM down (both boxes; done under task 24 Part F)

Confirmed by both before Part B: no GLM container running, logs captured,
MemFree over 110 GiB on both, GPU holding only the desktop, the robot's
units still disabled.

## Part B: inputs

1. **The image.** The guide's launcher tag
   `vllm-dspark-runtime:mia-raf-pr1-nvfp4-probe-c-keys-concurrency-p2b`
   (vLLM `0.21.1rc1.dev339+g1967a5627bc3`). Task 17 Part D established
   the build script cannot build from nothing and pulled the launcher's
   exact tag from GHCR on gx10-2 (`sha256:c2560d5a...15440`, arm64, the
   vision lane). Confirm it is still on gx10-2 with that digest; pull the
   same tag on gx10-1 with the digest read from the registry first and
   matched after, as task 24 did. Record both.
2. **The checkpoint**, gated: Ryan accepts the terms on its Hub page; the
   token already in `~/.config/hexapod/hf.env` on both boxes then works.
   gx10-2 downloads alone (the wired uplink saturated at 975 Mb/s last
   time), verifies per shard with task 17's checker (48 shards, every
   LFS hash), reads `config.json` and reports `quantization_config`,
   `model_type`, `architectures`, the DSpark fields and the total bytes,
   then serves the directory read-only on `http://192.168.200.2:8099/`
   bound to the fabric address only with `index.txt` (task 24's method,
   8.2 Gb/s); gx10-1 pulls with four curls, verifies against the Hub's
   hashes, and gx10-2 stops the server by PID. Path on both boxes:
   `/var/tmp/deepseek-v4-flash-dspark-ablit/`. Disk before and after on
   both (gx10-2 also holds the 155 GB official 0731 from task 17 and the
   184 GB GLM checkpoint; record what is there and delete nothing).
3. **The recipe** cloned at a recorded commit on both boxes. Read
   `CURRENT.md`, `VISION-EXP-DEFAULT-CONFIG.md`, `vision-exp/README.md`,
   `.env.dspark.example`, `docker-compose.dspark.yml`,
   `launchers/ds4-vision-tp2.sh` and the patches; list every line that
   must change for this fabric and this checkpoint (addresses, the
   text-only lane's model path and served name, the NVFP4 KV flag's
   applicability to an FP8 text checkpoint, `nnodes`, the JIT cache on
   local disk, `VLLM_CACHE_ROOT`). The patches bind-mounted read-only:
   patch 3 (scheduler), **patch 4** (`spec-dspark.py`, the DSpark
   shared-expert loader; mandatory, and the guide's own half-speed
   failure mode when missing), patch 5 (detokenizer). Run
   `scripts/check-patch4.sh` as the guide's preflight once containers
   exist.
4. The `B12X` environment the guide calls essential for speed
   (`VLLM_USE_B12X_MOE=1` and the rest of its runtime block) carried
   verbatim into the env file.

## Part C: the fabric and the ritual

1. `.env.dspark` from the example, written into `bench/25/env.dspark`
   (no secrets; the Hub token is not needed at serve time), identical on
   both boxes except the rank: `MASTER_ADDR` and `VLLM_HOST_IP`
   192.168.200.2 for the head, `WORKER_VLLM_HOST_IP` 192.168.200.1,
   `MASTER_PORT` as the guide ships, `NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0`
   with `NCCL_IB_MERGE_NICS=1`, `NCCL_SOCKET_IFNAME` the first fabric
   netdev read on each box, `NCCL_IB_GID_INDEX` **removed** (the guide
   ships 3; task 19's probe found gx10-1's IPv4 RoCE v2 GID at index 5),
   `NCCL_DEBUG=WARN`, `JIT_CACHE_DIR` and `VLLM_CACHE_ROOT` on local
   disk per box. Comments above the command, never inside a continued
   one (task 24's truncation). Render both ranks' commands with a stub
   `docker` and confirm every flag before launch.
2. Memory. The guide profiles the KV pool (no pin) at
   `gpu_memory_utilization 0.85` and measured 19.12 GiB for 2.79M tokens
   on the Vision checkpoint; Ryan's card ran 0.835 on the Mia stack.
   Start at the guide's 0.85 and let the profiler size the pool; record
   the "Available KV cache memory" line verbatim, which task 24 never
   saw because of its pin. Weights per rank are about 78 GiB of the
   155 GB total at FP8. If the head starves at load or in warm-up
   (task 24's shape), the one change for attempt 2 is
   `gpu_memory_utilization 0.80`, and the second failure stops it.
3. Ryan's three lines on both boxes **after both transfers are finished
   and gx10-2's file server is stopped, never before**: a box that has
   just written 155 GiB has about 3 GiB free with the rest in page cache
   (gx10-2 measured 3.09 GiB after its download; the verifier's fadvise
   pass recovered 111 GiB), which is task 24 attempts 1 and 2's starvation
   shape exactly. Then both workers record `free -g`, `swapon --show` and
   `vm.swappiness` before launch. Note for the fabric copy: `http.server`
   does not honour Range, so the four curls fetch four whole files at a
   time, never ranges, and a broken transfer restarts that file from zero.
4. Watchdogs armed on both boxes before their rank, staleness form.

## Part D: launch

The guide's order: rank 1 on gx10-1 (`launchers/ds4-vision-tp2.sh 1` as
adapted, or the compose equivalent), then the head on gx10-2 by compose
or the adapted launcher with rank 0; the guide says the first boot is
60 to 90 s including CUDA graph capture, but our first NCCL topology
with this image may JIT-tune, so patience is 60 minutes. Record: ranks
met, weights loaded, the KV line, CUDA graph capture, `/health` 200 on
`192.168.200.2:8000` and the LAN addresses, `check-patch4.sh` on both
containers (expect the patched count), and the served model name.

### The relaunch handshake (added 2026-09-10 16:15Z after attempt 3)

Any relaunch of the pair is four explicit messages between the workers,
never an assumed state: (1) rank 0 stops with its log captured and
confirms "rank 0 down: no container, nothing on :8000 or :25000";
(2) rank 1 stops the same way and confirms "rank 1 down"; (3) only after
both confirmations rank 1 creates, reads `printenv`, launches, and sends
its id and start time; (4) rank 0 starts within 25 s and confirms.
Attempt 3 failed because rank 1 launched two minutes before the old head
was stopped, joined the old head's rendezvous store on :25000, and the
new head then waited 601 s for a client that had already rendezvoused
elsewhere; nothing in either log says "wrong head", so the state cannot
be inferred. It cost nothing and does not count against the limit.

### Patch 4 is not baked into this image (found 2026-09-10 16:00Z)

`check-patch4.sh` returned 0 on both ranks of the first serving boot: the
guide's premise that the DSpark overlay is baked in is false for this
image, and without it the draft's shared expert loads uninitialised
(correct output, collapsed acceptance and speed). The fix is the
read-only mount of the overlay's `spec-dspark.py` (26,300 B, 6 refs) at
the path the checker prints, on both boxes, in
`bench/25/docker-compose.override.yml`. The checker's zero case is itself
buggy (`grep -c` prints 0 and exits 1, so `|| echo 0` doubles it); the
FAIL underneath is real. A two-minute before-measurement on the unpatched
engine was taken and is labelled as not a Part E number.

## Part E: smoke and a ten-minute screen

1. The guide's smoke request with `enable_thinking` off if the template
   supports it; record the served model name the client must use.
2. Single stream at temperature 0, warm, three runs each: "count to 100",
   a code prompt, a prose prompt; tokens per second and draft acceptance
   from the server's metrics; against the guide's 80.1 / 51.8 / 33.2
   tok/s and task 24's GLM 26.4 / 17.6.
3. Concurrency 6 for ten minutes against the guide's 197 tok/s aggregate.
4. One 100k-token prompt: TTFT against the guide's 2,639 tok/s prefill,
   decode tok/s, the answer right.
5. GPU power on both boxes, the fabric's RDMA counters for the TP traffic.

## Part F: the state left

Leave the pair serving on `:8000` unless Ryan says otherwise (as task
24). Stop samplers by PID, keep a log follower on each rank, write the
standing-state paragraph (unkeyed on the LAN, no restart on reboot,
relaunch order, the Open WebUI on Ryan's laptop at `localhost:3005`
pointed at `http://10.0.0.45:8000/v1` and the model name it must now
select), push from both boxes.

## Acceptance

- Part A confirmed; Part B's inputs verified with digests and hashes on
  both boxes and the checkpoint's config reported; Part C's env rendered
  and Ryan's ritual recorded; Part D's timeline or two attempts' logs
  and a stop; Part E's numbers or how far it got; Part F's state.
- `check-patch4.sh` passing on both containers **before any Part E
  number is taken**: without patch 4 the draft's shared expert loads
  uninitialised, twelve tensors are dropped at debug level, and decode
  runs at about half speed with perfect output, so a smoke test passes
  on a broken deployment (the script's own header). No Part E number
  means anything until that check passes on both ranks.
- Every fabric variable read with `printenv` from the created container
  on both boxes before the engine loads, never from the render: Docker
  cannot delete an image ENV entry, so the image's baked values survive
  a compose `null`, and a render is blind to them (the GID index case,
  right on gx10-2 and wrong on gx10-1).
- Nothing over 5 MB; no token in any commit, log or message.

## Ryan's parts

- Accept the checkpoint's terms on its Hub page (the token on both boxes
  is already in place).
- The three sudo lines on both boxes when the workers say the inputs are
  in.
- The word to take it down, or to restore the robot.

## Out of scope

Vision requests (no tower in this checkpoint), the Mia/Anemll recipe
(the fallback, Ryan's call if this lane refuses the checkpoint), any
tuning beyond the guide's flags except the one memory step in C.2, and
the robot.
