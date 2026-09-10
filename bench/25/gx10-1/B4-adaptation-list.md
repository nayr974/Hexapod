# Task 25 Part B.3/B.4 — the RANK 1 (gx10-1) adaptation list

Box: **gx10-1 = node 1 = rank 1, worker, `--headless`**. Read-only analysis. No
docker command was run, no engine launched, no checkpoint fetched, nothing in the
recipe clone modified, nothing committed. Written 2026-09-10.

Recipe clone read at `43201d1c2f281d238b8fd65f0f7168118f83169c` (`main`) at
`/home/ryan/Repos/DeepSeek-v4-Flash-Vision-Exp-DSpark-1M-NVFP4-KV-2x-DGX-Spark`.
gx10-2 pinned `d841fdbc519e9543c7697617311d023e06905afa`; the single intervening
commit touches `README.md` only, so every `file:line` below is valid at both
pins **except** citations into `README.md`, which are marked `README.md(43201d1)`.

**This file is deliberately not a second copy of gx10-2's list.**
`bench/25/adaptation-list.md` is the pair's list and is correct as far as it
goes; this one carries the rank-1 view, the things that are different on this
box, and four defects that list does not cover. Where we agree, this file says
so and points, rather than restating.

Inputs reconciled against, all read in full:
`bench/25/adaptation-list.md`, `bench/25/env.dspark`,
`bench/25/docker-compose.override.yml`, `bench/25/rendered-rank0.yaml`,
`bench/25/rendered-rank0-fixed.yaml`, `bench/25/textlane-image-check.txt`,
`bench/25/gx10-1/B4-image-env-findings.md` (**as corrected 2026-09-10 14:29Z**),
`bench/25/gx10-1/B4-image-cache-env.txt`, `bench/25/gx10-1/env.dspark.rank1`,
`bench/25/gx10-1/rendered-rank1.yaml`, `bench/25/gx10-1/C1-rank1-render-check.txt`.

**Ground truth for what the rank-1 container gets from the compose layer is
`bench/25/gx10-1/rendered-rank1.yaml`.** It is cited throughout instead of
re-deriving. Its one limitation, which §2c turns on, is that a
`docker compose config` render shows the **compose** layer only — it cannot show
what the image bakes in.

---

## 1. What the recipe launches, in its own terms

### Two lanes. Ours is the compose lane.

`CURRENT.md:88-94` is explicit that the repo carries two independent, both-supported
recipes, and names ours: "**The text-lane 0731 compose recipe** — `DEFAULT-CONFIG.md`,
`docker-compose.dspark.yml`, `.env.dspark.example` … That is a **second documented
recipe** for the text checkpoint, still supported … **It is not the vision recipe: if
you are serving the vision build, use the launchers above.**"

Ryan's checkpoint is text-only. So:

- **Entrypoint: `docker-compose.dspark.yml` + `.env.dspark`**, launched per box.
- **Authority on flags: `DEFAULT-CONFIG.md`**, not `VISION-EXP-DEFAULT-CONFIG.md`
  (which the brief's Part B.3 file list names — that is the vision lane's long-form
  page, `VISION-EXP-DEFAULT-CONFIG.md:1-13`).
- **`launchers/ds4-vision-tp2.sh` must NOT be run against this checkpoint.**

### Why the vision launcher is out — the four things it does that would break us

Read to explain the exclusion, not to adapt:

| the launcher does | file:line | why it is fatal here |
|---|---|---|
| `--hf-overrides '{"architectures":["DeepseekV4VForConditionalGeneration"]}'` | `launchers/ds4-vision-tp2.sh:109` | Selects a class the image does not ship. `bench/25/textlane-image-check.txt:12-13` read it from the image: `DeepseekV4ForCausalLM: True`, `DeepseekV4VForConditionalGeneration: False`. The alias exists only once `ds4v_registry.py` is mounted. |
| bind-mounts `ds4v_model.py`, `ds4v_vision.py`, `ds4v_mm.py`, `ds4v_registry.py` | `:56`, `:57`, `:58`, `:62` | These exist because the Vision-Exp checkpoint carries 316 extra tensors and a ViT/aligner (`vision-exp/README.md:20-26`). Ours has none. |
| hardcodes `NCCL_IB_HCA=rocep1s0f0`, `NCCL_IB_MERGE_NICS=0`, `NCCL_CROSS_NIC=0` | `:97`, `:99` | Single-HCA, for a documented reason that is **theirs, not ours** — `:9-11`: "plane B (roceP2p1s0f0) is NOT on a common subnet between these two nodes (asusi 169.254.61.52 link-local vs bluey 192.168.193.1)". Both our planes are proper /30s. |
| hardcodes `NCCL_IB_GID_INDEX=3` | `:99` | Retracted by the recipe's own `.env.dspark.example:31-39`, and wrong on this box (§2c R7). |

What the launcher is still *good* for, and what this analysis took from it: it is the
only file in the repo that shows a real two-box fabric adaptation, and
`VISION-EXP-DEFAULT-CONFIG.md:67-68` calls it "the executable source of truth" for the
flag set. Three flags the compose path omits and the launcher gets right are carried
across in §2c.

### How rank is passed, in the lane we are using

Environment, not an argument. `docker-compose.dspark.yml:156-157` declares
`NODE_RANK: "${NODE_RANK}"` and `HEADLESS: "${HEADLESS:-}"`; the serve command consumes
them at `:207` (`--node-rank ${NODE_RANK}`) and `:210` (`${HEADLESS:+--headless}`).
`.env.dspark.example:17-19` states the worker's values: "`NODE_RANK=1`" / "`HEADLESS=1`".

The compose lane's shipped driver, `start-deepseek-v4-flash-dspark.sh`, is **not**
usable here: `:71-76` reaches the worker by **ssh from the head**, and `:40-63` rebuilds
the image unless `SKIP_OVERLAY_CHECK=1` (task 17 Part D established the build cannot run
here). Each box launches its own rank locally instead — which is exactly the manual form
the recipe already documents at `DEFAULT-CONFIG.md:206-207`.

---

## 2. THE ADAPTATION LIST — rank 1

### 2a. Where this box agrees with `bench/25/adaptation-list.md` — no restatement

These are settled by gx10-2's list and gx10-2's `env.dspark`, and gx10-1 concurs on
every one. Listed so the agreement is on the record, not re-argued:

`MASTER_ADDR=192.168.200.2`; `MASTER_PORT=25000`; `VLLM_PORT=8000`;
`VLLM_HOST=0.0.0.0`; `NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0`; `NCCL_IB_MERGE_NICS=1`;
`NCCL_SOCKET_IFNAME=enp1s0f0np0` (single interface, deliberately);
`NCCL_CROSS_NIC=1`; `restart: "no"`; `--max-cudagraph-capture-size 12`;
`NCCL_IB_GID_INDEX` must be genuinely absent; no `--hf-overrides`, no `ds4v_*` mounts;
`LOCAL_MODELS_DIR=/var/tmp` + `DSPARK_MODEL=/models/deepseek-v4-flash-dspark-ablit`;
`HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`; `MAX_MODEL_LEN=1048576`;
`MAX_NUM_SEQS=12`; `GPU_MEMORY_UTILIZATION=0.85` unpinned; `MTP_NUM_TOKENS=5`; the
eighteen-variable B12X block verbatim; `DSPARK_VLLM_IMAGE` = the GHCR tag at
`sha256:c2560d5a…15440`; the ~36-minute first-boot JIT-tuning patience note.

Two small confirmations this box can add to that set, measured here today, read-only:

