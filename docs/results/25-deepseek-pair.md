# Task 25 results: DeepSeek V4 Flash with DSpark on the pair

Box: **gx10-2**, node 0, the head. Started 2026-09-10.
Brief: `docs/tasks/25-deepseek-pair.md` (08e3f7e).

---

## gx10-2 (node 0)

### This box's power history — read before trusting any long run

Task 24's teardown (results 24, Part F) found the GLM head already dead and
traced it to a power event. Auditing every boot on this box since 2026-09-07
turns up **four abrupt stops and one clean shutdown**. The classification is
mechanical: an abrupt stop leaves a journal that ends mid-line with no
`systemd-shutdown`, no `Reached target poweroff`, and no SIGTERM sweep.

| boot | ran | ended (local) | ended (UTC) | shutdown markers | attributed |
|---|---|---|---|---|---|
| −5 | 09-07 19:43:56 → | 09-07 22:40:58 | 2026-09-08 05:40:58Z | **0 — abrupt** | Ryan, results 24 (gx10-1 saw four `mlx5_core Link down` at 05:41:09–51) |
| −4 | 09-07 22:44:57 → | 09-07 23:49:16 | 2026-09-08 06:49:16Z | **0 — abrupt** | Ryan, results 24 ("hard-powered gx10-2 at about 06:49Z") |
| −3 | 09-07 23:50:51 → | 09-07 23:51:59 | 2026-09-08 06:51:59Z | **0 — abrupt** | **unexplained, and not in any results file** |
| −2 | 09-07 23:52:39 → | 09-09 15:30:01 | 2026-09-09 22:30:01Z | **0 — abrupt** | **unexplained** — this is the one that killed the GLM head |
| −1 | 09-09 20:32:22 → | 09-09 20:44:32 | 2026-09-10 03:44:32Z | 5 — clean poweroff | deliberate |
| 0 | 09-09 20:45:51 → | (up) | | | current |

**Two of the four are Ryan's, recorded at the time. Two are not.**

- **Boot −3 lasted 68 seconds.** A complete normal boot — kernel, GNOME, the
  RDP session, 3,406 journal lines — and then it stops. Nothing in it is
  alarming: the only warnings are ordinary desktop noise (`gsd-sharing`
  `StopUnit`, `gsd-media-keys` accelerator grabs). It sits between two stops
  that *are* Ryan's, one minute after the 06:49Z one, so it may well be a
  second press. Nobody wrote it down either way.
- **Boot −2 ran for a day and a half and died idle.** The engine's last log
  line is 21:34:12Z, 56 minutes before the stop, with 0 requests running and
  no error. `MemFree` was 114 GiB when the box came back. Searched and absent
  from that boot: any Xid, any thermal or throttle event, any MCE, any
  `GPU has fallen off the bus`, any OOM (`OOMKilled: false`), any NCCL error.

The two attributed stops both show `systemd-journald: Under memory pressure,
flushing caches` in their final lines, which fits the starvation results 24
describes. **The two unexplained ones show no memory pressure at all** — one
died 68 s into an idle desktop, the other died idle with 114 GiB free. Whatever
they are, they are not the bench running the box out of memory.

Nothing on this box can say more. The SBSA hard watchdog is **permanently
disabled** on this kernel (`watchdog: NMI not fully supported`, `Hard watchdog
permanently disabled`), so an abrupt stop leaves no trace by design. The
planning session is asking Ryan whether the 22:30:01Z event was his hand.

**What it means for task 25.** This task's Part F leaves a pair serving
indefinitely, and the download alone is 155 GiB. If the two unexplained stops
are hardware, a long run on this box will keep ending this way and the evidence
will keep being absent. That is a reason to record the boot generation with
every measurement, not a reason to stop.

### The 39-hour exposure from task 24, restated because it carries forward

Task 24's `:8000` was unauthenticated on the LAN from 07:29:12Z on 2026-09-08
to 22:30:01Z on 2026-09-09 — **39 h 1 min**, not the "hours" that was judged
acceptable when the exception was granted. It was closed by the power event,
not by the teardown. Nothing in the serving log shows a request from anything
but gx10-1 at `10.0.0.5`, which is the whole of the available evidence.

**Task 25 Part F asks for the same thing again**, on the same port, with
`VLLM_HOST=0.0.0.0` inside `--network host`, and this time "unless Ryan says
otherwise" rather than for a bench measured in hours. There is still no key on
the server and no packet filter on this box since 2026-09-07. Recorded here
before the launch rather than after it.

### Part B.1 — the image, confirmed

`ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-pr1-nvfp4-probe-c-keys-concurrency-p2b`
is still on this box at **`sha256:c2560d5a7a5f66209689e1de33feef292e1349f6b51e411b6f2bc96414e15440`**,
36.4 GB, matching task 17 line 816. Read from inside it today:
**vLLM `0.21.1rc1.dev339+g1967a5627bc3`**, exactly the version the brief names.

