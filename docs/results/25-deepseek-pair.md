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