- **Both fabric planes are up on gx10-1 with the expected addresses.** `ip -br addr`:
  `enp1s0f0np0 UP 192.168.200.1/30`, `enP2p1s0f0np0 UP 192.168.201.1/30`;
  `enp1s0f1np1` and `enP2p1s0f1np1` DOWN. So gx10-2's `ibdev2netdev` mapping
  (`bench/25/adaptation-list.md:44-47`) has the mirror-image counterpart here, and
  `NCCL_SOCKET_IFNAME=enp1s0f0np0` is correct on **both** boxes — which task 24 flagged
  as needing independent verification on this box rather than assumption
  (`docs/results/24-glm-pair-bench.md:656-658`, `:2744`).
- **Nothing is listening on 25000 or 8000 on gx10-1** (`ss -ltn`), and
  `NCCL_IB_GID_INDEX` is **not set in this box's shell** — which matters, because
  compose interpolation would pass it straight through
  (`bench/25/docker-compose.override.yml:16-25`).

### 2b. The rank-1 deltas — every line where gx10-1's copy differs from gx10-2's

`bench/25/env.dspark:8-10` says the file is identical on both boxes except three
values. Confirmed — and R1-R3 are no longer proposals: they are rendered and
verified in `bench/25/gx10-1/rendered-rank1.yaml` (`:42` `NODE_RANK: "1"`, `:24`
`HEADLESS: "1"`, `:70` `VLLM_HOST_IP: 192.168.200.1`) and the serve line at `:8`
ends `--nnodes 2 --node-rank 1 --master-addr 192.168.200.2 --master-port 25000 --headless`.
Two further rows and one caveat follow.

| # | what (file:line) | gx10-2 (rank 0) | **gx10-1 (rank 1)** | why |
|---|---|---|---|---|
| R1 | `bench/25/env.dspark:26` | `NODE_RANK=0` | `NODE_RANK=1` | Reaches `--node-rank` via `docker-compose.dspark.yml:156,207`. |
| R2 | `bench/25/env.dspark:27` | `HEADLESS=` | `HEADLESS=1` | Reaches `--headless` via `docker-compose.dspark.yml:157,210`. `.env.dspark.example:17-19`. |
| R3 | `bench/25/env.dspark:92` | `VLLM_HOST_IP=192.168.200.2` | `VLLM_HOST_IP=192.168.200.1` | `.env.dspark.example:66-67`: "Explicit per-node host IPs prevent distributed vLLM/ZeroMQ from binding the worker to the head node's fabric address." Compose reads only this one (`docker-compose.dspark.yml:95`); it never reads `WORKER_VLLM_HOST_IP`, which is consumed solely by `start-*.sh:32,76`. **On this box the value must be in the env file itself** — there is no head-side ssh to inject it (`bench/25/env.dspark:93` keeps `WORKER_VLLM_HOST_IP=192.168.200.1` for completeness; it is inert here). |
| R4 | `bench/25/env.dspark:17` | `WORKER_HOST=192.168.200.1` | same value, **inert** | Only feeds the ssh path (`start-*.sh:27,71-76`; `stop-*.sh:27`; `logs-*.sh:29`; `status-*.sh:32`). Keep it for symmetry; never run those scripts. |
| R5 | `bench/25/env.dspark:64,71` — `${HOME}` expansion | `/home/ryan/...` on gx10-2 | `/home/ryan/...` on gx10-1, **same filesystem as `/var/tmp`** | Measured here: `df -h /var/tmp /home/ryan` → both `/dev/nvme0n1p2`, **387 G available**. So `JIT_CACHE_DIR=${HOME}/.cache/vllm-dspark` is genuinely node-local NVMe on this box, as §3 requires. Caveat carried from `docs/PORTABILITY.md:55-59`: `${HOME}` is unset under a systemd unit and the launcher then aborts with `HOME: unbound variable` — launch interactively, or set it. |
| R6 | disk headroom for the checkpoint | gx10-2 also holds the 155 GB official 0731 and the 184 GB GLM checkpoint | gx10-1 holds `/var/tmp/glm-5.3-flash-nvfp4` (**185 G**) and `/var/tmp/models/GLM-5.3-Flash-DFlash2` (2.2 G) from task 24 (`docs/results/24-glm-pair-bench.md:2315-2323`) | 387 G free − ~155 G for the DeepSeek checkpoint ≈ 232 G left. Comfortable. **Delete nothing** (brief B.2). Note `LOCAL_MODELS_DIR=/var/tmp` mounts the GLM checkpoints into the container at `/models` too — read-only, harmless, worth knowing when reading `ls /models`. |

**The one asymmetry that is not in the env file, and is the most dangerous thing in
this document:** the IPv4 RoCE v2 GID index is **3 on gx10-2** and **5 on gx10-1**
(`bench/25/adaptation-list.md:74-77`, from task 19's probe via
`docs/results/24-glm-pair-bench.md:160-179`). The image bakes
`NCCL_IB_GID_INDEX=3` (`bench/25/gx10-1/B4-image-cache-env.txt:9`). **3 is gx10-2's
correct index.** So every failure mode in R7 below is one that gx10-2 will not see and
gx10-1 will.

### 2c. Four defects `bench/25/adaptation-list.md` does not cover

These are new. Each is a value that reaches the container **from the image**, silently,
because `docker-compose.dspark.yml` has no `env_file:` and delivers only the keys it
lists — the exact failure the compose file itself documents for one variable at
`docker-compose.dspark.yml:137-142`: "Without this pass-through, `NCCL_IB_MERGE_NICS=1`
in `.env.dspark` reaches the launcher's shell but NEVER the container: compose has no
`env_file`, so it delivers only the names listed here."

I diffed the image's 84 baked `ENV` entries
(`bench/25/gx10-1/B4-image-cache-env.txt:6-89`) against the environment keys compose
actually sets (`bench/25/rendered-rank0-fixed.yaml`, `environment:` block). The
NCCL/network variables that are **inherited unmodified** are:
`MN_IF_NAME`, `OMPI_MCA_btl_tcp_if_include`, `NODE_IP`, `NCCL_IB_ADDR_RANGE`,
`NCCL_IB_ROCE_VERSION_NUM`, `NCCL_IB_ADDR_FAMILY`, `NCCL_P2P_DISABLE`,
`UCX_NET_DEVICES`, plus `HOME`, `OMP_NUM_THREADS`, `TRITON_CACHE_AUTOTUNING`,
`VLLM_NCCL_SO_PATH`, `VLLM_ENFORCE_STRICT_TOOL_CALLING`.