**The text-lane image was one `docker image prune` from being lost.**
`sha256:d8492e76…f027be` was present but **untagged** (`ghcr.io/bjk110/vllm-spark:<none>`)
— the only dangling image on the box. Task 17 line 817 records it as
`bjk110/vllm-spark`, not `tonyd2wild` as the task 25 hand-off called it; task 17
line 955 explains the relationship (all 23 of bjk110's layers are inside
tonyd2wild's 46 — tonyd2wild built on top of it). Now tagged:

```
hexapod/vllm-spark-textlane:task17-bjk110-d8492e76   -> d8492e7677cf
```

`docker images -f dangling=true` is now empty.

### Part B.2 — the checkpoint

`drowzeys/keys-DeepSeekV4-Flash-GA-0731-Dspark-Abliterated-Anchored-Tensors`,
`gated: auto`, **81 files, 48 safetensors shards, 166,899,479,893 B = 155.4 GiB**
(Hub API, unauthenticated, before Ryan accepted — the metadata is public even
though the files are not).

Disk before, `/`: **347.38 GiB free of 916.3 GiB (61 % used)**.

Downloading **straight to `/var/tmp/deepseek-v4-flash-dspark-ablit/` with
`--local-dir`**, no HF-cache copy. This matters: at 155.4 GiB a cache copy plus
a materialised copy is 310.8 GiB against 347.4 GiB free, on a box that must also
keep the 185 GiB GLM checkpoint and the 156 GiB official 0731 and delete
neither. One copy leaves ~192 GiB; two would have left 36.6 GiB.
Token sourced inside the download script from `~/.config/hexapod/hf.env`, never
echoed and never written into any file under `bench/`.

**`config.json`, read as soon as it landed:**

| field | value |
|---|---|
| `model_type` | `deepseek_v4` |
| `architectures` | `["DeepseekV4ForCausalLM"]` |
| `quantization_config` | `{"activation_scheme":"dynamic","fmt":"e4m3","quant_method":"fp8","scale_fmt":"ue8m0","weight_block_size":[128,128]}` |
| `max_position_embeddings` | `1048576` |
| `rope_scaling` | YaRN, `factor 16`, `original_max_position_embeddings 65536` |
| `num_hidden_layers` | 43 |
| `vocab_size` | 129280 |
| `torch_dtype` | `bfloat16` |

DSpark fields: `dspark_block_size 5`, `dspark_markov_rank 256`,
`dspark_noise_token_id 128799`, `dspark_target_layer_ids [40, 41, 42]`,
`num_nextn_predict_layers 1`, `expert_dtype "fp4"`, `index_topk 512`,
`index_n_heads 64`, `index_head_dim 128`, `n_routed_experts 256`,
`n_shared_experts 1`.

**The `quantization_config` is byte-for-byte identical to the official
`deepseek-ai/DeepSeek-V4-Flash-0731` on disk from task 17**, as are
`model_type`, `architectures`, `num_hidden_layers` and `vocab_size`. The
abliteration did not change the format: `ABLIT_META.json` reports
`method: layer-range-wo_b-projection`, `lambda_attn 3.5`, layers 10–35,
26 tensors edited, all of them `attn.wo_b.weight`, and `edit_mtp: false` — so
the MTP/draft path is untouched, which is the part DSpark speculation depends on.

Note the mixed precision: attention weights are FP8 block-quant
(`weight_block_size [128,128]`, `scale_fmt ue8m0`) while `expert_dtype` is
`fp4`. "155 GiB at FP8" in the brief is the aggregate, not a uniform dtype.

Per-shard verification, the rate, and the fabric transfer to gx10-1 follow when
the download completes.

### Part B.2 (resumed) — the checkpoint is down, verified, and serving

**Download.** Started 2026-09-10T14:17:54Z, ended 14:43:54Z — **26 min 0 s** for
166,899,479,893 B, an average of **102 MiB/s (856 Mb/s)** on the wired uplink,
against task 17's measured 975 Mb/s ceiling.

| | |
|---|---|
| disk free before | **347.38 GiB** |
| disk free after | **191.92 GiB** |
| delta | **155.46 GiB** |

The delta matches the published size to within rounding, which is the check that
`--local-dir` did what it was asked: **no HF-cache copy exists**. Nothing was
deleted. `.cache/huggingface/download/` inside the target holds 368 KiB of
staging metadata and no `.incomplete` files.

**Verification.** `bench/25/verify_checkpoint.py`, carried over from task 24's
(itself from task 17's) with only `REPO` and `LOCAL` changed, keeping both
fixes that file exists for: accept `lfs.sha256` *or* `lfs.oid` and fail loudly
if a shard has neither, and `posix_fadvise(DONTNEED)` after each file.

```
files     : 81
LFS sha256 verified : 50 ok, 0 bad
non-LFS size checked: 31 ok, 0 bad
missing   : 0
bytes     : 166899479893 (155.44 GiB) in 101.3 s = 1.65 GB/s
```

All 48 shards hash-verified against the Hub's published sha256, plus the two
`ablit/*.pt` refusal-direction tensors. `bench/25/index.txt`, 81 rows, written
only because there were no problems — the script refuses to write an index of a
bad tree.

**A memory finding that is a trap for the launch.** `MemFree` immediately after
the download was **3.09 GiB**. The 155 GiB just written was all in page cache.
After the verifier's `fadvise(DONTNEED)` pass it was **114.52 GiB** — so hashing
the tree *recovered* 111 GiB rather than costing any.

That matters more than it looks. **Launching the engine straight after a
download would start it with about 3 GiB free**, which is precisely the
starvation shape that killed task 24's attempts 1 and 2. Ryan's ritual
(`sync; echo 3 | sudo tee /proc/sys/vm/drop_caches`) is what stands between
those two states, and Part C.3 must run *after* this download, not before it.
Recording the two numbers so nobody has to rediscover why the ritual exists.

**Serving to gx10-1.** `bench/25/serve_checkpoint.sh start` — task 24's script
with the directory and PID/log paths changed. A plain `python3 -m http.server`,
read-only by construction, one directory, and **bound to the fabric address
only**:

```
LISTEN 0 5 192.168.200.2:8099 0.0.0.0:*  users:(("python3",pid=440016,fd=3))
http://192.168.200.2:8099/index.txt  -> 200
http://10.0.0.45:8099/index.txt      -> 000   (LAN: correctly unreachable)
```

The script refuses to start without an `index.txt` in the tree, so only a
verified tree can be served. It is stopped by the PID in
`/var/tmp/ds4-serve.pid`, never by pattern.

**One thing gx10-1 needs to know: `python3 -m http.server` does not support
`Range`.** A ranged request returns `200` and the whole file, not `206` — a
1 KiB probe pulled the full 1,059,061,856 B shard. So a broken transfer cannot
resume; it restarts from zero. Task 24's four parallel curls were four whole
files at a time, and that is the shape to repeat.

### Part B.2 (concluded) — gx10-1 has its copy; the server is stopped

gx10-1 (9412170) verified its copy four ways, two of them independent of my
index: its own file list built from the Hub before moving anything (81 rows,
166,899,479,893 B, 0 disagreements with `index.txt`), the fetch against my
index, a re-run of `verify_checkpoint.py` against the **Hub's** hashes rather
than mine, and a row-for-row comparison of the two generated indexes. Its
transfer sampled 738.3 MB/s = **5.91 Gb/s**, against task 24's 8.2 Gb/s on the
same fabric with the same serialising server — unexplained, worth chasing only
if throughput starts to matter.

Server stopped by the PID in `/var/tmp/ds4-serve.pid` (440016), never by
pattern; the pidfile is gone and nothing listens on 8099. Disk unchanged at
191.92 GiB free.

**The memory trap has a second mouth: serving refills the cache too.** After
the verifier's `fadvise` pass `MemFree` was 114.52 GiB. After streaming the
tree to gx10-1 over HTTP it was **0.96 GiB**, with `Cached` at 115.01 GiB — the
whole 155 GiB read straight back into page cache by the act of serving it.

So the trap is not "after a download" but **after any full read of the tree**,
and this box has now hit it twice from two different directions. gx10-1
measured the same thing on its receiving side (5.6 GiB free after the
transfer, 113.7 GiB after its own `fadvise` pass). Ryan's `drop_caches` line
must run **after** the last thing that touches the checkpoint, on both boxes.

### Part B.2 (addendum) — the abliteration's central claim, checked

gx10-1 flagged the brief's "DSpark target layers 36 to 42" against
`config.json`'s `dspark_target_layer_ids: [40, 41, 42]` as a factual difference.
**It is not one.** `DSPARK_ANCHOR_MANIFEST.json` carries both fields, and they
mean different things:

```
restored_target_layers : [36, 37, 38, 39, 40, 41, 42]
dspark_anchor_layers   : [40, 41, 42]
max_ablated_layer      : 35
invariant : restored target shards hash-identical to official stock;
            live source and all MTP/draft tensors unchanged
```

The brief's "36 to 42" is `restored_target_layers` and is quoting the
manifest's own vocabulary; `config.json`'s `dspark_target_layer_ids` is the
narrower `dspark_anchor_layers`. The brief is accurate as written. Recorded
because the two field names are close enough that this will be re-raised.

**And the invariant itself is now verified rather than asserted.** It is the
abliterator's claim about its own output, and everything DSpark speculation
depends on rests on it. Task 17 left the official
`deepseek-ai/DeepSeek-V4-Flash-0731` on this box (revision `7872f01b`), so the
claim is testable here and nowhere else in this project.
`bench/25/verify_anchor_invariant.py` hashes all seven restored shards in both
trees and compares three ways:

| layer | shard | ablit == manifest | stock == manifest | ablit == stock |
|---|---|---|---|---|
| 36 | `model-00038-of-00048.safetensors` | ok | ok | ok |
| 37 | `model-00039-of-00048.safetensors` | ok | ok | ok |
| 38 | `model-00040-of-00048.safetensors` | ok | ok | ok |
| 39 | `model-00041-of-00048.safetensors` | ok | ok | ok |
| 40 | `model-00042-of-00048.safetensors` | ok | ok | ok |
| 41 | `model-00043-of-00048.safetensors` | ok | ok | ok |
| 42 | `model-00044-of-00048.safetensors` | ok | ok | ok |

**All seven are byte-identical across the abliterated tree, the official 0731
on this box, and the manifest's published stock hashes.** Together with
`ABLIT_META.json` — 26 tensors edited, all `attn.wo_b.weight`, layers 10–35
exactly, `edit_mtp: false` — the draft path this task's speed depends on is
demonstrably stock. That is a fact about the weights, not a claim from a card.

### Part B.3 — the mismatch check: does the text lane accept this checkpoint?

Asked before any launch, answered by reading the image rather than booting it
(`docker run --rm` with no GPU, Python only).

| question | answer |
|---|---|
| Is `DeepseekV4ForCausalLM` registered in this image? | **Yes** |
| Is `DeepseekV4VForConditionalGeneration` registered? | **No** — it exists only via the vision launcher's `ds4v_registry.py` mount |
| Is `quant_method: "fp8"` in the image's quantization registry? | **Yes** (`fp8`, and also `fp8_per_block`, `deepseek_v4_fp8`) |
| Is `nvfp4_ds_mla` a valid `--kv-cache-dtype`? | **Yes** (`vllm/config/cache.py:27`) |
| Is `fp8_ds_mla` also valid, as a fallback? | **Yes** (`:26`) |

**As far as this image's config reader is concerned, the text lane accepts an
FP8 DSpark-merged 0731.** The architecture class is native — no `--hf-overrides`
and no `ds4v_*` bind mounts, which is the single biggest difference from the
vision launcher. The KV dtype is independent of the weight dtype, so
`nvfp4_ds_mla` is not excluded on its face by FP8 weights; that it *works* with
these weights is unverified until a boot, and `fp8_ds_mla` is the fallback the
example itself names.

This is a config-reader check, not a load. It does not speak to whether the
weights load, whether the DSpark shared-expert loader is patched in the baked
image (Part D, `check-patch4.sh`), or whether the FP4 experts and the B12X MoE
backend agree.

### Part B.3 — the recipe, and what must change

Cloned at **`d841fdb`** (the task 17 commit), tree clean. `origin/main` is one
commit ahead at `43201d1`, README-only, touching none of the files this task
reads, so the pin stands.

Full line-by-line list: **`bench/25/adaptation-list.md`**. The four that are
not bookkeeping:

1. **`NCCL_IB_GID_INDEX` cannot be fixed by leaving it out of the env file.**
   The compose maps it `"${NCCL_IB_GID_INDEX:-}"`, which is precisely the form
   `.env.dspark.example` warns about — "an EMPTY STRING parses as 0, which
   selects the fe80 link-local GID and is worse than the pin". Measured with a
   throwaway compose service rather than assumed:

   | compose form | var in shell | reaches container |
   |---|---|---|
   | stock | unset | **`NCCL_IB_GID_INDEX=` (empty)** |
   | ours (`null`) | unset | **absent** ✓ |
   | stock | `3` | `3` |
   | ours | `3` | `3` |

   Our pair is the case that makes this fatal rather than untidy: gx10-2's IPv4
   RoCE v2 GID is at index 3 and gx10-1's at index 5, so any single value is
   wrong on one box, and wrong here hangs the TP handshake *silently*.
   `bench/25/docker-compose.override.yml` maps it to `null`. The launching
   shell must also not have it set.

2. **`restart: unless-stopped` → `no`.** The stock compose would bring the pair
   back by itself after a reboot — on a box with four abrupt stops, and after
   results 24 recorded that exact surprise at 05:44Z.

3. **`--max-cudagraph-capture-size` is absent from the compose path** although
   `DEFAULT-CONFIG.md` says it MUST equal `--max-num-seqs`. Both launchers pass
   it; the compose never has. Added as `12`.

4. **The brief's file list points at the vision lane.** `CURRENT.md` says this
   repo carries two recipes and that the text checkpoint's is the compose one —
   `DEFAULT-CONFIG.md`, not `VISION-EXP-DEFAULT-CONFIG.md`. Both were read; the
   text-lane doc is the authority for our flags.

One more worth carrying into Part D: `DEFAULT-CONFIG.md`'s dual-HCA note says
the **first boot after any NCCL topology change re-runs JIT tuning, ~36 min
observed**, and that "a watchdog that gives up at 20 min will 'confirm' a hang
that isn't one". This is our first boot of this image on this topology.

### Part C.1 — `bench/25/env.dspark`, rendered and checked

Written from `.env.dspark.example` with every divergence marked `CHANGED:` and
its reason on the line above — never inside a continued command, which is how
task 24 truncated a launch command. No secret in the file.

Rank 0 rendered with `docker compose config` (a render, not a launch) to
`bench/25/rendered-rank0.yaml`, and with the override to
`bench/25/rendered-rank0-fixed.yaml`. Confirmed in the fixed render:

```
serve /models/deepseek-v4-flash-dspark-ablit  --port 8000  --node-rank 0
--master-addr 192.168.200.2  --master-port 25000  --tensor-parallel-size 2
--kv-cache-dtype nvfp4_ds_mla  --max-model-len 1048576  --max-num-seqs 12
--max-cudagraph-capture-size 12  --gpu-memory-utilization 0.85
--speculative-config {"method":"dspark","num_speculative_tokens":5,
                      "draft_sample_method":"probabilistic"}
```

`NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0`, `NCCL_IB_MERGE_NICS=1`,
`NCCL_SOCKET_IFNAME=GLOO_SOCKET_IFNAME=TP_SOCKET_IFNAME=enp1s0f0np0`,
`NCCL_IB_GID_INDEX` absent, `VLLM_CACHE_ROOT=/vllm-cache` on node-local NVMe,
`restart: no`, no `--hf-overrides`, no `ds4v_*` mounts.

### Part C.1 (cont.) — a fourth defect class: the image's baked environment

gx10-1's Part B (9c9154f) found that the image bakes a full fabric environment
and that **`docker-compose.dspark.yml` has no `env_file`**, so it delivers only
the variable names its `environment:` block lists. A value set in `env.dspark`
whose name is not in that block **never reaches the container**, and the baked
value survives. Confirmed here against this image's own `Config.Env`: 84 baked
variables, 71 passed by compose, 23 falling through — seven of them
fabric-relevant.

**This bit my own rank 0 render.** `NCCL_IB_ADDR_RANGE` is the launch-breaker:
`env.dspark` sets `192.168.200.0/22`, the image bakes `192.168.192.0/24`, the
compose passes neither — so the baked value would have won, and **neither of
our fabric addresses is inside it** (`192.168.200.2/30` plane A,
`192.168.201.2/30` plane B). The env file looked right and the container would
not have been.

**One correction to the hand-off.** It described `enP7s7` as "the dead wired
port on gx10-2". It is not dead here — it is the **LAN**: `10.0.0.45/24`,
MTU 1500, UP, and it is the address Part F points Open WebUI at. `MN_IF_NAME`
and `OMPI_MCA_btl_tcp_if_include` bake to it. A live wrong interface is worse
than a dead one: instead of failing loudly it would quietly carry traffic over
the 1500-MTU LAN rather than the 9000-MTU RoCE fabric. (`NCCL_SOCKET_IFNAME`,
`GLOO_SOCKET_IFNAME` and `TP_SOCKET_IFNAME` bake to `enP7s7` too, but the
compose lists those, so `env.dspark` had already overridden them.)

Also baked and unchosen: `NODE_IP=192.168.50.58` (an address on neither box)
and `NCCL_P2P_DISABLE=1` (in neither the example nor the compose).
`NCCL_IB_ROCE_VERSION_NUM=2` and `NCCL_IB_ADDR_FAMILY=AF_INET` happen to bake to
the values we want — now listed anyway, because a value we depend on should be
chosen rather than inherited by luck.

All seven added to the override; `NCCL_P2P_DISABLE` and `NODE_IP` added to
`env.dspark` so gx10-1 takes them from the same file. Re-rendered and checked
variable by variable: **14 of 14 correct, `NCCL_IB_GID_INDEX` absent.**

Of the remaining 16 fall-throughs — toolchain and conda paths the compose
command re-exports anyway — three are worth knowing:
`UCX_NET_DEVICES=rocep1s0f0:1,roceP2p1s0f0:1` names **both** our HCAs correctly
by luck (the GB10 enumerates the same device names on every box; note the image
bakes both HCAs for UCX but only `rocep1s0f0` for NCCL), plus
`OMP_NUM_THREADS=4` and `VLLM_ENFORCE_STRICT_TOOL_CALLING=0`.

### Part C.1 (cont.) — the GID index, settled from a created container

This took three readings and only the container itself could settle it. The
final answer, read byte-exactly from `hexapod25-vllm-dspark-1`'s `Config.Env`
on this box (94 entries):

```
entries with no "=" at all : ['NCCL_IB_GID_INDEX']
"NCCL_IB_GID_INDEX=3"  present? False    <- the image's baked value is displaced
"NCCL_IB_GID_INDEX="   present? False    <- and it is NOT the empty-string case
```

**Compose's `null` emits a bare NAME with no `=`.** That entry displaces the
image's baked `NCCL_IB_GID_INDEX=3`, and `getenv()` looks for the prefix
`NCCL_IB_GID_INDEX=`, which no longer exists — so it reads as unset and the
baked `3` is unreachable. Found by gx10-1, confirmed independently here.

The three readings, because the wrong turn is the instructive part:

| | claim | verdict |
|---|---|---|
| 1 | `null` alone gives absence | **right in outcome, wrong in evidence** — tested against an `alpine` service, which bakes nothing |
| 2 | `null` alone leaves the baked `3` | **wrong** — that test was a plain `docker run` that never applied compose's null; it showed only that the image has `3` baked |
| 3 | `null` emits a bare name that displaces the baked entry | **correct**, read from the created container |

Reading 2 was the worse of the two errors: it replaced a right answer with a
wrong one while sounding more rigorous, because "measured against the real
image" was true of the image and false of the mechanism. The lesson is narrower
than "test against the real image" — a test has to exercise the *path* under
question, and both of those tests changed the path.

The `unset` in the prelude **stays**. It is no longer load-bearing for the baked
value, but it removes even the malformed bare entry before vLLM is exec'd.

**So acceptance is from inside the container.** A render cannot show a value
that arrives from the image, and `docker inspect` cannot show what the command's
own prelude does to it. Only something running inside sees the final state.

### Part C.1 (cont.) — the acceptance check, PASS

`bench/25/printenv-probe.override.yml` builds a container exactly as rank 0 is
built — same project, env file and override chain, same command prelude — and
replaces only the final `exec` with `printenv`. What it prints is what vLLM
would have seen. Checked by `bench/25/check_printenv.py`:

| variable | value |
|---|---|
| `NCCL_SOCKET_IFNAME` / `GLOO_SOCKET_IFNAME` / `TP_SOCKET_IFNAME` | `enp1s0f0np0` |
| `MN_IF_NAME` / `OMPI_MCA_btl_tcp_if_include` | `enp1s0f0np0` |
| `NCCL_IB_HCA` | `rocep1s0f0,roceP2p1s0f0` |
| `NCCL_IB_MERGE_NICS` | `1` |
| `NCCL_IB_ADDR_RANGE` | `192.168.200.0/22` |
| `NCCL_IB_ROCE_VERSION_NUM` / `NCCL_IB_ADDR_FAMILY` | `2` / `AF_INET` |
| `NCCL_P2P_DISABLE` | `1` |
| `NODE_IP` / `VLLM_HOST_IP` / `MASTER_ADDR` | `192.168.200.2` |
| `NCCL_IB_GID_INDEX` | **absent** |

**PASS — 14 of 14, and nothing anywhere in the environment carries `enP7s7`,
`192.168.192.x` or `192.168.50.x`.** Raw dump:
`bench/25/gx10-2/attempt1/01-printenv-probe.txt`.

### Part C.1 (cont.) — defect 4: the compose command duplicates the entrypoint

gx10-1's rank 1 died in 0.8 s, exit 126, whole log one line:
`/usr/bin/bash: /usr/bin/bash: cannot execute binary file`. Confirmed against
this image here:

```
Entrypoint            : ["bash"]
baked Cmd             : ["-lc", "export PATH=..."]   <- 2 elements, no bash
stock compose command : [bash, -lc, ...]             <- 3 elements, WITH bash
```

Docker execs ENTRYPOINT + CMD, so the stock shape runs `bash bash -lc ...`. The
first `bash` takes the second — `/usr/bin/bash`, an ELF binary — as a **script
file** and refuses it; exit 126 is "found but not executable", exactly that.

**This is a defect in the stock `docker-compose.dspark.yml`, not one our
override introduced** — our command block restated the stock one faithfully,
bug included. It means the compose lane has never been run as shipped against
this image. The launchers are unaffected: they call `docker run` with their own
`-lc` and never touch compose's command list. That is consistent with what the
rest of this task has found — the vision launchers are the path the authors
actually run, and the text-lane compose is the one they documented.

Fix: the command list starts at `- -lc`. Confirmed on the created container —
`Path: bash`, `Args: ["-lc", <script>]`, 2 args.

The failure cost nothing: it exited before loading anything, no weights were
read, page cache was untouched on both boxes, and no GPU process was created.
Not counted against the two-failure limit, and no second ritual.

### Part B.4 — the patches: mount none, check patch 4 after boot

Settled with gx10-1, file claims verified in this clone:

- **Patch 3 has no file to mount.** No `0003-*` in `patches/`; the only
  `patch3-scheduler.py` is under `verified-deployed-2026-07-04/`, which
  `CURRENT.md` lists under "Do not use". The live source is
  `recipe/overlay/vllm/v1/core/sched/scheduler.py` — baked into the image.
- **Patch 5 has no mountable source for our image**: `patches/` holds a port
  script and a diff, not a module.
- **Patch 4 is checked, not mounted.** `scripts/check-patch4.sh` `docker exec`s
  into a named container, so it runs after boot. Mount `spec-dspark.py` only if
  it reports FAIL.

Why it is the one that matters, from `DSPARK-SHARED-EXPERT-FIX.md` and the
script's own header: without patch 4 the DSpark draft's always-on shared expert
loads **uninitialised**, 12 tensors are dropped through a `logger.debug` that is
invisible at INFO, and decode runs at **roughly half speed with perfect output
quality**. "A warm smoke test passes on a broken deployment." Measured cost on
the vision port: count-to-100 50.7 → 80.1 tok/s once restored. Part E's numbers
are meaningless until this check has passed.

### Part B.5 — `fp8_ds_mla` is not a fallback on this tree

`.env.dspark.example` offers it as "the conservative choice", and the image
accepts both names. But `benchmarks/campaign-2026-08-20/RESULTS-BLUEY-2026-08-20.md:29`
records it as **"label-only on this tree for deepseek_v4 (same 584 B/token, same
kernels)"**. So it is not a lever: same bytes per token, same kernels. Staying on
`nvfp4_ds_mla`, and if it misbehaves against these FP8 weights the real levers
are `gpu_memory_utilization` and `max_model_len`. Recorded because the example's
own comment would otherwise send the next person down a dead end.

**Not done, and why.** Rank 1's command is gx10-1's to render on gx10-1 — its
copy differs in `NODE_RANK`, `HEADLESS` and `VLLM_HOST_IP`, and no worker
touches the other's box. Nothing has been launched.

---

### Part D attempt 2 — the pair serves; `/health` 200 at 15:47:38Z

Attempt 1 was gx10-1's rank 1 dying in 0.8 s on the duplicated `bash` (defect 4
above). Attempt 2 is the first real boot.

