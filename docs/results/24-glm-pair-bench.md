# Task 24 results: GLM-5.3-Flash on the pair

Two workers write this file, each under its own box heading. Raw output under
`bench/24/gx10-1/` and `bench/24/gx10-2/`.

## Restore list (gx10-1)

The robot's services on this box are **down** on Ryan's word ("shut down the
robot services for today", then "down for now, we're going to focus on GLM",
2026-09-08) and are **not started until Ryan says**. Since 05:57Z all five
user units are `disabled --now` (after the 05:44Z hard reset had auto-started
them under linger; stopped again at 05:50Z, then disabled). The re-enable, when
he says, is one line on this box, then the start order below:

```
systemctl --user enable brain.service tier-a-vllm.service tier-b-vllm.service tts-qwen3-vc.service stt-nemo-speech.service
```

(tier-b, tts and stt are enabled but stay stopped on the remote arm; the
brain's `brain.env` names gx10-2's engines at 192.168.200.2.) Then, each
waiting for the one before:

1. `systemctl --user start tier-a-vllm.service` — wait for
   `http://127.0.0.1:8000/health` 200 (prefix warm follows on its own).
2. gx10-2's three engines must be up first on the fabric arm the brain is
   still configured for: `brain.env` names `192.168.200.2` for Tier B, TTS
   and STT (commit 135f292; `make speech-remote SPEECH_HOST=10.0.0.46` if
   gx10-2's engines are back on Wi-Fi instead). The brain's barriers wait
   for TTS and STT there, 600 s each.
3. `systemctl --user start brain.service` — wait for
   `http://127.0.0.1:18792/health` 200; the Pi's app reconnects on its own
   (sockets on `192.168.88.1:18792` and `:18800`), as it did at 02:20Z.

Nothing else was disarmed. The nightly window at 08:45Z will find no brain;
that is recorded in task 21 Part C's write-up, not fixed here.

## gx10-1 (node 1)

### Part A: the services down

Stopped at 03:07:10Z (`brain.service`) and 03:07:15Z (`tier-a-vllm.service`),
both by the orchestrator, no sudo; the three local speech units were already
inactive since task 19. Raw: `bench/24/gx10-1/01-part-a-stop.txt`.

| | before | after |
|---|---|---|
| MemFree | 43.5 GB | 104.9 GB |
| MemAvailable | 57.2 GB | 118.6 GB |
| GPU resident processes | Tier A EngineCore 55,915 MiB; gnome-remote-desktop 449 MiB | gnome-remote-desktop 449 MiB (the desktop session, noted, not killed) |
| free disk on `/` (holds `/var/tmp`) | | 624 GB of 916 |

The Pi's app keeps reconnecting to `192.168.88.1`; that is fine and left alone.

### Part C.2: the pre-launch ritual, and a correction to the brief

Ryan ran `drop_caches`, cycled swap and set `vm.swappiness=0` on both boxes
at ~05:00Z. `bench/24/gx10-2/ritual.txt`.

```
                total   used   free   shared  buff/cache  available
Mem:              121      7    114        0           1         114
Swap:              15      0     15
MemFree 120,546,692 kB   Cached 972,516 kB   SwapFree 16,777,212 kB
vm.swappiness = 0
GPU: the desktop only, 472 MiB
```

`drop_caches` found little to do, and that is expected rather than a
surprise: `drop-pagecache.py` had already returned the served checkpoint's
185 GB, so `Cached` went in at 1.7 GiB and came out at 0.97 GiB.

**I flagged that swap was still mounted, and I was wrong.** The brief's Part
C.2 says `sudo swapoff -a`, so I stopped short of launching and asked for it
to be run. The planning session corrected me — the brief's line was its
error, and `gx10-1`'s worker had read the recipe's own documents. I checked
all three citations in this box's clone rather than take the correction on
faith, and they say the opposite of the brief:

> **README:316–318** — "**Swap on with `vm.swappiness=0`** — not off. Fully
> disabled, the worker dies during MoE marlin repack with no valve; at
> default swappiness the kernel pages vLLM out mid-load and triggers a UVM
> driver livelock that freezes the shard loader."

> **OPEN-PROBLEMS:110–112** — "`vm.swappiness=0` on every node, and cycle
> swap (`swapoff -a && swapon -a`) before launching. Do **not** disable swap
> entirely — with no swap at all the worker is killed outright during MoE
> marlin repack, which has no valve for that spike."

> **DFLASH2-SPECULATIVE-DECODING:161–165** — "on 121 GB nodes at TP2 this
> configuration leaves very little headroom, and **swap must be enabled with
> `vm.swappiness=0`** — not disabled."

So the state Ryan left is exactly the recipe's, and **had the brief's
`swapoff -a` been followed, the worker rank would have been killed during
the MoE marlin repack.** My reasoning had the livelock the wrong way round:
it is caused by swap active at *default* swappiness during shard load, which
the cycle and the zero are what prevent — not by swap existing.

Raising it was still right; the flag cost about a minute and the answer came
with citations. What would have been wrong is launching against the brief
without saying anything, or trusting either document over the other without
opening it.

**One thing the same page says that nobody has acted on yet, and this box
has a specific reason to care:**

> **OPEN-PROBLEMS:114–115** — "**The workaround does not survive a reboot.**
> Put it in `/etc/sysctl.d/` rather than applying it by hand; we lost three
> boots to exactly that omission."

`vm.swappiness=0` was applied by hand here. **This box rebooted unexpectedly
once already today** (the `mstflint` lockup at 02:43Z, results 22), so the
gap between "applied" and "persistent" is not hypothetical on `gx10-2` — a
second lockup would bring the box back with the default swappiness and the
next launch would hit the UVM livelock with nothing to explain it. It wants
a `/etc/sysctl.d/` file, which is Ryan's to write.

### Part C.1: the NCCL environment

Written 2026-09-08 by the `gx10-1` worker. Everything here is read-only on this
box: no sudo, no `systemctl`, no container run, no pull. Raw:
`bench/24/gx10-1/00-fabric-rdma-probe.txt` (probe at 03:09Z).
Output: **`bench/24/env.sh`** and **`bench/24/env-diff.md`**.

#### What the fabric actually is on this box

`ibdev2netdev` (probe [1]) and `ibdev2netdev -v` (probe [2]):

| RDMA device | PCI | netdev | state | IP | MTU | RoCE `active_mtu` |
|---|---|---|---|---|---|---|
| `rocep1s0f0` | `0000:01:00.0` | `enp1s0f0np0` | **ACTIVE** | `192.168.200.1/30` | **9000** | 4096 |
| `roceP2p1s0f0` | `0002:01:00.0` | `enP2p1s0f0np0` | **ACTIVE** | `192.168.201.1/30` | **9000** | 4096 |
| `rocep1s0f1` | `0000:01:00.1` | `enp1s0f1np1` | DOWN | — | — | — |
| `roceP2p1s0f1` | `0002:01:00.1` | `enP2p1s0f1np1` | DOWN | — | — | — |

All four are MT4129 (ConnectX-7), fw `28.45.4028`, `link_layer: Ethernet`. The
two DOWN ones are the second, empty QSFP cage. MTU is 9000 on both live NICs
(`maxmtu 9978`), as the brief requires; the RoCE `active_mtu` of 4096 is the
largest IB MTU that fits inside it. One GPU: `NVIDIA GB10`,
`GPU-369354c8-7716-2b74-31df-6f2762370846`.

#### The GID table, and why `NCCL_IB_GID_INDEX` stays unset

The drift finding, quoted, is `docs/tasks/drafts/pair-launch-plan.md:182`:

> \| `NCCL_IB_GID_INDEX` \| `3` \| **leave unset** — GID indexes drift when
> interface events reshuffle the table (3→4 within 30 min observed); a pinned
> index hangs the TP handshake silently on one HCA \|

and it is restated at `docs/results/17-gx10-2-baseline-and-speech-box.md:872-873`:

> The launcher sets `NCCL_IB_GID_INDEX=3` where the dual-HCA note says leave it
> unset (indexes drift, and a pinned one hangs the TP handshake silently)

**This box confirms it independently, and shows the recipe's pinned index is
already wrong here.** `show_gids` (probe [5]) and
`/sys/class/infiniband/*/ports/1/gid_attrs/types/*` (probe [6]) agree; the table
has the same shape on both ACTIVE devices:

| idx | GID | kind | RoCE ver |
|---|---|---|---|
| 0 | `fe80::32c5:99ff:fe3f:6ad6` | IPv6 link-local, EUI-64 from the MAC | **v1** |
| 1 | `fe80::32c5:99ff:fe3f:6ad6` | same | **v2** |
| 2 | `fe80::6ddd:3a6f:b03a:68db` | IPv6 link-local, kernel stable-privacy | **v1** |
| 3 | `fe80::6ddd:3a6f:b03a:68db` | same | **v2** ← the recipe pins this |
| 4 | `::ffff:192.168.200.1` | IPv4-mapped | **v1** |
| 5 | `::ffff:192.168.200.1` | IPv4-mapped | **v2** ← the one NCCL must pick |

(`roceP2p1s0f0` is identical with `…:6ada`, `fe80::b51e:7cba:f36e:accd` and
`::ffff:192.168.201.1`.)

The launcher's `NCCL_IB_GID_INDEX=3`
(`launch-glm53-vllm-tp2-dflash2.sh:77`) therefore selects an **IPv6 link-local**
GID on this box, not the routable IPv4 RoCE v2 GID it means to. The index that
is correct *today* is **5** — and it is 5 only because the kernel has given each
fabric NIC a second, stable-privacy `fe80::` address (visible in probe [7]: two
`fe80::` per NIC). Those extra addresses are exactly the "interface events
reshuffle the table" the finding names. Pinning 5 would be as brittle as pinning
3, and the failure mode is a silent hang, not an error.

So `bench/24/env.sh` does `unset NCCL_IB_GID_INDEX` (explicit `unset`, not merely
"not set", because the launcher passes `-e` through from the operator's shell)
and selects the GID **by content** instead — stable across any reshuffle:

```
NCCL_IB_ROCE_VERSION_NUM=2   # v2, not v1        -> narrows {0..5} to {1,3,5}
NCCL_IB_ADDR_FAMILY=AF_INET  # IPv4, not link-local IPv6 -> narrows to {5}
NCCL_IB_ADDR_RANGE=192.168.200.0/23  # our fabric only
```

NCCL's own default for the index is `-1` = automatic; its error path prints
*"HINT: To confirm and fix the problem, you can set `NCCL_IB_GID_INDEX=-1` to
enable automatic detection"* (strings of `libnccl.so.2` 2.30.7, probe [14]).
Leaving it unset **is** that automatic path.

#### Two corrections to what the brief asked for

1. **`NCCL_IB_ADDR_RANGE` is not a list.** The brief asked for
   `192.168.200.0/30,192.168.201.0/30`. NCCL takes one `<address>/<prefixlen>`:
   it finds the first `/`, terminates the address there and `strtol`s the rest.
   Given the comma form it would parse `192.168.200.0/30` and **silently discard
   the second range** — which excludes `192.168.201.1`, the GID on the second
   HCA, and so quietly defeats `NCCL_IB_MERGE_NICS=1`. `libnccl.so.2` carries one
   scalar format string for it (`NCCL_IB_ADDR_RANGE set by environment to %s`)
   and no list-parse error, unlike genuinely list-valued vars such as
   `NCCL_NET_FORCE_MERGE` (probe [14]).
   **Chosen instead: `192.168.200.0/23`**, which spans
   `192.168.200.0`–`192.168.201.255` — both `/30`s exactly and nothing else. It
   still excludes the house LAN `10.0.0.0/24`, the robot's head link
   `192.168.88.0/24` and `docker0` `172.17.0.0/16`, which is the whole reason for
   setting the variable. It is also correct under the list reading, so it is safe
   either way.
2. **`MASTER_PORT` is 29521, not 25440.** `pair-launch-plan.md` section 5's
   `25440` is the *DeepSeek* recipe's port. This task follows the GLM recipe,
   whose `launch-glm53-vllm-tp2-dflash2.sh:51` sets `MPORT="29521"`. `MASTER_ADDR`
   is `192.168.200.2` — node 0 is `gx10-2`, on the first fabric subnet, so the
   rendezvous goes over the DAC and not over Wi-Fi. API port `8000`.

#### The launcher does not read the environment

Read at `~/Repos/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark`, commit
`050081dc41ce6edd4d3f15fa19dc3410ba4210e3` (2026-09-02). Only `MODEL_HOST_PATH`
and `ALLOW_MODELOPT` are overridable (`${VAR:-default}`). `HEAD_IP`
(`192.168.192.2`), the per-rank `HOST_IP` (`192.168.192.2` / `192.168.192.4`),
`MPORT`, and the whole `-e NCCL_…` block are **hardcoded**. So `bench/24/env.sh`
is consumed by an adapted wrapper for Part D, not by the stock script; the stock
script's fabric values are the upstream author's `192.168.192.0/24`, which does
not exist here. That is a Part B.4 "step that needs adapting" and is flagged
here because it is the reason Part C.1's output is an env file at all.

#### `bench/24/env.sh`, what it sets and why

Every line in the file carries its own reason and source; this is the summary.

| variable | value | source |
|---|---|---|
| `NODE_RANK` | `1` | **the one line that differs**; gx10-2 sets `0` |
| `VLLM_HOST_IP` | `192.168.200.1` | derived from `NODE_RANK` |
| `VLLM_HEADLESS` | `--headless` | derived from `NODE_RANK` |
| `MASTER_ADDR` / `MASTER_PORT` | `192.168.200.2` / `29521` | brief + recipe `:51` |
| `VLLM_API_PORT` | `8000` | recipe; brief Part D polls `/health` there |
| `NCCL_IB_HCA` | `rocep1s0f0,roceP2p1s0f0` | `ibdev2netdev`, both ACTIVE devices |
| `NCCL_IB_MERGE_NICS` | `1` | plan §6 — the +64 % busbw setting; recipe says `0` |
| `NCCL_SOCKET_IFNAME` | `enp1s0f0np0` | brief: "the first fabric NIC" |
| `GLOO_SOCKET_IFNAME`, `TP_SOCKET_IFNAME`, `MN_IF_NAME` | `enp1s0f0np0` | plan §6; recipe `:80-81` |
| `NCCL_IB_GID_INDEX` | **`unset`** | plan `:182`, the drift finding |
| `NCCL_IB_ROCE_VERSION_NUM` / `NCCL_IB_ADDR_FAMILY` | `2` / `AF_INET` | recipe `:78`; selects GID by content |
| `NCCL_IB_ADDR_RANGE` | `192.168.200.0/23` | both `/30`s in one CIDR — see correction 1 |
| `NCCL_NET` / `NCCL_IB_DISABLE` | `IB` / `0` | plan §6; recipe `:76` |
| `NCCL_CROSS_NIC`, `NCCL_NVLS_ENABLE`, `NCCL_CUMEM_ENABLE`, `NCCL_IGNORE_CPU_AFFINITY` | `0,0,0,1` | plan §6; recipe `:82-83` |
| `NCCL_DEBUG` | `WARN` | brief Part C.1, "for the first boot" |
| `TORCH_NCCL_ASYNC_ERROR_HANDLING` | `1` | recipe `:84` |
| `NCCL_NET_GDR_LEVEL` | **not set** | neither plan nor recipe sets it; on GB10 the GPU memory *is* host unified memory on the same SoC as both NIC domains, so the default already permits GDR. Setting it is tuning ahead of a baseline. |

Why the bare device names and not a prefix: `NCCL_IB_HCA` matches by **prefix**,
and `rocep1s0f0` is not a prefix of `rocep1s0f1`, so this list selects exactly the
two ACTIVE devices and cannot pick up the two DOWN ones on the empty cage. A bare
`roce` would match all four.

#### Keeping the two boxes' copies identical — `bench/24/env-diff.md`

There is no SSH key between the boxes and neither worker may touch the other's
box, so `diff <(ssh …)` is not available. The mechanism is git: `gx10-1` commits
`bench/24/env.sh`, `gx10-2` commits `bench/24/gx10-2/env.sh`, and either worker
or the planning session runs `diff -u bench/24/env.sh bench/24/gx10-2/env.sh`.
**The expected output is exactly one changed line**, `export NODE_RANK=1` →
`export NODE_RANK=0`; every other per-box value is derived from `NODE_RANK`
inside the file so it never shows in the diff.

`gx10-2`'s `ibdev2netdev` output is **not in the repo** — grepping `bench/` and
`docs/results/` for `roce` finds it only for `gx10-1`. What is recorded for
`gx10-2` (`bench/17/pair/netplan-gx10-2.yaml:15-16`) is the same two netdev names
at the same two PCI addresses, `0000:01:00.0` and `0002:01:00.0`, and the
`mlx5_core` RoCE name is derived from that same naming — so the device names must
match. **That is a derivation, not a measurement**, and a diff of two identical
files cannot prove it. So `env.sh` section 7 defines `hexapod_env_check`, which
runs on source and asserts, on whichever box sourced it, that both named RDMA
devices are present and `Up` and that both fabric NICs are at MTU 9000. It only
warns — never exits, because the launcher runs under `set -e`. On this box:

```
$ ( set -eu; . bench/24/env.sh )
env.sh: fabric check OK on gx10-1, NODE_RANK=1
```

The equivalent line from `gx10-2`'s launch log is the proof the diff cannot give,
and belongs under the `gx10-2` heading.

#### Not done, and why

- **The image's NCCL version was not read.** `docker image inspect
  ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2` → *"No such image"* at
  03:09Z; the image is not pulled on this box yet and this part is forbidden to
  pull. Read it after Part B.1 lands the image, with
  `docker run --rm --entrypoint sh <image> -c 'python -c "import
  torch;print(torch.cuda.nccl.version())"'`. The only NCCL on the box is in the
  uv cache from earlier tasks' venvs (2.29.7 and 2.30.7); those are **not** the
  image's and were used only to read NCCL's env-var semantics.
- **Nothing was launched, tested or applied.** No NCCL test, no container, no
  `netplan`, no change to `gx10-2`.
- **`NCCL_IB_MERGE_NICS=1` is unverified here.** Whether the two HCAs actually
  fuse shows up in the first boot's log; `NET/IB : Skipping makeVDevice,
  NCCL_IB_MERGE_NICS=0` is the string that says they did not (probe [14]). Grep
  the Part D log for it.

#### Reconciliation with gx10-2's reference (03:20Z)

The planning session made gx10-2's `bench/24/env.sh` (commit 9e5f2ee) the
reference for both boxes, so the file this box sources is that one, unchanged;
the version this box's agent wrote independently is kept as
`bench/24/gx10-1/env.sh.proposed`. The two were written without sight of each
other and agree on everything that matters: the same two RDMA devices
`rocep1s0f0,roceP2p1s0f0`, `NCCL_IB_MERGE_NICS=1`, `NCCL_IB_GID_INDEX` unset
with `ROCE_VERSION_NUM=2` and `ADDR_FAMILY=AF_INET` selecting the GID by
content, the same port 29521, `NCCL_SOCKET_IFNAME=enp1s0f0np0`, and the same
finding that `NCCL_IB_ADDR_RANGE` takes one prefix, not a list (gx10-2 chose
`/22`, this box `/23`; both cover exactly the two /30s and nothing else on this
box). The reference takes the rank as `source bench/24/env.sh <0|1>`, so the
file is byte-identical on both boxes and the diff is empty; the rank and host
address come from the argument. What the proposed file adds and the reference
lacks is a self-check at source time (both RDMA devices Up, both MTUs 9000,
GID index still unset) — worth folding in later, not now.

Verified on this box, not copied: `ibdev2netdev`'s first Up device is
`rocep1s0f0 ==> enp1s0f0np0`, `ip -br addr` shows it at 192.168.200.1/30, and
`ip route get 192.168.200.2` leaves by it. Sourcing the reference with rank 1
in bash gives `VLLM_HOST_IP=192.168.200.1 HEADLESS=--headless
HEAD_IP=192.168.200.2 MPORT=29521 NCCL_SOCKET_IFNAME=enp1s0f0np0
NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0 GID=unset RANGE=192.168.200.0/22`.

### Part B: the inputs

Raw under `bench/24/gx10-1/`: `image-provenance.txt` (registry query, pull log,
what landed), `hub-filelist.txt`, `hub_filelist.py`, `verify_shards.py`,
`drafter-download.log`, `drafter-verify.txt`, `checkpoint-download.log` (the
Hub attempt and its stop), `checkpoint-filelist.txt`, `fetch-from-gx10-2.sh`,
`route-hub.txt`, `fabric-gx10-1.txt`, `clone-and-patch.txt`,
`derived-launch-rank1.txt`.

Disk before any of it: `/dev/nvme0n1p2  916G  246G  624G  29% /` — one
filesystem, so `/var/tmp` and `/home` share it and no symlink was needed.
MemFree 99 GiB, swap 15 GiB (untouched; see the swap note under B.4).

#### B.1 The image

| | |
|---|---|
| tag | `ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2` |
| expected (brief, and the recipe's README:138) | `sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6` |
| **registry, before the pull** | `sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6` |
| queried with | `docker manifest inspect --verbose` (docker 29.2.1); `skopeo` is not installed on this box; `docker buildx imagetools inspect` (buildx 0.31.1) agreed |
| manifest list or platform manifest? | **neither differs — there is no list.** The tag points straight at a single-platform manifest, `application/vnd.docker.distribution.manifest.v2+json`, `platform arm64/linux`. So the manifest-list digest and the arm64 platform digest are the same value; nothing to record twice. |
| config digest | `sha256:35c6f70ffcba62fd67d7b9d4b4e8300ad177201792ce9cdb1ea18fd449bc23b6` |
| layers | 48, 14,204,567,814 B compressed (13.23 GiB) |
| pull wall | **867 s** (14 min 27 s), 03:10:45Z → 03:25:12Z, `exit=0` |
| **landed (`docker image inspect`)** | RepoDigest `ghcr.io/tonyd2wild/vllm-glm53-flash@sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6` — **matches the registry** · image Id `sha256:35c6f70ffcba62fd67d7b9d4b4e8300ad177201792ce9cdb1ea18fd449bc23b6` · Size 31,233,908,429 B · `arm64/linux` · created 2026-08-28T02:10:48Z |
| disk avail before / after the pull | 666,702,491,648 B → 635,415,584,768 B, a 31,286,906,880 B delta against the image's 31,233,908,429 B |

Same shape as task 17's `bench/17/partD/image-provenance.txt`: registry digest
first with the query recorded, then the pull with its wall time, then what
`docker image inspect` says landed.

#### B.2 The checkpoint — in, over the fabric, verified three ways

Ryan's checkpoint is `drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock`
at revision `80b6d18d77e3020f2384597081d405f19893f101` (last modified 2026-08-31
17:19 UTC), 32 files, **197,881,253,306 B = 184.29 GiB**, now at
`/var/tmp/glm-5.3-flash-nvfp4/`. The recipe's default
`RedHatAI/GLM-5.3-Flash-NVFP4` was **not** substituted at any point; the brief
forbids the switch and it is Ryan's call.

It got here in three stages, and the two dead ends are worth as much as the
result.

**Stage 1 — gated, and stopped.** The repo is `gated: auto`: metadata public,
files not. An anonymous `hf_hub_download` of `config.json` at 03:09Z returned

```
GatedRepoError 401 ... Access to model
drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-43-mtp-l45 is restricted.
You must have access to it and be authenticated to access it. Please log in.
```

— the error names a sibling repo, `-l15-43-mtp-l45`, which is where the gate
actually lives. No token existed on this box then: `~/.cache/huggingface/token`
absent, no `HF_*` in `~/.config/hexapod/*.env`, none in the environment. Ryan
accepted the terms and wrote a read token to `~/.config/hexapod/hf.env` (mode
600, one variable, `HF_TOKEN`), which appeared at 03:26Z. It is read only inside
a subshell — `( set -a; . ~/.config/hexapod/hf.env; set +a; … )` — and is never
echoed, logged or committed; only the path is recorded here.

**Stage 2 — the Hub download, started and then stopped by a change of plan, 42 s
in.** At ~03:28Z Ryan decided that only gx10-2 pulls from the Hub, so the two
boxes do not share the wired uplink. Stopped **by PID** — `kill 3983198` (the
`hf` process), then 3983195 and 3983187, its wrapper; never by pattern. It is
still a measurement, and the only one this box has for the fabric-NAT path out
to the internet under load:

| | |
|---|---|
| 03:27:55Z → 03:28:37Z | 42 s |
| `rx_bytes` on `enp1s0f0np0` | 2,170,057,742 → 4,972,288,076 = **2,802,230,334 B** |
| **rate on the wire** | **66.7 MB/s = 0.53 Gb/s** through gx10-2's NAT — consistent with the drafter's 61.6 MB/s minutes earlier, so gx10-2's uplink is the limit, not the fabric |
| retained on disk | 213,302,847 B (5.1 MB/s) |

The gap between 2.80 GB on the wire and 213 MB on disk is **not explained**.
Eight `hf` workers had in-flight and buffered data for the 20 GB shards that
`SIGTERM` discarded; the xet cache holds only 5.4 MB, so it is not hiding there.
Recorded as it stands rather than reconciled. The partial state — 17 complete
small files and 6 `hf` `.incomplete` shards (128.0 / 63.9 / 9.5 / 7.3 / 2.2 /
2.2 MB) — was **moved to `/var/tmp/glm-5.3-flash-nvfp4.partial-hub/`**, not
deleted and not left in place: those are resumable only by another
`hf download`, and the replacement fetch writes final filenames directly.

**Stage 3 — the fabric pull from gx10-2. This is the number task 19 left open.**
`bench/24/gx10-1/fetch-from-gx10-2.sh`, log in `checkpoint-fabric-fetch.log`.

| | |
|---|---|
| source | `http://192.168.200.2:8099/` — gx10-2's verified copy, `python3 -m http.server`, read-only, fabric address only |
| transport | **`xargs -P4` + `curl 8.5.0`**, `--retry 3 --create-dirs`, **no per-file timeout** |
| why not `aria2c -x8` | **not installed**, and installing it needs sudo, which a worker does not have. The server also answers range requests with 200, not 206, so `-s1` per file is all `aria2c` could have done. |
| window | 04:00:07Z → 04:03:20Z, `exit=0` |
| **wall** | **192.367 s (3.2 min)** |
| bytes | 197,881,253,306 B = 184.29 GiB, all 32 files |
| **aggregate rate** | **1,028.7 MB/s = 8.23 Gb/s** payload |
| on the wire | `rx_bytes` 4,999,961,622 → 204,485,567,471 = 199,485,605,849 B, i.e. **1,037.0 MB/s = 8.30 Gb/s** and **0.81 % framing overhead** |
| 10 s mid-transfer sample @ 04:01:17Z | 737,919,024 B/s = **737.9 MB/s = 5.90 Gb/s** |
| per-stream average | ~257 MB/s across 4 streams |
| df on `/` | avail 635,199,401,984 → 437,317,910,528 B (54 % used) |

**The server does not serialise, and that is worth correcting.** The plan warned
that `python3 -m http.server` would serve one stream at a time and that idle
streams were not a hang. The `ss -tin` sample the script takes 90 s in shows
**all four connections receiving simultaneously** — `lastrcv` 14 / 1 / 23 / 7 ms,
9.5–11.5 GB delivered on each — so Python's `http.server` CLI is running
`ThreadingHTTPServer`, as it has since 3.7. The same sample confirms jumbo
frames are actually in use end to end: `mss:8948 pmtu:9000` on every stream, and
`minrtt` 0.105–0.359 ms. Full socket dump in the log.

8.23 Gb/s is well under the 200 Gb/s the link advertises. Nothing here was
tuned for throughput — this is four TCP streams against a single-process Python
file server — so read it as a floor for the fabric, not a ceiling, and as the
transfer cost of moving a checkpoint between the boxes: **about three and a
quarter minutes for 184 GiB.**

**Verified three ways, 0 bad.**

| pass | source of truth | result |
|---|---|---|
| before a byte moved | gx10-2's `index.txt` (32 rows, `sha256 size name`) vs `checkpoint-filelist.txt`, recorded here from the Hub's API before any download | **0 disagreements** on all 32 names and sizes |
| after the transfer | local `sha256sum` vs `index.txt` | **15 sha256 ok, 17 size-only ok, 0 bad** (the 17 are non-LFS files the Hub publishes no hash for; `index.txt` marks them `-`) |
| independently | local sha256 vs **the Hub's own published LFS hashes**, via `verify_shards.py` | **15 LFS sha256 ok, 0 bad; 17 non-LFS sizes ok, 0 bad; 0 missing** — 184.29 GiB rehashed in 175.4 s (1.13 GB/s), `exit=0` |

The third pass is deliberately not derived from gx10-2's file at all: it asks
the Hub directly, the same checker that verified the drafter. Two boxes, three
independent hash sources, one answer.

**`chat_template_mm.jinja` is in place.** It is not part of the checkpoint and
is not in `index.txt` — it comes from the recipe repo — so it was verified
against the clone rather than against gx10-2: clone copy at commit `050081d`
(file last touched in `53912b4494bb04c71f381e1b0680ae4fa7747ce9`, 2026-08-27)
hashes to `e5762d409477a68783c262719330ee9b72790d124c3cf1baf2398985f2596d95`,
which is the expected value; the copy that landed at
`/var/tmp/glm-5.3-flash-nvfp4/chat_template_mm.jinja` (8,907 B) hashes the same,
and so does the copy gx10-2 serves — three copies, one hash. The checkpoint's
own `chat_template.jinja` (10,644 B) and `chat_template.thinking-off.jinja`
(11,326 B) were **not** overwritten; `cp -n` and a listing before the copy are in
the log. It has to sit there because the launcher serves
`--chat-template /models/glm-5.3-flash-nvfp4/chat_template_mm.jinja`
(`launch-glm53-vllm-tp2-dflash2.sh:98`), a path inside the read-only model
mount, and the checkpoint's own template is text-only — image requests 500
without the multimodal variant (`DEPLOY-REPORT.md:182-194`).

**What `config.json` actually says** (read from the landed file with the uv venv,
never the system interpreter):

| | |
|---|---|
| `architectures` | `['Glm5NextForConditionalGeneration']` |
| `model_type` | `glm5_next` |
| **`quant_method`** | **`compressed-tensors`** |
| `format` | `mixed-precision` |
| `ignore` | 124 entries, all `model.visual.blocks.*` — the vision tower is not quantised |

Two quantisation groups, and the distinction matters more than a single label:

| group | targets | weights | input activations |
|---|---|---|---|
| `group_0` | routed-expert `gate/up/down_proj` in **layers 3–44** | 4-bit float, `tensor_group` | **4-bit float, `tensor_group`** |
| `group_1` | expert `gate/up/down_proj` in **layer 45** (the MTP layer) | 8-bit float, `block` | 8-bit float, `group` |

So **the W4A4 fact holds where the bulk of the weights are** — the routed
experts of layers 3–44 quantise activations to 4 bit, not just weights — while
layer 45 is W8A8 and everything else (attention, KDA, shared experts, router,
embeddings, the whole vision tower) stays BF16. The recipe prices W4A4 against a
W4A16 weight-only build as "a few points lower on hard reasoning" in exchange
for correct, uncorrupted output and a ~2× faster load (`README.md:22`).

**And the guard does not fire.** `quant_method` is `compressed-tensors`, not
`modelopt`, so `_q` at `launch-glm53-vllm-tp2-dflash2.sh:39` comes out
`compressed-tensors`, the `if` at line 40 is false, and the launcher proceeds.
**`ALLOW_MODELOPT` stays absent** — nothing needs overriding and no decision
goes to Ryan here. `bench/24/env.sh:83-87` is right to leave it unset. The
README's claim that the "keys-ablit" family is a ModelOpt build (`README.md:19`,
`:24`) is out of date: this repo, published 2026-08-31, *is* the
compressed-tensors abliteration the README says does not exist yet. gx10-2's
worker reached the same reading independently from its own copy.

The brief's instruction is unchanged by that: the vLLM #54150 corruption warning
does not apply on its face, but if the model corrupts tokens where the recipe
warns, we say so and stop rather than switching checkpoints.

**State of the box after the pull.** `/` at 54 % used, 437,317,910,528 B free.
The transfer left MemFree at 1 GiB with 113 GiB in page cache — exactly the
condition task 04 and task 17 record — and `verify_shards.py`'s
`posix_fadvise(DONTNEED)` walked it back during the hash pass. **Ryan's
`drop_caches` before Part D is what clears the rest, and it waits on both boxes
saying their inputs are in.**

#### B.2 The drafter — done and verified

| | |
|---|---|
| repo | `incoai/GLM-5.3-Flash-DFlash2` (ungated) |
| revision | `bf582e4eacc1810f76656d1811693ff6c6737d2a` |
| destination | `/var/tmp/models/GLM-5.3-Flash-DFlash2/` (the recipe's path) |
| command | `hf download incoai/GLM-5.3-Flash-DFlash2 --local-dir /var/tmp/models/GLM-5.3-Flash-DFlash2 --max-workers 8`, huggingface_hub 1.30.0 in `~/.venvs/hf24` (uv, python 3.12.14 — never the system python) |
| bytes | 2,342,460,697 B on the Hub, 2,342,462,382 B on disk (the extra is `.cache/huggingface` bookkeeping) |
| wall | **38 s**, 03:09:38Z → 03:10:16Z |
| rate | **61.6 MB/s** (2.342 GB / 38 s) |
| interface | `enp1s0f0np0` — the fabric, through gx10-2's NAT. `rx_bytes` on that NIC went 24,121,663 → 2,168,184,220, a **2,144,062,557 B** delta against 2.34 GB of payload, so effectively all of it came over the fabric and none over Wi-Fi. |
| df before / after | avail 669,046,837,248 B → 666,702,536,704 B |
| **verified** | **2 of 2 LFS files sha256-matched** against the Hub, 3 non-LFS size-matched, 0 missing, 0 mismatched (`drafter-verify.txt`) |

`model.safetensors` sha256 `b038e1d9d1e7833fa3880c2c0135ba9b673013f03da1b29fb831931584759dac`.

**The route, which is itself a finding.** `ip route` puts the IPv4 default via
`192.168.200.2 dev enp1s0f0np0 metric 100` — the fabric, NATed by gx10-2 — and
the IPv6 default via Wi-Fi `wlP9s9`. `huggingface.co` publishes real AAAA
records, so *metadata* calls can leave over Wi-Fi; every CDN host that carries
the actual bytes (`cdn-lfs-us-1.hf.co`, `cas-bridge.xethub.hf.co`,
`transfer.xethub.hf.co`) is **IPv4-only** (their AAAA are `::ffff:` mapped
forms), so the payload takes the fabric. The `rx_bytes` delta above confirms it
empirically rather than by inference. Full table in `route-hub.txt`.

#### B.3 The clone and the SM121 patch

| | |
|---|---|
| repo | `https://github.com/tonyd2wild/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark` |
| clone dir | `/home/ryan/Repos/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark` (read-only after clone) |
| **commit** | **`050081dc41ce6edd4d3f15fa19dc3410ba4210e3`**, `main` |
| date | 2026-09-02T13:55:35-04:00 |
| subject | `TP2: adopt KV 6 GiB, add bench_robust.py, document the k and CUDA-graph findings (#16)` |
| source | `docker/sparse_attn_indexer_kpool_sm121.py`, 46,355 B |
| **sha256 (source)** | `8a3ecfb0bab2441dd7417ed00a10d142191496149f88e5fe79fcfaea4b160980` |
| destination | `/home/ryan/patches/sparse_attn_indexer_kpool.py` |
| **sha256 (destination)** | `8a3ecfb0bab2441dd7417ed00a10d142191496149f88e5fe79fcfaea4b160980` — identical |

Without it the engine dies on any decode past ~24K context on GB10
(`launch-glm53-vllm-tp2-dflash2.sh:11-12`), which is exactly what Part E.4's
30k-token prompt exercises.

#### B.4 What the launcher does that has to change for this fabric

Read: `README.md`, `docs/DEPLOY-REPORT.md`,
`docs/DFLASH2-SPECULATIVE-DECODING.md`, `docs/OPEN-PROBLEMS.md`,
`docs/TP2-SPEC-DEPTH-AND-KV-2026-09-02.md`, `launch-glm53-vllm-tp2-dflash2.sh`
(the DFlash2 launcher; `launch-glm53-vllm-tp2.sh` is the same file with the v8
image and MTP-4 instead, `launch-glm53-vllm-tp4.sh` is out of scope),
`probes/bench_c1c6.py`, `cache_flusher.sh`.

The full derived command for both ranks, with every substitution listed line by
line, is in `bench/24/gx10-1/derived-launch-rank1.txt`. The list:

1. **`MODEL_HOST_PATH` must be set explicitly.** The shipped default is
   `/var/tmp/models/GLM-5.3-Flash-NVFP4-redhat`
   (`launch-glm53-vllm-tp2-dflash2.sh:31`), which is *not* the path its own
   README (`README.md:66`) or our brief give. Ours is
   `/var/tmp/glm-5.3-flash-nvfp4`. `bench/24/env.sh:73` already exports it.

2. **The ModelOpt guard is the step to read closely — and on this checkpoint it
   does NOT fire.** Verbatim,
   `launch-glm53-vllm-tp2-dflash2.sh:38-46`:

   ```bash
   if [ -f "$MODEL_HOST_PATH/config.json" ] && [ "${ALLOW_MODELOPT:-0}" != "1" ]; then
     _q=$(python3 -c "import json;print(json.load(open('$MODEL_HOST_PATH/config.json')).get('quantization_config',{}).get('quant_method',''))" 2>/dev/null || echo "")
     if [ "$_q" = "modelopt" ]; then
       echo "REFUSING: $MODEL_HOST_PATH is a ModelOpt build (quant_method=modelopt)." >&2
       echo "  ModelOpt NVFP4 emits intermittent corrupted token IDs (vLLM #54150)." >&2
       echo "  Use RedHatAI/GLM-5.3-Flash-NVFP4, or set ALLOW_MODELOPT=1 to override." >&2
       exit 5
     fi
   fi
   ```

   and its comment, `launch-glm53-vllm-tp2-dflash2.sh:34-37`:

   > Guard: fail loudly if the resolved checkpoint is a ModelOpt build, unless
   > the operator opted in. This is the mismatch that shipped for weeks — the
   > corruption is nearly invisible in English prose and only bites inside
   > tool-call blocks, so it will not announce itself at boot.

   The repo names Ryan's checkpoint *family* as a ModelOpt build: `README.md:19`
   lists "ModelOpt NVFP4 (LibertAIDAI / **keys-ablit**)" with
   `quant_method = modelopt` and 4 / 9 / 8 U+FFFD on a three-pass Hangul probe,
   against 0 / 0 / 0 for RedHatAI; `README.md:24` — "Uncensored (abliterated)
   builds remain available but carry the ModelOpt corruption until a
   compressed-tensors abliteration exists."

   **That is out of date for this repo.** The checkpoint's own `config.json`
   reads `quant_method: compressed-tensors` (read here from the Hub with the uv
   venv, and reached independently by gx10-2's worker from its downloaded copy).
   The anchorstock build, last modified 2026-08-31, *is* the compressed-tensors
   abliteration the README says does not exist. So `_q` comes out
   `compressed-tensors`, not `modelopt`, the `if` at line 40 is false, and the
   launcher proceeds. **`ALLOW_MODELOPT` stays absent** — nothing needs
   overriding, `bench/24/env.sh:83-87` is right to leave it unset, and no
   decision goes to Ryan here. To be re-confirmed from the landed `config.json`
   after the fabric pull rather than trusted from the Hub's copy.

   If it *had* fired, the rule is the brief's: stop and report the launcher's own
   paragraph, quoted above, rather than set the override — the switch is Ryan's.

   Two smaller things about the guard itself: it calls the **host's `python3`**
   at line 39, which this box's rules forbid, so the check is made by hand with
   the uv venv instead; and it is a no-op if `config.json` is absent, so a
   half-downloaded weights directory sails straight past it — which is exactly
   the state `/var/tmp/glm-5.3-flash-nvfp4/` was in an hour ago.

3. **Head address and both host addresses.** `HEAD_IP=192.168.192.2`
   (line 49) → `192.168.200.2`, gx10-2 on the fabric. Rank 0
   `HOST_IP=192.168.192.2` (line 54) → `192.168.200.2`; rank 1
   `HOST_IP=192.168.192.4` (line 55) → `192.168.200.1`, this box. It reaches
   `VLLM_HOST_IP` (line 69).

4. **`NCCL_IB_HCA` must name both virtual NICs.** Line 77 ships
   `-e NCCL_IB_HCA=rocep1s0f0` — one device. `ibdev2netdev` **on this box**
   (not assumed from gx10-2) gives `rocep1s0f0 port 1 ==> enp1s0f0np0 (Up)` and
   `roceP2p1s0f0 port 1 ==> enP2p1s0f0np0 (Up)`, both ACTIVE at 200 Gb/s (4X
   HDR), Ethernet link layer; `rocep1s0f1`/`roceP2p1s0f1` are DOWN. So
   `rocep1s0f0,roceP2p1s0f0`, with `NCCL_IB_MERGE_NICS=1` (line 82 ships `0`).
   Recorded in `fabric-gx10-1.txt`.

5. **`NCCL_IB_GID_INDEX=3` must go.** Line 77 pins it; the `-e` is deleted
   outright rather than given another value, per task 17's drift finding
   (`bench/24/env.sh:43-47`). Each port has a 255-entry GID table here.

6. **`NCCL_IB_ADDR_RANGE` must cover both /30s.** Line 79 ships
   `192.168.192.0/24`, a single /24 that assumes one subnet. Ours is two /30s
   on two NICs: `192.168.200.0/30` and `192.168.201.0/30`. `env.sh:54` uses
   `192.168.200.0/22`, one CIDR spanning both and nothing else in use.

7. **`NCCL_SOCKET_IFNAME` (and GLOO/TP/MN) are correct as shipped** —
   `enp1s0f0np0`, lines 80-81 — but only because our first fabric NIC happens
   to carry the same name. Verified here, not assumed.

8. **MTU.** The recipe says 1500 is fine. Ours is 9000 on both fabric NICs and
   stays: `ping -M do -s 8972` to `192.168.200.2` and `192.168.201.2` both pass
   (0.46 / 0.61 ms). Nothing in NCCL needs telling.

9. **The container must not be torn down before its log is captured.** Line 60
   runs `docker rm -f "$NAME"` *before* anything, and lines 62-63 use
   `-d --restart no` with **no `--rm`** — which already satisfies the brief's
   "run without `--rm`". What is missing is a log to a file: the launcher never
   redirects, so a rank that dies leaves only whatever `docker logs` still
   holds. Part D adds `docker logs -f vllm_glm53 >> bench/24/gx10-1/rank1-docker.log 2>&1 &`
   immediately after the run, from the first line, and the pre-launch
   `docker rm -f` only after any existing log has been saved.

10. **`CACHE_HOST_PATH=/var/tmp/glm53-vllm-cache`** (line 48) is created by the
    launcher (line 59) and mounted at `/cache`, with `HF_HOME=/cache/huggingface`
    and `HF_HUB_OFFLINE=1` (lines 70-71) — so nothing reaches the Hub at boot,
    and the JIT artefacts survive a relaunch. It does not exist here yet; it is
    a `mkdir -p`, no download.

11. **The pre-launch ritual conflicts with the repo's own advice about swap, and
    the repo wins on the evidence.** The brief's Part C.2 has
    `sync; echo 3 | sudo tee /proc/sys/vm/drop_caches` and `sudo swapoff -a`.
    `drop_caches` matches the recipe (`README.md:89`, `DEPLOY-REPORT.md:63`).
    `swapoff -a` does **not**: `README.md:316-318` — "**Swap on with
    `vm.swappiness=0`** — not off. Fully disabled, the worker dies during MoE
    marlin repack with no valve"; `OPEN-PROBLEMS.md:110-112` — "`vm.swappiness=0`
    on every node, and cycle swap (`swapoff -a && swapon -a`) before launching.
    Do **not** disable swap entirely"; `DFLASH2-SPECULATIVE-DECODING.md:161-165`
    says it a third time. This box has 15 GiB of swap enabled now. **Flagged for
    Ryan before Part D**: the recipe's step is a *cycle* (`swapoff -a && swapon -a`)
    plus `vm.swappiness=0`, not a permanent `swapoff`. Both are sudo, so both are
    his. `OPEN-PROBLEMS.md:114` also notes `vm.swappiness=0` does not survive a
    reboot and belongs in `/etc/sysctl.d/`.

12. **`--kv-cache-memory 6442450944` is pinned, and the README says not to
    pin.** Line 95 pins 6 GiB; `README.md:182` says "Let vLLM's profiler size the
    pool. Do not pin `--kv-cache-memory`", and `OPEN-PROBLEMS.md:123-139`
    explains why (`gpu_worker.py:475-495` never subtracts the measured
    activation peak, so `--gpu-memory-utilization` becomes dead and the first
    long prompt has nowhere to put its activations). The pin is the *newer*
    decision — it is the HEAD commit's subject, from
    `TP2-SPEC-DEPTH-AND-KV-2026-09-02.md:12-16`: 6 preemptions under load at
    3 GiB against 0 at 6 GiB, pool 310,292 → 678,661 tokens, "adopted as the
    default". The README section is stale relative to it. **Keep the shipped
    flag** (the brief says shipped flags only) and treat Part E.4's 30k-token
    prompt as the ≥28K validation `OPEN-PROBLEMS.md:139` demands of any pin.

13. **`--enforce-eager` and `k=7` stay.** `num_speculative_tokens` must be
    `block_size - 1 = 7` (`DFLASH2-SPECULATIVE-DECODING.md:52-54`); the
    k=5 inversion above C4 (`TP2-SPEC-DEPTH-AND-KV`) is tuning and out of scope.

14. **`probes/bench_c1c6.py` needs two things said about it.** It runs under
    `python3`, so on this box it runs from the uv venv, not the system
    interpreter. And its own request shape is **not** the brief's Part E.2
    shape: `bench_c1c6.py:31` sends `"temperature": 1.0, "top_p": 0.95` and no
    `chat_template_kwargs`, while Part E.2 asks for temperature 0 and the recipe
    calls temp 0 "+13-21 % free throughput" and `enable_thinking:false` "+8 %
    acceptance" (`README.md:230-235`). The recipe's own published C1-C6 table
    was produced with this harness as-is, so it is the comparable run; the
    temperature-0 numbers Part E.2 wants are a separate measurement, not this
    script.

**The rest of the launcher, unchanged, for the record.**

- **Ports.** `8000` served by rank 0 only; `29521` the torch rendezvous
  master port (lines 50-51, 101). `--network host`, so nothing is published and
  Docker's NAT chains are not involved.
- **Order.** Worker rank 1 first, then rank 0 about 25 s later
  (`launch-...-dflash2.sh:14`, `:20`, `README.md:90-92`).
- **Health.** `http://192.168.200.2:8000/health` — poll that, **never**
  `/v1/models`, which returns 200 from config alone with a dead engine behind
  it (`README.md:99`, `:314`). `until curl -sf http://192.168.200.2:8000/health >/dev/null; do sleep 20; done`.
- **Smoke request** (`README.md:106-109`), with our head:

  ```bash
  curl http://192.168.200.2:8000/v1/chat/completions -H 'Content-Type: application/json' \
    -d '{"model":"glm-5.3-flash","messages":[{"role":"user","content":"2+2=?"}],
         "max_tokens":40,"chat_template_kwargs":{"enable_thinking":false}}'
  ```

- **Bench.** `python3 probes/bench_c1c6.py --url http://192.168.200.2:8000 --rounds 2 --max-tokens 400`
  is the invocation behind the recipe's published table (`README.md:147`);
  other flags are `--levels` (default `1,2,3,4,5,6`) and `--rounds` /
  `--max-tokens` (defaults 3 / 700). Part E.3 asks for ten minutes, not the
  full sweep, so the level list is the knob to cut.
- **Expected boot phases.** ~15 min total, shard load dominating
  (`README.md:98`, `:156`). The 2026-08-26 v7 receipt was `Loading weights took
  610.43 s` + `init engine (profile, create kv cache, warmup model) took 147.74
  s` ≈ 14 min end to end (`DEPLOY-REPORT.md:100-108`). First inference JIT-compiles
  `_prepare_dflash_inputs_kernel` and `mhc_pre_big_fuse_with_norm_tilelang`, so a
  cold C1 reads ~10 tok/s low — measure warm
  (`DFLASH2-SPECULATIVE-DECODING.md:127-129`). Task 17's plan adds ~36 min of JIT
  tuning after any NCCL topology change, which this is; the brief's 60-minute
  watchdog patience covers both.
- **Healthy-boot signatures to look for** (`DFLASH2-SPECULATIVE-DECODING.md:114-121`):
  `Using Eagle3 auxiliary layers from config: (6, 15, 25, 34, 43)`,
  `Warming up spec-decode rejection sampler kernels (vocab=154880, num_spec=7, ...)`,
  and an acceptance ratio near 0.6-0.8 from `/metrics`. **~0.15 means the aux
  capture or the mHC contraction is wrong and it degrades silently.**
  `Available KV cache memory` is logged by rank 0 only but the pool is built from
  the minimum across ranks, so read it on **this** rank too (`README.md:209-211`).
- **The numbers to compare against.** 46.9 tok/s single-stream decode on a code
  prompt, warm, at 74.1 % draft acceptance (420 of 567 drafted); 54-61 tok/s on
  structured output; KV pool 581,040 tokens at 262K in the README's table, and
  678,661 tokens at the 6 GiB pin this commit adopted; C1-C6 aggregate 35.1 /
  41.6 / 40.6 / 47.5 / 56.2 / 47.7 tok/s. Ours will be compared against those and
  against task 03's single-box 27B numbers for scale — all on the **RedHatAI**
  checkpoint, not Ryan's, which is one more reason the checkpoint choice is
  recorded rather than assumed equivalent.

### Part D: the launch wrapper (prepared)

**Nothing has been launched.** Five scripts are in `bench/24/gx10-1/`, plus two
fixed prompts under `bench/24/gx10-1/prompts/`. `bash -n` is clean on all five;
`shellcheck` is not installed on this box and needs sudo, so it was not run.

| script | what it does |
|---|---|
| `launch-rank1.sh` | Part D. Sources `bench/24/env.sh 1`, refuses to start unless every input is there, evaluates the launcher's ModelOpt guard by hand, saves any existing container's log before removing it, runs the exact `docker run`, then starts the log follower and the samplers. `--dry-run` does every check and prints the command, changing nothing. |
| `watch-rank1.sh` | Read-only boot watcher. Tails `rank1-docker.log` and prints, with UTC time, the first occurrence of each boot phase, every distinct error-class line, and a `/health` poll every 20 s. Exits 0 on health 200, 4 if the container is gone, 5 on timeout (default 90 min). |
| `teardown-rank1.sh` | Part F. `docker logs` to a timestamped file **first**, then `docker stop -t 300`, a second capture, `docker rm`, then kills the log follower and both samplers **by recorded PID**, and prints MemFree, swap, the GPU's compute apps and `docker ps -a` after. Not run. |
| `smoke.sh` | Part E.1. The README's `2+2=?` request with `enable_thinking:false`, verbatim, against `http://192.168.200.2:8000`; polls `/health` first, prints the response, the usage block and the wall time. |
| `decode-bench.sh` | Part E.2. Single-stream decode at temperature 0 on `prompts/code.txt` and `prompts/prose.txt`, three runs each, `max_tokens 400`, one discarded warm-up first (the DFlash2 JIT). Per run: tokens/s from the server's `usage` over wall time, and the **delta** across the run of `vllm:spec_decode_num_draft_tokens_total` and `vllm:spec_decode_num_accepted_tokens_total` from `/metrics`, whose ratio is the draft acceptance. Appends `decode-bench-results.csv`, keeps every raw response. |

**What `launch-rank1.sh` refuses on** (exit 3, printing what is wrong):
`config.json` or `chat_template_mm.jinja` missing from
`/var/tmp/glm-5.3-flash-nvfp4`; the drafter dir missing; `~/patches/sparse_attn_indexer_kpool.py`
missing; the image absent from `docker image inspect`; either RDMA device named
in `NCCL_IB_HCA` not `(Up)` in `ibdev2netdev`, or either of their netdevs not at
MTU 9000; `NCCL_IB_GID_INDEX` set; or the rank/addresses from `env.sh` not the
rank-1 ones. The HCA list and the MTU check are derived from `NCCL_IB_HCA`
rather than hardcoded, so `env.sh` stays the only place the fabric is named.

**The ModelOpt guard** (`launch-glm53-vllm-tp2-dflash2.sh:38-46`) is evaluated
with `uv run --no-project python` — never the host `python3`, which line 39
calls — and cross-checked with `jq`; the two must agree or the script refuses.
Both read `quant_method = compressed-tensors` from the landed
`/var/tmp/glm-5.3-flash-nvfp4/config.json`, so the guard does **not** fire, as
B.4 predicted from the Hub's copy. The wrapper deliberately does **not** honour
`ALLOW_MODELOPT`: if a checkpoint ever reads `modelopt` it exits 5 quoting the
launcher's own paragraph and stops, because the override is Ryan's call.

**The command is the derived one, verified twice.** The rendered command is
**token-identical** to the block in `derived-launch-rank1.txt`, and against the
shipped launcher's `docker run` (lines 62-102) the only *structural* difference
is the deleted `-e NCCL_IB_GID_INDEX=3` pair — every other difference is a
variable expanded to its value. Every shipped vLLM flag is kept, in order: no
`--rm`, `-d --restart no`, `--network host --ipc host --shm-size 32g`,
`--headless`, `--node-rank 1`, `--master-addr 192.168.200.2 --master-port 29521`.
What is printed is what is executed — both are rendered from the same argument
array — and it is appended verbatim to `rank1-launch-command.txt` with the UTC
time, the container id to `rank1-container-id.txt`.

**The samplers, and what GB10's `nvidia-smi` will actually report.** Checked on
this box, 2026-09-08: `memory.used`, `memory.total` and `clocks.mem` all return
`[N/A]` (unified memory), so they are not asked for. `power.draw`,
`power.draw.instant`, `utilization.gpu`, `utilization.memory`,
`temperature.gpu` and `clocks.sm` all report, and `-l 1` prints the header once.
Because GPU memory *is* host memory here, a second 1 Hz loop records MemFree,
MemAvailable and SwapFree from `/proc/meminfo` to `rank1-mem.csv`. Three PIDs
are written — `rank1-logs.pid`, `rank1-gpu.pid`, `rank1-mem.pid` — and teardown
kills those and only those.

**The dry run was executed for real.** `docker ps -a` was identical before and
after (the three exited `ros` containers, nothing else), `ls` of
`bench/24/gx10-1/` was unchanged, and `/var/tmp/glm53-vllm-cache` still does not
exist — the `mkdir -p` is skipped in dry-run so it changes nothing. It reported
all pre-flight checks passed and `quant_method='compressed-tensors'`.

**Three things in `derived-launch-rank1.txt` that are wrong or short**, recorded
because the derivation is otherwise exact:

1. Its header says "Ryan's `ALLOW_MODELOPT` decision is still open". It is not
   open: the landed `config.json` reads `compressed-tensors`, the guard does not
   fire, and nothing goes to Ryan. That line was written before the checkpoint
   finished landing and is stale.
2. It does not mention the launcher's `docker rm -f` at line 60, which removes a
   pre-existing container **before** anything reads its log. That is exactly the
   brief's tonight's-lesson failure, so the wrapper saves
   `rank1-docker.<UTC>.prev.log` first and only then removes.
3. It hardcodes the `-e` values rather than taking them from `env.sh`. If the
   second attempt raises `NCCL_DEBUG` to `INFO`, the derivation would silently
   drift from the environment; the wrapper builds every `-e` from the sourced
   `env.sh`, so there is one source of truth. (Also minor: it records the
   container id with a second `docker inspect`; `docker run -d` already prints
   it.)

### Part D: attempt 1 (2026-09-08 05:02-05:45Z) — livelock in the JIT/autotune phase after the marlin repack

Rank 1 launched on this box at **05:02:19Z**; rank 0 joined from gx10-2 at
05:07:38Z; the container wrote its last line at **05:16:39Z** and never wrote
another; both boxes livelocked (kernel answering pings, SSH dead at the banner
exchange) and Ryan hard-powered gx10-2 and then this box. Nothing was served.

Raw, all in `bench/24/gx10-1/`: `rank1-launch-command.txt` (the command
verbatim), `rank1-container-id.txt`, `rank1-docker.log` = 
`rank1-docker.exit255.log` (63 lines, byte-identical — `06-container-inspect.txt`
[5]), `rank1-mem.csv`, `rank1-gpu.csv`, `03-rdma-counters.txt`,
`04-prev-boot-kernel.txt`, `05-prev-boot-journal.txt`, `06-container-inspect.txt`,
`07-sampler-table.md`, `08-rdma-traffic.md`. The container `vllm_glm53`
`7b509d097c90` is left exited exactly as the reboot left it; nothing was run,
removed or restarted in it.

#### The timeline

MemFree/MemAvailable are read out of `rank1-mem.csv` at the same second as the
event. `[K]` = kernel journal (`04-prev-boot-kernel.txt`), `[J]` = user journal
(`05-prev-boot-journal.txt`), otherwise `rank1-docker.log`.

| UTC | +elapsed | what | MemFree | MemAvail |
|---|---|---|---|---|
| 05:02:19 | 0:00 | `docker run` returns, container `7b509d097c90` up | 112.10 GiB | 112.08 GiB |
| 05:02:39 | 0:20 | arch resolved `Glm5NextForConditionalGeneration`, max model len 262144 | 109.72 | 111.13 |
| 05:02:55 | 0:36 | worker pid 332: `world_size=2 rank=1`, waiting on `192.168.200.2:29521` | 108.61 | 110.05 |
| 05:07:08 | 4:49 | **[J] Ryan: `sudo sysctl vm.swappiness=0`** | 108.89 | 110.31 |
| 05:07:38 | 5:19 | rank 0 joins; SymmMem/MNNVL unavailable (expected on 12.1) | 107.18 | 108.61 |
| 05:07:40 | 5:21 | `Loading model from scratch...`, MARLIN NvFp4 MoE backend chosen | 103.15 | 104.60 |
| 05:07:41-44 | 5:22-5:25 | **89.4 GiB disappears in four seconds** — the model's device reservation, before a shard is read | 103.15 → **13.74** | 104.60 → **14.82** |
| 05:07:44 | 5:25 | `Checkpoint size: 184.26 GiB. Available RAM: 14.82 GiB` — vLLM's own number, equal to host MemAvailable to two decimals | 13.74 | 14.82 |
| 05:08:00 | 5:41 | [`03-rdma-counters.txt`] both HCAs ~0 (348/332 units and 0/0) | 2.61 | 8.27 |
| 05:10:47 | 8:28 | **`Loading weights took 183.50 seconds`**; marlin FP4 weight-only repack | 6.65 | 15.23 |
| 05:10:57 | 8:38 | RDMA snapshot: still 348/332 and 0/0 | 11.59 | 12.91 |
| 05:11:17 | 8:58 | drafter loaded (3.15 s); **`Model loading took 90.77 GiB and 218.0 s`** | 7.67 | 10.65 |
| 05:13:53 | 11:34 | torch threads 20 → 1 | 10.13 | 13.13 |
| 05:13:54 | 11:35 | **encoder cache budget 32,242 tokens, profiled with 1 video item of max feature size** | 9.75 | 12.78 |
| 05:13:56 | 11:37 | **[K] first `NVRM: ... Out of memory [NV_ERR_NO_MEMORY] ... _memdescAllocInternal @ mem_desc.c:1359`** (15 in that second) | **4.62** | 7.81 |
| 05:14:19 | 12:00 | GPU peak: **54.37 W**, 96 % util, 2496 MHz, 62 °C — the only real compute of the whole run (96 % util held 05:14:09-05:14:23, 17 samples) | 4.69 | 5.49 |
| 05:14:23-29 | 12:04-12:10 | TileLang compiles `mhc_pre_big_fuse_with_norm_tilelang` (5 s) and `mhc_post_tilelang` (1 s) | 4.45 | 5.62 |
| 05:14:35 | 12:16 | **MemAvailable first below 5 GiB** | 5.38 | 4.84 |
| 05:16:10 | 13:51 | **MemAvailable first below 2 GiB** | 2.39 | 1.95 |
| 05:16:27 | 14:08 | **`Initial free memory 106.56 GiB, reserved 6.0 GiB memory for KV Cache ... skipped memory profiling`** | **3.90** | **3.54** |
| 05:16:28 | 14:09 | [K] **last** NVRM `NV_ERR_NO_MEMORY` (157 in total, all between 05:13:56 and here) | 2.77 | 2.45 |
| 05:16:31 | 14:12 | spec-decode rejection sampler warm-up (vocab 154880, num_spec 7) | 2.48 | 2.00 |
| 05:16:34 | 14:15 | `ll_bf16` router GEMM warm-up, shapes ((4096, 288),) | 2.67 | 2.13 |
| 05:16:39 | 14:20 | **`flashinfer.jit: [Autotuner]: Autotuning process starts ...` — the last line the container ever wrote** | **2.64** | **2.09** |
| 05:16:41 | 14:22 | RDMA snapshot (2.71e9 / 2.73e9 units); **MemAvailable first below 1 GiB** | 1.54 | **0.98** |
| 05:16:49 | 14:30 | last dense second of the mem sampler | 1.12 | 0.60 |
| 05:17:16 | 14:57 | **[J] last user-space journal line of the boot** — a cron PAM session that never closes | — | — |
| 05:17:26 | 15:07 | **minimum MemAvailable of the run: 41,200 kB = 0.04 GiB** | **0.66** | **0.04** |
| 05:18:06 | 15:47 | [J] journald begins `Under memory pressure, flushing caches`, every 10-17 s, 84 times, unbroken to the end | — | — |
| 05:32:38 | 30:19 | mem sampler gets one line after a **15 m 12 s** gap | 0.68 | 0.06 |
| 05:36:50 | 34:31 | mem sampler's last line ever | 0.68 | 0.06 |
| 05:41:09-51 | 38:50-39:32 | [K] four `mlx5_core ... Link down` — gx10-2 being hard-powered, seen from this side | — | — |
| 05:42:35 | 40:16 | last GPU sample (12.69 W, 0 % util — idle for the previous 26 min) | — | — |
| 05:43:32 | 41:13 | [J] last journal line of the boot; Ryan hard-powers this box | — | — |
| 05:44:57 | — | boot 0 starts | — | — |
| 05:45:01 | — | dockerd marks `vllm_glm53` exited 255, `OOMKilled=false` | — | — |

The compact sampler view (full 30 s table, gap analysis and GPU power in
`bench/24/gx10-1/07-sampler-table.md`):

| UTC | MemFree GiB | MemAvail GiB | swap used | GPU W | GPU util % | phase |
|---|---|---|---|---|---|---|
| 05:02:19 | 112.10 | 112.08 | 0 | 12.3 | 2 | launch |
| 05:07:19 | 108.40 | 109.82 | 0 | 11.9 | 2 | rank 0 joins, load begins |
| 05:07:49 | **5.86** | **12.39** | 0 | 13.2 | 2 | model reservation done |
| 05:08:49 | 3.52 | 12.12 | 0 | 13.3 | 1 | reading shards |
| 05:10:19 | 10.48 | 15.44 | 0 | 12.2 | 0 | weights loaded, marlin repack |
| 05:11:19 | 9.29 | 12.28 | 0 | 12.4 | 0 | drafter in, 90.77 GiB resident |
| 05:13:49 | 10.15 | 13.15 | 0 | 11.3 | 0 | encoder profile starts, first NVRM OOM |
| 05:14:19 | 4.69 | 5.49 | 0 | **54.4** | **96** | TileLang JIT |
| 05:15:19 | 3.24 | 2.67 | 0 | 12.2 | 0 | |
| 05:16:19 | 3.58 | 3.22 | 0 | 12.1 | 0 | KV reservation, warm-ups, **autotuner starts** |
| 05:16:49 | 1.12 | 0.60 | 0 | 12.8 | 3 | |
| 05:17:19 | 0.66 | 0.04 | 0 | 12.5 | 0 | **the floor** |
| 05:32:38 | 0.68 | 0.06 | 0 | 12.7 | 0 | after a 15 m 12 s sampler gap |
| 05:36:50 | 0.68 | 0.06 | 0 | 12.9 | 0 | last mem sample |
| 05:42:35 | — | — | — | 12.7 | 0 | last GPU sample |

**The samplers are themselves the instrument.** Both loops sleep 1 s and neither
was killed; they stopped because the box stopped scheduling them. The mem loop
produced 869 of 2072 seconds (41.9 %) and the GPU loop 919 of 2417 (38.0 %).
Largest gaps: **mem 15 m 12 s (05:17:26Z → 05:32:38Z)**, then 4 m 12 s; **GPU
1 m 22 s (05:26:09Z → 05:27:32Z)**, with 48 gaps over 2 s. Before 05:16:49Z the
mem loop had missed exactly five single seconds in fourteen minutes. That is the
livelock, measured from inside it: a `cat /proc/meminfo` could not be scheduled
for a quarter of an hour, while the GPU sat at 12.7 W and 0 % — the box was not
computing, it was in reclaim.

#### The kernel's verdict: not the OOM killer, the NVIDIA driver

`04-prev-boot-kernel.txt`. Over the **entire** previous boot (two days,
2182 kernel lines) there is **no** `Out of memory: Killed process`, **no** hung
task, **no** `blocked for more than`, **no** page allocation failure, **no** RCU
stall, **no** Xid, and no `systemd-oomd` (not installed — `05-prev-boot-journal.txt`
[6]). Nothing was ever killed. The only kernel complaint in the whole boot is:

```
NVRM: nvCheckOkFailedNoLog: Check failed: Out of memory [NV_ERR_NO_MEMORY] (0x00000051)
      returned from _memdescAllocInternal(pMemDesc) @ mem_desc.c:1359
```

**157 times, all between 05:13:56Z and 05:16:28Z** — 15 in 05:13, 60 in 05:14,
82 in 05:16. That is character-for-character the signature
`docs/GB10-KV-MEMORY-LADDER.md:29-30` names as the GB10 unified-memory failure.
The first one is 2 s after the encoder cache profile begins; the last one is 1 s
after the KV reservation line. After 05:16:28Z the driver stops complaining and
the box stops responding, which is consistent with the allocation no longer
failing fast but blocking in direct reclaim.

The container's own record is silence: 63 lines, nothing after 05:16:39Z, no
traceback, no signal, no NCCL abort, and the log captured live at 05:16Z is
byte-identical (sha256 `7c40118f8f3957a1...`, `06-container-inspect.txt` [5]) to the one
captured from the exited container at 05:49Z. `docker inspect` says
`OOMKilled: false`, `Error: ""`, `ExitCode: 255`, `FinishedAt`
**05:45:01.213881584Z** — four seconds *after* the kernel of boot 0 came up at
05:44:57Z. So exit 255 is dockerd restarting after the hard power-off and
reaping a container whose shim was gone with the power; it is not a signal, not
the OOM killer, and not the process exiting. `--restart no` held: `RestartCount`
0. And there was no cgroup limit to hit: `Memory 0, MemorySwap 0,
MemoryReservation 0, MemorySwappiness null, OomKillDisable null, PidsLimit 0`
(`06-container-inspect.txt` [2]) — the container was entitled to the whole box,
with `--ulimit memlock=-1:-1` and `CAP_IPC_LOCK` making what it pinned
unevictable.

#### Swap: correctly configured, and it did nothing

**Correction to `02-part-c2-ritual.txt`.** That file was captured at 05:02:18Z
and reports `/proc/sys/vm/swappiness` = 60 with no `sysctl` in the sudo journal.
Both were true at that instant. The journal of the previous boot shows Ryan ran

```
2026-09-08T05:07:08+00:00 gx10-1 sudo[4072922]: ryan : ... COMMAND=/usr/sbin/sysctl vm.swappiness=0
```

— 4 min 50 s after the snapshot, but **6 min 48 s before the first NVRM failure
and 9 min 19 s before the memory ran out**. So `vm.swappiness=0` *was* in force
for the whole of the phase that failed. Full evidence in
`05-prev-boot-journal.txt` [5].

The state at failure was therefore exactly what the recipe asks for:
`README.md:316-318` — "**Swap on with `vm.swappiness=0`** — not off. Fully
disabled, the worker dies during MoE marlin repack with no valve; at default
swappiness the kernel pages vLLM out mid-load and triggers a UVM driver livelock
that freezes the shard loader" — and `README.md:217-218`, "on these 121 GiB
unified-memory nodes, `vm.swappiness=0` is mandatory and **does not survive a
reboot**". Ryan's `swapoff -a` at 04:59:43Z followed by `swapon -a` at 04:59:45Z
left swap **on** (16.00 GiB, `/swap.img`, prio −2), and the `sysctl` at 05:07:08Z
set swappiness to 0. Both halves of the recipe's rule were met. (The task brief's
Part C.2 asks for `swapoff -a`; the recipe's README asks for swap *on* at
swappiness 0. Ryan followed the README. Worth fixing in the brief.)

And it made no difference: `SwapFree` in `rank1-mem.csv` reads **16,777,212 kB at
05:02:19Z and 16,777,212 kB at the last sample at 05:36:50Z** — not one page was
ever swapped. Say it plainly: **with MemAvailable down to 41 MB and 16 GiB of
swap sitting completely untouched, swap did not act as the valve the recipe
expects.** The docs support one reason and only one: `swappiness=0` instructs the
kernel not to reclaim anonymous pages until the file LRU is exhausted, which is
the whole point of the setting here (it is what stops the UVM livelock the README
describes during shard load), so the valve is closed by design. A second reason
is visible in `06-container-inspect.txt` but is not stated in the recipe, so it
is offered as hypothesis only: the container ran with `--ulimit memlock=-1:-1`
and `CAP_IPC_LOCK`, and the 90.77 GiB the driver holds is device memory mapped
through `_memdescAllocInternal`, which the ladder doc describes as needing
"*truly free* pages (MemFree), not 'available' ones"
(`GB10-KV-MEMORY-LADDER.md:25-28`) — memory of that kind is not swap-eligible, so
even swappiness 60 would have had little of the right sort to page out. We did
not measure `Unevictable`/`Mlocked`, and a second attempt should add them to the
sampler.

#### The memory arithmetic

`MemTotal` on this box is 127,535,208 kB = **121.63 GiB**; swap 16.00 GiB.

| | GiB | source |
|---|---|---|
| MemTotal | 121.63 | `/proc/meminfo` |
| free at launch (05:02:19Z) | 112.10 free / 112.08 avail | `rank1-mem.csv` |
| ⇒ base OS + `gnome-remote-desktop` (433-449 MiB on the GPU) | ~9.5 | difference |
| model reservation, taken in 4 s at 05:07:41-44 | **89.4** | `rank1-mem.csv` |
| `Model loading took 90.77 GiB` | 90.77 | `rank1-docker.log` 05:11:17 |
| left after the model, per vLLM itself | **14.82** | `Available RAM: 14.82 GiB`, 05:07:44 — and MemAvailable at that same second is 14.82 |
| encoder cache profile (32,242-token budget, 1 video item) | ~5.1 in 2 s | MemFree 9.75 → 4.62 at 05:13:54-56 |
| headroom when the KV line printed (05:16:27Z) | **3.90 free / 3.54 avail** | `rank1-mem.csv` |
| KV asked for at that moment | **6.00** | `--kv-cache-memory 6442450944` |
| headroom at the last log line (05:16:39Z) | **2.64 free / 2.09 avail** | `rank1-mem.csv` |
| headroom 10 s later | 1.12 free / 0.60 avail | 05:16:49Z |
| floor | **0.66 free / 0.04 avail** | 05:17:26Z |

The centre of it is one line. At **05:16:27Z the worker announced "Initial free
memory 106.56 GiB"**. At that same second the host had **3.90 GiB free and
3.54 GiB available** — the worker was wrong by a factor of 27, and it then
"reserved 6.0 GiB memory for KV Cache ... and skipped memory profiling" out of a
pool that did not contain 6 GiB. This is not a surprise: it is the exact trap the
recipe documents at `docs/GB10-KV-MEMORY-LADDER.md:32-36` —

> A compounding trap: since vLLM PR #35356, integrated-GPU "free memory" is
> `psutil.virtual_memory().available` — which **includes reclaimable page cache**.
> So vLLM reports ~109 GiB free and suggests KV sizes the driver then can't
> deliver.

Their number was ~109 GiB; ours was 106.56 GiB. About 3.2 GiB of the 6 GiB ask
went in (MemFree 3.90 → 0.66 over the next 59 s); the other ~2.8 GiB never
existed, and the box spent the next 26 minutes in reclaim looking for it. What
was left for the flashinfer autotuner and the DFlash2 JIT that were supposed to
run next was **2.09 GiB of MemAvailable, falling**.

#### The fabric was fine

`08-rdma-traffic.md`. `port_rcv_data`/`port_xmit_data` are in **4-byte words**
per the IBTA `PortCounters` definition, and this box's own first snapshot proves
it: 348 units / 16 packets is 87.0 bytes per packet at ×4 and an impossible
21.75 bytes per packet if the unit were bytes. Between 05:10:57Z and 05:16:41Z
(344 s):

| HCA | rcv | xmit |
|---|---|---|
| `rocep1s0f0` (192.168.200.1) | 2,709,733,176 units = **10.09 GiB** (10.84 GB) | 2,709,137,279 units = **10.09 GiB** (10.84 GB) |
| `roceP2p1s0f0` (192.168.201.1) | 2,733,135,620 units = **10.18 GiB** (10.93 GB) | 2,708,575,434 units = **10.09 GiB** (10.83 GB) |
| both | 20.28 GiB (21.77 GB) | 20.18 GiB (21.67 GB) |

**Both HCAs carried traffic, and carried it evenly** — 0.86 % apart on receive,
0.02 % apart on transmit. Two rails within 1 % of each other is NCCL striping one
connection across a merged virtual device, so `NCCL_IB_MERGE_NICS=1` took effect
and the dual-HCA fabric with `NCCL_IB_GID_INDEX` left unset worked. About
126 MB/s aggregate across both rails and both directions — collectives, not bulk,
and nowhere near the link.

`NET/IB : Skipping makeVDevice, NCCL_IB_MERGE_NICS=0` does **not** appear in the
log. Be careful with that: the string is real (it is in the shipped
`libnccl.so.2`), but it is an INFO-level message and we launched at
`NCCL_DEBUG=WARN` — the log contains *no* NCCL output at all, not one `NET/IB`,
`Ring` or `Channel` line. Its absence is consistent with merging and proves
nothing; the counter symmetry is the proof. If attempt 2 wants the line as well
it costs `NCCL_DEBUG=INFO` + `NCCL_DEBUG_SUBSYS=INIT,NET` for the first boot.

#### What was supposed to happen next

`flashinfer.jit: [Autotuner]: Autotuning process starts ...` at 05:16:39Z is the
last line. The recipe says two more things were due.

`docs/DFLASH2-SPECULATIVE-DECODING.md:127-129`:

> - First inference JIT-compiles `_prepare_dflash_inputs_kernel` and
>   `mhc_pre_big_fuse_with_norm_tilelang`; a cold C1 measurement reads ~10 tok/s
>   low. Measure warm.

(`mhc_pre_big_fuse_with_norm_tilelang` we did get, at 05:14:23-28, five seconds;
`_prepare_dflash_inputs_kernel` we never reached.) And
`docs/DFLASH2-SPECULATIVE-DECODING.md:114-121` lists the healthy runtime
signatures — `Using Eagle3 auxiliary layers from config: (6, 15, 25, 34, 43)`
(we got that at 05:11:14) and `Warming up spec-decode rejection sampler kernels
(vocab=154880, num_spec=7, ...)` (05:16:31). Both present. The boot was on the
documented path right up to the KV reservation.

`docs/DEPLOY-REPORT.md:100-108` is what the next few lines should have been:

> ```text
> Loading weights took 610.43 seconds
> Available KV cache memory: 7.19 GiB
> GPU KV cache size: 603,144 tokens
> Maximum concurrency for 262,144 tokens per request: 2.30x
> init engine (profile, create kv cache, warmup model) took 147.74 s
> Application startup complete.
> ```
>
> End-to-end boot: ~14 minutes (10 min weights over NVMe/NFS + ~2.5 min warmup JIT).

We were 14 min 20 s in with the weights loaded in 183.50 s (their 610.43 s over
NFS; ours off local NVMe), so we were ahead of their schedule and about
2.5 minutes from `Application startup complete`. Nothing about the fabric, the
GID choice, the checkpoint, the SM121 patch or the drafter had gone wrong.

#### The hard reset and the aftermath

Both boxes livelocked — kernel answering ICMP, `sshd` never getting far enough to
finish a banner exchange. Ryan hard-powered gx10-2 first (visible from here as
the four `mlx5_core ... Link down` lines at 05:41:09-05:41:51Z, 25 minutes after
this box had already stopped scheduling userspace: an effect, not a cause), then
this box. The previous boot's journal ends at 05:43:32Z on its 84th
`Under memory pressure, flushing caches`; boot 0 begins 05:44:57Z.

After the reboot the five enabled robot user units auto-started under linger
(tier-a and tier-b running, tts in start-pre, stt and brain queued). Ryan's word
"shut down the robot services for today" still stood, so the orchestrator stopped
all five again from **05:50:00Z**; on his further word at 05:57:09Z ("down for
now, we're going to focus on GLM") they were `disable --now`d so a reboot keeps
them off. Recorded in `bench/24/gx10-1/01-part-a-stop.txt`. MemFree after:
117,545,316 kB, MemAvailable 120,593,816 kB, GPU holding only
`gnome-remote-desktop` at 433 MiB. **Nothing of the bench came back up**, and the
exited container is untouched.

#### The one change for attempt 2

**Lower `--kv-cache-memory` from `6442450944` (6.00 GiB) to `3221225472`
(3.00 GiB), and change nothing else.** The recipe contradicts itself on this
number and we inherited the wrong side of it: the shipped launcher hardcodes
6 GiB at `launch-glm53-vllm-tp2-dflash2.sh:95`, while its own DFlash2 document
says "Shipping pin is **3221225472** (310,292-token pool) for headroom under
load" (`docs/DFLASH2-SPECULATIVE-DECODING.md:133`) and the only zero-failure
benchmark in the repo, the C1-C6 sweep, was run at `--kv-cache-memory
3221225472` (`docs/BENCH-C1-C6-DFLASH2.md:4`, `:39-44`: "on GB10 the binding
constraint is free-memory headroom, not the pool"). The ladder puts 6 GiB
squarely inside the fatal band — 4.14 GiB "**WORKS — every time (3/3)**",
5.5 GiB "allocated on head, worker died (NVRM OOM)", 6.5 GiB "died — NVRM OOM on
head" (`docs/GB10-KV-MEMORY-LADDER.md:10-13`) — and its mechanism is exactly what
we measured: the driver "**fails fast instead of reclaiming clean page cache** —
it needs the request covered by *truly free* pages (MemFree)", with their own
live sampling showing "MemFree oscillating at **0.7-4.4 GiB** through shard load"
(`:25-28`), against our 3.90 GiB free when the 6 GiB ask went in. **Expected
effect: 3.0 GiB.** The request at the failure point becomes 3.00 GiB against the
3.90 GiB of MemFree we actually measured at 05:16:27Z — it fits, where 6.00 GiB
had a 2.1 GiB deficit — and it leaves the flashinfer autotuner and the DFlash2
first-inference JIT roughly 0.9 GiB of free pages plus whatever reclaim yields,
instead of the 2.09 GiB-and-falling they were handed before the box wedged.
**What would prove it:** the worker prints `reserved 3.0 GiB memory for KV Cache`
(its "Initial free memory ~106 GiB" will still be wrong, and should still be
ignored); `journalctl -b -k | grep NV_ERR_NO_MEMORY` shows no new failures after
the encoder-profile burst; `rank1-mem.csv` keeps MemFree above ~0.5 GiB with no
sampler gap over 2 s; and the log gets past the autotuner to
`init engine (profile, create kv cache, warmup model) took ...` and
`Application startup complete` within the ~2.5 min `docs/DEPLOY-REPORT.md:104-108`
budgets. Deliberately **not** changed: the GID and fabric settings, which the RDMA
counters prove worked; swappiness, which was already 0 at the failure and whose
valve is closed on purpose; and `--max-model-len`, `--gpu-memory-utilization` and
`--max-num-batched-tokens`, which `docs/OPEN-PROBLEMS.md:128-131` shows are dead
letters while `--kv-cache-memory` is pinned ("`--gpu-memory-utilization` is
ignored entirely"). The 433 MiB desktop session is a tenth of the shortfall and
not worth the change budget. If 3 GiB still wedges at the autotuner, the next
single change is to unpin `--kv-cache-memory` entirely and let the profiler size
it (`README.md:182`) — but that is a bigger step, it re-arms the inflated
psutil reading, and it is not this attempt's change.

**Attempt 2 is a later session with Ryan present.** Nothing above has been
applied; `bench/24/gx10-1/launch-rank1.sh` still renders the 6 GiB command, and
the change must be made in `bench/24/env.sh`/the wrapper on **both** boxes
together, since a KV pin mismatch between ranks is its own failure mode
(`README.md:209-211`: the pool is built from the minimum across ranks).

### Part D: attempt 2 (2026-09-08 06:12-06:50Z) — rank 1 cleared the autotune; the head starved

Rank 1 launched on this box at **06:12:07Z**, met rank 0 at 06:14:01Z, loaded the
weights, allocated the 4.14 GiB KV pool, **finished the FlashInfer autotuner**,
compiled the last TileLang kernel and went idle-ready at **06:25:02Z** — twelve
minutes 55 seconds, with 2.6-3.1 GiB free and the samplers never missing a beat.
It then sat healthy for **twenty-five minutes** waiting on a head that never came
back. `/health` on `192.168.200.2:8000` was polled from 06:13Z to 06:48Z and never
answered. Ryan hard-powered gx10-2 at about 06:49Z; this box was torn down
cleanly at 06:50:05-06:50:20Z and never needed a power button. **Nothing was
served. This is the second failure, and the bench stops here** — two failures is
the recipe's own limit (`docs/tasks/24-glm-pair-bench.md`, "Attempt 2": "If
attempt 2 fails, stop").

Raw, all in `bench/24/gx10-1/`: `rank1-launch-command.txt`,
`rank1-container-id.txt` (`vllm_glm53` `d87428314362`), `launch-rank1.attempt2.out`,
`rank1-docker.log` (83 lines; `rank1-docker.attempt2-final.20260908T065005Z.log`
and `rank1-docker.20260908T065005Z.teardown.log` are the teardown copies),
`rank1-mem.csv`, `rank1-gpu.csv`, `watchdog.60s.csv`, `watchdog.csv`,
`watchdog.out`, `watchdog.STOPPED`, `02-part-c2-ritual.txt` (attempt-2 block),
`09-attempt2-sampler-table.md`, `10-attempt2-kernel.txt`,
`mk-sampler-table-attempt2.py`. Attempt 1's files are the `*.attempt1.*` ones and
were not touched.

#### The one change, and how it was verified

The addendum asked for exactly one change: `--kv-cache-memory 6442450944` →
`4445864591` (6.00 → 4.14 GiB), the ladder's 3-of-3 value. **The rendered command
proves it was the only change.** `bench/24/gx10-1/launch-rank1.sh` writes the
verbatim `docker run` to `rank1-launch-command.txt` at every launch, so attempt 1
and attempt 2 can be diffed line for line:

```
$ diff bench/24/gx10-1/rank1-launch-command.attempt1.txt \
       bench/24/gx10-1/rank1-launch-command.txt
1c1
< # ==== 2026-09-08T05:02:19Z  gx10-1 rank 1  (launch-rank1.sh) ====
---
> # ==== 2026-09-08T06:12:07Z  gx10-1 rank 1  (launch-rank1.sh) ====
58c58
<   --kv-cache-memory 6442450944 \
---
>   --kv-cache-memory 4445864591 \
```

Two lines: the timestamp header and the pin. Same image
(`ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2`), same checkpoint, same
drafter, same SM121 patch mount, same 23 NCCL/fabric environment variables, same
`--max-model-len 262144`, same `--enforce-eager`, same order of launch.

**A failure that was caught before launch, recorded because failures are results.**
The first attempt at making the change, commit `77f0a9c` (06:07:28Z), put the
`HEXAPOD:` citation as a `#` comment **inside** the argument list — inside the
bash array in `bench/24/gx10-1/launch-rank1.sh`, and inside the
backslash-continued `docker run` in `bench/24/launch-pair-hexapod.sh`:

```
-    --max-num-seqs 6 ... --kv-cache-memory 6442450944 \
+    # HEXAPOD: attempt 2 (2026-09-08): --kv-cache-memory 6442450944 -> 4445864591 ...
+    --max-num-seqs 6 ... --kv-cache-memory 4445864591 \
```

In a bash array a comment line is legal and harmless; in a backslash-continued
command it is not — the `#` ends the command there and everything after it
becomes separate shell words, so the pair launcher would have run a `docker run`
truncated at `--max-model-len` and then tried to execute the rest. gx10-2's
session caught it and fixed the pair launcher in **`53aca70`**, moving the
citation above the `docker run` "where it cannot break a continuation line";
gx10-1 followed with **`1f54032`** (06:10:21Z), moving the citation above the
array for the same shape even though the array form was already safe, and
re-verified by dry run that `--kv-cache-memory 4445864591` was present and
`6442450944` absent before anything was created. The launcher on this box today
carries the citation at `bench/24/launch-pair-hexapod.sh:62-79`, above the
command, with the pin itself on `:124`.

#### The timeline

MemFree/MemAvailable are read out of `rank1-mem.csv` at the same second as the
event. `[K]` = kernel journal (`10-attempt2-kernel.txt`), `[W]` = `watchdog.out`,
otherwise `rank1-docker.log`. (The sampler's first line is 06:12:08Z, one second
after `docker run` returned.)

| UTC | +elapsed | what | MemFree | MemAvail |
|---|---|---|---|---|
| 06:10:00-06:10:34 | −2:07 | [J] Ryan's ritual: `drop_caches`, `swapoff -a`, `swapon -a`, `sysctl vm.swappiness=0` — `free -g` then reads 115 free, swap 0 used, swappiness **0** (`02-part-c2-ritual.txt`) | 115.46 | 115.06 |
| 06:12:05 | −0:02 | [W] watchdog armed, **pid 48159**, 60 s hold | — | — |
| 06:12:07 | 0:00 | `docker run` returns, container `d87428314362` up | 115.40 | 115.04 |
| 06:12:24 | 0:17 | arch resolved `Glm5NextForConditionalGeneration`, max model len 262144 | 112.29 | 113.24 |
| 06:12:32 | 0:25 | `DFlash2DraftModel` resolved; **enforce-eager set, torch.compile and CUDAGraphs disabled**; headless multiproc executor, head `192.168.200.2:29521` | 112.39 | 113.40 |
| 06:12:39 | 0:32 | worker pid 331: `world_size=2 rank=1`, waiting on `192.168.200.2:29521` | 111.55 | 112.57 |
| 06:14:00 | 1:53 | SymmMem/MNNVL unavailable (expected on 12.1) | 108.64 | 109.68 |
| 06:14:01 | 1:54 | **the ranks meet — 1 m 54 s, against attempt 1's 5 m 21 s**; TP rank 1 assigned; MARLIN NvFp4 MoE and FLASHINFER_MLA_SPARSE_SM90 chosen; `Loading model from scratch...` | 105.58 | 106.64 |
| 06:14:01-05 | 1:54-1:58 | **90.8 GiB disappears in four seconds** — the model's device reservation, before a shard is read (attempt 1: 89.4 GiB in the same four seconds) | 105.58 → **14.76** | 106.64 → **16.88** |
| 06:14:05 | 1:58 | `Checkpoint size: 184.26 GiB. Available RAM: 17.68 GiB`; auto-prefetch disabled (EXT4, not a network FS) | 14.76 | 16.88 |
| 06:15:12 | 3:05 | **minimum MemFree of the run: 696,148 kB = 0.66 GiB** — mid shard read, with MemAvailable still 10.47 GiB (page cache) | **0.66** | 10.47 |
| 06:16:52 | 4:45 | **`Loading weights took 166.73 seconds`** (attempt 1: 183.50 s); marlin FP4 weight-only repack | 2.22 | 14.77 |
| 06:17:19 | 5:12 | **`Using Eagle3 auxiliary layers from config: (6, 15, 25, 34, 43)`**; drafter checkpoint 2.18 GiB | 6.33 | 14.50 |
| 06:17:23 | 5:16 | drafter loaded (3.45 s); **`Model loading took 90.77 GiB and 202.03 seconds`**; mamba and attention page sizes aligned (block 4608) | 5.81 | 15.57 |
| 06:17:23-06:20:15 | 5:16-8:08 | **2 m 52 s of quiet** — MemFree flat at 5.8 GiB, GPU 11-12 W, nothing logged | 5.80-5.87 | ~15.6 |
| 06:20:15 | 8:08 | torch threads 20 → 1 (first time) | 5.86 | 15.64 |
| 06:20:17 | 8:10 | **encoder cache budget 32,242 tokens, profiled with 1 video item of max feature size** | 2.13 | 11.98 |
| 06:20:29-31 | 8:22-8:24 | GPU peak of the whole run: **82.75 W, 96 % util, 2450 MHz, 55 °C** | ~1.9 | ~9 |
| 06:20:34-39 | 8:27-8:32 | TileLang compiles `mhc_pre_big_fuse_with_norm_tilelang` (4 s) and `mhc_post_tilelang` (<1 s) | 1.73 → 1.34 | 8.40 → 8.04 |
| 06:20:49-06:21:48 | 8:42-9:41 | [W] **the watchdog's 59-second streak** — MemFree 0.9-1.9 GiB *and* GPU 0 %, one second short of its 60 s hold. The engine was healthy; this is CPU-side compile | 0.91-1.90 | 4.7-8.0 |
| 06:20:54 | 8:47 | **MemAvailable first below 5 GiB** | 1.02 | 4.73 |
| 06:22:26 | 10:19 | **`Initial free memory 108.96 GiB, reserved 4.14 GiB memory for KV Cache as specified by kv_cache_memory_bytes config and skipped memory profiling`** | **2.86** | **5.58** |
| 06:22:28 | 10:21 | spec-decode rejection sampler warm-up (vocab 154880, num_spec 7) | 3.01 | 5.75 |
| 06:22:30 | 10:23 | `ll_bf16` router GEMM warm-up, shapes ((4096, 288),) | 2.87 | 5.62 |
| 06:22:31 | 10:24 | **`flashinfer.jit: [Autotuner]: Autotuning process starts ...`** — attempt 1's last line ever | **2.81** | **5.74** |
| 06:22:41 | 10:34 | the pinch during the autotune | 1.24 | 2.51 |
| 06:23:26 | 11:19 | [W] watchdog hold widened **60 → 180 s**; pid 48159 stopped by STOP file (`watchdog.STOPPED.60s`), new **pid 78326**, `watchdog.csv` | 2.72 | 3.90 |
| 06:23:48 | 11:41 | [K] **three `NVRM ... NV_ERR_NO_MEMORY ... _memdescAllocInternal @ mem_desc.c:1359`** | 1.97 | 3.22 |
| 06:23:50 | 11:43 | [K] **the fourth and last** (attempt 1 had 157) | 1.86 | 3.10 |
| 06:23:52 | 11:45 | FlashInfer used for draft-model non-causal attention | 1.83 | 3.08 |
| 06:23:58 | 11:51 | **`flashinfer.jit: [Autotuner]: Autotuning process ends` — 1 m 27 s. Attempt 1 never reached this line.** | 1.42 | 2.64 |
| 06:24:00-06:25:00 | 11:53-12:53 | TileLang compiles four more kernels (`mhc_pre_big_fuse_with_norm_tilelang` ×3, `mhc_fused_tilelang` ×2) | 0.79-2.19 | 0.98-3.44 |
| 06:24:08 | 12:01 | **MemAvailable first below 2 GiB** | 0.79 | 1.34 |
| 06:24:10 | 12:03 | **minimum MemAvailable of the run: 1,028,076 kB = 0.98 GiB** — the only second under 1 GiB, 52 s before rank 1 finished. Attempt 1's floor was **0.04 GiB** | 0.98 | **0.98** |
| 06:25:01 | 12:54 | **`Kernel JIT monitor activated; monitored JIT compilations during inference will use mode=warn`** | 2.16 | 2.27 |
| 06:25:02 | 12:55 | **`Reducing Torch threads from 20 to 1 for serving` — the last line rank 1 wrote.** Loaded, allocated, compiled, idle-ready, waiting on the head | **2.19** | **2.31** |
| 06:25:02-06:50:05 | 12:55-37:58 | **25 minutes of health**: MemFree 2.4-3.1 GiB, GPU 10.6-13.4 W at 0 % util, samplers on every second, no NVRM line, no NCCL error, no traceback | 2.43-3.05 | 2.3-3.2 |
| ~06:47:36 | 35:29 | peer probe: gx10-2 pings **0.21 ms**, its `:22` and `:29521` accept TCP, `:8000` closed; **267 NCCL/TCP connections from this box to 192.168.200.2 still ESTABLISHED** | 2.55 | 3.12 |
| ~06:49 | ~37 | Ryan hard-powers gx10-2 (its SSH was timing out at the banner exchange) | — | — |
| 06:50:05 | 37:58 | teardown begins: `docker logs` captured **first**, then `docker stop -t 20` | 2.48 | 3.07 |
| 06:50:20 | 38:13 | container removed; samplers stopped by PID (48653/48654/48655) | **114.32** | **115.13** |
| 06:50:23 | 38:16 | [W] watchdog STOP; [K] `mlx5_core ... Link down` ×4, back up at 06:50:37 | — | — |

Two notes on units and on the low point. The figures above are **GiB** (1024³);
the run-time notes taken during the bench were in **GB** (10⁹), which is why
"MemFree 3.1 GB at 06:16:56" and "1.28 GB / MemAvailable 2.6 GB at 06:22:41"
appear there and read 2.97 / 1.24 / 2.51 GiB here — the same measurements. And
06:22:41 was **not** the low point: the run's minimum MemAvailable is **0.98 GiB
at 06:24:10Z**, inside the post-autotune TileLang recompiles, and the minimum
MemFree is **0.66 GiB at 06:15:12Z**, in the middle of the shard read. Both are
in `09-attempt2-sampler-table.md`.

#### The samplers, which is to say: this box never wedged

Attempt 1's mem sampler lost **15 m 12 s** to the scheduler and its GPU sampler
1 m 22 s; that was the livelock measured from inside it. Attempt 2:

| loop | samples | span | coverage | gaps > 2 s | largest gap |
|---|---|---|---|---|---|
| `rank1-mem.csv` | 2283 | 2293 s | **99.6 %** | 10 | **2.00 s** |
| `rank1-gpu.csv` | 2291 | 2292 s | **100.0 %** | 0 | **1.02 s** |

All ten mem-loop "gaps" are a single skipped second, spaced ~3.5 minutes apart
(06:14:17, 06:17:59, 06:21:44, 06:25:26, 06:29:02, 06:32:45, 06:36:20, 06:39:59,
06:43:43, 06:47:00) — that is 1 Hz loop drift crossing a second boundary, not
starvation. The GPU loop has no gap over 2 s at all. **There is no sampler gap in
this run, and that absence is itself a measurement:** a `cat /proc/meminfo` and
an `nvidia-smi` line were scheduled on essentially every second, including the
seconds when MemFree was under 1 GiB. Whatever killed the pair, it did not stop
this box from running userspace.

Swap: `SwapFree` **16,777,212 kB at 06:12:08Z and 16,777,212 kB at 06:50:20Z** —
as in attempt 1, not one page moved, at `vm.swappiness=0`. The valve stayed shut,
by design, and this time nothing needed it.

#### The watchdog: 59 of 60 on both boxes, widened to 180, never fired

`watchdog.sh` trips on the **conjunction** held for N consecutive seconds —
MemFree < 2,097,152 kB **and** `utilization.gpu` == 0 — because either alone
false-positives here.

| run | pid | hold | csv | ticks | max streak | when |
|---|---|---|---|---|---|---|
| 06:12:05Z → 06:23:26Z | 48159 | 60 s | `watchdog.60s.csv` | 651 | **59** | 06:21:48Z |
| 06:23:27Z → 06:50:23Z | 78326 | 180 s | `watchdog.csv` | 1546 | **10** | 06:24:27Z |

The 60 s run reached **59** at 06:21:48Z and broke one second short — MemFree
crossed back over 2 GiB at 06:21:49Z. Those 59 seconds (06:20:49-06:21:48) are
the CPU-side TileLang and warm-up window: GPU genuinely at 0 %, MemFree genuinely
0.9-1.9 GiB, and the engine perfectly healthy, 38 seconds away from printing its
KV line. gx10-2's watchdog reached 59 as well, in the same phase. **A 60-second
hold would have aborted a healthy boot on both boxes.** On the planning session's
word the hold was widened to 180 s at 06:23:26Z (old PID stopped by STOP file,
new PID 78326, same csv rules); under the 180 s hold the largest streak for the
rest of the run was **10**. Neither run ever fired; both were stopped by their
STOP file (`watchdog.STOPPED.60s`, `watchdog.STOPPED`). The rule this leaves for
any future attempt: **the conjunction is the right trigger and 60 s is too short
— the compile phase on a healthy GB10 holds it for a minute.**

#### The kernel: four lines, not a hundred and fifty-seven

`10-attempt2-kernel.txt`, with the commands. The whole of this boot's kernel
complaint about memory is:

```
$ journalctl -k --no-pager -o short-iso --since "2026-09-08 06:12" | grep -n NV_ERR_NO_MEMORY
1:2026-09-08T06:23:48+00:00 gx10-1 kernel: NVRM: nvCheckOkFailedNoLog: Check failed: Out of memory [NV_ERR_NO_MEMORY] (0x00000051) returned from _memdescAllocInternal(pMemDesc) @ mem_desc.c:1359
2:2026-09-08T06:23:48+00:00 gx10-1 kernel: NVRM: ... (identical)
3:2026-09-08T06:23:48+00:00 gx10-1 kernel: NVRM: ... (identical)
4:2026-09-08T06:23:50+00:00 gx10-1 kernel: NVRM: ... (identical)
```

**Four, against attempt 1's 157.** Same signature, same call site — the one
`docs/GB10-KV-MEMORY-LADDER.md:29-30` names as the GB10 unified-memory failure.
Where they sit matters: 06:23:48-50Z is **inside the FlashInfer autotune**
(06:22:31 → 06:23:58), 82 seconds *after* the KV reservation, not at it; MemFree
was 1.97 and 1.86 GiB. The driver failed fast four times, the autotuner finished
eight seconds later, and the engine reached idle-ready. (A fifth line exists in
this boot at **05:49:32Z**, 22 minutes before launch, while the desktop was
coming back after the reboot; whole-boot count 5, run-window count 4.)

Everything else is absence, and the absences are the point:
`journalctl -b -k | grep -cE "Out of memory: Killed process|oom-kill|hung_task|blocked for more than|page allocation failure|rcu_sched|rcu_preempt|INFO: task"`
returns **0**; `journalctl -b | grep -c "Under memory pressure, flushing caches"`
returns **0**, where attempt 1's boot printed it **84 times**, unbroken from
05:18:06Z to the power button; `systemd-oomd` is still not installed; no Xid, no
hung task, 1420 kernel lines for the whole boot. The `mlx5_core ... Link down`
lines at 06:50:23Z (back up 06:50:37Z) are *after* this box's teardown finished
and are recorded as observation, not conclusion.

#### The compact 30 s view

Full table, per-minute MemFree floors, gap analysis and GPU power in
`bench/24/gx10-1/09-attempt2-sampler-table.md` (built by
`mk-sampler-table-attempt2.py`, attempt 1's script with attempt 2's inputs, T0
and phase list).

| UTC | MemFree GiB | MemAvail GiB | swap used | GPU W | GPU util % | phase |
|---|---|---|---|---|---|---|
| 06:12:07 | 115.40 | 115.04 | 0 | 11.7 | 0 | launch |
| 06:13:37 | 111.88 | 112.90 | 0 | 11.3 | 0 | **ranks meet at 06:14:01, 1 m 54 s** |
| 06:14:37 | **0.78** | 11.13 | 0 | 12.9 | 2 | reading shards, 90.8 GiB already reserved |
| 06:15:37 | 1.80 | 15.88 | 0 | 12.6 | 1 | |
| 06:16:37 | 1.49 | 13.11 | 0 | 12.7 | 2 | **weights in, 166.73 s**, marlin repack |
| 06:17:07 | 5.08 | 13.20 | 0 | 20.9 | 0 | Eagle3 aux layers; drafter |
| 06:18:07 | 5.82 | 15.60 | 0 | 11.9 | 0 | 90.77 GiB resident, the quiet stretch |
| 06:19:37 | 5.87 | 15.62 | 0 | 11.4 | 0 | |
| 06:20:07 | 5.85 | 15.63 | 0 | 11.2 | 0 | encoder profile, **GPU 82.8 W / 96 %**, TileLang |
| 06:20:37 | 1.67 | 8.34 | 0 | 11.8 | 0 | |
| 06:21:07 | 1.64 | 4.75 | 0 | 12.1 | 0 | *watchdog streak 14 → 59* |
| 06:22:07 | 1.91 | 5.13 | 0 | 12.0 | 0 | **KV 4.14 GiB reserved 06:22:26; autotuner starts 06:22:31** |
| 06:23:07 | 2.74 | 3.92 | 0 | 19.4 | 0 | watchdog widened to 180 s |
| 06:23:37 | 2.41 | 3.64 | 0 | 17.6 | 93 | **4 NVRM lines; autotuner ENDS 06:23:58** |
| 06:24:07 | 1.01 | **2.43** | 0 | 12.6 | 0 | TileLang recompiles; **floor 0.98 GiB at 06:24:10** |
| 06:24:37 | 2.39 | 2.53 | 0 | 12.1 | 0 | **JIT monitor 06:25:01; last line 06:25:02** |
| 06:25:37 | 3.02 | 3.14 | 0 | 11.9 | 0 | idle-ready |
| 06:30:07 | 3.03 | 3.16 | 0 | 12.7 | 0 | idle-ready, waiting on the head |
| 06:40:07 | 2.98 | 3.11 | 0 | 12.8 | 0 | idle-ready |
| 06:47:07 | 2.55 | 3.13 | 0 | 13.1 | 0 | peer probe: 267 ESTAB, `:8000` closed |
| 06:50:07 | 2.48 | 3.07 | 0 | 12.5 | 0 | teardown |
| 06:50:20 | 114.32 | 115.13 | 0 | 12.4 | 0 | container removed |

#### The finding

**Rank 1 cleared every wall attempt 1 died on.** It allocated the 4.14 GiB pool at
06:22:26Z, ran the FlashInfer autotuner to completion in 1 m 27 s
(06:22:31→06:23:58) — the line attempt 1 never got past — compiled five more
TileLang kernels after it, activated the JIT monitor, and went idle-ready at
06:25:02Z with **2.19 GiB free and 2.31 GiB available**. It then stayed healthy,
sampled on every second, for **twenty-five minutes**, at 2.4-3.1 GiB free and
10.6-13.4 W. Four NVRM allocation failures in the whole run; no memory-pressure
line; no sampler gap; a clean `docker stop`.

The head did not. The planning session's reading of gx10-2 is that rank 0 wrote
its last line **78 seconds after its own KV allocation** and died silently — no
traceback, no NCCL abort, no OOM kill — with SSH then timing out at the banner
exchange until Ryan powered it off at about 06:49Z. Seen from here at 06:47:36Z:
gx10-2 still answered ICMP in 0.21 ms and still accepted TCP on `:22` and
`:29521`, `:8000` was closed, and **267 NCCL/TCP connections from this box to
192.168.200.2 were still ESTABLISHED** with nothing in rank 1's log to say the
peer had gone. The kernel was alive; the process was not.

So the pin was not the whole story, and the shape of the failure changed. At
6.00 GiB both boxes wedged; at 4.14 GiB the worker cleared the phase that had
killed it, and the head did not. **State it plainly: on this pair, at this pin,
the head starves where the worker does not, and the head's memory budget is the
lever.** Same image, same checkpoint, same 4.14 GiB, launched two minutes apart,
both on local NVMe. Our worker's floor was 0.98 GiB MemAvailable and it lived; a
floor below that does not.

What the recipe actually says the head does that the worker does not — checked
line by line, and most of it does **not** survive the check:

- **The API server. Supported.** `docs/SM121-CRASH-FORENSICS-2026-08-27.md:52-54`:
  "**Durable config: 16 GiB/rank = 2,516,582 fp8 KV tokens** … **The head rank
  (API server + engine core + NFS export duty on top of its shard) is always the
  binding constraint.**" That is the one line in the recipe that says the head is
  heavier, and it is an assertion, not a measurement. Our rank 1 ran `--headless`
  (`rank1-launch-command.txt:71`) and never bound a port; the head runs the
  OpenAI server, the tokeniser and the front end on top of the same engine core.
  Note their head also carried NFS export duty. **Ours did not** — both boxes
  read the checkpoint from local EXT4 (`rank1-docker.log:33`: "Filesystem type
  for checkpoints: EXT4"), so that third term is absent here and the API server
  is what is left.
- **Cross-rank KV-cache creation. NOT supported — the docs say the reverse.**
  `docs/OPEN-PROBLEMS.md:18-19`: "vLLM builds the KV pool from `min(num_blocks)`
  across ranks (`kv_cache_utils.py:2554`), so **the worker's number is the one
  that counts**", and `README.md:209-211`: "**`Available KV cache memory` is
  logged by rank 0 only, but the pool is built from the minimum across ranks** …
  One of our boots logged 6.25 GiB and bound 2.29 GiB. Read that line on
  **every** rank before trusting it." Rank 0 *reports* the KV line; it does not
  own the decision. Do not write that it does.
- **The warm-up model run. NOT supported.** `docs/DEPLOY-REPORT.md:104` gives the
  head's line `init engine (profile, create kv cache, warmup model) took 147.74 s`
  with no rank attribution, and every other warm-up mention in the recipe names
  the *worker* as the rank that dies in it
  (`docs/KV-HUNT-672K-TP2-RECORD.md:19-20`: "allocates, **worker dies in
  warmup** (NVRM OOM)"; `docs/GB10-KV-MEMORY-LADDER.md:17`: "a rank still died in
  warmup"). Our own logs settle it: rank 1 ran the spec-decode rejection sampler
  warm-up (`rank1-docker.log:61`) and the `ll_bf16` router GEMM warm-up
  (`:62`) itself. Warm-up runs on both ranks.
- **The encoder/vision profile. NOT supported, and our logs falsify it.** The
  string `encoder` does not appear anywhere in the recipe's `docs/` or
  `README.md`. Our worker printed the encoder line itself, with the same budget
  the head printed: `rank1-docker.log:49` "Encoder cache will be initialized with
  a budget of **32242** tokens, and profiled with 1 video items of the maximum
  feature size" at 06:20:17Z, against gx10-2's rank 0 printing the identical
  32,242-token line. Both ranks profile the encoder.

Two doc facts pull against each other here, and both belong in the record.

`docs/OPEN-PROBLEMS.md:14-28` — the recipe's *only measured* head/worker
asymmetry — runs **the other way**: "## 1. **The TP worker rank profiles 4-5 GiB
less KV headroom than the head** … | Bluey / Asusi | 8.54 GiB | 5.54 GiB | −3.00
| … Closing it would be worth roughly **+54 % pool**", with weights, NFS, the
drafter, startup free memory and node identity all explicitly ruled out and the
cause unexplained. But that asymmetry is a property of **the profiler**, and our
boot did not run it: both ranks printed "**skipped memory profiling**"
(`rank1-docker.log:57`) because `kv_cache_memory_bytes` was pinned. So
OPEN-PROBLEMS §1 was not in play in attempt 2 at all — which is worth knowing,
because it means the head's failure here is a runtime residency problem, not a
profiling one.

Against it, `docs/KV-HUNT-672K-TP2-RECORD.md:45-47` gives the ceiling per rank:
"**Practical per-rank fp8 KV ceilings observed: head-with-NFS-duty ≈ 4.14 GiB;
clean rank with local weights ≈ 5.5 GiB.** Need more? Go TP4." **Our head died at
exactly 4.14 GiB, without NFS duty** — at the number their NFS-burdened head
could hold. That is the sharpest single sentence available about attempt 2: we
were at the recipe's own head ceiling and still lost the head.

And one recipe rule is now measured backwards on this pair.
`docs/GB10-KV-MEMORY-LADDER.md:47-48`: "NFS-loading workers are the weak node:
NFS client memory resists reclaim harder than local page cache. **Expect the
worker to fail first.**" Here the worker survived and the head died. Their rule's
premise — an NFS worker — does not hold for us; both boxes read from local NVMe.
With it removed, the head's API server process is the only doc-supported extra
term left, and the recipe attaches no memory number to it.
#### The teardown

Clean, in the recipe's order (`docs/GB10-KV-MEMORY-LADDER.md:49`: "Capture
`docker logs` BEFORE any teardown; NVRM failures surface minutes after the real
event"), 06:50:05-06:50:20Z:

1. `docker logs vllm_glm53` captured to
   `rank1-docker.attempt2-final.20260908T065005Z.log` and
   `rank1-docker.20260908T065005Z.teardown.log` **before** anything was stopped.
2. `docker stop -t 20 vllm_glm53` — exit 0. The container's own last four lines
   are the shutdown handshake it printed on the way out: executor waiting for the
   worker, SIGTERM at 06:50:10, SIGKILL at 06:50:14. It exited on request; it did
   not crash.
3. Container removed. Samplers stopped **by PID** — 48653 (logs), 48654 (gpu),
   48655 (mem), recorded in the `*.pid.*.done` files — never by pattern
   (CLAUDE.md's rule, twice earned).
4. Watchdog stopped by its STOP file at 06:50:23Z; `watchdog.STOPPED` records
   1546 ticks, streak 0 at exit.

`free -g` after: **114 GiB free, 115 available, swap 0 used** — MemFree
119,877,888 kB, i.e. 119.9 GB, at the last sampler line. The GPU holds only the
desktop session. `docker ps -a` no longer lists `vllm_glm53`. **Nothing of the
bench is running, no unit was re-enabled, and the robot's five units stay
disabled.**

**This is the second failure and the bench stops here.** No relaunch was made and
none should be made from this session: the brief's own limit is two, and the next
step — the profiler's suggested `--kv-cache-memory`, the recipe's recommended
checkpoint, or one of the levers below — is Ryan's decision.

### Attempt 3 levers (read-only answers, 2026-09-08)

Two questions the planning session asked of the recipe's own files, answered by
reading them. **Nothing was launched, no container was run, no file on either box
was changed to test any of this.** The recipe clone read is
`~/Repos/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark`; line numbers are that
clone's.

#### Q1. `--load-format instanttensor`: is it in our command, and does the "disable it" fix apply to v11?

**Answer: it is in neither command, it has never been in any shipped launcher,
and the failure-table row that supposedly names it does not exist in this
recipe. There is nothing to turn off, and the lever returns nothing.**

*Our rendered command.* `grep -n 'load.format\|instanttensor'` on
`bench/24/gx10-1/rank1-launch-command.txt` → **no match**; on
`bench/24/launch-pair-hexapod.sh` → **no match**. The engine argument block runs
straight from `--trust-remote-code` to `--headless` with no loader flag:

```
bench/24/gx10-1/rank1-launch-command.txt:44:  ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2 \
:45:  /models/glm-5.3-flash-nvfp4 \
:57:  --kv-cache-dtype fp8_e4m3 \
:58:  --kv-cache-memory 4445864591 \
:71:  --headless
```

And the engine itself confirms the resolved value — from our own head-rank boot,
`bench/24/gx10-2/attempt1/rank0-docker.log:22`:

> `Initializing a V1 LLM engine (v0.1.dev20051+g487ecf187) with config: … download_dir=None, `**`load_format=auto`**`, tensor_parallel_size=2, …`

*The shipped v11 launcher.* `launch-glm53-vllm-tp2-dflash2.sh:24` sets
`IMAGE="ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2"` — the image we
run — and its argument block, lines 87-102, contains **no `--load-format` at
all**:

```
launch-glm53-vllm-tp2-dflash2.sh:94:    --max-model-len 262144 \
:95:    --max-num-seqs 6 --block-size 2304 --moe-backend marlin --speculative-config '{"method":"dflash",…}' --kv-cache-dtype fp8_e4m3 --kv-cache-memory 6442450944 \
:96:    --enforce-eager --max-num-batched-tokens 8192 \
```

`grep -rn instanttensor` over the whole clone returns **five lines and no launch
script among them**: `README.md:253`, `README.md:343`, `README.md:345`,
`docker/Dockerfile.glm53-sm121-v9:3`, `docker/Dockerfile.glm53-sm121-v9:8`, plus
`docs/GB10-KV-MEMORY-LADDER.md:59`, `:75` and `docs/OPEN-PROBLEMS.md:82`. It is a
`pip install` in the **v9** Dockerfile and an opt-in flag; nothing enables it.

*The failure-table row.* **It is not in this recipe.**
`grep -rn 'disable --load-format'` over the clone returns **zero hits**. The only
table with a `Fix` column is `docs/DEPLOY-REPORT.md:76-87`, "## 4. Every failure
and fix (chronological)" — eight rows, and none of them mentions `--load-format`
or instanttensor (their fixes are `gmu 0.80`, the SM90→SM121 NoPE backend patch,
`gmu 0.85`, `--block-size 2304`, the FlashInfer 0.6.18 nightly, the NCCL 2.30.7
pin, the cutlass-dsl 4.6.2 pin, and "Verify `IMAGE=` on BOTH nodes each
generation"). **If a "disable `--load-format instanttensor`; use default" row is
being cited anywhere, its provenance needs checking; it is not from these
files.**

*Was instanttensor already not the default in v11?* The docs never describe v10
or v11 (there is no changelog, and `docker/` holds Dockerfiles v1-v9 only — what
v10 and v11 changed is **silent**). But they are unambiguous that no shipped
launcher ever enabled it, and that the whole finding is **v9-scoped**:

> `README.md:345-349`: "The **v9** image adds the InstantTensor direct-I/O loader
> (`--load-format instanttensor`): loads drop from ~10 minutes to 40-100 seconds
> and the page cache stays empty. **But in all four of our v9 TP2 boots a rank
> died silently ~1 minute after loading** (exit code None, nothing in dmesg) at
> every KV budget — **so the shipped launchers do not enable it** and the stable
> image remains v8."

> `docs/GB10-KV-MEMORY-LADDER.md:82-91`: "### Correction (later the same night):
> InstantTensor is not TP2-stable here … in **all four** of our v9 TP2 boots (KV
> 7.5 GiB x3 and the proven 4.14 GiB x1) **a rank died silently ~60-90 s after
> its load completed** — exit code None, no NVRM error, no OOM-kill, no dmesg
> trace … The common factor is **the loader itself** … So: … **the production
> TP2 config remains v8 + standard loader + 4.14 GiB.**"

**This matters for how attempt 2 is read.** The "a rank died silently ~60-90 s
after its load completed, exit code None, nothing in dmesg" signature is
character-for-character what our head did — but in the recipe it is the
*InstantTensor* signature, and the authors' stated cure for it is "standard
loader + 4.14 GiB", which is **exactly the configuration we ran**. So the
resemblance is real and the explanation is not transferable: we hit the same
symptom by a different route, with the loader the authors call the safe one. The
honest statement is that our head reproduced the v9 death signature on a v11
standard-loader boot, which the recipe does not account for.

*Memory this lever would return on the head:* **none, and the docs attach no
memory number to it.** Its only quantified effects are load time and page-cache
occupancy — `docs/GB10-KV-MEMORY-LADDER.md:61` "**Load time: 610 s → 40-100 s**",
`:65-68` "because direct I/O never touches the page cache (Cached stays ~1-9 GiB
through the whole load vs 24 GiB saturated before), the previously impossible
**7.5 GiB / 920,953-token KV slab now ALLOCATES successfully on both ranks**",
`docs/OPEN-PROBLEMS.md:82-83` "drops weight loading from ~10 minutes to 40-100
seconds and leaves the page cache empty". Note the direction: turning it **on**
is what bought headroom, and it still killed a rank every time. Turning it off
buys nothing, and it is already off.

#### Q2. Dropping the MTP head (`model_mtp.safetensors`) when DFlash2 is the drafter

**Answer: the recipe is silent on all three sub-questions, and our own load
arithmetic says the shard is already skipped, so this lever returns nothing
either — but the arithmetic is ours, not the docs', and is flagged as derived.**

*What the docs say.* `grep -rni 'model_mtp|num_nextn|nextn|layer 45|layers\.45|safetensors.index'`
over the entire clone returns **zero hits for every one of those terms**. The
recipe never names the shard, never mentions `model.safetensors.index.json`,
never mentions `num_nextn_predict_layers`, and **never says whether the MTP head
is loaded under `method=dflash`**. It gives no flag, no index edit and no
`config.json` change for dropping it. Everything it does say is about MTP as a
*speculative method*:

> `docs/GB10-KV-MEMORY-LADDER.md:50-52`: "5. Paths to bigger pools,
> **untested/future**: … **dropping the MTP draft head (frees ~5 GiB and its
> allocation pressure: bf16 no-MTP hit 603K, fp8 no-MTP would exceed 1M)** …"

> `docs/DEPLOY-REPORT.md:160`: "**MTP-4 alone (bf16 KV) died on its first
> request.** … **The draft head adds ~5 GB of weights**; gmu 0.85 left no slack"

> `docs/GB10-KV-MEMORY-LADDER.md:4`: "(fp8 KV + MTP-4, ~96.6 GiB weights + **~5 GB
> draft head per rank**)"

> `docs/DEPLOY-REPORT.md:143`: "MTP (`--speculative-config '{"method":"mtp",…}'`,
> **doubles load time — draft head reloads the checkpoint**)"

Read together: the ~5 GiB is what MTP costs **when you ask for `method=mtp`**,
and the doc's own gloss is that the head *reloads the checkpoint* to get it. The
recipe files it under "untested/future" and attaches no method to it. **On
`method=dflash` the docs are silent.**

*What our own numbers say (derived, not quoted).* The checkpoint file list
(`bench/24/gx10-1/checkpoint-filelist.txt`) gives eleven shards: ten
`model-0000N-of-00010.safetensors` totalling 190,225,252,052 B = **177.1611 GiB**,
plus `model_mtp.safetensors` at 7,618,560,424 B = **7.0953 GiB** (sha256
`378f887512bffee4…`, `index-from-gx10-2.txt:33`). Together **184.2564 GiB** —
which is exactly the figure vLLM scans and prints,
`rank1-docker.log:33` "Checkpoint size: **184.26 GiB**". So the MTP shard is in
the scan. But what actually lands:

| | GiB |
|---|---|
| ten base shards ÷ TP2 | 88.58 |
| DFlash2 drafter, whole (`rank1-docker.log:41`: "Checkpoint size: 2.18 GiB") | 2.18 |
| **predicted resident** | **90.76** |
| **`Model loading took 90.77 GiB`** (`rank1-docker.log:45`, and identically on rank 0) | **90.77** |
| all eleven shards ÷ TP2 + drafter, for comparison | 94.31 |

The prediction that omits `model_mtp.safetensors` matches the logged residency to
0.01 GiB on both ranks; the one that includes it is 3.5 GiB out. **So under
`--speculative-config method=dflash` the ~7.1 GiB MTP shard is read past, not
loaded — there is no MTP memory on the head to reclaim.** This is our arithmetic
over quoted log lines, not a statement in the recipe, and it is offered as such.

*What would have to be checked to make it a fact rather than an inference,*
without guessing: the decision lives in the image, not in the recipe. Three
places name it — `vllm/model_executor/models/`'s `Glm5NextForConditionalGeneration`
`load_weights()`, which decides whether MTP-prefixed / layer-45 tensors are
matched or skipped; `vllm/model_executor/model_loader/default_loader.py` (the
module our own log line `default_loader.py:430` comes from), which decides which
files in the index are opened; and `vllm/config`'s `SpeculativeConfig`, where
`method='dflash'` resolves the draft model to `/models/dflash2-draft` instead of
the target checkpoint's own MTP layer. `docs/DEPLOY-REPORT.md:23` is the
structural hint: the image "registers `Glm5NextForConditionalGeneration` **+
`Glm5NextMTPModel`**" — two separate registered models, so the MTP head is a
class that only instantiates when something asks for it. **Reading any of that
needs a shell in the image, which this session did not take** (no container was
run); `docker image inspect` carries no loader information — its labels are the
stock NVIDIA/vLLM set and its env has no `VLLM_LOAD_FORMAT`.

*What we already had on file:* `docs/results/24-glm-pair-bench.md:1393-1394`
records "The 11th shard is `model_mtp.safetensors` — the MTP head, alongside
`model-00001..00010`", and `:490-491` records the quantisation — `group_1` covers
the expert `gate/up/down_proj` in **layer 45 (the MTP layer)** at **8-bit float,
`block` weights / `group` activations**, i.e. W8A8, while layers 3-44 are W4A4
and everything else is BF16. `num_nextn_predict_layers` was never recorded and
would have to be read from the checkpoint's `config.json`.

#### What the docs' own numbers say each lever is worth on the head

Only levers with a number in the recipe are listed; the rest are marked as having
none.

| lever | what the docs give it | citation |
|---|---|---|
| **disable `--load-format instanttensor`** | **no memory number, and already off** — its documented effects are load time (610 s → 40-100 s) and page-cache occupancy only | `GB10-KV-MEMORY-LADDER.md:61`, `:65-68`; `OPEN-PROBLEMS.md:82-83` |
| **drop the MTP draft head** | "**frees ~5 GiB** and its allocation pressure: bf16 no-MTP hit 603K, fp8 no-MTP would exceed 1M" — but filed **untested/future**, and stated for `method=mtp`, not `method=dflash`. Our load arithmetic says it is already absent, so **~0 on this boot** | `GB10-KV-MEMORY-LADDER.md:50-52`; `DEPLOY-REPORT.md:160`; `:4` |
| **drop the DFlash2 drafter** | "**The DFlash2 drafter costs ~4.8 GiB of KV headroom** — far more than its 2.2 GiB of weights … roughly **+91 % decode speed for −40 % pool**"; pool 581,040 tok with it, 965,166 without | `README.md:198-200`, `:195-196` |
| **stop pinning `--kv-cache-memory`** | the recipe's own top-line rule: "**Let vLLM's profiler size the pool. Do not pin `--kv-cache-memory`.** That is the entire lesson, and it cost us a night of boots to learn" | `README.md:182-183` |
| **take the profiler's suggested pin** | "Take vLLM's suggested `--kv-cache-memory` verbatim. Every larger value we tried died." — we have never seen a suggestion, because pinning suppresses it | `GB10-KV-MEMORY-LADDER.md:44` |
| **a smaller pin than 4.14 GiB** | "at `--kv-cache-memory` **4445787956** a 3-way 20K-token prefill drove MemAvailable to **3.06 GB** and Tony's `dgx-anti-oom` watchdog (threshold 3 GB) killed the engine. **Shipping pin is 3221225472 (310,292-token pool) for headroom under load**" — their 4,445,787,956 B is our 4,445,864,591 B to within 76,635 bytes | `DFLASH2-SPECULATIVE-DECODING.md:130-133` |
| **the head/worker profiling gap** | "Closing it would be worth roughly **+54 % pool**" — but it is a *profiler* asymmetry and our pinned boot printed "skipped memory profiling", so it was not in play | `OPEN-PROBLEMS.md:14-28`; `rank1-docker.log:57` |
| **the observed per-rank ceiling** | "**head-with-NFS-duty ≈ 4.14 GiB; clean rank with local weights ≈ 5.5 GiB.** Need more? Go TP4 (9 GiB/rank held there … → 1.26M tokens)" | `KV-HUNT-672K-TP2-RECORD.md:45-47` |
| **the desktop session on this box** | 433-449 MiB of `gnome-remote-desktop` on the GPU (our measurement, attempt 1) — a tenth of the gap and not worth a change budget | `docs/results/24-glm-pair-bench.md`, Part D attempt 1 |

**Read together, the two levers the brief asked about are both empty**, and the
recipe's own numbers point somewhere else: the pin itself (`README.md:182-183`
says do not pin at all; `DFLASH2-SPECULATIVE-DECODING.md:133` ships **3.00 GiB**,
not 4.14), the drafter (~4.8 GiB of headroom, at −91 % of the decode speed we
came for), or TP4. **All three are changes of a different size than "one flag",
and all three are Ryan's call. Nothing here was applied, and the bench stays
stopped.**

### Part E: smoke and the ten-minute screen (attempt 3, serving since 07:29:12Z)

Attempt 3 serves. Everything below was measured against it from this box between
**07:29:29Z and 07:47:42Z**, one client at a time, over the fabric at
`http://192.168.200.2:8000`. Nothing on either box was changed to get these
numbers: no flag was touched, no process was signalled, and the two 1 Hz samplers
started before rank 1 ran through the whole of Part E without a gap.

**The short version. The pair serves GLM-5.3-Flash correctly and never failed
once** — zero errors in rank 1's log, zero failed requests in 77 chat completions,
and a 30k-token needle answered exactly right. **What it does not reach is the
recipe's single-stream speed, and the reason is legible in one number: draft
acceptance is about half of what the recipe records, uniformly, on every prompt
kind.** On the recipe's own concurrency harness the aggregate throughput lands
within a few per cent of the published table from C3 upward; on single-stream
decode, which is what the robot would actually feel, it lands at 56 % of it.

Raw, all under `bench/24/gx10-1/`: `12-decode-bench.txt`, `12-ttft-stream.txt`,
`decode-bench-results.csv`, `decode-bench-raw/20260908T073108Z.*.json`,
`ttft-stream.py` (E.2); `12-bench-c1c6.txt`, both passes (E.3);
`14-long30k.txt`, `prompts/long30k.txt`, `mk-longprompt.py` (E.4);
`12-rdma-e2-before.txt`, `13-rdma-e3-before.txt`, `13-rdma-e3-after.txt`,
`14-rdma-idle.txt`, `14-rdma-table.md`, `14-power-table.md`, `mk-e5-table.py`,
`14-rank1-gpu.live.csv`, `14-rank1-docker.live.log` (E.5); `14-smoke-warm.txt`
(E.1b). `decode-bench.sh` and `smoke.sh` ran **unmodified**; `ttft-stream.py`,
`mk-longprompt.py` and `mk-e5-table.py` are the three clients written for this
part.

#### E.1 The smoke request — passed cold, 07:29:29Z

`bash bench/24/gx10-1/smoke.sh`, the recipe's request verbatim
(`README.md:106-109`), seventeen seconds after `/health` first answered, and a
warm re-run of the same script at 07:46:33Z for the comparison:

| | cold, 07:29:29Z | warm, 07:46:33Z |
|---|---|---|
| request | `2+2=?`, `max_tokens` 40, `chat_template_kwargs {"enable_thinking": false}` | identical |
| answer | `**2 + 2 = 4**` | `**2 + 2 = 4**` |
| tokens | 17 prompt, 10 completion, finish `stop` | 17 prompt, 10 completion, finish `stop` |
| wall | **1.907 s** | **0.392 s** |
| tok/s over the wall | 5.24 | 25.50 |

**The cold request is where the JIT tax was paid, and the log names it.** Rank 1
compiled three Triton kernels *during* that request, at 07:29:28-07:29:29:
`_compute_local_logits_stats_kernel`, `_rejection_kernel`, `_resample_kernel`,
each with a `jit_monitor.py:135` warning reading "This causes a latency spike".
Ten output tokens in 1.907 s is 5.2 tok/s, and none of that number is about the
model — the same ten tokens warm take 0.392 s, **4.9x faster, byte-identical
output**.

#### E.2 Single-stream decode, temperature 0 — 26.4 tok/s on code, 17.6 on prose

`bash bench/24/gx10-1/decode-bench.sh`, **unmodified**: the script written
against a stub during attempt 2 worked against the real server on the first try
and needed no fix. 07:31:08-07:33:12Z. Temperature 0, `max_tokens` 400,
`enable_thinking: false`, `stream: false`, the code and prose prompts from
`bench/24/gx10-1/prompts/`, three runs each, one 32-token warm-up sent and
discarded first. Acceptance is the delta of
`vllm:spec_decode_num_draft_tokens_total` and
`vllm:spec_decode_num_accepted_tokens_total` across each run.

| prompt | run | prompt tok | out tok | wall s | tok/s | drafted | accepted | acceptance | finish |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| code | 1 | 174 | 400 | 16.026 | 24.96 | 903 | 275 | 30.5 % | length |
| code | 2 | 174 | 400 | 14.267 | **28.04** | 805 | 288 | 35.8 % | length |
| code | 3 | 174 | 400 | 15.209 | 26.30 | 854 | 277 | 32.4 % | length |
| prose | 1 | 180 | 400 | 25.002 | 16.00 | 1484 | 187 | 12.6 % | length |
| prose | 2 | 180 | 400 | 21.549 | **18.56** | 1274 | 219 | 17.2 % | length |
| prose | 3 | 180 | 400 | 21.950 | 18.22 | 1288 | 219 | 17.0 % | length |

| | code | prose |
|---|---|---|
| mean tok/s (min-max) | **26.43** (24.96-28.04) | **17.59** (16.00-18.56) |
| mean wall | 15.167 s | 22.834 s |
| mean acceptance | **32.9 %** | **15.6 %** |

**Cold and warm, stated plainly.** The genuinely cold inference was E.1's smoke.
By the time the timed runs started, the script's own 32-token warm-up had
absorbed the remaining compilation: the log shows
`mhc_pre_big_fuse_with_norm_tilelang` compiling during inference at 07:31:09 and
finishing at 07:31:14, which is exactly why that warm-up took 9 s for 32 tokens,
and why **the six timed runs show no compilation at all**. So all six rows above
are warm, and code run 1 sitting 3.1 tok/s under run 2 is ordinary variance, not
the cold penalty the recipe describes (`BENCH-C1-C6-DFLASH2.md:49-50`: "A C1
measurement taken cold reads ~10 tok/s low (36.9 vs 46.9 observed on the same
config)"). **The cold penalty on this box was paid once, at 07:29:29Z, and it was
paid in full.**

**Against the recipe, and against task 03 for scale.**

| | tok/s | acceptance | source |
|---|---:|---:|---|
| recipe, code prompt, warm, RedHatAI checkpoint, 6 GiB pin | **46.9** | 74.1 % (420/567) | `README.md:151`, `BENCH-C1-C6-DFLASH2.md:20` |
| recipe, structured output, temp 0, 3 runs | 54-61 | — | `README.md:152` |
| **this pair, code prompt, warm** | **26.43** | **32.9 %** | this table |
| **this pair, prose prompt, warm** | **17.59** | **15.6 %** | this table |
| task 03, Tier A 27B, one box, DFlash2 | 14.88 | — | `docs/results/03-layout-and-prefix-levers.md:1440` |
| task 03, Tier A 27B, one box, MTP n=3 + 8192 batch | 13.59 | — | `03-layout-and-prefix-levers.md:1159` |
| task 03, Tier A 27B, one box, MTP n=3 | 12.26 | — | `03-layout-and-prefix-levers.md:1159` |
| task 03, Tier A 27B, one box, no speculator | 9.24 | — | `03-layout-and-prefix-levers.md:1277` |

**56 % of the recipe's throughput at 44 % of its acceptance — and 1.8x the best
single-box decode this repo has ever recorded.** A 106B-class model spread across
two boxes decoding faster than a 27B on one is the result that survives the
shortfall, and it is the number the plan actually needs.

**TTFT, measured by streaming.** `decode-bench.sh` sends `stream: false` and so
cannot separate prefill from decode; `ttft-stream.py` sends the same body with
`stream: true` and `stream_options.include_usage`, once per prompt,
07:33:48-07:34:26Z:

| prompt | prompt tok | out tok | TTFT | wall | tok/s (wall) | tok/s (decode only) | acceptance | accept_len |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| code | 174 | 400 | **0.425 s** | 14.813 s | 27.00 | **27.73** | 34.0 % | 3.38 tok/step |
| prose | 180 | 400 | **0.433 s** | 23.777 s | 16.82 | **17.09** | 14.5 % | 2.02 tok/step |

Prefill on a ~175-token prompt is a 0.43 s constant, and decode-only is within
3 % of the wall figure. **None of the gap to 46.9 tok/s is TTFT.** All of it is
in how many tokens each verification step keeps.

**The per-position counters, which say where it goes wrong.** `/metrics` carries
`vllm:spec_decode_num_accepted_tokens_per_pos_total` at positions 0-6, so K=7 is
confirmed live on this deployment. Deltas across the two streamed runs, as a
share of the drafts in that window:

| | p0 | p1 | p2 | p3 | p4 | p5 | p6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| code (119 drafts) | 71 % | 60 % | 39 % | 29 % | 22 % | 12 % | 4 % |
| prose (199 drafts) | 53 % | 28 % | 10 % | 6 % | 3 % | 2 % | 1 % |

The recipe's advice is "**K=7 is optimal, don't sweep it.** Conditional
per-position acceptance is nearly flat" (`README.md:236`). **On this checkpoint
it is not flat — on prose it has collapsed by p2, and five of the seven draft
slots are doing almost nothing.** That is the clearest single piece of evidence
in Part E, and it is the one the next brief should act on.

**The finding.** `DFLASH2-SPECULATIVE-DECODING.md:118-121` sets how to read
these: acceptance "around 0.6-0.8", and "a ratio near 0.15 means the aux capture
or the mHC contraction is wrong — it degrades silently, it does not crash." Our
prose sits at **0.156**, exactly on that line. Our code sits at **0.329**, which
is where the recipe puts *prose* ("freeform prose nearer 0.33",
`README.md:175-177`). **The whole acceptance curve is shifted down by roughly
half, uniformly, across both prompt kinds and both harnesses.** It has not failed
a request, produced a NaN, or corrupted a token anywhere in Part E — it degrades
silently, exactly as the document says it would.

**The most economical explanation is the checkpoint, not the capture.** The
drafter `incoai/GLM-5.3-Flash-DFlash2` was trained against the stock model; Ryan
chose the abliterated
`drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock`, whose abliteration
works on **layers 15-45** — which is the part of the residual stream the mHC
contraction reads. A drafter predicting a slightly different model agrees with it
about half as often, and in exactly this shape: worst at the positions furthest
from the anchor, present on every prompt kind, with no error anywhere.
**This is a hypothesis with one clean test — the same bench against
`RedHatAI/GLM-5.3-Flash-NVFP4`, the recipe's own checkpoint — and that test is a
checkpoint switch, which the brief reserves for Ryan** ("if it fails to load or
corrupts tokens where the recipe warns the stock NVFP4 does, say so and stop
rather than switching checkpoints; the switch is Ryan's"). It did *not* fail to
load and it does *not* corrupt tokens, so the brief's stop condition was not met
and nothing was switched. What is recorded is the price of the choice.

**One thing to record about temperature 0 here: it is not reproducible.** The
three code runs share their first ~60 characters and then diverge — runs 1 and 2
open `"""Ring-buffered per-leg telemetry with duplicate suppression.`, run 3
opens `"""Buffered per-leg telemetry with a rolling two-second window.` — and the
prose runs diverge earlier still. Greedy decoding through a rejection sampler
over FlashInfer and TileLang kernels that are not bitwise stable across batch
shapes will do that, and the per-run acceptance spread (30.5 / 35.8 / 32.4 %) is
the same fact seen from the metrics side. It is not a fault, but it means **a
single run of this bench is not a reproducible artefact, and only the three-run
means above should be quoted.**

#### E.3 The concurrency screen — two passes, eleven minutes, zero failures

`probes/bench_c1c6.py` from the clone, driven with `uv run --no-project python`,
under a `timeout 720` guard, saved verbatim to `bench/24/gx10-1/12-bench-c1c6.txt`.
Its shape is **not** E.2's: it sends `temperature 1.0`, `top_p 0.95` and no
`chat_template_kwargs`, with a random salt per request to defeat prefix caching
(`bench_c1c6.py:29-31`). That is the recipe's own comparable shape, which is why
it is the right harness for comparing against the published table and the wrong
one for comparing against E.2.

Pass 1 was the ten-minute screen the brief asked for — all six levels at
`--rounds 1` — and finished in **3 min 12 s** (07:35:02-07:38:14Z), well inside
budget. That left room for pass 2: **the recipe's published invocation verbatim**,
`--rounds 2 --max-tokens 400` over all six levels (`README.md:146-147`), which ran
07:39:47-07:46:08Z in **6 min 21 s**. Eleven minutes of screen in total, and
**zero failed requests in the 63 the harness counted**.

| | C1 | C2 | C3 | C4 | C5 | C6 |
|---|---:|---:|---:|---:|---:|---:|
| **recipe, aggregate tok/s** (rounds 2) | 35.1 | 41.6 | 40.6 | 47.5 | **56.2** | 47.7 |
| **this pair, aggregate tok/s** (rounds 2) | 25.2 | 39.2 | 41.1 | 47.8 | **48.0** | 46.8 |
| ratio to recipe | 0.72 | 0.94 | **1.01** | **1.01** | 0.85 | **0.98** |
| this pair, aggregate tok/s (rounds 1) | 40.5 | 28.5 | 41.4 | 49.1 | 49.5 | 47.5 |
| | | | | | | |
| **recipe, per-stream tok/s** | 35.1 | 23.2 | 17.3 | 15.3 | 17.5 | 13.3 |
| **this pair, per-stream tok/s** (rounds 2) | 25.5 | 22.9 | 18.8 | 15.9 | 15.8 | 13.6 |
| | | | | | | |
| **recipe, accepted ÷ drafted** | 0.525 | 0.447 | 0.422 | 0.401 | 0.510 | 0.398 |
| **this pair, accepted ÷ drafted** (rounds 2) | 0.299 | 0.382 | 0.340 | 0.383 | 0.394 | 0.376 |
| this pair, mean wall s (rounds 2) | 15.9 | 20.4 | 28.7 | 33.2 | 40.2 | 50.9 |
| this pair, failures | 0 | 0 | 0 | 0 | 0 | 0 |

Recipe row sources: `BENCH-C1-C6-DFLASH2.md:12-17`, `README.md:160-163`.

**The reading, and it is the interesting result of Part E.** *At concurrency this
pair matches the recipe.* C3, C4 and C6 land within 2 % of the published
aggregate; per-stream tok/s track the recipe's within about a token per second at
every level from C2 up. **The acceptance deficit costs single-stream latency and
almost nothing else** — once six streams are in flight the GPU has enough work
that the verification step is no longer the thing waiting, so a drafter that
lands half as often stops mattering to aggregate throughput. C1 is the level
where it does matter, and C1 is exactly where we are 28 % down.

**C5 is the one soft spot** (48.0 against 56.2, 0.85): the recipe's table has a
C5 bump it attributes to acceptance recovering to 0.510 at that level
(`BENCH-C1-C6-DFLASH2.md:31`), and our acceptance stays flat at 0.394 instead, so
we get no bump. Same mechanism, one level up.

**Pass 1 versus pass 2 is a lesson about rounds, not about the machine.** At
`--rounds 1` each level is a single wave, and the two levels that moved most are
the two with the fewest requests: C1 read 40.5 tok/s at ratio 0.573 on one
request, and 25.2 at 0.299 over two; C2 read 28.5 on two requests and 39.2 over
four. From C3 up, where a round is three to six requests, the two passes agree to
within 3 %. **`--rounds 1` is not enough at C1 and C2; the recipe's `--rounds 2`
is the minimum, and even that is thin at C1.**

**The KV pool puts a ceiling on how far this table can be read, and it must be
said beside it.** Rank 0's log (reported by gx10-2's worker) records
`[kv_cache_utils.py:2274] GPU KV cache size: 295,230 tokens, Maximum concurrency
for 262,144 tokens per request: 1.13x` — **one full-length request and 13 % of a
second.** The recipe's C1-C6 table was taken at the 6 GiB pin with a 581,040-token
pool (`README.md`, results table); ours ran at the shipping 3.00 GiB pin. It did
not bind here because `bench_c1c6.py` sends ~50-token prompts, but **any real
long-context concurrency on this deployment queues rather than runs**, and the
C-levels above should be read as a decode-throughput screen, not as a statement
about serving many long-context users. E.2's single-stream numbers are the honest
comparison to the recipe's 46.9 tok/s.

**On the JIT, once more, because pass 1's C1 was partly cold.** The log shows
`_prepare_dflash_inputs_kernel` and `_topk_topp_kernel` compiling during
inference at 07:35:02-07:35:03 — the first seconds of pass 1's warm-up request.
Neither had ever been compiled, because every request before it ran at
temperature 0 and never took the top-k/top-p sampling path. **A temperature-0
warm-up does not warm a temperature-1.0 harness**, and that is worth knowing for
anyone who benches this engine in the other order. Pass 2 shows no compilation at
all.

#### E.4 The 30k-token prompt — the top-k patch past 24k holds, and the answer is right

**The prompt was built to be checkable, not merely long.**
`bench/24/gx10-1/mk-longprompt.py` writes 556 numbered maintenance records for a
six-legged machine, every field drawn from a fixed LCG seeded at 20260908, so the
file is byte-identical wherever it is regenerated and the model cannot coast on
repetition. One record carries a needle — a torque-sensor serial appearing
nowhere else — and the question asks for the serial, its record number, the leg
and the joint. The sizes are the server's own rather than an estimate: `POST
/tokenize` reports **29,927 tokens** for the document and puts the needle at
**token 25,911, 87 % of the way in and past the 24,576 mark where the SM121 top-k
patch engages**. With the chat template applied the request billed 29,940 prompt
tokens.

07:39:07-07:39:26Z, `max_tokens` 200, temperature 0, streamed:

| | |
|---|---|
| prompt tokens | **29,940** (needle at 25,911) |
| TTFT | **17.867 s** — 29,940 tokens of prefill, an implied **1,676 tok/s** |
| wall | **18.921 s** |
| completion tokens | 37, finish `stop` |
| tok/s over the wall | 1.96 |
| tok/s decode only | **34.14** (36 tokens over 1.054 s) |
| draft acceptance in the window | **44.4 %** (28 of 63), accept_len 4.11 tok/step |
| per-position p0..p6 | 89 / 67 / 56 / 33 / 22 / 22 / 22 % of 9 drafts |

**The reply is 118 characters, so quoting the first 200 quotes all of it:** `The
torque sensor serial number is TQ-7734-ANVIL, which appears in record 483. That
record concerns leg R1, coxa joint.`

Record 483 of `prompts/long30k.txt` reads *"Record 483. Leg R1, coxa joint...
serial number TQ-7734-ANVIL"*. **Serial, record number, leg and joint: four for
four, retrieved from token 25,911 of a 29,940-token context.** Long-context
retrieval past the patch boundary works on this checkpoint, and the highest
decode-only rate in all of Part E — 34.14 tok/s at 44.4 % acceptance — came from
this reply, because a short factual answer is the predictable kind of output the
recipe says drafts best.

**Rank 1's log during it: silent.** `14-rank1-docker.live.log` gains no line
between 07:35:03 and the end of Part E — no JIT warning, no indexer line, no
error. The whole of rank 1's attempt-3 log contains **zero** matches for `error`,
`traceback` or `exception`.

**Memory across it,** from `rank1-mem.csv`, the 1 Hz sampler, untouched:

| | MemFree | MemAvailable | SwapFree |
|---|---:|---:|---:|
| 07:39:06Z, before | 3.58 GiB | 4.82 GiB | 16.00 GiB |
| 07:39:25Z, after | 3.28 GiB | 4.52 GiB | 16.00 GiB |

**A 30k prefill cost 0.30 GiB of host memory on this rank and gave it straight
back**, and swap was never touched. Nothing came within two gigabytes of attempt
1's starvation.

#### E.5 Power, memory, and the fabric

From the two 1 Hz samplers started before rank 1 and left running throughout.
**gx10-2's power and memory are its worker's to report; every number here is rank
1 on this box.**

| window | samples | GPU power W min/mean/max | GPU util % min/mean/max | SM clock MHz mean | temp C max | MemFree GiB min/mean/max | MemAvailable GiB min/mean/max | SwapFree GiB |
|---|---:|---|---|---:|---:|---|---|---:|
| idle before E.2 (07:30:00-07:31:07Z) | 68 | 11.1 / 11.3 / 12.8 | 0 / 0 / 0 | 2411 | 46 | 2.58 / 2.90 / 3.08 | 4.14 / 4.20 / 4.24 | 16.00 |
| E.2 decode-bench (07:31:08-07:33:12Z) | 125 | 11.2 / 35.6 / 41.5 | 0 / 89 / 96 | 2499 | 63 | 1.86 / 2.42 / 2.61 | 3.09 / 3.66 / 4.16 | 16.00 |
| E.2 TTFT streams (07:33:48-07:34:26Z) | 39 | 13.2 / 36.9 / 42.2 | 0 / 92 / 96 | 2498 | 62 | 2.59 / 2.60 / 2.62 | 3.83 / 3.84 / 3.86 | 16.00 |
| E.3 pass 1, C1-C6 rounds 1 (07:35:02-07:38:14Z) | 193 | 13.1 / 39.5 / 44.3 | 0 / 90 / 96 | 2470 | 68 | 1.84 / 3.00 / 3.58 | 3.08 / 4.24 / 4.81 | 16.00 |
| **E.4 30k prompt (07:39:07-07:39:26Z)** | 20 | 13.6 / **63.6** / **72.7** | 0 / 86 / 96 | 2462 | 71 | 3.20 / 3.24 / 3.30 | 4.44 / 4.48 / 4.54 | 16.00 |
| E.3 pass 2, C1-C6 rounds 2 (07:39:47-07:46:08Z) | 382 | 13.8 / 41.6 / 45.5 | 0 / 94 / 96 | 2470 | **73** | 3.41 / 3.75 / 4.10 | 4.65 / 5.03 / 5.34 | 16.00 |
| idle after Part E (07:46:42-07:47:42Z) | 61 | 13.3 / 14.0 / 14.9 | 0 / 0 / 0 | 2405 | 61 | 3.58 / 3.68 / 3.70 | 5.20 / 5.32 / 5.34 | 16.00 |

Produced by `mk-e5-table.py` from `14-rank1-gpu.live.csv` and `rank1-mem.csv`;
the same table is saved at `14-power-table.md`.

**Read it as a shape.** Idle on this box is **11-14 W** at the GPU; a single
decoding stream costs about **36 W**; six concurrent streams cost about **42 W**.
**Single-stream decode and six-way concurrency draw within six watts of each
other**, which is the same story the tok/s tell from the other side: this
configuration is not compute-bound at decode on this box. **The one thing that
does move the power meter is prefill** — E.4's 30k-token prefill ran at 63.6 W
mean and **72.7 W peak, 1.7x anything else in Part E**, for nineteen seconds.
Peak temperature over the whole part was 73 C and SM clocks never dropped below
2.40 GHz, so nothing throttled.

**Host memory never became a risk.** MemFree ranged 1.84-4.10 GiB and
MemAvailable 3.08-5.34 GiB across every window, both *rising* through the part as
the engine settled (idle-before 2.90 GiB free, idle-after 3.68 GiB), and
**SwapFree stayed at exactly 16,777,212 kB — one distinct value across all
2,099 samples of `rank1-mem.csv`, so swap was never touched once.** That is the
direct contrast with attempt 1, where MemFree sat under 1 GiB for twenty minutes
with 16 GiB of swap unused.

**The fabric.** RDMA counters from
`/sys/class/infiniband/{rocep1s0f0,roceP2p1s0f0}/ports/1/counters/port_{rcv,xmit}_data`,
units of 4 bytes, differenced across each phase (`14-rdma-table.md`):

| window | s | NIC0 rcv GB | NIC0 xmit GB | NIC1 rcv GB | NIC1 xmit GB | total GB | mean Gb/s | NIC split |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **idle, no client traffic** (07:46:42-07:47:42Z) | 60 | 0.00 | 0.00 | 0.00 | 0.00 | **0.00** | **0.00** | n/a |
| E.2 decode-bench + TTFT streams (07:31:02-07:34:50Z) | 228 | 10.87 | 10.87 | 10.83 | 10.83 | **43.39** | 1.52 | 50.1 / 49.9 % |
| E.3 pass 1, rounds 1 (07:34:50-07:38:57Z) | 247 | 13.08 | 13.08 | 13.02 | 13.02 | **52.19** | 1.69 | 50.1 / 49.9 % |
| **E.4 30k prompt** + 3 `/tokenize` calls (07:38:57-07:39:47Z) | 50 | 11.46 | 11.46 | 11.45 | 11.45 | **45.82** | **7.33** | 50.0 / 50.0 % |
| E.3 pass 2, rounds 2 (07:39:47-07:46:08Z) | 381 | 26.62 | 26.62 | 26.51 | 26.51 | **106.26** | 2.23 | 50.1 / 49.9 % |

NIC0 is `rocep1s0f0`, NIC1 is `roceP2p1s0f0`.

Three things fall out of that table.

- **The idle row is exactly zero.** Not "small" — the four counters did not move
  by a single unit in sixty seconds with the engine healthy and `/health`
  answering. Every byte on this fabric during Part E is tensor-parallel traffic
  driven by a request, which makes the other rows clean measurements rather than
  estimates.
- **The merged-NIC decision is working, and this is the first proof of it under a
  serving engine.** The two NICs carry the traffic within **0.2 %** of each other
  in every window, and receive matches transmit to within **0.002 %** — the
  signature of a symmetric TP2 all-reduce spread over
  `NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0` with `NCCL_IB_MERGE_NICS=1`. Part C.1
  argued that choice from `ib_write_bw`; this is the same choice observed under
  GLM.
- **The fabric is not the limit on any number in Part E.** The busiest window ran
  at 7.33 Gb/s averaged over 50 s, and attributing essentially all of it to E.4's
  19-second prefill gives about **19 Gb/s** at the peak — against the **161 Gb/s**
  the task 17 plan measured for this pair with both NICs merged. **Roughly a
  tenth of the cable, at the most fabric-hungry thing Part E did.**

**NCCL bandwidth line: absent, and here is why.** `grep -inE 'busbw|bandwidth|GB/s|algbw'`
over rank 1's full log returns nothing, and the log contains **no `NCCL` line at
all** — the container runs at the recipe's default `NCCL_DEBUG`, and the ring and
bandwidth banner only prints at `INFO`. Raising it means restarting a serving
pair, which Part E does not get to do. **The RDMA counter table above is the
substitute, and it is measured on this box rather than reported by the library.**

#### An anomaly in the sampler files, found while reading them

**`rank1-gpu.csv` and `rank1-docker.log` on disk stop at 07:30:44Z and 07:29:29Z
respectively, while their writers keep running.** Both processes are alive and
healthy — `nvidia-smi ... -l 1` at PID 187982, `docker logs -f vllm_glm53` at PID
187981 — but `/proc/<pid>/fd/1` for each resolves to the original inode marked
`(deleted)`, with a write offset well past the size of the file now sitting at
that path. Something replaced both files at about 07:30Z by the
write-a-temp-and-rename route — `sed -i`, an editor, a `python open(...,'w')`;
they all unlink the original inode — so **the paths now hold snapshots frozen at
that moment while the live streams go on into unlinked inodes.**

**Nothing was killed, restarted or repaired.** The brief says leave the samplers
running and both are running. The live data is fully recoverable and was
recovered by reading `/proc/<pid>/fd/1`, which re-opens the underlying inode
under the file's own mode: `bench/24/gx10-1/14-rank1-gpu.live.csv` (1,902
samples, 07:16:15-07:47:42Z) and `14-rank1-docker.live.log` (87 lines) are the
complete streams, and **every GPU number in E.5 is computed from the live
snapshot, not from the stale path.** `rank1-mem.csv` is unaffected, because its
writer is a shell loop that re-opens the path on every append, which is why the
memory columns come straight from it.

**Whoever next stops these two samplers should copy `/proc/<pid>/fd/1` before
signalling them**, or seventeen minutes of GPU telemetry and the whole of rank
1's serving log go with the process.

#### What Part E says, in four lines

1. **It works.** 77 requests, zero failures, zero errors in the log, correct
   long-context retrieval, and the recipe's own harness completing every level.
2. **Single-stream decode is at 56 % of the recipe** (26.4 vs 46.9 tok/s on code)
   **and at 1.8x the best single-box number this repo has** (14.88 tok/s, task
   03).
3. **The cause is draft acceptance at roughly half the recipe's, uniformly**
   (0.33 code / 0.16 prose against 0.74 / ~0.33), with a per-position curve that
   collapses instead of staying flat. The abliterated checkpoint against a
   drafter trained on the stock model is the economical explanation; the clean
   test is a checkpoint switch, and that is Ryan's.
4. **At concurrency it does not matter** — C3, C4 and C6 land within 2 % of the
   published table — **but the 3.00 GiB pin means the pool holds 1.13 full-length
   requests, so long-context concurrency queues rather than runs.**

### The state left (attempt 3 serving)

**Part F is not done, and that is deliberate.** Ryan's word after Part E: *"I want
GLM running."* The pair is **left serving**; the teardown waits for his word. The
two 1 Hz samplers on this box are the orchestrator's to stop; **the container,
the `docker logs -f` follower and the logs stay up.** Read the note at the end of
Part E before stopping either sampler — their on-disk files are stale and the
live streams are only reachable through `/proc/<pid>/fd/1`.

| | on this box (`gx10-1`, rank 1) |
|---|---|
| container | `vllm_glm53` `e7b3e91389f3`, started 07:16:15Z |
| policy | `--restart no`, `--network host` |
| role | `--headless` worker rank; it binds nothing, the head serves |
| pin | `--kv-cache-memory 3221225472` (3.00 GiB), the recipe's shipping value |
| model | `--served-model-name glm-5.3-flash`, `--max-model-len 262144`, `--speculative-config` `dflash` at 7 draft tokens |
| robot's units | all five **stopped and disabled**; the restore list at the top of this file is unchanged and is not run until Ryan says |

**The exposure, which now outlives the bench it was ruled for.** The launcher
binds the OpenAI server to `0.0.0.0` inside `--network host`, so for as long as
the pair runs there is an **unauthenticated GLM-5.3-Flash open to the house LAN**
on `http://10.0.0.45:8000` (gx10-2 wired) and `http://10.0.0.46:8000` (gx10-2
Wi-Fi), as well as on the fabric at `http://192.168.200.2:8000`. No key, no
bearer token, no packet filter in front of it.

That bind was ruled a named exception to task 17 Part C.1 by the planning session
earlier in this file — gx10-2's Part B.4, the paragraph headed **"On #10 —
RULED, 2026-09-08. The `0.0.0.0` bind stands, as a named exception to task 17
Part C.1"** and its follow-on **"The exposure, stated rather than implied."** That
ruling bounded itself on three things, and **the first and third have now
changed**: it said the exposure "lives only as long as Part D through Part F,
hours not days", and that "**Part F must actually tear it down.** That is now the
security control, not a tidiness step." Part F is deferred on Ryan's word, so the
control the ruling named is not in place. The exposure paragraph applies for as
long as the pair runs, and the second bound — that the LAN is Ryan's house
network — is now the only one still standing. **This is recorded, not
re-litigated: leaving it up is Ryan's call and he has made it.**

**What a reboot of either box does.** Nothing comes back on its own —
both containers run with `--restart no`. Bringing the pair back is the full Part
D procedure, in order:

1. Ryan's ritual on both boxes immediately before launch: `drop_caches`, the swap
   cycle, `vm.swappiness=0`. **A reboot resets swappiness to 60**, as it did
   between attempts 1 and 2, so this is not optional.
2. Watchdogs armed on both boxes.
3. `bash bench/24/gx10-1/launch-rank1.sh` on this box first (rank 1).
4. gx10-2's rank 0 about 25 s later.

The index edit that attempt 3 needed — `model_mtp.safetensors` excluded from
`model.safetensors.index.json` so the MTP head is not loaded alongside the
DFlash2 drafter — **persists on disk on both boxes** and does not need redoing.
`bench/24/gx10-1/11-attempt3-index.txt` records it.

---

### Part F: the teardown, overtaken by a power loss

Ordered by the planning session on 2026-09-10, relaying Ryan's word: bring the
GLM pair down so DeepSeek V4 Flash can be tried on the pair as task 25. The
steps as written were to capture the container log, stop the container by id
once gx10-2 had stopped the head, remove it, stop the `docker logs -f` follower
by PID, and record MemFree. Raw:
`bench/24/gx10-1/attempt3/partF-teardown.txt`.

**None of the stopping was needed, because the box lost power at 2026-09-09
22:30:01Z.** `journalctl -b -1` ends mid-cron at that second with no shutdown
sequence at all — the last lines are a routine sysstat-collect and an anacron
`CRON` entry, and then nothing. `last -x` shows the boot with no matching
`shutdown` record, which is itself the evidence of an unclean stop. The box
stayed down about five hours and came back at **2026-09-10 03:32:15Z**
(`uptime -s`; `journalctl --list-boots` puts boot -1's end at 2026-09-09
22:30:01Z and boot 0's start at 2026-09-10 03:32:21Z). Docker reaped the
container when the daemon started: `FinishedAt=2026-09-10T03:32:25Z`,
`ExitCode=255`, `OOMKilled=false`. **The cause of the power event is not
knowable from this box and is not guessed at here** — it is Ryan's to explain.

**The engine was healthy to the end; it did not fail.** The last line of the
captured log is 2026-09-09T17:00:54Z, a benign `jit_monitor.py:135` warning
about Triton JIT-compiling `_gumbel_sample_kernel` during inference. There is
no error, no traceback, no exception, no NCCL failure and no OOM anywhere in
the log — `grep -inE 'error|fatal|traceback|exception|killed|abort|nccl.*(fail|timeout)'`
over all 103 lines returns nothing. The engine was serving real traffic that
afternoon: the two JIT-during-inference warnings, for
`BuildPrefillChunkMetadataKernel` at 2026-09-08T18:10:42Z and
`_gumbel_sample_kernel` at 2026-09-09T17:00:54Z, are prefill and sampling paths
reached only by a request. So the pair ran, serving, for about **1 d 15 h** —
from `/health` at 2026-09-08 07:29:12Z to the power loss — and the 5.5 hours of
log silence before the end were an idle engine, not a dying one.

**A finding worth carrying into task 25: the JIT cache mount was doing
nothing.** `/var/tmp/glm53-vllm-cache` was bind-mounted rw at `/cache` in the
container and is **4.0K** — empty. Meanwhile the log shows TileLang recompiling
the *same* kernel, `mhc_pre_big_fuse_with_norm_tilelang`, over and over across
the run — 07:35:16Z, 16:44:26Z, 16:44:46Z, 16:45:49Z, 16:48:22Z, 17:03:42Z and
17:09:07Z on 2026-09-08 alone — at about 4-5 s each time. Nothing was being
cached to that mount. Task 25's brief calls for "the JIT cache directory on
local disk"; on this evidence **the mount point alone is not enough.** Whatever
environment variable actually points TileLang and Triton at a cache was never
set, and that is worth settling before the DeepSeek run rather than after it.

**What was captured**, all frozen copies under `bench/24/gx10-1/attempt3/` and
all far under the 5 MB rule, so they stay in `bench/`:

| file | size | sha256 |
|---|---:|---|
| `rank1-docker.final.20260910T140600Z.log` (103 lines, full `docker logs --timestamps`) | 20,682 B | `eaeeda35dd12dcdbb119225251da406174670762061349f99ce72548c66439da` |
| `rank1-container-inspect.final.json` | 21,919 B | `660db75d0c0fd0836ced9fec9e25da53402b5fa98fe6e6d88b3776224c2ff8eb` |
| `partF-teardown.txt`, `exposure-check.txt`, `fabric-and-peer-reachability.txt` | — | — |

**`docker rm e7b3e91389f3` was NOT done — BLOCKED by the Claude Code auto-mode
classifier at 2026-09-10 14:07Z.** It was not retried and not worked around.
The container is still present in `docker ps -a` as `Exited (255)` with
`--restart no`, so it is inert and cannot come back on its own; it holds a
385 MB writable layer (virtual 31.6 GB). Removing it is a one-line follow-up
for whoever has the permission.

**Nothing needed stopping by PID: all four processes died with the host.**
`rank1-logs.pid` 261865 (the `docker logs -f` follower), `rank1-gpu.pid`
187982, `rank1-mem.pid` 187983 and `watchdog.pid` 187490 all read "not
running". The consequence matters for anyone reading the live files: the
samplers and the follower were killed mid-write, so those files are truncated
at whatever had been flushed — `rank1-docker.serving.log` last wrote at
2026-09-09 17:00:54Z. They are gitignored per `bench/24/gx10-1/.gitignore` and
stay that way; the frozen copy in `attempt3/` is the record.

**The state left**, measured at 2026-09-10 14:08:50Z:

| | after the power loss and reboot |
|---|---|
| memory | MemFree **118,738,376 kB (113.2 GiB)** of MemTotal 127,535,208 kB; MemAvailable 121,098,532 kB; swap fully free at 16,777,212 kB — against the 3.85 GiB MemFree the head recovered to during the run |
| GPU | no vLLM process; the only compute app is `/usr/libexec/gnome-remote-desktop-daemon` at 417 MiB; utilisation 0 %, power **10.76 W** idle |
| robot's units | all five `active=inactive enabled=disabled` — brain, tier-a-vllm, tier-b-vllm, tts-qwen3-vc, stt-nemo-speech. Unchanged: **the restore list at the top of this file is still not run and still waits on Ryan.** |
| disk | `/` 916G total, 461G used, **408G available**, 54 % |
| inputs | all survive, none need re-fetching: `/var/tmp/glm-5.3-flash-nvfp4` **185G**, `/var/tmp/models/GLM-5.3-Flash-DFlash2` **2.2G**, and the SM121 patch at `/home/ryan/patches/sparse_attn_indexer_kpool.py` |

**The exposure is closed — and it closed by accident, not by the control.** The
section above records that the planning session's ruling made Part F itself the
security control for an unauthenticated GLM-5.3-Flash bound to `0.0.0.0`.
Verified at 2026-09-10 14:09:19Z, all three addresses now refuse:
`http://10.0.0.45:8000/health`, `http://10.0.0.46:8000/health` and
`http://192.168.200.2:8000/health` each return curl code `000`, and a raw TCP
probe of `192.168.200.2:8000` gets **Connection refused** — refused, not
filtered, so gx10-2's rank 0 is down too rather than merely unreachable. The
endpoint was open on Ryan's LAN from 2026-09-08 07:29:12Z to 2026-09-09
22:30:01Z, about **1 d 15 h**, against the ruling's own bound of "hours not
days". **The window shut because the power went out, not because the teardown
ran; the ruling's named control never executed.** This is recorded, not
re-litigated.

**gx10-2 is up; only its rank 0 engine is gone.** From this box both arms
answer — `192.168.200.2` on the fabric at 0.877 ms avg and `10.0.0.46` on
Wi-Fi at 111 ms avg, 0 % loss on 2 packets each — and this box's default route
via `192.168.200.2` metric 100 is working, since outbound git went through it.
`bench/24/gx10-1/attempt3/fabric-and-peer-reachability.txt`. **Whether gx10-2
also lost power is that box's worker's to report, not ours**, and it is left to
them.

#### What this means for task 25

The box is clean and idle: 113 GiB MemFree, 408G free on `/`, a GPU at 0 % and
10.76 W with no vLLM process on it. The GLM checkpoint and the DFlash2 drafter
stay on disk, so a task 25 launch starts from the same inputs Part D did. The
one open item on this box is the blocked `docker rm e7b3e91389f3`. And the JIT
cache finding above should be settled before the DeepSeek launch, not after the
first slow run.

---

## gx10-2 (node 0)

Box: `gx10-2`, `192.168.200.2` on the fabric, `10.0.0.45` wired /
`10.0.0.46` Wi-Fi on the LAN. Kernel `6.17.0-1032-nvidia`.

### Restore list (gx10-2) — read this first

The robot's speech engines on this box are **stopped and disabled**, on
Ryan's word 2026-09-08: *"down for now, we're going to focus on GLM."* They
are **not started again until Ryan says so.**

**The units are no longer installed, and that changes the restore.** They
were installed with `systemctl --user link` — symlinks from
`~/.config/systemd/user/` into this checkout — and `disable --now` removed
the link symlinks along with the `default.target.wants` entries:

```
Removed ".../default.target.wants/{tier-b-vllm,tts-qwen3-vc,stt-nemo-speech}.service"
Removed ".../{tier-b-vllm,tts-qwen3-vc,stt-nemo-speech}.service"
```

All three now read `LoadState=not-found`. **`systemctl --user enable --now
<unit>` will therefore fail with "Unit not found"** — the link has to be
restored first. The full restore, in the chain order:

```bash
# 1. re-link the overlays into the user unit directory (deploy/gx10-2/README.md:241-244)
systemctl --user link /home/ryan/repos/Hexapod/deploy/gx10-2/tier-b-vllm.service
systemctl --user link /home/ryan/repos/Hexapod/deploy/gx10-2/tts-qwen3-vc.service
systemctl --user link /home/ryan/repos/Hexapod/deploy/gx10-2/stt-nemo-speech.service
systemctl --user daemon-reload

# 2. enable and start, in dependency order, each waiting for the one before
systemctl --user enable --now tier-b-vllm        # then http://192.168.200.2:8004/health
systemctl --user enable --now tts-qwen3-vc       # then http://192.168.200.2:8013/health
systemctl --user enable --now stt-nemo-speech    # then :18801 listening
```

The units gate each other on health at start, so `enable --now` in that order
is self-sequencing — but only on a *cold* start. Nothing re-sequences a unit
that is already running.

`HEXAPOD_BIND_ADDR` is `192.168.200.2` (the fabric). **If the fabric is down
when the robot is wanted back, set it to `10.0.0.46` in
`deploy/gx10-2/box.env` first** and the same commands apply — Wi-Fi is
reachable whenever the box is up, the fabric is one cable a person can
unplug. No firewall rule is involved on either address.

`gx10-1` restarts its brain separately; that is its worker's half.

**Why disabled and not merely stopped.** They were stopped for the bench at
03:06Z and **came back by themselves** when the box rebooted at 05:44Z,
holding 27.4 GiB of GPU during what was supposed to be a stopped-for-the-day
state. `stop` does not survive a reboot; `disable` does. Any future attempt
that assumes a stopped engine stays stopped across a crash is wrong on this
box, and this box has crashed twice in one day.

### Part A: the robot's services down

Stopped 03:06:53–03:07:06Z on Ryan's word, relayed by the planning session
("shut down the robot services for today") and given directly in this
session earlier the same night.

| unit | stop took | end state |
|---|---|---|
| `tts-qwen3-vc` | 1.763 s | `inactive` (`Result=success`) |
| `stt-nemo-speech` | 10.309 s | **`failed` (`Result=timeout`)** |
| `tier-b-vllm` | 1.041 s | `inactive` (`Result=success`) |

Stopped in dependency order — dependents first — so nothing was killed while
something still gated on it.

**The STT `failed` is expected and is not a fault.** `TimeoutStopSec=10` and
the engine does not exit on `SIGINT`, so systemd `SIGKILL`s it at the
deadline and records a timeout. 10.309 s is that ceiling to the millisecond.
This is task 21 D.1's bounded stop working as designed; the alternative was
the 60 s stop this box used to pay. It matters here only because a reader
scanning for red would otherwise stop on it.

| | before (03:06:44Z) | after (03:07:22Z) |
|---|---|---|
| `MemFree` | 80.8 GiB | **115.9 GiB** |
| `MemAvailable` | 86.1 GiB | 121.2 GiB |
| GPU resident | 4 processes, 26.5 GiB | **1 process, 459 MiB** |

35.1 GiB of memory returned and the GPU cleared but for **PID 13760, 459
MiB — the desktop session**, which the brief says to note and not kill. It
is noted: the recipe wants the whole box, and that 459 MiB is the one thing
on the GPU that this task does not free.

Engine ports `8004`, `8013`, `18801`: all gone.

### Part B: the inputs

#### B.1 The image — in, digest matched at every stage

```
$ docker manifest inspect -v ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2   # BEFORE the pull
Digest:  sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6
brief:   sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6
MATCH
```

Pulled 03:08:02–03:17:41Z (9 min 39 s), and the landed image checked
against its own metadata rather than against the pull's summary line:

```
RepoDigest:   sha256:4def0ef6…abe85a6
Image Id:     sha256:4def0ef6…abe85a6
Size:         14,204,578,186 bytes (13.23 GiB)
Architecture: arm64 / linux
```

**Registry-before-pull == pull output == landed `RepoDigest` == the brief.
Match on all four.** `bench/24/gx10-2/image.txt`.

The brief asks for the digest "recorded from the registry before the pull, as
task 17 did", and the reason task 17 did it is worth restating: reading the
digest only *after* a pull tells you what you got, not whether it is what was
published when you asked. The two readings bracket the download.

#### B.2 The checkpoint — BLOCKED, and not worked around

**`drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock` cannot be
downloaded by this box. It is a gated repository.**

```
$ hf download drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock \
      --local-dir /var/tmp/glm-5.3-flash-nvfp4
Warning: You are sending unauthenticated requests to the HF Hub.
Error: Access denied. This repository requires approval.
```

Asked the Hub directly what kind of block it is, rather than guessing from
the message:

| repo | gated | private |
|---|---|---|
| `drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock` | **`auto`** | no |
| `incoai/GLM-5.3-Flash-DFlash2` (drafter) | no | no |
| `RedHatAI/GLM-5.3-Flash-NVFP4` (recipe default) | no | no |

`gated=auto` means the terms have to be accepted once on the model's Hub
page, after which access is granted automatically — then a token. There is
no `HF_TOKEN` in the environment and no `~/.cache/huggingface/token` on this
box.

**This is Ryan's step, settled 2026-09-08:** accept the terms on the model
page with his Hub account, and place a read token in
`~/.config/hexapod/hf.env`, mode 600, **on both boxes** — `gx10-1`
downloads its own copy and is blocked identically. The file is handled the
way `speech-box.env` is: gitignored, never in a commit, a log, a results
file or a message.

**This box held at B.2 until the token was in place, then resumed.**

#### B.2 (resumed) — the checkpoint is down

Token in place at 03:26Z, `~/.config/hexapod/hf.env`, mode 600.

```
begin 2026-09-08T03:27:16Z
end   2026-09-08T03:55:20Z          28 min 04 s
185 GB on disk, 32 files, 11 safetensors shards
```

**The wired uplink was the limit and was saturated.** Measured mid-download
over a 20 s window: **121.9 MB/s on `enP7s7` = 975 Mb/s of 1000**, against
74.7 MB/s landing on disk. Nothing was worth tuning — `hf_transfer` is not
installed and would have bought nothing against a maxed gigabit link. This is
the number behind Ryan's decision to have `gx10-1` take its copy from this box
over the 200G fabric rather than compete for the same pipe.

#### What `config.json` says, reported before the shards finished

| field | value | why it matters |
|---|---|---|
| `quant_method` | **`compressed-tensors`** | **the launcher's ModelOpt guard does not fire.** No `ALLOW_MODELOPT`, no decision needed from Ryan |
| `format` | `mixed-precision` | the visual blocks are in `ignore` — the vision tower is unquantized |
| `config_groups.group_0.format` | `nvfp4-pack-quantized` | |
| `weights` | 4-bit float, group 16 | |
| `input_activations` | **4-bit float, group 16** | this is a **W4A4** build |
| `model_type` | `glm5_next` | |
| `architectures` | `Glm5NextForConditionalGeneration` | matches the recipe's arch exactly |

**Two things follow that shape what Part E should expect.**

The guard question is settled the good way. The launcher refuses
`quant_method=modelopt` because *those* builds emit intermittent corrupted
token IDs (vLLM #54150, 4/9/8 U+FFFD on a Hangul probe against 0/0/0). Ryan's
abliterated build is the same quantisation family as the recipe's own
recommended `RedHatAI/GLM-5.3-Flash-NVFP4`, so it takes the safe path on its
merits rather than by an override.

And it is **W4A4, not W4A16.** The README says of the RedHatAI default that
it "also quantizes activations to 4-bit (W4A4) where the weight-only builds
are W4A16, so expect a few points lower on hard reasoning — but the output is
**correct**." That sentence applies to this checkpoint too: it behaves like
the recommended default in both respects. Part E's numbers should be read
against the recipe's 46.9 tok/s at 74 % acceptance without expecting a
weight-only build's reasoning quality.

The 11th shard is `model_mtp.safetensors` — the MTP head, alongside
`model-00001..00010`.

#### The chat template

The launcher passes `--chat-template /models/glm-5.3-flash-nvfp4/chat_template_mm.jinja`
by explicit path, so this is required, not decorative; the README adds that
without it "image requests 500". Copied **alongside** the checkpoint's own
`chat_template.jinja` and `chat_template.thinking-off.jinja`, not over them —
they are the model author's files and this task did not create them.

```
chat_template_mm.jinja  8,907 bytes
sha256 e5762d409477a68783c262719330ee9b72790d124c3cf1baf2398985f2596d95  (identical to the repo's)
```

**The checkpoint was not switched and will not be.** The brief is explicit
that the switch is Ryan's, and the two ungated alternatives above make
switching easy enough to be tempting — which is exactly why it is written
down here instead of done.

#### B.2 verification — clean, and the memory behaved

```
files     : 32
LFS sha256 verified : 15 ok, 0 bad
non-LFS size checked: 17 ok, 0 bad
missing   : 0
bytes     : 197,881,253,306 (184.29 GiB) in 146.3 s = 1.35 GB/s
index     : /var/tmp/glm-5.3-flash-nvfp4/index.txt (32 rows)
exit 0
```

`bench/24/verify_checkpoint.py`, kept deliberately close to task 17 D.2's
including both of the things that file had to be fixed for. Both earned
their keep here:

- It accepts `lfs.sha256` **or** `lfs.oid` and **fails loudly** when a
  `.safetensors` shard carries neither. Task 17's first run read only `oid`,
  matched nothing, and printed `0 ok, 0 bad` with exit 0 — a verifier that
  verifies nothing and says so quietly. The `lfs_ok == 0` guard is still in
  this copy; 15 files were genuinely hashed, so it stayed silent.
- `posix_fadvise(DONTNEED)` after each file. **MemFree went 21.5 GiB at the
  start to 118.2 GiB at the end**, sawtoothing in between (19.1 → 15.7 →
  28.7 GiB over one 16 s sample) as each shard was read and then dropped.
  Without it, hashing 184 GiB on a box with 121 GiB of unified memory is the
  condition that killed two task 17 runs. The download had already driven
  MemFree to 21.5 GiB; the verification *returned* the memory rather than
  spending more.

`index.txt` is written **only** on a completely clean run. It is the artefact
`gx10-1` verifies its own copy against, so an index describing a tree this
box had not confirmed would be worse than no index at all. Copy kept at
`bench/24/gx10-2/index.txt`.

#### B.2 the fabric transfer to gx10-1

Ryan's change of plan: this box downloads alone on the saturated wired
uplink, and `gx10-1` takes its copy over the 200G fabric rather than
competing for the same pipe.

```
bench/24/serve_checkpoint.sh start
serving /var/tmp/glm-5.3-flash-nvfp4 on http://192.168.200.2:8099/  pid 82808
LISTEN 0 5 192.168.200.2:8099
```

Bound to the fabric address **only**, and checked rather than asserted:
`http://10.0.0.46:8099/index.txt` gets no answer at all. Part D's `0.0.0.0`
is a ruled exception for a container that is torn down; a file server serving
185 GB of model weights is not that, and there is no reason for it to be
reachable from the LAN.

Stopped by PID from a pid file, never by pattern — `pkill -f` has twice
killed the wrong thing on this box (`CLAUDE.md`, tasks 02 and 10). The script
also refuses to start without `index.txt` present, so it cannot serve an
unverified tree by accident.

**A caution I gave `gx10-1` twice was wrong, and it corrected me.** I said
`python3 -m http.server` is single-threaded, so its parallel streams would
serialise and a busy shard would look like a stall. It is not:
`http.server` has used `ThreadingHTTPServer` since Python 3.7, and all four
of `gx10-1`'s streams were served at once. The number below is therefore
four untuned TCP streams against one Python process — **a floor, not a
ceiling**. The range-request half of the caution stands: this server answers
`200`, not `206`, so resume is unavailable and a broken stream means
refetching that whole file.

#### The transfer, measured on both ends

`gx10-1` pulled all 32 files, 197,881,253,306 B, in **192.4 s**
(04:00:07–04:03:20Z):

| | |
|---|---|
| payload | **1,028.7 MB/s = 8.23 Gb/s** |
| on the wire (`rx_bytes` on its `enp1s0f0np0`) | +199.49 GB = **8.30 Gb/s** |
| mid-transfer 10 s sample | 738 MB/s |

**Against the 975 Mb/s this box measured on the wired uplink, the fabric
carried the same 184 GiB about 8.4× faster: 192 s against my 28 minutes.**
That is the whole of Ryan's plan change, measured. It is also well under the
fabric's 200 Gb/s — one unthreaded-by-design Python process serving files is
the limit here, not the link, and nothing about this number says anything
about what NCCL will get.

`gx10-1` verified three ways with 0 bad at every stage: `index.txt` against
its own Hub list before a byte moved (32/32 names and sizes), its local
sha256 against `index.txt` (15 hashed, 17 size-only), and its local files
against the Hub's own LFS hashes with the task 17 checker (15/15, 17/17, 0
missing). Its `config.json` reading matches this box's, with more detail
than mine: `group_0` W4A4 on the routed experts of layers 3–44, `group_1`
W8A8 on layer 45 (MTP), the rest BF16.

#### Stopping the server, and what it left behind

```
04:10:25Z  stopped pid 82808   port 8099 closed
MemFree after the stop: 1.87 GiB      Cached: 119.2 GiB
```

**Serving 185 GB pulled all of it into page cache**, because `http.server`
does no `fadvise` — MemFree fell to **1.87 GiB**, lower than at any point in
this task and lower than the 6.7 GiB that got two task 17 background jobs
killed. This is why the server had to come down before Ryan's ritual rather
than after: `drop_caches` would otherwise have been fighting the transfer's
own cache.

Recovered with the repo's own userspace tool, no sudo and nothing deleted:

```
python3 deploy/drop-pagecache.py /var/tmp/glm-5.3-flash-nvfp4 /var/tmp/models/GLM-5.3-Flash-DFlash2
fadvise DONTNEED on 12 files, 186.4 GiB of file
MemFree  1.8 -> 114.2 GiB      Cached  113.7 -> 1.6 GiB
```

Task 04's finding is why this mattered rather than being tidiness: **CUDA's
idea of free memory on GB10 follows `MemFree`, not `MemAvailable`**, so the
next CUDA context can fail with `cudaErrorMemoryAllocation` against memory
that is merely reclaimable. Launching a 185 GB model with 1.87 GiB of
`MemFree` would have been the first thing to blame the recipe for.

#### B.3 The drafter — in

```
incoai/GLM-5.3-Flash-DFlash2 -> /var/tmp/models/GLM-5.3-Flash-DFlash2
2.2 GB, 18 files, config.json + model.safetensors
```
2.2 GB matches the recipe's stated size.

#### B.4 The SM121 patch — in, and byte-identical

```
docker/sparse_attn_indexer_kpool_sm121.py -> ~/patches/sparse_attn_indexer_kpool.py
sha256 8a3ecfb0bab2441dd7417ed00a10d142191496149f88e5fe79fcfaea4b160980  (both)
46,355 bytes
```

#### B.5 The repo

```
github.com/tonyd2wild/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark
commit 050081dc41ce6edd4d3f15fa19dc3410ba4210e3   (2026-09-02T13:55:35-04:00)
~/build/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark
```

`chat_template_mm.jinja`, sha256
`e5762d409477a68783c262719330ee9b72790d124c3cf1baf2398985f2596d95`, is in
the repo and gets copied into the weights directory once the weights exist.

#### What the launcher needs adapted to this fabric

Read from `launch-glm53-vllm-tp2-dflash2.sh` at `050081d`. Everything below
is a real difference between the shipped script and this pair, not a
preference.

| # | the launcher ships | ours must be | why |
|---|---|---|---|
| 1 | `HEAD_IP=192.168.192.2` | `192.168.200.2` | their fabric, not ours |
| 2 | rank 0 `192.168.192.2`, rank 1 `192.168.192.4` | rank 0 `192.168.200.2` (gx10-2), rank 1 `192.168.200.1` (gx10-1) | our /30s |
| 3 | `NCCL_IB_HCA=rocep1s0f0` | `rocep1s0f0,roceP2p1s0f0` | the QSFP cage is **two** virtual NICs on two PCIe domains; one cable, both up. Task 17: ~98 Gb/s with one, 161 Gb/s with both |
| 4 | `NCCL_IB_MERGE_NICS=0` | `1` | the setting that buys that +64 % |
| 5 | `NCCL_IB_GID_INDEX=3` | **unset** | the pin is *wrong on this pair*, not merely risky — see below |
| 6 | `NCCL_IB_ADDR_RANGE=192.168.192.0/24` | `192.168.200.0/22` | must cover both `192.168.200.0/30` and `192.168.201.0/30` |
| 7 | `NCCL_SOCKET_IFNAME=enp1s0f0np0` (+ GLOO/TP/MN) | correct on gx10-2; **must be re-read on gx10-1** | the recipe's own warning is that wrong NIC names fail *silently*; the task 17 plan says not to assume `rocep1s0f0`, and that applies to netdevs too |
| 8 | `MODEL_HOST_PATH=/var/tmp/models/GLM-5.3-Flash-NVFP4-redhat` | `/var/tmp/glm-5.3-flash-nvfp4` | **the shipped default does not match the recipe's own README or our brief.** Setting it explicitly is not optional |
| 9 | refuses a ModelOpt checkpoint unless `ALLOW_MODELOPT=1` | see below | Ryan's abliterated build may trip this |
| 10 | `--host 0.0.0.0` for the API server | a decision, see below | this box's standing rule is never `0.0.0.0` |

**On #5 — the GID pin is demonstrably wrong here, and it would have failed
silently.** Task 17 recorded this hazard as drift (indexes moving 3→4 within
30 minutes). On this pair it is worse than drift: **the two boxes do not
have the same GID table**, so no single pinned value can be right at both
ends.

`gx10-2`, `rocep1s0f0` port 1, read 2026-09-08:

```
idx 0  fe80::32c5:99ff:fe3f:0300   IB/RoCE v1
idx 1  fe80::32c5:99ff:fe3f:0300   RoCE v2
idx 2  ::ffff:c0a8:c802            IB/RoCE v1     (= 192.168.200.2)
idx 3  ::ffff:c0a8:c802            RoCE v2        (= 192.168.200.2)
```

`gx10-1`, same device, reported by its worker after re-reading its own box:
**index 3 is an IPv6 link-local GID** — the kernel added a stable-privacy
`fe80::` to each of its fabric NICs, which pushes the IPv4-mapped entries
later, and its IPv4 RoCE v2 GID is at **index 5**.

So the recipe's `NCCL_IB_GID_INDEX=3` is exactly right on this box and
exactly wrong on the other. Pinning it would hand rank 0 its IPv4 RoCE v2
GID and rank 1 a link-local IPv6 one, and the task 17 plan's finding is that
this hangs the TP handshake *silently* rather than erroring — a first boot
that looks like the recipe's documented 36 minutes of JIT tuning and never
ends. With the watchdog patience of 60 minutes the brief sets, that is an
hour lost to a one-line default.

Left unset, NCCL picks the matching RoCE v2 GID per device on each box.

**This is the concrete case for the rule the two workers followed: each box
re-read its own names rather than copying the other's.** gx10-1 confirmed
`ibdev2netdev` and `ip -br a` match `gx10-2`'s exactly — so `env.sh` needs no
per-box NIC changes — and in the same pass found the one thing that is *not*
symmetric. Had either of us assumed, the asymmetry that matters would have
been the one nobody looked at.

**On #9, and it is the one to read before launching.** The launcher refuses
to start if the checkpoint's `quantization_config.quant_method` is
`modelopt`, and its own comment gives the reason: those builds emit
intermittent corrupted token IDs (vLLM #54150), measured at 4/9/8 U+FFFD on
a Hangul probe against 0/0/0 for the RedHatAI build, and the corruption "is
nearly invisible in English prose and only bites inside tool-call blocks, so
it will not announce itself at boot." The comment names "the legacy/
abliterated builds" as the case for overriding `MODEL_HOST_PATH`.

Ryan's chosen checkpoint is an abliterated build. **Whether it is a ModelOpt
quant cannot be known until it downloads**, and the brief already says to
stop rather than switch if it corrupts tokens where the recipe warns.
`ALLOW_MODELOPT` is therefore deliberately **not** set in `bench/24/env.sh`.
If the guard fires, that is a decision for Ryan with this paragraph in front
of him, not a flag for a worker to add at 3am.

**On #10 — RULED, 2026-09-08. The `0.0.0.0` bind stands, as a named
exception to task 17 Part C.1.**

The launcher binds the OpenAI server to `0.0.0.0` inside `--network host`.
Task 17 C.1 set the rule that engines on this box bind one named interface
and never `0.0.0.0`. The planning session ruled the bind stands for this
bench container: it is torn down in Part F rather than being a service, and
the three-address need is real — the brief wants node 0 reachable on
`10.0.0.45`, `10.0.0.46` and the fabric at once.

**The exposure, stated rather than implied.** For as long as the bench runs,
**an unauthenticated GLM-5.3-Flash is open to the LAN on `:8000`.** No key,
no bearer token, no filter in front of it — and since 2026-09-07 there is no
packet filter on this box at all (ufw disabled, the nftables ruleset does
NAT and MSS clamping only). That is a wider exposure than the three speech
engines ever had: those were keyed in task 22, and this is not. Anything on
`10.0.0.0/24` can send it prompts and spend the pair's GPU for the day.

Three things bound it, and they are the reason the ruling is reasonable
rather than the reason it is free:

- it lives only as long as Part D through Part F, hours not days;
- the LAN is Ryan's house network, the same judgement task 17 C.1 recorded
  for the speech engines before they were keyed;
- **Part F must actually tear it down.** That is now the security control,
  not a tidiness step, and it is why teardown is an acceptance criterion.

If the bench ever becomes something that outlives a session, this exception
expires with it and the model wants a key the way the engines got one.

**Two things that need no adaptation, worth recording because they were
checked.** The launcher already runs `docker run --gpus all -d --name
vllm_glm53 --restart no` — **no `--rm`**, so tonight's lesson about a hang
leaving its log is already satisfied by the shipped script. And it uses
`--network host`, so the container publishes no ports and Docker's NAT
chains are not involved at all — the `flush ruleset` hazard from tonight's
first incident cannot touch this bench.

### Part C.1: the NCCL environment

`bench/24/env.sh`, 87 lines, identical on both boxes except `NODE_RANK` and
`VLLM_HOST_IP`. Every line that differs from the recipe carries a `CHANGED:`
marker and its reason inline, so the diff against the shipped launcher is
readable from the file itself. `bash -n` clean.

MTU stays 9000 on both ends. The recipe says 1500 is fine; ours is jumbo and
verified end to end (`ping -M do -s 8972` between the boxes), and nothing in
NCCL needs telling.

---

### Part F (partial): the speech engines disabled, 2026-09-08 05:57Z

Ryan: *"down for now, we're going to focus on GLM."*

```
systemctl --user disable --now tier-b-vllm tts-qwen3-vc stt-nemo-speech
```

| | before 05:57:05Z | after 05:57:29Z |
|---|---|---|
| `MemFree` | 79.3 GiB | **116.0 GiB** |
| GPU processes | 4 — 21,186 + 5,605 + 1,094 + 431 MiB | **1 — the desktop's 431 MiB** |
| listeners on 8004/8013/18801 | three | none |
| unit state | all `active`, all enabled | all `inactive`, all `not-found` |

36.7 GiB of host memory and 27.9 GiB of GPU returned. The `vllm_glm53`
container remains `Exited (255)` and did not restart — `--restart no`.

**`disable` did more than intended, and the restore list above is written
for what it actually did.** These overlays are installed by
`systemctl --user link`, so `disable` removed the link symlinks themselves,
not just the `default.target.wants` entries. All three units are now
`LoadState=not-found`, and the obvious restore line —
`systemctl --user enable --now <unit>` — **would fail with "Unit not
found"**. The link step has to come first. That is recorded at the top of
this file rather than here, because that is where someone restoring the
robot will look.

Nothing else of the bench came up after the reboot, and nothing is running
on this box now.

---

### Part D: attempt 1 — the pair locked both boxes. Not launched again.

**One failure, recorded. No relaunch.** The recipe's README:315 and the brief
both say two consecutive unexplained deaths means stop; this is one, and a
straight retry would wedge at the same point because nothing would have
changed. Attempt 2 is a later session with Ryan present.

#### Timeline, rank 0 on `gx10-2`

Container `9b286006ab14`, launched 05:05:48.047Z. Times from
`bench/24/gx10-2/attempt1/rank0-docker.log` (115 lines, complete) and the
1 Hz sampler (`boot-samples.tsv`, 690 rows). `SwapUsed` is **0.00 GiB on
every single sample**.

| time | phase | MemFree | GPU held | swap used |
|---|---|---|---|---|
| 05:05:48 | launch | 114.8 GiB | 472 MiB | 0 |
| 05:06:54 | config resolved, eager mode | 110.3 GiB | 472 MiB | 0 |
| 05:07:58 | **weights land** | **3.4 GiB** | 92,785 MiB | 0 |
| 05:10–05:13 | oscillating through load | 0.67–7.34 GiB | 92,785 MiB | 0 |
| 05:14:22 | **MoE marlin repack spike**, 72 % GPU, 35.6 W | 1.0 GiB | 98,365 MiB | 0 |
| 05:14:23–29 | NCCL 2.30.7+cuda13.3; TileLang kernels compile | | | 0 |
| **05:16:27** | **KV allocated** — "Initial free memory 107.69 GiB, reserved 6.0 GiB … as specified by `kv_cache_memory_bytes`"; 593,005 tokens, 2.26× concurrency at 262,144 | 2.5 GiB | 100,214 MiB | 0 |
| 05:16:30–34 | spec-decode rejection warmup, router GEMM warmup | | | 0 |
| **05:16:39** | **FlashInfer autotuning starts** | | 103,034 MiB | 0 |
| 05:16:39 → 05:38:56 | **nothing. GPU 0 %, 12.0 W, MemFree 0.78–0.8 GiB, flat for 22 minutes** | 0.8 GiB | 103,034 MiB | **0** |
| 05:18:29 → 05:40:03 | the only log output: `shm_broadcast: No available shared memory broadcast block found in 60 seconds`, ×17 | | | 0 |
| 05:39:20 → 05:40:58 | journal fills with `Under memory pressure, flushing caches` every few seconds | | | 0 |
| ~05:41 | box unresponsive — kernel answering pings, SSH dead at banner exchange | | | |
| 05:44:52 | Ryan hard-powered it off; boot | | | |

**It is not the marlin repack.** The repack completed at ~05:14 and the KV
pool allocated cleanly at 05:16:27. The box wedged **after** that, inside
**FlashInfer autotuning** — the last line the engine ever wrote was
`[Autotuner]: Autotuning process starts ...`.

`docker inspect`: `exit=255`, **`OOMKilled=false`**, finished 05:45:00Z —
i.e. killed by the power-off, not by Docker or the kernel's OOM killer.
There is **no OOM-kill, no hung-task, no NVRM and no UVM line anywhere in
`journalctl -b -1 -k`**; the only NVRM entry is the module load at boot. The
kernel never got as far as the OOM killer — it was thrashing on cache
reclaim, and the journal stopped because it could not write.

**The desktop session held GPU memory throughout on both boxes** — 472 MiB
here. The brief says to note and not kill it, and it is noted; it is also
0.4 % of the problem and not the cause.

#### What the recipe's own documents say about exactly this

`docs/GB10-KV-MEMORY-LADDER.md` is this failure, written down before we hit
it. Its ladder, measured on the authors' own pair:

| KV pool | tokens | their outcome |
|---|---|---|
| **4.14 GiB** (vLLM's own profiler suggestion) | 507,041 | **WORKS — every time, 3/3** |
| 5.5 GiB | 672,606 | allocated on head, worker died (NVRM OOM) |
| 6.5 GiB | 796,779 | died — NVRM OOM on head |
| 7.5 GiB | 920,953 | a rank died every time |

**We ran 6.0 GiB / 593,005 tokens — inside the band where 5 of their 5
attempts at ≥5.5 GiB died, and 0 survived.** The launcher pins it:
`kv_cache_memory_bytes: 6442450944`.

The mechanism they document is precisely what the sampler recorded:

> "GB10 has no VRAM: every GPU allocation is host-DRAM through the NVIDIA
> kernel driver. The driver's allocation path **fails fast instead of
> reclaiming clean page cache** — it needs the request covered by *truly
> free* pages (MemFree), not 'available' ones. Live sampling during our
> boots showed MemFree oscillating at **0.7–4.4 GiB** through shard load."

Ours oscillated at **0.67–7.34 GiB** and then pinned at **0.8 GiB**. Their
successful 4.14 GiB allocation "squeaked through riding a concurrent ~4.4 GiB
kernel reclaim."

And the trap that makes the log reassuring while this happens:

> "since vLLM PR #35356, integrated-GPU 'free memory' is
> `psutil.virtual_memory().available` — which **includes reclaimable page
> cache**. So vLLM reports ~109 GiB free and suggests KV sizes the driver
> then can't deliver."

Our line reads **"Initial free memory 107.69 GiB"** with 2.5 GiB of MemFree
actually free. That number is the lie the ladder's title refers to.

`docs/OPEN-PROBLEMS.md:127-136` names the sharpest edge, and it is the one we
walked into:

> "when `kv_cache_memory_bytes` is set, vLLM **still runs the profile pass**
> but never subtracts the measured peak, and **`--gpu-memory-utilization` is
> ignored entirely**. You get exactly the pool you asked for, with no
> headroom reserved for a real forward pass. … We reproduced it at 7.5 GiB,
> at 300K context, at 700K context, and at **12 GiB (which locked the
> node)**."

So `gpu_memory_utilization: 0.85` did **nothing** on this boot. There was no
host-side headroom reserved at all, which is why 0.85 of 121.6 GiB is the
wrong arithmetic to reach for: the flag was inert. What actually governed was
`kv_cache_memory_bytes: 6.0 GiB` taken verbatim out of ~0.8 GiB of genuinely
free host memory, and "locked the node" is their phrase for our outcome.

#### The one change for attempt 2

**Remove the `kv_cache_memory_bytes` pin and let vLLM's profiler size the KV
pool — or, if a number must be pinned, pin 4.14 GiB.** Nothing else on the
list is the cause. A lower `gpu_memory_utilization` cannot help because the
flag is ignored while the pin is set; a shorter `max_model_len` reduces
concurrency rather than the allocation, since the pool is a fixed byte count;
and the desktop's 472 MiB is noise against a 6 GiB request made from 0.8 GiB
of free memory. The ladder's rule 1 is unambiguous — *"Take vLLM's suggested
`--kv-cache-memory` verbatim. Every larger value we tried died"* — and its
mechanism section says of that number, *"Use that number. It is not
advisory."* We never even saw the suggestion, because the pin suppressed it;
the first thing attempt 2 should capture is what the profiler actually
proposes on this pair.

Worth pairing with it, though it is a second change and needs Ryan: the
recipe ships `cache_flusher.sh`, which holds `Cached` under 40 GiB through
the load and "demonstrably improves the allocation's odds and costs
nothing". It runs `echo 3 | sudo tee /proc/sys/vm/drop_caches` in a loop, so
it is **sudo and therefore Ryan's**, not a worker's. Our `Cached` sat at
3.4–14.9 GiB rather than saturated, so it may matter less here than it did
for them — but it is free.

#### The watchdog that should have fired at 05:14Z

**Rule for attempt 2: the abort must never be the power button again.**

A worker-side watchdog, running on each box beside the container:

> If `MemFree` stays **below 2 GiB** while GPU utilisation is **0 %** for
> more than **60 consecutive seconds**, declare the boot dead: capture
> `docker logs` from both ranks to files, then stop both containers **by
> id**, and report. Do not wait for the 60-minute patience.

Against attempt 1's samples this fires at about **05:17:40Z** — one minute
into the flat stretch that began at 05:16:39 — instead of the box dying at
05:41 and being hard-powered at 05:44:52. **It would have saved 27 minutes,
two hard power-offs, and both boxes' uptime**, and it would have left the
containers stoppable so `docker logs` came from a live daemon rather than a
post-reboot corpse.

The two conditions together are what make it safe: MemFree alone is normal on
this box during a healthy load (it dipped to 0.67 GiB at 05:12:07 while the
GPU was still working), and GPU-idle alone is normal between phases. It is
the **conjunction held for a minute** that means the driver is refusing
allocations and nothing will progress. The 60 s threshold is longer than any
legitimate idle gap in attempt 1's log — the longest was the 12 s between
`kernel_warmup` and the autotuner.

This is worth building before attempt 2 rather than after it.

---

### Part D: attempt 2 — got further, starved in the same place. Bench stopped.

**Two failures. Stopped, per the recipe's own limit and the brief.**

The 4.14 GiB pin was a real improvement and not the answer. Attempt 2 passed
every point attempt 1 died at, then starved a few minutes later at the same
0.67 GiB of MemFree.

#### Timeline, rank 0, container `0375c1d4fa61`

| time | phase | MemFree | GPU held |
|---|---|---|---|
| 06:13:01 | launch (54 s after gx10-1's rank 1) | 115.6 GiB | 439 MiB |
| 06:14:05 | weights begin, `Checkpoint size: 184.26 GiB`, EXT4, auto-prefetch off | 9.8 GiB | 92,752 MiB |
| **06:20:15** | **weights loaded — "Model loading took 90.77 GiB and 374.255739 seconds"** | 1.6 GiB | 98,332 MiB |
| 06:21:5x | NCCL 2.30.7+cuda13.3 | 1.7 GiB | |
| **06:22:26** | **KV allocated at 4.14 GiB — 407,213 tokens, 1.55× at 262,144** | 2.7 GiB | 101,181 MiB |
| **06:22:31** | `[Autotuner]: Autotuning process starts ...` — **attempt 1's last words** | | 102,703 MiB |
| **06:23:58** | **`[Autotuner]: Autotuning process ends` — 87 s. Attempt 1 never reached this.** | 2.3 GiB | 103,023 MiB |
| 06:24:00–04 | TileLang kernels compile | | |
| 06:25:05 | API server setup: supported tasks, tool choice, chat template format | 0.85 GiB | 103,769 MiB |
| **06:25:05** | **last line the engine ever wrote** | | |
| 06:25:18 → 06:37:03 | GPU frozen at 103,769 MiB, 0 %, ~11.7 W, **MemFree 0.67–0.69 GiB**, swap used **0.00 GiB** | | |
| ~06:50 | SSH timing out at banner exchange; Ryan hard-powered the box | | |
| 06:50:54 | container `finished`, `exit=255`, **`OOMKilled=false`**, no error string | | |
| 06:52:34 | boot | | |

`docker logs` on the exited container returns the same **126 lines** the
follower captured, so nothing was lost and nothing more was ever written. No
NVRM, no Xid, no OOM-kill and no hung-task in `journalctl -b -1 -k`.

**What attempt 2 bought:** the autotuner, which starved attempt 1 for
twenty-two minutes, completed in **87 seconds**. The pin was a real cause.
It was not the only one.

#### Why the watchdog did not fire — and it is my design that was wrong

MemFree was under 2 GiB with the GPU at 0 % continuously from **06:25:12 to
at least 06:37:03**, twelve minutes against a 180 s hold. It should have
fired at ~06:28:12. It did not, and the reason is in the sampler's own
timestamps:

```
06:25:12    <- 1 Hz
06:25:18    <- 6 s later
06:30:33    <- 5 min 15 s later
06:37:03    <- 6 min 30 s later
```

**The watchdog counts loop iterations and assumes one iteration is one
second.** Under this failure that assumption is exactly backwards: the box
was starving every userspace process including the watchdog, so its
iterations stretched from 1 s to minutes. It needed 180 consecutive ticks
and could only manage a handful in twenty-five minutes. Its `nvidia-smi`
call each tick would have blocked on the same pressure.

So the abort I built to replace the power button was defeated by the very
condition it existed to catch, and the power button was the abort again.

**The fix is one line of logic, not a longer hold: compare wall-clock
timestamps, not tick counts.** Record the time the bad condition first
became true and fire when `now - first_bad >= HOLD` regardless of how many
iterations happened in between. That version fires at 06:28:12 on this
exact trace, having ticked perhaps five times. A watchdog for a
memory-starvation failure must not itself depend on being scheduled
promptly, and mine did.

Widening 60 s → 180 s mid-run was still right — it prevented a false abort
at 06:21:50, where a healthy boot held the condition for **59 seconds**
while TileLang compiled on the CPU — but it addressed the wrong axis. Both
changes are needed: wall-clock accounting *and* a hold longer than the
longest legitimate pause.

#### What differs between this head and the recipe author's

Ryan's question, answered as directly as the evidence allows.

**The likeliest single answer is that we took their number instead of their
method.** `4.14 GiB` is not a constant of the GB10 platform; it is what
*their* profiler computed for *their* configuration, and the ladder's rule
says so in the imperative — "Take vLLM's suggested `--kv-cache-memory`
verbatim… **Use that number. It is not advisory.**" Our configuration is not
theirs: an abliterated 184.26 GiB checkpoint carrying an extra
`model_mtp.safetensors` head against their RedHatAI build, DFlash2 at k=7,
262,144 context, and 90.77 GiB of weights per rank against the ~96.6 GiB
they quote — different enough that our profiler's number would differ, and
we never obtained it. **Our log proves we cannot obtain it while the pin is
set:** vLLM says "reserved 4.14 GiB … **and skipped memory profiling**",
and tells you to read the suggestion from "the previous run where
`kv_cache_memory_bytes` is suggested" — a run without the pin. We have never
had one.

Beyond that, three named differences, in the order I would weigh them.
**The cache flusher we did not run**: the ladder credits
`cache_flusher.sh`, holding `Cached` under 40 GiB through the load, with
making the previously impossible 7.5 GiB allocation succeed, and calls it
free — we skipped it because it needs `sudo`, though our `Cached` was
already only 3.4 GiB at the wedge, so it may buy less here than it did for
them. **The desktop session**: 439 MiB of GPU and its host-side footprint,
present on both our boxes and absent from a headless node; small, but at
0.67 GiB of MemFree nothing is small. **The MTP shard**: `model_mtp.
safetensors` is loaded alongside a DFlash2 drafter, two speculative
mechanisms where the recipe's `Glm5NextMTPModel` note suggests one — the
ladder observes that dropping the MTP draft head "frees ~5 GiB and its
allocation pressure", which at our margins is the difference between 0.67
and ~5.7 GiB free. What is *not* different is swap: **0.00 GiB used across
all 952 samples of attempt 2**, as in attempt 1, so `vm.swappiness=0` again
gave a valve nothing ever opened.

And the ladder itself records that their own success was not clean: "in
**all four** of our v9 TP2 boots (KV 7.5 GiB ×3 and the proven 4.14 GiB ×1)
a rank died silently ~60–90 s after its load completed — exit code None, no
NVRM error, no OOM-kill, nothing in dmesg." **Our rank 0 wrote its last line
78 seconds after the KV allocation and then died silently with exit 255, no
NVRM, no OOM-kill and nothing in dmesg.** We may not be failing differently
from the authors at all; we may be reproducing the failure they documented
and did not solve.

#### State after the reboot

The disable held: all three speech units `inactive` and `LoadState=not-found`.
Nothing of the bench came up — the container is `Exited (255)` and did not
restart, and the GPU holds only the desktop's 439 MiB.

---

### Part D: attempt 3 — GLM-5.3-Flash is serving. Boot 11 min 50 s.

Ryan's decision to go past the two-failure line, recorded as his: *"I want GLM
running."* It runs.

```
07:17:11  launch (56 s after gx10-1's rank 1)
07:24:08  weights, 90.77 GiB in 374.86 s -- 10 shards, checkpoint 177.16 GiB
07:25:5x  NCCL 2.30.7+cuda13.3
07:26:13  KV 3.0 GiB -> 295,230 tokens, 1.13x concurrency at 262,144
07:26:18  [Autotuner]: Autotuning process starts    <- attempt 1's last line, ever
07:27:42  [Autotuner]: Autotuning process ends, 84.3 s
07:28:46  init engine (profile, create kv cache, warmup model) took 278.04 s
07:29:01  Available routes / Started server process / Application startup complete
07:29:12  GET /health 200 from 192.168.200.1 -- rank 1 confirming the head over the fabric
07:29:29  smoke: 2 + 2 = 4
```

#### Which of the three changes was the lever, measured

Two were inert and one moved it, which is worth recording precisely because
the inert two were the ones the plan was named for.

| change | effect | verdict |
|---|---|---|
| InstantTensor removed | it was never there — neither the v11 launcher nor either rendered command carried `--load-format`; `load_format=auto` in both attempts | **nothing to remove.** The recipe's instanttensor fix belongs to its v9 lane |
| MTP head dropped from the load | read 184.26 → **177.16 GiB**, shards 11 → **10**; resident weights **90.77 GiB in both attempts, identical to the byte**; load 374.26 → 374.86 s | **a read, not residency.** gx10-1 established from the image's own `load_weights` that layer 45's tensors are read and discarded, and the numbers confirm it: no memory saved, no time saved |
| KV pin 4.14 → 3.0 GiB | GPU **103,769 → 102,579 MiB**, a **1,190 MiB** return against 1.14 GiB predicted; MemFree recovered to **3.85 GiB** after warmup, the highest since the weights landed | **this was the whole of it** |

**The head was about a gigabyte short, twice.** I argued before launch that
1.1 GiB might not be a big enough lever against a shortfall the ladder blames
on total weights per rank. That was wrong, and wrong in the good direction —
recorded here rather than quietly dropped, because the reasoning behind it
(that the ladder calls the wall unresolved and sidesteps it with TP4) still
looks sound and simply did not apply at our weights.

**The 4.14 GiB was never a platform constant.** It is the authors' profiler
output for the authors' configuration, and ours differs — abliterated
checkpoint, DFlash2 at k=7, 262,144 context, 90.77 GiB per rank against their
~96.6. Taking their number instead of their method cost two attempts and two
hard power-offs.

#### The watchdog never fired, and the form is why

Stopped by PID after `/health`, no `FIRED` marker. Its value was not in
firing:

**MemFree hit 0.7 GiB during shard loading on the boot that went on to
serve.** The memory-only wall-clock form — which both boxes had written
before the planning session's ruling — would have aborted attempt 3 at around
07:21, six minutes before the autotuner it needed to clear. The staleness
form (`MemFree < 2 GiB` **and** the rank log unwritten for 180 s) cannot fire
on a boot that is still talking, whatever the memory does, and it would still
have fired on both earlier failures.

Three versions in three attempts, and each fixed a defect the previous one's
failure exposed: attempt 1 had no abort at all; attempt 2's counted loop
iterations and was defeated by the starvation that stopped it being
scheduled; attempt 3's measures whether the engine is still speaking. The
last was tested in both directions before arming — a log being appended once
a second did not trip it, a stale log with a live container did, capturing
the container's output while it still ran.

#### One result that is an absence

**There is no `Available KV cache memory` line in rank 0's log — count zero,
in all three attempts — and there cannot be.** Setting `kv_cache_memory_bytes`
skips the profiling pass that computes it; the log says so itself: *"reserved
3.0 GiB … **and skipped memory profiling**"*, and points at "the previous run
where `kv_cache_memory_bytes` is suggested" for the number.

So **vLLM's own suggested `--kv-cache-memory` still does not exist for this
pair**, and the ladder's rule 1 is to use precisely that suggestion. It takes
one boot with the flag removed entirely. Not urgent now that we are serving —
recorded so a future session does not go looking for a line that cannot be
there.

#### What Part E measured (gx10-1's run against `:8000`)

Single-stream **26.4 tok/s code / 17.6 prose**, at **33 % / 16 %** draft
acceptance, with per-position acceptance collapsing by p2 on prose — the
DFlash2 drafter is mismatched to the abliterated checkpoint. `bench_c1c6`
matches the recipe within 2 % on C3/C4/C6, with **C1 0.72×** and **C5 0.85×**.
The 30k prompt with a needle at token 25,911 was answered exactly, TTFT
**17.9 s**, **34 tok/s** decode — so the SM121 top-k patch holds past 24k.
Both fabric NICs within 0.2 % of each other.

Read those against the recipe's 46.9 tok/s at 74 % acceptance with the pool in
mind: **1.13× concurrency at 262,144 tokens** means it holds one
maximum-length request and 13 % of a second against `max_num_seqs 6`, so the
single-stream figures are the honest comparison and the sweep is pool-bound
rather than GPU-bound. The acceptance gap is the drafter, not the fabric.

#### The head's power and memory through Part E

1 Hz sampler on rank 0, 30 s resolution. Part E ran 07:31–07:46Z from gx10-1
against `192.168.200.2:8000`; this box served it and ran nothing itself.
`bench/24/gx10-2/attempt3/partE-power-30s.txt`.

```
ts                    gpu%   gpuMiB  MemFree_GiB  power_W
07:30:36Z    0   102585        3.63    11.34     idle, serving
07:31:41Z   93   102585        3.48    36.13     E.2 decode begins
07:32:47Z   94   102585        3.55    37.45
07:33:20Z    0   102585        3.52    12.72     between runs
07:36:39Z   94   102615        4.52    40.28     E.3 bench_c1c6
07:37:47Z   96   102615        4.51    41.97
07:39:24Z   96   102717        4.20    74.22     <- E.4, the 30k prefill
07:42:12Z   96   102717        4.25    42.12
07:45:35Z   94   102717        4.97    42.81
07:46:40Z    0   102717        4.89    13.24     Part E ends
```

| | head (`gx10-2`, this box) | worker (`gx10-1`) |
|---|---|---|
| idle while serving | **11.39 W** mean (86 samples) | — |
| single-stream decode | 36–42 W | 36 W |
| 30k prefill peak | **74.22 W** | 64 W |
| Part E mean / max | **35.33 W / 74.22 W** over 810 samples | — |
| peak GPU utilisation | **96 %** | — |

The head draws about 10 W more than the worker at prefill, which is what one
would expect of the rank that holds the API server, the tokenizer and the
scheduler on top of its half of the model. Neither box came close to a
thermal or power limit.

**The memory story is the quiet good news.** MemFree sat at **3.5–5.0 GiB
throughout Part E** and drifted *upward* under load, where attempts 1 and 2
died at 0.67 GiB. Resident GPU moved only 102,585 → 102,717 MiB across the
whole of Part E — 132 MiB of drift for a 30k-token prefill and a ten-minute
sweep. The 1,190 MiB the KV pin returned is the entire difference between a
box that serves and a box that has to be power-cycled.

#### The standing state, and how to get back to it

**The pair is serving now and stays serving until Ryan says otherwise.**
Part F's teardown waits on his word.

**It is unauthenticated on the LAN.** `192.168.200.2:8000` binds `0.0.0.0`
inside `--network host` — the named exception to task 17 C.1 the planning
session ruled on, recorded with its exposure. There is no key on this server
and no packet filter on this box since 2026-09-07, so anything that can route
to `10.0.0.0/24` can send it prompts and spend the pair's GPU. That was
acceptable for a bench measured in hours; **it is the thing to revisit first
if this becomes something that runs overnight**, and Part F's teardown is the
control that currently bounds it.

**Nothing restarts it.** The container runs `-d --restart no`, so a reboot of
either box leaves the pair down and does not bring it back — which is the
right default for a bench and the opposite of the speech engines' behaviour
that surprised us at 05:44Z. The three speech units remain `inactive` and
`LoadState=not-found`; a reboot leaves them down too, and the restore list at
the top of this file is what brings the robot back.

**To relaunch the pair**, from a clean state on both boxes:

```
# both boxes, Ryan: sync; echo 3 | sudo tee /proc/sys/vm/drop_caches
#                   sudo swapoff -a && sudo swapon -a && sudo sysctl vm.swappiness=0
#   (swap ON at swappiness 0 -- never off; see Part C.2)
# each box: arm bench/24/<box>/watchdog.sh and the 1 Hz sampler first
gx10-1:  bench/24/launch-pair-hexapod.sh 1     # worker FIRST
sleep 25
gx10-2:  bench/24/launch-pair-hexapod.sh 0     # head, serves :8000
```

`vm.swappiness` does **not** survive a reboot — it came back at 60 after
05:44Z and the recipe's own `OPEN-PROBLEMS:114-115` says to put it in
`/etc/sysctl.d/` rather than applying it by hand, having lost three boots to
exactly that. That file has still not been written; it is Ryan's, and it is
the most likely way a future relaunch fails for a reason nobody remembers.

#### Evidence, and one hazard worth repeating

`bench/24/gx10-2/attempt3/` — the boot log as a **snapshot**, the 2,603-row
sampler, the watchdog log, the launch output.

The live `rank0-docker.log` is still being written while the pair serves and
is **gitignored on purpose**. gx10-1 lost its streams at 07:30Z when a
stash/rebase replaced a tracked file underneath the process writing it, and
recovered them from `/proc/<pid>/fd/1`. A file under a live writer does not
belong in the index; committing a snapshot beside it costs nothing and
removes the hazard instead of relying on remembering it.

The pair stays serving until Ryan's word. Part F waits. The three speech
units remain `inactive` and `not-found`.

---

### Part F: teardown — done 2026-09-10 14:10Z, but the pair had already been down for 15 hours

**The teardown found nothing running.** The brief for this part assumed the
head was still serving on `:8000` and asked for a stop-then-remove. It was
not serving, and it had not been since the day before. What Part F actually
did was remove a dead container and record why it died.

#### What the box reported, read-only, before anything was touched

| check | expected by the brief | found |
|---|---|---|
| rank 0 container | running, serving | `Exited (255)`, container `94f60a30a78e` |
| `:8000` | bound, `/health` 200 | no listener; `curl` → `http_code=000` |
| GPU processes | the engine | one — the desktop's `gnome-remote-desktop`, 431 MiB |
| `MemFree` | ~3.85 GiB (serving) | **114.25 GiB** |
| speech units | `inactive`, `not-found` | `inactive`, `not-found` — all three, unchanged |
| disk free on `/` | — | 348 GiB of 917 GiB (61 % used) |
| `docker logs -f` follower | running | **none** |

The container id is `94f60a30a78e`, not `0375c1d4fa61`. `0375c1d4fa61` was
attempt 2's head; attempt 3's is the one recorded here, and it is the one
Part E ran against.

#### The pair did not survive to its teardown: the box hard-stopped at 22:30:01Z

`Exited (255)` with `FinishedAt 2026-09-10T03:32:25Z` is **not** the death.
It is dockerd's bookkeeping: 03:32:25Z is three seconds after the daemon came
up in the next boot, and 255 is what a container gets when the daemon finds it
running in a world that no longer exists. The journal gives the real time.

| when (UTC) | when (PDT) | what |
|---|---|---|
| 2026-09-08 07:17:11 | 09-08 00:17 | container starts (attempt 3) |
| 2026-09-09 21:34:12 | 09-09 14:34 | **last log line** — engine goes idle, 0 reqs, no error |
| 2026-09-09 22:30:01 | 09-09 15:30 | **boot −2's journal stops mid-`cron`** — no shutdown sequence |
| 2026-09-10 03:32:22 | 09-09 20:32 | boot −1 comes up; dockerd marks the container `255` at :25 |
| 2026-09-10 03:44:32 | 09-09 20:44 | boot −1 cleanly powered off after 12 minutes |
| 2026-09-10 03:45:51 | 09-09 20:45 | boot 0 — the box has been up since, 10 h 21 m at Part F |

Boot −2 ends on `sysstat-collect` and an `anacron` cron line and then simply
stops. There is no `systemd-shutdown`, no `Reached target poweroff`, no
SIGTERM to anything — the signature of power loss or a hard reset, not of a
shutdown. Boot −1 *does* have the full clean poweroff sequence, so whatever
took the box down at 22:30:01Z was not what took it down at 03:44:32Z.

**Searched and not found** in boot −2: no Xid, no thermal or throttle event,
no MCE, no `GPU has fallen off the bus`, no OOM kill (`OOMKilled: false`), no
traceback or NCCL error in the last 400 log lines. The engine was idle and
healthy for the 56 minutes between its last log line and the stop. Nothing on
this box recorded a cause, and the SBSA hard watchdog is permanently disabled
on this kernel (`watchdog: NMI not fully supported`), so nothing would have.
**Whether the power event was Ryan's doing is his to say; the box cannot tell
us.** It is the third unexplained hard stop this task has seen on gx10-2.

#### What Part F did

`docker logs` was captured before anything else and compared against the
follower's file: **byte-identical**, sha256
`d13c70003a158fc4117b7f1216d33230c7f2fd19710344995da58f12e26037ef`,
2,387,273 B. The follower died with the box at 22:30:01Z, so the file had
already stopped growing; nothing was lost. 2.4 MB is under the 5 MB bench
rule, so it stays under `bench/` and does **not** go to `~/bench-archive/`.

The container was already stopped, so there was no stop to do and no follower
PID to kill. `docker rm 94f60a30a78e` removed it. Before that, the full
`docker inspect` was written to `rank0-container-inspect.json` — 17,122 B, the
launch command, mounts, and all 47 environment variables, checked for secrets
before committing (`HF_HOME` is a path, `HF_HUB_OFFLINE=1`, no token in the
file).

| | before `docker rm` | after |
|---|---|---|
| `MemFree` | 119,809,220 kB (114.25 GiB) | 119,800,704 kB (114.25 GiB) |

**The removal freed nothing, and that is the correct result**: the memory came
back at 22:30:01Z when the box lost power. The 8.5 MB of drift between the two
readings is the desktop, not the teardown.

After: no containers at all (`docker ps -a` empty), no listener on `:8000`,
one GPU process (the desktop's 431 MiB), the three speech units still
`inactive` and `LoadState=not-found`.

**One hazard worth recording, because it nearly bit here.** The first follower
check used `pgrep -f 'docker logs -f'` and returned **2**. Both were the shell
running the check: `pgrep -f` matches against the full command line, and the
pattern was sitting in it. A `pkill -f` on that count would have killed the
calling shell — the exact failure CLAUDE.md records from task 02. The real
check is `ps -eo pid,ppid,etimes,cmd` filtered on the executable, plus `fuser`
on the log file; both said no follower, and `docker rm` then confirmed it.

#### What this closes, and what it corrects

The unauthenticated `:8000` on the LAN, flagged in "The standing state" above
as the thing to revisit first, is **closed** — not by the teardown, but by the
power event fifteen hours before it. It was open, unauthenticated, from
07:29:12Z on 2026-09-08 to 22:30:01Z on 2026-09-09: **39 hours 1 minute**, not
the "hours" that was judged acceptable. Nothing in the log shows a request
from anything but gx10-1 at `10.0.0.5`, which is the whole of the evidence
available on that question.

"The pair is serving now and stays serving until Ryan says otherwise" and
"Part F waits" are, as of this entry, **superseded**. The pair is down, the
container is gone, and relaunching is the procedure in "To relaunch the pair"
above — which still depends on `vm.swappiness` being set by hand after every
boot, and there have now been three more boots.

`bench/24/gx10-2/attempt3/` now holds the serving log as final tracked
evidence, the container inspect, and `rank0-exit-record.txt` with the exit
state and the log's checksum.