| # | defect | evidence | what to do on gx10-1 |
|---|---|---|---|
| **R7** | **`NCCL_IB_GID_INDEX: null` stops compose from *passing* the variable — but the image *bakes* `NCCL_IB_GID_INDEX=3`, and a compose render cannot see that layer.** A container's environment is the image's `ENV` **merged with** what the caller sets. Compose's `KEY: null` means "do not pass KEY"; it has no *unset* semantics, and the Docker API has no way to delete an image `ENV` entry. `bench/25/gx10-1/C1-rank1-render-check.txt:5-16` marks this PASS on the strength of `docker compose config --format json` returning `NCCL_IB_GID_INDEX -> None (not passed)`, and reads that as "genuinely absent, ... do not set it in the container". **The first half is proven; the second half does not follow.** `docker compose config` reports compose's own view. The image ships `NCCL_IB_GID_INDEX=3` (`bench/25/gx10-1/B4-image-cache-env.txt:9`), and gx10-2's own image write-up says exactly this at `bench/25/gx10-1/B4-image-env-findings.md` §5: "omitting it from our env file inherits `3`, which is gx10-2's index, not ours." The override's `null` **is** that omission. I cannot settle it here — proving it needs a created container, and this task may not run docker. | render at `bench/25/gx10-1/rendered-rank1.yaml:35` (`NCCL_IB_GID_INDEX: null`, the only null-valued key); image at `B4-image-cache-env.txt:9` | **Belt and braces, and it costs nothing:** add an explicit `unset` to the front of the override's command prelude, immediately after the `export LD_LIBRARY_PATH` line (`bench/25/docker-compose.override.yml:54`) and before `SPECULATIVE_CONFIG=`: `unset NCCL_IB_GID_INDEX NCCL_IB_ADDR_RANGE MN_IF_NAME OMPI_MCA_btl_tcp_if_include NODE_IP;`. That runs inside the container, after every merge, so it is correct whichever way Docker behaves, and it removes R7-R9 as a class. **Then verify on the container, not the render:** `docker exec <c> printenv NCCL_IB_GID_INDEX` must exit non-zero (or `docker inspect --format '{{json .Config.Env}}' <c>` on the *created* container), **before** the engine loads. If it still shows `3`: gx10-2, whose IPv4 RoCE v2 GID *is* at index 3, boots fine, and **gx10-1 — index 5 — hangs the TP handshake silently on one HCA.** That asymmetry is the exact shape task 19 and task 24 warned about (`bench/25/adaptation-list.md:74-77`; `docs/results/24-glm-pair-bench.md:160-179`). |
| **R8** | **`NCCL_IB_ADDR_RANGE=192.168.192.0/24` is inherited from the image and contains neither of our fabric addresses.** `bench/25/env.dspark:61` sets `NCCL_IB_ADDR_RANGE=192.168.200.0/22`, but **compose has no pass-through for it** — verified: 0 occurrences of `NCCL_IB_ADDR_RANGE` in `rendered-rank0-fixed.yaml`'s environment block, 1 occurrence in the image env. So the value that reaches the container is the author's `192.168.192.0/24` (`bench/25/gx10-1/B4-image-cache-env.txt:8`), which excludes `192.168.200.1` and `192.168.201.1` entirely. Task 24 needed this variable on this fabric (`docs/results/24-glm-pair-bench.md:181-189`, `:198-212`). | confirmed on the rank-1 render: `grep` for `NCCL_IB_ADDR_RANGE`, `NCCL_IB_ROCE_VERSION_NUM`, `NCCL_IB_ADDR_FAMILY`, `NCCL_P2P_DISABLE`, `MN_IF_NAME`, `OMPI_MCA_btl_tcp_if_include`, `NODE_IP`, `UCX_NET_DEVICES` in `bench/25/gx10-1/rendered-rank1.yaml` returns **nothing** — compose sets none of them, so the image's values stand. (For contrast, `GLOO_SOCKET_IFNAME` and `TP_SOCKET_IFNAME` *are* set, at `rendered-rank1.yaml:23,49` → `enp1s0f0np0`, so those two image values are correctly displaced.) | **Add `NCCL_IB_ADDR_RANGE`, `NCCL_IB_ROCE_VERSION_NUM` and `NCCL_IB_ADDR_FAMILY` to the override's `environment:` block** so they actually reach the container. (The image's `ROCE_VERSION_NUM=2` and `ADDR_FAMILY=AF_INET` at `B4-image-cache-env.txt:24,35` happen to be the values we want, so only `ADDR_RANGE` is actively harmful — but relying on that is exactly the accident this recipe keeps getting bitten by.) Use gx10-2's `/22`: `192.168.200.0/22` spans both /30s, the LAN is `10.0.0.0/24`, no collision. |
| **R9** | **`MN_IF_NAME=enP7s7` and `OMPI_MCA_btl_tcp_if_include=enP7s7` are inherited, and on gx10-1 `enP7s7` is the Reachy head link — measured DOWN.** `ip -br link show enP7s7` here today: `enP7s7 DOWN 30:c5:99:3f:6a:d5 <NO-CARRIER,BROADCAST,MULTICAST,UP>`. Compose overrides `NCCL_SOCKET_IFNAME`, `GLOO_SOCKET_IFNAME` and `TP_SOCKET_IFNAME` (`docker-compose.dspark.yml:136,147,148`) so those three are safe — but `MN_IF_NAME` and `OMPI_MCA_btl_tcp_if_include` are not in that list and survive. **This is a gx10-1-only trap**: gx10-2 has no robot link, so its interface set differs and gx10-2's list does not mention it. `bench/25/gx10-1/B4-image-env-findings.md` §2 identified it from the image; this confirms the interface really exists here and is carrier-down. | `rendered-rank1.yaml` sets `NCCL_SOCKET_IFNAME`/`GLOO_SOCKET_IFNAME`/`TP_SOCKET_IFNAME` (`:41,23,49`) but **not** `MN_IF_NAME` or `OMPI_MCA_btl_tcp_if_include` | Include `MN_IF_NAME` and `OMPI_MCA_btl_tcp_if_include` in the R7 `unset`, or set both to `enp1s0f0np0` in the override's `environment:`. Either is fine; `unset` is simpler and matches "nothing points at the robot link". Also inherited and worth a deliberate decision rather than a shrug: `NCCL_P2P_DISABLE=1` (a no-op with one GPU per node) and `UCX_NET_DEVICES=rocep1s0f0:1,roceP2p1s0f0:1` (already names both NICs, consistent with our `NCCL_IB_HCA`), `NODE_IP=192.168.50.58` (stale, from the author's rig). |
| **R10** | **The image's baked default `Cmd` carries `--override-generation-config '{"temperature":0.6,"top_p":0.95,"top_k":40}'` — a flag the recipe explicitly removed.** `bench/25/gx10-1/B4-image-cache-env.txt:113`. The recipe's position: `.env.dspark.example:93-97` — "The old `--override-generation-config` carried `repetition_penalty=1.05`, which is a documented DSpark spec-decode crash risk (illegal memory access). The launcher keeps `--generation-config vllm` only"; `DEFAULT-CONFIG.md:92-93` — "remove it entirely; `repetition_penalty` on the spec-decode path is a known crash risk." The image's `Cmd` also lacks `--async-scheduling` and `--enable-chunked-prefill`, and serves three model aliases (`deepseek-v4-flash-dspark deepseek-v4-flash-spark deepseek-v4-flash`) at `--port 8888`, `--gpu-memory-utilization 0.78`, `--master-port 29525`. | as cited | **No action needed in the compose lane** — a compose `command:` replaces `Cmd` wholesale, and `bench/25/rendered-rank0-fixed.yaml:7` confirms ours does. Recorded because it means **the image must never be run bare**: `docker run <image>` with no command gets the author's rig's serve line, on the wrong port, at the wrong rank, with a flag the recipe calls a crash risk. `bench/25/gx10-1/B4-image-env-findings.md` §3 tabulates the other differences but does not flag this one. |

### 2d. Rows the compose lane omits that the launcher gets right

Beyond `--max-cudagraph-capture-size` (already fixed in gx10-2's override, item 3):

| # | what | file:line | rank-1 position |
|---|---|---|---|
| R11 | `--max-cudagraph-capture-size` — the repo's guidance is internally inconsistent | `launchers/ds4-vision-tp2.sh:119` (literal `12`); `DEFAULT-CONFIG.md:152` ("MUST equal `--max-num-seqs`"); `DEFAULT-CONFIG.md:81` (now *unset*, "A stale literal silently truncates capture under concurrency"); `README.md(43201d1):1113-1114` ("`max-num-seqs × (k + 1)` = **36**. The shipped `docker-compose.dspark.yml` derives this for you" — **it does not**: zero occurrences of `cudagraph` in that file) | **Concur with gx10-2's `12`** (`bench/25/docker-compose.override.yml:71`, `${MAX_NUM_SEQS:-6}` → 12). It matches `DEFAULT-CONFIG.md:152` and both launchers. Flagged for the record as the first knob to revisit if Part E.3's concurrency-6 screen misbehaves — the "36" reading is `seqs × (k+1)` and is not obviously wrong. |
| R12 | `HF_HOME` and the container's `HOME=/tmp` | `docker-compose.dspark.yml:63` sets `HF_HOME=/cache/huggingface`; image sets `HOME=/tmp`, `WorkingDir=/tmp` (`B4-image-cache-env.txt:59,101,114`) | Anything that ignores the explicit cache variables and falls back to `$HOME/.cache` writes into the container's writable layer and is **lost on `docker rm`**. `bench/25/gx10-1/B4-image-env-findings.md` §1 (its post-boot note) raises it; add it to the post-boot check in §3.6. |
| R13 | `logging: driver: journald` | `docker-compose.dspark.yml:21-24`, rationale at `:9-20` | **Keep.** It is the reason a log survives `docker compose down`. The retrieval command is `journalctl -a CONTAINER_TAG=…` and the compose file warns the `-a` matters: without it, vLLM's carriage returns render as `[108B blob data]` (`docker-compose.dspark.yml:16-18`). Task 24 lost a log to a removed container; this lane does not have that problem, but the follower (`docker logs -f … >> bench/25/gx10-1/rank1-docker.log`) still goes up before the engine, as in task 24 Part B.4 item 9. |
| R14 | image tag | `bench/25/env.dspark:97` = `ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-pr1-nvfp4-probe-c-keys-concurrency-p2b` | Correct — the **GHCR** path, not the launcher's bare local tag `vllm-dspark-runtime:…` (`launchers/ds4-vision-tp2.sh:15`). On this box, confirm the pull landed on the same digest `sha256:c2560d5a7a5f66209689e1de33feef292e1349f6b51e411b6f2bc96414e15440` (`bench/17/partD/image-provenance.txt:21,44-47`) before launching. |

---

## 3. THE JIT CACHE QUESTION

### 3.1 Task 24's evidence, and why it happened

`/var/tmp/glm53-vllm-cache` was bind-mounted rw at `/cache` and stayed **4.0K —
empty** while TileLang recompiled `mhc_pre_big_fuse_with_norm_tilelang` seven times on
2026-09-08 alone (07:35:16, 16:44:26, 16:44:46, 16:45:49, 16:48:22, 17:03:42, 17:09:07Z),
~4-5 s each — `docs/results/24-glm-pair-bench.md:2279-2288`, which concludes: "**the
mount point alone is not enough.** Whatever environment variable actually points
TileLang and Triton at a cache was never set."

That diagnosis is right, and `bench/25/gx10-1/B4-image-env-findings.md` §1 confirms
the mechanism: task 24 ran a **different image** (the GLM one) whose cache variables
were never set. A mount with no variable naming it is a directory, not a cache.

### 3.2 The answer: `JIT_CACHE_DIR` → `/vllm-cache`, a second mount that is not the HF tree

The image bakes all seven cache variables plus `HF_HOME`, all pointed under
`/cache/huggingface` (`bench/25/gx10-1/B4-image-cache-env.txt:92-108`). **In the compose
lane every one of those is overridden.** This is settled and is written up, corrected, at
`bench/25/gx10-1/B4-image-env-findings.md` §1 — cite that, not the earlier draft of it,
which said one mount at `/cache` would carry all seven and that `JIT_CACHE_DIR` was not a
variable this stack reads. Both were true of the *image* read alone and wrong for the
path we are taking.

**Three mounts, not one** (`docker-compose.dspark.yml:46,47,57`), and the rank-1 render
confirms all three land (`bench/25/gx10-1/rendered-rank1.yaml:94-104`):

| host (gx10-1) | container | carries |
|---|---|---|
| `/var/tmp` (`LOCAL_MODELS_DIR`) | `/models` **ro** | the checkpoint |
| `/home/ryan/.cache/huggingface` (`HF_CACHE`) | `/cache/huggingface` | weights/tokenizer scratch; `HF_HOME` stays here |
| `/home/ryan/.cache/vllm-dspark` (`JIT_CACHE_DIR`) | `/vllm-cache` | **all compiled artefacts** |

and the seven variables are re-pointed off the HF tree onto that third mount
(`docker-compose.dspark.yml:70-76` in the clone at `43201d1`; the same block is
`:66-73` at gx10-2's `d841fdb` pin — verified present and identical in value). The
rank-1 render shows them landing: `VLLM_CACHE_ROOT: /vllm-cache` (`rendered-rank1.yaml:56`),
`TILELANG_CACHE_DIR: /vllm-cache/tilelang` (`:44`),
`TRITON_CACHE_DIR: /vllm-cache/triton-cache` (`:51`),
`TORCHINDUCTOR_CACHE_DIR: /vllm-cache/torchinductor-cache` (`:48`),
`DG_JIT_CACHE_DIR: /vllm-cache/deepgemm-cache` (`:16`),
`TORCH_EXTENSIONS_DIR: /vllm-cache/torch_extensions` (`:47`),
`FLASHINFER_WORKSPACE_BASE: /vllm-cache/flashinfer` (`:22`), with
`HF_HOME: /cache/huggingface` (`:25`).

**So `JIT_CACHE_DIR` is the right variable, as the host path of the node-local
compiled-artefact mount.** `bench/25/env.dspark:71` sets it to
`${HOME}/.cache/vllm-dspark` → `/home/ryan/.cache/vllm-dspark` here, which R5 confirms is
local NVMe with 387 G free. **Correct as shipped; nothing to change for rank 1.**

**Why it must be a separate, node-local mount** — the authoritative answer to the race the
planning session asked about, quoting the compose file's own comment
(`docker-compose.dspark.yml:48-56`):

> NODE-LOCAL JIT/compile caches — deliberately a SEPARATE mount from `HF_CACHE`. Seven
> caches are written concurrently by both ranks; if they land on a shared (NFS) HF cache
> the failures are serial and misleading: a torch.compile makedirs race, DeepGEMM
> "runtime != nullptr" from half-written cubins, and — worst — an ABI-mismatched
> FlashInfer `sampling.so` built by one node and silently loaded by the other, silent
> because this stack runs `FLASHINFER_DISABLE_VERSION_CHECK=1`. None of the error
> messages point at the cache. Reported by @antoniohlc (issue #27), who lost a day to it.
> Keep `JIT_CACHE_DIR` on local disk on every node.

Not our exposure — nothing here is NFS and each box has its own tree on its own NVMe —
but it is the sentence that produced the seven variables, and the thing to verify is that
it stays local on **both** boxes.

**Consequences for how we check it.** The post-boot check is against
`/home/ryan/.cache/vllm-dspark/`, **not** `/cache`. Mounting anything at `/cache` in this
lane would only shadow the HF tree. Two image-level facts survive the override and still
matter:

- `TILELANG_CLEANUP_TEMP_FILES=1` is set in the image (`B4-image-cache-env.txt:52`) *and*
  in the recipe (`docker-compose.dspark.yml:128`, `.env.dspark.example:160`), and reaches
  the container (`rendered-rank1.yaml:45`). **Nothing in the recipe explains what it
  deletes.** If it prunes compiled kernels rather than scratch, the cache is defeated
  regardless of paths.
- `TRITON_CACHE_AUTOTUNING=1` (`B4-image-cache-env.txt:71`) is **inherited and absent from
  the render** — the recipe never mentions it. Unknown effect on cache-key stability;
  record it, do not change it.
- `Config.Volumes` is `null` (`B4-image-cache-env.txt:117-118`), so no declared `VOLUME`
  silently shadows `/vllm-cache` or `/cache`.

### 3.3 What the repo itself says about each variable — and where it goes quiet

| variable | what the repo documents | gap |
|---|---|---|
| `VLLM_CACHE_ROOT` | Two concrete consumers in the overlay source: model-inspection cache at `recipe/overlay/vllm/model_executor/models/registry.py:819` (`Path(envs.VLLM_CACHE_ROOT) / "modelinfos"`), FlashInfer autotune cache at `recipe/overlay/vllm/model_executor/warmup/kernel_warmup.py:689-690`. Default `~/.cache/vllm` (`recipe/overlay/vllm/envs.py:35`). | — |
| `DG_JIT_CACHE_DIR` | Failure when shared: `README.md(43201d1):1267` — "DeepGEMM asserts `runtime != nullptr` — stale or half-written cubins read over NFS". | no reuse claim |
| `FLASHINFER_WORKSPACE_BASE` | Failure when shared: `README.md(43201d1):1268-1271` — "an **ABI-mismatched FlashInfer `sampling.so`**, compiled by one node and silently loaded by the other. Silent because this stack runs `FLASHINFER_DISABLE_VERSION_CHECK=1`." | no reuse claim |
| `TORCHINDUCTOR_CACHE_DIR` | Failure when shared: `README.md(43201d1):1266` — "`torch.compile` dies at startup with a `FileExistsError` / `makedirs` race". | no reuse claim |
| **`TILELANG_CACHE_DIR`** | **Named, given a node-local path, listed in one table (`README.md(43201d1):1287`). Nothing else, anywhere in the repo.** | **total** |
| **`TRITON_CACHE_DIR`** | **Named only (`README.md(43201d1):1289`).** | **total** |
| `TORCH_EXTENSIONS_DIR` | Named only. | total |

**Read the stated purpose carefully.** In every case the repo's reason for setting these
is **isolation between the two ranks**, never speed on a warm second boot —
`docker-compose.dspark.yml:48-56` and `README.md(43201d1):1275-1281`: "seven JIT/workspace
caches default to (or historically sat under) the same tree, and then **both ranks JIT
into the same directories concurrently**." The repo never claims a warm boot skips
compilation.

### 3.4 The `FileExistsError` warning, quoted

Two distinct ones. Both are in the clone.

**(a) The shared-cache race**, `README.md(43201d1):1262-1273`, "Sharing the HF cache over
NFS between the nodes — seven JIT caches, three failures":

> **Symptom.** Any of, usually in this order as you fix each one:
> * `torch.compile` dies at startup with a `FileExistsError` / `makedirs` race
> * DeepGEMM asserts `runtime != nullptr` — stale or half-written cubins read over NFS
> * the head's first engine attempt dies every boot on an **ABI-mismatched FlashInfer
>   `sampling.so`**, compiled by one node and silently loaded by the other. …
>
> None of those messages mention the cache. They read like broken kernels or a broken build.

Credit `@antoniohlc`, issue #27 (`README.md(43201d1):1296-1299`); closing line: "The
**model weights** in `HF_CACHE` are fine on NFS; it is only the JIT tree that must be
per-node." Not our exposure — nothing here is NFS and each box has its own tree — but it
is the sentence that produced the seven variables.

**(b) A second, different `FileExistsError` — the torch 2.11 AOTAutogradCache collision**,
`sparkrun/deepseek-v4-flash-vision-exp-dspark-nvfp4-1m-vllm.yaml:261-268`, verbatim:

> `# torch._functorch AOTAutogradCache._get_tmp_dir() returns <inductor-cache>/aotautograd,`
> `# the SAME namespace vLLM's standalone_compile artifact cache writes to. One layer`
> `# writes <key>/ as a DIRECTORY, the other writes <key> as a FILE. When both derive the`
> `# same key for the same graph, os.makedirs(exist_ok=True) hits the file and the worker`
> `# dies with "FileExistsError: .../aotautograd/<key>" (observed on every cold vision boot`
> `# with shared JIT cache dirs). Give the functorch cache its own subdir — load and save`
> `# both go through _get_tmp_dir, so this one-line change keeps BOTH caches working.`

The fix is a start-time source edit (`…vision-exp….yaml:269-284`) rewriting
`os.path.join(cache_dir(), "aotautograd")` → `"aotautograd_functorch"` in
`/opt/env/lib/python3.12/site-packages/torch/_functorch/_aot_autograd/autograd_cache.py`.
**It exists only in the sparkrun recipe — neither the compose file nor the launcher
applies it.** Described as "observed on every cold **vision** boot"; our lane is
text-only, so it may not fire. If a worker dies at startup with
`FileExistsError: .../aotautograd/<key>`, this is the known fix and the check is
`grep -c aotautograd_functorch` on that file (0 = unpatched).

### 3.5 What actually defends this stack against repeated TileLang compiles

Not the cache. Two other things, both in the repo:

1. **A warm-up.** `recipe/overlay/vllm/model_executor/warmup/kernel_warmup.py:701-706`:

   > `# DSv4 mHC TileLang kernels run every decoder layer per token; warm them`
   > `# across token sizes first so the first real request doesn't pay JIT cost.`
   > `# No-op for non-DSv4 models and for the b12x mHC path (gated inside).`

   Same kernel family task 24 watched recompile. Note the gate: **"No-op for non-DSv4
   models"** — which is very likely why task 24's GLM run paid the JIT seven times, and
   is a specific, falsifiable prediction for our DSv4 checkpoint: the warm-up should
   engage at boot and the repeated mid-traffic 4-5 s stalls should not recur.
   **Caveat, and it is a real one:** the same comment says it is also a no-op "for the
   b12x mHC path (gated inside)", and we run `VLLM_USE_B12X_MOE=1`. If that gate fires,
   we get no mHC warm-up on exactly the config we are running. The gate's condition is
   in `vllm.model_executor.warmup.deepseek_v4_mhc_warmup`, imported at
   `kernel_warmup.py:19-20` and **not present in `recipe/overlay/`** — it lives only in
   the image.
2. **Surviving the JIT rather than avoiding it.** `VLLM_EXECUTE_MODEL_TIMEOUT_SECONDS=1800`,
   justified at `docker-compose.dspark.yml:82-88` as covering "a cold CuTeDSL/TileLang
   JIT triggered by an MoE/batch shape the warmup never covered. When that happens
   mid-inference the worker blocks, the deadline declares it dead, and the engine shuts
   down (issue #8)." That sentence concedes mid-inference TileLang JIT happens on this
   stack. It also gives the watchdog a better tell than a timer
   (`docker-compose.dspark.yml:89-90`): "the tell is 96% GPU at ~18W (spin-wait, not
   compute)".

### 3.6 Verdict, and the post-boot check that settles it

**Plainly:** nothing in this repo establishes that TileLang or Triton *read*
`TILELANG_CACHE_DIR` / `TRITON_CACHE_DIR` for reuse across boots. The repo establishes
only that all seven must be **node-local**, and names three crashes that follow from
sharing them. The image *sets* all seven, which task 24's image did not — so we are
strictly better off than task 24 — but "set" is not "honoured".

The image inspection the coordinator already did
(`bench/25/gx10-1/B4-image-env-findings.md`, as corrected) answers *which variables exist*. It does not
answer *whether TileLang honours its one*, and that cannot be answered from
`docker image inspect` — only from the package source inside a container, or from a boot.
Since it will be settled by a boot anyway, **the boot is the cheaper experiment**:

1. **Before boot 1:** `ls -la ~/.cache/vllm-dspark/` (expect absent or empty).
2. **After boot 1 reaches healthy:**
   `du -sh ~/.cache/vllm-dspark ~/.cache/vllm-dspark/{tilelang,triton-cache,deepgemm-cache,torchinductor-cache,flashinfer,torch_extensions}` (note `VLLM_CACHE_ROOT=/vllm-cache` is the mount root itself, so its `modelinfos/` and `flashinfer_autotune_cache/` land directly in `~/.cache/vllm-dspark/`)
   — **`tilelang/` non-empty is the pass condition.** If it is 4.0K, the variable is not
   honoured, and no amount of mounting will help; that is task 24's finding reproduced
   on a second stack and worth its own line in the results.
3. **Grep the boot log** for the mHC warm-up and for repeated
   `mhc_pre_big_fuse_with_norm_tilelang` compiles; count them.
4. **Also check the container layer is not absorbing the cache** (R12):
   `docker exec <c> du -sh /tmp/.cache 2>/dev/null` — anything substantial there is a
   fallback write that dies with the container.
5. **Boot 2 (whenever it happens) must not recompile the same kernel.** That is the
   acceptance test, and it is the only one that distinguishes "cached" from "set".

If someone does want the answer before a boot, the exact reads are:
`grep -rn "TILELANG_CACHE_DIR\|CACHE_DIR" <tilelang pkg>/env.py <tilelang pkg>/cache/`;
`grep -rn "CLEANUP_TEMP_FILES" <tilelang pkg>/`;
`grep -rn "TRITON_CACHE_DIR" /opt/env/lib/python3.12/site-packages/triton/runtime/cache.py`
(confirm the default manager is `FileCacheManager` and `TRITON_ALWAYS_COMPILE` is unset);
`sed -n '1,120p' /opt/env/lib/python3.12/site-packages/vllm/model_executor/warmup/deepseek_v4_mhc_warmup.py`
(the b12x gate). **Not done here** — that needs a container, which this task may not create.

---

## 4. The patches

### 4.1 Brief numbering vs what is on disk — reconciled

| brief calls it | on disk | status |
|---|---|---|
| patch 3 (scheduler) | **No `patches/0003-*` file exists.** Present only as the whole replacement file `recipe/overlay/vllm/v1/core/sched/scheduler.py`, a prose write-up at `docs/PATCHES.md:143-201`, and the checker `scripts/check-patch3.sh`. | Present, **not as a patch file**. Discrepancy reported, not papered over. |
| **patch 4** (`spec-dspark.py`, DSpark shared-expert loader) | `patches/0004-dspark-shared-expert-gate-up-proj.patch` (26 lines, targets `vllm/v1/spec_decode/dspark.py`) **and** the whole file `recipe/overlay/vllm/v1/spec_decode/dspark.py`. | **Present, both forms.** |
| patch 5 (detokenizer) | `patches/0005-suppress-stops-in-reasoning.patch`, 227 lines, targets `vllm/v1/engine/detokenizer.py` (`:69-70`); subject at `:3-4` "detokenizer: don't evaluate client stop strings inside the reasoning segment". | **Present as a patch file only — there is no mountable source.** |

**Four findings, reported as findings:**

1. **Patch 3 is not in `patches/`.** The brief says "the patches bind-mounted read-only:
   patch 3 (scheduler)". There is nothing in `patches/` to mount. The artefact is the
   overlay file; the staging command is
   `cp recipe/overlay/vllm/v1/core/sched/scheduler.py /var/tmp/patch3-scheduler.py`
   (`scripts/check-patch3.sh:83`).
2. **Patch 5 has no ready-to-mount source for our image.** There is no
   `recipe/overlay/vllm/v1/engine/detokenizer.py` — the directory
   `recipe/overlay/vllm/v1/engine/` does not exist — and
   `recipe/Dockerfile.dspark-runtime-overlay` never `COPY`s a detokenizer (its full COPY
   list is `:10-27` and `:53-62`). Mounting Patch 5 would mean extracting
   `detokenizer.py` from the image and applying the patch, the pattern
   `vision-exp/README.md:227-234` uses for the vision files.
3. **`patches/0005-port-vllm-0.25-apply.py` is for a different image and must not be run
   here.** Header `:4-8`: "Port … from vLLM 0.21.1 to this image (0.25.2.dev)"; target
   hardcoded at `:19` to `/usr/local/lib/python3.12/dist-packages/vllm/v1/engine/detokenizer.py`
   — the Debian/Anemll layout (`scripts/check-patch3.sh:21-23`), not our `/opt/env/…`.
   Against our image it is a silent no-op.
4. **Patch 5 is not needed for this task's measurements.** Its entire purpose is client
   `stop` strings firing inside `<think>` (`README.md(43201d1):192-217`). Part E sends no
   stop strings and runs `{"thinking":false}`. **Recommend: do not mount it; record that
   it was not mounted.** The remaining `patches/` entries are not "patches 1-5" and none
   is wanted: `keys-concurrency.patch` is Patches 1/2/2b **already applied to the overlay
   files** (its diff headers target `recipe/overlay/…`, `:1-4`), re-applying would be
   wrong; `official-main-b12x-nvfp4-python.patch` ports `nvfp4_ds_mla`+B12X to *official
   vLLM main* (`:1-12` adds `"nvfp4_ds_mla"` to `CacheDType`), irrelevant to a pre-built
   image; `patches/A-drafter-sizes/` is an opt-in experiment behind
   `VLLM_DSPARK_DRAFT_CAPTURE_SIZES=1` costing ~2.5 GB at profiling
   (`patches/A-drafter-sizes/README.md:8-14`) — out of scope.

### 4.2 Mount or don't mount — the compose lane's own instruction, and why it is scoped

`docker-compose.dspark.yml:58-60`: "DSpark source patches are baked into the image from
`recipe/overlay/` … do not bind-mount a proposer copy here — a copy from one vLLM version
crashes another."

That comment is written for the **stage-c** image (`docker-compose.dspark.yml:3` default
`vllm-dspark-runtime:dspark-nvfp4-stage-c`). Our image is the **probe-c** family, which
`VISION-EXP-DEFAULT-CONFIG.md:25-28` says "predates the baked-in Patch 3/Patch 4 overlay,
so both patches are injected here via bind-mount", and `DEFAULT-CONFIG.md:105-116` says
the same for both patches.

**But `bench/25/adaptation-list.md:130-145` is right that this must be settled by the
checker, not by assumption**, and gx10-2 has already confirmed the three target files
exist inside our image (`bench/25/textlane-image-check.txt:29-34`). The image is
`…probe-c-keys-concurrency-p2b`, i.e. a **Keys concurrency** build layered on probe-c —
whether that layer also carried Patch 4 is exactly what `check-patch4.sh` answers. So:

- **Boot without patch mounts, run `scripts/check-patch4.sh` against the running
  container, and only mount if it FAILs.** That is the guide's own preflight order and
  it avoids the "a copy from one vLLM version crashes another" hazard.
- If it FAILs, the mounts to add are, verbatim from the launcher:
  `-v /var/tmp/patch3-scheduler.py:/opt/env/lib/python3.12/site-packages/vllm/v1/core/sched/scheduler.py:ro`
  (`launchers/ds4-vision-tp2.sh:50`) and
  `-v /var/tmp/spec-dspark.py:/opt/env/lib/python3.12/site-packages/vllm/v1/spec_decode/dspark.py:ro`
  (`:52`) — **to the path the checker prints**, because
  `scripts/check-patch4.sh:84-85` warns: "mount to the path printed above, not to a
  remembered one — a bind mount to the wrong path fails SILENTLY."
- Rank symmetry: `VISION-EXP-DEFAULT-CONFIG.md:32-34` — "`start-*.sh` syncs the
  compose/env files to the worker but **not** bind-mounted patch files, so a file
  missing on the worker runs unpatched and silently gives half-fixed results."
  We launch per box anyway; the point stands as *both boxes must be patched the same*.

### 4.3 What `scripts/check-patch4.sh` actually checks, and the count it expects

A **fail-closed preflight run from the host against a named container**
(`scripts/check-patch4.sh:15-16`): `./scripts/check-patch4.sh <container-name> [more…]`;
exit 0 = present everywhere, 1 = missing somewhere, 2 = no arguments.

1. **Resolve the vLLM package root per container** (`:23-43`). It does not hardcode a
   path: it tries `/opt/env/bin/python`, `/usr/local/bin/python3`, `python3`, `python`
   with `docker exec "$c" "$py" -c 'import os,vllm;print(os.path.dirname(vllm.__file__))'`,
   then probes three known layouts. `VLLM_ROOT` overrides (`:21`). Rationale in the
   sibling script, `scripts/check-patch3.sh:18-25`: hardcoding made it report "No such
   file" — "a FAIL that looks like a missing patch — on a perfectly good deployment".
2. **Check `$root/v1/spec_decode/dspark.py` exists** (`:66-71`).
3. **Count lines matching `shared_experts` in that file** (`:73`):
   `n=$(docker exec "$c" grep -c shared_experts "$DSPARK" …)`.
4. **Pass if `n >= 6`** (`:74`). The comment at `:72`: *"Patched loader has 6 lines
   matching `shared_experts` (2 mapping rows + comment); stock has 0."* The FAIL message
   at `:77` prints "expected 6".

**So "the patched count" is `6`; stock is `0`.** No intermediate value — a binary check
dressed as a count. Confirmed at `VISION-EXP-DEFAULT-CONFIG.md:134-137` and
`DEFAULT-CONFIG.md:115-116`. The two rows being counted are
`patches/0004-dspark-shared-expert-gate-up-proj.patch:22-23`:

```
+    ("shared_experts.gate_up_proj", ".shared_experts.w1", 0),
+    ("shared_experts.gate_up_proj", ".shared_experts.w3", 1),
```

The definitive cross-check when the count passes but you still doubt it
(`VISION-EXP-DEFAULT-CONFIG.md:140-142`): boot with `VLLM_LOGGING_LEVEL=DEBUG`; then
`docker logs <c> 2>&1 | grep "Skipping unknown DSpark weight.*shared_experts"` must be
**empty**.

**Why it is mandatory.** `DSPARK-SHARED-EXPERT-FIX.md:74-80`: twelve checkpoint tensors
are dropped, leaving `model.layers.{43,44,45}.ffn.shared_experts.gate_up_proj.{weight,weight_scale_inv}`
uninitialised, and `logger.debug` makes the load "report success". Measured on the **0731
text** checkpoint — the closest thing to ours — `README.md(43201d1):295-297`: acceptance
25.7% → 60.2%, mean 32.7 → 55.4 tok/s. And the sentence that makes it a preflight rather
than a benchmark note (`scripts/check-patch4.sh:9`): "The break is silent; a warm smoke
test passes on a broken deployment."

`scripts/check-patch3.sh` is the same shape: greps `$root/v1/core/sched/scheduler.py` for
`is_prefill_chunk`, passes at `n >= 1` (`:77-79`). One extra line; run both.

---

## 5. Open questions and risks

### 5.1 Verdict: `--kv-cache-dtype` on an FP8 e8m0 checkpoint

**Settled, and it was never a real mismatch. Keep `nvfp4_ds_mla`.**

Three independent legs:

1. **The image's own config reader accepts the checkpoint.** gx10-2 read it directly
   (`bench/25/textlane-image-check.txt:11-27`): `DeepseekV4ForCausalLM: True`;
   `quant_method "fp8": PRESENT`; and `vllm/config/cache.py:26-27` carries **both**
   `"fp8_ds_mla"` and `"nvfp4_ds_mla"` as valid `--kv-cache-dtype` values. So no
   `--hf-overrides` is needed and the dtype is not rejected on its face.
2. **The flag governs the KV cache, not the weights.** The constraint the recipe's own
   port lifts is an attention-side one:
   `patches/official-main-b12x-nvfp4-python.patch:17-25` removes "nvfp4 KV cache is not
   supported with MLA (Multi-head Latent Attention) backends". Meanwhile the weight path
   reads UE8M0 natively throughout the overlay:
   `recipe/overlay/vllm/models/deepseek_v4/nvidia/model.py:1991-1997` handles
   `loaded_weight.dtype == torch.float8_e8m0fnu`; `:1006-1007` preserves "checkpoint UE8M0
   scales for the fused b12x WO kernel"; the DSpark loader does the same at
   `recipe/overlay/vllm/models/deepseek_v4/nvidia/dspark.py:1158`; the B12X MoE backend
   reports its format as `fp4_e8m0_k32`
   (`recipe/overlay/vllm/model_executor/layers/fused_moe/b12x_moe.py:447`). An FP8/UE8M0
   DeepSeek-V4-Flash checkpoint is the **normal input** to this stack.
3. **The recipe has run exactly this combination on a text checkpoint.**
   `README.md(43201d1):253-254`, for the official 0731 text release: "same `k=5`, same
   `nvfp4_ds_mla` KV, same 1M context, same Patch 3. Point `--model` at the 0731 directory
   and go." `README.md(43201d1):274` heads a measured table "Measured on 0731 (2× DGX
   Spark, TP=2, k=5, nvfp4 KV, 1M context)".

**Which dtype should we actually pick, and why `fp8_ds_mla` is not the safety net it
looks like.** The dtype is a context lever, not a speed or quality lever —
`DEFAULT-CONFIG.md:94-95`: "NVFP4 vs FP8 KV is a context lever, not a speed lever. On a
sibling deployment the two measured identically for throughput (41.4 vs 41.5 peak)";
`DSPARK-SHARED-EXPERT-FIX.md:240`: "no change (26% both)". And on **this tree** the
alternative may be a label with no effect:
`benchmarks/campaign-2026-08-20/RESULTS-BLUEY-2026-08-20.md:29` — "✗ KV `fp8_ds_mla` —
**label-only on this tree for deepseek_v4** (same 584 B/token, same kernels)", which is
consistent with `README.md(43201d1):1418-1427`: this is the "Stage C **padded** NVFP4"
path, which "keeps DeepSeek V4's known-good 584-byte sparse-MLA cache envelope". So
switching to `fp8_ds_mla` is likely to change nothing but the log line. **Do not plan it
as a mitigation.** The genuine fallback for 4-bit-KV salad under long agentic context is
a different image entirely (`README.md(43201d1):1406-1415`), which is out of scope.

Recommendation: `KV_CACHE_DTYPE=nvfp4_ds_mla` as `bench/25/env.dspark:165` has it, and if
long-context output degrades, record it as a **finding about padded NVFP4**, not as a
knob to flip.

`bench/25/env.dspark:160-165` calls it "UNVERIFIED against these weights until a boot" —
that caution is right about the *load*, but the *dtype-vs-weights* question is now closed.

### 5.2 Will the text lane accept this checkpoint?

Architecture and quant method: **yes, settled** (`bench/25/textlane-image-check.txt`).
Three ways it could still refuse at load, in order of probability, none yet checked:

1. **`--tokenizer-mode deepseek_v4` and a missing `encoding/` directory.**
   `docs/PORTABILITY.md:82-84`: "the checkpoint has no Jinja chat template (it ships
   `encoding/` scripts)". The custom tokenizer mode reads those. An abliterated re-merge
   that shipped only safetensors + `config.json` + `tokenizer.json` breaks this flag.
   **Cheapest possible check, and the highest-value one:** Part B.2 should report the
   checkpoint's top-level file list, not only `config.json` fields.
2. **`dspark_block_size` / `num_nextn_predict_layers`.**
   `DSPARK-SHARED-EXPERT-FIX.md:264-275`: on this image the rule is "`k ≤ 5`, or a
   multiple of 5", and k=7 "crashes on the first generation" with
   `RuntimeError: The size of tensor a (7) must match the size of tensor b (5)`.
   k=5 is inside the safe band — but if this checkpoint's `config.json` carries a
   different `dspark_block_size`, k=5 could become the failing value. **Report both
   fields in Part B.2.**
3. **The DSpark draft layers.** `DSPARK-SHARED-EXPERT-FIX.md:79-80` names them
   `model.layers.{43,44,45}`. Ryan's merge restored layers 36-42 hash-identical to stock,
   which is a different range — the loader matches by **name**, not index, so this should
   be fine, but `check-patch4.sh` passing is **not** evidence the draft loaded. Only the
   DEBUG grep (§4.3) is.

If it refuses, the refusal will be loud and early — arg parse, weight load, or first
generation — all before the ten-minute screen. Record the exact refusal and stop.

### 5.3 Everything else, brief and concrete

| # | risk / question | evidence | handling |
|---|---|---|---|
| A | **R7 is the top risk on this box.** If `NCCL_IB_GID_INDEX: null` leaves the image's `3` in place, gx10-2 (whose index *is* 3) boots fine and **gx10-1 hangs the TP handshake silently on one HCA.** An asymmetric failure is the hardest kind to read. | §2c R7 | Add the `unset` to the override command; verify with `docker exec … printenv` **before** the engine loads. Also `printenv NCCL_IB_GID_INDEX` in the launching shell (confirmed unset here today). |
| B | **Three NCCL vars in `env.dspark` never reach the container** (`NCCL_IB_ADDR_RANGE`, `NCCL_IB_ROCE_VERSION_NUM`, `NCCL_IB_ADDR_FAMILY`), and the inherited `NCCL_IB_ADDR_RANGE=192.168.192.0/24` excludes our fabric. | §2c R8 | Add all three to the override's `environment:`. |
| C | **`MN_IF_NAME` / `OMPI_MCA_btl_tcp_if_include` = `enP7s7` = this box's carrier-down Reachy link.** gx10-1 only. | §2c R9 | Unset or repoint in the override. |
| D | **Both ranks are now rendered, and rank 1 is clean at the compose layer.** `bench/25/gx10-1/rendered-rank1.yaml` + `C1-rank1-render-check.txt`; it differs from `rendered-rank0-fixed.yaml` in exactly the expected three places (`--node-rank 1`, trailing `--headless`, `VLLM_HOST_IP: 192.168.200.1`). | brief C.1 | **The render is not the whole check.** It shows the compose layer only. The image-inherited layer (R7-R9) must be read off the **created container** — `docker inspect --format '{{json .Config.Env}}'`, or `docker exec … printenv` — before the engine is allowed to load. That is one command and it closes the only open risk on this box. |
| E | **`check-patch4.sh` cannot run until a container exists.** It is `docker exec`-based (`scripts/check-patch4.sh:30,67,73`). | — | Part D, after both containers are up, both boxes, expecting `6`. |
| F | **KV pool size is not reproducible boot to boot.** `RUNTIME-BAKEOFF-2026-07-29.md:124-140`: "Our own runtime swung **16%** between two boots of a byte-identical configuration"; `vision-exp/README.md:154-156` records 11%. | — | Record "Available KV cache memory" and "GPU KV cache size" verbatim for **every** boot. The runtime does emit both (`benchmarks/20260629-dspark-nvfp4-1m-context-checkpoint.md:26-27`: "Available KV cache memory: `14.48 GiB`" / "GPU KV cache size: `2,044,166 tokens`"). Task 24 never saw the first line because pinning `--kv-cache-memory` **skips the profiling pass that computes it** (`docs/results/24-glm-pair-bench.md:3229-3241`); we are not pinning, so it should appear. **Read it on this rank too**, not only rank 0 — the pool is built from the minimum across ranks (`docs/results/24-glm-pair-bench.md:754-760`, `:1477-1484`). |
| G | **First boot after any NCCL topology change re-runs JIT tuning, ~36 min.** `DEFAULT-CONFIG.md:184-186`: "a watchdog that gives up at 20 min will 'confirm' a hang that isn't one." | — | The brief's 60-minute patience is right; the staleness watchdog (MemFree < 2 GiB **AND** log unwritten 180 s) is the correct shape — a pure wall-clock timer would fire falsely. The better hang tell is `docker-compose.dspark.yml:89-90`: "96% GPU at ~18W (spin-wait, not compute)". |
| H | **Clock asymmetry masquerades as a bad config.** `docs/PORTABILITY.md:61-78`: a rebooted node sat at ~22 W / 2086 MHz vs ~42 W / 2502 MHz; "Because TP=2 is lockstep, the pair ran at the slow node's pace" — 42 vs 83 tok/s, acceptance unchanged. | — | Part E.5 records GPU power on both boxes; compare `clocks.sm` across the pair **before** blaming the config. Relevant here: this box has had a hard power loss (`docs/results/24-glm-pair-bench.md:2254-2264`). |
| I | **Benchmark with `stream: false`.** `README.md(43201d1):328-331`: under spec decoding vLLM emits at most one SSE chunk per decode *step*, so counting streamed deltas measures steps/s — "14.7 vs 60.1 tok/s on the identical request". | — | Part E must read `usage.completion_tokens` or `vllm:generation_tokens_total`, never streamed deltas. |
| J | **Cold-start penalty ~30%.** `VISION-EXP-DEFAULT-CONFIG.md:163-165`; `README.md(43201d1):303` gives 56.8 cold vs 78.4 warm on the same prompt. | — | Make the warm-up explicit in Part E.2 and record it. |
| K | **"Count to 100" is not a throughput number.** `CURRENT.md:63-68`: "**The counting prompt is a labeled draft-acceptance ceiling only.** … Never quote a counting number as throughput." | — | Label it as the acceptance ceiling; compare code/prose against the guide's 51.8 / 33.2. |
| L | **`TILELANG_CLEANUP_TEMP_FILES=1` is set everywhere and explained nowhere.** | §3.2 | If boot 2 recompiles despite a populated cache, this is the first variable to test at `0` — a deviation from the guide's flags, so Ryan's word first. |
| M | **`start-*.sh`, `stop-*.sh`, `logs-*.sh`, `status-*.sh`, `build-*.sh` all ssh to the peer** and `start-*.sh:40-63` rebuilds the image. | `start-*.sh:27,40-63,71-76`; `stop-*.sh:27`; `logs-*.sh:29`; `status-*.sh:32`; `build-*.sh:57-58` | **None of them may be run from this box.** Use `docker compose … up -d` locally, as `DEFAULT-CONFIG.md:206-207` documents. |
| N | **Nothing in the recipe assumes a vision tower once the launcher is excluded.** `README.md(43201d1):51-52`: "Text-only `0731` is unchanged and still fully supported — every patch is guarded on `vision_n_layers`, so the same files serve both checkpoints"; echoed `vision-exp/README.md:90-91`, `:222`. | — | The Patch-3/Patch-4 overlay files are safe on a text checkpoint. One residual: `$VLLM_CACHE_ROOT/modelinfos` caches model inspection keyed by module+class (`vision-exp/README.md:116-119`) — irrelevant to a pure text boot, but if this box ever boots the multimodal alias first, clear `~/.cache/vllm-dspark/modelinfos` before the text boot. |