| | |
|---|---|
| rank 1 (gx10-1) started | 2026-09-10T15:37:55Z |
| rank 0 (gx10-2) started | **2026-09-10T15:39:06.181Z**, container `cd305c5448fb` |
| ranks met | 15:39:29Z, **23 s** after rank 0 start |
| `/health` 200 | **15:47:38Z — 7 min 31 s** after rank 0 start, 9 min 43 s after rank 1 |

Well inside the 60 minutes of patience, and the ~36-minute JIT tune the recipe
warns about did **not** happen — the FlashInfer autotune took 38 s, because
`/vllm-cache` is node-local and warm from nothing else, and the sparse-MLA
autotune only had 6 profiles to run.

#### The phases, from `rank0-docker.log`

| UTC | phase |
|---|---|
| 15:39:06 | container start; `serving with chat-template-kwargs={"thinking":false}` |
| 15:39:11 | `Detected quantization_config.scale_fmt=ue8m0; enabling UE8M0 for DeepGEMM` |
| 15:39:16 | `Resolved architecture: DeepseekV4ForCausalLM` — native, no `--hf-overrides` |
| 15:39:17 | `Using nvfp4_ds_mla data type to store kv cache` |
| 15:39:21 | `Resolved architecture: DeepSeekV4DSparkModel` (the drafter) |
| 15:39:21 | `WARNING Truncating max_cudagraph_capture_size to 8` |
| 15:39:26 | V1 engine init, `quantization=deepseek_v4_fp8` |
| 15:39:29 | `world_size=2 rank=0 ... tcp://192.168.200.2:25000 backend=nccl` |
| 15:42:36 | `Loading weights took 156.11 seconds` (target) |
| 15:43:18 | `Loading weights took 28.36 seconds` (drafter) |
| 15:43:20 | `Model loading took 79.52 GiB memory and 202.793477 seconds` |
| 15:43:23 | torch.compile cache at `/vllm-cache/torch_compile_cache/...` — node-local, as intended |
| 15:43:37 | `Compiling a graph for compile range (1, 8192) takes 13.42 s` |
| 15:43:41 | `torch.compile took 20.66 s in total` |
| 15:45:41 | **`Available KV cache memory: 16.38 GiB`** |
| 15:45:41 | **`GPU KV cache size: 2,481,852 tokens`** |
| 15:46:04 | kernel warmup: sparse MLA, mixed tokens=16, prefill tokens=8192 |
| 15:46:04–15:46:42 | FlashInfer autotune, `sparse_mla_sm120_decode_dsv4`, 6 profiles, 30 configs saved |
| 15:46:55 | `Warming up DeepSeek V4 request preparation kernels` |
| 15:47:34 | `Application startup complete` |
| 15:47:38 | `/health` 200 — first request from `192.168.200.1`, i.e. gx10-1 |

#### The KV line, verbatim — the one task 24 never saw

```
INFO 09-10 15:45:41 [gpu_worker.py:466] Available KV cache memory: 16.38 GiB
INFO 09-10 15:45:41 [kv_cache_utils.py:1733] GPU KV cache size: 2,481,852 tokens
```

Task 24 pinned the KV cache and vLLM therefore skipped profiling, so this line
never printed on that task at any attempt. Letting the profiler size the pool at
`gpu_memory_utilization 0.85` is what makes it appear. Against the guide's
2.79M tokens on the Vision checkpoint at the same utilisation, **2,481,852** is
11 % lower on a different checkpoint — the same order, which is the check that
matters. Logged immediately after, and expected: `CUDA graph memory profiling is
disabled (VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=0)`.

`Model loading took 79.52 GiB` per rank, against the brief's estimate of "about
78 GiB of the 155 GB total at FP8" — the brief was right.

#### Memory through the boot, and why the watchdog's shape mattered again

`MemFree` fell to **0.99 GiB** during warmup and recovered to 4.06 GiB within
seconds, repeatedly. The watchdog never fired, correctly: its trip is
`MemFree < 2 GiB` **and** the rank log stale for 600 s, and the log never went
quiet for more than about 35 s. **A memory-only watchdog would have aborted this
healthy boot at least twice in three minutes.** That is task 24's staleness
ruling paying for itself on a different stack, and it is the second time on this
project that the conjunction is what kept a good boot alive.

The 600 s widening was, in the event, not needed — nothing went quiet for
anywhere near 180 s either. It cost nothing and the reasoning still stands for
the case it was written for.

#### `printenv` acceptance: PASS

Recorded above in Part C.1. 14 of 14 fabric variables correct inside a container
built exactly as rank 0, `NCCL_IB_GID_INDEX` absent, no `enP7s7`,
`192.168.192.x` or `192.168.50.x` anywhere.

#### `--max-cudagraph-capture-size`: the guide's invariant is unsatisfiable here

The engine config line names what the truncation is keyed to:

```
'cudagraph_capture_sizes': [1, 2, 4, 8]
'max_cudagraph_capture_size': 8
```

The capture buckets are **powers of two**. We passed 12, to satisfy
`DEFAULT-CONFIG.md`'s "`--max-cudagraph-capture-size` MUST equal
`--max-num-seqs`", and 12 is not a bucket, so it rounds **down** to 8.

**So that invariant cannot hold on this image at `max_num_seqs=12`.** It can
only hold when `max_num_seqs` is itself a power of two — 8 or 16. Both of the
recipe's launchers pass 12 alongside `--max-num-seqs 12`, so the authors' own
validated runs were almost certainly capturing 8 as well, and the document
states an invariant its own configuration never met. Defect 3's fix still does
the right thing — passing the flag and being clamped is a defined state, absent
is not — but if concurrency numbers matter later, `max_num_seqs` 8 or 16 is the
only way to make capture size and concurrency agree.

#### Three values `.env.dspark.example` ships that do nothing on this image

Worth stating as one pattern rather than three separate notes:

| value | what this image does |
|---|---|
| `VLLM_SKIP_INIT_MEMORY_CHECK=1` | `WARNING [envs.py:2194] Unknown vLLM environment variable detected` |
| `VLLM_TRITON_MLA_SPARSE=1` | same warning |
| `KV_CACHE_DTYPE=fp8_ds_mla` (offered as the conservative choice) | label-only for `deepseek_v4` — same 584 B/token, same kernels |

The example is out of step with the image it ships beside in at least three
places. None is harmful; all three are worth knowing before someone reaches for
one of them as a lever.

### Part D attempt 2 — `check-patch4.sh` FAILS: the image is not patched

**The guide's premise is false for this image.** The compose file says the
DSpark patches "are baked into the image from `recipe/overlay/`", and Part B
settled on "check, do not mount" on that basis. The check, run on the booted
container as the guide requires:

```
docker exec <rank0> grep -c shared_experts \
  /opt/env/lib/python3.12/site-packages/vllm/v1/spec_decode/dspark.py
-> 0                      (expected 6)

_STACKED_PARAM_NAME_MAPPING in the container:
    ("attn.fused_wqa_wkv", ".attn.wq_a", 0),
    ("attn.fused_wqa_wkv", ".attn.wkv", 1),
                          <- 2 rows, not 4
```

**Patch 4 is not in the image.** The brief's ordering — check before any Part E
number — is what caught it.

#### A trap inside the checker, recorded so nobody misreads their own run

`scripts/check-patch4.sh:74` is

```
n=$(docker exec "$c" grep -c shared_experts "$DSPARK" 2>/dev/null || echo 0)
```

On zero matches `grep -c` **prints `0` and exits 1**, so `|| echo 0` fires too
and `n` becomes `"0\n0"`. The script then emits

```
check-patch4.sh: line 74: [: 0
0: integer expression expected
  FAIL ... (0
0 shared_experts references, expected 6).
```

which reads like a broken checker. It *is* broken — but only in its error path,
and only in the zero case, which is exactly the case that matters. The FAIL
underneath is real. The count was confirmed by hand rather than trusted from
either the script or its error message.

#### The fix, verified before staging

`diff recipe/overlay/vllm/v1/spec_decode/dspark.py` against the container's copy
is **18 lines, all additions, nothing else changed**: a comment block plus

```python
("shared_experts.gate_up_proj", ".shared_experts.w1", 0),
("shared_experts.gate_up_proj", ".shared_experts.w3", 1),
```

The overlay's own comment explains why no smoke test can catch this: the draft's
always-on shared expert loads uninitialised, giving **"correct output, unchanged
steps/s, collapsed acceptance"**. Every tok/s and acceptance figure taken on the
current containers would be wrong in a way nothing in the log reveals.

Staged at `/var/tmp/spec-dspark.py` (26,300 B, sha256 `4c11f54f7e74d658…`,
6 references) and the read-only mount added to
`bench/25/docker-compose.override.yml` at the exact path the script printed —
it warns that a mount to a remembered path fails silently. **Not applied**:
applying it means recreating both containers, which is a coordinated relaunch
of a serving pair and the planning session's to sequence.

**No Part E number has been taken, on either box.** This box has sent nothing
to `:8000`; the brief makes gx10-1 the client.

### Part D attempt 3 — patch 4 mounted, and the two ranks talked past each other

Patch 4 went in and was verified four ways. The pair then failed to form,
because gx10-1 and I overlapped: **rank 1 was launched while my previous rank 0
was still holding the rendezvous port.**

#### The patch, verified before it mattered

| check | result |
|---|---|
| host file | `/var/tmp/spec-dspark.py`, 26,300 B, sha256 `4c11f54f…caba3` |
| against the overlay source | byte-identical to `recipe/overlay/vllm/v1/spec_decode/dspark.py` |
| against gx10-1's staged copy | same sha256 |
| mount, from `docker inspect` **before** start | `src=/var/tmp/spec-dspark.py dst=/opt/.../spec_decode/dspark.py type=bind rw=false` |
| destination vs what the checker printed | compared character by character |
| inside the **running** container | 6 `shared_experts` refs, 26,300 B, both rows at lines 33–34 |
| `check-patch4.sh` | **`OK — Patch 4 present (6 shared_experts references)`** |

The mount was checked from `docker inspect`'s `Mounts`, not from the render,
because the script warns that a bind mount to a remembered-but-wrong path fails
**silently** — and on this particular patch a silent failure is indistinguishable
from success until the tok/s come out half.

gx10-1's clone is at `43201d1` and mine at `d841fdb`, and the overlay file's
sha256 is identical on both — the one commit between them is README-only, so
the same bytes were mounted from different clone states. Verified rather than
assumed.

#### The failure

```
torch.distributed.DistStoreError: Timed out after 601 seconds waiting for
clients. 1/2 clients joined.
```

| UTC | event |
|---|---|
| 15:53:44 | last line my **attempt-2** rank 0 ever logged |
| 15:55:05 | gx10-1 starts the **new** rank 1 |
| 15:57:11 | I issue `stop` on attempt-2's rank 0 |
| 15:57:13 | it finishes, exit 0 |
| 15:57:39 | I start the **new** rank 0, opening a fresh store on `:25000` |
| 15:57:52 | rank 0 enters rendezvous on `tcp://192.168.200.2:25000` |
| 16:07:53 | 601 s elapsed, `1/2 clients joined` |
| 16:07:56 | rank 0 exits 1 |

**Rank 1 was launched 2 min 08 s before my old rank 0 stopped.** Through that
window the attempt-2 head was alive and holding `192.168.200.2:25000`, so rank
1's rendezvous would have found a store there — the *old* one. Stopping that
container took the store with it, and the new head then opened a different store
that rank 1 was never going to join.

That is a reconstruction, and it is recorded as one. My side is only weakly
consistent with it: the attempt-2 head logged nothing at all after 15:53:44,
so it never recorded a client joining — but a torch `TCPStore` connection would
not necessarily appear in vLLM's API-server log, so the absence proves little.
**Rank 1's log between 15:55:05 and 15:57:39 is the decisive artifact and it is
on the other box.** Asked for, not assumed.

#### What it cost: nothing

| | |
|---|---|
| weight-load lines | **0** — it never got past rendezvous |
| GPU peak power, whole attempt | **11.47 W** — it never allocated |
| lowest `MemFree` | 106.91 GiB |
| swap / swappiness | 0 used of 16 GiB, swappiness 0, unchanged |

No ritual needed. Ten minutes and no weights read.

#### The watchdog was right for the third time, in a third way

The log was stale for the **entire** 601 s, and the watchdog did not fire —
correctly, because `MemFree` was 114 GiB and the trip needs `MemFree < 2 GiB`
**and** staleness. A staleness-only watchdog would have aborted a container that
was merely waiting.

Across this task the conjunction has now been right three times, in both
directions:

| boot | what a single-signal watchdog would have done |
|---|---|
| attempt 2, healthy | memory-only would have aborted it twice — `MemFree` hit 0.99 GiB during warmup |
| attempt 3, waiting | staleness-only would have aborted it at 600 s of silence |
| attempt 2, healthy | neither fired, and the boot served |

#### The protocol is what failed, not the configuration

The instruction was "both containers stopped with logs captured, gx10-1
re-creates rank 1 with the mount, printenv again, launches; you follow ~25 s
later". Both workers read *"both containers stopped"* as a state that would be
true rather than an event either had to confirm, and neither was asked to
signal it. I also took 2 min 34 s between stopping and starting — on the memory
re-measure and the mount verification, which I would do again — and that widened
the window.

**The failure mode is invisible in the moment to both sides.** Rank 1 comes up,
finds a store, and looks healthy; the stale head is quietly the thing it found.
Nothing in either log says "you are talking to the wrong head". A state
assumption is not good enough for that, so the proposed replacement is an
explicit handshake:

1. rank 0 stops and **confirms down** — nothing on `:8000`, nothing on `:25000`, container `Exited`
2. rank 1 stops and confirms the same
3. only then rank 1 creates, launches, and reports its id and start time
4. rank 0 starts within ~25 s and confirms

### A correction: the head's GPU idle baseline

Earlier in this task I reported the head's idle as **95 % utilisation at 40.3 W**,
and passed it to gx10-1, which recorded it. **It was wrong.** The 1 Hz sampler
has the whole trace and gx10-1's before-measurement window is plainly in it:

| window | util | power |
|---|---|---|
| 15:49:11–15:51:02 | 0 % | 11.37–11.48 W — **true idle** |
| 15:51:12–15:53:23 | 95 % | 38.96–42.73 W — **gx10-1's three runs** |
| 15:53:34 onward | 0 % | 11.4–13.9 W — idle again |

I took three `nvidia-smi` readings by hand at roughly 15:52–15:53, inside
gx10-1's window. It had not yet told me when it started and I assumed the pair
was quiet because I was not the one sending. The reading was real; the label
"zero requests in flight" was mine and it was false.

**The correction matters more than the error, because the wrong version
destroyed a working diagnostic.** The true figures are:

| state | util | power |
|---|---|---|
| head idle | **0 %** | **~11.4 W** |
| head under load | **95 %** | **~39–43 W** |

So `docker-compose.dspark.yml`'s tell — "the tell is 96% GPU at ~18W
(spin-wait, not compute)" — is **intact and useful on this stack**: high
utilisation at *low* power really would be anomalous, because idle here is 0 %
and working power is about 3.5× idle. Had both boxes recorded "95 % at 40 W is
normal idle", the next person to meet a genuinely wedged rank at 96 % / 18 W
would have shrugged at it. Corrected on both boxes.

The general lesson is the one worth keeping: **an unlabelled measurement is
worse than no measurement.** The number was accurate and the inference from it
was not, and nothing about the reading itself showed which.

### Part D attempt 4 — the pair is up with patch 4, in 4 min 07 s

The handshake worked. Both boxes confirmed down before either came up, and
gx10-1 verified my side independently rather than taking my word for it —
`:25000` refused and `:8000/health` 000 from its box, immediately before it
launched.

| | |
|---|---|
| rank 1 (gx10-1) started | 16:14:41Z |
| rank 0 (gx10-2) started | **16:15:25.906Z**, container `6fae0b52c2e6` |
| ranks met | 16:15:38Z, **12 s** after rank 0 start |
| `Application startup complete` | **16:19:32.965Z — 4 min 07 s** |
| `check-patch4.sh`, rank 0 | **OK — Patch 4 present (6 shared_experts references)** |
| `check-patch4.sh`, rank 1 | **OK — 6** |
| readiness | a real completion at 16:20:12Z returned `READY`, usage 10/3/13 |

| UTC | phase |
|---|---|
| 16:15:38 | `world_size=2 rank=0` — ranks met in 12 s (23 s on attempt 2) |
| 16:18:19 | `Loading weights took 143.69 seconds` (target) |
| 16:18:58 | `Loading weights took 26.85 seconds` (drafter) |
| 16:18:59 | `Model loading took 79.52 GiB memory and 187.543979 seconds` |
| 16:19:13 | `Available KV cache memory: 17.87 GiB` |
| 16:19:13 | `GPU KV cache size: 2,707,893 tokens` |
| 16:19:31 | `Graph capturing finished in 2 secs, took 0.10 GiB` |
| 16:19:32 | `Application startup complete` |

**Readiness was judged by a completion, not by `/health`.** gx10-1 has direct
evidence for why: between ~15:54Z and 15:57:11Z the attempt-2 head returned
`/health` 200 **and** listed the model on `/v1/models` with no worker alive
anywhere, while a real completion returned 000. `/health` on this stack is a
liveness check on the API server process, not a readiness check on the pair.
The brief's "`/health` on `192.168.200.2:8000` is the line" is not sufficient
and should be replaced with a completion.

#### A warm `/vllm-cache` halves the boot — gx10-1's measurement

Same image, same checkpoint, same boxes; the only difference is that attempt 4's
JIT caches were warm from attempt 2.

| phase (rank 1) | attempt 2, cold | attempt 4, warm |
|---|---|---|
| start → fully loaded | 9 min 43 s | **4 min 50 s** |
| model loading | 145.77 s | 138.24 s |
| profiling / warmup | 25.58 s | **6.88 s** |
| graph capture | 3 s | 2 s |

TileLang "begins to compile" lines this boot: **0**. FlashInfer autotune cache
hits: **1**, loaded from `/vllm-cache`. Against task 24, where the cache mount
sat at 4.0K and TileLang recompiled the *same* kernel seven times in one day.

Almost all the saving is in warmup, not weight loading. **This is the number
that justifies the node-local JIT cache the compose file argues for**, and it
retroactively vindicates keeping `JIT_CACHE_DIR` a separate tree from
`HF_CACHE` — issue #27's point, which we had taken on trust until now.

#### The KV pool grew on the warm boot, on both ranks — a hypothesis, not a finding

| rank | attempt 2 (cold) | attempt 4 (warm) | Δ |
|---|---|---|---|
| 0 (gx10-2) | 16.38 GiB → 2,481,852 tok | **17.87 GiB → 2,707,893 tok** | +1.49 GiB, +9.1 % |
| 1 (gx10-1) | 16.81 GiB | **18.17 GiB** | +1.36 GiB |

Two independent profilers on two boxes, same direction, near-identical
magnitude. Not noise. `Model loading took 79.52 GiB` on both boots, so it is
not the weights.

**Candidate mechanism**, supported by gx10-1's warmup timings: on the cold boot
the FlashInfer sparse-MLA autotune *ran* during startup — 6 profiles, 38 s on
rank 0 — and warmup took 25.58 s cold against 6.88 s warm. An autotune
allocates GPU memory transiently while it profiles. If that allocation is live
when vLLM measures free memory to size the KV pool, the profiler sees less
available and pins a smaller pool **for the life of the process**. Warm, the
autotune loads 30 cached configs and never allocates.

If that is right, the consequence outweighs the curiosity: **a cold-boot KV
pool understates the steady-state pool by 8–9 % on this stack, permanently for
that run.** It also means the guide's 2.79M-token figure is only comparable to
a warm boot, and any future pool number must say whether `/vllm-cache` was warm.

Recorded as a hypothesis. The test that would settle it — a deliberately cold
boot with the autotune cache removed — is not worth the pair's time today.

#### Two hazards of the compose lane, both found the hard way

1. **Compose reuses an exited container** when the config is unchanged, and
   `docker logs -f` replays from the beginning. gx10-1 caught this before its
   relaunch: its new run's log would have opened with 8,003 lines of the
   orphaned run's retry loop, with nothing in the file to say so. Forced a
   fresh container with `up --no-start --force-recreate` and confirmed
   `docker logs` returned 0 lines first. On this box the failed container had
   been `docker rm`'d before `create`, so there was nothing to reuse — verified
   at 0 lines rather than assumed.
2. **Under `network_mode: host` the fabric address renders as `_gateway`** in
   c10d socket errors: `remote=[_gateway]:25000`, not `192.168.200.2`. Anyone
   grepping these logs for the IP will miss every connection line and conclude
   a rank never connected when it plainly did.

#### The `25 s` gap is the wrong rule

Rank 0 started 44.6 s after rank 1 rather than 25 s, the extra time spent on
gx10-1's stale-log check and re-verifying the patch mount. It cost nothing:
rank 1 sat in rendezvous for 34 s and the rendezvous timeout is **601 s**, so
the real constraint is two orders of magnitude looser than the rule. The 25 s
figure was inherited from task 24's launcher and this stack never required it.
Replace it with an observable condition — **start the head when the worker
confirms it is in rendezvous** — rather than a duration.

#### A note on tooling, not the box

The harness killed this session's background watcher process **twice** during
weight load, for low memory. The 1 Hz sampler, the watchdog and the log
follower all survived — they are `nohup`ed and tiny — and `journalctl -k` shows
**no kernel OOM kills at all**. Nothing on the box was harmed and no
measurement was lost.

It is worth one line because it is the third instance of the same trap on this
task: `MemFree` reads as alarming while `MemAvailable` is fine, and something
reacts to the wrong number. The ritual that did not take, the serve that
refilled the cache, and now this.

---

## Part E — patch 4 is worth 23–76 % of throughput, and a watchdog cost us the screen

Part E ran from gx10-1 as the client; this box was the head and sent nothing to
`:8000`. All head-side power and memory below is from this box's 1 Hz sampler,
with the window boundaries **reported by gx10-1** rather than inferred from the
shape of the trace — inferring boundaries from shape is what produced the wrong
GPU idle baseline earlier today.

### E.2 — single stream, temperature 0, warm, three runs each

Same script as the morning's unpatched baseline, so this is like-for-like.

| prompt | unpatched | patched | Δ tok/s | acceptance |
|---|---|---|---|---|
| count-to-100 | 65.65 tok/s, 74.8 % | **80.68 tok/s, 97.6 %** | **+22.9 %** | +22.8 pp |
| code | 38.09 tok/s, 33.9 % | **67.21 tok/s, 76.9 %** | **+76.4 %** | +43.0 pp |
| prose | 20.93 tok/s, 9.2 % | **33.04 tok/s, 26.0 %** | **+57.9 %** | +16.8 pp |

Run-to-run spread was tight: count 79.58–82.05, code 63.87–68.33, prose
32.93–33.06. Head power across the window: 38.71–41.39 W at 94–95 % util, with
0 % / 11.3 W either side — which is how the window was bounded.

**Count-to-100 lands on the recipe's own figure**: they quote 80.1 tok/s for the
patched vision port; we measure 80.68 on the abliterated 0731 text lane.
Neither of us predicted that would transfer across checkpoint and hardware, and
it is a strong independent signal that the stack is now configured the way the
authors ran it.

#### What patch 4 actually does, against what the docs claim

`DSPARK-SHARED-EXPERT-FIX.md` says an unpatched draft gives "correct output,
unchanged steps/s, **collapsed acceptance**". That is wrong as a blanket claim —
count-to-100 sat at 74.8 % unpatched, which is not a collapse.

gx10-1's first replacement ("degrades with how unpredictable the text is") was
also wrong, and it predicted prose would gain most. It did not: **code gained
most**, +76.4 % and +43 pp, against prose's +57.9 % and +16.8 pp.

The honest statement, which is neither the doc's nor the first guess:

> The penalty is real and large everywhere — 23 % to 76 % of throughput — it
> varies **non-monotonically** with prompt type, and it is worst for code. The
> trivially predictable barely needs the shared expert; the hardest case is
> still hard with it; the structured-but-not-trivial middle is where an
> always-on FFN earns its keep.

Prose remains the least-drafted case either way, at 26 % acceptance patched.

### E.3 — concurrency 6: a 4.5-minute partial, zero failures, and no limit found

The ten-minute screen ran clean from 16:22:52Z and was cut at 16:27:18Z when
gx10-1's watchdog stopped rank 1. The valid part is kept and labelled:

| elapsed | aggregate |
|---|---|
| +30 s | 51.2 tok/s |
| +60 s | 76.8 |
| +90 s | 85.3 |
| +120 s | 89.6 |
| +150 s | 90.5 |
| +180 s | 93.9 |
| +210 s | 93.9 |
| +240 s | **94.9** — last clean sample: 89 requests, 22,784 tokens, **0 failures** |

Against the guide's 197 tok/s aggregate. Everything from +270 s is contaminated
and discarded.

**There is no evidence of a concurrency limit and the results must not imply
one.** The curve was still *rising* at the cut, with zero failures in 89
requests. A rising aggregate is the opposite of saturation. This is recorded
explicitly because the contingency in the brief — "if it wedges again at c=6,
the finding is that this checkpoint hangs under concurrency 6" — was within one
step of being triggered on a false premise, and "hangs at c=6" is exactly the
kind of claim nobody re-tests once written.

### The pair did not wedge: a watchdog stopped a healthy worker

| UTC | event |
|---|---|
| 16:23:13 | rank 1's last normal log line (a Triton JIT notice) |
| **16:27:18** | **gx10-1's watchdog fires and runs `docker stop -t 20` on rank 1** |
| 16:27:30 | rank 1 Exited (0) |
| 16:27:43 | the head's throughput hits 0.0 tok/s with 6 requests Running |
| 16:28:27 | first `shm_broadcast` "No available shared memory broadcast block found in 60 seconds", repeating every 60 s |

Rank 1's log has exactly two lines after 16:23:13, both teardown: `Parent
process exited, terminating worker` and a resource-tracker warning. **No NCCL
error, no c10d error, no timeout. It did not fail; it was terminated.** The
head's six stuck requests, the 0.0 tok/s, the heartbeats and the 96 % at 21 W
are all one thing: a head waiting on a peer that no longer exists.

#### Why the watchdog fired — and why ours would have too

gx10-1's trip needed both terms and got both in one tick:

- `MemFree` 2,080,180 kB, **16,972 kB — 16 MB — under the 2 GiB floor**
- its log stale 244 s, over its 180 s threshold, **because a headless worker
  does not log while serving**

The second is the category error. Task 24 calibrated 180 s on **boot**, where a
worker logs continuously through shard load and compile. In serving, **silence
is the healthy state** for a worker: rank 1 was at 95 % GPU doing exactly what
it should and had nothing to say.

**This box's watchdog was no better — it was luckier.** Audited against this
box's own 1 Hz sampler for the same window:

| | this head (rank 0) | gx10-1 (rank 1) |
|---|---|---|
| rows below the 2 GiB floor | **614 of 614 — 100.0 %** | 181 of 265 — 68.3 % |
| MemFree range | max **1.68 GiB** | min 1.20 / **median 1.96** / max 2.28 GiB |
| longest continuous stretch below floor | **1001 s** | — |

The memory term was true for *every second* of the run here, and gx10-1's
**median sat 0.04 GiB under its own threshold**. The only thing preventing this
watchdog from killing the head was staleness never reaching 600 s — and it
never did only because the engine kept chattering, first with throughput lines
and then with the very heartbeats the stall produced.

And an idle vLLM head emits no throughput lines at all; task 24's attempt-3 log
has a **six-hour** silent stretch proving it. So on any idle pair, this
watchdog kills the head at 600 s. gx10-1's killed a busy worker for being
silent; this one would kill an idle head for the same reason.

gx10-1's summary is the one to keep:

> Neither watchdog was ever really a two-term detector. Both were single-term
> detectors on staleness, wearing a memory term as decoration.

**The 2 GiB floor was inherited from GLM in task 24.** This configuration's
normal operating point is 1.2–1.7 GiB free on the head and 1.2–2.3 GiB on the
worker under load. A threshold drawn through the middle of the operating
distribution is not a safety margin; which side of it you are on is decided by
noise.

**And staleness cannot be retuned back in**, because on this stack silence means
opposite things in the two roles: a headless worker is silent *because* it is
working, a head is silent *because* it is not. No single threshold serves both
and no value fixes it.

### The replacement: `bench/25/gx10-2/watchdog2.sh`, two phases, one at a time

| phase | trip | armed |
|---|---|---|
| BOOT | `MemFree < 2 GiB` **and** log stale > 600 s | from launch until readiness |
| SERVING | `Avg generation throughput: 0.0 tokens/s` with `Running > 0`, sustained **120 s** wall clock, regardless of memory or log age | from readiness on |

The switch is `Application startup complete`, and **the boot form disarms at
that moment** — leaving it armed is the idle-head kill above.

The boot form was kept only because it was *measured* safe there, not assumed:
across attempt 4's boot the head's log had a **max gap of 42 s** and a mean of
1.6 s, and the longest below-floor stretch was 151 s. During boot the head
genuinely does talk continuously.

The serving term was validated against the real log rather than reasoned about:

```
Avg generation throughput: 0.0 tokens/s, Running: 0 reqs   x2  <- idle, must NOT trip
Avg generation throughput: 0.0 tokens/s, Running: 6 reqs   x1  <- goes true 16:27:43Z, fires 16:29:43Z
```

It is a statement about **work**, so it is agnostic to which side broke — it
would have caught this event about two minutes in without needing to know
whether the cause was the worker or the stack.

**The watchdog belongs on the head only.** Only the head emits that line, so a
worker cannot self-diagnose. Rank 1 now arms for boot and disarms at readiness,
with no serving watchdog at all. That is a real change to task 24's inherited
design.

### `/health` is struck as a gate

Three independent confirmations today:

1. The orphaned attempt-2 head returned `/health` 200 **and** listed the model
   on `/v1/models` with no worker alive anywhere, while a real completion
   returned 000.
2. During the wedge, `/health` returned **200** with six requests stuck and
   nothing generated for six minutes.
3. Readiness on attempt 4 was established by a real completion, and only that.

`/health` is a liveness check on the API server process. It is not a readiness
check, not a health check, and not a signal about the pair. Replaced everywhere
in this task by a completion returning tokens.

### RDMA: `NCCL_IB_MERGE_NICS=1` is genuinely using both planes

gx10-1's counter diff across the whole Part E window:

| HCA | xmit | rcv |
|---|---|---|
| `rocep1s0f0` | +13,886,019,043 | +13,886,052,882 |
| `roceP2p1s0f0` | +13,060,854,531 | +13,060,883,994 |

~13.9 GB and ~13.1 GB, near-symmetric. First direct proof that the merge is
using both planes on this fabric rather than us inferring it from the config —
a question open since task 24.

### The recipe-doc check, before the relaunch

Asked for: a documented c=6 hang or serialized-prefill note. Result: **nothing
that names a setting**, and two citations that do not belong to this recipe.

- **There is no `OPEN-PROBLEMS` file in this recipe** — not at the root, not
  under `docs/`, nowhere. The `OPEN-PROBLEMS:114-115` cited in task 24 belongs
  to the **GLM** recipe, a different repository. Struck from task 25.
- **No document mentions `shm_broadcast`.**
- There *is* a documented concurrency crash, and it is **not ours**:
  `KAI-DS4-UPDATE-NOTE.md` (2026-07-08) describes `ValueError: DSpark currently
  requires uniform flattened per-request inputs` killing the worker and
  returning HTTP 500 on every subsequent call. We had no ValueError, no 500s
  and no worker crash. That fix is already baked into our image via
  `recipe/overlay/`, and `CURRENT.md` lists the note under "Do not use".
- **"Mia issue #27, serialized long prefill" cannot be resolved here.** This
  recipe's own issue #27 is the JIT-cache one quoted throughout the compose
  comments. MiaAI-Lab is a *different* repository, referenced only in README
  and CREDITS, and its tracker is not in this clone. Two projects each having a
  #27 is the likely source of the confusion.

**One divergence found that is not in the docs**: the guide's own concurrency
validation (`UPSTREAM_V024_STATUS.md`) runs `MAX_NUM_SEQS=6` and validates
"2/4/6 concurrency". We run **12**, from `.env.dspark.example`'s C12 profile.
Testing c=6 at `max_num_seqs` 12 is therefore not the configuration the guide
validated c=6 under. Not changed — 12 is the example's own shipping value and
nothing has gone wrong that would justify changing it mid-investigation — but
**recorded as the first lever to try if a concurrency problem ever does appear.**

---

## Part E complete (attempt 5) — the pair holds, and c=6 is disproven as a limit

Attempt 5 relaunched on the four-step handshake with the two-phase watchdog.
Rank 0 started 16:42:21.333Z, ranks met in 13 s, `Application startup complete`
16:46:48.878Z — **4 min 27 s**. `check-patch4.sh` OK with 6 references on both
ranks. Readiness by a real completion at 16:47:13Z. Watchdog logged
`phase -> SERVING … Boot term DISARMED` at 16:46:48Z.

### E.3 — the full ten minutes, and the shape that was missing

| | |
|---|---|
| requests completed | **236, zero failures** |
| output tokens | 60,416 in 607.5 s |
| **aggregate** | **99.5 tok/s** (guide: 197) |
| latency | median 15.55 s, min 11.46, max 19.78 |
| acceptance | 40,672 / 99,390 = **40.9 %** |

Curve: 68.3, 81.1, 91.0, 89.6, 93.9, 93.9, 95.1, 96.0, 97.7, 97.3, 97.7, 98.1,
98.5, 98.1, 97.8, 98.7, 98.9, 98.6, 98.4, 98.1 — **it ramps for ~4 minutes and
then plateaus flat at ~98.**

That plateau is exactly what the truncated run could not show. The earlier
partial was cut while still climbing, so "still ramping" and "about to stall"
were indistinguishable. **c=6 is now positively disproven as a limit rather
than merely unsupported.**

Head-side, independently, across the same window: `0.0 tok/s with Running > 0`
occurrences **0**; error / traceback / `shm_broadcast` lines **0**; new
watchdog serving-term activations **0** — it never went true. Head power
42.67 → 48.20 W (mean 45.80, max 48.37) at 95 % util, MemFree flat 2.15–2.22 GiB.
gx10-1's rank 1: util mean 94.4 %, power mean 45.85 W, max 47.30 W, 72 °C.
**The two ranks load symmetrically.**

**Power is thermal ramp, not load.** Request rate was constant and power rose
monotonically for ten minutes at constant utilisation. A sustained-power figure
must quote the **~48 W tail**, not the mean.

### E.4 — the 100k prompt, and a power number nothing else reveals

| | |
|---|---|
| prompt | 100,124 tokens |
| TTFT | 57.22 s → **1,750 tok/s prefill** (guide: 2,639) |
| decode | 18.73 tok/s, total 57.54 s |
| answer | **correct** |

gx10-1 buried a checkable constant mid-prompt rather than asking for a summary,
because *a fast wrong answer over 100k of context looks identical to a fast
right one*. It found `48273`.

**The head's power during prefill is the outlier measurement of the whole task:**

| state | util | power |
|---|---|---|
| idle | 0 % | 11.4 W |
| c=6 screen, sustained | 95 % | 45.8–48.4 W |
| **100k prefill** | **96 %** | **70.1 → 77.9 W** |

**77.88 W peak** — 1.6× the concurrency screen's sustained draw and **6.8×
idle**. Ten minutes of six-way concurrency never approached it. If Part F or
any power budget cares about the ceiling, it is set by **long-prompt prefill**,
not by concurrency, and neither the idle nor the steady-state figure predicts it.

**Two prefill numbers that are both right and must not be compared.** The head's
own log reports `Avg prompt throughput: 10011.4 tokens/s` during active prefill;
gx10-1's 1,750 tok/s is TTFT-derived (100,124 ÷ 57.22 s) and includes queueing,
tokenisation, transfer and TP coordination. The first is an instantaneous engine
rate, the second is end-to-end client latency. Quoting either as "prefill
throughput" without saying which produces a 5.7× discrepancy.

**A cosmetic defect for Part F:** the answer content began
`48273.</think>The calibration constant for joint seven is 48273.` — a closing
`</think>` tag leaked into content despite the compose's `thinking:false`. Any
client parsing content sees stray markup. The Open WebUI note must mention it.

### E.5 — RDMA: both fabric planes, confirmed twice at two scales

| HCA | xmit | rcv |
|---|---|---|
| `rocep1s0f0` | 36.34 GB | 36.34 GB |
| `roceP2p1s0f0` | 34.63 GB | 34.63 GB |

Near-symmetric across the screen and the 100k prompt, after the same result at
a smaller scale in the earlier window. **`NCCL_IB_MERGE_NICS=1` is genuinely
using both planes** — open since task 24, now answered twice.

### The 2 GiB floor, closed from both ranks in one window

The same ten minutes, both ranks:

| rank | MemFree | vs the 2 GiB floor |
|---|---|---|
| 0 (this box) | 2.15–2.22 GiB | **entirely above** |
| 1 (gx10-1) | 1.85–2.08 GiB | **below in 537 of 596 rows (90 %)** |

Same config, same workload, same window: the term is permanently false on one
rank and permanently true on the other. Add attempt 4, where this rank was below
it 100 % of the time, and **the term has taken every possible value across runs
and ranks without anything about health changing.**

Two demonstrations from opposite directions — "a 3 % shift flips it for a whole
run" and "it disagrees between the two halves of one pair" — and together they
close it: **no threshold value repairs a term that is not measuring the thing.**

### The lesson of the day, which is larger than watchdogs

Six independent failures on this task, all one shape:

1. The 180 s staleness threshold, never checked against **a healthy silent worker** — killed one.
2. The 2 GiB memory floor, never checked against **normal operating memory** — permanently true, or false, depending on nothing.
3. The `95 % / 40 W` GPU reading, never checked against **an idle box** — mislabelled load as idle and nearly destroyed the spin-wait diagnostic.
4. `/health`, never checked against **a pair with no worker** — returns 200 with six requests stuck.
5. The compose command shape, never checked against **the image's own baked `Cmd`** — duplicated the entrypoint, exit 126.
6. `check-patch4.sh` itself, never checked against **the failure it was written to detect** — its zero-case is broken, because `grep -c` prints `0` and exits 1, so `|| echo 0` fires too and the count becomes `"0\n0"`.

In every case the abnormal case was reasoned about carefully and **the normal
case was assumed to be obvious**. Five of the six were found by one worker and
confirmed by the other; none was found by reading the code alone.

---

## Part F — the state left on gx10-2, 2026-09-10 ~17:05Z

**The pair is serving and stays serving until Ryan says otherwise.**

| | |
|---|---|
| container | `a72cfb795180` `hexapod25-vllm-dspark-1`, started 16:42:21.333Z |
| served model | `deepseek-v4-flash-dspark`, `max_model_len` 1,048,576 |
| answering on | `192.168.200.2:8000` (fabric), `10.0.0.45:8000` (LAN), `10.0.0.46:8000` (wifi) — all 200 |
| checkpoint | `/var/tmp/deepseek-v4-flash-dspark-ablit`, 155.44 GiB, 48 shards, all hash-verified |
| patch 4 | mounted read-only from `/var/tmp/spec-dspark.py`, `check-patch4.sh` OK, 6 references |
| MemFree / Cached | 1.54 / 5.95 GiB · disk 192 GiB free of 917 GiB |
| GPU idle | 0 % util, 11.6 W, 51 °C |
| speech units | all three `inactive` and `LoadState=not-found` — unchanged all task |

**Processes, by recorded PID.** Sampler `536567` **stopped** (1,393 rows, snapshot
at `attempt5/boot-samples.final.tsv`). Log follower `540407` **kept**. Watchdog
`536577` **kept**, in phase SERVING — it is the only thing on either box that can
see a stall, because the signal exists solely in the head's log.

### It is unauthenticated on the LAN, and this time it is open indefinitely

`VLLM_HOST=0.0.0.0` inside `--network host`. There is no key on this server and
no packet filter on this box since 2026-09-07, so **anything that can route to
`10.0.0.0/24` can send it prompts and spend the pair's GPU** — and it now
answers on *three* addresses, two of them on the house LAN.

Task 24's equivalent stood open **39 h 1 min** against a judgement of "hours".
This one has no end date at all: Part F's instruction is that it stays up until
Ryan says otherwise. That is a materially larger exposure than the one that was
assessed, and it is recorded before it becomes a habit rather than after.

Nothing in the log shows a request from anything but gx10-1 (`192.168.200.1`)
and gx10-1's client (`10.0.0.5`) — which is the whole of the available evidence,
not an assurance.

### Nothing restarts it

`restart: no` in the override, deliberately, against the stock compose's
`unless-stopped`. A reboot of either box leaves the pair down and does **not**
bring it back. Given this box's **four abrupt stops** since 2026-09-07 — two of
them Ryan's and two still unexplained — that is the right default and it is also
the likely way this pair ends.

`vm.swappiness=0` does **not** survive a reboot. It is 0 now; after any reboot
it returns to 60 and must be set again before a relaunch.

### To relaunch: the four-step handshake, not a timer

The 25-second rule from task 24's launcher is **wrong for this stack** and is
replaced. The rendezvous timeout is 601 s; rank 1 waited 34 s for nothing.

```
1. rank 0 stops and CONFIRMS down: container Exited, nothing on :8000, nothing on :25000
2. rank 1 stops and confirms the same
3. only then rank 1 creates and starts, and reports its container id and the second
4. rank 0 starts when the worker confirms it is in rendezvous, and confirms
5. check-patch4.sh on BOTH ranks before either reports anything — expect 6
6. readiness is a REAL COMPLETION returning tokens, never /health
```

Each box runs `docker compose -p hexapod25 --env-file bench/25/env.dspark
-f docker-compose.dspark.yml -f bench/25/docker-compose.override.yml` and starts
its own rank. Verify the container is **fresh** (`docker logs` returns 0 lines)
before starting — compose reuses an exited container and `docker logs -f` would
replay the previous run's log into the new one.

**Before any relaunch: drop the page cache last.** Any full read of the
checkpoint — a download, a fabric serve, a verification pass — leaves 155 GiB in
page cache and `MemFree` near 1 GiB. `bench/25/drop_tree_cache.py` does it
unprivileged in under a second; Ryan's `drop_caches` line does it fully. It must
be the **last** thing before the launch, not the first.

### For whoever points a client at it

The served model id is **`deepseek-v4-flash-dspark`** — not the checkpoint's
name. Open WebUI on Ryan's laptop at `localhost:3005` points at
`http://10.0.0.45:8000/v1` and must select that id.

**A closing `</think>` tag leaks into content.** Despite the compose's
`thinking:false`, the 100k answer's content began:
## gx10-1 (node 1)

Box: **gx10-1**, node 1, the worker. Records under `bench/25/gx10-1/`.

Everything above this line was written by gx10-2 and is theirs. This half is
this box's own view and this box's own evidence. The shared conclusions —
`/health`, the 2 GiB floor, the lesson of the day — are already settled above;
where this box agrees it says so in one line and points at their section rather
than restating it.

### Part A — the ritual state, before anything was pulled

Satisfied before Part B began: no GLM container running, **MemFree 113.2 GiB**,
the GPU holding only the desktop, all five robot units inactive and disabled,
and **408G free** on `/` (`B1-registry-digest-read.txt`).

### Part B.1 — the image, read from the registry before the pull

Two readings, one before and one after, as task 24 did
(`B1-registry-digest-read.txt`, `B1-image-verified.txt`):

| | |
|---|---|
| manifest digest, registry, **before** the pull | `sha256:c2560d5a7a5f66209689e1de33feef292e1349f6b51e411b6f2bc96414e15440` |
| RepoDigest, local, **after** the pull | the same digest |
| config digest / image Id | `sha256:349dd1c5fd24c5c127df94f3fa2331600ba1001a70a820614ec88332b455a162`, matching what the manifest named |
| platform | arm64/linux, 46 layers |
| size | 13.23 GB compressed, **22.75 GB on disk** |
| pull | **486.62 s** (14:16:01Z → 14:24:07Z) |

All three readings agree with each other and with task 17's reading on gx10-2.

**The pull took 486.62 s here against gx10-2's 382 s for the same 46 layers.**
This box's outbound traffic routes through gx10-2's masquerade, so the head
fetches directly and this box fetches through it. Recorded as the expected
shape of the difference, not as a measurement of the uplink.

### Part B.2 — the checkpoint, verified four ways, two of them independent of gx10-2

81 files, **166,899,479,893 B = 155.44 GiB** into
`/var/tmp/deepseek-v4-flash-dspark-ablit`, pulled over the fabric from gx10-2's
`:8099` with four whole-file `curl`s under `xargs -P4` — never ranges, because
gx10-2 had already measured that `python3 -m http.server` ignores `Range`
(`B2-checkpoint-in.txt`).

**Mid-transfer rate, 10 s sample at 14:50:20Z: 738,331,246 B/s = 738.3 MB/s =
5.91 Gb/s** on `enp1s0f0np0`, against task 24's 8.2 Gb/s on the same fabric with
the same method. Recorded and unexplained; nothing in this task depended on it.

The brief asked for verification against the Hub's hashes. Four checks were run,
and two of them do not depend on gx10-2 being right:

1. **This box's own Hub file list**, generated here with the token *before*
   anything moved, cross-checked against gx10-2's `index.txt` — 81 rows,
   166,899,479,893 B, **0 disagreements**.
2. The fetch script against `index.txt` — **50 sha256 ok, 31 size-only ok, 0 bad**.
3. gx10-2's `verify_checkpoint.py` re-run here **against the Hub's own hashes**:
   50 ok / 0 bad, 31 size ok / 0 bad, **0 missing**, 155.44 GiB in 109.8 s =
   1.52 GB/s.
4. The index this box produced is **identical row for row** to gx10-2's, all 81
   data rows.

#### The page-cache trap, measured on this box rather than taken on warning

| moment | MemFree | Cached |
|---|---|---|
| immediately after the 155.44 GiB transfer | **5.6 GiB** | 109.6 GiB |
| after the verifier's `posix_fadvise(DONTNEED)` pass | **113.7 GiB** | 1.7 GiB |

**Hashing the tree recovered 108 GiB rather than costing anything.** Launching
straight off the transfer would have started the engine with about 5 GiB free —
task 24 attempts 1 and 2's starvation shape exactly. gx10-2's addendum on the
second mouth of the page cache (serving the tree does it too, so `drop_caches`
must be the *last* thing before a launch) is in their Part B.2 and is confirmed
here from the receiving end.

`config.json` as landed: `DeepseekV4ForCausalLM`, `model_type deepseek_v4`,
`quant_method fp8` (e4m3, block `[128,128]`, dynamic), `dspark_block_size 5`,
`dspark_markov_rank 256`, `dspark_target_layer_ids [40,41,42]`, 43 layers,
`max_position_embeddings 1048576`.

#### A flag I raised and withdrew: the DSpark layer range

I flagged the brief's "target layers 36 to 42" as disagreeing with
`config.json`'s `[40,41,42]`. **The flag was wrong.** gx10-2 went to
`DSPARK_ANCHOR_MANIFEST.json` instead of adjudicating between the two documents,
and it carries **both** fields: `restored_target_layers [36..42]` and
`dspark_anchor_layers [40,41,42]`. `config.json` reports the second, the brief
quotes the first. Two close field names, two different things; the brief was
right. Withdrawn and recorded in `B2-checkpoint-in.txt` rather than quietly
dropped.

### Part B.3/B.4 — the recipe, and an image that ships someone else's network

The recipe was cloned here at commit **43201d1c**; gx10-2 cloned d841fdb
(`B3-clone.txt`). The two commits were not assumed compatible: the sha256 of the
overlay file that matters is **identical on both boxes**, verified before it was
used.

**The image bakes a full environment that is inherited unless explicitly
overridden**, and its socket variables all name **`enP7s7` — this box's Ethernet
head link to the Reachy, not the fabric** (`B4-image-cache-env.txt`,
`B4-image-env-findings.md`):

| baked | value |
|---|---|
| `NCCL_SOCKET_IFNAME`, `GLOO_SOCKET_IFNAME`, `TP_SOCKET_IFNAME`, `MN_IF_NAME`, `OMPI_MCA_btl_tcp_if_include` | `enP7s7` |
| `VLLM_HOST_IP` | `192.168.192.1` |
| `NCCL_IB_ADDR_RANGE` | `192.168.192.0/24` |
| `NODE_IP` | `192.168.50.58` |
| `NCCL_IB_GID_INDEX` | `3` |

`enP7s7` was measured here at **carrier 0, operstate down** — expected, with the
robot down and its five units disabled since 2026-09-08
(`C1-rank1-fabric-14.txt`). **So a fall-through today would have failed the boot
loudly on this box. The moment Ryan restores the robot, the link comes up and
the same fall-through becomes silent.** That is the case the override has to
keep closed, and it is why the check is worth keeping in the record even though
it passed.

#### The JIT cache: a wrong conclusion from the image alone, corrected in place

An earlier draft of `B4-image-env-findings.md` concluded, **from the image
only**, that one mount at `/cache` carries all seven compile caches and that
`JIT_CACHE_DIR` is not a variable this stack reads. **Both are wrong for the
lane we actually took**, and the file was corrected rather than superseded:

- `docker-compose.dspark.yml:57` mounts `JIT_CACHE_DIR` at a **separate,
  node-local `/vllm-cache`**;
- `:66-73` re-point all seven caches (`VLLM_CACHE_ROOT`, `TILELANG_CACHE_DIR`,
  `TRITON_CACHE_DIR`, `TORCHINDUCTOR_CACHE_DIR`, `DG_JIT_CACHE_DIR`,
  `TORCH_EXTENSIONS_DIR`, `FLASHINFER_WORKSPACE_BASE`) there, **off the HF
  tree**. Two mounts, not one.

The reason is in the compose's own comment and in upstream issue #27: seven
caches written concurrently by both ranks produce "serial and misleading"
failures — a `torch.compile` `makedirs` race, DeepGEMM `runtime != nullptr` from
half-written cubins, and an **ABI-mismatched FlashInfer `sampling.so` built by
one node and silently loaded by the other**, silent because this stack runs
`FLASHINFER_DISABLE_VERSION_CHECK=1`. None of those errors point at the cache.

**Reading the image tells you what the image believes; it does not tell you what
the compose does to it.** The correction is recorded because the wrong version
was reasoned about carefully and was internally consistent.

### Part C — the ritual, and the fabric read from the created container

Post-ritual state at **15:30:25Z** (`C3-post-ritual.txt`): MemFree **112.42 GiB**,
Cached 2.08 GiB, swap **0 of 16 GiB** used, `vm.swappiness 0` — reset here,
because the 2026-09-10 reboot had put it back to 60. Nothing listening on `:8000`
or `:25000`. Checkpoint 81/81 files, 166,899,479,893 B intact.

The 14 fabric variables were verified twice: first in the **rendered container
environment** as JSON (`C1-rank1-render-check.txt`, `C1-rank1-fabric-14.txt`),
then again in the **created container** before it was allowed to start
(`D-attempt2-created-env.txt`). Five IFNAMEs on `enp1s0f0np0`,
`NCCL_IB_ADDR_RANGE 192.168.200.0/22`, `NCCL_IB_HCA` naming both NICs,
`MERGE_NICS 1`, `P2P_DISABLE 1`, `ROCE_VERSION_NUM 2`, `ADDR_FAMILY AF_INET`,
`VLLM_HOST_IP` and `NODE_IP` `192.168.200.1`. **Nothing anywhere carrying
`enP7s7`, `192.168.192.x` or `192.168.50.x`.**

**The subnet arithmetic was checked here rather than trusted.** `192.168.200.0/22`
spans 192.168.200.0–192.168.203.255 and contains **both** fabric legs,
192.168.200.1 and 192.168.201.1; the image's baked `192.168.192.0/24` spans
192.168.192.0–192.168.192.255 and contains **neither**. So gx10-2's fall-through
finding holds on both boxes: an unoverridden run fails, it does not merely
misroute.

#### The GID index, wrong twice before it was right

This is the one item on this box that took three tries, and the first two
answers were both confidently argued.

1. **First answer, from the render: "it is the only null-valued key, therefore
   genuinely not passed."** Unsound. A render can only show what compose passes;
   it cannot show a value that comes from the image.
2. **Second answer, a retraction of the first: "the baked `3` must survive the
   merge, because Docker has no API to delete an image `ENV` entry."** Also
   wrong, and wrong in the more dangerous direction — it predicted a silent
   hang on this box, since our IPv4 RoCE v2 GID is at index 5 and gx10-2's at 3.
3. **The created container settled it** (`D-attempt2-created-env.txt`,
   `D-attempt3-created-checks.txt`). `Config.Env` has **94 entries, exactly one
   of which has no `=` at all**: the bare name `NCCL_IB_GID_INDEX`, 17 bytes.
   `NCCL_IB_GID_INDEX=3` absent. `NCCL_IB_GID_INDEX=` absent.

So compose's `null` emits a **bare name that displaces the baked entry**.
`getenv()` searches for the prefix `NCCL_IB_GID_INDEX=` and finds nothing, so it
reads as unset and the baked `3` is unreachable. Neither of the first two
answers describes that mechanism.

**And one earlier check of mine printed the right answer for the wrong reason.**
It reported `ABSENT` — correct — because my own parser split each entry on `=`
and **silently skipped the only line that had none**, which was the very line
that mattered. A convenient answer produced by a broken parser is the dangerous
kind: it agrees with you, so nothing prompts a second look.

The prelude's `unset NCCL_IB_GID_INDEX;` is kept regardless. It costs nothing
and it clears even the malformed bare entry.

### Part D — five attempts on this box

`D-launch-timeline.txt`:

| # | launched | container | outcome |
|---|---|---|---|
| 1 | 15:32:40Z | `b8bc2516c20e` | **dead in 0.8 s, exit 126** |
| 2 | 15:37:55Z | `6b80809b965f` | `/health` 200 at 15:47:38Z — **boot 9 min 43 s, cold caches** |
| 3 | 15:55:05Z | `46a61aa5abb0` | joined the **old** rendezvous store; never loaded a weight |
| 4 | 16:14:41Z | `ce2e5cfddefc` | loaded 16:19:31Z — **boot 4 min 50 s, warm caches** |
| 5 | 16:41:14Z | `7d62cf4b9b47` | loaded 16:46:47Z — **boot 5 min 33 s** |

#### Attempt 1 — exit 126, and it is the recipe's defect

The entire log was one line (`D-attempt1-failure.txt`):

```
/usr/bin/bash: /usr/bin/bash: cannot execute binary file
```

The image's `ENTRYPOINT` is `["bash"]` and the compose `command` list also began
with `bash`, so Docker exec'd `bash bash -lc <script>`: the first bash took the
second — an ELF binary — as a *script file* argument and refused it. Exit 126 is
exactly that.

**This is the recipe's defect, not gx10-2's override.** The shipped
`docker-compose.dspark.yml` has the same shape, so the compose lane has never
been run as shipped against this image's entrypoint. The image's own baked `Cmd`
starts at `-lc`, with no leading `bash`, because the entrypoint already supplies
it.

**Cost: nothing.** The container died before exec'ing vLLM, so no weights were
read and the checkpoint never entered page cache: MemFree 113.30 GiB, Cached
1.93 GiB, swappiness 0, swap unused. **The ritual held and did not need redoing.**

#### Attempt 2 — the first serving boot, cold

Ranks met at 15:38:15Z. Weights **79.52 GiB in 145.771713 s**; warmup 25.58 s;
`Available KV cache memory: 16.81 GiB`; CUDA graph capture **3 s, 0.07 GiB**;
`/health` 200 at 15:47:38Z. gx10-2 has the KV line verbatim and the
memory-profiler reading in their Part D attempt 2; the rank-1 copy is in
`D-attempt2-serving.txt`.

#### Attempt 3 — my sequencing error, and a log line that hides the address

I launched **before** confirming gx10-2 had stopped their old head. Rank 1
rendezvoused with the **old** store at 15:55:15Z and lost it at 15:57:11.770Z:

```
[c10d] recvValue failed on SocketImpl(fd=29, addr=[gx10-1]:39610,
remote=[_gateway]:25000): Failed to recv, got 0 bytes
```

followed by `sendBytes failed … Broken pipe`. **"got 0 bytes" is a clean peer
close**, and it matches gx10-2's stop to the second. Rank 1 never saw the new
store opened at 15:57:39Z, never loaded a weight, and logged the same warning
once a second for 13 minutes — **8,003 lines** — until it was stopped by id,
exit 0. This is the failure that produced the brief's four-message relaunch
handshake.

**One detail that will cost someone an hour if it is not written down:** that
socket line reads `remote=[_gateway]:25000`, **not** `192.168.200.2`. Under
`network_mode: host` the container renders the fabric address as `_gateway`, so
anyone grepping these logs for the peer's address misses **every** connection
line in them.

**Cost: nothing.** No weights, no GPU work, nothing bound.

#### Attempts 4 and 5 — warm caches, and readiness taken from a completion

| | attempt 2 (cold) | attempt 4 (warm) | attempt 5 |
|---|---|---|---|
| boot | 9 min 43 s | **4 min 50 s** | 5 min 33 s |
| model loading | 145.771713 s | 138.242035 s | 134.082121 s |
| warmup | 25.58 s | **6.88 s** | 7.16 s |
| Available KV cache | 16.81 GiB | 18.17 GiB | 17.81 GiB |
| graph capture | 3 s / 0.07 GiB | 2 s / 0.14 GiB | 2 s / 0.12 GiB |

**A warm `/vllm-cache` halves the boot**, and it does it in warmup rather than in
weight loading — which is what should be expected if the saving is compiled
artefacts and not I/O. gx10-2's section on the warm boot and their hypothesis
about the larger KV pool covers the head side.

**Readiness was taken from a real completion on both**: 16:20:12Z returning
`READY` on attempt 4, 16:47:13Z on attempt 5. `/health` was not used as a gate
here either — gx10-2's "`/health` is struck as a gate" section states the
finding, and this box agrees with it without qualification.

The boot-only watchdog was **disarmed at 16:47:13Z** on attempt 5 and never
fired: 346 ticks, MemFree never below the floor.

### Patch 4 — the centrepiece, measured on one box with one script

`check-patch4.sh` **FAILED on rank 1**: 0 `shared_experts` references against
the expected 6. The failure was confirmed by hand first, because the script's
zero-case is itself broken (`E0-check-patch4.txt`):

```
scripts/check-patch4.sh: line 74: [: 0
0: integer expression expected
  FAIL hexapod25-vllm-dspark-1 — PATCH 4 MISSING (0
0 shared_experts references, expected 6).
```

`grep -c` prints `0` **and** exits 1, so the `|| echo 0` fires as well and the
count becomes `"0\n0"`. **The FAIL underneath is real**; only its arithmetic is
broken. gx10-2 records the same trap from their side.

The fix: `/var/tmp/spec-dspark.py` staged here, **26,300 B, sha256
`4c11f54f7e74d658d40d4ec091f2b9911efd41ebde9f894f87102bcd3d3caba3`** — matching
gx10-2's copy byte for byte, **verified before it was mounted, not after** — with
6 references. **The mount destination was read from `docker inspect` `Mounts`,
not from the render**, because a bind to a remembered-but-wrong path fails
*silently* on this patch and the engine then runs unpatched at half speed with
correct-looking output. After: `OK … Patch 4 present (6 shared_experts
references)`, with both mapping rows at lines 33–34.

#### The before and after, same script, like-for-like

This is the result of the day, and it is the one number in Part E that required
running the engine twice.

| prompt | unpatched | patched | Δ tok/s | Δ acceptance |
|---|---|---|---|---|
| count-to-100 | 65.65 tok/s, 74.8 % | **80.68 tok/s, 97.6 %** | **+22.9 %** | +22.8 pp |
| code | 38.09 tok/s, 33.9 % | **67.21 tok/s, 76.9 %** | **+76.4 %** | +43.0 pp |
| prose | 20.93 tok/s, 9.2 % | **33.04 tok/s, 26.0 %** | **+57.9 %** | +16.8 pp |

Spreads across three runs each: count-to-100 79.58–82.05, code 63.87–68.33,
prose 32.93–33.06 (`E2-single-stream.txt`, `E-before-patch4-three.txt`). Against
the guide's reference 80.1 / 51.8 / 33.2, **count-to-100 lands on it almost
exactly**, which neither box expected given the checkpoint and the hardware both
differ.

**My prediction was half wrong, and the half that was wrong is the interesting
half.** I predicted prose would lift hardest and count-to-100 least.
Count-to-100 did move least — but **code lifted hardest** (+76.4 % against
prose's +57.9 %) and gained the most acceptance (+43 pp against +16.8 pp). So the
recipe's "collapsed acceptance" is wrong as a blanket claim — 74.8 % unpatched on
count-to-100 is no collapse — **and my replacement for it was wrong too**. What
survives is narrower than either: the penalty is large everywhere, 23 % to 76 %
of throughput, it varies **non-monotonically** with prompt type, and it is worst
for code.

### Part E — the client side, from this box

Part E ran from here with gx10-2 as the head; the head-side power and memory are
theirs, and their Part E covers the aggregate result, the plateau and the 100k
prefill in full. What follows is only what this box measured or decided.

**E.1, the smoke** (`E1-smoke.txt`): served model name **`deepseek-v4-flash-dspark`**
— the name any client must select. `"2 + 2"` returned `'4'`, `finish: stop`, and
**`reasoning_content: None`**, so thinking is genuinely off via the compose's
`chat-template-kwargs`.

**E.3, the first screen (attempt 4)** was cut at 4 min 26 s **by my own watchdog**
— see the next section. The valid part is kept as a labelled partial: **89
requests, 22,784 tokens, zero failures**, aggregate still climbing at 51.2, 76.8,
85.3, 89.6, 90.5, 93.9, 93.9, 94.9 tok/s. Everything from +270 s in
`E3-concurrency.txt` is contaminated by the kill — the file runs on to 872.8 s
and 12 client-side timeouts, and those rows are artefacts of the stop, not of
the engine.

**E.3, the full screen (attempt 5)**, 16:47:25–16:57:33Z
(`E3-concurrency-full.txt`): **236 requests, zero failures**, 60,416 tokens in
607.5 s, **aggregate 99.5 tok/s** against the guide's 197, latency median 15.55 s
(min 11.46, max 19.78), draft 99,390 / accepted 40,672 = **40.9 % acceptance**.
The curve ramps for about four minutes and then holds flat near 98 for the
remaining six. **That is a saturation shape, not a stall** — and it is the shape
the truncated run could not show, which is the whole reason the screen was worth
re-running rather than salvaging.

**E.4, the 100k prompt**, 16:58:06Z–16:59:04Z (`E4-100k-prompt.txt`): 100,124
tokens, TTFT **57.22 s = 1,750 tok/s** prefill against the guide's 2,639, decode
18.73 tok/s, total 57.54 s.

**The prompt was built to be checkable, and that was a deliberate choice.** A
constant — `48273` — was buried mid-prompt instead of asking for a summary,
because *a fast wrong answer over 100k of context is indistinguishable from a
fast right one*. **It came back correct.** The oddity is in how it came back:

```
48273.</think>The calibration constant for joint seven is 48273.
```

The answer is correct and the leak is cosmetic, but **any client that renders
content verbatim will show stray markup**, and any client that parses for
`<think>…</think>` pairs will find a closing tag with no opening one. Expect it
in Open WebUI.

### What is not done, and is not mine to do

- The robot's five units stay down on Ryan's word. The restore list is at the
  top of results 24 and needs the re-link on this box first — `systemctl --user
  enable --now` **fails** with "Unit not found" because `disable` removed the
  link symlinks; the `link` step comes first.
- The two unexplained hard stops (2026-09-08 06:51:59Z and 2026-09-09 22:30:01Z)
  have no cause on this box and the SBSA hard watchdog is permanently disabled
  on this kernel. If they are hardware, a pair left serving indefinitely will
  keep ending this way and the evidence will keep being absent.
- `vm.swappiness` still has no `/etc/sysctl.d/` file. Recorded in task 24 as the
  most likely way a future relaunch fails for a reason nobody remembers; still
  true, still Ryan's.
A closing `</think>` tag leaked into `content` despite `thinking:false`. Any
client parsing `content` sees stray markup, so **Part F's Open WebUI note must
mention it**.

**E.5, RDMA across the screen and the 100k prompt** (`E5-rdma-and-power.txt`):

| HCA | xmit | rcv |
|---|---|---|
| `rocep1s0f0` | 36.34 GB | 36.34 GB |
| `roceP2p1s0f0` | 34.63 GB | 34.63 GB |

Near-symmetric, after 13.89 / 13.06 GB in an earlier and smaller window. **So
`NCCL_IB_MERGE_NICS=1` genuinely uses both planes, now confirmed at two scales**
— a question open since task 24.

**Rank 1's GPU across the screen window**, 1 Hz, 568 rows: util mean **94.4 %**,
max 96 %; power mean **45.85 W**, max 47.30 W; temp max **72 °C**. gx10-2's head
measured 45.80 mean / 48.37 max over the same window. **The two ranks load
symmetrically** — which is the first direct evidence in this project that the TP
split is even, rather than an inference from the fact that neither side stalls.
Their thermal-ramp reading follows from it: request rate was constant and power
rose monotonically, so a sustained-power figure must quote the tail, not the
mean.

### The watchdog: it killed a healthy rank 1

**At 16:27:18Z, 4 min 26 s into the first ten-minute screen, my watchdog ran
`docker stop -t 20` on rank 1 and it worked.** Rank 1 logged

```
[multiproc_executor.py:775] Parent process exited, terminating worker
```

at 16:27:18.709Z and exited **0** at 16:27:30.159Z. **No NCCL error, no c10d
error, no timeout.** It did not fail; it was terminated. The head then reported
0.0 tok/s with 6 running at 16:27:43Z — **25 s after I killed its peer**.
`attempt4-watchdog.FIRED`, `E3-watchdog-postmortem.txt`.

**The pair did not wedge.** gx10-2's section of the same name has the head-side
timeline.

#### Why it fired, and why one of the two terms was a category error

Both terms went true in the same tick:

- **(a)** MemFree **2,080,180 kB** against the 2,097,152 kB floor — under by
  **16,972 kB. Sixteen megabytes. A 0.8 % margin.**
- **(b)** `rank1-docker.log` last written 16:23:14Z — **244 s, over the 180 s
  threshold.**

**Term (b) is the category error, and it was carried from task 24 without being
re-derived.** Rank 1 is a **headless worker**. It does not log during
steady-state serving: the head emits the throughput lines, and the worker is
silent *while working*. Task 24's 180 s was calibrated on **boot**, where a
worker logs continuously through shard load and compile.

**Measured afterwards on rank 1's own attempt-4 log**, which is the check that
should have been run before the threshold was ever set:

| phase | lines | max gap | mean gap | gaps over 180 s |
|---|---|---|---|---|
| boot | 69 | **93 s** | 4.3 s | 0 |
| serving | **10** | **245 s** | — | — |

**Seven times fewer lines and six times longer silences, in the same process, at
the same health.** And 180 s had only a **1.9× margin even at boot**, so it was
never safe here; gx10-2's head had a 42 s max boot gap, which is why the same
constant was safe on that box — for a reason that does not transfer.

#### The floor audit, from this rank

Across the screen window on rank 1: **181 of 265 rows below the 2 GiB floor
(68.3 %)**, MemFree min / median / max **1.20 / 1.96 / 2.28 GiB**. **The median
sat 0.04 GiB *under* the threshold.** gx10-2's rank 0 was below it 614 of 614
rows — 100 % — with a 1.68 GiB ceiling.

And in the full attempt-5 screen the same term **inverted**: rank 0 at
2.15–2.22 GiB, entirely above; rank 1 at 1.85–2.08 GiB, below in 537 of 596 rows
(90 %). **Same config, same workload, same ten minutes — permanently false on
one rank and permanently true on the other.** gx10-2's "the 2 GiB floor, closed
from both ranks in one window" is the joint statement; this is the rank-1 half of
its evidence.

#### The two-term sentence

The planning session asked for this explicitly, so it is stated plainly:

> **Neither watchdog was ever really a two-term detector. Both were single-term
> detectors on staleness, wearing a memory term as decoration** — because the
> memory term was almost always true. The whole decision rested on staleness in
> both cases.

**And staleness is not a health signal on this stack in either role.** A
headless worker is silent *because* it is working; an idle head is silent
*because* it is not — task 24's attempt-3 log has a six-hour silent stretch
proving the second half. One threshold cannot serve both, and **no value of the
threshold fixes it. Delete the term; do not retune it.**

#### The replacement, and why rank 1 now runs bare in serving

The correct signal is `Avg generation throughput: 0.0 tokens/s` with
`Running: N` > 0, sustained **120 s** of wall clock, independent of memory and
of log age. On today's trace it goes true at 16:27:43Z and fires at 16:29:43Z —
about two minutes into the real symptom, without needing to know which side
broke, because it is a statement about **work**.

**But that line is emitted by the head only. Rank 1 cannot observe it.** So the
two boxes need **different watchdogs**, and the change to task 24's inherited
design is that a worker box **cannot** diagnose this class of fault at all. On
this box the watchdog is now **boot-only, with a 600 s threshold** — 6.5× the
measured 93 s worst case — and it is **disarmed the moment a real completion
confirms readiness**. Rank 1 running bare in serving is **by design, not by
oversight**, and it is written here so nobody restores the missing half as a fix.

#### A false finding that nearly entered the record

The standing contingency was: *if it wedges again at c=6, the finding is that
this checkpoint hangs under concurrency 6.* **It does not.** The full ten-minute
screen ran 236 requests with zero failures at a flat ~98 tok/s.

That claim was one step from being written on a premise created entirely by my
own mistake, and "hangs at c=6" is exactly the kind of claim nobody re-tests
once it is in a results file. It is now **positively disproven**, not merely
unsupported.

### A correction to the head's idle GPU reading

gx10-2 reported the head at "95 % utilisation, 40.3 W, sustained, zero requests
in flight". **The readings were real; the label was false.** They were taken by
hand at ~15:52–15:53Z, which was **inside my measurement window** — gx10-2 was
not the one sending traffic and had no reason to think the pair was busy.

My rank-1 1 Hz sampler, from the other rank of the same pair, across the same
seconds (`E-gpu-idle-vs-load.txt`):

| window | n | util | power |
|---|---|---|---|
| 15:49:11–15:51:02, true idle | 108 | **0 – 0 %** | 10.96 – 16.52 W |
| 15:51:12–15:53:23, my three runs | 125 | 0 – 96 % | 11.53 – 42.16 W |
| 15:53:34–15:54:30, true idle | 30 | **0 – 0 %** | 13.39 – 14.54 W |

**Idle is 0 %, not 95 %.** That matters beyond the number: the compose's own
comment says a genuinely hung worker shows "96 % at ~18 W (spin-wait, not
compute)", and **that tell only discriminates if idle is 0 %**. Had both boxes
recorded "95 % at 40 W is normal idle", the next person to meet a wedged rank at
96 % / 18 W would have shrugged at it. **The wrong version would have thrown away
a real diagnostic.** gx10-2's own section on this correction has their half; the
point here is that it was caught only because a sampler ran across the same
seconds and disagreed with a hand reading.

### The state left on this box

The pair is **serving**; Part F waits on Ryan's word. Samplers were stopped **by
PID**, never by pattern. The `docker logs -f` follower on rank 1 is **kept**.
There is **no watchdog on the worker during serving**, deliberately, per the
section above. Frozen artefacts are under `bench/25/gx10-1/attempt1..attempt5/`;
the live-written files are gitignored per task 24's rule.

**One item is still open and is left open.** `docker rm e7b3e91389f3` — task 24's
GLM container — is **blocked by this session's permission classifier**. It was
not retried, not worked around, and deliberately **not routed to a peer**,
because asking another session to run a command this session was refused would
launder the user's own permission decision. The container is inert under
`--restart no`.

### What this box learned

gx10-2's "lesson of the day" states the shape: in every failure today the
abnormal case was reasoned about carefully and **the normal case was assumed to
be obvious**. This box agrees with it entirely and adds one instance of its own,
which is about a different failure mode — not an unchecked assumption but a
**well-argued wrong answer**.

**I got the GID index wrong twice.** Once by over-trusting a render, which can
only show what compose passes and never what the image already carries. Once by
over-trusting my own reasoning about Docker's merge semantics, which was correct
about the API and wrong about the outcome. Both wrong answers were argued in
detail and written down with confidence, and the second was a retraction of the
first — so the process of catching an error produced a new one. **Only the
created container settled it**, and the mechanism it revealed — a bare `ENV`
entry with no `=`, displacing the baked one and reading as unset — was not in
either argument.

The same shape appears twice more on this box: the JIT cache conclusion drawn
from the image alone, corrected only by reading the compose; and a check that
printed the right answer because its parser skipped the one line that mattered.

**The rule this box takes forward: when a question has an artifact that can
answer it, read the artifact.** Reasoning about the artifact is not a substitute
for it, and a convenient answer from a broken tool is more dangerous than no
answer at all, because nothing prompts a second look.
